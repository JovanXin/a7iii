"""Overlapping photos, hand-held or from a tripod, joined into one panorama.

The camera is taken to have turned: from matched points its focal length, lens distortion and the turn of each photo are
found (no lens data needed). Exposure steps and darkened corners are measured where the photos overlap and evened out.
The photos are laid onto a cylinder; where two overlap, the seam runs where they differ least (so that moving things are
taken from one photo), and it is blended with several frequency bands. The result is cut to a clean rectangle and built tile
by tile."""
import cv2
import numba as nb
import numpy as np

from . import Problem
from .frames import Series
from .output import upright

TILE, MARGIN, BANDS = 2048, 192, 5
WIDEST = 65000                                               # the widest picture a JPEG can hold
FULL = 30000.0                                               # light is kept as sqrt(v) * FULL


@nb.njit(cache=True, parallel=True, fastmath=True)
def _encode(a, out):
    for y in nb.prange(a.shape[0]):
        for x in range(a.shape[1]):
            for c in range(3):
                out[y, x, c] = np.uint16(np.sqrt(min(max(a[y, x, c], np.float32(0)), np.float32(1))) * np.float32(FULL) + np.float32(0.5))


@nb.njit(cache=True, parallel=True, fastmath=True)
def _correct(a, gain, v1, v2):
    """Evens out exposure and darkened corners in place. Clipped places stay white when a photo is made darker."""
    h, w = a.shape[:2]
    cx, cy = (w - 1) / 2, (h - 1) / 2
    d2 = cx * cx + cy * cy
    for y in nb.prange(h):
        for x in range(w):
            r = ((x - cx) ** 2 + (y - cy) ** 2) / d2
            vig = np.exp(v1 * r + v2 * r * r)
            top = max(a[y, x, 0], a[y, x, 1], a[y, x, 2]) * (1 / FULL)
            t = min(max((top * top - 0.9) * 10, 0.0), 1.0)
            for c in range(3):
                v = np.float32(a[y, x, c]) * np.float32(1 / FULL)
                k = gain[c] * vig
                o = v * v * k
                if k < 1:
                    o = o * (1 - t) + t * v * v
                a[y, x, c] = np.uint16(np.sqrt(min(o, 1.0)) * FULL + 0.5)


@nb.njit(cache=True, parallel=True, fastmath=True)
def _maps(u0, v0, step, f, M, vertical, k1, half, w, h, mx, my, ok):
    """For canvas pixels (u0 + x*step, v0 + y*step): where they are found in a photo of w x h (M: canvas to camera)."""
    cx, cy = (w - 1) / 2, (h - 1) / 2
    for y in nb.prange(mx.shape[0]):
        v = (v0 + y * step) / f
        for x in range(mx.shape[1]):
            u = (u0 + x * step) / f
            if vertical:
                a, b, c = u, np.sin(v), np.cos(v)
            else:
                a, b, c = np.sin(u), v, np.cos(u)
            qz = M[2, 0] * a + M[2, 1] * b + M[2, 2] * c
            if qz <= 0.05:
                mx[y, x], my[y, x], ok[y, x] = -10, -10, 0
                continue
            px = f * (M[0, 0] * a + M[0, 1] * b + M[0, 2] * c) / qz
            py = f * (M[1, 0] * a + M[1, 1] * b + M[1, 2] * c) / qz
            ru2 = (px * px + py * py) / (half * half)
            root = 1 - 4 * k1 * ru2
            s = 2 / (1 + np.sqrt(max(root, 0.0)))
            sx, sy = px * s + cx, py * s + cy
            mx[y, x], my[y, x] = sx, sy
            ok[y, x] = root > 0.1 and -0.5 <= sx <= w - 0.5 and -0.5 <= sy <= h - 0.5


@nb.njit(cache=True)
def _path(cost):
    """The cheapest way from the top row to the bottom row; returns its column in every row."""
    h, w = cost.shape
    total = cost.astype(np.float64)
    back = np.zeros((h, w), np.int32)
    for y in range(1, h):
        for x in range(w):
            best, at = total[y - 1, x], x
            for d in (-1, 1, -2, 2):
                j = x + d
                if 0 <= j < w and total[y - 1, j] < best:
                    best, at = total[y - 1, j], j
            total[y, x] += best
            back[y, x] = at
    out = np.zeros(h, np.int64)
    out[h - 1] = np.argmin(total[h - 1])
    for y in range(h - 1, 0, -1):
        out[y - 1] = back[y, out[y]]
    return out


