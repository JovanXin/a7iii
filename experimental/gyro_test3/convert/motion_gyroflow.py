#!/usr/bin/env python3
"""Turn the files of the Motion Log mod (MOTION/C0012.MLG on the memory card) into .gcsv files for Gyroflow.

  motion_gyroflow.py FILE.MLG [more files or folders]     writes C0012.gcsv next to each file and says what is in it
  --clips FOLDER     put each .gcsv next to the clip of the same name instead (found anywhere below FOLDER)
  --camera-only      only how the camera turned, without what the stabilised sensor took out (for comparing)

A .gcsv holds how the PICTURE moved: the camera's turning, less what SteadyShot had already taken out. So clips fit with
SteadyShot on as well as off.  Only the Python standard library is needed.
"""
# Written for the mod Motion Log (dev/src/motion_log). GPL-3.0-only, like the mod.
import argparse
import math
import pathlib
import struct
import sys

HEAD = struct.Struct("<11I64sBBH12sI")          # the 128 bytes at the start of the file (struct head in motion_log.c)
PIC = struct.Struct("<Ihhhhhh")                 # first version: time in microseconds, then Sony's list (the columns below)
RAW = struct.Struct("<IhhhH")
FIRST, SECOND = 0x31474C4D, 0x32474C4D          # "MLG1", "MLG2"

# Columns of Log.pics; column 0 is the time in seconds. The axes, as seen from behind the camera: x to the right, y down, z
# forward; a positive speed turns like a right-handed screw. V = up/down, H = left/right.
UP, SIDE, TILT, FOCAL, PLACE_V, PLACE_H, RATE = range(1, 8)

# Measured on a real A7 III (26 Dec 2026, two clips, 1080p at 60 pictures per second), against the movement of the picture and
# against the camera's own gravity sensor; both give the same scale:
STEP = math.radians(1 / 17.8)                   # turning speed up/down and left/right: radians per second for one step
TILT_STEP = STEP * 43 / 108                     # tilt: Sony's own factors for the three axes are 108, 108 and 43
PLACE_MM = 0.000186                             # place of the stabilised sensor: millimetres for one step (it stops at 938)
TURN_STEP = math.radians(0.000222)              # turn of the sensor
AXES = math.radians(-1.15)                      # the turning sensor sits this much turned about the lens (both clips: -1.25 and -1.06)
LENS = 1.07                                     # the picture is as large as with a lens this much longer than Sony's number
GRAVITY = 16384                                 # steps of the gravity sensor for 1 g
STILL = -22.0, 27.0                             # what up/down and left/right show when that camera is still (another one may differ)
# Seconds: these numbers are of so much later than the turning speed that has the same place in the file.
PLACE_LATE, TILT_LATE, TURN_LATE, LIST_PLACE_LATE = 0.0017, 0.0026, -0.0064, 0.0042
CLIP_LATE = 0.1                                 # the first picture of the clip comes after the first one in the file: 0.17 s in one clip, 0.02 s in the other

# The stabiliser sends four packets for every picture. When each one comes, in parts of a picture after the list has it:
WHEN = {3: 0.0, 0: 0.25, 1: 0.5, 2: 0.75}
FIELDS = {0: (0x30, 0x32, 0x3A), 1: (0x30, 0x32, 0x4A, 0x5A, 0x5C, 0x5E), 2: (0x30, 0x32), 3: (0x30, 0x32, 0x0C, 0x0E)}
# 0x30, 0x32: where the sensor really is, V and H; 0x3a: its turn; 0x5a, 0x5c, 0x5e: gravity (left, down, forward).  Kept in the file, but
# not used: 0x4a, tilt once more, and 0x0c, 0x0e, up/down and left/right once more (3 ms before the list, 5.45 times finer, flat above
# 17 degrees per second).  On the first real clips they did not explain the movement of the picture any better than the list alone.


