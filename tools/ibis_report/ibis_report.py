#!/usr/bin/env python3
"""What the stabiliser did in your clips, from the files of the Motion Log mod (.MLG).

  ibis_report.py FILE.MLG [more files or folders]                 one report about them
  ibis_report.py --compare ON_FOLDER OFF_FOLDER [--names ON OFF]   two sets side by side (each a file or a folder)
  --out FOLDER    where report.html and report.txt go (default: ibis_report_out in the current folder)

The .MLG files are only read.  Needs numpy.
"""
# Uses motion_gyroflow_fast.py (dev/src/motion_log_fast) and motion_gyroflow.py (tools/motion) as they are. GPL-3.0-only, like the mod.
import argparse
import collections
import datetime
import html
import json
import math
import pathlib
import struct
import sys
import textwrap

import numpy as np

sys.dont_write_bytecode = True                            # leave nothing in the folders of others
LAB = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(LAB / "dev/src/motion_log_fast"), str(LAB / "tools/motion")]
import motion_gyroflow as mg                              # noqa: E402
import motion_gyroflow_fast as mf                         # noqa: E402

UNIT_UM = 1000 / 256      # the stabiliser's own unit of travel, 1/256 mm (notes/travel.md)
STEP_UM = UNIT_UM / (64 / 3)                              # one step of the sensor's place in the packets, 0.1831 um (from the code; the picture says 0.186)
USUAL = 0x7A00            # both gain words of this camera. A packet that shows something else there holds other data in these bytes
GAIN = USUAL / 32768
DEG = 1 / 17.8            # degrees per second for one step of the 60/s gyro numbers (measured against the picture)
SPANS = ((1 / 30, "1/30"), (1 / 8, "1/8"), (1 / 4, "1/4"), (1 / 2, "1/2"))
RNG = 12345