@nb.njit(cache=True)
def _rectangle(ok):
    """The largest rectangle that is True everywhere: (x0, y0, x1, y1), ends not included."""
    h, w = ok.shape
    height = np.zeros(w + 1, np.int64)
    stack = np.zeros(w + 2, np.int64)
    area, box = 0, (0, 0, 0, 0)
    for y in range(h):
        for x in range(w):
            height[x] = height[x] + 1 if ok[y, x] else 0
        top = 0
        for x in range(w + 1):
            while top and height[stack[top - 1]] >= height[x]:
                tall = height[stack[top - 1]]
                top -= 1
                left = stack[top - 1] + 1 if top else 0
                if tall * (x - left) > area:
                    area, box = tall * (x - left), (left, y - tall + 1, x, y + 1)
            stack[top] = x
            top += 1
    return box


# ---- where the camera looked -----------------------------------------------------------------------------------------

def _match(pics, talk):
    """pics: (grey uint8, factor to full size, w, h). Returns {(i, j): (points in i, points in j)}, centred, full size."""
    sift = cv2.SIFT_create(nfeatures=5000, contrastThreshold=0.01)
    feats = []
    for i, (g, k, w, h) in enumerate(pics):
        talk.step('Finding what the photos share', i + 1, len(pics))
        kp, d = sift.detectAndCompute(g, None)
        pts = np.array([q.pt for q in kp], float).reshape(-1, 2) * k + (k - 1) / 2 - ((w - 1) / 2, (h - 1) / 2)
        feats.append((pts, d, k))
    pairs = {}
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    for i in range(len(pics)):
        for j in range(i + 1, len(pics)):
            (pa, da, k), (pb, db, _) = feats[i], feats[j]
            if len(pa) < 12 or len(pb) < 12:
                continue
            got = [m[0] for m in matcher.knnMatch(da, db, 2) if len(m) == 2 and m[0].distance < 0.75 * m[1].distance]
            if len(got) < 20:
                continue
            a, b = pa[[m.queryIdx for m in got]], pb[[m.trainIdx for m in got]]
            cv2.setRNGSeed(1)
            H, keep = cv2.findHomography(a, b, cv2.RANSAC, 3.0 * k)
            if H is None:
                continue
            keep = keep.ravel().astype(bool)
            if keep.sum() >= 20 and keep.sum() > 8 + 0.3 * len(got):
                pairs[i, j] = a[keep], b[keep]
    talk.done()
    return pairs


def _rays(p, f):
    r = np.column_stack([p / f, np.ones(len(p))])
    return r / np.linalg.norm(r, axis=1)[:, None]


def _turn(a, b):
    """The rotation that takes rays a closest to rays b."""
    u, _, vt = np.linalg.svd(b.T @ a)
    return u @ np.diag([1, 1, np.linalg.det(u @ vt)]) @ vt


