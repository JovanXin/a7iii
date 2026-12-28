#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""photo_motion_read.py FILE.PHM ...   what the sensor did in each photo (files of the mod Photo Motion, card folder MOTION).
  --settings   also list where the camera's settings of the chip differ from the stored copy
  --csv        also write FILE_1.csv ... : every place and turning speed around each photo
  --mlg SEC    the files are .MLG of Motion Log with Test data: take stretches of SEC seconds of the clip as if they were photos
Needs numpy. Places in steps of 0.183 thousandths of a millimetre; up/down and left/right as the chip names them."""
import math, pathlib, statistics, struct, sys
import numpy as np
STEP = 1000 / 256 / 21.33                      # um, 0.1831 (notes/travel.md; earlier notes used 0.1805)
PX = STEP / (35600 / 6000)                     # pixels of a 24 megapixel photo per step
FINE_LATE = 0.003                              # s: the fine gyroscope's value is so much older than the packet it comes in (notes/drafts/gyro_rate.md section 4)
STILL = -22 / 16.4, 27 / 16.4                  # degrees a second: the main gyroscope of this camera at rest, 26 Dec (tools/motion)
GYRO, FINE = 16.4, 16.4 * 5.45                 # steps per degree a second
SECOND = (0x3C, 0x34, 0x4C, 0x56)              # packets 0..3 (id 5..8): second place of the fast record
MM16 = 16, 128, 560, 1040, 2560, 3200, 4800, 8000, 16000                    # focal lengths of the lens table, mm x 16
SONY_TABLE, SONY_K = bytes.fromhex("01 09 26 37 5a 6c 62 3c 3d"), 1340       # x 10 um; 1340 = 0.30 degrees
LAB = pathlib.Path(__file__).resolve().parents[3]
HEAD, SLOT = struct.Struct("<16I"), struct.Struct("<I8B2H2BH3I6HIH9sx128s")


class Slot:
    __slots__ = ("t", "which", "ring", "prepared", "exposing", "silent", "capturing", "rec", "late", "places", "expo", "kind", "kind_sent", "state", "seq", "count", "path", "um_live", "um_table", "um_expo", "focal", "um_lens1", "um_lens2", "lens", "k", "table", "data", "nr")
    def __init__(s, v):
        for n, x in zip(s.__slots__, v): setattr(s, n, x)
    def s16(s, at): return struct.unpack_from(">h", s.data, at)[0]
    def u16(s, at): return struct.unpack_from(">H", s.data, at)[0]
    @property
    def expo_on(s): return bool(s.exposing and not s.prepared)


class File:
    def __init__(s, b, name=""):
        s.name = name
        if b[:4] != b"PHM1" or len(b) < 64: raise ValueError("not a file of Photo Motion")
        _, hb, s.version, nset, n, size, s.clock, s.saved, s.photos, s.torn, s.full, s.looks, s.gap, s.begin, s.over, s.number = HEAD.unpack_from(b)
        if s.version != 1 or size != SLOT.size: raise ValueError("another version of the file")
        at, s.pages = hb, {}
        for _ in range(nset):
            if at + 272 > len(b): break
            pg, sent, va, listed = struct.unpack_from("<4I", b, at); s.pages[pg, sent] = (va, listed, b[at + 16:at + 272]); at += 272
        have = max(0, (len(b) - at) // size); s.short = have < n; s.slots = []; last = add = 0
        for i in range(min(n, have)):
            p = Slot(SLOT.unpack_from(b, at + i * size)); t = p.t
            if i and t + add < last - (1 << 31): add += 1 << 32           # the camera's clock starts again after 71 minutes
            p.t = last = t + add; s.slots.append(p)
        s.slots = in_order(s.slots)


def from_mlg(b):
    """The whole packets of a Motion Log clip (Test data) as slots without words."""
    start, n_pic, n = struct.unpack_from("<3I", b, 4); dumps, = struct.unpack_from("<I", b, 124); at = start + n
    if len(b) == at + dumps * 136: P = [(t, w & 0xFF, d) for t, w, d in struct.iter_unpack("<II128s", b[at:])]
    else:                                                                    # the first version of the files: Motion Log's own reader
        sys.path.insert(0, str(LAB / "tools/motion"))
        try: from motion_gyroflow import Log
        except ImportError: raise ValueError("not this layout")
        P = [(round(t * 1e6) + 1000000, w, d) for t, w, d in Log(b).packets]
    return in_order([Slot((t, w, *[0] * 23, b"", d)) for t, w, d in P])


def in_order(slots):
    """One look can find several new packets; the mod writes them down as 0, 1, 2, 3. They came in the order that goes on from the last one."""
    out, last, i = [], None, 0
    while i < len(slots):
        j = i + 1
        while j < len(slots) and slots[j].t == slots[i].t and slots[j].which < 4 and slots[i].which < 4: j += 1
        g = slots[i:j]
        if g[0].which < 4:
            if last is None:
                have = {p.which for p in g}; last = next((x - 1) % 4 for x in range(4) if x in have and ((x - 1) % 4 not in have or len(have) == 4))
            g.sort(key=lambda p: (p.which - last - 1) % 4); last = g[-1].which
        out += g; i = j
    return out


def beat(slots):
    """Even times for the packets: a look sees one up to 10 ms (or more) late, the chip's own beat is regular. Seconds, NaN for slots without packet."""
    pk = [(i, p) for i, p in enumerate(slots) if p.which < 4]
    out = np.full(len(slots), np.nan)
    if len(pk) < 9: return out, 60.0
    t = np.array([p.t for _, p in pk]) / 1e6; best = None
    for rate in (59.94, 50.0, 47.952):
        q = 1 / rate / 4; k = [0]; o = t[0]
        for n in range(1, len(pk)):
            step = (pk[n][1].which - pk[n - 1][1].which) % 4 or 4
            # a packet lies there for one picture (4 q), so it cannot be seen later than that: anything longer means lost ones between
            k.append(k[-1] + step + 4 * max(0, math.floor(((t[n] - o) / q - k[-1] - step - .4) / 4))); o = min(o + 2e-6, t[n] - k[-1] * q)
        e = t - np.array(k) * q; s = float(np.ptp(np.convolve(e, np.ones(9) / 9, "valid")))
        if best is None or s < best[0]: best = (s, rate, np.array(k) * q, e)
    _, rate, kq, e = best
    low = np.array([np.min(e[max(0, i - 60):i + 61]) for i in range(len(e))])
    for (i, p), v, n in zip(pk, kq + low, kq * rate * 4): out[i] = v; p.nr = round(n)
    return out, rate