class Log:
    """One recording.  pics: a row for every picture.  number: counts them through, with gaps where one was missed.
    fast[k]: what packet k held: (place among the pictures, numbers in the order of FIELDS), 7.25 = a quarter after picture 7.
    packets: test data, whole packets as they came (seconds, which, 128 bytes)."""

    def __init__(self, data):
        if len(data) < HEAD.size:
            raise ValueError("too short")
        h = HEAD.unpack_from(data)
        if h[0] not in (FIRST, SECOND) or h[1] != HEAD.size or h[14] != 24:
            raise ValueError("not a Motion Log file")
        (kind, _, n_pic, n_raw, self.lost, self.t_rec, self.t_first, self.t_stop, self.clock, self.looks, self.gap,
         cal, self.sensor_on, _, _, clip, n_dump) = h
        middle = n_raw if kind == SECOND else n_pic * 24 + n_raw * 12
        if len(data) != HEAD.size + middle + n_dump * 136:
            raise ValueError("incomplete")
        self.version = 2 if kind == SECOND else 1
        self.clip = clip.split(b"\0")[0].decode("ascii", "replace")
        self.k, self.k_roll = struct.unpack_from("<HH", cal, 0x26)
        self.pics, self.raw, ring, seen = [], [], [], []               # seen: (seconds, which packet, its numbers)
        at = HEAD.size + middle
        self.packets = [(self.since(data, at + 136 * i), data[at + 136 * i + 4], data[at + 136 * i + 8:at + 136 * i + 136]) for i in range(n_dump)]
        if self.version == 2:
            self.second(data, HEAD.size, at, n_pic, ring, seen)
        else:
            self.first(data, n_pic, n_raw, ring)
        if not seen:                                                   # the first version kept them only in its test data
            seen = [(s, w, tuple(struct.unpack_from(">h", d, f)[0] for f in FIELDS[w])) for s, w, d in self.packets if w in FIELDS]
        self.length = max([self.pics[-1][0]] if self.pics else [0.0], default=0.0)
        self.length = max(self.length, wide(self.t_stop - self.t_rec, self.length))
        self.rate = self.pics[len(self.pics) // 2][RATE] if self.pics else 0        # what Sony says; 60 means 59.94
        self.count(ring)
        self.fast = self.among(seen) if self.pics else {}

    def since(self, data, at):
        """Seconds since the recording began. The camera counts microseconds in 32 bits, which start again after 71 minutes."""
        return wide(struct.unpack_from("<I", data, at)[0] - self.t_rec, getattr(self, "near", 0.0))

    def first(self, data, n_pic, n_raw, ring):
        for i in range(n_pic):
            p = HEAD.size + 24 * i
            self.near = self.since(data, p)
            self.pics.append((self.near, *PIC.unpack_from(data, p)[1:], data[p + 18]))
            ring.append(data[p + 16] & 15)
        self.near = 0.0
        for i in range(n_raw):
            p = HEAD.size + 24 * n_pic + 12 * i
            self.near = self.since(data, p)
            self.raw.append((self.near, *RAW.unpack_from(data, p)[1:]))

    def second(self, data, at, end, n_pic, ring, seen):
        """Motion Log 2: one entry for every look at the stabiliser, with everything that was new (put_look in motion_log.c)."""
        self.near = 0.0
        while at < end:
            s, k, what = self.since(data, at), data[at + 4], data[at + 5]
            self.near = max(self.near, s)
            at += 6
            for w in range(4):
                if what >> w & 1:
                    n = len(FIELDS[w])
                    seen.append((s, w, struct.unpack_from(f"<{n}h", data, at)))
                    at += 2 * n
            if what & 16:
                self.pics.append((s, *struct.unpack_from("<7h", data, at)))
                ring.append(k & 15)
                at += 14
        if at != end or len(self.pics) != n_pic:
            raise ValueError("damaged")

    def count(self, ring):
        """Number the pictures through, and find when they really came: the first one (start), and from one to the next (step).
        The mod looks 100 times per second, so it sees a picture up to 10 ms late, and never early."""
        t, self.number, older = [p[0] for p in self.pics], [], [0] * len(ring)
        for i in range(len(t) - 2, -1, -1):                            # found in one and the same look: each is a picture older than the next
            older[i] = older[i + 1] + 1 if t[i] == t[i + 1] else 0
        for i, k in enumerate(ring):                                   # Sony numbers them 0 to 15, again and again
            step = ((k - ring[i - 1]) & 15 or 16) if i else 0
            gone = (t[i] - t[i - 1]) * (self.rate or 60) - older[i] + older[i - 1] if i else 0
            self.number.append((self.number[-1] if i else 0) + step + (16 * max(0, round((gone - step) / 16)) if i else 0))
        n = self.number
        self.start, self.step = (t[0] if t else 0.0), 1 / (self.rate or 60)
        if len(n) > 1 and t[-1] > t[0]:
            a, b = sum(n) / len(n), sum(t) / len(t)
            self.step = sum((x - a) * (y - b) for x, y in zip(n, t)) / sum((x - a) ** 2 for x in n)
            late = sorted(y - x * self.step for x, y in zip(n, t))
            self.start = late[len(late) // 50]
        sure = {24: 1.001 / 24, 30: 1.001 / 30, 48: 1.001 / 48, 60: 1.001 / 60, 120: 1.001 / 120, 25: 1 / 25, 50: 1 / 50, 100: 1 / 100}.get(self.rate, self.step)
        self.beat = sure if abs(self.step / sure - 1) < 0.005 else self.step        # the same by the clock of the clip

    def among(self, seen):
        """Which picture each packet belongs to: packet k of picture n comes at n + WHEN[k] and is the newest of its kind until the
        next one.  The time says it, except close to such a moment.  Then the order does: no two packets of a kind belong to one
        picture.  After a long pause even that does not help, and the packet is left out (the curve goes on through the others)."""
        found, this, pause = {}, None, 9.0
        for s, w, v in seen:
            x = (s - self.start) / self.step
            if x != this:
                pause, this = 9.0 if this is None else x - this, x
            y = x - WHEN[w]
            if pause < 0.9 or abs(y - round(y)) > 0.04:
                found.setdefault(w, []).append([math.floor(y + 0.02), y, v])
        out = {}
        for w, rows in found.items():
            keep = []
            for i, (n, y, v) in enumerate(rows):
                if keep and n <= keep[-1][0]:                          # two for one picture: is the first one that of the picture before, or this one the next?
                    a = keep[-1]
                    first = a[1] - a[0] if len(keep) < 2 or keep[-2][0] < a[0] - 1 else 9
                    this = n + 1 - y if i + 1 == len(rows) or rows[i + 1][0] > n + 1 else 9
                    if min(first, this) > 0.3:
                        continue
                    if first < this:
                        a[0] -= 1
                    else:
                        n += 1
                keep.append([n, y, v])
            out[w] = [(n + WHEN[w], v) for n, _, v in keep if n >= 0]
        return out

    def series(self, what):
        """(places among the pictures, values) of: place_v, place_h (where the sensor really is), turn, gravity."""
        if what in ("place_v", "place_h"):
            i = what == "place_h"
            rows = sorted((x, v[i]) for part in self.fast.values() for x, v in part)
            if len(rows) < 2 * len(self.pics):                         # not kept for the whole clip: the place Sony asked for, once per picture
                late = (LIST_PLACE_LATE - PLACE_LATE) / self.step
                rows = [(n + late, p[PLACE_H if i else PLACE_V]) for n, p in zip(self.number, self.pics)]
        elif what == "turn":
            rows = [(x, v[2]) for x, v in self.fast.get(0, [])]
        else:
            rows = [(x, v[3:6]) for x, v in self.fast.get(1, [])]
        return [r[0] for r in rows], [r[1] for r in rows]


def wide(microseconds, near):
    """Microseconds that were cut to 32 bits: the time nearest to `near` seconds, in seconds."""
    d = (microseconds - round(near * 1e6)) & 0xFFFFFFFF
    return near + (d - (1 << 32) if d >= 1 << 31 else d) / 1e6


def smooth(where, values, wanted):
    """A smooth curve through the values (Catmull-Rom), read at rising places."""
    out, j, top = [], 0, len(where) - 1
    if top < 1:
        return [float(values[0]) if values else 0.0 for _ in wanted]
    for x in wanted:
        x = min(where[top], max(where[0], x))
        while j + 1 < top and where[j + 1] <= x:
            j += 1
        a, b, c, d = values[max(0, j - 1)], values[j], values[j + 1], values[min(top, j + 2)]
        u = (x - where[j]) / ((where[j + 1] - where[j]) or 1.0)
        out.append(b + 0.5 * u * (c - a + u * (2 * a - 5 * b + 4 * c - d + u * (3 * (b - c) + d - a))))
    return out


def resting(v, rate, typical):
    """What the gyroscope shows when the camera is still, at first sight: the middle value of the quietest second, and how far it may be off."""
    n = min(len(v), max(3, round(rate)))
    best = min(range(0, len(v) - n + 1, max(1, n // 4)), key=lambda i: max(v[i:i + n]) - min(v[i:i + n]))
    moved = max(v[best:best + n]) - min(v[best:best + n])
    if moved < 160:
        return sorted(v[best:best + n])[n // 2], 2.0 + moved / 6
    return (sum(v) / len(v), 60.0) if typical is None else (typical, 30.0)      # never still; tilt goes to and fro around its middle


def turn_by(m, a, b, c):
    """The 3 x 3 matrix m (rows), turned further by the small angles a, b, c about its own axes."""
    t = math.sqrt(a * a + b * b + c * c)
    s, k = (math.sin(t) / t, (1 - math.cos(t)) / (t * t)) if t > 1e-9 else (1.0, 0.5)
    r = ((1 - k * (b * b + c * c), k * a * b - s * c, k * a * c + s * b), (k * a * b + s * c, 1 - k * (a * a + c * c), k * b * c - s * a),
         (k * a * c - s * b, k * b * c + s * a, 1 - k * (a * a + b * b)))
    return [[p[0] * r[0][q] + p[1] * r[1][q] + p[2] * r[2][q] for q in range(3)] for p in m]


def solve(a, b):
    """x with a x = b (small, positive definite)."""
    a, n = [list(r) + [y] for r, y in zip(a, b)], len(b)
    for i in range(n):
        for k in range(i + 1, n):
            f = a[k][i] / a[i][i]
            for q in range(i, n + 1):
                a[k][q] -= f * a[i][q]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (a[i][n] - sum(a[i][q] * x[q] for q in range(i + 1, n))) / a[i][i]
    return x


def rests(log):
    """What the gyroscope shows when the camera is still: (places among the pictures, [up/down, left/right, tilt] at each).
    It wanders, tilt most of all: by 240 steps, 5 degrees per second, during the 16 s of the second real clip.  The gravity sensor
    tells by how much: while the camera turns, the true vertical has to stay where it is.  Without it: the quietest second."""
    rate = 1 / log.beat
    first = [resting([p[k] for p in log.pics], rate, t) for k, t in ((UP, STILL[0]), (SIDE, STILL[1]), (TILT, None))]
    where, g = log.series("gravity")
    every = max(1, round(rate / 30))
    places = [i * every for i in range(log.number[-1] // every + 1)]
    dt, count = every * log.beat, len(places)
    if len(g) < 0.8 * len(log.pics) or count * dt < 2:
        return [0.0], [[r for r, _ in first]]
    speed = [smooth(log.number, [p[k] for p in log.pics], places) for k in (UP, SIDE, TILT)]
    down = [smooth(where, [sign * v[k] / GRAVITY for v in g], places) for k, sign in ((0, -1), (1, 1), (2, 1))]
    size = [STEP * dt, STEP * dt, TILT_STEP * dt]
    may = [first[0][1], first[1][1], 60.0]                             # how far the truth may be from the first guess
    long = min(count, round(12 / dt))
    parts = max(1, round(2 * count / long) - 1)
    out, now = ([], []), [r for r, _ in first]
    for part in range(parts):
        a = round(part * (count - long) / max(1, parts - 1))
        mid, half = a + (long - 1) / 2, (long - 1) / 2
        start, slope = list(now), [0.0, 0.0, 0.0]
        change = [0.3 * long * dt, 0.3 * long * dt, 12.0 * long * dt]          # and how much it may change within one stretch
        weight = None
        for _ in range(3):
            m, c, d, rows = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]], [[0.0] * 3 for _ in range(3)], [[0.0] * 3 for _ in range(3)], []
            for i in range(a, a + long):
                x = (i - mid) / half
                m = turn_by(m, *((speed[k][i] - now[k] - slope[k] * x) * size[k] for k in range(3)))
                for q in range(3):
                    for k in range(3):
                        c[q][k] += m[q][k] * size[k]
                        d[q][k] += m[q][k] * size[k] * x
                if (i - a) % 4 == 3:
                    v = [down[k][i] for k in range(3)]
                    big = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) or 1e-9
                    rows.append(([sum(p[k] * v[k] for k in range(3)) / big for p in m], [list(q) for q in c], [list(q) for q in d], 1 / (1 + ((big - 1) / 0.05) ** 2)))
            weight = weight or [r[3] for r in rows]
            up = [sum(w * r[0][k] for w, r in zip(weight, rows)) for k in range(3)]
            big = math.sqrt(sum(v * v for v in up)) or 1e-9
            up = [v / big for v in up]
            # turned back into the world, gravity must not move: v = up + error of the mean + (c x rest + d x slope) x up
            h = [[0.0] * 9 for _ in range(9)]
            b = [0.0] * 9
            lines = []
            for (v, cc, dd, _), w in zip(rows, weight):
                for q in range(3):
                    e, f = (q + 1) % 3, (q + 2) % 3
                    line = [1.0 if k == q else 0.0 for k in range(3)] + [cc[e][k] * up[f] - cc[f][k] * up[e] for k in range(3)] + [dd[e][k] * up[f] - dd[f][k] * up[e] for k in range(3)]
                    lines.append((line, v[q] - up[q]))
                    for r in range(9):
                        b[r] += w * 100 * line[r] * (v[q] - up[q])            # 100 = 1 / 0.1^2: hand-held, gravity is off by 2 degrees for half a second at a time
                        for k in range(9):
                            h[r][k] += w * 100 * line[r] * line[k]
            for k in range(9):
                h[k][k] += 1.0 if k < 3 else may[k - 3] ** -2 if k < 6 else change[k - 6] ** -2
                b[k] += 0.0 if k < 3 else (start[k - 3] - now[k - 3]) * may[k - 3] ** -2 if k < 6 else -slope[k - 6] * change[k - 6] ** -2
            x = solve(h, b)
            now = [now[k] + x[3 + k] for k in range(3)]
            slope = [slope[k] + x[6 + k] for k in range(3)]
            left = [y - sum(p * q for p, q in zip(line, x)) for line, y in lines]
            weight = [r[3] / (1 + (sum(e * e for e in left[3 * i:3 * i + 3]) / 0.05 ** 2)) for i, r in enumerate(rows)]
        ends = ([mid - half] if part == 0 else []) + [mid] + ([mid + half] if part == parts - 1 else [])
        for e in ends:
            out[0].append(e * every)
            out[1].append([now[k] + slope[k] * (e - mid) / half for k in range(3)])
    return out


def line(where, values, wanted):
    """Straight lines through the values, read at rising places."""
    out, j = [], 0
    for x in wanted:
        while j + 2 < len(where) and where[j + 1] <= x:
            j += 1
        k = min(j + 1, len(where) - 1)
        u = min(1.0, max(0.0, (x - where[j]) / ((where[k] - where[j]) or 1.0)))
        out.append(values[j] * (1 - u) + values[k] * u)
    return out


def speeds(log, sensor=True, parts=4):
    """How fast the picture turned, `parts` times for every picture: rows of (seconds, up/down, left/right, tilt in radians per
    second, then the gravity sensor in g: right, down, forward, or nothing)."""
    grid = [i / parts for i in range(log.number[-1] * parts + 1)]
    where, still = rests(log)
    turn = []
    for k, size, late in ((UP, STEP, 0.0), (SIDE, STEP, 0.0), (TILT, TILT_STEP, TILT_LATE)):
        at = [x - late / log.beat for x in grid]
        turn.append([(v - r) * size for v, r in zip(smooth(log.number, [p[k] for p in log.pics], at), line(where, [r[k - UP] for r in still], at))])
    c, s = math.cos(AXES), math.sin(AXES)
    turn[0], turn[1] = [c * a - s * b for a, b in zip(*turn[:2])], [s * a + c * b for a, b in zip(*turn[:2])]
    if sensor:
        focal = [LENS * f if f > 0 else 1e9 for f in smooth(log.number, [p[FOCAL] for p in log.pics], grid)]
        for speed, what, size, back, lens in ((turn[0], "place_v", PLACE_MM, PLACE_LATE, True), (turn[1], "place_h", PLACE_MM, PLACE_LATE, True),
                                              (turn[2], "turn", TURN_STEP, TURN_LATE, False)):
            where, v = log.series(what)
            if len(v) < 2:
                continue
            place = smooth(where, v, [x - back / log.beat - 0.5 / parts for x in grid + [grid[-1] + 1 / parts]])
            for i in range(len(grid)):
                speed[i] -= (place[i + 1] - place[i]) * parts / log.beat * size / (focal[i] if lens else 1.0)
    rows = [[(x * log.beat) - CLIP_LATE, *t] for x, *t in zip(grid, *turn)]
    where, v = log.series("gravity")
    if len(v) > 0.8 * len(log.pics):
        for k, sign in ((0, -1), (1, 1), (2, 1)):
            for r, g in zip(rows, smooth(where, [a[k] for a in v], grid)):
                r.append(sign * g / GRAVITY)
    return rows


def turned(rows):
    """Angle about each axis over the whole recording, in degrees."""
    return [math.degrees(sum((b[0] - a[0]) * (a[k] + b[k]) / 2 for a, b in zip(rows, rows[1:]))) for k in (1, 2, 3)]


def gcsv(log, rows):
    """Gyroflow wants up, left, backwards as its three axes; the letters below say so for right, down, forward."""
    name, fine, more = log.clip or "clip", STEP / 16, len(rows[0]) > 4
    out = ["GYROFLOW IMU LOG", "version,1.3", "id,sony_a7m3_motion_log", "orientation,yxz", "vendor,Sony", f"videofilename,{name}.MP4",
           "tscale,0.000001", f"gscale,{fine:.12f}", f"ascale,{1 / GRAVITY:.12f}", "t,gx,gy,gz" + (",ax,ay,az" if more else "")]
    out += [",".join(str(round(x)) for x in (r[0] * 1e6, *(v / fine for v in r[1:4]), *(v * GRAVITY for v in r[4:]))) for r in rows]
    return "\n".join(out) + "\n"


def report(log, rows):
    say = [f"{log.clip or '(no clip name)'}: {log.length:.1f} s, {len(log.pics)} pictures ({1 / log.beat:.2f} per second)"]
    missed = (log.number[-1] + 1 - len(log.pics)) if log.pics else 0
    if missed:
        say.append(f"  {missed} pictures in between were missed and are filled in")
    if log.lost:
        say.append(f"  {log.lost} pictures did not fit into the memory and are missing at the end")
    if not any(any(p[1:4]) for p in log.pics):
        return "\n".join(say + ["  all numbers are zero: the stabiliser was off or did not answer"])
    fast = sum(len(v) for v in log.fast.values())
    if fast > 2 * len(log.pics):
        say.append(f"  place of the sensor: {fast / (len(log.pics) * log.beat):.0f} times per second")
    elif log.version == 2 or log.packets:
        say.append("  the fast numbers are missing, or cover only a part of the clip")
    on = max(max(p[k] for p in log.pics) - min(p[k] for p in log.pics) for k in (PLACE_V, PLACE_H)) > 8
    say.append("  SteadyShot was " + ("on: what it took out is allowed for" + ("" if log.fast.get(0) else ", except for tilt (not in this file)") if on else "off"))
    a = turned(rows)
    say.append(f"  the picture turned in all: up/down {a[0]:+.1f}, left/right {a[1]:+.1f}, tilt {a[2]:+.1f} degrees")
    return "\n".join(say)


def packets(log):
    """What the four packets of the stabiliser hold: how often each comes, and which 16-bit numbers in it move."""
    say = []
    for k in range(4):
        rows = [(t, struct.unpack(">64h", d)) for t, w, d in log.packets if w == k]
        steps = sorted(b[0] - a[0] for a, b in zip(rows, rows[1:]))
        say.append(f"  packet {k}: {len(rows)} kept" + (f", {steps[len(steps) // 2] * 1000:.2f} ms apart (middle value)" if steps else ""))
        for i in range(64):
            v = [r[1][i] for r in rows]
            if v and max(v) != min(v):
                say.append(f"    byte 0x{2 * i:02x}: {min(v)} .. {max(v)}, {len(set(v))} different values")
    return "\n".join(say)


def logs_in(paths):
    """The .MLG files that are meant: files as they are, folders searched through (not the Mac's own ._ files)."""
    return [f for q in paths for f in (sorted(x for x in q.rglob("*") if x.suffix.upper() == ".MLG" and not x.name.startswith("._")) if q.is_dir() else [q])]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", type=pathlib.Path)
    p.add_argument("--clips", type=pathlib.Path)
    p.add_argument("--camera-only", action="store_true")
    p.add_argument("--packets", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args()
    files = logs_in(a.files)
    if not files:
        sys.exit("No .MLG files there.")
    clips = {x.stem.upper(): x for x in a.clips.rglob("*") if x.suffix.upper() == ".MP4" and not x.name.startswith("._")} if a.clips else {}
    bad = 0
    for f in files:
        try:
            log = Log(f.read_bytes())
        except (OSError, ValueError) as e:
            print(f"{f.name}: skipped ({e})")
            bad += 1
            continue
        rows = speeds(log, not a.camera_only) if log.pics else []
        print(report(log, rows))
        if a.packets:
            print(packets(log))
        if not rows:
            print("  nothing to write")
            bad += 1
            continue
        to = clips.get(log.clip.upper(), f).with_suffix(".gcsv")
        if a.clips and log.clip.upper() not in clips:
            print(f"  no clip {log.clip}.MP4 below {a.clips}; written next to the log")
        try:
            to.write_text(gcsv(log, rows))
        except OSError as e:
            print(f"  not written: {e.strerror} ({to.parent}). Copy the .MLG file to the Mac first.")
            bad += 1
            continue
        print(f"  -> {to}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
