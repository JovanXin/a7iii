"""Averages lined-up photos: like an ND filter (everything counts) or against noise (moving things are left out)."""
import cv2
import numba as nb
import numpy as np

from . import Problem
from .align import View, align, lined_up
from .demosaic import demosaic
from .frames import BAYER, Series, root, unroot


Q1, Q0, NONE = 40000.0, 4000.0, 65535                       # light kept as 16-bit numbers: v * Q1 + Q0; NONE = no data


@nb.njit(cache=True, parallel=True, fastmath=False)
def pack(img, out):
    for y in nb.prange(img.shape[0]):
        for x in range(img.shape[1]):
            for c in range(img.shape[2]):
                v = img[y, x, c]
                out[y, x, c] = NONE if v != v else np.uint16(min(max(v * Q1 + Q0 + 0.5, 0.0), 65534.0))


@nb.njit(cache=True, parallel=True, fastmath=True)
def add(total, weight, img, w):
    """total += img * w, weight += w for a packed picture. w is half the size of img."""
    hh, ww = w.shape
    for y in nb.prange(img.shape[0]):
        fy = max(min((y - 0.5) * 0.5, hh - 1.0), 0.0)
        y0 = min(int(fy), hh - 2)
        fy = np.float32(fy - y0)
        for x in range(img.shape[1]):
            if img[y, x, 0] == NONE:
                continue
            fx = max(min((x - 0.5) * 0.5, ww - 1.0), 0.0)
            x0 = min(int(fx), ww - 2)
            fx = np.float32(fx - x0)
            k = ((w[y0, x0] * (1 - fx) + w[y0, x0 + 1] * fx) * (1 - fy)
                 + (w[y0 + 1, x0] * (1 - fx) + w[y0 + 1, x0 + 1] * fx) * fy)
            if k <= 0:
                continue
            weight[y, x] += k
            for c in range(img.shape[2]):
                total[y, x, c] += k * ((np.float32(img[y, x, c]) - np.float32(Q0)) * np.float32(1 / Q1))


@nb.njit(cache=True, parallel=True, fastmath=False)
def add_plain(total, weight, img):
    """total += img and weight += 1 wherever there is data."""
    for y in nb.prange(img.shape[0]):
        for x in range(img.shape[1]):
            if img[y, x, 0] == img[y, x, 0]:
                weight[y, x] += 1
                for c in range(img.shape[2]):
                    total[y, x, c] += img[y, x, c]


@nb.njit(cache=True, parallel=True, fastmath=True)
def divide(total, weight):
    for y in nb.prange(total.shape[0]):
        for x in range(total.shape[1]):
            k = 1.0 / max(weight[y, x], 1e-25)
            for c in range(total.shape[2]):
                total[y, x, c] *= k
    return total


class Ghosts:
    """Compares photos with the reference and says, per place, how far each may be trusted.

    Differences count in units of the expected noise. Where the reference has detail, more is tolerated: tiny misfits and
    sub-pixel sampling differences look large there but do no harm."""

    def __init__(self, ref_small, noise, wb, soft, uneven=0.006):
        """uneven: brightness differences (share of the square root) that are accepted everywhere."""
        g = np.array(wb if wb is not None else (1, 1, 1), np.float32)
        self.c = np.float32(soft)
        # noise of the square root of a half-size pixel: constant for photon noise, green has two samples
        self.sd = np.sqrt(np.maximum(noise[0], 1e-9) * g / 4 * np.array([1, .5, 1])).astype(np.float32)
        self.ref = root(ref_small, self.c) / self.sd
        l = self.ref @ np.full(3, 1 / 3, np.float32)
        gx, gy = cv2.Sobel(l, cv2.CV_32F, 1, 0, ksize=3, scale=1 / 8), cv2.Sobel(l, cv2.CV_32F, 0, 1, ksize=3, scale=1 / 8)
        slope = cv2.GaussianBlur(cv2.dilate(gx * gx + gy * gy, np.ones((3, 3), np.uint8)), (0, 0), 1.5)
        m = cv2.GaussianBlur(l, (0, 0), 2)
        busy = np.maximum(cv2.GaussianBlur(l * l, (0, 0), 2) - m * m - 1 / 3, 0)
        self.fine = 0.06 * slope + 0.15 * busy + 1.45
        self.coarse = {}
        for k in (3, 8):
            self.coarse[k] = (2 / (k * k * 4 * np.pi) + 0.004 * self._shrink(slope, k) + 0.01 * self._shrink(busy, k)
                              + np.square(uneven * self._shrink(np.maximum(l, 0), k)))

    @staticmethod
    def _shrink(v, k):
        h, w = v.shape[0] // k, v.shape[1] // k
        return cv2.resize(v[:h * k, :w * k], (w, h), interpolation=cv2.INTER_AREA)

    def trust(self, small, strict=1.0, noisier=1.0):
        """Weight 0..1 for each half-size pixel; NaN (no data) gives 0. noisier: noise variance against the reference's."""
        d = root(small, self.c)
        d -= self.ref * self.sd
        d /= self.sd * np.float32(np.sqrt((1 + noisier) / 2))
        gone = np.isnan(d[..., 0])
        d[gone] = 0
        # fine test: is the difference larger than noise and small misfits explain?
        q = cv2.GaussianBlur((np.minimum(d * d, 30.0)).sum(2) / 6, (0, 0), 1.5)
        w = np.exp(-np.square(np.maximum(q - self.fine, 0) * 1.6 * strict))
        # coarse tests: faint but larger things, judged on averages in which the noise cancels
        for k, sd2 in self.coarse.items():
            m = cv2.GaussianBlur(self._shrink(d, k), (0, 0), 1.0)
            z = (m * m).sum(2) / 3 / sd2
            c = np.exp(-np.square(np.maximum(z - 5.0, 0) * 0.12 * strict))
            c = cv2.erode(c, np.ones((3, 3), np.uint8))
            c = cv2.resize(c, (c.shape[1] * k, c.shape[0] * k), interpolation=cv2.INTER_LINEAR)
            if c.shape != w.shape:
                c = cv2.copyMakeBorder(c, 0, w.shape[0] - c.shape[0], 0, w.shape[1] - c.shape[1], cv2.BORDER_REPLICATE)
            w = w * c
        w = cv2.GaussianBlur(cv2.erode(w, np.ones((3, 3), np.uint8)), (0, 0), 1.0)
        w[gone] = 0
        return w


