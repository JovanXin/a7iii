"""Star trails and light trails: every place keeps the brightest it ever was, like Live Composite on Olympus cameras.

Plain "lighten" blending also keeps the brightest noise of all photos, which makes the sky grainy and too light. Here the
average of all photos is the base, and light is added only where a photo really was brighter than its noise explains.

Gaps between the photos are closed along the measured movement of the sky: a star is drawn on between two photos only if
the photo before, moved forward, and the photo after, moved back, both show it there. Planes and cars are left alone.
"""
import cv2
import numba as nb
import numpy as np

from . import Problem, color
from .align import agree, apply
from .demosaic import demosaic
from .frames import BAYER, Series, across, always_hot, fix_hot, root, unroot

BLOCK = 32
FULL = 60000.0                                               # added light is kept as 16-bit numbers: sqrt(light) * FULL
GREY = np.array([0.25, 0.5, 0.25], np.float32)


@nb.njit(cache=True, parallel=True, fastmath=True)
def _sum(m, total):
    for y in nb.prange(m.shape[0]):
        for x in range(m.shape[1]):
            for c in range(m.shape[2]):
                total[y, x, c] += m[y, x, c]


@nb.njit(cache=True, fastmath=True, inline='always')
def _soft(v, y, x):
    """A value of the block map v between its block centres."""
    fy = min(max((y + 0.5) / BLOCK - 0.5, 0.0), v.shape[0] - 1.0)
    fx = min(max((x + 0.5) / BLOCK - 0.5, 0.0), v.shape[1] - 1.0)
    i, j = min(int(fy), v.shape[0] - 2), min(int(fx), v.shape[1] - 2)
    fy, fx = fy - i, fx - j
    return np.float32((v[i, j] * (1 - fx) + v[i, j + 1] * fx) * (1 - fy) + (v[i + 1, j] * (1 - fx) + v[i + 1, j + 1] * fx) * fy)


@nb.njit(cache=True, parallel=True, fastmath=True)
def _over(m, base, y0, ratio, na, nb2, z):
    """How far each value lies above the average picture (times the photo's own general brightness), in units of noise."""
    n = m.shape[2]
    for y in nb.prange(m.shape[0]):
        for x in range(m.shape[1]):
            r = _soft(ratio, y0 + y, x)
            s = np.float32(0)
            for c in range(n):
                k = (y & 1) + (x & 1) if n == 1 else c
                b = base[y, x, c] * r
                s += (m[y, x, c] - b) / np.sqrt(na[k] * max(b, np.float32(0)) + nb2[k])
            z[y, x] = s / n


@nb.njit(cache=True, parallel=True, fastmath=True)
def _bin(z, first, out):
    """Half-size picture of z. Pixels that shine alone are held down: the light of a star always reaches those beside it."""
    h, w = z.shape
    for i in nb.prange(out.shape[0]):
        for j in range(out.shape[1]):
            s = np.float32(0)
            for a in (0, 1):
                y = first + 2 * i + a
                up, dn = max(y - 1, 0), min(y + 1, h - 1)
                for b in (0, 1):
                    x = 2 * j + b
                    near = 0.25 * (z[up, x] + z[dn, x] + z[y, max(x - 1, 0)] + z[y, min(x + 1, w - 1)])
                    s += min(z[y, x], np.float32(3.0) + np.float32(4.0) * max(near, np.float32(0)))
            out[i, j] = np.float32(0.5) * s


@nb.njit(cache=True, parallel=True, fastmath=True)
def _keep(m, base, ratio, gate, out):
    """The added light, weighted with its certainty (gate: half size, 0..1)."""
    hh, ww = gate.shape
    for y in nb.prange(m.shape[0]):
        fy = max(min((y - 0.5) * 0.5, hh - 1.0), 0.0)
        i = min(int(fy), hh - 2)
        fy = np.float32(fy - i)
        for x in range(m.shape[1]):
            fx = max(min((x - 0.5) * 0.5, ww - 1.0), 0.0)
            j = min(int(fx), ww - 2)
            fx = np.float32(fx - j)
            k = (gate[i, j] * (1 - fx) + gate[i, j + 1] * fx) * (1 - fy) + (gate[i + 1, j] * (1 - fx) + gate[i + 1, j + 1] * fx) * fy
            if k <= 0:
                for c in range(m.shape[2]):
                    out[y, x, c] = 0
                continue
            r = _soft(ratio, y, x)
            for c in range(m.shape[2]):
                d = m[y, x, c] - base[y, x, c] * r
                out[y, x, c] = np.uint16(min(np.sqrt(d * k), np.float32(1.05)) * np.float32(FULL) + np.float32(0.5)) if d > 0 else 0