def _cameras(n, pairs, size, names):
    """Focal length (pixels), lens distortion and each photo's rotation (world to camera)."""
    long = max(size)
    sample = {k: (a[::max(1, len(a) // 150)], b[::max(1, len(b) // 150)]) for k, (a, b) in pairs.items()}

    def misfit(key, f):
        a, b = sample[key]
        ra, rb = _rays(a, f), _rays(b, f)
        return np.median(np.linalg.norm(rb - ra @ _turn(ra, rb).T, axis=1)) * f
    tries = np.geomspace(0.45, 12, 60) * long
    table = np.array([[misfit(k, f) for f in tries] for k in sample]).reshape(len(sample), len(tries))
    weight = np.array([len(pairs[k][0]) for k in sample], float)
    fair = np.ones(len(sample), bool)
    for _ in range(3):
        best = int(np.argmin(weight[fair] @ np.minimum(table[fair], 0.03 * long))) if fair.any() else 0
        f0 = tries[best]
        # pairs that no turning camera can explain are chance likenesses (repeated windows, lettering)
        fair = table[:, best] < 0.012 * long
    pairs = {k: v for (k, v), ok in zip(pairs.items(), fair) if ok}
    sample = {k: v for (k, v), ok in zip(sample.items(), fair) if ok}
    links = {i: set() for i in range(n)}
    for i, j in pairs:
        links[i].add(j)
        links[j].add(i)
    groups, seen = [], set()
    for i in range(n):
        if i not in seen:
            group, new = {i}, [i]
            while new:
                for j in links[new.pop()] - group:
                    group.add(j)
                    new.append(j)
            seen |= group
            groups.append(group)
    if len(groups) > 1:
        main = max(groups, key=len)
        alone = [names[i] for i in range(n) if i not in main]
        raise Problem('These photos do not overlap enough to be joined: nothing ties %s to the others. Each photo should show '
                      'about a third of the one before, with some detail there (not only plain sky or wall).' % ', '.join(alone[:4]))
    root = max(links, key=lambda i: len(links[i]))
    R = {root: np.eye(3)}
    while len(R) < n:
        i, j = max(((i, j) for i, j in pairs if (i in R) != (j in R)), key=lambda k: len(pairs[k][0]))
        a, b = pairs[i, j]
        r = _turn(_rays(a, f0), _rays(b, f0))
        if i in R:
            R[j] = r @ R[i]
        else:
            R[i] = r.T @ R[j]
    half = long / 2
    free = [i for i in range(n) if i != root]

    def unpack(x):
        out = dict(R)
        for k, i in enumerate(free):
            out[i] = cv2.Rodrigues(x[2 + 3 * k:5 + 3 * k])[0] @ R[i]
        return f0 * np.exp(x[0]), x[1], out

    def residual(x):
        f, k1, rot = unpack(x)
        res = []
        for (i, j), (a, b) in sample.items():
            for p, q, s, t in ((a, b, i, j), (b, a, j, i)):
                u = p / (1 + k1 * (p * p).sum(1) / half ** 2)[:, None]
                c = np.column_stack([u / f, np.ones(len(u))]) @ rot[s] @ rot[t].T
                v = f * c[:, :2] / np.maximum(c[:, 2:], 0.05)
                v *= (2 / (1 + np.sqrt(np.maximum(1 - 4 * k1 * (v * v).sum(1) / half ** 2, 0))))[:, None]
                res.append(v - q)
        res = np.concatenate(res).ravel()
        # soft hints where the points cannot tell: little distortion, the focal length near the first guess
        return res, np.array([k1 * 60, x[0] * 4])
    x = np.zeros(2 + 3 * len(free))
    lam = 1e-3
    scale = max(1.0, long / 3000)

    def judge(x):
        r, hint = residual(x)
        w = 1 / np.sqrt(1 + (r / (2 * scale)) ** 2)          # large misfits (parallax, moving things) count little
        return r, hint, w, float(np.sum(8 * scale ** 2 * (np.sqrt(1 + (r / (2 * scale)) ** 2) - 1)) + np.sum(hint ** 2))
    r, hint, w, err = judge(x)
    for _ in range(40):
        J = np.empty((len(r) + len(hint), len(x)))
        for k in range(len(x)):
            d = x.copy()
            d[k] += 1e-6
            r2, h2 = residual(d)
            J[:, k] = np.concatenate([(r2 - r) * np.sqrt(w), h2 - hint]) / 1e-6
        e = np.concatenate([r * np.sqrt(w), hint])
        A, g = J.T @ J, J.T @ e
        step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), -g)
        new = judge(x + step)
        if new[3] < err:
            done = err - new[3] < 1e-6 * err
            x, (r, hint, w, err), lam = x + step, new, lam / 4
            if done:
                break
        else:
            lam *= 8
            if lam > 1e8:
                break
    f, k1, rot = unpack(x)
    return float(f), float(np.clip(k1, -0.3, 0.2)), [rot[i] for i in range(n)], float(np.median(np.abs(r)))


def _basis(R):
    """Turns the world so that the camera swept level: rows right, down, forward. Also: was it an up-and-down sweep?"""
    x, y, z = [np.array([r[k] for r in R]) for k in range(3)]
    mx, my = x.mean(0), y.mean(0)
    mx, my = mx / np.linalg.norm(mx), my / np.linalg.norm(my)
    spread = z - z.mean(0)
    vertical = bool(np.sum((spread @ my) ** 2) > np.sum((spread @ mx) ** 2))
    side, mean = (y, my) if vertical else (x, mx)            # these stay in the plane of the sweep's axis normal
    val, vec = np.linalg.eigh(side.T @ side)
    if val[1] > 2e-3 * val[2]:
        axis = vec[:, 0]
    else:
        axis = x.mean(0) if vertical else y.mean(0)
    # the axis of the cylinder: "down" for a sweep to the side, "right" for a sweep up or down
    axis = axis / np.linalg.norm(axis)
    if axis @ (mx if vertical else my) < 0:
        axis = -axis
    fwd = z.mean(0)
    if np.linalg.norm(fwd) < 0.2:                            # more than half a circle: look at the middle photo
        fwd = z[len(z) // 2]
    fwd = fwd - axis * (axis @ fwd)
    fwd /= np.linalg.norm(fwd)
    if vertical:
        return np.array([axis, np.cross(fwd, axis), fwd]), True
    return np.array([np.cross(axis, fwd), axis, fwd]), False


class Layout:
    def __init__(self, f, k1, R, sizes):
        self.f, self.k1, self.sizes = f, k1, sizes
        B, self.vertical = _basis(R)
        self.M = [np.ascontiguousarray(r @ B.T) for r in R]          # canvas rays to camera rays
        self.box = []
        for M, (w, h) in zip(self.M, sizes):
            t = np.linspace(0, 1, 60)
            edge = np.concatenate([np.stack([t, 0 * t], 1), np.stack([t, 0 * t + 1], 1), np.stack([0 * t, t], 1),
                                   np.stack([0 * t + 1, t], 1), [[0.5, 0.5]]]) * (w - 1, h - 1) - ((w - 1) / 2, (h - 1) / 2)
            u = edge / (1 + k1 * (edge * edge).sum(1) / (max(w, h) / 2) ** 2)[:, None]
            q = np.column_stack([u / f, np.ones(len(u))]) @ M
            if self.vertical:
                along, across = np.arctan2(q[:, 1], q[:, 2]), q[:, 0] / np.hypot(q[:, 1], q[:, 2])
            else:
                along, across = np.arctan2(q[:, 0], q[:, 2]), q[:, 1] / np.hypot(q[:, 0], q[:, 2])
            mid = along[-1]
            along = mid + (along - mid + np.pi) % (2 * np.pi) - np.pi
            a, c = along * f, np.clip(across, -4, 4) * f
            uv = (c, a) if self.vertical else (a, c)
            self.box.append((uv[0].min(), uv[1].min(), uv[0].max(), uv[1].max()))
        b = np.array(self.box)
        self.u0, self.v0 = np.floor(b[:, :2].min(0))
        self.width, self.height = (np.ceil(b[:, 2:].max(0)) - (self.u0, self.v0)).astype(int) + 1

    def maps(self, i, x, y, w, h, step=1.0):
        """Maps for the canvas region starting at pixel (x, y), w x h pixels, `step` canvas pixels apart."""
        mx, my = np.empty((h, w), np.float32), np.empty((h, w), np.float32)
        ok = np.empty((h, w), np.uint8)
        sw, sh = self.sizes[i]
        u0, v0 = self.u0 + x, self.v0 + y
        _maps(u0, v0, step, self.f, self.M[i], self.vertical, self.k1, max(sw, sh) / 2, sw, sh, mx, my, ok)
        bu0, bv0, bu1, bv1 = self.box[i]                      # a photo counts only where it belongs (full circles)
        xs, ys = u0 + np.arange(w) * step, v0 + np.arange(h) * step
        ok[:, (xs < bu0 - 2) | (xs > bu1 + 2)] = 0
        ok[(ys < bv0 - 2) | (ys > bv1 + 2)] = 0
        return mx, my, ok


# ---- evening out, seams ----------------------------------------------------------------------------------------------

def _low(layout, small, i, s, lw, lh):
    """Photo i on the small canvas: linear light and where it is."""
    pic, k = small[i]
    mx, my, ok = layout.maps(i, 0, 0, lw, lh, 1 / s)
    mx, my = (mx - (k - 1) / 2) / k, (my - (k - 1) / 2) / k
    a = cv2.remap(pic, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    a = np.square(a.astype(np.float32) / FULL)
    sw, sh = layout.sizes[i]
    fx, fy = mx * k + (k - 1) / 2 - (sw - 1) / 2, my * k + (k - 1) / 2 - (sh - 1) / 2
    r = (fx * fx + fy * fy) / (((sw - 1) / 2) ** 2 + ((sh - 1) / 2) ** 2)
    return a, ok.astype(bool), r.astype(np.float32)


def _evening(warps):
    """Gains per photo and colour, and two numbers for the darkening towards the corners, from the overlaps."""
    n = len(warps)
    blurred = [cv2.GaussianBlur(a, (0, 0), 3) for a, _, _ in warps]
    inner = [cv2.erode(ok.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0 for _, ok, _ in warps]
    rows, rhs = [], []
    rng = np.random.default_rng(1)
    for i in range(n):
        for j in range(i + 1, n):
            both = inner[i] & inner[j]
            if not both.any():
                continue
            a, b = blurred[i], blurred[j]
            both &= (np.minimum(a.min(2), b.min(2)) > 0.004) & (np.maximum(a.max(2), b.max(2)) < 0.85)
            y, x = np.nonzero(both)
            if len(y) < 50:
                continue
            pick = rng.choice(len(y), min(len(y), 1500), replace=False)
            y, x = y[pick], x[pick]
            ri, rj = warps[i][2][y, x], warps[j][2][y, x]
            for c in range(3):
                m = np.zeros((len(y), 3 * n + 2))
                m[:, 3 * i + c], m[:, 3 * j + c] = 1, -1
                m[:, -2], m[:, -1] = ri - rj, ri ** 2 - rj ** 2
                rows.append(m)
                rhs.append(np.log(b[y, x, c]) - np.log(a[y, x, c]))
    gains, v = np.zeros((n, 3)), np.zeros(2)
    if rows:
        A, t = np.concatenate(rows), np.concatenate(rhs)
        pull = np.diag(np.r_[np.full(3 * n, 0.3), 30.0, 100.0])      # faint: gains near 1, corners as they are
        w = np.ones(len(t))
        for _ in range(8):
            x = np.linalg.solve((A * w[:, None]).T @ A + pull, (A * w[:, None]).T @ t)
            w = 1 / np.maximum(1, np.abs(A @ x - t) / 0.03)
        gains, v = x[:-2].reshape(n, 3), x[-2:]
        if not -0.1 <= v[0] + v[1] <= 0.9:
            v = np.zeros(2)
    gains -= np.median(gains.mean(1))
    return np.exp(gains).astype(np.float32), v.astype(np.float32)


def _seams(layout, warps):
    """For every place of the small canvas the photo it is taken from (-1: none)."""
    vertical = layout.vertical
    centre = [(b[1] + b[3]) if vertical else (b[0] + b[2]) for b in layout.box]
    order = np.argsort(centre)
    lh, lw = warps[0][1].shape
    label = np.full((lh, lw), -1, np.int16)
    comp = np.zeros((lh, lw, 3), np.float32)
    for n, i in enumerate(order):
        a, ok, _ = warps[i]
        a = np.sqrt(a)
        both = ok & (label >= 0)
        take = ok.copy()
        if both.any():
            d = np.where(both, cv2.GaussianBlur(np.abs(a - comp).sum(2), (0, 0), 2), 0).astype(np.float32)
            T = (lambda v: v.T) if vertical else (lambda v: v)
            d, o = T(d), T(both)
            cost = np.zeros(d.shape, np.float32)
            count = o.sum(1)
            has = count > 0
            mid = (o * np.arange(o.shape[1])).sum(1) / np.maximum(count, 1)
            far = np.abs(np.arange(o.shape[1])[None] - mid[:, None]) / np.maximum(count, 1)[:, None]
            cost[has] = np.where(o[has], d[has] + 0.01 * far[has] + 0.002, 1000.0)
            # something that moved is in one place in one photo and in another in the next: a seam between the two places
            # would show it twice (or not at all), so the whole stretch between them is dear to cross
            strong = cv2.morphologyEx(((d > 0.15) & o).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
            strong = cv2.dilate(strong, np.ones((9, 1), np.uint8)) > 0
            col = np.arange(o.shape[1])[None]
            first, last = strong.argmax(1), o.shape[1] - 1 - strong[:, ::-1].argmax(1)
            span = strong.any(1)[:, None] & (col >= first[:, None] - 4) & (col <= last[:, None] + 4)
            cost[has] += np.where(span & o, 0.3, 0.0)[has]
            seam = _path(np.ascontiguousarray(cost))
            after = np.arange(o.shape[1])[None] >= seam[:, None]
            take = ok & (np.ascontiguousarray(T(after)) | (label < 0))
        label[take] = i
        comp[take] = a[take]
    return label


# ---- the whole job ---------------------------------------------------------------------------------------------------

def pano(shots, talk, finish):
    """Returns a dict: out (a filled Finish) and said."""
    n = len(shots)
    if not 2 <= n <= 12:
        raise Problem('A panorama takes 2 to 12 photos. You gave %d.' % n)
    s = Series(shots)
    s.set_reference(n // 2)
    full, sizes, pics, small = [], [], [], []
    for i, p in s.each(range(n)):
        talk.step('Reading', i + 1, n)
        light = np.ascontiguousarray(upright(p.rgb(), shots[i].orientation))
        del p
        a = np.empty(light.shape, np.uint16)
        _encode(light, a)
        del light
        h, w = a.shape[:2]
        full.append(a)
        sizes.append((w, h))
        k = max(1, max(w, h) // 1600)
        v = cv2.resize(a[:h // k * k, :w // k * k], (w // k, h // k), interpolation=cv2.INTER_AREA)
        grey = v.astype(np.float32) @ np.array([0.25, 0.5, 0.25], np.float32)
        grey = np.clip(grey * (255 / max(float(np.percentile(grey, 99.5)), FULL / 20)), 0, 255).astype(np.uint8)
        pics.append((grey, k, w, h))
    talk.done()
    pairs = _match(pics, talk)
    talk.say('   Working out how the camera turned ...')
    f, k1, R, misfit = _cameras(n, pairs, sizes[0], [v.name for v in shots])
    layout = Layout(f, k1, R, sizes)
    said = []
    if layout.width * layout.height > 4e8 or max(layout.width, layout.height) > 3 * WIDEST:
        raise Problem('These photos do not add up to a panorama I can build. Take them by turning the camera on one spot.')
    for i, a in enumerate(full):
        h, w = a.shape[:2]
        k = max(1, max(w, h) // 2000)
        small.append((cv2.resize(a[:h // k * k, :w // k * k], (w // k, h // k), interpolation=cv2.INTER_AREA), k))
    sc = min(1.0, np.sqrt(2.5e6 / (layout.width * layout.height)))
    lw, lh = max(2, int(layout.width * sc)), max(2, int(layout.height * sc))
    talk.say('   Evening out the exposures and finding the seams ...')
    warps = [_low(layout, small, i, sc, lw, lh) for i in range(n)]
    gains, v = _evening(warps)
    for i in range(n):
        _correct(full[i], gains[i], v[0], v[1])
        _correct(small[i][0], gains[i], v[0], v[1])
    warps = [_low(layout, small, i, sc, lw, lh) for i in range(n)]
    label = _seams(layout, warps)
    del warps
    inside = cv2.erode((label >= 0).astype(np.uint8), np.ones((3, 3), np.uint8), borderValue=0)
    x0, y0, x1, y1 = _rectangle(inside > 0)
    x0, y0 = int(np.ceil(x0 / sc)), int(np.ceil(y0 / sc))
    x1, y1 = min(int((x1 - 1) / sc), layout.width), min(int((y1 - 1) / sc), layout.height)
    cw, ch = (x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2
    if cw < 64 or ch < 64:
        raise Problem('Joined, these photos leave no rectangle to cut out. Keep the camera level while you turn it.')
    # one canvas pixel per photo pixel, unless the picture would not fit into a JPEG
    step = max(1.0, max(cw, ch) / WIDEST)
    if step > 1:
        cw, ch = int(cw / step) // 2 * 2, int(ch / step) // 2 * 2
        said.append('The panorama is %d percent of full size: a JPEG cannot be wider.' % round(100 / step))
    out = finish((cw, ch), s)
    out.turn = 1
    # tiles go along the sweep, so that a photo can be let go of as soon as the picture has passed it
    tiles = [(x, y) for y in range(0, ch, TILE) for x in range(0, cw, TILE)]
    along = 1 if layout.vertical else 0
    tiles.sort(key=lambda t: t[along])
    for t, at in enumerate(tiles):
        x, y = at
        talk.step('Joining', t + 1, len(tiles), 'part')
        _tile(layout, full, label, sc, out, x, y, min(TILE, cw - x), min(TILE, ch - y), x0, y0, step, cw, ch)
        ahead = tiles[t + 1][along] if t + 1 < len(tiles) else None
        if ahead is not None and ahead != at[along]:
            edge = (layout.u0, layout.v0)[along] + (x0, y0)[along] + (ahead - MARGIN) * step
            for i, box in enumerate(layout.box):
                if box[2 + along] + 2 < edge - step:
                    full[i] = None
    talk.done()
    ev = np.log2(gains.mean(1))
    said.insert(0, '%d photos joined to %d x %d pixels (%.0f megapixels), %s.'
                % (n, cw, ch, cw * ch / 1e6, 'swept up and down' if layout.vertical else 'swept sideways'))
    if np.ptp(ev) > 0.15:
        said.append('Exposure differences of %.1f stops were evened out.' % np.ptp(ev))
    if misfit > max(2.0, max(sizes[0]) / 1500):
        said.append('The photos do not fit together exactly (near things shifted when you moved, or something moved). Check the '
                    'seams.')
    lost = 1 - cw * ch * step * step / max(float((label >= 0).sum()) / sc ** 2, 1)
    if lost > 0.25:
        said.append('%d percent of what the photos show was cut off for a straight edge. Keeping the camera level avoids that.'
                    % round(100 * lost))
    return dict(out=out, said=said)


def _tile(layout, full, label, sc, out, x, y, w, h, x0, y0, step, cw, ch):
    """One tile of the finished picture, with a margin so that the blending has no edges."""
    ax, ay = max(x - MARGIN, 0), max(y - MARGIN, 0)
    bw, bh = min(x + w + MARGIN, cw) - ax, min(y + h + MARGIN, ch) - ay
    cx, cy = x0 + ax * step, y0 + ay * step                      # canvas pixel of the region's corner
    lx = np.clip(((cx + np.arange(bw) * step) * sc + 0.5).astype(int), 0, label.shape[1] - 1)
    ly = np.clip(((cy + np.arange(bh) * step) * sc + 0.5).astype(int), 0, label.shape[0] - 1)
    own = label[np.ix_(ly, lx)]
    warped = {}

    def warp(i):
        mx, my, ok = layout.maps(i, cx, cy, bw, bh, step)
        if not ok.any():
            return
        sw, sh = layout.sizes[i]
        # only the part of the photo that is needed: remap takes no more than 32767 pixels each way
        xa, xb = max(int(mx[ok > 0].min()) - 64, 0), min(int(mx[ok > 0].max()) + 65, sw)
        ya, yb = max(int(my[ok > 0].min()) - 64, 0), min(int(my[ok > 0].max()) + 65, sh)
        a = cv2.remap(full[i][ya:yb, xa:xb], mx - xa, my - ya, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
        warped[i] = np.minimum(a, int(FULL)).astype(np.int16), ok > 0
    for i in np.unique(own):
        if i >= 0:
            warp(int(i))
    have = np.zeros((bh, bw), bool)
    for i, (_, ok) in warped.items():
        have |= ok & (own == i)
    for i in range(len(full)):                                   # places the small plan missed by a pixel
        if have.all():
            break
        if i not in warped:
            warp(i)
        if i in warped:
            more = warped[i][1] & ~have
            own = np.where(more, i, own)
            have |= more
    masks = {i: ((own == i) & ok) for i, (_, ok) in warped.items()}
    masks = {i: m for i, m in masks.items() if m.any()}
    if len(masks) == 1:
        res = warped[next(iter(masks))][0]
    else:
        blend = cv2.detail_MultiBandBlender(0, BANDS)
        blend.prepare((0, 0, bw, bh))
        for i, m in masks.items():
            blend.feed(warped[i][0], m.astype(np.uint8) * 255, (0, 0))
        res = blend.blend(None, None)[0]
    res = res[y - ay:y - ay + h, x - ax:x - ax + w]
    light = np.square(np.clip(res, 0, FULL).astype(np.float32) / np.float32(FULL))
    out.put(y, light, x=x)