def fast(slots, T):
    """The chip's own record, made only around a photo: rows (time, wanted up, wanted side, turn, sensor A, sensor B, side, fine up, fine side, step of
    the release). 500 a second, fewer in long exposures. A lost packet starts a new piece; the marks in the last two words say how the words belong together."""
    runs, prev = [], None
    for p, t in zip(slots, T):
        if p.which > 3: continue
        a, b, sec = p.data[4], p.data[5], SECOND[p.which]
        if 6 + 2 * a > 0x30 or sec + 2 * b > 0x7A: continue
        w = struct.unpack_from(f">{a}h", p.data, 6) + struct.unpack_from(f">{b}h", p.data, sec)
        joined = prev is not None and (p.which - prev[0]) % 4 == 1 and t - prev[1] < 0.0075
        prev = (p.which, t)
        if not w and (not runs or not runs[-1][0] or runs[-1][2]):
            if runs and runs[-1][0]: runs[-1][2] = True
            if not runs or runs[-1][0]: runs.append([[], [], False])
            continue
        if not runs or not joined and runs[-1][0]: runs.append([[], [], False])
        runs[-1][0].extend(w); runs[-1][1].append((len(runs[-1][0]), t))
    rows = []
    for w, marks, _ in runs:
        best = (0, 0, 0)
        for o in range(8):
            r = [w[i:i + 8] for i in range(o, len(w) - 7, 8)]
            if not r: continue
            div = statistics.mode(x[7] & 15 for x in r)
            good = sum((x[7] & 15) == div and 1 <= (x[6] & 15) <= 7 and (x[6] & 15) != 6 for x in r) if div in (1, 2, 4, 8) else 0
            still = sum(abs(a[k] - b[k]) < 60 * div for a, b in zip(r, r[1:]) for k in (0, 1)) / 2
            best = max(best, ((good + still) / 2 / len(r), -o, div))
        if best[0] < 0.9: continue
        o, div = -best[1], best[2]; dt = 0.002 * div; n = (len(w) - o) // 8
        t0 = min(t - ((m - o) // 8 - 1) * dt for m, t in marks if m - o >= 8) if n else 0      # the newest record of a packet is the freshest
        x = np.array(w[o:o + 8 * n], int).reshape(-1, 8); at = t0 + np.arange(n) * dt; g = (x[:, 6:] >> 4) / FINE
        g = np.c_[np.interp(at + FINE_LATE, at, g[:, 0]), np.interp(at + FINE_LATE, at, g[:, 1])] if n else g
        rows += list(np.c_[at, x[:, :6], g, x[:, 6] & 15, np.full(n, dt)])
    return np.array(rows, float).reshape(-1, 11)


PULLS = 0.3, 2.6                               # per second: what the photo values 6 and 4 mean by the code, and live view's in the centre (notes/photo_pull.md)
def follow(t, P, w, focal, gain):
    """Fits: place = f x (turned angle x focal length x Sony's gain byte) - pull x (sum of place x time) + drift. Per axis (f, error, pull, error) or None.
    A column with the speed itself takes up some ms of difference between the two clocks. A short photo cannot show the pull: when its error is over 1 per second, f is fitted with both PULLS, what that changes goes into its error, and
    the pull is None."""
    if len(t) < 12 or t[-1] - t[0] < 0.05: return [None, None]
    out = []; d = np.diff(t)
    I = lambda v: np.concatenate([[0], np.cumsum((v[1:] + v[:-1]) / 2 * d)])
    def fit(X, y):
        """(value, error) of the columns; None when they cannot be told apart."""
        sc = np.abs(X).max(0) + 1e-9
        if np.linalg.cond(X / sc) > 1e6: return None
        c = np.linalg.lstsq(X / sc, y, rcond=None)[0]; e = y - X / sc @ c; r = np.corrcoef(e[1:], e[:-1])[0, 1] if e.std() > 1e-9 else 0
        n = max(5.0, len(t) * (1 - max(r, 0)) / (1 + max(r, 0)))              # neighbours are not independent
        Z = X / sc; s = np.sqrt(np.diag(np.linalg.inv(Z.T @ Z)) * (e @ e) / n)
        return c / sc, s / sc
    for a in (0, 1):
        G = math.pi / 180 * focal * 1000 / STEP * (gain[a] / 0x8000 or .953); X = np.c_[G * I(w[:, a]), -I(P[:, a]), t - t[0], np.ones(len(t)), G * w[:, a]]; q = fit(X, P[:, a])
        if q and q[1][1] < 1: out.append((q[0][0], q[1][0], q[0][1], q[1][1])); continue
        two = [fit(X[:, (0, 2, 3, 4)], P[:, a] - k * X[:, 1]) for k in PULLS]
        out.append((( two[0][0][0] + two[1][0][0]) / 2, math.hypot(max(x[1][0] for x in two), (two[0][0][0] - two[1][0][0]) / 2), None, None) if all(two) else None)
    return out


def exposures(slots, T):
    """[(first look with "exposing", first look without, slot)] from the camera's words."""
    out, now = [], None
    for p in slots:
        key = (p.seq, p.count) if p.expo_on else None
        if now and key != now[0]: out.append((now[1], p.t / 1e6, now[2])); now = None
        if key and not now: now = (key, p.t / 1e6, p)
    if now: out.append((now[1], None, now[2]))
    return out


class Photo: pass


def analyse(slots, T, F, t0, t1, expo_time=None, lead=None, step4=True):
    """The numbers for one photo between t0 and t1 (seconds)."""
    r = Photo(); r.t0, r.t1 = t0, t1
    K = [(t, p) for t, p in zip(T, slots) if p.which < 4]; t = np.array([x[0] for x in K]); one = [p for _, p in K]
    if not len(t): r.none = True; return r
    W = np.array([(p.s16(0x7A), p.s16(0x7C)) for p in one], float); R = np.array([(p.s16(0x30), p.s16(0x32)) for p in one], float)
    six = [(a, p) for a, p in K if p.which == 1]; eight = [(a, p) for a, p in K if p.which == 3]
    if not np.any((t >= t0) & (t <= t1)) and np.any(np.abs(t - t0) < .01): t0 = t1 = t[np.argmin(np.abs(t - t0))]      # shorter than the pause between two packets
    r.none = not np.any((t >= t0) & (t <= t1)); r.at = lambda x: int(np.argmin(np.abs(t - x)))
    free = lambda p, at: 0x34 + 2 * p.data[5] <= at            # not covered by the fast record
    ok = [(a, p) for a, p in six if free(p, 0x34)] or [(a, p) for a, p in six]
    if ok: q = min(ok, key=lambda x: abs(x[0] - t0))[1]; r.focal, r.limit, r.gain = q.u16(0x34) / 16, q.u16(0x36) * 1000 / 256 / STEP, (q.u16(0x3A), q.u16(0x3C))
    else: r.focal, r.limit, r.gain = 0, 0, (0, 0)
    pull = lambda lo, hi: sorted({tuple((65536 - p.u16(o)) & 0xFFFF for o in (0x40, 0x42, 0x44, 0x46)) for a, p in six if lo <= a <= hi and free(p, 0x48)})
    r.pull_before, r.pull_in = pull(t0 - 2, t0 - .05), pull(t0, t1)
    lead = lead or t0
    flag = lambda lo, hi: [float(np.mean(x)) if x else None for x in ([p.data[at] >> 1 & 1 for a, p in eight if lo <= a <= hi] for at in (0x45, 0x3F))]
    r.pan_before, r.pan_in = flag(lead - 1, lead), flag(t0, max(t1, t0 + .017))         # chip 0x11208, 0x11209 (notes/photo_pull.md)
    c = [p.nr for a, p in K if lead - 1 <= a <= t1 + .3]; r.lost = c[-1] - c[0] + 1 - len(c) if c else 0
    b = (t >= lead - .3) & (t < lead); r.before = R[b].mean(0) if b.any() else None; r.start = R[r.at(t0)] if not r.none else None; r.release = R[r.at(lead)]; q = (t < lead) & (t > lead - .05); r.pressed = W[q].mean(0) if q.any() else W[r.at(lead)]
    inn = (t >= t0) & (t <= t1); r.n = int(inn.sum()); r.R, r.W, r.t = R, W, t
    if not r.none:
        r.end = R[inn][-1]; w = one[r.at(t0)]; r.um = w
        r.live = w.um_live / STEP or r.limit; r.expo = w.um_expo / STEP; r.step4 = step4
        r.use = r.expo if r.expo and step4 else r.live                      # the chip takes the exposure limit in step 4 only (chip 0x511c)
        far = np.hypot(*W[inn].T); share = lambda x, lim: float(np.mean(x >= .98 * lim)) if lim and len(x) else 0.0
        b1 = (t >= lead - 1) & (t < lead); r.limit_part, r.live_part = share(far, r.use), share(np.hypot(*W[b1].T), r.live); r.far = float(np.hypot(*R[inn].T).max())
        r.verdict = verdict(r)
    f = F[(F[:, 0] >= t0 - .001) & (F[:, 0] <= t1 + .001)] if len(F) else F
    r.used = "the 500/s record" if len(f) >= 12 else "the 240/s places and 60/s turning"
    if len(f) >= 12 and len(f) * f[0, 10] > .7 * (t1 - t0): r.clip = bool(np.any(np.abs(f[:, 7:9]) > 22)); r.fit = follow(f[:, 0], f[:, 1:3], f[:, 7:9], r.focal, r.gain)
    elif len(eight) > 5:
        r.used = "the 240/s places and 60/s turning"; r.clip = False; et = np.array([a for a, _ in eight]); g = np.array([(p.s16(0x2A), p.s16(0x2C)) for _, p in eight]) / GYRO; m = (t >= t0) & (t <= t1)
        r.fit = follow(t[m], W[m], np.c_[np.interp(t[m], et, g[:, 0]), np.interp(t[m], et, g[:, 1])], r.focal, r.gain)
    else: r.fit, r.clip = [None, None], False
    return r


def verdict(r):
    if r.before is None: return "not known (nothing recorded before it)"
    a, b = math.hypot(*r.before), math.hypot(*r.start)
    if a < 60: return f"cannot tell: it was near the centre already ({a:.0f} steps)"
    if b < .25 * a: return f"YES: {a:.0f} steps away before the release, {b:.0f} at the start"
    if b < .6 * a: return f"PARTLY: {a:.0f} steps away before the release, {b:.0f} at the start"
    return f"NO: {a:.0f} steps away before the release, {b:.0f} at the start"


def sec(x): return f"1/{1 / x:.0f} s" if x < .4 else f"{x:.1f} s"
KIND = {1: "centres the sensor", 2: "holds the sensor where it is", 3: "goes on stabilising"}
def before_it(r):
    """What the wanted place did just before step 4 (500/s record), against the camera's own choice. Off centre at the press, or it proves nothing."""
    said = f"the camera chose kind {r.word.kind} ({KIND.get(r.word.kind, 'unknown')}), told the chip {r.word.kind_sent}"
    if r.none or r.release is None: return said
    three = r.fast[r.fast[:, 9] < 4] if len(r.fast) else r.fast; three = three[-min(len(three), max(4, int(.03 / three[0, 10]))):] if len(three) else three
    off = math.hypot(*r.pressed)
    if len(three) < 4 or not r.four: return said + "; seen: cannot tell from the chip's record (no entries just before step 4)"
    w = three[:, 1:3]; seen = 1 if not w.any() else 2 if not np.ptp(w, axis=0).any() else 3
    s = said + f"; seen in the last {len(three)} entries before step 4: " + {1: "wanted place exactly 0,0 = kind 1", 2: f"wanted place constant at {w[0, 0]:.0f},{w[0, 1]:.0f} = kind 2", 3: "wanted place moving = kind 3"}[seen]
    if off < 100: return s + f". THIS PHOTO CANNOT TELL: the sensor was only {off:.0f} steps off centre at the press"
    return s + f". PROVEN by this photo (it was {off:.0f} steps off centre at the press)" + ("" if seen == r.word.kind else ", AND IT DISAGREES with the camera's choice")


def lens_table(table, mm16):
    """Sony's lens table at this focal length x 16, um, as the camera works it out (av-cam 0x63d22f84): straight lines, cut down to whole tens."""
    if mm16 < MM16[0]: return 10 * table[0]
    if mm16 >= MM16[8]: return 10 * table[8]
    i = next(i for i in range(1, 9) if mm16 < MM16[i]); d = 8 * (MM16[i] - MM16[i - 1])
    return 10 * (table[i - 1] + ((table[i] - table[i - 1]) * (((mm16 - MM16[i - 1]) * 2048 + d // 2) // d) >> 8))


def in_force(p):
    """Whose limits were in force: the lens table (exposure) and K (live view, video), against Sony's own and against what the camera made of them."""
    now, sony = lens_table(p.table, p.focal), lens_table(SONY_TABLE, p.focal); same = p.table == SONY_TABLE
    a = "Exposure: Sony's own lens table" if same else f"Exposure: CHANGED lens table {p.table.hex(' ')} (Sony's: {SONY_TABLE.hex(' ')})"
    a += f"; it gives {now} um at {p.focal / 16:.0f} mm" + ("" if same else f", Sony's {sony} um") + f"; the camera worked with {p.um_expo} um"
    if p.um_expo == now: a += "" if same else ": the change IS in force" if now != sony else ": no difference at this focal length"
    elif not same and p.um_expo == sony: a += ": the change is NOT in force"
    elif p.um_expo > now and p.um_expo == p.um_table: a += ": more than the table, so the lens itself allows it"
    else: a += ": NOT what the table gives (another lens kind or rule)"
    k = p.focal * p.k >> 12
    b = ("Live view: Sony's own K 1340" if p.k == SONY_K else f"Live view: CHANGED K {p.k} (Sony's: {SONY_K})") + f"; {p.k / SONY_K * .3:.2f} degrees = {k} um at {p.focal / 16:.0f} mm; the camera worked with {p.um_live} um"
    if p.um_live != k: b += ": held lower by Sony's other caps (500 um, the lens)" if p.um_live < k else ": MORE than K gives"
    return [a, b]


def peak(t, V, t0, t1, T):
    """How far V (two columns) moves inside an exposure of T seconds, the worst one between t0 and t1 (a silent photo is read out line by line):
    peak to peak of both axes together, then of each."""
    T = min(T or 9e9, t1 - t0); best = (-1.0, 0.0, 0.0)
    for a in np.arange(t0, max(t0, t1 - T) + 1e-6, .002):
        x = np.unique(np.r_[np.linspace(a, a + T, 17), t[(t >= a) & (t <= a + T)]]); v = [float(np.ptp(np.interp(x, t, V[:, k]))) for k in (0, 1)]; best = max(best, (math.hypot(*v), *v))
    return best


def swing(t, E, lo, hi):
    """The strongest swing of E between 17 and 28 a second: (size peak to peak, swings a second)."""
    m = (t >= lo) & (t <= hi); x = t[m] - lo; best = (9e99, None)
    if m.sum() < 30 or x[-1] - x[0] < .15: return None
    for hz in np.arange(17, 28.1, .5):
        X = np.c_[np.ones(len(x)), x, x * x, np.cos(6.28319 * hz * x), np.sin(6.28319 * hz * x)]; c = np.linalg.lstsq(X, E[m], rcond=None)[0]; e = float(((E[m] - X @ c) ** 2).sum())
        best = min(best, (e, (2 * math.sqrt(float((c[3:] ** 2).sum())), float(hz))))
    return best[1]


def steadiness(r, rest):
    """Pixels: how far the sensor strayed from its wanted place inside the exposure, what was left over against the gyroscope, and what it did before."""
    r.stray = r.left = r.bare = r.swing = r.eve = r.jump = None; r.left_no = "no motion data"
    if r.none: return
    t, E, F = r.t, (r.R - r.W) * PX, r.fast; T, t0, t1 = r.want, r.t0, max(r.t1, r.t0 + 1e-4); n = int(((t >= t0) & (t <= t1)).sum()); near = F[(F[:, 0] > t0 - .02) & (F[:, 0] < t1 + .02)] if len(F) else F
    whole = len(near) > 3 and near[0, 0] <= t0 + .003 and near[-1, 0] >= t1 - near[-1, 10] - .003 and np.diff(near[:, 0]).max() < 2.5 * near[0, 10]
    if n >= 3: r.stray, r.nstray = peak(t, E, t0, t1, T), f"{n} readings"
    elif whole: r.stray, r.nstray = peak(near[:, 0], np.c_[(near[:, 4] + near[:, 5]) / 2 - near[:, 1], near[:, 6] - near[:, 2]] * PX, t0, t1, T), "the 500/s record"
    k = math.pi / 180 * r.focal * 1000 / STEP * PX                     # pixels per degree, plain geometry (without Sony's gain byte)
    if not whole: r.left_no = "the 500/s record does not cover the exposure"
    elif not rest: r.left_no = "the gyroscope's rest value is not known (add a recording with the camera on a table, or of 8 s and more aimed at one thing)"
    elif np.abs(near[:, 7:9]).max() > 21: r.left_no = "the fine gyroscope was at its end"
    else:
        g = near[:, 7:9] - rest[0]; X = np.vstack([[0, 0], np.cumsum((g[1:] + g[:-1]) / 2 * np.diff(near[:, 0])[:, None], 0)]) * k; x = near[:, 0]; R = np.c_[np.interp(x, t, r.R[:, 0]), np.interp(x, t, r.R[:, 1])] * PX
        r.left, r.bare, r.left_err = peak(x, X - R, t0, t1, T), peak(x, X, t0, t1, T), rest[1] * min(T or 9e9, t1 - t0) * k
    lead = r.rel or t0; r.swing = swing(t, E, lead - .3, lead)
    z = np.flatnonzero(~r.W.any(1) & (t <= t0 + .002) & (t >= lead - .05)); d = np.hypot(*r.W.T); now = 0.0
    if len(z) and r.word.kind == 1 or len(z) > 2:
        j = z[-1]
        while j and not r.W[j].any(): j -= 1                           # the last wanted place that was not 0,0
        a = r.W[max(0, j - 14):j + 1]; a = a[np.argmax(np.hypot(*a.T))]; tz = t[j + 1]; b = (t >= tz - .001) & (t <= max(t0, tz + .001)); e = r.R[b] * PX; far = np.hypot(*e.T); s = e @ (a / (np.hypot(*a) + 1e-9)); out = np.flatnonzero(far > 1); now = tz
        r.jump = dict(steps=float(np.hypot(*a)), ago=t0 - tz, past=max(0.0, -float(s.min())), at=float(far[-1]), settled=None if len(out) and out[-1] == len(far) - 1 else float(t[b][out[-1] + 1] - tz) if len(out) else 0.0)
    lo = max(t0 - .045, now + .012); m = (t >= lo) & (t <= t0)
    if m.sum() >= 4: r.eve = (peak(t, E, lo, t0, None)[0], t0 - lo)


def steady_lines(r):
    L = []
    if r.stray: L.append(f"  Straying in the exposure (real minus wanted place): {r.stray[0]:.1f} px peak to peak (up/down {r.stray[1]:.1f}, left/right {r.stray[2]:.1f}; {r.nstray})")
    else: L.append("  Straying in the exposure: not known (too few readings)")
    if r.left and r.left_err < 2: L.append(f"  Left over against the gyroscope: {r.left[0]:.1f} px peak to peak (+-{r.left_err:.1f}); without the stabiliser {r.bare[0]:.1f} px")
    else: L.append("  Left over against the gyroscope: cannot be worked out: " + (r.left_no if not r.left else f"the rest value is too uncertain (+-{r.left_err:.0f} px)"))
    if r.jump: j = r.jump; L.append(f"  Jump to the centre: from {j['steps']:.0f} steps ({j['steps'] * PX:.0f} px) away, {j['ago'] * 1000:.0f} ms before the exposure; the sensor went {j['past']:.1f} px past the centre and " + ("was NOT within 1 px yet" if j["settled"] is None else f"stayed within 1 px after {j['settled'] * 1000:.0f} ms") + f"; {j['at']:.1f} px off when the exposure began")
    L.append("  Swing of the sensor: " + (f"{r.swing[0]:.1f} px peak to peak at {r.swing[1]:.0f} a second in the 0.3 s before the release" if r.swing else "before the release not known") + (f"; {r.eve[0]:.1f} px in the last {r.eve[1] * 1000:.0f} ms before the exposure: " + ("A SWING WAS RUNNING when it began" if r.eve[0] >= 1.5 else "quiet when it began") if r.eve else "; no time between the jump and the exposure to tell"))
    return L


def gyro_rest(files):
    """What the fine gyroscope shows when the camera does not turn: {file: ((up/down, left/right), error, how)} in degrees a second.
    Best from a recording with the camera on a table. Else the average over a file: whoever aims at one thing does not turn on the whole."""
    still, mean, out = [], {}, {}
    for f in files:
        T, _ = beat(f.slots); e = [(t, p) for t, p in zip(T, f.slots) if p.which == 3 and 6 + 2 * p.data[4] <= 0x0C]
        if len(e) < 30: continue
        t = np.array([a for a, _ in e]); g = np.array([(p.s16(0x0C), p.s16(0x0E)) for _, p in e]) / FINE; m = np.array([(p.s16(0x2A), p.s16(0x2C)) for _, p in e]) / GYRO
        ok = np.zeros(len(t), bool)
        for i in range(0, len(t) - 29, 10):
            if g[i:i + 30].std(0).max() < .2 and t[i + 29] - t[i] < .7: ok[i:i + 30] = True
        if ok.sum() >= 60: still.append((f.clock, g[ok].mean(0)))
        d = np.diff(t); area = lambda v: ((v[1:] + v[:-1]) / 2 * d[:, None]).sum(0)
        mean[f] = (t[-1] - t[0], area(g), area(m))
    for f in files:
        if still: c, g = min(still, key=lambda x: abs(x[0] - f.clock)); out[f] = (g, .1, "from a recording with the camera still"); continue
        for some, how in (([f], "the average over this file"), (list(files), "the average over all files")):
            q = [mean[x] for x in some if x in mean]; long = sum(x[0] for x in q)
            if long < 8: continue
            if np.abs(sum(x[2] for x in q) / long - STILL).max() < 1: out[f] = (sum(x[1] for x in q) / long, 2 * math.sqrt(len(q)) / long, how + ", if you kept aiming at one thing")
            break
    return out


def place(v): return f"up/down {v[0]:+.0f}, left/right {v[1]:+.0f} steps ({math.hypot(*v) * STEP:.0f} um from the centre)"


def tell(r):
    L = []
    if r.none: return ["  NO MOTION DATA during this photo: the packets stood still"]
    L += [f"  Before the release: {place(r.before)}" if r.before is not None else "  Before the release: nothing recorded", f"  Start of exposure:  {place(r.start)}", f"  End of exposure:    {place(r.end)}", f"  Moved to the centre before the exposure: {r.verdict}"]
    v = []
    for n, q in zip(("up/down", "left/right"), r.fit):
        if r.limit_part > .1: v.append(f"{n} at the limit too long to tell")
        elif not q or q[1] > .15: v.append(f"{n} too little movement or too short to tell")
        else: v.append(f"{n} {q[0]:.2f} (+-{q[1]:.2f}), " + (f"pull {q[2]:.1f} (+-{q[3]:.1f}) per second" if q[3] else "pull: too short to tell"))
    L += [f"  Following (1 = all of it; from {r.used}): " + "; ".join(v) + ("; THE FINE GYROSCOPE WAS AT ITS END" if r.clip else "")]
    say = lambda x: ", ".join(f"first {a} {b} second {c} {d}" for a, b, c, d in x) or "covered by the fast record"
    pan = lambda x: "not known" if x[0] is None else f"up/down {100 * x[0]:.0f} %, left/right {100 * x[1]:.0f} % of the time"
    L += [f"  Pull values of the photo channel (6 = 0.18, 4 = 0.12 per second by the code): before {say(r.pull_before)}; during {say(r.pull_in)}; gain {r.gain[0]:04x} {r.gain[1]:04x}",
          f"  Sony's pan flag set: before {pan(r.pan_before)}; during {pan(r.pan_in)}"]
    u = r.um; mm = u.focal / 16; deg = lambda steps: f"{steps:.0f} steps = {steps * STEP:.0f} um" + (f" = {math.degrees(math.atan(steps * STEP / 1000 / (mm or r.focal))):.2f} degrees" if mm or r.focal else "")
    L += [f"  Limit in the exposure: {deg(r.use)} ({'the exposure limit' if r.expo and r.step4 else 'the LIVE VIEW limit, because the chip never said it was exposing' if r.expo else 'from the packets'}); farthest {r.far:.0f} steps; at the limit {100 * r.limit_part:.0f} % of the exposure",
          f"  Limit before it (live view): {deg(r.live)}; at the limit {100 * r.live_part:.0f} % of the last second"]
    if u.table: L += ["  " + x for x in in_force(u)] + [f"  Lens: {mm:.0f} mm, kind {u.lens}, its own limits {u.um_lens1} and {u.um_lens2} um; the packets say {r.limit * STEP:.0f} um"]
    if r.lost > 0: L.append(f"  {r.lost} packets are missing between 1 s before and 0.3 s after")
    return L


def photos(f, rest=None):
    """All photos of a file: list of analyse() results with the words added. rest: gyro_rest() of this file."""
    T, rate = beat(f.slots); F = fast(f.slots, T); out = []; ex = exposures(f.slots, T)
    for i, (a, b, p) in enumerate(ex):
        b = b if b is not None else f.slots[-1].t / 1e6; nxt = ex[i + 1][0] - .03 if i + 1 < len(ex) else b + .3; prv = ex[i - 1][1] + .03 if i else 0
        rel = [q.t / 1e6 for q in f.slots if q.prepared and q.exposing and prv - .031 <= q.t / 1e6 < a]
        g = F[(F[:, 0] > (rel[0] if rel else a) - .03) & (F[:, 0] < min(b + .1, nxt))] if len(F) else F; four = g[g[:, 9] == 4] if len(g) else g
        want = 2 ** ((0x1000 - p.expo) / 256) if p.expo else None; four_s = len(four) * float(four[0, 10]) if len(four) else 0
        steps = [int(x) for j, x in enumerate(g[:, 9]) if not j or g[j - 1, 9] != x] if len(g) else []
        trust = four_s and (not want or .8 * want - .012 < four_s < 1.25 * want + .012)
        t0, t1 = (four[0, 0], four[-1, 0]) if trust else (a, b)
        r = analyse(f.slots, T, F, t0, t1, want, min(rel) if rel else None, bool(four_s) or not len(g))
        r.want, r.window, r.steps, r.four, r.trust, r.word, r.rel, r.nfast, r.fast = want, b - a, steps, four_s, trust, p, rel[0] if rel else None, len(g), g
        r.places = max((q.places for q in f.slots if q.expo_on and (q.seq, q.count) == (p.seq, p.count)), default=0); steadiness(r, rest); out.append(r)
        c = int(f.clock - (f.saved - a * 1e6) / 1e6) % 86400; r.when = f"{c // 3600:02d}:{c // 60 % 60:02d}:{c % 60:02d}"
        r.shutter = "silent" if p.silent else "mechanical" if 1 in steps else "electronic first curtain" if steps and steps[0] == 3 else "mechanical or electronic first curtain"
    f.rate = rate; return out


def report(f, rest=None, P=None):
    L = [f"{f.name}: {f.photos} photo(s), {sum(p.which < 4 for p in f.slots)} packets" + (", INCOMPLETE FILE (a photo began while it was written: the next file has it all)" if f.short else "") + (f", MEMORY FULL: {f.full} packets missing at the end" if f.full else "")]
    if not f.slots: return L[0] + ("\n  Settings only." if not f.short else "")
    P = photos(f, rest) if P is None else P
    if len(f.slots) > 1: L[0] += f", clock {f.rate:g}/s, longest pause {f.gap / 1000:.0f} ms"
    if rest: L.append(f"  Rest value of the fine gyroscope: {rest[0][0]:+.2f} {rest[0][1]:+.2f} degrees a second (+-{rest[1]:.2f}), {rest[2]}")
    for i, r in enumerate(P):
        w = r.word; L.append(f"Photo {i + 1} at {r.when} (release {w.seq}, number {w.count}): " + (f"set to {sec(r.want)}" if r.want else "shutter time not known") + f", {r.shutter.upper() if w.silent else r.shutter}; the camera said 'exposing' for {r.window * 1000:.0f} ms (looked at every 10 ms)")
        L += steady_lines(r)
        L.append("  Chip's fast record: " + (f"{r.nfast} entries, release steps {' '.join(map(str, r.steps))}, step 4 (exposing) {r.four * 1000:.0f} ms" if r.nfast else "none") + ("" if r.trust else "; step 4 is missing or does not fit: times from the camera's words, some ms off"))
        L += tell(r); L.append("  Before the exposure: " + before_it(r))
    if not P: L.append("  No exposure seen in the camera's words.")
    if len(P) > 1: L.append(ranking(P))
    return "\n".join(L)


def ranking(P):
    """The photos of one file from steadiest to least steady: by what was left over against the gyroscope when that is known for all, else by the straying."""
    full = all(r.left and r.left_err < 2 for r in P); q = [((r.left if full else r.stray)[0], i + 1) for i, r in enumerate(P) if (r.left if full else r.stray)]
    return f"STEADIEST FIRST ({'left over against the gyroscope' if full else 'straying of the sensor only'}, px): " + ", ".join(f"photo {i} ({v:.1f})" for v, i in sorted(q)) + "".join(f"; photo {i + 1} not known" for i, r in enumerate(P) if not (r.left if full else r.stray))


def series(names, all_):
    """One line per file, to compare series (shutter kinds, hand or table)."""
    L = ["", "All series:"]
    for n, P in zip(names, all_):
        a = np.array([r.stray[0] for r in P if r.stray]); b = np.array([r.left[0] for r in P if r.left and r.left_err < 2]); e = np.array([r.eve[0] for r in P if r.eve])
        if len(a): L.append(f"  {n}: {len(P)} photo(s), {'/'.join(sorted({sec(r.want) if r.want else '?' for r in P}))}, {'/'.join(sorted({r.shutter for r in P}))}: straying middle {np.median(a):.1f} px, worst {a.max():.1f}, over 3 px {int((a > 3).sum())} of {len(a)}" + (f"; left over middle {np.median(b):.1f}, worst {b.max():.1f}" if len(b) else "") + (f"; swing running at the start {int((e >= 1.5).sum())} of {len(e)}" if len(e) else ""))
    return "\n".join(L) if len(L) > 3 else ""


def settings(f, stored=None):
    L = []
    for pg in (4, 5, 6, 16):
        if (pg, 0) not in f.pages: continue
        (va, listed, a), (_, _, b) = f.pages[pg, 0], f.pages[pg, 1]; d = [i for i in range(256) if a[i] != b[i]]
        L.append(f"  Page {pg} at {va:#x}" + ("" if va == listed else f" (THE CAMERA'S LIST SAYS {listed:#x}: do not trust this page)") + f": {len(d)} bytes differ from what was sent" + (": " + " ".join(f"+{i:02x} {a[i]:02x}/{b[i]:02x}" for i in d[:16]) if d else ""))
        if stored and pg in stored:
            d = [i for i in range(256) if a[i] != stored[pg][i]]; L.append(f"    against the stored copy: " + (" ".join(f"+{i:02x} {a[i]:02x} (stored {stored[pg][i]:02x})" for i in d[:24]) + (" ..." if len(d) > 24 else "") if d else "the same"))
    if (6, 0) in f.pages: L.append("  Page 6 +30..3f: " + f.pages[6, 0][2][0x30:0x40].hex(" "))
    if (16, 0) in f.pages: L.append("  Page 16 +b0..bf: " + f.pages[16, 0][2][0xB0:0xC0].hex(" "))
    if (0x100, 0) in f.pages:
        a, m = f.pages[0x100, 0][2], f.pages[0x101, 0][2]
        L.append(f"  Centring before a photo (notes/recentre.md): 0x0460eb80 = {a[0x54]:02x} (stored 02), 0x0467ffcd = {f.pages[5, 0][2][0x76]:02x} (stored 02)")
        L.append(f"    0x046171e6 = {m[0xc0:0xca].hex(' ')} (stored 68 4e 69 4f 0b 35 37 38 50 51), 0x046171f6 = {m[0xd0:0xda].hex(' ')} (stored 33 33 33 33 22 22 22 22 22 22)")
    if (0x102, 0) in f.pages:
        a, m = f.pages[0x102, 0][2], f.pages[0x103, 0][2]; k, = struct.unpack_from("<H", m, 0x1C); xs = struct.unpack_from("<9I", a, 12)
        L.append(f"  Lens table for the exposure, 0x04702ee4: {a[:9].hex(' ')} x 10 um at {' '.join(f'{x / 16:g}' for x in xs)} mm" + (" (Sony's own)" if a[:9] == SONY_TABLE and xs == MM16 else f" (CHANGED; Sony's: {SONY_TABLE.hex(' ')})"))
        L.append(f"  K for live view and video, 0x04614aba: {k}" + (" (Sony's own, 0.30 degrees)" if k == SONY_K else f" (CHANGED; Sony's: {SONY_K})") + f"; item 0xf0024: {m[:0x28].hex(' ')}")
    if (4, 0) in f.pages:
        p = f.pages[4, 0][2]; u = lambda o: struct.unpack_from(">H", p, o)[0] & 0x7FFF
        L.append("  Chip's stop (page 4 +7e..85, worked out as chip 0xc67e does): usual " + "/".join(str(u(0x7E) - 4 * (p[0x83] >> 4) - 16 * (q >> 4)) for q in (0, p[0x82], p[0x84], p[0x85])) + ", mode 3x " + "/".join(str(u(0x80) - 4 * (p[0x83] & 15) - 16 * (q & 15)) for q in (0, p[0x82], p[0x84], p[0x85])) + " for release kinds 0/3/1/other (1/256 mm: 384 = 1.5 mm)")
        L.append(f"    its bytes: +35 {p[0x35]:02x}, +7e..85 {p[0x7e:0x86].hex(' ')}, +91 {p[0x91]:02x}; as sent: " + (lambda q: f"+35 {q[0x35]:02x}, +7e..85 {q[0x7e:0x86].hex(' ')}, +91 {q[0x91]:02x}")(f.pages[4, 1][2]))
    return "\n".join(L)


def main():
    a = sys.argv[1:]; mlg = float(a.pop(a.index("--mlg") + 1)) if "--mlg" in a else None; names = [x for x in a if not x.startswith("--")]
    if not names: sys.exit(__doc__)
    stored = None
    if "--settings" in a:
        lab = LAB / "t/gyro_rate"
        if (lab / "bk.py").exists(): sys.path.insert(0, str(lab)); import bk; stored = {p: bk.item(0x170000 + p)[1] for p in (4, 5, 6, 16)}
    files, done = [], []
    for n in names if not mlg else []:
        try: files.append(File(pathlib.Path(n).read_bytes(), pathlib.Path(n).name))
        except ValueError as e: print(f"{n}: {e}")
    rests = gyro_rest([f for f in files if f.slots])
    for n in names if mlg else files:
        try:
            if mlg:
                b = pathlib.Path(n).read_bytes()
                S = from_mlg(b); T, rate = beat(S); print(f"{n}: {len(S)} packets, clock {rate:g}/s"); t = np.nanmin(T) + 1
                while t + mlg < np.nanmax(T): print(f" from {t - np.nanmin(T):.1f} s"); print("\n".join(tell(analyse(S, T, np.zeros((0, 11)), t, t + mlg)))); t += max(2.0, 2 * mlg)
                continue
            f = n; P = photos(f, rests.get(f)) if f.slots else []; print(report(f, rests.get(f), P)); done += [(f.name, P)] if P else []
            if "--settings" in a or not f.slots: print(settings(f, stored))
            if "--csv" in a and f.slots:
                for i, r in enumerate(P):
                    if r.none: continue
                    with open(next(x for x in names if pathlib.Path(x).name == f.name).rsplit(".", 1)[0] + f"_{i + 1}.csv", "w") as o:
                        o.write("source,seconds_from_start,wanted_up,wanted_side,real_up,real_side,speed_up,speed_side,release_step\n")
                        for t, w, q in zip(r.t, r.W, r.R): o.write(f"240,{t - r.t0:.5f},{w[0]:.0f},{w[1]:.0f},{q[0]:.0f},{q[1]:.0f},,,\n")
                        for x in r.fast: o.write(f"fast,{x[0] - r.t0:.5f},{x[1]:.0f},{x[2]:.0f},{(x[4] + x[5]) / 2:.1f},{x[6]:.0f},{x[7]:.3f},{x[8]:.3f},{x[9]:.0f}\n")
        except ValueError as e: print(f"{n}: {e}")
    print(series(*zip(*done)) if done else "", end="\n" if len(done) > 1 else "")
if __name__ == "__main__": main()
