# SPDX-License-Identifier: MIT
"""How much was this photo smeared, compared with a sharp photo of the same subject?

Smear lowers fine detail by a known law. For a camera path with spread S (2 x 2 covariance, pixels squared) the power of the picture at the
frequency f falls by exp(-4 pi^2 f' S f) as long as the loss is not too large. So: the power spectrum of the photo divided by that of the sharp
photo, same piece of the subject; the subject, the lens and the camera's processing cancel. The spread is given as the length in pixels of a
straight, even smear with the same spread: length = sqrt(12 x spread). Works from coarse (1/16 size) to fine."""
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
        self.raw, self.lum = raw, lum                                    # raw: Bayer; lum: linear 0..1
        if raw is None and lum is None:
            self._open()
        self.h, self.w = (self.raw if self.raw is not None else self.lum).shape

    def _open(self):
        m = self.m
        if m["kind"] == "arw":
            t = m["_tiff"]
            a = m["_ifd0"].get(0x14A)
            sub = t.ifd(t.val(a) if a[1] == 1 else t.val(a)[0])[0] if a else {}
            if sub and t.val(sub[0x103]) == 1:
                w, h = t.val(sub[0x100]), t.val(sub[0x101])
                x = np.memmap(m["path"], "<u2", "r", t.val(sub[0x111]), (h, w))
                self.raw, self.black = (x[12:4012, 24:6024] if (w, h) == (6048, 4024) else x[:h // 2 * 2, :w // 2 * 2]), 512.0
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
        self.lum = np.where(s < .04, s / 12.92, ((s + .055) / 1.055) ** 2.4).astype(np.float32)[a[:h // 16 * 16, :w // 16 * 16]]

    def level(self, k):
        """The whole picture, averaged over 2^k x 2^k sensor pixels (k >= 1)."""
        if k not in self.cache:
            if k == 1 and self.raw is not None:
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
        if self.raw is not None:
            return self.raw[i:i + N, j:j + N].astype(np.float32) - self.black, GREEN
        return self.lum[i:i + N, j:j + N], None

    def drop(self):
        self.cache = {}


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
    return mp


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


def fit(Pr, Pt, nr, nt, tiles, quin, fmax=.43):
    """Spread (2 x 2, pixels of this level, squared), the uncertainty of its total, and how many cells were used."""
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
    pred = np.zeros(len(n))
    for it in range(16):
        if it == 0:
            k = ok & (rr < .06)                                          # start where every smear still leaves something
        else:
            k = ok & (pred > np.log(.16)) & (np.exp(pred) * pr > 1.2 * nt)
        if k.sum() < 8:
            k = ok & (rr <= np.sort(rr[ok])[7] + 1e-9)
        sr, st = pr / nr, np.maximum(np.exp(np.minimum(pred, 0)) * pr / nt, .05)
        var = 2 / eff * (1 + 1 / st) ** 2 + 2 / eff * (1 + 1 / np.maximum(sr, .05)) ** 2 + .05 ** 2
        w = np.where(k, 1 / np.sqrt(var), 0)
        A = np.vstack([X * w[:, None], [1 / .08, 0, 0, 0]])              # brightness is already divided out: the constant stays near 0
        Y = np.r_[y * w, 0]
        b = np.linalg.lstsq(A, Y, rcond=None)[0]
        new = X @ b
        if it > 3 and np.abs(np.exp(new) - np.exp(pred))[ok].max() < 1e-3:
            break
        pred = new if it < 2 else .5 * (new + pred)
    C = np.linalg.pinv(A.T @ A)
    e = Y - A @ b
    s2 = max(1.0, float((e ** 2).sum() / max((w > 0).sum() - 4, 1)))
    return np.array([[b[1], b[2]], [b[2], b[3]]]), float(np.sqrt(max(s2 * (C[1, 1] + C[3, 3] + 2 * C[1, 3]), 0))), int((w > 0).sum())


def _places(ref, k, where):
    """Middles of the pieces to look at: the middle of the picture, or one corner (-1 or 1, -1 or 1)."""
    size, step = N << k, (N << k) // 2
    if where == "middle":
        hy, hx = min(ref.h / 2 - size / 2 - 2, max(640, size)), min(ref.w / 2 - size / 2 - 2, max(640, size))
        f = lambda c, h: np.arange(-(h // step), h // step + 1) * step + c
        return [(y, x) for y in f(ref.h / 2, hy) for x in f(ref.w / 2, hx)]
    m = {0: 4, 1: 2}.get(k, 1)
    return [(ref.h / 2 + where[0] * (ref.h / 2 - size / 2 - 8 - i * step), ref.w / 2 + where[1] * (ref.w / 2 - size / 2 - 8 - j * step))
            for i in range(m) for j in range(m)]


def smear(ref, pic, mp, where="middle"):
    """dict: length (longest direction), across, total (both), angle, err (of total), level; sensor pixels. None if it cannot be judged."""
    best = None
    for k in range(4 if where == "middle" else 2, -1, -1):
        s = 1 << k
        if min(ref.h, ref.w) // s < N or min(pic.h, pic.w) // s < N:
            continue
        pl = [p for p in _places(ref, k, where) if ref.tile(k, *p)[0] is not None and pic.tile(k, *mp(*p))[0] is not None]
        if not pl:
            continue
        Pr, Pt = _power(ref, k, pl), _power(pic, k, [mp(*p) for p in pl])
        quin = k == 0 and (ref.raw is not None or pic.raw is not None)
        r = fit(Pr, Pt, _floor(Pr, quin), _floor(Pt, quin), len(pl), quin)
        if r is None:
            continue
        S, err, n = r
        lam, vec = np.linalg.eigh(S * s * s)
        L = np.sqrt(12 * np.maximum(lam, 0))
        tot = float(np.sqrt(12 * max(lam.sum(), 0)))
        best = dict(length=float(L[1]) * ref.scale, across=float(L[0]) * ref.scale, total=tot * ref.scale,
                    angle=float(np.degrees(np.arctan2(vec[1, 1], vec[0, 1])) % 180), err=float(6 * err * s * s / max(tot, .7)) * ref.scale, level=k, cells=n)
        if L[1] / s > 3.2:                                               # finer steps would only see noise
            break
    return best
