#!/usr/bin/env python3
"""Motion Log files with the chip's fast gyroscope record (setting "Gyro speed") -> .gcsv for Gyroflow.

  motion_gyroflow_fast.py FILE.MLG [more files or folders]      writes C0012.gcsv next to each file

Files without the fast record work too; they come out as with motion_gyroflow.py. Only the Python standard library is needed.
"""
# Uses motion_gyroflow.py (same folder, or tools/motion of the lab). GPL-3.0-only, like the mod.
import math
import pathlib
import statistics
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "tools/motion")]
import motion_gyroflow as mg                              # noqa: E402

SIZE, PER_S = {1: 2, 2: 8}, {1: 2000.0, 2: 2000 / 3}             # numbers in one record, records per second
WIN = 60                                                  # pictures in one stretch when the two clocks are compared


class Log(mg.Log):
    def __init__(self, data):
        self.mode = data[108] if len(data) > 108 else 0   # `fast` in struct head
        self.parts = []
        super().__init__(data)
        self.runs = self.line_up() if self.mode in SIZE and self.pics else []

    def second(self, data, at, end, n_pic, ring, seen):
        self.near = 0.0
        while at < end:
            s, k, what = self.since(data, at), data[at + 4], data[at + 5]
            self.near = max(self.near, s)
            at += 6
            new = [w for w in range(4) if what >> w & 1]
            for w in new:
                n = len(mg.FIELDS[w])
                seen.append((s, w, struct.unpack_from(f"<{n}h", data, at)))
                at += 2 * n
            if what & 32:
                for w in new:
                    n = data[at] + data[at + 1]
                    if w == 1 and data[at + 1] > 19:   # true 24p: the record reached over the gravity sensor's place (0x5a) in this packet
                        seen[:] = [q for q in seen if q[:2] != (s, 1)]
                    self.parts.append((s, w, struct.unpack_from(f"<{n}h", data, at + 2)))
                    at += 2 + 2 * n + (2 if w == 3 else 0)
            if what & 16:
                self.pics.append((s, *struct.unpack_from("<7h", data, at)))
                ring.append(k & 15)
                at += 14
        if at != end or len(self.pics) != n_pic:
            raise ValueError("damaged")

    def line_up(self):
        """The words of all packets as records with their place among the pictures. Every picture's own up/down and left/right are
        one of the chip's readings too, so they tell where in the stream each picture belongs, how the words are paired, which is
        which and with what sign. A lost packet starts a new run. Returns [(places, up/down, left/right, tilt or None)]."""
        size, stream = SIZE[self.mode], []
        for w, rows in self.among(self.parts).items():
            stream += [(round(4 * x), v) for x, v in rows]
        stream.sort()
        runs, last = [], None
        for i, v in stream:
            if not v and (last is None or i != last + 1 or not runs[-1][1]):
                if last is not None and i == last + 1 and runs and not runs[-1][1]:
                    runs.pop()
                last = None
                continue                                  # not switched on yet
            if last is None or i != last + 1:
                runs.append((i, [], []))
            last = i
            runs[-1][2].append((i, len(runs[-1][1])))     # words before this packet
            runs[-1][1].extend(v)
        pics = {n: (p[mg.UP], p[mg.SIDE]) for n, p in zip(self.number, self.pics)}
        step = PER_S[self.mode] * self.beat               # records per picture
        out, self.left_out, known, self.short = [], 0, [], 0
        for first, words, marks in sorted(runs, key=lambda r: -len(r[1])):     # the long ones first: they tell what the short ones cannot
            before = {i // 4: at for i, at in marks if i % 4 == 0}
            inside = [n for n in sorted(before) if n in pics]
            brief = len(inside) < 8
            if len(inside) < 3 or brief and not known:
                self.left_out += len(words)
                continue
            best, tried = None, {}
            usual = statistics.mode(k[1] for k in known) if brief else None
            lags = [k[2] for k in known]
            some = inside[:: max(1, len(inside) // 40)][:60] if len(inside) <= WIN else inside[len(inside) // 2: len(inside) // 2 + WIN]
            for o in range(size):
                a, b = words[o::size], words[o + 1::size]
                m = min(len(a), len(b))
                for swap in (0, 1):
                    for sa in (1, -1):
                        for sb in (1, -1):
                            if brief and (swap, sa, sb) != usual:
                                continue
                            for d in range(-int(24 * PER_S[self.mode] / 2000) - 3, int(60 * PER_S[self.mode] / 2000) + 4):
                                if brief and not min(lags) - 1 <= d <= max(lags) + 1:
                                    continue
                                e, c = 0, 0
                                for n in some:
                                    j = round(before[some[0]] / size + (n - some[0]) * step) + d
                                    if 0 <= j < m:
                                        p = pics[n]
                                        e += min(400, abs(sa * a[j] - p[swap])) + min(400, abs(sb * b[j] - p[1 - swap]))
                                        c += 1
                                if c > len(some) / 2:
                                    tried[o] = min(tried.get(o, 1e9), e / c)
                                if c > len(some) / 2 and (best is None or e / c < best[0]):
                                    best = (e / c, o, swap, sa, sb, d)
            sure = best and (not brief or best[0] <= 2 * max(k[0] for k in known) and min([e for o, e in tried.items() if o != best[1]], default=0) > 2 * best[0] + 4)
            if not sure:                                  # a short piece while the camera hardly moves fits in several ways
                self.left_out += len(words)
                continue
            _, o, swap, sa, sb, d = best
            if brief:
                self.short += 1
            else:
                known.append((best[0], (swap, sa, sb), d))
            a, b = [sa * v for v in words[o::size]], [sb * v for v in words[o + 1::size]]
            m = min(len(a), len(b))
            up, side = (b, a) if swap else (a, b)
            # the chip counts with its own clock: follow it from stretch to stretch, outwards from where it was found
            base, zero = before[some[0]] / size + d, some[0]
            at = {}
            groups = [inside[i:i + WIN] for i in range(0, len(inside), WIN)]
            if len(groups) > 1 and len(groups[-1]) < WIN // 2:
                groups[-2:] = [groups[-2] + groups[-1]]
            mid = min(range(len(groups)), key=lambda g: abs(groups[g][len(groups[g]) // 2] - some[len(some) // 2]))
            for order in (range(mid, len(groups)), range(mid - 1, -1, -1)):
                shift = at.get(mid, (0, 0.0))[1]
                for g in order:
                    score = []
                    for q in range(-8, 9):
                        e, c = 0, 0
                        for n in groups[g]:
                            x = base + (n - zero) * step + shift + q / 4
                            j = math.floor(x)
                            if 0 <= j < m - 1:
                                e += min(400, abs(up[j] - pics[n][0])) + min(400, abs(side[j] - pics[n][1]))
                                c += 1
                        if c:
                            score.append((e / c, abs(q), q))
                    if score:
                        low = min(score)[0]
                        same = [q for e, _, q in score if e <= low + 0.02 * (low + 1)]
                        shift += statistics.mean(same) / 4
                    at[g] = (statistics.mean(groups[g]), shift)
            keys = [at[g] for g in sorted(at)]
            where, off = [k[0] for k in keys], [k[1] for k in keys]
            slope = [(base + (n - zero) * step + v, n) for n, v in zip(where, off)]
            if len(slope) == 1:
                slope.append((slope[0][0] + step, slope[0][1] + 1))
            places, g = [], 0
            for j in range(m):                            # a reading is on average half a step old when the picture takes it
                while g + 2 < len(slope) and slope[g + 1][0] <= j:
                    g += 1
                (x0, n0), (x1, n1) = slope[g], slope[g + 1]
                places.append(n0 + (j + 0.5 - x0) * (n1 - n0) / (x1 - x0))
            tilt = words[o + 5::size][:m] if self.mode == 2 else None
            skip = next((j for j, x in enumerate(places) if x >= first / 4 - 0.5), 0)          # what lay in the chip from before
            keep = min(m, len(tilt)) if tilt else m
            out.append((places[skip:keep], up[skip:keep], side[skip:keep], tilt[skip:keep] if tilt else None))
        return sorted(out, key=lambda r: r[0][:1])


def speeds(log, sensor=True):
    """Like motion_gyroflow.speeds, with the fast readings in it."""
    if not log.runs:
        return mg.speeds(log, sensor)
    parts = round(PER_S[log.mode] * log.beat)
    rows = mg.speeds(log, sensor, parts)
    c, s = math.cos(mg.AXES), math.sin(mg.AXES)
    slow = {k: [p[k] for p in log.pics] for k in (mg.UP, mg.SIDE, mg.TILT)}
    for places, up, side, tilt in log.runs:
        a, b = math.ceil(places[0] * parts), min(len(rows) - 1, math.floor(places[-1] * parts))
        if b <= a:
            continue
        grid = [i / parts for i in range(max(0, a), b + 1)]
        more = [[f - v for f, v in zip(mg.line(places, fast, grid), mg.smooth(log.number, slow[k], grid))] for fast, k in ((up, mg.UP), (side, mg.SIDE))]
        for i, u, v in zip(range(max(0, a), b + 1), *more):          # what the 60 values per second did not show
            r = rows[i]
            r[1] += (c * u - s * v) * mg.STEP
            r[2] += (s * u + c * v) * mg.STEP
        if tilt:
            late = [x - mg.TILT_LATE / log.beat for x in grid]
            for i, f, v in zip(range(max(0, a), b + 1), mg.line(places, tilt, late), mg.smooth(log.number, slow[mg.TILT], late)):
                rows[i][3] += (f - v) * mg.TILT_STEP
    return rows


def report(log, rows):
    say = mg.report(log, rows)
    if log.mode in SIZE:
        n = sum(len(r[0]) for r in log.runs)
        full = (log.number[-1] + 1) * PER_S[log.mode] * log.beat if log.pics else 1
        say += f"\n  fast gyroscope: {PER_S[log.mode]:.0f} per second, for {min(100, 100 * n / full):.0f} % of the clip, in {len(log.runs)} piece(s)"
    return say


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    files, bad = mg.logs_in([pathlib.Path(a) for a in sys.argv[1:]]), 0
    for f in files:
        try:
            log = Log(f.read_bytes())
            if not log.pics:
                raise ValueError("no numbers in it")
            rows = speeds(log)
            f.with_suffix(".gcsv").write_text(mg.gcsv(log, rows))
            print(report(log, rows))
        except (OSError, ValueError) as e:
            print(f"{f.name}: skipped ({e})")
            bad = 1
    sys.exit(bad or (0 if files else "No .MLG files there."))


if __name__ == "__main__":
    main()