@nb.njit(cache=True, parallel=True, fastmath=True)
def _raise(high, e, fade):
    for y in nb.prange(high.shape[0]):
        a, b = high[y].reshape(-1), e[y].reshape(-1)
        for x in range(a.size):
            v = np.uint16(a[x] * fade + np.float32(0.5)) if fade < 1 else a[x]
            a[x] = max(v, b[x])


@nb.njit(cache=True, parallel=True, fastmath=True)
def _bridge(high, before, after):
    """Adds what the photo before and the photo after agree on."""
    for y in nb.prange(high.shape[0]):
        a, p, q = high[y].reshape(-1), before[y].reshape(-1), after[y].reshape(-1)
        for x in range(a.size):
            v = min(p[x], q[x])
            if v > a[x]:
                a[x] = v


@nb.njit(cache=True, parallel=True, fastmath=True)
def _glide(src, top, H, out, y0):
    """out = the brighter of out and src moved by H (picture pixels to pixels of src, whose first row is `top`)."""
    h, w = src.shape[0], src.shape[1]
    n = out.shape[2]
    for i in nb.prange(out.shape[0]):
        y = y0 + i
        p, q, r = H[0, 1] * y + H[0, 2], H[1, 1] * y + H[1, 2], H[2, 1] * y + H[2, 2]
        for x in range(w):
            d = 1.0 / (H[2, 0] * x + r)
            u, v = (H[0, 0] * x + p) * d, (H[1, 0] * x + q) * d - top
            j, k = int(np.floor(u)), int(np.floor(v))
            if j < 1 or k < 1 or j >= w - 2 or k >= h - 2:
                continue
            f, g = np.float32(u - j), np.float32(v - k)
            a0, a1 = ((-0.5 * f + 1.0) * f - 0.5) * f, (1.5 * f - 2.5) * f * f + 1.0
            a2, a3 = ((-1.5 * f + 2.0) * f + 0.5) * f, (0.5 * f - 0.5) * f * f
            b0, b1 = ((-0.5 * g + 1.0) * g - 0.5) * g, (1.5 * g - 2.5) * g * g + 1.0
            b2, b3 = ((-1.5 * g + 2.0) * g + 0.5) * g, (0.5 * g - 0.5) * g * g
            for e in range(n):
                t = (y & 1) + (x & 1) if n == 1 else e
                s = np.float32(0)
                for l, m in ((-1, b0), (0, b1), (1, b2), (2, b3)):
                    s += m * (a0 * src[k + l, j - 1, t] + a1 * src[k + l, j, t] + a2 * src[k + l, j + 1, t]
                              + a3 * src[k + l, j + 2, t])
                if s > out[i, x, e]:
                    out[i, x, e] = np.uint16(min(s, np.float32(65535)))


def _slide(rgb, H, out):
    h, w = rgb.shape[:2]
    for y in range(0, h, 512):
        e = min(y + 512, h)
        v = apply(H, [[0, y], [w - 1, y], [0, e - 1], [w - 1, e - 1]])[:, 1]
        lo, hi = max(0, int(v.min()) - 3), min(h, int(v.max()) + 5)
        if hi - lo > 4:
            _glide(rgb[lo:hi], lo, H, out[y:e], y)


@nb.njit(cache=True, parallel=True, fastmath=True)
def _blend(total, m, take):
    for y in nb.prange(m.shape[0]):
        for x in range(m.shape[1]):
            k = _soft(take, y, x)
            if k > 0:
                for c in range(m.shape[2]):
                    total[y, x, c] += k * m[y, x, c]


@nb.njit(cache=True, parallel=True, fastmath=True)
def _mix(base, chosen, strong):
    for y in nb.prange(base.shape[0]):
        for x in range(base.shape[1]):
            k = _soft(strong, y, x)
            for c in range(base.shape[2]):
                base[y, x, c] = base[y, x, c] * (1 - k) + chosen[y, x, c]


@nb.njit(cache=True, parallel=True, fastmath=True)
def _add(img, light, tint):
    """img += light. The colour of each place comes from `tint`, a softened copy, the brightness from `light`."""
    for y in nb.prange(img.shape[0]):
        for x in range(img.shape[1]):
            l = 0.25 * light[y, x, 0] + 0.5 * light[y, x, 1] + 0.25 * light[y, x, 2]
            t = 0.25 * tint[y, x, 0] + 0.5 * tint[y, x, 1] + 0.25 * tint[y, x, 2]
            if l <= 0:
                continue
            k = l / t if t > 1e-9 else np.float32(0)
            for c in range(3):
                img[y, x, c] = min(img[y, x, c] + k * tint[y, x, c], np.float32(1.0))


