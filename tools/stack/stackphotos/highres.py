"""Hand-held high resolution: a larger picture from slightly shifted photos, and an honest measure of what it gained."""
import cv2
import numpy as np

from . import Problem, refine
from .frames import root
from .merge import average


def _rings(a, b, bins=24):
    """How well two pictures agree at each fineness of detail: ring correlation, from coarse to the finest possible."""
    n = a.shape[0]
    win = np.hanning(n)[:, None] * np.hanning(n)[None]
    A, B = [np.fft.rfft2((v - v.mean()) * win) for v in (a, b)]
    fy, fx = np.fft.fftfreq(n)[:, None], np.fft.rfftfreq(n)[None]
    r = np.minimum((np.sqrt(fx * fx + fy * fy) / 0.5 * bins).astype(int), bins).ravel()
    s = lambda v: np.bincount(r, v.ravel(), bins + 1)[:bins]
    return s((A * B.conj()).real), s(np.abs(A) ** 2), s(np.abs(B) ** 2)


def _limit(c, level=0.5):
    """The fineness (0..1 of the picture's own limit) up to which the curve c stays above level. What comes back after a dip
    does not count: at the finest sizes both halves of a series can share the same false pattern."""
    c = np.minimum.accumulate(np.convolve(np.pad(c, 1, mode='edge'), [.25, .5, .25], 'valid'))
    n = len(c)
    for i in range(2, n):
        if c[i] < level:
            t = (c[i - 1] - level) / max(c[i - 1] - c[i], 1e-9)
            return (i - 0.5 + np.clip(t, 0, 1)) / n
    return 1.0


def detail_gain(first, r, store, scale, size=256, spots=9):
    """How much finer the real detail is than in one photo, measured on the photos themselves.

    The series is split in two halves that share nothing, and both are built up separately: only detail that shows in
    both is real. A single photo is then held against the half it is not part of. The limit is where half of the structure
    is true detail, for one photo and for the merged picture alike. 5 % are taken off for safety: in 36 made-up series with
    known truth the factor then was 0.73 to 1.01 times the real one, so it rather says too little. first: the reference photo (the store's first). Returns the
    factor and the limits of one photo and of the merged picture in line pairs per 1000 pixels of one photo (a photo can
    hold at most 500)."""
    s = r['series']
    w, h = s.size
    n = len(store.items)
    if n < 8:                                                                   # halves of fewer photos prove nothing
        return 1.0, 0.0, 0.0
    # the places with most fine structure, away from the borders and from moving things
    g = r['image'][::2, ::2, 1]
    e = np.abs(g - cv2.GaussianBlur(g, (0, 0), 1.5)) / np.sqrt(np.maximum(g, 0) + 0.003)
    raw = int(round(size / scale))                                              # a spot is size x size output pixels
    ny, nx = (h - 64) // raw, (w - 64) // raw
    if ny < 1 or nx < 1:
        return 1.0, 0.0, 0.0
    tile = np.array([[e[(32 + y * raw) // 2:(32 + (y + 1) * raw) // 2, (32 + x * raw) // 2:(32 + (x + 1) * raw) // 2].mean()
                      for x in range(nx)] for y in range(ny)])
    if r['kept'] is not None:
        k = cv2.resize(r['kept'], (nx, ny), interpolation=cv2.INTER_AREA) / r['kept'].max()
        tile = np.where(k > 0.8, tile, tile * 0.2)
    per = max(spots // 3, 2)
    rows = np.argsort(-np.sort(tile, 1)[:, -per:].sum(1))[:3]
    sums = np.zeros((2, 3, 24))
    c = np.float32(0.003)
    zero = np.zeros((h, w, 3), np.float32)                                      # both halves start from nothing
    for y in rows:
        cols = np.argsort(-tile[y])[:per]
        y0 = 32 + int(y) * raw
        o0 = int(round(y0 * scale))
        half = []
        for part in (range(0, n, 2), range(1, n, 2)):
            got = []
            refine.refine(zero, store, scale, 4, None, lambda yy, p: got.append(p.copy()), use=list(part), band=size,
                          rows=(o0, o0 + size))
            half.append(root(got[0][..., 1].copy(), c))
        lo, hi = max(0, y0 - 8), min(h, y0 + raw + 8)
        v = root(first.rows(lo, hi)[..., 1].copy(), c)
        mx, my = np.meshgrid((np.arange(int(w * scale)) + .5) / scale - .5, (np.arange(o0, o0 + size) + .5) / scale - .5 - lo)
        one = cv2.remap(v, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
        for x in cols:
            x0 = int(round((32 + int(x) * raw) * scale))
            for i, (p, q) in enumerate(((half[0], half[1]), (one, half[1]))):
                u, v = p[:, x0:x0 + size], q[:, x0:x0 + size]
                if u.shape == (size, size) and np.isfinite(u).all() and np.isfinite(v).all():
                    sums[i] += np.stack(_rings(u, v))
    both, single = [np.maximum(v[0], 0) / np.sqrt(v[1] * v[2] + 1e-20) for v in sums]
    single = np.where(both > 0.15, single ** 2 / np.maximum(both, 0.15), 0)     # share of true detail in one photo
    many = 2 * both / (1 + both)                                                # share of true detail in all photos together
    lim = [_limit(v) * 500 * scale for v in (single, many)]
    lim[0] = min(lim[0], 500.0)
    return max(0.95 * lim[1] / max(lim[0], 1e-6), 1.0), lim[0], lim[1]


def highres(shots, talk, scale=None, finish=None):
    """Merges a hand-held series into a picture `scale` times larger (None: chosen from what the series really holds).

    finish(size, series) must return an object with put(y, rows). Returns a dict of facts."""
    if len(shots) < 4:
        raise Problem('High resolution needs at least 4 photos of the same scene, better 16 to 20. You gave %d.' % len(shots))
    store = refine.Store()
    try:
        r = average(shots, talk, ghosts=True, store=store)
        s = r['series']
        facts = dict(used=r['used'], lost=r['lost'], still=r['still'], ref=r['ref'], scale=1.0, gain=1.0, one=0.0, many=0.0)
        size = s.size
        if r['still']:
            out = finish(size, s)
            for y in range(0, size[1], 512):
                out.put(y, r['image'][y:y + 512])
            return dict(facts, out=out)
        talk.say('   Measuring how much real detail the series holds ...')
        gain, one, many = detail_gain(s.load(r['ref']), r, store, 2.0)
        if scale is None:
            scale = 2.0 if gain >= 1.35 else 1.5
        w, h = int(round(size[0] * scale)) // 2 * 2, int(round(size[1] * scale)) // 2 * 2
        out = finish((w, h), s)
        refine.refine(r['image'], store, scale, 4, talk, out.put, band=512)
        return dict(facts, out=out, scale=scale, gain=gain, one=one, many=many)
    finally:
        store.close()
