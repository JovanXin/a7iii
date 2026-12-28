"""Made-up recordings for the tests: a camera whose movement is known, the files that Motion Log would write while it films,
and (with numpy and OpenCV) what it would see in a made-up room.

Axes as everywhere: x to the right, y down, z forward, seen from behind the camera; + = turned right, up, clockwise."""
import math
import random
import struct

import motion_gyroflow as mg


def times(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


class Motion:
    """How the camera moves.  yaw, pitch, roll: [(degrees, times a second, phase)], pans: [(from second, to second, degrees)], base: (up, clockwise)
    in degrees all the time; place_v, place_h, turn: the stabilised sensor in Sony's steps [(steps, times a second, phase)];
    rest: what the turning sensor shows at rest, wander: how much that changes per second; walk: function second -> (x, y, z) in metres."""

    def __init__(self, yaw=(), pitch=(), roll=(), pans=(), base=(0.0, 0.0), place_v=(), place_h=(), turn=(), rest=(-22, 27, 1900),
                 wander=(0, 0, 0), mm=35, walk=None):
        self.angles, self.pans, self.base = (yaw, pitch, roll), pans, base
        self.sensor, self.rest, self.wander, self.mm, self.walk = (place_v, place_h, turn), rest, wander, mm, walk

    @staticmethod
    def waves(rows, t):
        return sum(a * math.sin(2 * math.pi * f * t + p) for a, f, p in rows)

    def angle(self, t):
        """Turned right, up, clockwise, in radians."""
        a = [self.waves(rows, t) for rows in self.angles]
        for t0, t1, deg in self.pans:
            u = min(1.0, max(0.0, (t - t0) / (t1 - t0)))
            a[0] += deg * u ** 3 * (10 + u * (6 * u - 15))
        return math.radians(a[0]), math.radians(a[1] + self.base[0]), math.radians(a[2] + self.base[1])

    def frame(self, t):
        """The camera's axes in the world, as columns."""
        (y, x, z) = self.angle(t)
        c, s = math.cos, math.sin
        return times(times([[c(y), 0, s(y)], [0, 1, 0], [-s(y), 0, c(y)]], [[1, 0, 0], [0, c(x), -s(x)], [0, s(x), c(x)]]), [[c(z), -s(z), 0], [s(z), c(z), 0], [0, 0, 1]])

    def speed(self, t):
        """Turning speed about the camera's own axes: up, right, clockwise, in radians per second."""
        a, b, c = self.frame(t - 5e-5), self.frame(t + 5e-5), self.frame(t)
        w = times([list(r) for r in zip(*c)], [[(q - p) / 1e-4 for p, q in zip(r, s)] for r, s in zip(a, b)])
        return w[2][1], w[0][2], w[1][0]

    def place(self, t):
        """The stabilised sensor: up/down, left/right, turn, in Sony's steps."""
        return [self.waves(rows, t) for rows in self.sensor]

    def list_at(self, t):
        """What the stabiliser's list shows for the moment t: up/down, left/right, tilt in steps (the turning sensor sits a little askew)."""
        up, side, _ = self.speed(t)
        tilt = self.speed(t + mg.TILT_LATE)[2]
        c, s = math.cos(mg.AXES), math.sin(mg.AXES)
        v = (c * up + s * side) / mg.STEP, (c * side - s * up) / mg.STEP, tilt / mg.TILT_STEP
        return [r + d * t + x for r, d, x in zip(self.rest, self.wander, v)]


def cut(v):
    return max(-32768, min(32767, round(v)))


def packet_numbers(m, w, t):
    """The numbers of packet w at the moment t, in the order of mg.FIELDS."""
    v, h, _ = m.place(t + mg.PLACE_LATE)
    if w == 0:
        return cut(v), cut(h), cut(m.place(t + mg.TURN_LATE)[2])
    if w == 1:
        c = m.frame(t)
        up = [-c[1][k] * mg.GRAVITY for k in range(3)]                          # what holds the camera points up: -y of the world
        return cut(v), cut(h), cut(m.list_at(t)[2]), cut(-up[0]), cut(up[1]), cut(up[2])
    if w == 3:
        a = m.list_at(t - 0.003)
        return cut(v), cut(h), cut(5.45 * a[0]), cut(5.45 * a[1])
    return cut(v), cut(h)


def looks(seconds, late=0.0, seed=1):
    """When the mod looks: every 10 ms; `late`: which part of the looks comes 10 to 30 ms late."""
    rng, out, t = random.Random(seed), [], 0.0
    while t < seconds:
        out.append(t + rng.random() * 0.0008)
        t += 0.01 + (0.01 * rng.randint(1, 2) if rng.random() < late else 0)
    return out


def log_file(m, seconds, rate=60, second=True, clip="C0012", start_clock=0xFFF00000, late=0.0, gaps=(), dumps=0.0, fast=True, n=None, beat=None):
    """The bytes of a .MLG file. rate: as Sony writes it (60 = 59.94 pictures a second). second: the second version of the file, or the first.
    gaps: [(from, to)] seconds without looks; dumps: so many seconds of whole packets (test data)."""
    beat = beat or {24: 1.001 / 24, 30: 1.001 / 30, 48: 1.001 / 48, 60: 1.001 / 60, 120: 1.001 / 120}.get(rate, 1 / rate)
    n = n if n is not None else int(seconds / beat)
    known, body, pics, packs, count = {}, [], [], [], 0
    u32 = lambda t: (start_clock + round(t * 1e6)) & 0xFFFFFFFF
    entry = {}

    def row(i):
        if i not in entry:
            a, p = m.list_at(i * beat), m.place(i * beat + mg.LIST_PLACE_LATE)
            entry[i] = (cut(a[0]), cut(a[1]), cut(a[2]), round(m.mm), cut(p[0]), cut(p[1]), rate)
        return entry[i]

    seen = -1
    for t in looks(seconds, late):
        if any(a <= t < b for a, b in gaps):
            continue
        now = int(t / beat + 1e-9)
        if now >= n:
            break
        out, what = b"", 0
        for w in range(4):
            k = math.floor(t / beat - mg.WHEN[w] + 1e-9)
            if k < 0 or known.get(w) == k:
                continue
            known[w] = k
            numbers = packet_numbers(m, w, (k + mg.WHEN[w]) * beat)
            if t < dumps:
                raw = [0] * 64
                for f, v in zip(mg.FIELDS[w], numbers):
                    raw[f // 2] = v
                packs.append(struct.pack("<IB3x", u32(t), w) + struct.pack(">64h", *raw))
            if fast:
                what |= 1 << w
                out += struct.pack(f"<{len(numbers)}h", *numbers)
        for i in range(max(seen + 1, now - 14) if seen >= 0 else now, now + 1):       # the list keeps the last pictures, so a late look finds them all
            pics.append(struct.pack("<IhhhhhhBxBx4x", u32(t), *row(i)[:6], i & 15, rate))
            if i == now:
                what |= 16
                out += struct.pack("<7h", *row(i))
            else:
                body.append(struct.pack("<IBB", u32(t), i & 15, 16) + struct.pack("<7h", *row(i)))
            count += 1
        seen = now
        if what:
            body.append(struct.pack("<IBB", u32(t), now & 15, what) + out)
    middle = b"".join(body) if second else b"".join(pics)
    head = mg.HEAD.pack(mg.SECOND if second else mg.FIRST, 128, count, len(middle) if second else 0, 0, u32(0), u32(0), u32(seconds), 0, 0, 0,
                        bytes(64), 0, 0, 24, clip.encode(), len(packs))
    return head + middle + b"".join(packs)


# ---------------------------------------------------------------- what the camera sees (numpy; OpenCV only for pictures)
ROOM = (-3.4, 3.6), (-1.4, 1.2), (-3.0, 4.4)                                    # metres from where the camera begins: x, y (down), z


class Film:
    """A clip of the camera: which place of the log belongs to its first picture, how many pictures, lens, rolling shutter."""

    def __init__(self, m, n, fps=60, start=5.3, per=1.0, w=1920, h=1080, shutter=0.4, exposure=0.3, f=None, crop=1.0, beat=None):
        import numpy as np
        self.np, self.m, self.n, self.start, self.per, self.w, self.h, self.shutter, self.exposure, self.crop = np, m, n, start, per, w, h, shutter, exposure, crop
        self.fps = {24: 24 / 1.001, 30: 30 / 1.001, 60: 60 / 1.001, 120: 120 / 1.001}.get(fps, fps)
        self.beat = beat or 1 / self.fps / per
        self.f = f or mg.LENS * m.mm * 1920 / 35.6 * crop                        # pixels of a 1920 wide picture
        self.H = h * 1920 / w

    def moment(self, k, y):
        """Second at which the row y (from the middle, 1920 scale) of picture k is taken."""
        return (self.start + self.per * k + self.shutter * y / self.H) * self.beat

    def camera(self, t):
        np = self.np
        p = self.m.place(t)
        px = mg.PLACE_MM * 1920 / 35.6 * self.crop
        return np.array(self.m.frame(t)), np.array(self.m.walk(t) if self.m.walk else (0.0, 0.0, 0.0)), (p[1] * px, -p[0] * px), p[2] * mg.TURN_STEP

    def see(self, P, k, smear=True):
        """Where the points P of the room are in picture k: (places from the middle, which of them are in the picture)."""
        np = self.np
        y, out = np.zeros(len(P)), None
        for _ in range(4):
            # the rows differ in time: a few moments, and straight lines between them
            grid = np.linspace(-self.H / 2, self.H / 2, 7)
            rows = []
            for g in grid:
                parts = [self.moment(k, g) + e * self.exposure * self.beat for e in ((-0.33, 0, 0.33) if smear else (0,))]
                q = []
                for t in parts:
                    C, o, s, r = self.camera(t)
                    v = (P - o) @ C
                    z = np.where(v[:, 2] > 0.05, v[:, 2], np.nan)
                    a, b = self.f * v[:, 0] / z, self.f * v[:, 1] / z
                    q.append(np.stack([math.cos(r) * a - math.sin(r) * b + s[0], math.sin(r) * a + math.cos(r) * b + s[1]], 1))
                rows.append(np.mean(q, 0))
            rows = np.array(rows)
            u = np.clip(np.nan_to_num(y) / self.H + 0.5, 0, 1) * 6
            i = np.minimum(u.astype(int), 5)
            u = (u - i)[:, None]
            j = np.arange(len(P))
            out = rows[i, j] * (1 - u) + rows[i + 1, j] * u
            y = out[:, 1]
        inside = np.isfinite(out[:, 0]) & (np.abs(out[:, 0]) < 950) & (np.abs(out[:, 1]) < self.H / 2 - 10)
        return out, inside

    def points(self, count=4000, seed=1):
        """Points on the walls, floor and ceiling of the room."""
        np = self.np
        rng = np.random.default_rng(seed)
        P = np.stack([rng.uniform(a, b, count) for a, b in ROOM], 1)
        side = rng.integers(0, 6, count)
        P[np.arange(count), side // 2] = np.array(ROOM)[side // 2, side % 2]
        return P

    def look(self, noise=0.08, wild=0.02, edges=True, seed=1):
        """What motion_steady.look() would find in the pictures, without making pictures."""
        np = self.np
        rng, P = np.random.default_rng(seed), self.points()
        every = max(1, round(0.1 * self.fps))
        apart = [max(1, round(s * self.fps / every)) * every for s in (0.2, 0.4, 0.7, 1.5)]
        seen = [self.see(P, k) for k in range(self.n)]

        def both(i, j, most, sd):
            ok = np.flatnonzero(seen[i][1] & seen[j][1])
            ok = ok[rng.permutation(len(ok))[:most]]
            a, b = seen[i][0][ok], seen[j][0][ok] + rng.normal(0, sd, (len(ok), 2))
            off = rng.random(len(ok)) < wild
            b[off] += rng.normal(0, 4, (off.sum(), 2))
            return a, b

        T, G, lines = [], [], {}
        for k in range(self.n - 1):
            a, b = both(k, k + 1, 240, noise)
            T.append(np.c_[np.full(len(a), k), a, b])
        for j in range(0, self.n, every):
            for d in apart:
                if j >= d:
                    a, b = both(j - d, j, 240, 3 * noise)
                    G.append(np.c_[np.full(len(a), j - d), np.full(len(a), j), a, b])
        x = rng.uniform(-3.3, 3.5, 40)
        foot = np.stack([x, np.full(40, 0.4), np.where(np.arange(40) % 2, 4.3, rng.uniform(1.5, 4.2, 40))], 1)
        for k in range(0, self.n if edges else 0, max(1, round(self.fps / 5))):
            (a, p), (b, q) = self.see(foot, k), self.see(foot - [0, 0.9, 0], k)
            ok = p & q
            v = np.c_[b, a][ok] + rng.normal(0, 0.4, (ok.sum(), 4))
            lines[k] = v[np.hypot(v[:, 2] - v[:, 0], v[:, 3] - v[:, 1]) > 90]
        return self.n, np.concatenate(T), np.concatenate(G), lines

    # ---- pictures
    def paint(self, scale=300, seed=3):
        """The room's six sides as one tall picture: noise of all sizes, and coloured boxes with upright edges."""
        import cv2
        np = self.np
        rng, sides = np.random.default_rng(seed), []
        for axis in range(3):
            u, v = [(2, 1), (0, 2), (0, 1)][axis]
            w, h = (round((ROOM[q][1] - ROOM[q][0]) * scale) for q in (u, v))
            for _ in range(2):
                p = np.full((h, w, 3), 118, np.float32)
                for size, much in ((3, 8), (8, 12), (30, 16), (120, 22)):
                    g = rng.normal(0, 1, (h // size + 3, w // size + 3)).astype(np.float32)
                    p += much * cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC)[:, :, None]
                for _ in range(26 if axis != 1 else 10):
                    bw, bh = rng.integers(25, 240), rng.integers(40, 420)
                    x, y = rng.integers(0, max(1, w - bw)), rng.integers(0, max(1, h - bh))
                    p[y:y + bh, x:x + bw] = p[y:y + bh, x:x + bw] * 0.35 + rng.uniform(20, 200, 3)
                sides.append(np.clip(p, 4, 250).astype(np.uint8))
        wide = max(s.shape[1] for s in sides)
        top, at = 0, []
        for s in sides:
            at.append(top)
            top += s.shape[0] + 8
        atlas = np.zeros((top, wide + 8, 3), np.uint8)
        for s, y in zip(sides, at):
            atlas[y:y + s.shape[0] + 8, :s.shape[1] + 8] = cv2.copyMakeBorder(s, 0, 8, 0, 8, cv2.BORDER_REPLICATE)
        return atlas, at, scale

    def picture(self, k, paint, moment=None):
        """Picture k as the sensor sees it (h x w x 3)."""
        import cv2
        np = self.np
        atlas, at, scale = paint
        zoom = 1920 / self.w
        y = ((np.arange(self.h) + 0.5) * zoom - self.H / 2).astype(np.float64)
        x = ((np.arange(self.w) + 0.5) * zoom - 960).astype(np.float32)
        grid = np.linspace(y[0], y[-1], 13)
        A, B, O = [], [], []
        for g in grid:
            C, o, (sx, sy), r = self.camera(self.moment(k, g) if moment is None else moment)
            c, s = math.cos(r), math.sin(r)
            # place without the sensor's movement: a = c (x - sx) + s (y - sy), b = c (y - sy) - s (x - sx); the ray: C (a/f, b/f, 1)
            A.append(C @ [c / self.f, -s / self.f, 0])
            B.append((C, c, s, sx, sy))
            O.append(o)
        # the ray at x = 0 depends on the row itself as well
        ray0 = lambda i, yy: B[i][0] @ np.array([(-B[i][1] * B[i][3] + B[i][2] * (yy - B[i][4])) / self.f, (B[i][1] * (yy - B[i][4]) + B[i][2] * B[i][3]) / self.f, 1.0])
        t = (y - y[0]) / (y[-1] - y[0]) * 12
        i = np.minimum(t.astype(int), 11)
        u = t - i
        a = np.array([A[p] * (1 - q) + A[p + 1] * q for p, q in zip(i, u)], np.float32)
        b = np.array([ray0(p, yy) * (1 - q) + ray0(p + 1, yy) * q for p, q, yy in zip(i, u, y)], np.float32)
        o = np.array([O[p] * (1 - q) + O[p + 1] * q for p, q in zip(i, u)], np.float32)
        best, mx, my = np.full((self.h, self.w), np.inf, np.float32), np.zeros((self.h, self.w), np.float32), np.zeros((self.h, self.w), np.float32)
        d = [a[:, q, None] * x[None] + b[:, q, None] for q in range(3)]
        for axis in range(3):
            pu, pv = [(2, 1), (0, 2), (0, 1)][axis]
            for side in range(2):
                with np.errstate(divide="ignore", invalid="ignore"):
                    far = (np.float32(ROOM[axis][side]) - o[:, axis, None]) / d[axis]
                hit = (far > 0) & (far < best)
                best = np.where(hit, far, best)
                j = 2 * axis + side
                mx = np.where(hit, (o[:, pu, None] + far * d[pu] - np.float32(ROOM[pu][0])) * scale, mx)
                my = np.where(hit, (o[:, pv, None] + far * d[pv] - np.float32(ROOM[pv][0])) * scale + at[j], my)
        return cv2.remap(atlas, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    def write(self, path, pixels="yuv420p", blur=1, sound=True, quality=14, gain=1.0):
        """The clip as a file, like one of the camera's: H.264, PCM sound, tagged as Rec.709 video. blur: moments per exposure."""
        import subprocess
        from concurrent.futures import ThreadPoolExecutor
        np, paint = self.np, self.paint()
        rate = {24: "24000/1001", 30: "30000/1001", 60: "60000/1001", 120: "120000/1001"}.get(round(self.fps * 1.001), str(self.fps))
        tone = ["-f", "lavfi", "-t", f"{self.n / self.fps:.4f}", "-i", "sine=440:r=48000"] if sound else []
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{self.w}x{self.h}", "-r", rate, "-i", "-", *tone,
                              "-vf", f"scale=out_color_matrix=bt709:out_range=tv,format={pixels},setparams=color_primaries=bt709:color_trc=iec61966-2-4:colorspace=bt709:range=tv",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", str(quality), "-c:a", "pcm_s16be", "-ac", "2", "-f", "mov", str(path)], stdin=subprocess.PIPE)

        def one(k):
            v = [self.picture(k, paint) if blur == 1 else self.exposed(k, paint, blur)][0]
            return (v if gain == 1 else np.clip(v * gain + 16, 0, 255).astype(np.uint8)).tobytes()

        with ThreadPoolExecutor(5) as run:
            waiting = []
            for k in range(self.n):
                waiting.append(run.submit(one, k))
                if len(waiting) > 8:
                    p.stdin.write(waiting.pop(0).result())
            for w in waiting:
                p.stdin.write(w.result())
        p.stdin.close()
        if p.wait():
            raise RuntimeError("ffmpeg could not write the made-up clip")

    def exposed(self, k, paint, parts):
        """Picture k with the smear of its exposure time."""
        np, start, total = self.np, self.start, 0
        for q in range(parts):
            moved = Film.__new__(Film)
            moved.__dict__.update(self.__dict__)
            moved.start = start + ((q + 0.5) / parts - 0.5) * self.exposure
            total = total + moved.picture(k, paint).astype(np.float32)
        return (total / parts + 0.5).astype(np.uint8)


# ---------------------------------------------------------------- a few movements
def hand(size=1.0, seed=0):
    """The shaking of a hand: many small movements at once, half a degree in all, the faster the smaller."""
    r = random.Random(seed)

    def wave(much):
        steps = [0.5 * 1.17 ** (i + r.random()) for i in range(20)]                # 0.5 to 11 times a second
        return [(much * size * 0.16 * f ** -1.5 * (0.6 + 0.8 * r.random()), f, 6.28 * r.random()) for f in steps]
    return dict(yaw=wave(1.0), pitch=wave(0.9), roll=wave(0.7))


def steadyshot(size=1.0, seed=5):
    """What the stabilised sensor does: slow corrections, and the 22 Hz vibration of the real one."""
    r = random.Random(seed)
    wave = lambda: [(a * size, f, 6.28 * r.random()) for a, f in ((260, 0.8), (120, 3.1), (40, 7.9), (25, 21.7))]
    return dict(place_v=wave(), place_h=wave(), turn=[(500 * size, 1.1, 1.0), (90 * size, 5.2, 2.0)])
