# SPDX-License-Identifier: MIT
"""How much was this photo smeared, compared with a sharp photo of the same subject?

Smear lowers fine detail by a known law. For a camera path with spread S (2 x 2 covariance, pixels squared) the power of the picture at the
frequency f falls by exp(-4 pi^2 f' S f) as long as the loss is not too large. So: the power spectrum of the photo divided by that of the sharp
photo, same piece of the subject; the subject, the lens and the camera's processing cancel. The spread is given as the length in pixels of a
straight, even smear with the same spread: length = sqrt(12 x spread). Works from coarse (1/16 size) to fine."""
import math
import numpy as np
import meta

N = 192                                                                  # tile, pixels at the level it is looked at
WIN = np.outer(np.hanning(N + 1)[:N], np.hanning(N + 1)[:N]).astype(np.float32)
FY, FX = np.meshgrid(np.fft.fftfreq(N), np.fft.rfftfreq(N), indexing="ij")
R, TH = np.hypot(FX, FY), np.arctan2(FY, FX)                             # half plane: -90..90 degrees
RAD = np.array([.0143, .0205, .029, .041, .055, .072, .09, .11, .135, .165, .2, .24, .285, .33, .38, .43])
NS = 8                                                                   # directions
GREEN = (np.add.outer(np.arange(N), np.arange(N)) % 2 == 1).astype(np.float32)


