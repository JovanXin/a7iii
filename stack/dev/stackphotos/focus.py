"""Joins a focus series into one picture that is sharp from front to back.

1. Neighbouring photos are lined up one after the other (their blur is alike), which takes out the change of size that
   comes with focusing. The photo with the narrowest view becomes the frame, so nothing is missing at the borders.
2. First run over the photos: at every size of detail, from fine to coarse, note which photo shows the most of it.
   Where a size holds nothing but noise, the choice of the next coarser size is taken over.
3. Second run: the picture is put together size by size (Laplacian pyramid; Burt and Adelson, 1983). Choosing per size
   keeps the soft edge of a blurred foreground from spreading over the sharp background.
4. No pixel may become darker or brighter than it was in any of the photos. That rules out the usual bright and dark rims.
"""
import cv2
import numba as nb
import numpy as np

from . import Problem
from .align import Move, View, align
from .frames import Series, unroot
from .merge import brightness, tiny

LUMA = np.array([0.25, 0.5, 0.25], np.float32)


def chain(series, talk, how='auto'):
    """Movement from every photo to the common frame, brightness factors and the photo that gives the frame."""
    n = len(series)
    to = [np.eye(3)]                                         # pixels of photo 0 to pixels of photo i
    gain = np.ones(n)
    bad = []
    prev = small = None
    step = np.eye(3)
    for i, p in series.each(range(n)):
        talk.step('Lining up', i + 1, n)
        v, t = View(p), tiny(p)
        if prev is not None:
            M = np.eye(3)
            if how != 'off':
                m = align(prev, v, 'similar')
                if m.ok and m.count > 40:
                    M = step = m.H
                else:
                    M = step                                 # hardly any structure to follow: go on like the last step
                    bad.append(i)
            to.append(M @ to[-1])
            g = brightness(small, t, 1.0, M, series.size)
            gain[i] = gain[i - 1] * g
        prev, small = v, t
    talk.done()
    scale = np.array([np.sqrt(abs(np.linalg.det(H[:2, :2]))) for H in to])
    ref = int(np.argmax(scale)) if scale.max() / scale.min() > 1.0015 else n // 2
    back = np.linalg.inv(to[ref])
    moves = [Move(H @ back, series.size) for H in to]
    moves[ref].H = np.eye(3)
    gain = gain / gain[ref]
    if np.abs(np.log2(gain)).max() < 0.012:
        gain[:] = 1
    return moves, gain, ref, scale / scale[ref], bad


# ---- which photo is sharpest where ---------------------------------------------------------------------------------

@nb.njit(cache=True, parallel=True, fastmath=True)
def _vote(energy, best, index, i):
    for y in nb.prange(energy.shape[0]):
        for x in range(energy.shape[1]):
            if energy[y, x] > best[y, x]:
                best[y, x] = energy[y, x]
                index[y, x] = i


@nb.njit(cache=True, parallel=True, fastmath=True)
def _square(l):
    """Square-root brightness back to light. Sharpness is judged on light: there a blurred copy never has more detail at
    any size than the sharp one, while square roots make the wide glow of a blurred lamp look like detail."""
    out = np.empty_like(l)
    for y in nb.prange(l.shape[0]):
        for x in range(l.shape[1]):
            out[y, x] = l[y, x] * abs(l[y, x])
    return out


@nb.njit(cache=True, parallel=True, fastmath=True)
def _tints(s, gain):
    """Colour differences of a half-size picture: edges between colours of equal brightness show only here."""
    out = np.empty((s.shape[0], s.shape[1], 2), np.float32)
    for y in nb.prange(s.shape[0]):
        for x in range(s.shape[1]):
            out[y, x, 0] = (s[y, x, 0] - s[y, x, 1]) * gain
            out[y, x, 1] = (s[y, x, 2] - s[y, x, 1]) * gain
    return out


@nb.njit(cache=True, parallel=True, fastmath=True)
def _range(img, lo, hi):
    """Darkest and brightest value each pixel had in any photo (16-bit numbers)."""
    for y in nb.prange(img.shape[0]):
        for x in range(img.shape[1]):
            l = 0.25 * img[y, x, 0] + 0.5 * img[y, x, 1] + 0.25 * img[y, x, 2]
            v = np.uint16(min(max(l * 30000.0 + 2000.0, 0.0), 65535.0))
            if v < lo[y, x]:
                lo[y, x] = v
            if v > hi[y, x]:
                hi[y, x] = v


