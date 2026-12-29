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
KIND = {0: -1.65, 1: -0.07, 2: -0.02, 3: 0.0}              # where the packets of a picture end, in records after its last one (two clips)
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
        """One clock for the whole recording where that works (667/s), else piece by piece."""
        self.not_dated, self.how = 0, "one clock"
        runs = self.one_clock() if self.mode == 2 else []
        if not runs:
            self.how, runs = "piece by piece", self.by_pieces()
        return runs

    # ---- one clock for the whole recording (667/s) ----
    # A record is 8 words: up/down, left/right, A, B, ?, tilt, 8, ?.  A, B and 8 stay the same all the time, so every packet shows
    # by itself with which word of a record it begins.  And the chip fills its packets by a steady clock: the packet of place s ends
    # at record floor(rate x s + b), b one number per kind of packet.  Together: which record each packet holds, also after a gap.
    EDGE = 0.04                                           # part of a picture; as in among()

    def columns(self):
        """The three constant words and their columns, from the packets themselves: [(column, value)] or None."""
        words = [v for _, w, v in self.parts if w == 2 and len(v) >= 16]      # this kind ends with a whole record
        if len(words) < 20:
            return None
        last = [v[-8:] for v in words]
        const = [(c, last[len(last) // 2][c]) for c in (2, 3, 6) if len({v[c] for v in last}) == 1]
        return const if len(const) == 3 and len({v for _, v in const}) == 3 else None

    @staticmethod
    def rows_of(at, got):
        """The words as rows of records; only records whose up/down, left/right and tilt are all there."""
        table = {}
        for k in at:
            for j, x in enumerate(got[k][1]):
                r, c = divmod(at[k] + j, 8)
                table.setdefault(r, [None] * 8)[c] = x
        return {r: x for r, x in table.items() if None not in (x[0], x[1], x[5])}

    def picture_at(self, x, column):
        """The picture's own number (60/s), read between the pictures along a smooth curve."""
        n = math.floor(x)
        if not hasattr(self, "by_number"):
            self.by_number = dict(zip(self.number, self.pics))
        p = [self.by_number.get(m) for m in (n - 1, n, n + 1, n + 2)]
        if p[1] is None or p[2] is None:
            return 1e6
        q1, q2, u = p[1][column], p[2][column], x - n
        q0, q3 = p[0][column] if p[0] else q1, p[3][column] if p[3] else q2
        return q1 + 0.5 * u * (q2 - q0 + u * (2 * q0 - 5 * q1 + 4 * q2 - q3 + u * (3 * (q1 - q2) + q3 - q0)))

    def fit_pictures(self, table, rate, b3):
        """Where the pictures' own numbers sit among the records: readings of the same chip, so they fit nearly exactly somewhere.
        (how far off, records later than the end of the picture's last packet, swapped?, sign, sign)"""
        pics = dict(zip(self.number, self.pics))
        best = None
        for swap in (0, 1):
            for su in (1, -1):
                for ss in (1, -1):
                    for d in range(-60, 121):          # quarters of a record
                        e, m = 0.0, 0
                        for n, p in list(pics.items())[::3]:
                            x = rate * n + b3 + d / 4
                            j = math.floor(x)
                            q, z = table.get(j), table.get(j + 1)
                            if q and z:
                                u = x - j
                                e += min(60, abs(su * (q[swap] * (1 - u) + z[swap] * u) - p[mg.UP]))
                                e += min(60, abs(ss * (q[1 - swap] * (1 - u) + z[1 - swap] * u) - p[mg.SIDE]))
                                m += 1
                        if m > len(pics) / 6 and (best is None or e / m < best[0]):
                            best = (e / m, d / 4, swap, su, ss)
        if best is None or best[0] > 12:
            return None
        return best

    def one_clock(self):
        const = self.columns()
        if not const:
            return []
        const = dict(const)

        def begins(v):
            fit = [c for c in range(8) if all(x == const[(j + c) % 8] for j, x in enumerate(v) if (j + c) % 8 in const)]
            return fit[0] if len(fit) == 1 and len(v) >= 9 else None
        self.words_in = sum(len(v) for *_, v in self.parts)
        # Which place each packet has.  It is the newest of its kind when seen, so it is less than one picture old: the time leaves one
        # place, or two within EDGE of the moment when the next one comes.
        sure, open_, self.unread = {}, [], 0
        for s, w, v in self.parts:
            if not v:
                continue
            c = begins(v)
            if c is None:
                self.unread += len(v)
                continue
            y = (s - self.start) / self.step - mg.WHEN[w]
            n = math.floor(y)
            can = [m for m in (n - 1, n, n + 1) if m - self.EDGE <= y <= m + 1 + self.EDGE and m >= 0]
            (open_ if len(can) > 1 else sure.setdefault(4 * can[0] + round(4 * mg.WHEN[w]), []) if can else []).append((can, round(4 * mg.WHEN[w]), c, v) if len(can) > 1 else (c, v))
        for k in [k for k, r in sure.items() if len(r) > 1]:              # two packets claim one place: neither is certain by its time
            for c, v in sure.pop(k):
                n = k // 4
                open_.append(([m for m in (n - 1, n, n + 1) if m >= 0], k % 4, c, v))
        got = {k: r[0] for k, r in sure.items()}
        places_sure = set(got)
        # The clock, from the longest piece without a gap outwards.
        rate = PER_S[2] * self.beat
        pieces, last = [], None
        for k in sorted(places_sure):
            if last is None or k != last + 1 or (pieces[-1][-1][2] + len(pieces[-1][-1][3])) % 8 != got[k][0]:
                pieces.append([])
            pieces[-1].append((k, k % 4, *got[k]))
            last = k
        if not pieces:
            return []
        long = max(pieces, key=len)
        if len(long) < 16:
            return []
        at, end = {}, long[0][2]
        for k, _, c, v in long:
            at[k] = end                                   # number of the first word, counted from a whole record
            end += len(v)

        def ends(k):
            return (at[k] + len(got[k][1])) / 8

        def clock(keys):
            """b per kind of packet, and the rate. The ends are rounded down to whole records, so what is left over is spread evenly
            over one record and its mean is what counts. The rate by the clock of the clip is right to a few millionths (both clips);
            a long recording measures it itself."""
            r = rate
            for _ in range(8 if max(keys) - min(keys) > 960 else 1):
                e = {w: [ends(k) - r * k / 4 for k in keys if k % 4 == w] for w in range(4)}
                base = statistics.mean(x - KIND[w] for w in e for x in e[w])
                b = {w: statistics.mean(e[w]) if len(e[w]) > 100 else base + KIND[w] for w in e}
                if max(keys) - min(keys) > 960:
                    x = [(k / 4, ends(k) - r * k / 4 - b[k % 4]) for k in keys]
                    mx = statistics.mean(p for p, _ in x)
                    r += sum((p - mx) * q for p, q in x) / sum((p - mx) ** 2 for p, _ in x)
            return r, b
        rate, b = clock(list(at))
        self.spread, again = 0.0, []
        for side in (1, -1):
            todo = sorted((k for k in got if k not in at and (k > long[-1][0]) == (side > 0)), reverse=side < 0)
            for i, k in enumerate(todo):
                c, v = got[k]
                want = 8 * (rate * k / 4 + b[k % 4]) - len(v)
                first = round((want - c) / 8) * 8 + c
                off = (first - want) / 8
                ok = [first + 8 * d for d in (-1, 0, 1) if abs(off + d) <= 0.56]
                if len(ok) > 1:                           # on the edge between two records: a neighbour tells
                    ok = [o for o in ok if k - 1 in at and at[k - 1] + len(got[k - 1][1]) == o or k + 1 in at and o + len(v) == at[k + 1]] or ok
                clash = k - 1 in at and at[k - 1] + len(got[k - 1][1]) != ok[0] if ok else True
                clash = clash or (k + 1 in at and ok and ok[0] + len(v) != at[k + 1])
                if len(ok) != 1 or clash:
                    again.append((k, c, v))
                    continue
                at[k] = ok[0]
                self.spread = max(self.spread, abs((ok[0] - want) / 8))
                if i % 25 == 24 or i < 100 and i % 5 == 4:
                    rate, b = clock(sorted(at, key=lambda q: abs(q - k))[:900])
        for k, c, v in again:                             # does not fit the clock there: its place is open again
            del got[k]
            open_.append(([m for m in (k // 4 - 1, k // 4, k // 4 + 1) if m >= 0], k % 4, c, v))
        rate, b = clock(list(at))
        self.records_per_picture, self.packet_ends = rate, b
        raw = self.rows_of(at, got)
        fit = self.fit_pictures(raw, rate, b.get(3, 0.0))
        if fit is None:
            return []
        self.fits = fit
        zero = b.get(3, 0.0) + fit[1]
        _, _, swap, su, ss = fit

        def begin(k, c, v):
            """The first word of a packet that begins with column c, if it has place k; None if the clock does not allow it."""
            want = 8 * (rate * k / 4 + b[k % 4]) - len(v)
            first = round((want - c) / 8) * 8 + c
            return first if abs(first - want) / 8 <= 0.56 else None

        def off(first, v):
            """How far its up/down and left/right are from the pictures' own numbers, in steps."""
            e = []
            for j, x in enumerate(v):
                rec, c = divmod(first + j, 8)
                if c < 2:
                    row = mg.UP if c == swap else mg.SIDE
                    e.append(abs((su if row == mg.UP else ss) * x - self.picture_at((rec - zero) / rate, row)))
            return statistics.mean(e) if e else 1e9
        # Now the packets whose time leaves more than one place: what they hold has to tell, clearly, or they stay out.
        self.by_time, self.by_content = len(at), 0
        usual = statistics.median(off(at[k], got[k][1]) for k in list(at)[::7])
        while True:
            found = []
            for q in open_:
                can, w, c, v = q
                tries = []
                for m in can:
                    k = 4 * m + w
                    if k in got:
                        continue
                    o = begin(k, c, v)
                    joins = o is not None and all([k - 1 not in at or at[k - 1] + len(got[k - 1][1]) == o, k + 1 not in at or at[k + 1] == o + len(v)])
                    if joins:
                        tries.append((off(o, v), k, o))
                tries.sort()
                others = [p for p in open_ if p is not q and p[1] == w and set(p[0]) & set(can)]
                if tries and tries[0][0] <= 4 * usual + 6 and (tries[1][0] > 2 * tries[0][0] + 4 if len(tries) > 1 else not others or tries[0][0] < 2 * usual + 2):
                    found.append((tries[0], q))
            if not found:
                break
            (_, k, o), q = min(found, key=lambda x: x[0])
            at[k], got[k] = o, (q[2], q[3])
            open_ = [p for p in open_ if p is not q]
            self.by_content += 1
        # The same question to all the others: does a packet fit much better one picture earlier or later?
        self.moved, gone = [], 0
        for k in list(at):
            c, v = got[k]
            e = off(at[k], v)
            for d in (-4, 4):
                o = begin(k + d, c, v)
                if k + d not in at and o is not None and e > 4 * usual + 6 and off(o, v) < e / 3:
                    self.moved.append(k / 4)
                    o = begin(k + d, c, v)
                    if all([k + d - 1 not in at or at[k + d - 1] + len(got[k + d - 1][1]) == o, k + d + 1 not in at or at[k + d + 1] == o + len(v)]):
                        at[k + d], got[k + d] = o, (c, v)
                    else:
                        gone += len(v)
                    del at[k], got[k]
                    break
        table = {r: (su * x[swap], ss * x[1 - swap], x[5]) for r, x in self.rows_of(at, got).items()}
        self.table, self.zero = table, zero
        self.at, self.got = at, got
        self.not_dated = gone + sum(len(q[3]) for q in open_) + self.unread
        out = []
        for r in sorted(table):
            if not out or r != out[-1][-1] + 1:
                out.append([])
            out[-1].append(r)
        first = min(at) / 4 - 0.5
        runs = []
        for rows in out:
            rows = [r for r in rows if (r - zero) / rate >= first]
            if rows:
                runs.append(([(r - zero) / rate for r in rows], *([table[r][c] for r in rows] for c in (0, 1, 2))))
        self.left_out, self.short = self.not_dated, 0
        return runs

    def by_pieces(self):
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