def exposures(shots):
    """Exposure of each photo from the shooting data; None if any is missing."""
    e = np.array([s.exposure for s in shots], float)
    return None if np.any(e <= 0) else e


def brightness(a, b, nominal, H, size):
    """Exposure of b against a from the pictures themselves. a, b: small light pictures; H: movement from a to b.

    nominal: what the shooting data says; it is kept when the pictures give no clear answer."""
    h, w = a.shape[:2]
    k = size[0] / w
    S = np.array([[k, 0, (k - 1) / 2], [0, k, (k - 1) / 2], [0, 0, 1.0]])
    M = np.linalg.inv(S) @ H @ S
    b = cv2.warpPerspective(b, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT,
                            borderValue=(-1, -1, -1))
    lo, hi = np.minimum(a, b).min(2), np.maximum(a, b).max(2)
    ok = (hi < 0.75) & (lo > 0.004)
    if ok.sum() < max(400, 0.01 * h * w):
        if nominal is None:
            raise Problem('The exposures of these photos could not be worked out: they carry no shooting data and show '
                          'too little in common.')
        return nominal
    q = np.log2(b[ok].sum(1) / a[ok].sum(1))
    m = float(np.median(q))
    if nominal is not None and (abs(m - np.log2(nominal)) > 0.6 or np.median(np.abs(q - m)) > 0.25):
        return nominal
    return 2.0 ** m