class Clip:
    def __init__(self, path):
        self.path, self.name = path, path.stem
        self.log = log = mf.Log(path.read_bytes())
        if len(log.pics) < 60:
            raise ValueError("under one second of numbers")
        self.beat, self.total = log.beat, log.number[-1] + 1
        self.seconds = self.total * self.beat
        self.lists()
        self.live()
        self.sensor()
        self.follow()
        self.shake()
        self.peaks()
        self.pans()

    def lists(self):
        log = self.log
        self.missing_pics = self.total - len(log.pics)
        self.missing = {k: 1 - len(log.fast.get(k, [])) / self.total for k in range(4)}
        self.focal = collections.Counter(p[mg.FOCAL] for p in log.pics)
        n, p = np.array(log.number, float), np.array(log.pics, float)
        self.grid = np.arange(self.total * 4 - 3) / 4                    # places among the pictures, 4 in each
        self.gyro = np.array([mg.smooth(log.number, list(p[:, k]), self.grid) for k in (mg.UP, mg.SIDE)]).T * DEG
        self.rest = np.median(self.gyro, 0)
        self.n = n

    def live(self):
        """The live settings in the test data (packet 1, 0x34 to 0x47).  The fast gyro words and the chip's record of a photo can lie
        over these bytes: only packets whose two gain words are the usual ones count, and of those only the bytes no gyro word covers."""
        rows, self.other = [], 0
        for s, w, d in self.log.packets:
            if w != 1:
                continue
            v = struct.unpack(">10H", d[0x34:0x48])
            if v[3:5] != (USUAL, USUAL):
                self.other += 1
                continue
            over = 2 * d[5] if self.log.mode in mf.SIZE else 0
            rows.append((s, None if over else (v[0] / 16, v[1] * UNIT_UM), None if over > 12 else tuple(65536 - x for x in v[6:10])))
        self.trusted = len(rows)
        self.settings = {}
        for i, name in ((1, "limit"), (2, "photo pull")):
            out = []
            for q in rows:
                if q[i] is not None and (not out or q[i] != out[-1][1]):
                    out.append((q[0], q[i]))
            self.settings[name] = out
        lim = [q[1] for q in rows if q[1]]
        self.limit_um = float(np.median([b for _, b in lim])) if lim else None
        self.focal_live = float(np.median([a for a, _ in lim])) if lim else None
        self.f = self.focal_live or float(self.focal.most_common(1)[0][0]) or math.nan

    def sensor(self):
        log = self.log
        x, v = log.series("place_v")
        y, h = log.series("place_h")
        self.has_place = max(np.ptp(v), np.ptp(h)) > 8
        self.many = len(x) > 2 * len(log.pics)                           # real place, about 240 a second; otherwise the wanted one, 60 a second
        self.place = np.array([np.interp(self.grid, x, v), np.interp(self.grid, y, h)]).T
        self.real = np.hypot(*self.place.T)
        # the limit holds for the place the chip asks for (once per picture); the real one shoots a little past it
        late = mg.LIST_PLACE_LATE / self.beat
        want = np.array([[p[mg.PLACE_V], p[mg.PLACE_H]] for p in log.pics], float)
        self.r = np.hypot(*[np.interp(self.grid, self.n + late, want[:, i]) for i in (0, 1)])
        # numbers only where a packet was near: a hole wider than one picture is not judged
        self.servo()
        self.turning()
        gap = np.array([0.0] if len(x) < 2 else np.diff(x))
        self.good = np.ones(len(self.grid), bool)
        for i in np.nonzero(gap > 1.01)[0]:
            self.good[(self.grid > x[i]) & (self.grid < x[i + 1])] = False
        top = float(np.percentile(np.hypot(*want.T), 99.7))
        self.top = top
        known = self.limit_um / STEP_UM if self.limit_um else None
        stands = np.mean(np.hypot(*want.T) > 0.985 * top) > 0.015          # it stays there, and does not only pass
        self.limit_seen = bool(0.92 * known < top < 1.12 * known if known else stands)
        self.limit = top if self.limit_seen else known or math.inf
        self.at_limit = float(np.mean(self.r[self.good] > 0.93 * self.limit)) if self.has_place and math.isfinite(self.limit) else math.nan

    def turning(self):
        """Where Sony's program switched an axis off because the camera turned: packet 3, bit 1 of byte 0x45 (up/down) and 0x3f (left/right);
        notes/follow.md section 5 and notes/photo_pull.md.  Then the sensor runs back to the centre whatever the gyro says."""
        self.off = None
        q = sorted((x, d[0x45] >> 1 & 1, d[0x3F] >> 1 & 1) for x, d in self.log.among([(s, w, d) for s, w, d in self.log.packets if w == 3]).get(3, []))
        if len(q) > 20:
            q = np.array(q, float)
            self.off = np.array([np.interp(self.grid, q[:, 0], q[:, a]) for a in (1, 2)]).T > 0.5

    def servo(self):
        """Does the real place keep up with the one the chip asks for?  Every whole packet has both (0x30, 0x32 real; 0x7a, 0x7c wanted), so no
        clock is needed:  real = size x wanted - late x speed of the wanted place + a constant."""
        self.keeps, rows = None, {}
        if not self.has_place:
            return
        for part in self.log.among([(s, w, d) for s, w, d in self.log.packets]).values():
            for x, d in part:
                rows[round(4 * x)] = struct.unpack_from(">2h", d, 0x30) + struct.unpack_from(">2h", d, 0x7A)
        k = np.array(sorted(rows))
        if len(k) < 400:
            return
        v = np.array([rows[i] for i in k], float)
        j = np.nonzero(k[2:] - k[:-2] == 2)[0] + 1
        speed, wanted, gap = (v[j + 1, 2:] - v[j - 1, 2:]) / (self.beat / 2), v[j, 2:], v[j, :2] - v[j, 2:]
        block, r = (k[j] / 4 * self.beat).astype(int), np.random.default_rng(RNG)
        where = [np.nonzero(block == b)[0] for b in np.unique(block)]

        def fit(q):
            out = []
            for a in (0, 1):
                c = np.linalg.lstsq(np.c_[wanted[q, a], speed[q, a], np.ones(len(q))], gap[q, a], rcond=None)[0]
                out += [1 + c[0], -c[1]]
            return out
        c = fit(np.arange(len(j)))
        e = np.std([fit(np.concatenate([where[i] for i in r.integers(0, len(where), len(where))])) for _ in range(60)], 0)
        off = np.hypot(*(gap - np.median(gap, 0)).T) * STEP_UM
        self.keeps = dict(size=(c[0], c[2]), size_e=(e[0], e[2]), late=(c[1], c[3]), late_e=(e[1], e[3]), off=off, block=block,
                          far=float(np.percentile(np.hypot(*v[:, :2].T), 99.9)) * STEP_UM)

    def follow(self):
        """speed of the sensor = share x expected x turning speed - pull x place + a constant; where it has room and the camera turns slowly."""
        self.fol = None
        if not self.has_place:
            return
        expect = math.radians(1) * self.f * 1000 / STEP_UM * GAIN          # steps per degree
        speed = np.hypot(*(self.gyro - self.rest).T)
        room = (self.r < 0.88 * self.limit) & self.good
        H, S = 3, 9                                       # difference over +-H quarters of a picture, both sides smoothed over S of them alike
        wide = np.convolve(~room, np.ones(2 * H + S), "same") < 0.5
        slow = wide & (np.convolve(speed, np.ones(S) / S, "same") < 3)
        dt = 2 * H * self.beat / 4
        cum = np.vstack([[0, 0], np.cumsum((self.gyro[1:] + self.gyro[:-1]) / 2 * self.beat / 4, 0)])     # angle
        soft = lambda v: np.array([np.convolve(v[:, i], np.ones(S) / S, "same") for i in (0, 1)]).T
        cum, place = soft(cum), soft(self.place)

        def fit(axis, late, q):
            at = lambda k: np.interp((k * self.beat / 4 - late), np.arange(len(cum)) * self.beat / 4, cum[:, axis])
            X = np.c_[(at(q + H) - at(q - H)) / dt * expect, place[q, axis], np.ones(len(q))]
            Y = (place[q + H, axis] - place[q - H, axis]) / dt
            c = np.linalg.lstsq(X, Y, rcond=None)[0]
            return 1 - np.var(Y - X @ c) / np.var(Y), c
        self.fol, r = {}, np.random.default_rng(RNG)
        lates = np.arange(-0.012, 0.0125, 0.001)
        for axis, name in ((0, "up/down"), (1, "left/right")):
            ok = slow if self.off is None else slow & (np.convolve(self.off[:, axis], np.ones(2 * H + S), "same") < 0.5)     # not while the axis is switched off
            j = np.nonzero(ok[H + S:-H - S])[0] + H + S
            calm = len(j) / 4 * self.beat
            if len(j) < 160:
                self.fol[name] = dict(sure=False, calm=calm)
                continue
            block = (j * self.beat / 4 // 1).astype(int)
            parts = [j[block == b] for b in np.unique(block)]
            q = [fit(axis, t, j)[0] for t in lates]
            i = int(np.argmax(q))
            late = lates[i]
            if 0 < i < len(q) - 1:
                d = q[i - 1] - 2 * q[i] + q[i + 1]
                late += 0.001 * 0.5 * (q[i - 1] - q[i + 1]) / d if d else 0
            good, c = fit(axis, late, j)
            more = []
            for _ in range(60):
                pick = np.concatenate([parts[k] for k in r.integers(0, len(parts), len(parts))])
                qq = [fit(axis, t, pick)[0] for t in lates[::2]]
                more.append((*fit(axis, late, pick)[1][:2], lates[::2][int(np.argmax(qq))]))
            e = np.std(more, 0)
            sign = np.sign(c[0]) or 1
            self.fol[name] = dict(calm=calm, share=abs(c[0]), share_e=e[0], pull=-c[1], pull_e=e[1], late=late + (mg.PLACE_LATE if self.many else mg.LIST_PLACE_LATE), late_e=max(e[2], 0.001), fits=good, sign=sign,
                                  sure=bool(good > 0.6 and e[0] < 0.12 and len(parts) >= 3))

    def shake(self):
        """How far the picture runs across the sensor while a shutter would be open, with and without what the sensor took out."""
        self.runs = {}
        out = {}
        for on in (False, True):
            rows = np.array([r[:3] for r in mg.speeds(self.log, on)])
            w, k = rows[:, 1:3], round(4 / self.beat * 4)     # without what goes on for seconds: the gyro's zero is not known well enough for that
            at = np.arange(0, len(w), max(1, k // 16))
            slow = np.array([np.median(w[max(0, i - k // 2):i + k // 2 + 1], axis=0) for i in at])
            w = w - np.array([np.interp(np.arange(len(w)), at, slow[:, i]) for i in (0, 1)]).T
            out[on] = np.vstack([[0, 0], np.cumsum((w[1:] + w[:-1]) / 2 * np.diff(rows[:, 0])[:, None], 0)]) * self.f * mg.LENS * 1000
        n = min(len(self.good), len(out[True]))
        for T, name in SPANS:
            k = max(1, round(T / self.beat * 4))
            a = np.arange(0, n - k, max(1, k // 2))
            a = a[[bool(self.good[i:i + k].all()) for i in a]]
            size = {on: np.array([np.hypot(*np.ptp(out[on][i:i + k + 1], axis=0)) for i in a]) for on in out}
            self.runs[name] = dict(start=a / 4 * self.beat, without=size[False], left=size[True],
                                   room=np.array([self.r[max(0, i - 1):i + k + 1].max() < 0.93 * self.limit for i in a]))

    def peaks(self):
        """Vibration: frequencies that stand out from their surroundings."""
        self.spectra = {}
        t = [(self.grid * self.beat, self.place * STEP_UM, "sensor movement", "µm", 4 / self.beat)] if self.has_place and self.many else []
        if self.log.runs:
            x = np.concatenate([r[0] for r in self.log.runs]) * self.beat
            v = np.array([np.concatenate([r[i] for r in self.log.runs]) for i in (1, 2)]).T * DEG
            rate = mf.PER_S[self.log.mode]
            u = np.arange(x[0], x[-1], 1 / rate)
            t.append((u, np.array([np.interp(u, x, v[:, i]) for i in (0, 1)]).T, "turning speed, fast gyro", "°/s", rate))
        else:
            u = np.arange(self.total) * self.beat
            t.append((u, np.array([np.interp(u, self.n * self.beat, [p[k] for p in self.log.pics]) for k in (mg.UP, mg.SIDE)]).T * DEG, "turning speed, 60 a second", "°/s", 1 / self.beat))
        for _, v, name, unit, rate in t:
            N = int(rate * 2) if len(v) > rate * 5 else int(rate)
            win = np.hanning(N)
            seg = [v[i:i + N] for i in range(0, len(v) - N + 1, N // 2)]
            if len(seg) < 3:
                continue
            P = np.mean([np.abs(np.fft.rfft((s - s.mean(0)) * win[:, None], axis=0)) ** 2 for s in seg], 0).sum(1) * 2 / rate / (win ** 2).sum()
            f = np.fft.rfftfreq(N, 1 / rate)
            found = []
            for i in range(2, len(f) - 2):
                if f[i] < 5 or f[i] > 0.45 * rate or P[i] < max(P[i - 1], P[i + 1]):
                    continue
                around = np.median(np.r_[P[(f > f[i] * 0.7) & (f < f[i] * 0.9)], P[(f > f[i] * 1.1) & (f < f[i] * 1.4)]])
                if P[i] > 5 * around:
                    size = math.sqrt(max(0, (P[i - 1:i + 2].sum() - 3 * around) * f[1]))
                    found.append((float(f[i]), size, float(P[i] / around)))
            found.sort(key=lambda q: -q[2])
            self.spectra[name] = dict(f=f, P=P, unit=unit, peaks=found[:4])

    def pans(self):
        k = max(1, round(0.5 / self.beat * 4))
        v = np.array([np.convolve(self.gyro[:, i] - self.rest[i], np.ones(k) / k, "same") for i in (0, 1)]).T
        s, self.pan, a = np.hypot(*v.T) > 10, [], None
        for i, on in enumerate(np.r_[s, False]):
            if on and a is None:
                a = i
            elif not on and a is not None:
                if (i - a) / 4 * self.beat > 0.4:
                    self.pan.append((a / 4 * self.beat, i / 4 * self.beat, float(np.hypot(*v[a:i].T).max())))
                a = None

    # ---- words ----
    def short(self):
        if not self.has_place:
            return "The sensor did not move: SteadyShot was off."
        q = self.runs["1/8"]
        if len(q["left"]) < 4:
            return "Too short to judge."
        usual, whole = (1 - f(q["left"]) / f(q["without"]) for f in (np.median, np.mean))
        if max(usual, whole) < 0.1:
            say = "SteadyShot took out next to nothing of the movement within 1/8 s."
        else:
            say = f"SteadyShot took out about {100 * max(usual, 0):.0f} % of the movement in a usual 1/8 s, and {100 * max(whole, 0):.0f} % over the whole clip with its big movements."
        if math.isfinite(self.at_limit):
            say += f" The sensor was at its limit {100 * self.at_limit:.0f} % of the time."
        if self.off is not None:
            say += " Sony switched {} off {:.0f} % of the time, because the camera was turning.".format(*max((("up/down", 100 * self.off[:, 0].mean()), ("left/right", 100 * self.off[:, 1].mean())), key=lambda q: q[1]))
        return say

    def rows(self):
        """(what, value, how we know)"""
        M, C = "measured", "calculated"
        out = [("Length", f"{self.seconds:.1f} s, {self.total} pictures at {1 / self.beat:.2f} a second", M),
               ("Pictures missing", f"{self.missing_pics}", M),
               ("Stabiliser packets missing or without a sure time", ", ".join(f"{100 * max(0, self.missing[k]):.1f} %" for k in (3, 0, 1, 2)) + " (the four kinds)", M),
               ("Focal length", ", ".join(f"{f} mm" + (f" ({100 * c / len(self.log.pics):.0f} %)" if len(self.focal) > 1 else "") for f, c in self.focal.most_common(3)), M)]
        if self.log.mode in mf.SIZE:
            n = sum(len(r[0]) for r in self.log.runs)
            out.append(("Fast gyro", f"{n} readings in {len(self.log.runs)} pieces, {100 * n / (self.total * mf.PER_S[self.log.mode] * self.beat):.1f} % of the clip" if n else "asked for, but no fast words came", M))
        if self.limit_um:
            a = math.degrees(math.atan(self.limit_um / 1000 / self.f))
            out.append(("Travel limit, live value", f"{self.limit_um:.0f} µm, which is {a:.2f}° at {self.f:.0f} mm", M))
        q = self.settings["photo pull"]
        if q:
            say = lambda v: "first {} {}, second {} {}".format(*v)
            shown = [f"{say(v)} from {t:.1f} s" for t, v in q[:6]] if len(q) > 1 else [say(q[0][1]) + ", never changed"]
            out.append(("Photo pull to centre, live value", "; ".join(shown) + (f"; and {len(q) - 6} more changes" if len(q) > 6 else "") + ". Each up/down, left/right; lower is gentler. Live view's own pull is not in the file", M))
        if self.other:
            out.append(("Packets left out", f"{self.other} of {self.other + self.trusted} held other data where the live values are", M))
        if not self.has_place:
            return out + [("Sensor", "did not move: SteadyShot off, or not answering", M)]
        out.append(("Furthest from centre the chip asked for", f"{self.top * STEP_UM:.0f} µm" + (", the travel limit" if self.limit_seen else ", never reached the limit"), M + " (±2 %)"))
        out.append(("Time at the limit", f"{100 * self.at_limit:.0f} %" if math.isfinite(self.at_limit) else "not known: the limit is not in the file (Test data was off) and was not reached", M))
        if self.keeps:
            q = self.keeps
            out.append(("Real place against the one asked for", "{:.1f} and {:.1f} % of it, {:.1f} and {:.1f} ms late (up/down, left/right; ± {:.1f} ms)".format(*(100 * x for x in q["size"]), *(1e3 * x for x in q["late"]), 1e3 * max(q["late_e"]))
                        + f"; middle gap {np.median(q['off']):.1f} µm, furthest {q['far']:.0f} µm from the centre", M))
        if self.off is not None:
            out.insert(-1 if self.keeps else len(out), ("Switched off by Sony because the camera turned", "up/down {:.0f} %, left/right {:.0f} % of the time".format(*(100 * self.off.mean(0))), M))
        for name, q in (self.fol or {}).items():
            if "share" not in q:
                out.append((f"Follows slow shake, {name}", f"can't tell: only {q['calm']:.1f} s of slow turning with room to move and the axis on", C))
            else:
                out.append((f"Follows slow shake, {name}", f"{100 * q['share']:.0f} % ± {100 * q['share_e']:.0f}, pull to centre {q['pull']:.1f} ± {q['pull_e']:.1f} per second, {1000 * q['late']:+.1f} ± {1000 * q['late_e']:.1f} ms against the gyro (simple model with one steady pull)"
                            if q["sure"] else f"can't tell from this clip (the simple model explains {100 * max(0, q['fits']):.0f} % of the movement)", C))
        for name, q in self.runs.items():
            if len(q["left"]) > 3:
                out.append((f"Picture runs in {name} s", f"usually {np.median(q['left']):.0f} µm with SteadyShot, {np.median(q['without']):.0f} without; on average {np.mean(q['left']):.0f} and {np.mean(q['without']):.0f}", C))
        for name, q in self.spectra.items():
            out.append((f"Vibration, {name}", "; ".join(f"{f:.1f} a second ({s:.2g} {q['unit']})" for f, s, _ in q["peaks"]) or "nothing stands out", C))
        out.append(("Pans", "; ".join(f"{a:.1f} to {b:.1f} s, up to {v:.0f}°/s" for a, b, v in self.pan[:6]) or "none", C))
        return out


# ---------------- two sets against each other ----------------
class Set:
    """Clips of one kind; uncertainty by drawing clips, and seconds within them, again and again: the seconds of one clip are alike."""

    def __init__(self, clips):
        self.clips = clips

    def draw(self, blocks, make, times=200):
        """blocks: for each clip a list of arrays (one for every second).  (value, +-, all the drawn values)"""
        blocks = [b for b in blocks if len(b)]
        n = sum(map(len, blocks))
        if n < 3:
            return math.nan, math.nan, []
        r = np.random.default_rng(RNG)
        all_ = make(np.concatenate([x for b in blocks for x in b]))
        drawn = []
        for _ in range(times):
            pick = [blocks[i] for i in r.integers(0, len(blocks), len(blocks))] if len(blocks) > 1 else blocks
            drawn.append(make(np.concatenate([b[i] for b in pick for i in r.integers(0, len(b), len(b))])))
        return float(all_), float(np.std(drawn)), drawn

    def windows(self, name):
        """(shake that came in, what was left over) of every window, by the second in which it begins."""
        out = []
        for c in self.clips:
            q, one = c.runs[name], max(1, dict((n, t) for t, n in SPANS)[name])
            sec = q["start"] // one
            out.append([np.c_[q["without"], q["left"]][sec == b] for b in np.unique(sec)])
        return out

    def seconds(self, get):
        out = []
        for c in self.clips:
            v = get(c)
            if v is None:
                continue
            v, sec = v
            out.append([v[sec == b] for b in np.unique(sec)])
        return out


def compare(A, B, names):
    """Rows (what, A, B, verdict) and warnings.  A verdict needs a difference of twice its uncertainty."""
    rows, warn, A, B = [], [], Set(A), Set(B)
    fa, fb = (np.mean([c.f for c in s.clips]) for s in (A, B))
    if abs(fa / fb - 1) > 0.05:
        warn.append(f"The focal lengths differ ({fa:.0f} and {fb:.0f} mm). Compare clips at the same focal length.")
    few = min(len(A.clips), len(B.clips))
    hint = "" if few > 2 else "; only a hint, take at least 3 clips of each"

    def verdict(a, ea, b, eb, least):
        if not all(map(math.isfinite, (a, b, ea, eb))):
            return "too little data"
        return "within the noise" if abs(a - b) < max(least, 2 * math.hypot(ea, eb)) else f"{names[0]} is {'lower' if a < b else 'higher'}"
    alike = []
    for _, name in SPANS:
        wa, wb = A.windows(name), B.windows(name)
        if min(sum(map(len, w)) for w in (wa, wb)) < 3:
            continue
        came = lambda v: np.mean(v[:, 0])                 # averages: the middle value hardly sees the moments at the limit, and those are what a wider one is for
        left = lambda v: np.mean(v[:, 1])
        part = lambda v: np.mean(v[:, 1]) / np.mean(v[:, 0])
        (a, ea, _), (b, eb, _) = A.draw(wa, came), B.draw(wb, came)
        same = max(a, b) / min(a, b) < 1.25
        alike.append(same)
        rows.append((f"Shake that came in, {name} s, average", f"{a:.0f} ± {ea:.0f} µm", f"{b:.0f} ± {eb:.0f} µm", "about the same" if same else "different shake"))
        (la, _, _), (lb, _, _) = A.draw(wa, left, 1), B.draw(wb, left, 1)
        (pa, _, da), (pb, _, db) = A.draw(wa, part), B.draw(wb, part)
        gain, e = math.log2(pb / pa), float(np.std([math.log2(y / x) for x, y in zip(da, db)]))
        if not same:
            say = "can't say: the shake differed too much"
        elif min(sum(map(len, w)) for w in (wa, wb)) < 8:
            say = "too little data (under 8 seconds in one set)"
        elif abs(gain) < max(0.1, 2 * e):
            say = f"within the noise ({gain:+.1f} ± {e:.1f} stop)"
        else:
            say = f"{names[0]} is {'better' if gain > 0 else 'worse'} by {abs(gain):.1f} ± {e:.1f} stop{hint}"
        rows.append((f"Left over, {name} s, average", f"{la:.0f} µm, {100 * pa:.0f} % of it", f"{lb:.0f} µm, {100 * pb:.0f} % of it", say))
    if alike and not all(alike):
        warn.append("The two sets had different shake (more than 25 % apart), so they can't show which one is better. Film again, moving the same way each time.")
    tail = "" if alike and all(alike) else ", but the shake differed"

    def seconds_of(c, v):
        return v, (np.arange(len(v)) / 4 * c.beat).astype(int)

    def limit(c):
        if not c.has_place or not math.isfinite(c.limit):
            return None
        v, sec = seconds_of(c, (c.r > 0.93 * c.limit).astype(float))
        return v[c.good], sec[c.good]
    if all(any(c.has_place and math.isfinite(c.limit) for c in q.clips) for q in (A, B)):
        (a, ea, _), (b, eb, _) = A.draw(A.seconds(limit), np.mean), B.draw(B.seconds(limit), np.mean)
        rows.append(("Time at the limit", f"{100 * a:.0f} ± {100 * ea:.0f} %", f"{100 * b:.0f} ± {100 * eb:.0f} %", verdict(a, ea, b, eb, 0.02) + tail))
        if max(a, b) < 0.05:
            warn.append("The sensor hardly ever reached its limit in these clips, so they can't show what a wider limit brings. Move a little more, for example walk on the spot.")
    for i, ax in ((0, "up/down"), (1, "left/right")):
        qa, qb = (s.seconds(lambda c: None if c.off is None else seconds_of(c, c.off[:, i].astype(float))) for s in (A, B))
        if qa and qb:
            (a, ea, _), (b, eb, _) = A.draw(qa, np.mean), B.draw(qb, np.mean)
            rows.append((f"Switched off by Sony while turning, {ax}", f"{100 * a:.0f} ± {100 * ea:.0f} %", f"{100 * b:.0f} ± {100 * eb:.0f} %", verdict(a, ea, b, eb, 0.05)))
            if abs(a - b) > max(0.15, 2 * math.hypot(ea, eb)):
                warn.append(f"Sony switched {ax} off for a very different part of the two sets, because the camera turned more in one. That alone changes what is left over.")
    get = lambda c: f"{c.limit_um:.0f} µm" if c.limit_um else "not in the file"
    a, b = (", ".join(sorted({get(c) for c in s.clips})) for s in (A, B))
    rows.append(("Travel limit, live value", a, b, "the same" if a == b else "different"))
    # a wider limit is only good if the sensor still goes where it is sent
    far = [max((c.keeps["far"] for c in s.clips if c.keeps), default=math.nan) for s in (A, B)]
    if all(map(math.isfinite, far)):
        rows.append(("Furthest the sensor really went", *(f"{x:.0f} µm" for x in far), ""))
        (a, ea, _), (b, eb, _) = (s.draw(s.seconds(lambda c: c.keeps and (c.keeps["off"], c.keeps["block"])), np.median) for s in (A, B))
        v = verdict(a, ea, b, eb, 0.5)
        rows.append(("Gap between real and asked-for place", f"{a:.1f} ± {ea:.1f} µm", f"{b:.1f} ± {eb:.1f} µm", v + (tail if "is" in v.split() else "")))

    def fast(c):
        """Sensor movement faster than about 15 a second."""
        if not (c.has_place and c.many):
            return None
        k = round(1 / 15 / c.beat * 4) | 1
        soft = np.array([np.convolve(c.place[:, i], np.ones(k) / k, "same") for i in (0, 1)]).T
        v, sec = seconds_of(c, np.sum((c.place - soft) ** 2, 1) * STEP_UM ** 2)
        ok = c.good.copy()
        ok[:k] = ok[-k:] = False
        return v[ok], sec[ok]
    qa, qb = A.seconds(fast), B.seconds(fast)
    if qa and qb:
        size = lambda v: math.sqrt(np.mean(v))
        (a, ea, _), (b, eb, _) = A.draw(qa, size), B.draw(qb, size)
        v = verdict(a, ea, b, eb, 0.5)
        rows.append(("Fast sensor movement (over 15 a second)", f"{a:.1f} ± {ea:.1f} µm", f"{b:.1f} ± {eb:.1f} µm", v + (tail if "is" in v.split() else "")))
    for ax in ("up/down", "left/right"):
        v = []
        for s in (A, B):
            q = [c.fol[ax] for c in s.clips if c.fol and c.fol[ax]["sure"]]
            w = [1 / max(x["share_e"], 0.01) ** 2 for x in q]
            v.append((100 * np.average([x["share"] for x in q], weights=w), 100 * max(sum(w) ** -0.5, np.std([x["share"] for x in q]) / math.sqrt(len(q)))) if q else (math.nan, math.nan))
        rows.append((f"Follows slow shake, {ax}", *(f"{x:.0f} ± {e:.0f} %" if math.isfinite(x) else "can't tell" for x, e in v), verdict(*v[0], *v[1], 3)))
    warn.append("These are recordings of video. Photos use another path in the stabiliser with their own limit, so this says nothing about photos.")
    return rows, warn


# ---------------- the page ----------------
CSS = """
:root{color-scheme:light;--bg:#fff;--ink:#191919;--soft:#666;--line:#e4e4e4;--a:#257de0;--b:#f47230}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#191919;--ink:#efefef;--soft:#9c9c9c;--line:#383838;--a:#338ced;--b:#e76624}}
body{background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif;max-width:900px;margin:32px auto;padding:0 20px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:20px;margin:44px 0 8px}h3{font-size:15px;margin:26px 0 2px}p{margin:4px 0 10px}.soft{color:var(--soft)}
table{border-collapse:collapse;width:100%;margin:10px 0}td,th{text-align:left;vertical-align:top;padding:6px 12px 6px 0;border-bottom:1px solid var(--line)}th{color:var(--soft);font-weight:500}
td:first-child{width:27%}td.how{color:var(--soft);white-space:nowrap}svg{width:100%;height:auto;display:block;overflow:visible}svg text{fill:var(--soft);font-size:12px}
.warn{border-left:3px solid var(--b);padding:2px 12px;margin:12px 0}.key span{margin-right:18px}.key i{display:inline-block;width:16px;height:3px;border-radius:2px;margin:0 6px 4px 0}
.tip{position:fixed;pointer-events:none;background:var(--bg);border:1px solid var(--line);border-radius:4px;padding:3px 8px;font-size:13px;display:none}
"""
JS = """
const tip=document.querySelector('.tip');
document.querySelectorAll('svg[data-c]').forEach(s=>{const c=JSON.parse(s.dataset.c),m=s.querySelector('.cur');
s.onmousemove=e=>{const b=s.getBoundingClientRect(),x=(e.clientX-b.left)/b.width*c.w;if(x<c.l||x>c.w-c.r){s.onmouseleave();return}
let u=(x-c.l)/(c.w-c.l-c.r),v=c.log?c.x0*Math.pow(c.x1/c.x0,u):c.x0+u*(c.x1-c.x0),i=0,d=1e9;c.x.forEach((q,k)=>{if(Math.abs(q-v)<d){d=Math.abs(q-v);i=k}});
m.setAttribute('x1',x);m.setAttribute('x2',x);m.style.display='';tip.style.display='block';tip.style.left=Math.min(e.clientX+14,innerWidth-230)+'px';tip.style.top=e.clientY+14+'px';
tip.textContent=c.x[i]+' '+c.xu+': '+c.s.map(q=>(q.n?q.n+' ':'')+q.v[i]).join(', ')+' '+c.yu};
s.onmouseleave=()=>{m.style.display='none';tip.style.display='none'}});
"""


def nice(top):
    p = 10 ** math.floor(math.log10(top / 3))
    return next(p * k for k in (1, 2, 5, 10) if top / (p * k) <= 5)


def chart(x, series, xunit, yunit, line=None, log=False, height=190):
    """series: [(name, colour, values)]; line: (value, words)."""
    W, L, R, T, Bm = 860, 46, 14, 20, 26
    x = np.asarray(x, float)
    fmt = lambda v: f"{v:.0f}" if v >= 100 else f"{v:.3g}"
    if log:
        lo, hi = (float(f([np.nanmin(np.where(v > 0, v, np.nan)) if f is min else np.nanmax(v) for _, _, v in series])) for f in (min, max))
        lo, hi = 10 ** math.floor(math.log10(lo)), 10 ** math.ceil(math.log10(hi))
        ticks = [10.0 ** k for k in range(round(math.log10(lo)), round(math.log10(hi)) + 1)]
        ticks = ticks[::max(1, len(ticks) // 4)]
        Y = lambda v: T + (height - T - Bm) * (1 - np.log10(np.maximum(v, lo) / lo) / math.log10(hi / lo))
        X = lambda v: L + (W - L - R) * np.log10(v / x[0]) / math.log10(x[-1] / x[0])
        xt = [k for k in (1, 2, 5, 10, 20, 50, 100, 200, 300) if x[0] <= k <= x[-1]]
    else:
        hi = max(max(float(np.nanmax(v)) for _, _, v in series), line[0] if line else 0) * 1.05 or 1.0
        st, Y = nice(hi), lambda v: T + (height - T - Bm) * (1 - v / hi)
        ticks = [k * st for k in range(int(hi / st) + 1)]
        x0 = 0.0 if x[0] < 0.05 * x[-1] else float(x[0])
        X = lambda v: L + (W - L - R) * (v - x0) / (x[-1] - x0)
        sx = nice(x[-1] - x0)
        xt = [k * sx for k in range(math.ceil(x0 / sx), int(x[-1] / sx) + 1)]
    o = [f'<line x1="{L}" x2="{W - R}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="var(--line)"/><text x="{L - 6}" y="{Y(t) + 4:.1f}" text-anchor="end">{fmt(t)}</text>' for t in ticks]
    o += [f'<text x="{X(t):.1f}" y="{height - 8}" text-anchor="middle">{fmt(t)}</text>' for t in xt]
    o.append(f'<text x="{L}" y="11">{yunit}</text><text x="{W - R}" y="{height + 6}" text-anchor="end">{xunit}</text>')
    if line:
        o.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(line[0]):.1f}" y2="{Y(line[0]):.1f}" stroke="var(--soft)" stroke-dasharray="5 4"/><text x="{W - R}" y="11" text-anchor="end">– – {line[1]}</text>')
    for _, col, v in series:
        d, pen = [], "M"
        for a, b in zip(X(x), Y(np.asarray(v, float))):
            if math.isfinite(b):
                d.append(f"{pen}{a:.1f} {b:.1f}")
                pen = "L"
            else:
                pen = "M"
        o.append(f'<path d="{"".join(d)}" fill="none" stroke="var(--{col})" stroke-width="{2 if len(x) < 400 else 1.5}" stroke-linejoin="round"/>')
    data = dict(w=W, l=L, r=R, x0=float(x[0]) if log else x0, x1=float(x[-1]), log=log, x=[float(f"{v:.4g}") for v in x], xu=xunit, yu=yunit,
                s=[dict(n=n, v=[fmt(q) if math.isfinite(q) else "no data" for q in v]) for n, _, v in series])
    key = '<div class="key">' + "".join(f'<span><i style="background:var(--{c})"></i>{html.escape(n)}</span>' for n, c, _ in series) + "</div>" if len(series) > 1 else ""
    return f'{key}<svg viewBox="0 0 {W} {height + 10}" data-c="{html.escape(json.dumps(data))}">{"".join(o)}<line class="cur" y1="{T}" y2="{height - Bm}" stroke="var(--soft)" style="display:none"/></svg>'


def thin(x, v, n=430):
    """The largest value of each small stretch, so that short peaks stay visible."""
    k = max(1, math.ceil(len(x) / n))
    m = len(x) // k * k
    return x[:m].reshape(-1, k).mean(1), np.array([np.nan if np.isnan(q).all() else np.nanmax(q) for q in v[:m].reshape(-1, k)])


def pictures(c):
    o = []
    t = c.grid * c.beat
    if c.has_place:
        x, v = thin(t, np.where(c.good, c.real, np.nan) * STEP_UM)
        o.append("<h3>How far the sensor was from the centre</h3>" + chart(x, [("", "a", v)], "seconds", "µm", (c.limit * STEP_UM, f"travel limit {c.limit * STEP_UM:.0f} µm") if math.isfinite(c.limit) else None))
    x, v = thin(t, np.hypot(*(c.gyro - c.rest).T))
    o.append("<h3>How fast the camera turned</h3>" + chart(x, [("", "a", v)], "seconds", "°/s"))
    if c.has_place:
        q = c.runs["1/8"]
        o.append("<h3>How far the picture runs while a 1/8 s shutter is open (calculated)</h3>" + chart(q["start"], [("without SteadyShot", "b", q["without"]), ("with SteadyShot", "a", q["left"])], "seconds", "µm"))
    for name, s in c.spectra.items():
        i = (s["f"] >= 1) & (s["f"] <= 0.48 * 2 * s["f"][-1])
        o.append(f"<h3>Shakes per second: {name}</h3>" + chart(s["f"][i], [("", "a", np.sqrt(s["P"][i]))], "shakes per second", f"{s['unit']} per √Hz", log=True))
    return "".join(o)


def reach(A, B, names):
    """How much of the time the sensor was how far out, for both sets."""
    top = max(float(np.percentile(c.r[c.good], 99.9)) * STEP_UM for c in A + B if c.has_place)
    wide = nice(top) / 5
    edges = np.arange(0, top + 2 * wide, wide)
    out = []
    for s in (A, B):
        v = np.concatenate([c.r[c.good] * STEP_UM for c in s if c.has_place])
        out.append(100 * np.histogram(v, edges)[0] / len(v))
    return f"<h3>How far out the sensor was asked to go (share of the time, in steps of {wide:.0f} µm)</h3>" + chart((edges[:-1] + edges[1:]) / 2, [(names[0], "a", out[0]), (names[1], "b", out[1])], "µm from the centre", "% of the time")


def table(rows, head):
    return "<table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>" + "".join("<tr>" + "".join(f"<td{' class=how' if i == 2 and len(head) == 3 else ''}>{html.escape(str(v))}</td>" for i, v in enumerate(r)) + "</tr>" for r in rows) + "</table>"


NOTE = ("Measured: read straight from the file, or converted to other units. Calculated: worked out from it with a simple model; a guide, not a promise. "
        "\"Picture runs\" is how far the picture slides on the sensor while a shutter of that length would be open, without movement that goes on for more than about 4 seconds; half of it is one stop. It comes from the video recording: photos use another path with another limit, so it does not tell how sharp a photo gets.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="*", type=pathlib.Path)
    p.add_argument("--compare", nargs=2, type=pathlib.Path)
    p.add_argument("--names", nargs=2, default=None)
    p.add_argument("--out", type=pathlib.Path, default=pathlib.Path("ibis_report_out"))
    a = p.parse_args()
    if bool(a.files) == bool(a.compare):
        p.error("give files, or --compare with two files or folders")
    bad = 0

    def load(paths):
        nonlocal bad
        out = []
        for f in mg.logs_in(paths):
            try:
                out.append(Clip(f))
            except (OSError, ValueError) as e:
                print(f"{f.name}: skipped ({e})", file=sys.stderr)
                bad = 1
        return out
    now = f"{datetime.datetime.now():%d %b %Y, %H:%M}"
    text, page = [], []
    if a.compare:
        names = a.names or [q.stem for q in a.compare]
        if names[0] == names[1]:
            names = [f"{names[0]} (first)", f"{names[1]} (second)"]
        A, B = load([a.compare[0]]), load([a.compare[1]])
        if not A or not B:
            sys.exit("One of the two has no usable .MLG file.")
        rows, warn = compare(A, B, names)
        title = f"{names[0]} against {names[1]}"
        text += [title, now, ""] + [f"! {w}" for w in warn] + [""]
        for q in [("", *names, "Difference")] + rows:
            parts = [textwrap.wrap(str(v), n) or [""] for v, n in zip(q, (40, 24, 24, 48))]
            text += ["".join(f"{(v[i] if i < len(v) else ''):<{n}}" for v, n in zip(parts, (42, 26, 26, 48))).rstrip() for i in range(max(map(len, parts)))]
        text.append("")
        page.append("".join(f'<p class="warn">{html.escape(w)}</p>' for w in warn) + table(rows, ("", *map(html.escape, names), "Difference")) + (reach(A, B, names) if all(any(c.has_place for c in q) for q in (A, B)) else ""))
        x = [t for t, _ in SPANS]
        clips = A + B
    else:
        clips, title = load(a.files), "What the stabiliser did"
        if not clips:
            sys.exit("No usable .MLG file there.")
        text += [title, now, ""]
    for c in clips:
        rows = c.rows()
        text += [c.name, "  " + c.short()] + [f"  {r[0] + ':':<52}{r[1]}  [{r[2]}]" for r in rows] + [""]
        page.append(f"<h2>{html.escape(c.name)}</h2><p>{html.escape(c.short())}</p>" + table(rows, ("", "", "How we know")) + pictures(c))
    text.append(NOTE)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.txt").write_text("\n".join(text) + "\n")
    (a.out / "report.html").write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{html.escape(title)}</title><style>{CSS}</style><h1>{html.escape(title)}</h1><p class="soft">{now}</p>{"".join(page)}<p class="soft">{NOTE}</p><div class="tip"></div><script>{JS}</script></html>')
    print("\n".join(text))
    print(f"\n-> {(a.out / 'report.html').resolve()}")
    sys.exit(bad)


if __name__ == "__main__":
    main()