def _energies(l, levels, blur=1.0):
    """Strength of detail at each size: smoothed squares of the Laplacian pyramid."""
    out = []
    g = l
    for i in range(levels):
        small = cv2.pyrDown(g)
        d = g - cv2.pyrUp(small, dstsize=(g.shape[1], g.shape[0]))
        cv2.multiply(d, d, dst=d)
        if d.ndim == 3:
            d = d[..., 0] + d[..., 1]
        out.append(cv2.GaussianBlur(d, (0, 0), blur))
        g = small
    return out


def _noise_levels(wb, raw, levels):
    """What _energies gives, at each size, for a photo of pure noise of strength 1: for brightness and for tints."""
    rng = np.random.default_rng(0)
    g = np.array(wb if wb is not None else (1, 1, 1), np.float32)
    m = rng.normal(size=(1024, 1024)).astype(np.float32)
    m[0::2, 0::2] *= np.sqrt(g[0])
    m[1::2, 1::2] *= np.sqrt(g[2])
    if raw:
        k = np.array([0.25, 0.5, 0.25], np.float32)
        l = cv2.sepFilter2D(m, cv2.CV_32F, k, k)
    else:
        l = m * np.float32(0.6)
    t = np.stack([m[0::2, 0::2] - 0.5 * (m[0::2, 1::2] + m[1::2, 0::2]), m[1::2, 1::2] - 0.5 * (m[0::2, 1::2] + m[1::2, 0::2])], -1)
    return [float(e.mean()) for e in _energies(l, levels)], [float(e.mean()) for e in _energies(t, levels - 1)]


def _warped(photo, move, gain, rooted=True, luma=False):
    """The photo in the common frame, in square-root brightness. Returns the picture and a mask of missing pixels."""
    if gain != 1:
        if photo.mosaic is not None:
            photo.mosaic *= np.float32(1 / gain)
        else:
            photo._rgb *= np.float32(1 / gain)
    w, h = move.size
    still = np.allclose(move.H, np.eye(3), atol=1e-6)
    src = photo.luma(photo.root_c) if luma else None
    get = (lambda a, b: src[a:b]) if luma else (lambda a, b: photo.rows(a, b, True))
    if still:
        return (src if luma else np.concatenate([get(y, min(y + 512, h)) for y in range(0, h, 512)])), None
    out = np.empty((h, w) if luma else (h, w, 3), np.float32)
    how = cv2.INTER_CUBIC if luma else cv2.INTER_LANCZOS4
    for y in range(0, h, 256):
        e = min(y + 256, h)
        out[y:e] = move.warp_rows(y, e, get, h, how)[0]
    # where the photo has no data (only when the camera also moved sideways)
    c = cv2.perspectiveTransform(np.array([[[0, 0], [w, 0], [w, h], [0, h]]], np.float64), np.linalg.inv(move.H))[0]
    if (c[0] <= 1).all() and c[1, 0] >= w - 1 and c[1, 1] <= 1 and (c[2] >= (w - 1, h - 1)).all() and c[3, 0] <= 1 and c[3, 1] >= h - 1:
        return out, None
    inside = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(inside, np.round(c * 16).astype(np.int32), 1, cv2.LINE_8, 4)
    return out, cv2.erode(inside, np.ones((5, 5), np.uint8), borderValue=1) == 0