def tiny(photo):
    """An eighth of the size, as light."""
    s = photo.small()
    h, w = s.shape[0] // 4 * 4, s.shape[1] // 4 * 4
    return cv2.resize(s[:h, :w], (w // 4, h // 4), interpolation=cv2.INTER_AREA)


def sharpness(photo):
    """How much fine detail a photo holds, whatever its brightness. Only for comparing photos of one scene."""
    v = View(photo).levels[1]
    d = v - cv2.GaussianBlur(v, (0, 0), 1.5)
    return float(np.mean(np.sort((d * d).ravel()[::3])[-v.size // 30:]) / np.mean(v * v))


def pick_reference(series, talk, limit=12):
    """The sharpest of the middle photos: it decides where moving things stand."""
    n = len(series)
    if n < 3:
        return 0
    a = max(0, n // 2 - limit // 2)
    idx = list(range(a, min(n, a + limit)))
    s = []
    for k, (i, p) in enumerate(series.each(idx)):
        talk.step('Looking for the sharpest photo', k + 1, len(idx))
        s.append(sharpness(p))
    talk.done()
    mid = min(range(len(idx)), key=lambda k: abs(idx[k] - n // 2))
    best = int(np.argmax(s))
    return idx[best] if s[best] > 1.08 * s[mid] else idx[mid]


def movements(series, ref, talk, how='auto', model='free', bend=12):
    """Lines all photos up with photo `ref`. Returns a list of Move (None = could not be lined up) and whether the
    camera stood still."""
    n = len(series)
    first = series.set_reference(ref) if series.wb is None else series.load(ref)
    va = View(first)
    del first
    if how == 'off':
        return [None] * n, True
    probe = sorted({0, n // 4, n // 2, 3 * n // 4, n - 1} - {ref})
    if how == 'auto':
        still = True
        for i in probe:
            m = align(va, View(series.load(i)), 'similar' if model != 'shift' else 'shift')
            if not m.ok or m.shift() > 0.35:
                still = False
                break
        if still:
            return [None] * n, True
    out = [None] * n
    order = [i for i in range(n) if i != ref]
    for k, (i, p) in enumerate(series.each(order)):
        talk.step('Lining up', k + 1, len(order))
        m = align(va, View(p), model, bend)
        out[i] = m
    talk.done()
    return out, False


BAND = 256


@nb.njit(cache=True, parallel=True, fastmath=False)
def _even_out(a, k, clipped):
    """Brings a photo to the reference's brightness. clipped: what to put where the photo was clipped (1 = white)."""
    for y in nb.prange(a.shape[0]):
        v = a[y].reshape(-1)
        for x in range(v.size):
            v[x] = min(v[x] * k, np.float32(1.0)) if v[x] < 0.985 else clipped


def average(shots, talk, how='auto', ghosts=False, strict=1.0, store=None):
    """The mean of all photos. ghosts=True leaves out whatever moved against the reference photo.

    store: a refine.Store that receives the sensor data of every photo used.

    Returns a dict with the linear picture and the facts needed to finish and describe it."""
    nominal = exposures(shots)
    if nominal is not None and nominal.max() / nominal.min() > 2.6:
        raise Problem('These photos have clearly different exposures (%.1f stops apart). For a bracket use "hdr".'
                      % np.log2(nominal.max() / nominal.min()))
    s = Series(shots)
    s.set_reference(len(shots) // 2)
    ref = pick_reference(s, talk) if ghosts else len(shots) // 2
    base = s.set_reference(ref)
    raw = base.mosaic is not None
    moves, still = movements(s, ref, talk, how)
    used, lost = 1, []
    n = len(shots)
    loose = not still and not ghosts and sum(m is not None and m.ok for m in moves) < (n - 1) / 2
    if loose:                                                # nearly everything moves (water): nothing to hold on to
        moves, still = [None] * n, True
    change = np.ones(n) if nominal is None else nominal / nominal[ref]
    first = tiny(base) if ghosts or np.abs(np.log2(change)).max() > 0.02 else None
    w0, h0 = s.size
    judge = Ghosts(base.small(), base.noise, base.wb, base.soft) if ghosts else None
    plain = raw and still                                    # nothing to resample: average the sensor data itself
    soft = base.soft
    total = base.mosaic[..., None].copy() if plain else base.rgb().copy() if base.mosaic is None else base.rgb()
    weight = np.ones((h0, w0), np.float32)
    kept = np.ones((h0 // 2, w0 // 2), np.float32)
    if store is not None:
        store.add(base, None, None)
    del base
    order = [i for i in range(n) if i != ref]
    tmp = np.empty((h0, w0, 1 if plain else 3), np.uint16) if judge else None
    small = np.empty((h0 // 2, w0 // 2, 3), np.float32) if judge else None
    for k, (i, p) in enumerate(s.each(order)):
        talk.step('Adding up', k + 1, n - 1)
        m = moves[i]
        if not still and (m is None or not m.ok):
            lost.append(shots[i].name)
            continue
        t = None
        if first is not None and (ghosts or abs(np.log2(change[i])) > 0.02):
            q = brightness(first, tiny(p), change[i], m.H if m is not None else np.eye(3), s.size)
            if abs(q - 1) > 0.004:
                # clipped here, but not in the reference: no data. In a long exposure bright glints must stay bright.
                _even_out(p.mosaic if p.mosaic is not None else p.rgb(), np.float32(1 / q), np.float32(np.nan if ghosts and q > 1 else 1))
        if judge and plain:
            pack(p.mosaic[..., None], tmp)
            small = p.small()
        elif plain:
            add_plain(total, weight, p.mosaic[..., None])
        else:
            for y in range(0, h0, BAND):
                e = min(y + BAND, h0)
                img = lined_up(p, m, y, e)
                if judge:
                    pack(img, tmp[y:e])
                    small[y // 2:e // 2] = cv2.resize(img, (w0 // 2, (e - y) // 2), interpolation=cv2.INTER_AREA)
                else:
                    add_plain(total[y:e], weight[y:e], img)
        if judge:
            t = judge.trust(small, strict)
            kept += t
            add(total, weight, tmp, t)
        if store is not None:
            store.add(p, m, t)
        used += 1
        del p
    talk.done()
    if used < 2:
        raise Problem('None of the photos could be lined up with %s. Do they show the same scene?' % shots[ref].name)
    del tmp, small, judge
    divide(total, weight)
    if plain:
        c = np.float32(soft)
        m = total[..., 0]
        total = np.empty((h0, w0, 3), np.float32)
        for y in range(0, h0, 512):
            a, b = max(y - 8, 0), min(y + 520, h0)
            total[y:y + 512] = unroot(demosaic(root(m[a:b], c), BAYER), c, np.float32(1.0))[y - a:min(y + 512, h0) - a]
    return dict(image=total, series=s, ref=ref, used=used, lost=lost, still=still, loose=loose, weight=weight,
                kept=kept if ghosts else None, moves=moves)
