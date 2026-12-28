"""Lines photos up with a reference photo, to a small fraction of a pixel.

A few thousand small patches are followed from the reference into the other photo, coarse to fine. A robust fit then
finds the one movement (shift, turn, zoom, perspective) most patches agree on, so moving things do not pull it off. For
hand-held series a smooth mesh on top takes care of lens distortion and parallax.
"""
from dataclasses import dataclass

import cv2
import numba as nb
import numpy as np

from .frames import unroot

STEP = 32                                                    # spacing of the coordinate mesh in pixels


# ---- following patches ---------------------------------------------------------------------------------------------

@nb.njit(cache=True, fastmath=True, inline='always')
def _at(b, x, y):
    i, j = int(np.floor(y)), int(np.floor(x))
    fy, fx = y - i, x - j
    return ((b[i, j] * (1 - fx) + b[i, j + 1] * fx) * (1 - fy) + (b[i + 1, j] * (1 - fx) + b[i + 1, j + 1] * fx) * fy)


@nb.njit(cache=True, parallel=True, fastmath=True)
def follow(a, b, p, q, jac, r, rounds, limit, flag):
    """Follows patches of radius r around the whole-pixel points p of a into b, starting at q.

    Brightness and contrast of each patch are matched, so exposures may differ. Patches touching values above `flag`
    (marked areas) are skipped. Returns the points found and a score: correlation, or -1 if lost."""
    n = p.shape[0]
    out = np.empty((n, 2), np.float64)
    score = np.full(n, -1.0)
    ha, wa = a.shape
    hb, wb = b.shape
    for k in nb.prange(n):
        x0, y0 = int(p[k, 0]), int(p[k, 1])
        qx, qy = q[k, 0], q[k, 1]
        out[k, 0], out[k, 1] = qx, qy
        if x0 < r + 1 or y0 < r + 1 or x0 >= wa - r - 1 or y0 >= ha - r - 1:
            continue
        m, s, bad, wsum = 0.0, 0.0, False, 0.0
        for v in range(-r, r + 1):
            for u in range(-r, r + 1):
                t = a[y0 + v, x0 + u]
                if t > flag:
                    bad = True
                w = 1.0 - (u * u + v * v) / (2.0 * (r + 1) * (r + 1))
                m += w * t
                s += w * t * t
                wsum += w
        if bad:
            continue
        m /= wsum
        s = s / wsum - m * m
        if s <= 1e-12:
            continue
        hxx = hxy = hyy = 0.0
        for v in range(-r, r + 1):
            for u in range(-r, r + 1):
                w = 1.0 - (u * u + v * v) / (2.0 * (r + 1) * (r + 1))
                gx = 0.5 * (a[y0 + v, x0 + u + 1] - a[y0 + v, x0 + u - 1])
                gy = 0.5 * (a[y0 + v + 1, x0 + u] - a[y0 + v - 1, x0 + u])
                hxx += w * gx * gx
                hxy += w * gx * gy
                hyy += w * gy * gy
        det = hxx * hyy - hxy * hxy
        if det <= 1e-4 * (hxx + hyy) ** 2 or det <= 1e-18:
            continue
        j0, j1, j2, j3 = jac[k, 0, 0], jac[k, 0, 1], jac[k, 1, 0], jac[k, 1, 1]
        span = (r + 1) * max(abs(j0) + abs(j1), abs(j2) + abs(j3)) + 1.5
        jd = j0 * j3 - j1 * j2
        cc, sx, sy = -1.0, qx, qy
        for it in range(rounds):
            if not (qx > span and qy > span and qx < wb - span - 1 and qy < hb - span - 1):
                cc = -1.0
                break
            mb = sb = sab = 0.0
            for v in range(-r, r + 1):
                for u in range(-r, r + 1):
                    f = _at(b, qx + j0 * u + j1 * v, qy + j2 * u + j3 * v)
                    if f > flag:
                        bad = True
                    w = 1.0 - (u * u + v * v) / (2.0 * (r + 1) * (r + 1))
                    mb += w * f
                    sb += w * f * f
                    sab += w * f * (a[y0 + v, x0 + u] - m)
            if bad:
                cc = -1.0
                break
            mb /= wsum
            sb = sb / wsum - mb * mb
            if sb <= 1e-12:
                cc = -1.0
                break
            sab /= wsum
            cc = sab / np.sqrt(s * sb)
            gain = np.sqrt(s / sb)
            ex = ey = 0.0
            for v in range(-r, r + 1):
                for u in range(-r, r + 1):
                    f = _at(b, qx + j0 * u + j1 * v, qy + j2 * u + j3 * v)
                    w = 1.0 - (u * u + v * v) / (2.0 * (r + 1) * (r + 1))
                    d = w * ((f - mb) * gain - (a[y0 + v, x0 + u] - m))
                    ex += d * 0.5 * (a[y0 + v, x0 + u + 1] - a[y0 + v, x0 + u - 1])
                    ey += d * 0.5 * (a[y0 + v + 1, x0 + u] - a[y0 + v - 1, x0 + u])
            dx = (hyy * ex - hxy * ey) / det
            dy = (hxx * ey - hxy * ex) / det
            l = np.sqrt(dx * dx + dy * dy)
            if l > 2.0:
                dx, dy = dx * 2.0 / l, dy * 2.0 / l
            qx -= j0 * dx + j1 * dy
            qy -= j2 * dx + j3 * dy
            if abs(qx - sx) > limit or abs(qy - sy) > limit:
                cc = -1.0
                break
            if l < 0.003:
                break
        out[k, 0], out[k, 1] = qx, qy
        score[k] = cc
    return out, score


