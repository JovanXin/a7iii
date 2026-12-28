"""Light painting, car lights, fireworks: every place and colour keeps the brightest it was in any photo.

Plain "lighten" blending keeps the brightest noise of all photos along with it. Here the picture is made in two steps:
1. The soft light on larger areas: each area and colour comes from the photo that lit it best; photos that are equally
   bright there are averaged, which takes noise out of everything that was never lit.
2. Thin and sharp lights: whatever a photo shows beyond that, clearly above its noise, is added.
"""
import cv2
import numba as nb
import numpy as np

from . import Problem
from .align import View, align
from .frames import Series, always_hot, fix_hot
from .trails import BLOCK, _keep, _light_up, _raise, _soft, _step, data_of, developed


def _broad(small):
    """General brightness per block and colour. The darkest neighbours count, so that thin lights do not matter."""
    h, w = small.shape[:2]
    b = BLOCK // 2                                           # small is half size
    bh, bw = -(-h // b), -(-w // b)
    if h % b or w % b:
        small = cv2.copyMakeBorder(small, 0, bh * b - h, 0, bw * b - w, cv2.BORDER_REFLECT_101)
    q = cv2.resize(small, (bw * 4, bh * 4), interpolation=cv2.INTER_AREA)
    q = cv2.erode(cv2.medianBlur(q, 5), np.ones((3, 3), np.uint8))
    return cv2.GaussianBlur(cv2.resize(q, (bw, bh), interpolation=cv2.INTER_AREA), (0, 0), 0.7)


@nb.njit(cache=True, parallel=True, fastmath=True)
def _add(m, k, total):
    """total += m * k. k: one weight per block and colour."""
    n = m.shape[2]
    for y in nb.prange(m.shape[0]):
        for x in range(m.shape[1]):
            for c in range(n):
                i = (y & 1) + (x & 1) if n == 1 else c
                total[y, x, c] += _soft(k[i], y, x) * m[y, x, c]


@nb.njit(cache=True, parallel=True, fastmath=True)
def _cells(m, base, more, na, nb2, out):
    """How far each half-size cell lies above the base, per colour, in units of the expected noise.

    more: noise of the base itself, per block and colour (1 = as much as one photo). Single hot pixels are held down."""
    n = m.shape[2]
    for i in nb.prange(out.shape[0]):
        for j in range(out.shape[1]):
            s0 = s1 = s2 = np.float32(0)
            for a in (0, 1):
                y = 2 * i + a
                for b in (0, 1):
                    x = 2 * j + b
                    for c in range(n):
                        k = a + b if n == 1 else c
                        v = max(base[y, x, c], np.float32(0))
                        z = (m[y, x, c] - v) / np.sqrt((na[k] * v + nb2[k]) * (1 + _soft(more[k], y, x)))
                        if k == 0:
                            s0 += z
                        elif k == 1:
                            s1 += z
                        else:
                            s2 += z
            if n == 1:
                s1 *= np.float32(0.7071)
            else:
                s0, s1, s2 = s0 * np.float32(.5), s1 * np.float32(.5), s2 * np.float32(.5)
            out[i, j, 0], out[i, j, 1], out[i, j, 2] = s0, s1, s2


def _gate(z):
    """0..1: where a photo clearly shows light of its own. A hot pixel shines in one cell and one colour only."""
    near = cv2.blur(z, (3, 3)) * 9 - z                                        # the eight cells around
    z = np.minimum(z, 4 + 0.5 * np.maximum(near, 0))
    v = np.maximum(cv2.GaussianBlur(np.minimum(z, 8.0), (0, 0), 0.7) / 0.40, z - 1.0).max(2)
    soft = cv2.medianBlur(z, 5).max(2) / 0.25                                 # the glow round a lamp, without the lamp itself
    g = np.maximum(np.float32(_step(v, 5.0, 7.5)), np.float32(_step(cv2.GaussianBlur(soft, (0, 0), 1.0), 3.5, 7.0)))
    return np.maximum(g, cv2.GaussianBlur(g, (3, 3), 0.7))


def light(shots, talk):
    """The whole job. Returns a dict: image (linear), series, lit (share of the picture that was lit in some photos only),
    moved (pixels the camera moved, where that could be seen)."""
    n = len(shots)
    if n < 2:
        raise Problem('Light painting needs at least 2 photos. You gave %d.' % n)
    s = Series(shots)
    first = s.set_reference(0)
    w, h = s.size
    c = 1 if first.mosaic is not None else 3
    soft = first.soft
    g = np.array(s.wb if c == 1 and s.wb is not None else (1, 1, 1), np.float32)
    va = View(first)
    del first
    broad, hots, noise, moved = [], [], np.zeros((n, 2)), 0.0
    for i, p in s.each(range(n)):
        talk.step('Looking for the light', i + 1, n)
        broad.append(_broad(p.small()))
        hots.append(p.hot)
        noise[i] = p.noise
        if i == n - 1:
            m = align(va, View(p), 'shift')
            if m.ok and m.share > 0.6 and m.count > 60:
                moved = m.shift()
        del p
    talk.done()
    s.known = always_hot(hots, w)
    del va
    broad = np.stack(broad)                                                   # photo, block row, block column, colour
    top = np.maximum(broad.max(0), 0)
    a, b0 = noise.mean(0)
    room = 0.02 * top + 4 * np.sqrt((np.float32(a) * g * top + np.float32(b0) * g * g) / 150) + 1e-6        # lamps vary a little
    share = np.float32(1 - _step((top - broad) / room, 1.0, 2.5))
    same = share.min(3, keepdims=True)                                        # where one photo leads in all colours, it is used
    lead = same.max(0)                                                        # for all of them: no coloured rims
    share = share * (1 - lead) + same * lead
    share /= share.sum(0)
    lit = float((np.square(share).sum(0).max(2) > 1.7 / n).mean())
    more = np.ascontiguousarray(np.moveaxis(np.square(share).sum(0), 2, 0))                      # noise left in the average
    base = np.zeros((h, w, c), np.float32)
    for i, p in s.each(range(n)):
        talk.step('Collecting soft light', i + 1, n)
        _add(data_of(p), np.ascontiguousarray(np.moveaxis(share[i], 2, 0)), base)
        del p
    talk.done()
    if c == 1:
        fix_hot(base[..., 0], a / n, b0 / n + 1e-9, 1.5)
    one = np.ones(broad.shape[1:3], np.float32)
    na, nb2 = np.float32(a) * g, np.float32(b0) * g * g + np.float32(1e-10)
    high, e = np.zeros((h, w, c), np.uint16), np.empty((h, w, c), np.uint16)
    z = np.empty((h // 2, w // 2, 3), np.float32)
    for i, p in s.each(range(n)):
        talk.step('Adding bright lights', i + 1, n)
        m = data_of(p)
        _cells(m, base, more, na, nb2, z)
        _keep(m, base, one, _gate(z), e)
        _raise(high, e, np.float32(1.0))
        del p, m
    talk.done()
    del e, z
    img = developed(base, soft)
    del base
    _light_up(img, high, 0.8)
    return dict(image=img, series=s, lit=lit, moved=moved)