def _light_up(img, high, sigma=1.8):
    """Adds the collected light (coded, see FULL) to the finished average. sigma: smoothing of its colour."""
    h, w, c = high.shape
    for y in range(0, h, 512):
        a, b = max((y - 16) & ~1, 0), min(y + 528, h)
        v = high[a:b].astype(np.float32) * np.float32(1 / FULL)
        v = np.maximum(demosaic(v[..., 0], BAYER), 0) if c == 1 else v
        v *= v
        t = cv2.GaussianBlur(v, (0, 0), sigma)
        e = min(y + 512, h)
        _add(img[y:e], v[y - a:e - a], t[y - a:e - a])


@nb.njit(cache=True, parallel=True, fastmath=True)
def _note(m, base, ratio, gate, extra):
    """Adds up what the photos show beyond the average where gate (half size) is open."""
    hh, ww = gate.shape
    for y in nb.prange(m.shape[0]):
        for x in range(m.shape[1]):
            k = gate[min(y // 2, hh - 1), min(x // 2, ww - 1)]
            if k > 0:
                r = _soft(ratio, y, x)
                for c in range(m.shape[2]):
                    extra[y, x, c] += k * (m[y, x, c] - base[y, x, c] * r)


@nb.njit(cache=True, parallel=True, fastmath=True)
def _without(base, extra, seen, n):
    """The average with the passing lights taken out again. seen: how often each place was lit (half size)."""
    hh, ww = seen.shape
    for y in nb.prange(base.shape[0]):
        for x in range(base.shape[1]):
            k = seen[min(y // 2, hh - 1), min(x // 2, ww - 1)]
            for c in range(base.shape[2]):
                extra[y, x, c] = base[y, x, c] - extra[y, x, c] / max(n - k, np.float32(1.0))


@nb.njit(cache=True, parallel=True, fastmath=True)
def _binned_light(m):
    """Half-size brightness of a mosaic."""
    out = np.empty((m.shape[0] // 2, m.shape[1] // 2), np.float32)
    for y in nb.prange(out.shape[0]):
        for x in range(out.shape[1]):
            out[y, x] = 0.25 * (m[2 * y, 2 * x] + m[2 * y, 2 * x + 1] + m[2 * y + 1, 2 * x] + m[2 * y + 1, 2 * x + 1])
    return out


def _step(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def data_of(photo):
    """The photo's light as (height, width, 1) for raw files or (height, width, 3) for finished pictures."""
    return photo.mosaic[..., None] if photo.mosaic is not None else photo.rgb()


def developed(base, soft):
    """A mosaic (h, w, 1) or RGB picture as full RGB, cut at 1."""
    if base.shape[2] == 3:
        return np.minimum(base, 1.0)
    h, w = base.shape[:2]
    k = np.float32(soft)
    out = np.empty((h, w, 3), np.float32)
    for y in range(0, h, 512):
        a, b = max(y - 8, 0), min(y + 520, h)
        out[y:y + 512] = unroot(demosaic(root(base[a:b, :, 0], k), BAYER), k, np.float32(1.0))[y - a:min(y + 512, h) - a]
    return out


def blocks(m):
    """General brightness, block by block. The darkest neighbour counts, so that single lights do not."""
    h, w = m.shape[:2]
    bh, bw = -(-h // BLOCK), -(-w // BLOCK)
    g = m[..., 0] if m.shape[2] == 1 else m[..., 1]
    if h % BLOCK or w % BLOCK:
        g = cv2.copyMakeBorder(g, 0, bh * BLOCK - h, 0, bw * BLOCK - w, cv2.BORDER_REFLECT_101)
    q = cv2.resize(g, (bw * 4, bh * 4), interpolation=cv2.INTER_AREA)
    q = cv2.erode(cv2.medianBlur(q, 5), np.ones((3, 3), np.uint8))
    return cv2.resize(q, (bw, bh), interpolation=cv2.INTER_AREA)


class Finder:
    """Finds the light a photo has beyond the average of all photos.

    A single photo must show it clearly. If the movement of the stars is known, faint stars may collect the evidence of
    several photos along their way, so that their trails do not break up into dots."""

    MEMORY = 0.8

    def __init__(self, base, series):
        self.base = base
        self.h, self.w, self.c = base.shape
        self.g = np.array(series.wb if self.c == 1 and series.wb is not None else (1, 1, 1), np.float32)
        self.back = self.past = self.seen = self.extra = None

    def follow(self, H):
        """H: movement of the stars from one photo to the next (full-size pixels)."""
        S = np.array([[2, 0, 0.5], [0, 2, 0.5], [0, 0, 1.0]])
        self.back = np.linalg.inv(S) @ H @ S
        self.past = None

    def strength(self, photo, r):
        """Half-size map: how clearly each place is brighter than the average, in units of its noise."""
        m = data_of(photo)
        h, w = self.h, self.w
        na, nb2 = np.float32(photo.noise[0]) * self.g, np.float32(photo.noise[1]) * self.g ** 2 + np.float32(1e-10)
        out = np.empty((h // 2, w // 2), np.float32)
        for y in range(0, h // 2 * 2, 512):
            e = min(y + 512, h // 2 * 2)
            a, b = max(0, y - 2), min(h, e + 2)
            z = np.empty((b - a, w), np.float32)
            _over(m[a:b], self.base[a:b], a, r, na, nb2, z)
            _bin(z, y - a, out[y // 2:e // 2])
        # faint lights show better a little smoothed; bright ones stand for themselves, so that no glow forms round them
        return np.maximum(self._units(cv2.GaussianBlur(np.minimum(out, 8.0), (0, 0), 0.7)), self._units(out) - 1.0)

    @staticmethod
    def _units(v):
        part = v[1::5, 1::3]
        mid = np.median(part)
        return (v - np.float32(max(mid, 0))) * np.float32(1 / max(1.4826 * np.median(np.abs(part - mid)), 1e-6))

    def learn(self, z, onward=True):
        """Adds a photo's map to the evidence collected so far, moved along with the stars."""
        if self.back is None:
            return z
        if self.past is not None:
            M = np.linalg.inv(self.back) if onward else self.back
            old = cv2.warpPerspective(self.past, M, (z.shape[1], z.shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                      borderMode=cv2.BORDER_CONSTANT)
            z = np.minimum(z, 8.0) + np.float32(self.MEMORY) * old
        else:
            z = np.minimum(z, 8.0)
        self.past = z
        return self._units(z)

    def turn(self):
        """After learning from later photos backwards: moves the evidence to the time before the first photo."""
        if self.past is not None:
            for _ in range(2):
                self.past = cv2.warpPerspective(self.past, self.back, (self.past.shape[1], self.past.shape[0]),
                                                flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT)

    def __call__(self, photo, r, out):
        z = self.strength(photo, r)
        gate = _step(z, 4.5, 7.0)
        if self.back is not None:
            gate = np.maximum(gate, _step(self.learn(z), 4.5, 7.0) * _step(z, -1.0, 1.0))
        gate = np.float32(gate)
        gate = np.maximum(gate, cv2.GaussianBlur(gate, (3, 3), 0.7))
        if self.seen is not None:
            wide = cv2.dilate(gate, np.ones((5, 5), np.uint8))
            self.seen += wide
            _note(data_of(photo), self.base, r, wide, self.extra)
        _keep(data_of(photo), self.base, r, gate, out)


# ---- the movement of the sky ---------------------------------------------------------------------------------------

def points(photo, base_light, limit=500):
    """The brightest small lights a photo has beyond the average: positions in full-size pixels, brightest first."""
    l = photo.small() @ GREY
    d = l - base_light * np.float32(np.median(l) / max(float(np.median(base_light)), 1e-9))
    g = cv2.GaussianBlur(d, (0, 0), 1.0)
    part = g[::5, ::3]
    unit = 1.4826 * np.median(np.abs(part - np.median(part))) + 1e-9
    mask = (g > 7 * unit).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    ok = (st[:, cv2.CC_STAT_AREA] >= 2) & (st[:, cv2.CC_STAT_AREA] <= 900)
    ok[0] = False
    yy, xx = np.nonzero(mask)
    i = lab[yy, xx]
    v = np.maximum(d[yy, xx].astype(float), 0)
    s = np.bincount(i, v, n)
    s = np.where(s <= 0, 1e-12, s)
    p = np.stack([np.bincount(i, v * xx, n) / s, np.bincount(i, v * yy, n) / s], 1)
    order = np.argsort(-np.where(ok, s, -1))[:min(limit, int(ok.sum()))]
    return p[order] * 2 + 0.5


def drift_of(pairs, size, reach):
    """The movement of the stars from one photo to the next, from several pairs of star lists. None if there is none.

    First every part of the picture votes for its own shift, then one common movement is fitted."""
    w, h = size
    nx, ny = 6, 4
    pairs = [(p, q) for p, q in pairs if len(p) and len(q)]
    if not pairs:
        return None
    reach = int(np.ceil(reach))
    bins = reach * 2 + 3
    votes = np.zeros((ny * nx, bins, bins), np.float32)
    for p, q in pairs:
        d = q[None] - p[:, None]
        i, j = np.nonzero((np.abs(d) <= reach).all(2))
        t = d[i, j]
        cell = (np.clip((p[i, 1] / h * ny).astype(int), 0, ny - 1) * nx + np.clip((p[i, 0] / w * nx).astype(int), 0, nx - 1))
        np.add.at(votes, (cell, np.round(t[:, 1] + reach + 1).astype(int), np.round(t[:, 0] + reach + 1).astype(int)), 1)
    a, b, weight = [], [], []
    for c in range(ny * nx):
        if votes[c].sum() < 8:
            continue
        v = cv2.GaussianBlur(votes[c], (0, 0), 1.2)
        y, x = np.unravel_index(v.argmax(), v.shape)
        if (v.max() - v.mean()) / (v.std() + 1e-6) < 6:
            continue
        m = np.array([(c % nx + 0.5) / nx * w, (c // nx + 0.5) / ny * h])
        a.append(m)
        b.append(m + [x - reach - 1, y - reach - 1])
        weight.append(v.max())
    if len(a) < 3:
        return None
    a, b, weight = np.array(a), np.array(b), np.array(weight)
    A = np.stack([(a[:, 0] - w / 2) / w, (a[:, 1] - h / 2) / w, np.ones(len(a))], 1)
    g = weight.copy()
    for _ in range(10):                                                       # a robust straight-line rule over the picture
        k = np.linalg.solve((A.T * g) @ A + np.eye(3) * 1e-6, (A.T * g) @ (b - a))
        e = np.sqrt(((A @ k - (b - a)) ** 2).sum(1))
        g = weight / (1 + (e / max(np.median(e), 0.7)) ** 2) ** 2
    H = np.eye(3)
    H[:2, :2] += k[:2].T / w
    H[:2, 2] = k[2] - k[:2].T @ np.array([w / 2, h / 2]) / w
    total = sum(len(p) for p, _ in pairs)
    for near in (4.0, 2.0, 1.5):
        P, Q = [], []
        for p, q in pairs:
            t = apply(H, p)
            d2 = ((t[:, None] - q[None]) ** 2).sum(2)
            j = d2.argmin(1)
            ok = d2[np.arange(len(p)), j] < near ** 2
            P.append(p[ok])
            Q.append(q[j[ok]])
        P, Q = np.concatenate(P), np.concatenate(Q)
        if len(P) < max(24, 0.15 * total):
            return None
        new, keep = agree('free' if len(P) > 60 else 'affine', P, Q, 0.4, H)
        if new is None or keep.sum() < 20:
            return None
        H = new
    H = H / np.cbrt(np.linalg.det(H))
    speed = np.sqrt(((apply(H, P[keep]) - P[keep]) ** 2).sum(1))
    return dict(H=H, speed=float(np.median(speed)), fastest=float(speed.max()), stars=int(keep.sum() / len(pairs)), where=P[keep],
                error=float(np.median(np.sqrt(((apply(H, P[keep]) - Q[keep]) ** 2).sum(1)))))


def part_of(H, t, size):
    """The movement for the share t of one interval."""
    s = max(size)
    N = np.array([[1 / s, 0, -0.5 * size[0] / s], [0, 1 / s, -0.5 * size[1] / s], [0, 0, 1.0]])
    X = N @ H @ np.linalg.inv(N) - np.eye(3)
    L, T = np.zeros((3, 3)), np.eye(3)
    for k in range(1, 14):                                                    # logarithm, then exponential, as series
        T = T @ X
        L += T * (1 if k % 2 else -1) / k
    E, T = np.eye(3), np.eye(3)
    for k in range(1, 14):
        T = T @ (L * t) / k
        E += T
    return np.linalg.inv(N) @ E @ N


def _guided(p, guide, r, eps):
    """Fits the mask p to the edges of the picture `guide` (guided filter; He, Sun and Tang, 2010)."""
    f = lambda v: cv2.blur(v, (2 * r + 1, 2 * r + 1))
    m, q = f(guide), f(p)
    a = (f(guide * p) - m * q) / (f(guide * guide) - m * m + eps)
    return np.clip(f(a) * guide + f(q - a * m), 0, 1)


def _seen(high, k=16):
    """Blocks of the picture in which some added light was found: proof of sky, apart from lamps and cars."""
    h, w = high.shape[0] // k * k, high.shape[1] // k * k
    return high[:h, :w].max(2).reshape(h // k, k, w // k, k).max((1, 3)) > 0


def _without_proof(sky, look, seen):
    """Takes parts out of the sky that are cut off from the rest by an edge and through which no star ever moved, though
    many should have: a roof or a hillside with the colour of the sky."""
    edge = np.zeros(sky.shape, np.uint8)
    for c in range(3):
        edge |= cv2.Canny(look[..., c], 12, 30)
    edge = cv2.dilate(edge, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(((sky > 0) & (edge == 0)).astype(np.uint8), connectivity=4)
    if n < 3:
        return sky
    big = cv2.resize(lab.astype(np.float32), (seen.shape[1], seen.shape[0]), interpolation=cv2.INTER_NEAREST).astype(int)
    blocks = np.bincount(big.ravel(), minlength=n).astype(float)
    hits = np.bincount(big.ravel(), seen.ravel().astype(float), n)
    main = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    share = hits[main] / max(blocks[main], 1)
    bad = (blocks * share >= 3) & (hits < 0.25 * blocks * share)
    bad[0] = bad[main] = False
    if not bad.any():
        return sky
    far = [cv2.distanceTransform(np.where(m, 0, 1).astype(np.uint8), cv2.DIST_L2, 5) for m in (bad[lab], lab == main)]
    return np.where((far[0] <= 4) & (far[0] < far[1]), 0, sky).astype(np.uint8)          # the edge itself goes to the nearer side


def sky_mask(img, series, stars, seen=None):
    """Which part of the picture is sky (half size, 1 = sky), worked out from places where moving stars were seen."""
    h, w = img.shape[0] // 2, img.shape[1] // 2
    half = cv2.resize(img[:h * 2, :w * 2], (w, h), interpolation=cv2.INTER_AREA)
    k = min(1.0, 1000.0 / max(w, h))
    sw, sh = int(round(w * k)), int(round(h * k))
    small = cv2.resize(half, (sw, sh), interpolation=cv2.INTER_AREA)
    # lift the picture so that sky and land differ clearly, and take the stars out
    small = small / max(float(np.quantile(small, 0.98)), 1e-6) * 0.5
    look = color.develop(np.clip(small, 0, 1), series.cam if series.cam is not None else np.eye(3), 'srgb', 8)
    look = cv2.medianBlur(look, 5)
    p = np.round(stars / 2 * k).astype(int)
    p = p[(p[:, 0] >= 0) & (p[:, 1] >= 0) & (p[:, 0] < sw) & (p[:, 1] < sh)]
    dots = np.ones((sh, sw), np.uint8)
    dots[p[:, 1], p[:, 0]] = 0
    far = cv2.distanceTransform(dots, cv2.DIST_L2, 5)
    m = np.full((sh, sw), cv2.GC_PR_BGD, np.uint8)
    m[far < 0.05 * sw] = cv2.GC_PR_FGD
    m[far < 2.5] = cv2.GC_FGD
    m[far > 0.35 * sw] = cv2.GC_BGD
    a, b = np.zeros((1, 65)), np.zeros((1, 65))
    try:
        cv2.setRNGSeed(1)
        cv2.grabCut(look[..., ::-1].copy(), m, None, a, b, 6, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return None
    sky = ((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(sky, connectivity=4)
    hits = np.bincount(lab[p[:, 1], p[:, 0]], minlength=n)
    keep = (hits >= max(3, 0.02 * len(p)))
    keep[0] = False
    sky = keep[lab].astype(np.uint8)
    if seen is not None:
        sky = _without_proof(sky, look, seen)
    n, lab, st, _ = cv2.connectedComponentsWithStats(1 - sky, connectivity=4)    # specks in the sky are sky
    keep = st[:, cv2.CC_STAT_AREA] >= 0.002 * sw * sh
    keep[0] = False
    sky = 1 - keep[lab].astype(np.uint8)
    if not 0.02 < sky.mean() < 0.995:
        return None
    up = cv2.resize(sky.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    guide = np.sqrt(np.maximum(half @ GREY, 0))
    guide = cv2.GaussianBlur(guide / max(float(np.quantile(guide, 0.98)), 1e-6), (0, 0), 0.8)
    r = int(np.ceil(1.5 / k)) + 2
    up = _guided(up, guide, r, 1e-3)
    return np.float32(_step(up, 0.15, 0.85))


@nb.njit(cache=True, parallel=True, fastmath=True)
def _swap(img, other, sky):
    """img where there is sky, other elsewhere. sky: half size."""
    hh, ww = sky.shape
    for y in nb.prange(img.shape[0]):
        fy = max(min((y - 0.5) * 0.5, hh - 1.0), 0.0)
        i = min(int(fy), hh - 2)
        fy = np.float32(fy - i)
        for x in range(img.shape[1]):
            fx = max(min((x - 0.5) * 0.5, ww - 1.0), 0.0)
            j = min(int(fx), ww - 2)
            fx = np.float32(fx - j)
            k = (sky[i, j] * (1 - fx) + sky[i, j + 1] * fx) * (1 - fy) + (sky[i + 1, j] * (1 - fx) + sky[i + 1, j + 1] * fx) * fy
            for c in range(3):
                img[y, x, c] = img[y, x, c] * k + other[y, x, c] * (1 - k)


def times(shots):
    """Seconds from the first photo to each photo; None if the files do not tell."""
    if any(s.taken is None for s in shots):
        return None
    t = np.array([(s.taken - shots[0].taken).total_seconds() for s in shots])
    return t if len(t) > 1 and np.all(np.diff(t) >= 0) and t[-1] > 0 else None


def _rhythm(shots):
    """Seconds between the starts of the photos: the usual value, each single one, and whether the files tell."""
    t = times(shots)
    if t is None:
        return 1.0, np.ones(len(shots) - 1), False
    steps = np.diff(t)
    usual = float(np.median(steps))
    if np.abs(steps - usual).max() <= 1.01:                                  # an even series: the average is more exact
        usual = float(t[-1] / len(steps))
    return max(usual, 1e-3), steps, True


# ---- the whole job ---------------------------------------------------------------------------------------------------

def trails(shots, talk, fill=True, comet=None, ground=None, lift=(1.35, 1.8)):
    """Joins the photos. fill: close the gaps between them. comet: let the trails fade; how many photos long a tail is
    (0 = the whole series). ground: 'average' keeps passing lights off the land, a Shot takes the land from that photo.
    lift: from how many times the usual brightness on a whole area is taken from the photo in which it was brightest.

    Returns a dict: image (linear), series, and facts for the report."""
    n = len(shots)
    if n < 2:
        raise Problem('Trails need at least 2 photos, better 30 or more. You gave %d.' % n)
    s = Series(shots)
    first = s.set_reference(n // 2)
    w, h = s.size
    c = 1 if first.mosaic is not None else 3
    soft = first.soft
    del first
    base = np.zeros((h, w, c), np.float32)
    level = np.zeros((n, -(-h // BLOCK), -(-w // BLOCK)), np.float32)
    noise = np.zeros((n, 2))
    hots = []
    for i, p in s.each(range(n)):
        talk.step('Averaging', i + 1, n)
        m = data_of(p)
        _sum(m, base)
        noise[i] = p.noise
        level[i] = blocks(m)
        hots.append(p.hot)
        del p, m
    talk.done()
    base *= np.float32(1.0 / n)
    typical = level.mean(0)
    floor = 0.25 * float(np.median(typical)) + 4e-4
    ratio = np.stack([cv2.GaussianBlur(r, (0, 0), 1.0) for r in (level + floor) / (typical + floor)])
    # places that were clearly brighter as a whole in some photo (a wall lit with a torch, dawn) are taken from that photo
    strong = np.float32(_step(ratio.max(0), *lift))
    winner = ratio.argmax(0)
    broad = float((strong > 0.5).mean())
    find = Finder(base, s)
    s.known = always_hot(hots, w)
    # how do the stars move?
    usual, steps, timed = _rhythm(shots)
    even = np.abs(steps - usual) <= max(1.01, 0.05 * usual)
    drift, gap = None, None
    if n > 2 and (fill or ground is not None) and even.any():
        good = np.nonzero(even)[0]
        pick = sorted({int(good[int(round(v))]) for v in np.linspace(0, len(good) - 1, min(8, len(good)))})
        small = (_binned_light(base[..., 0]) if c == 1 else
                 cv2.resize(base[:h // 2 * 2, :w // 2 * 2], (w // 2, h // 2), interpolation=cv2.INTER_AREA) @ GREY)
        order = sorted({j for i in pick for j in (i, i + 1)})
        seen = {}
        for k, (i, p) in enumerate(s.each(order)):
            talk.step('Following the stars', k + 1, len(order))
            seen[i] = points(p, small)
            del p
        talk.done()
        reach = 60.0
        if timed and shots[0].focal:
            reach = float(np.clip(usual * 7.292e-5 * shots[0].focal / (35.9 / max(w, h)) * 1.6 + 4, 8, 150))
        drift = drift_of([(seen[i], seen[i + 1]) for i in pick], (w, h), reach)
        del small, seen
    bridging = bool(fill and drift and drift['speed'] > 0.5)
    if bridging:
        shutter = shots[n // 2].shutter
        gap = float(np.clip(usual - shutter, 0, usual)) if timed and shutter else 0.05 * usual
        open_ = max(usual - gap, 0.02 * usual)                               # the part of the interval that was exposed
        far = gap + min(2.5 / drift['speed'], 0.4) * usual                   # a little overlap hides the soft ends
        parts = int(np.ceil(far / (0.8 * open_)))
        bridging = parts <= 12                                               # beyond that it would be guessing
    if bridging:
        moves = [(part_of(drift['H'], -far * k / parts / usual, (w, h)), part_of(drift['H'], far * k / parts / usual, (w, h)))
                 for k in range(1, parts + 1)]
        ahead, behind = np.zeros((h, w, c), np.uint16), np.zeros((h, w, c), np.uint16)
    if drift and drift['speed'] > 0.5:
        find.follow(drift['H'])
        warm = list(range(min(8, n - 1), 0, -1))                             # so that the first photos have evidence, too
        for k, (i, p) in enumerate(s.each(warm)):
            find.learn(find.strength(p, ratio[i]), False)
            del p
        find.turn()
    fade = 1.0 if comet is None else float(np.sqrt(0.03 ** (1.0 / max(comet or n, 2))))     # 3 % of the light at the end
    high, e = np.zeros((h, w, c), np.uint16), np.empty((h, w, c), np.uint16)
    chosen = np.zeros((h, w, c), np.float32) if broad else None
    if ground == 'average' and drift:
        find.extra, find.seen = np.zeros((h, w, c), np.float32), np.zeros((h // 2, w // 2), np.float32)
    for i, p in s.each(range(n)):
        talk.step('Adding the trails', i + 1, n)
        find(p, ratio[i], e)
        if broad:
            take = np.where(winner == i, strong, 0).astype(np.float32)
            if take.max() > 0:
                _blend(chosen, data_of(p), take)
        del p
        _raise(high, e, np.float32(fade))
        if bridging:
            if c == 1:
                src = np.empty((h, w, 3), np.float32)
                for y in range(0, h, 512):
                    a, b = max(y - 8, 0), min(y + 520, h)
                    src[y:y + 512] = demosaic(e[a:b, :, 0].astype(np.float32), BAYER)[y - a:min(y + 512, h) - a]
            else:
                src = e.astype(np.float32)
            if i and even[i - 1]:
                behind[:] = 0
                for _, back in moves:
                    _slide(src, back, behind)
                _bridge(high, ahead, behind)
            if i < n - 1 and even[i]:
                ahead[:] = 0
                for on, _ in moves:
                    _slide(src, on, ahead)
            del src
    talk.done()
    across(high[..., 0], s.known, True)                                       # over hot pixels the trail is drawn on
    hot = 0
    if c == 1:                                                                # hot pixels stay in place: easy to tell in the average
        a, b = noise.mean(0)
        hot = int(np.median([len(q) for q in hots])) + len(fix_hot(base[..., 0], a / n, b / n + 1e-9, 1.5))
    extra = find.extra
    if extra is not None:
        _without(base, extra, find.seen, np.float32(n))
        if c == 1:
            fix_hot(extra[..., 0], a / n, b / n + 1e-9, 1.5)
    if broad:
        _mix(base, chosen, strong)
        del chosen
    del e
    img = developed(base, soft)
    del base, find
    sky = land = None
    if ground == 'average' and drift:
        sky = sky_mask(img, s, drift['where'], _seen(high))
        if sky is not None:
            land = developed(extra, soft)
            extra = None
    elif ground is not None and drift:
        q = Series(shots + [ground])
        q.wb, q.size, q.soft = s.wb, s.size, s.soft
        land = q.load(n).rgb()
        sky = sky_mask(land, s, drift['where'], _seen(high))                               # sky and land differ most in this photo
        if sky is not None:                                                   # its own, brighter sky must not show at the edge
            sky = cv2.GaussianBlur(cv2.dilate(sky, np.ones((3, 3), np.uint8)), (0, 0), 0.6)
    _light_up(img, high)
    if sky is not None:
        _swap(img, land, sky)
        del land
    return dict(image=img, sky=sky, series=s, ref=n // 2, used=n, drift=drift, gap=gap, filled=bridging, hot=hot,
                broad=broad, interval=usual if timed else None)