def corners(a, count, r, mask=None):
    """Whole-pixel points with the clearest structure, spread evenly over the picture."""
    e = cv2.cornerMinEigenVal(a, 5, ksize=3)
    if mask is not None:
        e = np.where(mask, e, 0)
    h, w = a.shape
    cell = max(int(np.sqrt(h * w / count)), 4)
    ny, nx = (h - 2 * r - 4) // cell, (w - 2 * r - 4) // cell
    if ny < 2 or nx < 2:
        return np.zeros((0, 2), np.int64)
    c = e[r + 2:r + 2 + ny * cell, r + 2:r + 2 + nx * cell].reshape(ny, cell, nx, cell).transpose(0, 2, 1, 3)
    c = c.reshape(ny, nx, -1)
    i = c.argmax(2)
    v = np.take_along_axis(c, i[:, :, None], 2)[:, :, 0]
    yy, xx = np.mgrid[0:ny, 0:nx]
    pts = np.stack([xx * cell + i % cell + r + 2, yy * cell + i // cell + r + 2], -1).reshape(-1, 2)
    v = v.ravel()
    return pts[v > max(np.quantile(v, 0.02), 1e-9)].astype(np.int64)


# ---- movement models -----------------------------------------------------------------------------------------------

def apply(H, p):
    p = np.asarray(p, float)
    d = p[..., 0] * H[2, 0] + p[..., 1] * H[2, 1] + H[2, 2]
    with np.errstate(divide='ignore', invalid='ignore'):     # a wild guess can put points at infinity
        return np.stack([(p[..., 0] * H[0, 0] + p[..., 1] * H[0, 1] + H[0, 2]) / d,
                         (p[..., 0] * H[1, 0] + p[..., 1] * H[1, 1] + H[1, 2]) / d], -1)


def jacobian(H, p):
    q = apply(H, p)
    d = p[:, 0] * H[2, 0] + p[:, 1] * H[2, 1] + H[2, 2]
    j = np.empty((len(p), 2, 2))
    for i in (0, 1):
        for k in (0, 1):
            j[:, i, k] = (H[i, k] - q[:, i] * H[2, k]) / d
    return j


def fit(model, p, q, w):
    """Weighted least-squares movement from p to q."""
    c, cq = p.mean(0), q.mean(0)
    s = np.sqrt(((p - c) ** 2).sum(1).mean()) + 1e-9
    a, b = (p - c) / s, (q - cq) / s
    r = np.sqrt(w)
    o, z = np.ones(len(a)), np.zeros(len(a))
    x, y, u, v = a[:, 0], a[:, 1], b[:, 0], b[:, 1]
    if model == 'shift':
        d = (w[:, None] * (b - a)).sum(0) / w.sum()
        M = np.array([[1, 0, d[0]], [0, 1, d[1]], [0, 0, 1.0]])
    elif model == 'similar':
        A = np.concatenate([np.stack([x, -y, o, z], 1), np.stack([y, x, z, o], 1)])
        k = np.linalg.lstsq(A * np.concatenate([r, r])[:, None], np.concatenate([u, v]) * np.concatenate([r, r]), rcond=None)[0]
        M = np.array([[k[0], -k[1], k[2]], [k[1], k[0], k[3]], [0, 0, 1.0]])
    elif model == 'affine':
        A = np.stack([x, y, o], 1) * r[:, None]
        M = np.vstack([np.linalg.lstsq(A, u * r, rcond=None)[0], np.linalg.lstsq(A, v * r, rcond=None)[0], [0, 0, 1.0]])
    else:
        A = np.concatenate([np.stack([x, y, o, z, z, z, -u * x, -u * y], 1), np.stack([z, z, z, x, y, o, -v * x, -v * y], 1)])
        k = np.linalg.lstsq(A * np.concatenate([r, r])[:, None], np.concatenate([u, v]) * np.concatenate([r, r]), rcond=None)[0]
        M = np.array([[k[0], k[1], k[2]], [k[3], k[4], k[5]], [k[6], k[7], 1.0]])
    T1 = np.array([[1 / s, 0, -c[0] / s], [0, 1 / s, -c[1] / s], [0, 0, 1]])
    T2 = np.array([[s, 0, cq[0]], [0, s, cq[1]], [0, 0, 1.0]])
    H = T2 @ M @ T1
    return H / H[2, 2]


NEED = {'shift': 4, 'similar': 8, 'affine': 14, 'free': 24}


def agree(model, p, q, tol, start=None, seed=1):
    """The movement most point pairs agree on, and which pairs do. tol: expected error in pixels."""
    n = len(p)
    if n < NEED[model]:
        return None, np.zeros(n, bool)
    rng = np.random.default_rng(seed)
    best, bw = -1.0, None
    k = {'shift': 1, 'similar': 2, 'affine': 3, 'free': 4}[model]
    tries = [None] if start is not None else []
    tries += [rng.choice(n, k, replace=False) for _ in range(300)]
    d2max = (3 * tol) ** 2
    for t in tries:
        try:
            H = start if t is None else fit(model if k > 1 else 'shift', p[t], q[t], np.ones(k))
        except np.linalg.LinAlgError:
            continue
        e = ((apply(H, p) - q) ** 2).sum(1)
        g = np.maximum(1 - e / d2max, 0).sum()
        if g > best:
            best, bw = g, H
    H = bw
    for _ in range(12):
        e = ((apply(H, p) - q) ** 2).sum(1)
        w = np.maximum(1 - e / d2max, 0) ** 2
        if (w > 0).sum() < NEED[model]:
            return None, w > 0
        H = fit(model, p, q, w)
    e = ((apply(H, p) - q) ** 2).sum(1)
    return H, e < d2max


# ---- the mesh ------------------------------------------------------------------------------------------------------

@nb.njit(cache=True, parallel=True, fastmath=True)
def _expand(mesh, y0, y1, w, mx, my):
    for i in nb.prange(y1 - y0):
        fy = (y0 + i) / STEP
        r = min(int(fy), mesh.shape[0] - 2)
        fy -= r
        for c in range(mesh.shape[1] - 1):
            ax = mesh[r, c, 0] * (1 - fy) + mesh[r + 1, c, 0] * fy
            bx = mesh[r, c + 1, 0] * (1 - fy) + mesh[r + 1, c + 1, 0] * fy
            ay = mesh[r, c, 1] * (1 - fy) + mesh[r + 1, c, 1] * fy
            by = mesh[r, c + 1, 1] * (1 - fy) + mesh[r + 1, c + 1, 1] * fy
            for x in range(c * STEP, min((c + 1) * STEP, w)):
                t = (x - c * STEP) / STEP
                mx[i, x] = ax + (bx - ax) * t
                my[i, x] = ay + (by - ay) * t


@dataclass
class Move:
    """Where the reference's pixels are found in another photo."""
    H: np.ndarray                                            # full-size reference pixels to full-size photo pixels
    size: tuple                                              # width, height of the reference
    bend: np.ndarray = None                                  # extra (dx, dy) on the mesh points
    error: float = 0.0                                       # typical leftover error of single patches, pixels
    share: float = 1.0                                       # share of patches that agree
    ok: bool = True
    gain: float = 1.0                                        # brightness of the photo relative to the reference
    count: int = 0                                           # how many patches agree
    before: float = 0.0                                      # likeness without and with the movement (correlation)
    score: float = 0.0
    _mesh: np.ndarray = None

    def mesh(self):
        if self._mesh is None:
            w, h = self.size
            ny, nx = -(-(h - 1) // STEP) + 1, -(-(w - 1) // STEP) + 1
            yy, xx = np.mgrid[0:ny, 0:nx] * float(STEP)
            self._mesh = apply(self.H, np.stack([xx, yy], -1))
            if self.bend is not None:
                self._mesh = self._mesh + self.bend
        return self._mesh

    def shift(self):
        """Largest movement of any corner or the centre, in pixels."""
        w, h = self.size
        p = np.array([[0, 0], [w, 0], [0, h], [w, h], [w / 2, h / 2]], float)
        d = np.abs(apply(self.H, p) - p).max()
        return float(d + (np.abs(self.bend).max() if self.bend is not None else 0))

    def still(self, limit=0.12):
        return self.shift() < limit

    def warp_rows(self, y0, y1, source, height, how=cv2.INTER_LANCZOS4):
        """Rows y0..y1 of the photo, resampled to line up with the reference. source(a, b) gives the photo's own rows.

        Returns the rows and the coordinates (for blank())."""
        w = self.size[0]
        mx, my = np.empty((y1 - y0, w), np.float32), np.empty((y1 - y0, w), np.float32)
        _expand(self.mesh(), y0, y1, w, mx, my)
        lo = int(np.clip(np.floor(my.min()) - 5, 0, height - 2))
        hi = int(np.clip(np.ceil(my.max()) + 6, lo + 2, height))
        part = source(lo, hi)
        my -= lo
        out = cv2.remap(part, mx, my, how, borderMode=cv2.BORDER_REFLECT_101)
        my += lo
        return out, mx, my, part.shape[1]

    def warp(self, img, how=cv2.INTER_LANCZOS4, fill=np.nan, rows=512):
        """img resampled to line up with the reference. Pixels without data become `fill`."""
        w, h = self.size
        out = np.empty((h, w) + img.shape[2:], np.float32)
        for y in range(0, h, rows):
            e = min(y + rows, h)
            part, mx, my, sw = self.warp_rows(y, e, lambda a, b: img[a:b], img.shape[0], how)
            blank(part, mx, my, sw, img.shape[0], np.float32(fill))
            out[y:e] = part
        return out

    def scaled(self, s):
        """The same movement for pictures s times smaller made by averaging s x s pixels."""
        S = np.array([[s, 0, (s - 1) / 2], [0, s, (s - 1) / 2], [0, 0, 1.0]])
        return np.linalg.inv(S) @ self.H @ S


@nb.njit(cache=True, parallel=True, fastmath=False)
def blank(out, mx, my, w, h, fill):
    """Marks pixels that lie outside the photo."""
    n = 1 if out.ndim == 2 else out.shape[2]
    o = out.reshape(out.shape[0], out.shape[1], n)
    for y in nb.prange(o.shape[0]):
        for x in range(o.shape[1]):
            if not (mx[y, x] >= -0.5 and my[y, x] >= -0.5 and mx[y, x] <= w - 0.5 and my[y, x] <= h - 0.5):
                for c in range(n):
                    o[y, x, c] = fill


def _cubic(p, size):
    x, y = p[..., 0] / size[0] * 2 - 1, p[..., 1] / size[1] * 2 - 1
    return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y, x ** 3, x * x * y, x * y * y, y ** 3], -1)


def smooth_mesh(p, d, w, size, detail):
    """A smooth (dx, dy) mesh through scattered measurements d at points p. detail: mesh cells across the picture.

    A cubic surface takes the regular part (lens distortion); a stiff mesh follows what is left (parallax)."""
    W, H = size
    B = _cubic(p, size)
    g = w.copy()
    for _ in range(8):
        k = np.linalg.solve((B.T * g) @ B + np.eye(10) * 3.0, (B.T * g) @ d)       # 3.0: stay calm where nothing was measured
        e = np.sqrt(((B @ k - d) ** 2).sum(1))
        g = w / (1 + (e / max(1.5 * np.median(e), 0.03)) ** 2) ** 2
    d = d - B @ k
    nx = detail
    ny = max(3, int(round(detail * H / W)))
    fx, fy = p[:, 0] / W * (nx - 1), p[:, 1] / H * (ny - 1)
    ix, iy = np.clip(fx.astype(int), 0, nx - 2), np.clip(fy.astype(int), 0, ny - 2)
    tx, ty = fx - ix, fy - iy
    n = nx * ny
    A = np.zeros((len(p), n))
    r = np.arange(len(p))
    for a, b, c in ((0, 0, (1 - tx) * (1 - ty)), (1, 0, tx * (1 - ty)), (0, 1, (1 - tx) * ty), (1, 1, tx * ty)):
        A[r, (iy + b) * nx + ix + a] += c
    # stiffness: neighbouring cells should bend alike
    rows = []
    for y in range(ny):
        for x in range(nx):
            if 0 < x < nx - 1:
                v = np.zeros(n); v[y * nx + x - 1], v[y * nx + x], v[y * nx + x + 1] = 1, -2, 1; rows.append(v)
            if 0 < y < ny - 1:
                v = np.zeros(n); v[(y - 1) * nx + x], v[y * nx + x], v[(y + 1) * nx + x] = 1, -2, 1; rows.append(v)
    R = np.array(rows)
    G = R.T @ R * (len(p) / n) * 2.0 + np.eye(n) * 1e-3 * len(p) / n
    g = np.ones(len(p)) * w
    for _ in range(6):
        AtW = A.T * g
        sol = np.linalg.solve(AtW @ A + G, AtW @ d)
        e = np.sqrt(((A @ sol - d) ** 2).sum(1))
        s = max(1.5 * np.median(e), 0.03)
        g = w / (1 + (e / s) ** 2) ** 2
    grid = sol.reshape(ny, nx, 2)
    my, mx = -(-(H - 1) // STEP) + 1, -(-(W - 1) // STEP) + 1
    X, Y = np.meshgrid(np.arange(mx) * STEP / W * (nx - 1), np.arange(my) * STEP / H * (ny - 1))
    out = np.empty((my, mx, 2))
    for c in (0, 1):
        out[..., c] = cv2.remap(grid[..., c].astype(np.float32), X.astype(np.float32), Y.astype(np.float32),
                                cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    at = np.stack(np.meshgrid(np.arange(mx) * float(STEP), np.arange(my) * float(STEP)), -1)
    return out + _cubic(at, size) @ k


# ---- putting it together -------------------------------------------------------------------------------------------

class View:
    """A photo prepared for alignment: square-root brightness at half size and smaller, lightly smoothed."""

    def __init__(self, photo, mark_clipped=False, base=2):
        s = photo.small() if base == 2 else photo.rgb()
        c = photo.soft
        l = s @ np.array([0.25, 0.5, 0.25], np.float32)
        l = np.sqrt(np.maximum(l + c, 0))
        self.flag = 5.0
        self.size = photo.size
        self.base = base
        noise = np.sqrt(photo.noise[0]) / 2 if photo.noise else 0.005     # noise of the square root, about constant
        self.levels = []
        clip = (s.max(2) > 0.97).astype(np.uint8) if mark_clipped else None
        lv = l
        while min(lv.shape) >= 48:
            k = 0.8 if len(self.levels) or noise < 0.008 else 1.3
            g = cv2.GaussianBlur(lv, (0, 0), k)
            if clip is not None:
                c1 = cv2.resize(clip, (lv.shape[1], lv.shape[0]), interpolation=cv2.INTER_AREA)
                g[cv2.dilate(c1, np.ones((5, 5), np.uint8)) > 0] = 10.0
            self.levels.append(g)
            h, w = lv.shape
            lv = cv2.resize(lv[:h // 2 * 2, :w // 2 * 2], (w // 2, h // 2), interpolation=cv2.INTER_AREA)

    @classmethod
    def of(cls, grey):
        """A view of a small grey picture (values about 0..1, evenly bright noise), for example a preview."""
        v = cls.__new__(cls)
        v.flag, v.size, v.base, v.levels = 5.0, (grey.shape[1], grey.shape[0]), 1, []
        while min(grey.shape) >= 48:
            v.levels.append(cv2.GaussianBlur(grey, (0, 0), 0.8))
            h, w = grey.shape
            grey = cv2.resize(grey[:h // 2 * 2, :w // 2 * 2], (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        return v

    def factor(self, i):
        return self.base * 2 ** i

    def scale(self, i):
        s = self.factor(i)
        return np.array([[s, 0, (s - 1) / 2], [0, s, (s - 1) / 2], [0, 0, 1.0]])


def first_shift(a, b):
    """A rough shift from the smallest pictures, by phase correlation."""
    i = max(0, next((k for k, l in enumerate(a.levels) if max(l.shape) <= 420), len(a.levels) - 1))
    x, y = [np.minimum(v.levels[i], 1.2) for v in (a, b)]
    x, y = [cv2.GaussianBlur(v, (0, 0), 1) - cv2.GaussianBlur(v, (0, 0), 12) for v in (x, y)]
    win = cv2.createHanningWindow((x.shape[1], x.shape[0]), cv2.CV_32F)
    (dx, dy), power = cv2.phaseCorrelate(x.astype(np.float32), y.astype(np.float32), win)
    s = a.factor(i)
    return np.array([[1, 0, dx * s], [0, 1, dy * s], [0, 0, 1.0]]), power


def _close(a, b, H, i):
    """How alike two views are at level i once moved by H: correlation of their fine structure."""
    M = np.linalg.inv(b.scale(i)) @ H @ a.scale(i)
    x, y = np.minimum(a.levels[i], 1.2), np.minimum(b.levels[i], 1.2)
    size, how = (x.shape[1], x.shape[0]), cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    ok = cv2.warpPerspective(np.ones(y.shape, np.uint8), M, size, flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
    y = cv2.warpPerspective(y, M, size, flags=how, borderMode=cv2.BORDER_REPLICATE)
    ok = cv2.erode(ok, np.ones((7, 7), np.uint8), borderValue=0) > 0
    if ok.sum() < 200:
        return -1.0
    x, y = [v - cv2.GaussianBlur(v, (0, 0), 3) for v in (x, y)]
    x, y = x[ok], y[ok]
    return float((x * y).sum() / np.sqrt((x * x).sum() * (y * y).sum() + 1e-12))


def align(a, b, model='free', bend=0, start=None, mask=None, finest=0, points=2500):
    """Movement from view a (reference) to view b.

    model: shift, similar, affine or free (perspective). bend: mesh cells across for a smooth local correction, 0 = none.
    mask: full-size-independent bool picture (any size) of where to look. start: a guess to begin from."""
    if start is None:
        H, _ = first_shift(a, b)
        i = min(2, len(a.levels) - 1)
        if _close(a, b, np.eye(3), i) > _close(a, b, H, i):
            H = np.eye(3)
    else:
        H = start.copy()
    top = min(len(a.levels), len(b.levels)) - 1
    order = ['shift', 'similar', 'affine', 'free']
    share, err, last, count = 0.0, 0.0, None, 0
    levels = list(range(top if start is None else min(top, finest + 2), finest - 1, -1))
    for i in levels:
        la, lb = a.levels[i], b.levels[i]
        r = 7 if min(la.shape) < 200 else 10
        m = None
        if mask is not None:
            m = cv2.resize(mask.astype(np.uint8), (la.shape[1], la.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
        p = corners(np.minimum(la, 5.0), points if i == finest else min(points, 1200), r, m)
        if len(p) < 12:
            continue
        kind = model if min(la.shape) > 200 else order[min(order.index(model), 1)]
        for turn in range(2 if i == finest or i == top else 1):
            M = np.linalg.inv(b.scale(i)) @ H @ a.scale(i)
            q0 = apply(M, p)
            q, c = follow(la, lb, p, q0, jacobian(M, p), r, 25, 6.0 if turn == 0 and i != finest else 3.0, 5.0)
            good = c > (0.5 if i else 0.6)
            if good.sum() < NEED[kind]:
                continue
            pf, qf = apply(a.scale(i), p[good]), apply(b.scale(i), q[good])
            f = a.factor(i)
            Hn, keep = agree(kind, pf, qf, 0.25 * f if i > finest else max(0.12 * f, 0.2), H)
            if Hn is None or keep.sum() < NEED[kind]:
                continue
            H, share, count = Hn, keep.mean(), int(keep.sum())
            e = np.sqrt(((apply(H, pf) - qf) ** 2).sum(1))
            err = float(np.median(e[keep]))
            last = pf, qf, e, c[good]
    mv = Move(H, a.size, None, err, share)
    if last is None:
        mv.ok = False
        return mv
    if bend and len(last[0]) > 60:
        pf, qf, e, c = last
        near = e < max(6 * np.median(e), 3.0)
        d = qf[near] - apply(H, pf[near])
        mv.bend = smooth_mesh(pf[near], d, c[near] ** 4, a.size, bend)
        left = d - _sample(mv.bend, pf[near])
        mv.error = float(np.median(np.sqrt((left ** 2).sum(1))))
    i = min(finest + 1, len(a.levels) - 1)
    before, after = _close(a, b, np.eye(3), i), _close(a, b, H, i)
    mv.score = after
    mv.before = before
    mv.count = count
    area = abs(np.linalg.det(H[:2, :2]))
    mv.ok = bool(count >= 25 and share > 0.25 and 0.6 < area < 1.6 and after >= min(before - 0.05, 0.3))
    return mv


def lined_up(photo, move, y0, y1):
    """Rows y0..y1 of a photo as linear RGB in the reference's position; places it does not cover are NaN."""
    if move is None:
        return photo.rows(y0, y1)
    out, mx, my, sw = move.warp_rows(y0, y1, lambda a, b: photo.rows(a, b, True), photo.size[1])
    unroot(out, np.float32(photo.root_c), np.float32(photo.top))
    blank(out, mx, my, sw, photo.size[1], np.float32(np.nan))
    return out


def _sample(mesh, p):
    x, y = p[:, 0] / STEP, p[:, 1] / STEP
    i, j = np.clip(y.astype(int), 0, mesh.shape[0] - 2), np.clip(x.astype(int), 0, mesh.shape[1] - 2)
    fy, fx = (y - i)[:, None], (x - j)[:, None]
    return ((mesh[i, j] * (1 - fx) + mesh[i, j + 1] * fx) * (1 - fy) + (mesh[i + 1, j] * (1 - fx) + mesh[i + 1, j + 1] * fx) * fy)