class Pic:
    """One photo. Greens of an uncompressed ARW (straight sensor values), or the brightness of a JPEG brought back to light values."""
    def __init__(self, path=None, m=None, raw=None, lum=None):
        self.m = m if m is not None else (meta.read(path, 1 << 20) if path else {})
        self.note, self.cache, self.scale, self.black = "", {}, 1.0, 0.0
        self._raw, self._lum, self.given = raw, lum, raw is not None or lum is not None
        if not self.given:
            self._open()
        self.is_raw = self._raw is not None
        self.h, self.w = (self._raw if self.is_raw else self._lum).shape

    @property
    def raw(self):                                                       # Bayer values; None for a JPG
        if self.is_raw and self._raw is None:
            self._open()
        return self._raw

    @property
    def lum(self):                                                       # light, 0..1; None for a raw
        if not self.is_raw and self._lum is None:
            self._open()
        return self._lum

    def rest(self):
        """Keeps the small versions only; the rest is read again when needed."""
        self.cache = {k: v for k, v in self.cache.items() if k >= 3}
        if not self.given:
            self._raw = self._lum = None

    def _open(self):
        m = self.m
        if m["kind"] == "arw":
            t = m["_tiff"]
            a = m["_ifd0"].get(0x14A)
            sub = t.ifd(t.val(a) if a[1] == 1 else t.val(a)[0])[0] if a else {}
            if sub and t.val(sub[0x103]) == 1:
                w, h = t.val(sub[0x100]), t.val(sub[0x101])
                x = np.memmap(m["path"], "<u2", "r", t.val(sub[0x111]), (h, w))
                self._raw, self.black = (x[12:4012, 24:6024] if (w, h) == (6048, 4024) else x[:h // 2 * 2, :w // 2 * 2]), 512.0
                return
            p = m["path"].with_suffix(".JPG")
            if p.exists():
                self._jpeg(open(p, "rb"))
                self.note = "compressed raw: used the JPEG beside it"
                return
            import io
            self._jpeg(io.BytesIO(meta.preview(meta.read(m["path"])) or b""))
            self.note = "compressed raw without a JPEG: only its small preview was used, smears below about 8 pixels cannot be seen"
        else:
            self._jpeg(open(m["path"], "rb"))

    def _jpeg(self, f):
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with f:
            im = Image.open(f).convert("L")
        w, h = im.size
        if h > w:
            im = im.rotate(90, expand=True)
            w, h = h, w
        a = np.asarray(im)
        self.scale = 6000 / w if w < 5000 else 1.0                       # sensor pixels per picture pixel
        s = np.arange(256) / 255
        self._lum = np.where(s < .04, s / 12.92, ((s + .055) / 1.055) ** 2.4).astype(np.float32)[a[:h // 16 * 16, :w // 16 * 16]]

    def level(self, k):
        """The whole picture, averaged over 2^k x 2^k sensor pixels (k >= 1)."""
        if k not in self.cache:
            if k == 1 and self.is_raw:
                x = (self.raw[0::2, 1::2].astype(np.float32) + self.raw[1::2, 0::2]) / 2 - self.black
            else:
                p = self.lum if k == 1 else self.level(k - 1)
                p = p[:p.shape[0] // 2 * 2, :p.shape[1] // 2 * 2]
                x = (p[0::2, 0::2] + p[1::2, 0::2] + p[0::2, 1::2] + p[1::2, 1::2]) / 4
            self.cache[k] = x
        return self.cache[k]

    def tile(self, k, y, x):
        """N x N values round the sensor pixel (y, x) at level k, and which of them count. None if it does not fit in."""
        if k:
            a, s = self.level(k), 1 << k
            i, j = int(round(y / s)) - N // 2, int(round(x / s)) - N // 2
            if i < 0 or j < 0 or i + N > a.shape[0] or j + N > a.shape[1]:
                return None, None
            return a[i:i + N, j:j + N], None
        i, j = (int(round(y)) - N // 2) // 2 * 2, (int(round(x)) - N // 2) // 2 * 2
        if i < 0 or j < 0 or i + N > self.h or j + N > self.w:
            return None, None
        if self.is_raw:
            return self.raw[i:i + N, j:j + N].astype(np.float32) - self.black, GREEN
        return self.lum[i:i + N, j:j + N], None


# ---- where is the same piece of the subject ----
def _prep(a, win):
    a = a / max(float(a.mean()), 1e-9) - 1
    return (a - a.mean()) * win


def _shift(a, b, soft=.35):
    """How far b's content lies from a's (dy, dx), and how clear the peak is."""
    w = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1])).astype(np.float32)
    A, B = np.fft.rfft2(_prep(a, w)), np.fft.rfft2(_prep(b, w))
    fy, fx = np.meshgrid(np.fft.fftfreq(a.shape[0]), np.fft.rfftfreq(a.shape[1]), indexing="ij")
    r = np.hypot(fy, fx)
    aA, aB = np.abs(A), np.abs(B)
    C = np.conj(A) * B / (aA * np.sqrt(aB) + 1e-3 * aA.max() * np.sqrt(aB.max()))
    C *= (r > .012) * np.exp(-(r / soft) ** 2)
    c = np.fft.irfft2(C, a.shape)
    y, x = divmod(int(np.argmax(c)), c.shape[1])
    top = c[y, x]
    q = top / (c.std() + 1e-12)

    def para(l, m, r_):
        d = l - 2 * m + r_
        return 0.0 if d == 0 else float(np.clip(.5 * (l - r_) / d, -.5, .5))
    sy = para(c[y - 1, x], top, c[(y + 1) % c.shape[0], x])
    sx = para(c[y, x - 1], top, c[y, (x + 1) % c.shape[1]])
    y = y - c.shape[0] if y > c.shape[0] // 2 else y
    x = x - c.shape[1] if x > c.shape[1] // 2 else x
    return y + sy, x + sx, q


class Map:
    """Place in the sharp photo -> place in the test photo: shift, turn, size."""
    def __init__(self, p, mid, mid2):
        self.p, self.mid, self.mid2 = p, mid, mid2

    def __call__(self, y, x):
        a, b, ty, tx = self.p
        y, x = y - self.mid[0], x - self.mid[1]
        return self.mid2[0] + a * y - b * x + ty, self.mid2[1] + b * y + a * x + tx


def align(ref, pic):
    """Map from ref to pic, or None when it is not the same subject (or there is nothing to see)."""
    a, b = ref.level(4), pic.level(4)
    h, w = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
    dy, dx, q = _shift(a[:h, :w], b[:h, :w])
    mid, mid2 = (ref.h / 2, ref.w / 2), (pic.h / 2, pic.w / 2)
    p = np.array([1.0, 0.0, dy * 16 + ref.h / 2 - pic.h / 2, dx * 16 + ref.w / 2 - pic.w / 2])
    for turn, k in ((0, 4), (1, 3), (2, 3)):
        s, m = 1 << k, (96 if k == 3 else 64)
        a, b = ref.level(k), pic.level(k)
        A, Y = [], []
        for cy in np.linspace(m * .5 * s + s, ref.h - m * .5 * s - s, 5):
            for cx in np.linspace(m * .5 * s + s, ref.w - m * .5 * s - s, 7):
                i, j = int(cy / s) - m // 2, int(cx / s) - m // 2
                ty, tx = Map(p, mid, mid2)(cy, cx)
                u, v = int(round(ty / s)) - m // 2, int(round(tx / s)) - m // 2
                if min(i, j, u, v) < 0 or i + m > a.shape[0] or j + m > a.shape[1] or u + m > b.shape[0] or v + m > b.shape[1]:
                    continue
                t = a[i:i + m, j:j + m]
                if t.std() < .012 * max(float(t.mean()), 1e-9):
                    continue
                e, f, q = _shift(t, b[u:u + m, v:v + m])
                y0, x0 = (i + m / 2) * s - mid[0], (j + m / 2) * s - mid[1]
                A += [[y0, -x0, 1, 0], [x0, y0, 0, 1]]
                Y += [(u + m / 2 + e) * s - mid2[0], (v + m / 2 + f) * s - mid2[1]]
        n = len(Y) // 2
        if n < 6:
            return None
        A, Y = np.array(A), np.array(Y)
        wt, lim = np.ones(n), (60.0 if turn == 0 else 24.0)
        for it in range(12):
            ww = np.repeat(wt, 2)
            sol = np.linalg.lstsq(A * ww[:, None], Y * ww, rcond=None)[0]
            e = np.hypot(*(Y - A @ sol).reshape(-1, 2).T)
            c = lim * (3 if it < 4 else 1)
            wt = np.where(e < c, (1 - (e / c) ** 2) ** 2, 0) + 1e-6
        good = e < lim
        if good.sum() < max(6, .3 * n):
            return None
        p = sol
    if abs(np.hypot(p[0], p[1]) - 1) > .15 or abs(np.degrees(np.arctan2(p[1], p[0]))) > 12:
        return None
    mp = Map(p, mid, mid2)
    mp.good, mp.of, mp.err = int(good.sum()), n, float(np.median(e[good]))
    v = [alike(ref, pic, mp, y, x) for y in np.linspace(500, ref.h - 500, 4) for x in np.linspace(500, ref.w - 500, 6)]
    v = [q for q in v if q is not None]
    mp.like = float(np.median(v)) if v else 0.0
    return mp if mp.like > .5 else None                                  # something fits everywhere, also between photos of different things: then this is about 0


def alike(ref, pic, mp, y, x, k=4, m=40):
    """How alike the two photos are round (y, x) once laid onto each other, coarse structure only: 1 the same, 0 nothing in common. None: nothing to see there."""
    s = 1 << k
    a, b = ref.level(k), pic.level(k)
    i, j = int(round(y / s)) - m // 2, int(round(x / s)) - m // 2
    if min(i, j) < 0 or i + m > a.shape[0] or j + m > a.shape[1]:
        return None
    Y, X = np.meshgrid(np.arange(i, i + m) * s, np.arange(j, j + m) * s, indexing="ij")
    ty, tx = mp(Y, X)
    ty, tx = ty / s, tx / s
    if ty.min() < 1 or tx.min() < 1 or ty.max() >= b.shape[0] - 3 or tx.max() >= b.shape[1] - 3:
        return None
    w = np.outer(np.hanning(m), np.hanning(m))
    u, v = a[i:i + m, j:j + m], _moved(b, ty, tx)
    if u.std() < .012 * max(float(u.mean()), 1e-9):
        return None
    u, v = (u - (u * w).sum() / w.sum()) * w, (v - (v * w).sum() / w.sum()) * w
    return float((u * v).sum() / math.sqrt(max((u * u).sum() * (v * v).sum(), 1e-30)))


# ---- spectra ----
_CELL = {}


def _cells(quin):
    """Which frequency cell (ring x direction) every point of the half plane belongs to; -1 = not used."""
    if quin not in _CELL:
        ring = np.searchsorted(RAD, R) - 1
        sec = np.floor((TH + np.pi / 2) / np.pi * NS + .5).astype(int) % NS
        ok = (ring >= 0) & (ring < len(RAD) - 1)
        if quin:
            ok &= np.abs(FX) + np.abs(FY) < .455                         # greens alone repeat the picture beyond this diamond
        _CELL[quin] = np.where(ok, ring * NS + sec, -1)
    return _CELL[quin]


def _power(pic, k, places):
    """Mean power spectrum of the pieces, each divided by its own brightness."""
    P, n = np.zeros(R.shape), 0
    for y, x in places:
        t, mask = pic.tile(k, y, x)
        if t is None:
            continue
        m = float(t.mean()) if mask is None else float((t * mask).sum() / mask.sum())
        if m <= 0:
            continue
        z = (t / m - 1) * WIN
        P += np.abs(np.fft.rfft2(z if mask is None else z * mask)) ** 2
        n += 1
    return P / max(n, 1)


def _floor(P, quin):
    """Noise: the quietest of the outermost stretches."""
    d = np.abs(FX) + np.abs(FY)
    zone = (d > .40) & (d < .47) if quin else (R > .47)
    s = np.floor((TH + np.pi / 2) / np.pi * 6).astype(int).clip(0, 5)
    return max(min(float(P[zone & (s == i)].mean()) for i in range(6)), 1e-30)


def fit(Pr, Pt, nr, nt, tiles, quin, con=(0.0, .08), fmax=.43):
    """Spread (2 x 2, pixels of this level, squared), the uncertainty of its total, how many cells were used, and the contrast of pic against ref
    (natural log of its power). con: what is known of that contrast before, and how well."""
    cell = _cells(quin)
    use = cell >= 0
    c = cell[use]
    n = np.bincount(c, minlength=(len(RAD) - 1) * NS).astype(float)
    S = lambda v: np.bincount(c, v[use], minlength=len(n)) / np.maximum(n, 1)
    pr, pt = S(Pr) - nr, S(Pt) - nt
    fx2, fxy, fy2, rr = S(FX * FX), S(FX * FY), S(FY * FY), S(R)
    ok = (n >= 1) & (pr > 3 * nr) & (rr < fmax)
    if ok.sum() < 8:
        return None
    y = np.log(np.maximum(pt, .05 * nt) / np.maximum(pr, 1e-30))
    X = np.c_[np.ones(len(n)), -4 * np.pi ** 2 * fx2, -8 * np.pi ** 2 * fxy, -4 * np.pi ** 2 * fy2]
    eff = np.maximum(n * max(tiles, 1) * .5, 1)
    pred, b = np.full(len(n), con[0]), np.array([con[0], 0, 0, 0])
    for it in range(16):
        if it == 0:
            k = ok & (rr < .06)                                          # start where every smear still leaves something
        else:
            k = ok & (pred - b[0] > np.log(.16)) & (np.exp(pred) * pr > 1.2 * nt)
        if k.sum() < 8:
            k = ok & (rr <= np.sort(rr[ok])[7] + 1e-9)
        sr, st = pr / nr, np.maximum(np.exp(np.minimum(pred, max(b[0], 0))) * pr / nt, .05)
        var = 2 / eff * (1 + 1 / st) ** 2 + 2 / eff * (1 + 1 / np.maximum(sr, .05)) ** 2 + .05 ** 2
        w = np.where(k, 1 / np.sqrt(var), 0)
        A, Y = np.vstack([X * w[:, None], [1 / con[1], 0, 0, 0]]), np.r_[y * w, con[0] / con[1]]
        b = np.linalg.lstsq(A, Y, rcond=None)[0]
        new = X @ b
        if it > 3 and np.abs(np.exp(np.clip(new, -40, 40)) - np.exp(pred))[ok].max() < 1e-3:
            break
        pred = np.clip(new if it < 2 else .5 * (new + pred), -40, 40)
    C = np.linalg.pinv(A.T @ A)
    e = Y - A @ b
    s2 = max(1.0, float((e ** 2).sum() / max((w > 0).sum() - 4, 1)))
    return np.array([[b[1], b[2]], [b[2], b[3]]]), float(np.sqrt(max(s2 * (C[1, 1] + C[3, 3] + 2 * C[1, 3]), 0))), int((w > 0).sum()), float(b[0])


# ---- JPGs: the camera's noise reduction leaves blotches that look like detail. They differ from photo to photo; the subject does not. ----
def _keys(t):
    """Weights of the four neighbours for a place t (0..1) between the middle two."""
    return [((-.5 * t + 1) * t - .5) * t, (1.5 * t - 2.5) * t * t + 1, ((-1.5 * t + 2) * t + .5) * t, (.5 * t - .5) * t * t]


_a = np.linspace(0, 1, 33)[:-1]
_g1 = lambda f: np.mean([sum(w * np.cos(2 * np.pi * f * (j - 1 - t)) for j, w in enumerate(_keys(t))) for t in _a], 0)
SOFT = _g1(FY) * _g1(FX)                                                 # what moving the picture onto the other one costs in fine detail


def _moved(a, y, x):
    """Picture a at the places y, x (level pixels, not whole numbers)."""
    i, j = np.floor(y).astype(np.int32), np.floor(x).astype(np.int32)
    wy, wx = _keys((y - i).astype(np.float32)), _keys((x - j).astype(np.float32))
    out = np.zeros(y.shape, np.float32)
    for u in range(4):
        for v in range(4):
            out += wy[u] * wx[v] * a[i + u - 1, j + v - 1]
    return out


def _shared(ref, pic, mp, k, places):
    """Mean of (spectrum of ref) x (spectrum of pic laid onto it): only what both photos show. None if the zone does not fit."""
    s = 1 << k
    a, b = (p.level(k) if k else p.lum for p in (ref, pic))
    I = [(int(round(y / s)) - N // 2, int(round(x / s)) - N // 2) for y, x in places]
    i0, j0 = min(i for i, _ in I), min(j for _, j in I)
    i1, j1 = max(i for i, _ in I) + N, max(j for _, j in I) + N
    Y, X = np.meshgrid(np.arange(i0, i1) * s, np.arange(j0, j1) * s, indexing="ij")
    ty, tx = mp(Y, X)
    ty, tx = ty / s, tx / s
    if ty.min() < 1 or tx.min() < 1 or ty.max() >= b.shape[0] - 3 or tx.max() >= b.shape[1] - 3:
        return None
    m = _moved(b, ty, tx)
    C, own = [], []
    for i, j in I:
        t, u = a[i:i + N, j:j + N], m[i - i0:i - i0 + N, j - j0:j - j0 + N]
        A, B = np.fft.rfft2((t / t.mean() - 1) * WIN), np.fft.rfft2((u / u.mean() - 1) * WIN)
        C.append(np.conj(A) * B)
        own.append(_shift(t, u))
    clear = [o for o in own if o[2] > 9 and math.hypot(o[0], o[1]) < 12]
    mid = np.median([o[:2] for o in clear], 0) if clear else (0.0, 0.0)
    out = np.zeros(R.shape)
    for c, o in zip(C, own):
        d = o[:2] if o[2] > 9 and math.hypot(o[0] - mid[0], o[1] - mid[1]) < 3 else mid
        out += (c * np.exp(2j * np.pi * (FY * d[0] + FX * d[1]))).real
    return out / len(C) / SOFT


def fit_shared(Pr, Pt, C, tiles, con=(0.0, .08), fmax=.36):
    """As fit(), without knowing the noise: only that it is about as strong in both photos. With S the subject, h the loss by smear, N the noise:
    Pr = S + N, Pt = S h^2 + N, C = S h  ->  h^2 + q h - 1 = 0 with q = (Pr - Pt) / C."""
    cell = _cells(False)
    use = cell >= 0
    c = cell[use]
    n = np.bincount(c, minlength=(len(RAD) - 1) * NS).astype(float)
    Z = lambda v: np.bincount(c, v[use], minlength=len(n)) / np.maximum(n, 1)
    pr, pt, cr = Z(Pr), Z(Pt), Z(C)
    fx2, fxy, fy2, rr = Z(FX * FX), Z(FX * FY), Z(FY * FY), Z(R)
    eff = np.maximum(n * max(tiles, 1) * .5, 1)
    err_c = np.sqrt(pr * pt / eff)                                       # chance alone gives this much in common
    ok = (n >= 1) & (rr < fmax) & (cr > 3 * err_c)
    if ok.sum() < 8:
        return None
    q = (pr - pt) / np.maximum(cr, 1e-30)
    h = (-q + np.sqrt(q * q + 4)) / 2
    y = 2 * np.log(np.clip(h, 1e-3, 50))
    X = np.c_[np.ones(len(n)), -4 * np.pi ** 2 * fx2, -8 * np.pi ** 2 * fxy, -4 * np.pi ** 2 * fy2]
    pred, b = np.full(len(n), con[0]), np.array([con[0], 0, 0, 0])
    for it in range(16):
        k = ok & ((rr < .06) if it == 0 else (pred - b[0] > np.log(.16)))
        if k.sum() < 8:
            k = ok & (rr <= np.sort(rr[ok])[7] + 1e-9)
        hh = np.exp(np.clip(pred, -6, 2) / 2)
        S = cr / hh
        noise = np.clip(pr - S, .02 * pr, None)
        st = np.maximum(S * hh ** 2 / noise, .02)
        var = 2 / eff * (1 + 1 / st) ** 2 + .05 ** 2 + (.25 / st) ** 2   # .25: the noise of two photos is not exactly alike
        w = np.where(k, 1 / np.sqrt(var), 0)
        A, Y = np.vstack([X * w[:, None], [1 / con[1], 0, 0, 0]]), np.r_[y * w, con[0] / con[1]]
        b = np.linalg.lstsq(A, Y, rcond=None)[0]
        new = X @ b
        if it > 3 and np.abs(np.exp(np.clip(new, -40, 40)) - np.exp(pred))[ok].max() < 1e-3:
            break
        pred = np.clip(new if it < 2 else .5 * (new + pred), -40, 40)
    V = np.linalg.pinv(A.T @ A)
    e = Y - A @ b
    s2 = max(1.0, float((e ** 2).sum() / max((w > 0).sum() - 4, 1)))
    return np.array([[b[1], b[2]], [b[2], b[3]]]), float(np.sqrt(max(s2 * (V[1, 1] + V[3, 3] + 2 * V[1, 3]), 0))), int((w > 0).sum()), float(b[0])


def _places(ref, k, where):
    """Middles of the pieces to look at round a zone (y, x, half its size), overlapping by half, all inside the picture."""
    size, step = N << k, (N << k) // 2
    where, out = where or (ref.h / 2, ref.w / 2, 640), []                # nothing named: the middle of the picture
    for c, full in ((where[0], ref.h), (where[1], ref.w)):
        a, b = size / 2 + 2, full - size / 2 - 2
        reach = max(where[2], step * .99)
        lo, hi = min(max(c - reach, a), b), max(min(c + reach, b), a)
        n = int((hi - lo) / step + .02)
        out.append([(lo + hi) / 2 + (i - n / 2) * step for i in range(n + 1)])
    return [(y, x) for y in out[0] for x in out[1]]


def refine(ref, pic, mp, y, x):
    """The map, put right for one zone: wide lenses bend, a turned camera sees another perspective."""
    k, s, m = 2, 4, 128
    a, b = ref.level(k), pic.level(k)
    i, j = int(np.clip(y / s - m / 2, 0, a.shape[0] - m)), int(np.clip(x / s - m / 2, 0, a.shape[1] - m))
    cy, cx = (i + m / 2) * s, (j + m / 2) * s
    ty, tx = mp(cy, cx)
    u, v = int(round(ty / s)) - m // 2, int(round(tx / s)) - m // 2
    if min(u, v) < 0 or u + m > b.shape[0] or v + m > b.shape[1] or a[i:i + m, j:j + m].std() < .012 * max(float(a[i:i + m, j:j + m].mean()), 1e-9):
        return mp
    dy, dx, q = _shift(a[i:i + m, j:j + m], b[u:u + m, v:v + m])
    ey, ex = (u + m / 2 + dy) * s - ty, (v + m / 2 + dx) * s - tx
    if q < 7 or math.hypot(ey, ex) > 60:
        return mp
    new = Map(mp.p + np.array([0, 0, ey, ex]), mp.mid, mp.mid2)
    new.good, new.of, new.err, new.like = mp.good, mp.of, mp.err, mp.like
    return new


def smear(ref, pic, mp, where=None, top=4):
    """How far pic is smeared against ref in a zone (y, x, half size; None = the middle). Sensor pixels: length (longest direction), across, total (both),
    signed (total, below 0 when pic is the sharper one), angle (0 = left/right, 90 = up/down), err (of total), S (the spread itself), level. None if it cannot be judged."""
    where = where or (ref.h / 2, ref.w / 2, 640)
    best, con = None, (0.0, .08)                                         # brightness is divided out, so in a raw the contrast is the same
    if not (ref.is_raw and pic.is_raw):                                  # a JPG exposed otherwise lies on another part of the tone curve: then the contrast has to be measured
        c = [p.level(3)[max(int(y / 8) - 60, 0):int(y / 8) + 60, max(int(x / 8) - 60, 0):int(x / 8) + 60].mean() for p, (y, x) in ((ref, where[:2]), (pic, mp(*where[:2])))]
        if abs(math.log2(max(float(c[1]), 1e-6) / max(float(c[0]), 1e-6))) > .25:
            con = (0.0, .8)
    for k in range(top, -1, -1):
        s = 1 << k
        if min(ref.h, ref.w) // s < N + 4 or min(pic.h, pic.w) // s < N + 4:
            continue
        pl = [p for p in _places(ref, k, where) if ref.tile(k, *p)[0] is not None and pic.tile(k, *mp(*p))[0] is not None]
        if not pl:
            continue
        Pr, Pt = _power(ref, k, pl), _power(pic, k, [mp(*p) for p in pl])
        quin = k == 0 and (ref.is_raw or pic.is_raw)
        r = None
        if not ref.is_raw and not pic.is_raw:
            C = _shared(ref, pic, mp, k, pl)
            r = fit_shared(Pr, Pt, C, len(pl), con) if C is not None else None
        else:
            r = fit(Pr, Pt, _floor(Pr, quin), _floor(Pt, quin), len(pl), quin, con)
        if r is None:
            continue
        S, err, n, c = r
        if con[1] > .1:
            con = (c, .15)                                               # from the coarse look on it is roughly known
        S = S * s * s * ref.scale ** 2
        if shape(S)["length"] / s / ref.scale > 13:                      # the coarser look before said less: the thing itself changed between the photos
            return None
        best = dict(shape(S), err=float(6 * err * s * s * ref.scale ** 2 / max(math.sqrt(12 * max(np.trace(S), 0)), .7)), level=k, cells=n)
        if best["length"] / s / ref.scale > 3.2:                         # finer steps would only see noise
            break
    if best:                                                             # 5 % is what the law of small smears leaves out; JPGs against raws of the same real photos: 15 % and half a pixel
        a, b = (.5, .15) if not (ref.is_raw and pic.is_raw) else (.15, .05)
        best["err"] = math.sqrt(best["err"] ** 2 + (a / 2) ** 2 + (b * best["total"] / 2) ** 2)
    return best


def shape(S):
    """The spread (2 x 2, x first) in words of smear."""
    lam, vec = np.linalg.eigh(S)
    L, t = np.sqrt(12 * np.maximum(lam, 0)), float(lam.sum())
    return dict(length=float(L[1]), across=float(L[0]), total=float(math.sqrt(12 * max(t, 0))), signed=float(np.sign(t) * math.sqrt(12 * abs(t))),
                angle=float(-np.degrees(np.arctan2(vec[1, 1], vec[0, 1])) % 180), S=S)