def choose(series, moves, gain, talk, levels):
    """First run: for every size of detail the number of the photo that shows it best, and how clear the choice is."""
    n = len(series)
    w, h = series.size
    shapes = [(h, w)]
    for _ in range(levels - 1):
        shapes.append(((shapes[-1][0] + 1) // 2, (shapes[-1][1] + 1) // 2))
    best = [np.full(s, -1, np.float32) for s in shapes]
    index = [np.zeros(s, np.uint8) for s in shapes]
    light = None
    for i, p in series.each(range(n)):
        talk.step('Finding the sharp parts', i + 1, n)
        if light is None:
            (na, nb_), raw = p.noise, p.mosaic is not None
            fl, ft = _noise_levels(series.wb, raw, levels)
        t = _tints(p.small(), np.float32(1 / gain[i]))
        l, gone = _warped(p, moves[i], gain[i], luma=True)
        del p
        l = _square(l)
        tiny = cv2.resize(l, (w // 16, h // 16), interpolation=cv2.INTER_AREA)
        light = tiny if light is None else np.maximum(light, tiny)
        M = moves[i].scaled(2)
        if not np.allclose(M, np.eye(3), atol=1e-6):
            t = cv2.warpPerspective(t, M, (t.shape[1], t.shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                    borderMode=cv2.BORDER_REFLECT_101)
        el, et = _energies(l, levels), _energies(t, levels - 1)
        for k in range(levels):
            e = el[k] * np.float32(1 / fl[k])                                 # in units of what noise alone would give
            c = et[max(k - 1, 0)] * np.float32(1 / ft[max(k - 1, 0)])
            if c.shape != e.shape:
                c = cv2.resize(c, (e.shape[1], e.shape[0]), interpolation=cv2.INTER_LINEAR)
            e += c
            if gone is not None:
                e[cv2.resize(gone.astype(np.uint8), (e.shape[1], e.shape[0]), interpolation=cv2.INTER_AREA) > 0] = -0.5
            _vote(e, best[k], index[k], i)
    talk.done()
    # clean up: from coarse to fine, single stray votes go, and unclear places take over the coarser choice
    sure = [None] * levels
    noise = np.maximum(na * cv2.GaussianBlur(light, (0, 0), 1), 0) + nb_
    for k in range(levels - 1, -1, -1):
        b, m = best[k], index[k]
        v = b / cv2.resize(noise, (b.shape[1], b.shape[0]), interpolation=cv2.INTER_LINEAR)
        clear = np.clip((v - 5.0) / 6.0, 0, 1).astype(np.float32)                    # 0: only noise, 1: real detail
        m = cv2.medianBlur(m, 5)
        if k < levels - 1:
            up = cv2.resize(index[k + 1], (m.shape[1], m.shape[0]), interpolation=cv2.INTER_NEAREST)
            m = np.where(clear > 0.5, m, up)
            m = cv2.medianBlur(m, 5)
        far = np.log(np.maximum(v, 11.0) / 11.0) / np.log(FREE / 11.0)                 # above 1: detail far above the noise
        index[k], sure[k] = m, clear + np.minimum(far, 1).astype(np.float32)
        best[k] = None
    return index, sure


# ---- putting the picture together ------------------------------------------------------------------------------------

@nb.njit(cache=True, parallel=True, fastmath=True)
def _mask(index, sure, table, i, out):
    """Share of photo i at each pixel. table[c, k, i]: share when photo k was chosen with clearness class c."""
    top = table.shape[0] - 1
    first, last = np.zeros(index.shape[0], np.int64), np.zeros(index.shape[0], np.int64)
    for y in nb.prange(index.shape[0]):
        s = np.float32(0)
        for x in range(index.shape[1]):
            c = int(sure[y, x] * 0.5 * top + 0.5)
            v = table[c, index[y, x], i]
            out[y, x] = v
            s += v
        first[y] = 1 if s > 0 else 0
    return first


FREE = 300.0                                                 # detail this many times above the noise comes from one photo alone


def _shares(n, classes=9):
    """Places without detail average a few photos. The clearer the detail, the less is taken from the neighbours: they are
    a little blurred, and only the noise becomes less by mixing them in."""
    t = np.zeros((classes, n, n), np.float32)
    d = np.abs(np.arange(n)[:, None] - np.arange(n)[None])
    for c in range(classes):
        k = 2 * c / (classes - 1)                            # as in choose(): 0 noise, 1 clear, 2 far above the noise
        width = 0.55 + (1 - k) * 1.6 if k <= 1 else 0.55 - 0.30 * (k - 1)
        v = np.exp(-0.5 * (d / width) ** 2)
        v[d > 2.5 * width] = 0
        t[c] = v / v.sum(1, keepdims=True)
    return t


@nb.njit(cache=True, parallel=True, fastmath=True)
def _collect(num, part, mask):
    for y in nb.prange(num.shape[0]):
        for x in range(num.shape[1]):
            m = mask[y, x]
            if m > 0:
                for c in range(3):
                    num[y, x, c] += m * part[y, x, c]


@nb.njit(cache=True, parallel=True, fastmath=True)
def _hold(img, lo, hi, slack):
    """Keeps the brightness of each pixel inside the range it had in the photos."""
    for y in nb.prange(img.shape[0]):
        for x in range(img.shape[1]):
            l = 0.25 * img[y, x, 0] + 0.5 * img[y, x, 1] + 0.25 * img[y, x, 2]
            a = (np.float32(lo[y, x]) - 2000.0) / 30000.0 - slack
            b = (np.float32(hi[y, x]) - 2000.0) / 30000.0 + slack
            d = a - l if l < a else b - l if l > b else np.float32(0)
            if d != 0:
                for c in range(3):
                    img[y, x, c] += d


FOLLOW = 0.6                                                 # measured best on made-up scenes with known truth


def build(series, moves, gain, index, sure, talk):
    """Second run: adds up the chosen parts and returns the finished picture (linear light)."""
    n = len(series)
    levels = len(index)
    num = [np.zeros(m.shape + (3,), np.float32) for m in index]
    base = np.zeros(((index[-1].shape[0] + 1) // 2, (index[-1].shape[1] + 1) // 2, 3), np.float32)
    table = _shares(n)
    use = [i for i in range(n) if any(table[:, :, i][:, np.unique(m[::2, ::2])].any() for m in index)]
    w, h = series.size
    lo, hi = np.full((h, w), 65535, np.uint16), np.zeros((h, w), np.uint16)
    soft = top = None
    for j, (i, p) in enumerate(series.each(use)):
        talk.step('Putting the picture together', j + 1, len(use))
        soft = p.root_c
        g, _ = _warped(p, moves[i], gain[i])
        top = p.top
        del p
        _range(g, lo, hi)
        fine = None
        for k in range(levels):
            small = cv2.pyrDown(g)
            m = np.empty(index[k].shape, np.float32)
            _mask(index[k], sure[k], table, i, m)
            m = cv2.GaussianBlur(m, (0, 0), 0.8, borderType=cv2.BORDER_REPLICATE)
            if fine is not None:                                              # coarser sizes partly follow the finer choice
                cv2.addWeighted(m, 1 - FOLLOW, cv2.pyrDown(fine, dstsize=(m.shape[1], m.shape[0])), FOLLOW, 0, dst=m)
            fine = m
            rows = np.nonzero(m.max(1) > 1e-4)[0]
            if rows.size:
                a, b = rows[0] // 2 * 2, rows[-1] + 1
                for y in range(a, b, 512):                                    # in strips: the enlarged copy is big
                    z = min(y + 512, b)
                    sa, sb = max(0, y // 2 - 2), min(small.shape[0], (z + 1) // 2 + 2)
                    up = cv2.pyrUp(small[sa:sb], dstsize=(g.shape[1], min(2 * (sb - sa), g.shape[0] - 2 * sa)))
                    part = g[y:z] - up[y - 2 * sa:z - 2 * sa]
                    _collect(num[k][y:z], part, m[y:z])
            g = small
        _collect(base, g, cv2.pyrDown(fine, dstsize=(base.shape[1], base.shape[0])))
        del g
    talk.done()
    out = base
    for k in range(levels - 1, -1, -1):
        out = cv2.pyrUp(out, dstsize=(num[k].shape[1], num[k].shape[0]))
        out += num[k]
        num[k] = None
    _hold(out, lo, hi, np.float32(0.002))
    return unroot(out, np.float32(soft), np.float32(top))


def order_of(details):
    """The order in which the focus moved. Shot Lab can start in the middle: photo 1 there, then the near side, then the
    far side. So the first photo is moved to where it fits best between two others. details: detail in each part of the
    picture (see sets.Look), one array per photo. Returns the photo numbers in their new order."""
    n = len(details)
    plain = list(range(n))
    if n < 5:
        return plain
    e = np.stack([d.ravel() for d in details])
    e = e[:, e.max(0) > np.log(3e-5)]
    if e.shape[1] < 6:
        return plain
    e = e - np.median(e, 1, keepdims=True)
    far = lambda a, b: float(np.abs(e[a] - e[b]).mean())
    now = far(0, 1)
    extra = [far(k, 0) + far(0, k + 1) - far(k, k + 1) for k in range(1, n - 1)]
    k = int(np.argmin(extra)) + 1
    usual = float(np.median([far(i, i + 1) for i in range(1, n - 1)]))
    if extra[k - 1] < 0.6 * now and now > 1.3 * usual:
        return plain[1:k + 1] + [0] + plain[k + 1:]
    return plain


def in_line(shots):
    """order_of() for photos on disk."""
    from .sets import Look, preview
    looks = [preview(s, 1000) for s in shots] if len(shots) >= 5 else [None]
    if any(g is None for g in looks):
        return list(range(len(shots)))
    return order_of([Look(g).detail for g in looks])


def focus(shots, talk, how='auto'):
    """The whole job. Returns a dict: image (linear), series, ref, scale (change of size in the series), bad, order (of the
    photos along the focus; ref and bad count in this order)."""
    n = len(shots)
    if n < 2:
        raise Problem('A focus stack needs at least 2 photos. You gave %d.' % n)
    if n > 255:
        raise Problem('At most 255 photos fit into one focus stack. You gave %d; leave some out.' % n)
    order = in_line(shots)
    r = stack(Series([shots[i] for i in order]), talk, how)
    r['order'] = order
    return r


def stack(s, talk, how='auto'):
    """Joins the photos of a series that is in the order of its focus."""
    s.set_reference(len(s) // 2)
    moves, gain, ref, scale, bad = chain(s, talk, how)
    levels = max(3, int(np.log2(min(s.size))) - 5)
    index, sure = choose(s, moves, gain, talk, levels)
    img = build(s, moves, gain, index, sure, talk)
    return dict(image=img, series=s, ref=ref, scale=scale, gain=gain, bad=bad, index=index, sure=sure)
