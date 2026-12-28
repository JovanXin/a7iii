"""Merges a bracket into one picture with the full range of light, and renders it so that it looks natural.

Every photo is turned into light measured on one common scale. Each place takes most from the photos that show it with
the least noise and without clipping; what moved between the photos comes from one photo only. The finished picture then
gives every region the exposure a photographer would have chosen for it, blended over many sizes so no halos appear
(the idea of exposure fusion: Mertens, Kautz and Van Reeth, 2007).
"""
import cv2
import numba as nb
import numpy as np

from . import Problem, color
from .align import Move, View, align, lined_up
from .demosaic import demosaic
from .frames import BAYER, Series, root, unroot
from .merge import BAND, Ghosts, brightness, divide, exposures, tiny


@nb.njit(cache=True, parallel=True, fastmath=False)
def _add(total, weight, img, w, scale):
    """total += img * scale * w, weight += w. w is half the size of img."""
    hh, ww = w.shape
    for y in nb.prange(img.shape[0]):
        fy = max(min((y - 0.5) * 0.5, hh - 1.0), 0.0)
        y0 = min(int(fy), hh - 2)
        fy = np.float32(fy - y0)
        for x in range(img.shape[1]):
            if img[y, x, 0] != img[y, x, 0]:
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
                total[y, x, c] += k * scale * img[y, x, c]


@nb.njit(cache=True, parallel=True, fastmath=False)
def _add_last(total, weight, img, w, clipped, cover):
    """Adds the reference photo after all others. Where it is clipped it only counts as far as no other photo could be
    trusted (cover: 0..1). w, clipped and cover are half the size of img."""
    hh, ww = w.shape
    for y in nb.prange(img.shape[0]):
        fy = max(min((y - 0.5) * 0.5, hh - 1.0), 0.0)
        y0 = min(int(fy), hh - 2)
        fy = np.float32(fy - y0)
        for x in range(img.shape[1]):
            fx = max(min((x - 0.5) * 0.5, ww - 1.0), 0.0)
            x0 = min(int(fx), ww - 2)
            fx = np.float32(fx - x0)
            a, b, c, d = (1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy
            k = a * w[y0, x0] + b * w[y0, x0 + 1] + c * w[y0 + 1, x0] + d * w[y0 + 1, x0 + 1]
            q = a * clipped[y0, x0] + b * clipped[y0, x0 + 1] + c * clipped[y0 + 1, x0] + d * clipped[y0 + 1, x0 + 1]
            v = a * cover[y0, x0] + b * cover[y0, x0 + 1] + c * cover[y0 + 1, x0] + d * cover[y0 + 1, x0 + 1]
            k += q * weight[y, x] * (1 - v) / (v + np.float32(1e-4)) + np.float32(1e-12)
            weight[y, x] += k
            for i in range(img.shape[2]):
                total[y, x, i] += k * img[y, x, i]


def _step(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _fill(total, hole):
    """Places that are blown out in the reference photo and that no darker photo shows: a strip at the border if the camera
    moved, or a bright thing that moved. They are at least as bright as the limit, and probably about as bright as the
    bright parts beside them; left alone they would look grey. hole: 0..1, half the size of total."""
    h, w = total.shape[:2]
    size = (w // 4, h // 4)
    known = 1 - cv2.dilate((cv2.resize(hole, size, interpolation=cv2.INTER_AREA) > 0.01).astype(np.float32), np.ones((3, 3), np.uint8))
    if known.min() > 0:
        return
    v = cv2.resize(total, size, interpolation=cv2.INTER_AREA)
    known *= _step(v.max(2), 0.95, 1.2)                                        # darker neighbours tell nothing
    if known.max() <= 0:
        return
    levels = [(v * known[..., None], known)]
    while 2 ** len(levels) < max(size) / 24:                                   # nor do those farther off than 1/12 of the picture
        levels.append(tuple(cv2.pyrDown(a) for a in levels[-1]))
    guess = np.ones(levels[-1][0].shape, np.float32)
    for a, b in levels[::-1]:                                                  # from far neighbours to near ones
        guess = cv2.resize(guess, (b.shape[1], b.shape[0]), interpolation=cv2.INTER_LINEAR)
        guess = (a + 0.01 * guess) / (b + 0.01)[..., None]
    rows = np.nonzero(hole.max(1) > 0)[0]
    first, last = int(rows[0]) * 2 // 512 * 512, min(int(rows[-1]) * 2 + 4, h)
    mx = np.broadcast_to(((np.arange(w) + 0.5) / w * size[0] - 0.5).astype(np.float32), (512, w))
    for y in range(first, last, 512):
        e = min(y + 512, h)
        my = np.broadcast_to(((np.arange(y, e) + 0.5) / h * size[1] - 0.5).astype(np.float32)[:, None], (e - y, w))
        q = cv2.remap(hole, mx[:e - y] * 2 + 0.5, my * 2 + 0.5, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[..., None]
        if q.max() > 0:
            f = cv2.remap(guess, mx[:e - y].copy(), my.copy(), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            total[y:e] += q * _step(f.max(2), 1.1, 1.4)[..., None] * np.maximum(f - total[y:e], 0)       # specks stay as they are


def merge(shots, talk, how='auto', ghosts=True, mosaic=False):
    """The light of the whole bracket. Returns a dict: image (linear; 1 = where the reference photo clips), series, ref,
    ev (exposure of each photo in stops against the reference), middle (exposure of the bracket's middle), still, moves.

    mosaic: if the camera stood still, return raw light behind the sensor's filters (h, w) instead of a finished image."""
    n = len(shots)
    if n < 2:
        raise Problem('An HDR picture needs at least 2 photos with different exposure. You gave %d.' % n)
    nominal = exposures(shots)
    s = Series(shots, scene=True)
    s.set_reference(n // 2)
    # Brightness from which on a photo is no longer used. Finished JPEGs squeeze their bright parts and bend the colours
    # there, so they are left earlier than raw files.
    lo, hi = (0.72, 0.93) if s.cam is not None else (0.30, 0.60)
    little, views = [], []
    good, mean = np.zeros(n), np.zeros(n)
    for i, p in s.each(range(n)):
        talk.step('Reading', i + 1, n)
        t = tiny(p)
        little.append(t)
        views.append(View(p, mark_clipped=True))
        top, low = t.max(2), t @ np.array([.25, .5, .25], np.float32)
        good[i] = ((top < hi) & (low > 0.01)).mean()
        mean[i] = np.minimum(low, 1).mean()
    talk.done()
    rank = nominal if nominal is not None else mean                           # darkest to brightest
    if rank.max() / rank.min() < 1.25:
        raise Problem('These photos all have the same exposure, so there is no bracket to merge. '
                      'Try "clean" (less noise) or "nd" (long exposure) with them instead.')
    order = [int(i) for i in np.argsort(rank)]
    mid = np.sqrt(rank.max() * rank.min())
    ref = int(np.argmax(good - 0.02 * np.abs(np.log2(rank / mid))))
    at = order.index(ref)
    moves = [None] * n
    moves[ref] = Move(np.eye(3), s.size)
    e = np.ones(n)
    for chain in (order[at + 1:], order[:at][::-1]):                          # brighter photos, then darker ones
        prev = ref
        for i in chain:
            H = moves[prev].H
            if how != 'off':
                m = align(views[prev], views[i], 'free')
                if m.ok:
                    H = m.H @ H
                direct = align(views[ref], views[i], 'free', bend=12, start=H)
                if direct.ok and direct.count > 150:                          # sharper than going from photo to photo
                    moves[i] = direct
                    H = direct.H
            if moves[i] is None:
                moves[i] = Move(H, s.size)
            step = H @ np.linalg.inv(moves[prev].H)
            guess = None if nominal is None else nominal[i] / nominal[prev]
            e[i] = e[prev] * brightness(little[prev], little[i], guess, step, s.size)
            prev = i
    del views, little
    still = how == 'off' or (how == 'auto' and all(m.shift() < 0.35 for m in moves))
    w0, h0 = s.size
    grey = np.array([.25, .5, .25], np.float32)
    k3 = np.ones((3, 3), np.uint8)
    darkest = int(np.argmin(e))
    white, seen = 0.5 * (lo + hi), 0.8 * hi
    p = s.load(ref)                                          # what stands where is decided by the reference photo
    plain = p.mosaic is not None and still
    base = p.small()
    clipped = _step(cv2.dilate(base.max(2), k3), lo, hi)
    blown, empty = clipped > 0.5, _step(base.max(2), 0.90, 0.98)
    base = np.minimum(base, white)
    judge = Ghosts(base, p.noise, s.wb, p.soft, 0.02 if s.cam is not None else 0.05) if ghosts else None
    soft, noise = p.soft, p.noise
    del p
    total = np.zeros((h0, w0, 1 if plain else 3), np.float32)
    weight = np.zeros((h0, w0), np.float32)
    cover = np.zeros(base.shape[:2], np.float32)
    for k, (i, p) in enumerate(s.each([j for j in order if j != ref] + [ref])):
        talk.step('Merging', k + 1, n)
        if plain:
            full, v = p.mosaic[..., None], p.small()
        elif i == ref:
            full, v = p.rgb(), p.small()
        else:
            full = np.empty((h0, w0, 3), np.float32)
            v = np.empty((h0 // 2, w0 // 2, 3), np.float32)
            for y in range(0, h0, BAND):
                z = min(y + BAND, h0)
                full[y:z] = lined_up(p, moves[i], y, z)
                v[y // 2:z // 2] = cv2.resize(full[y:z], (w0 // 2, (z - y) // 2), interpolation=cv2.INTER_AREA)
        a, b = p.noise
        del p
        gone = np.isnan(v[..., 0])
        v[gone] = 0
        top = cv2.dilate(v.max(2), k3)
        light = cv2.GaussianBlur(np.maximum(v @ grey, 0), (0, 0), 1.5)
        use = 1 - _step(top, lo, hi)
        w = np.float32(e[i] ** 2) / (np.float32(a) * light + np.float32(b)) * use     # one over the noise, squared
        unit = np.float32(noise[1] + noise[0])
        if i == ref:
            if ref == darkest:
                cover[:] = 0
            _add_last(total, weight, full, np.float32(w * unit), clipped, cover)
            continue
        if i == darkest:
            w += 0.01 * e[i] ** 2 / (a + b)                                    # the last resort where all others are clipped
            use = np.ones_like(use)
        if judge:
            x = v / np.float32(e[i])
            # nothing to compare where this photo is clipped, or where the reference is and this one agrees
            skip = (top > white) | (blown & (x.max(2) > seen * (white / hi)))
            x[skip] = base[skip]
            x[gone] = np.nan                                                   # no data is no contradiction
            t = _step(judge.trust(x, 1.0, a / noise[0] / e[i]), 0.15, 0.85)    # clear yes or no: weights differ a lot
            w *= t
            use = use * t
        w[gone] = 0
        use[gone] = 0
        cover = np.maximum(cover, use)
        _add(total, weight, full, np.float32(w * unit), np.float32(1 / e[i]))
        del full, v
    talk.done()
    divide(total, weight)
    if plain and mosaic:
        total = total[..., 0]
    elif plain:
        c = np.float32(soft)
        m = total[..., 0]
        total = np.empty((h0, w0, 3), np.float32)
        for y in range(0, h0, 512):
            a, b = max(y - 8, 0), min(y + 520, h0)
            total[y:y + 512] = unroot(demosaic(root(m[a:b], c), BAYER), c, np.float32(1e9))[y - a:min(y + 512, h0) - a]
    if total.ndim == 3 and ref != darkest:
        _fill(total, empty * (1 - cv2.erode(cover, k3)))
    return dict(image=total, series=s, ref=ref, ev=np.log2(e), middle=float(np.sqrt(e.max() * e.min())), still=still,
                moves=moves, order=order)


# ---- the finished picture ------------------------------------------------------------------------------------------

@nb.njit(cache=True, parallel=True, fastmath=True)
def _bright(src, k, out):
    """Brightness of linear pixels; k: weights of the three colours."""
    for y in nb.prange(src.shape[0]):
        for x in range(src.shape[1]):
            out[y, x] = max(k[0] * src[y, x, 0] + k[1] * src[y, x, 1] + k[2] * src[y, x, 2], np.float32(1e-7))


SPAN = 0.5                                                   # stops: smaller differences keep their contrast


def _plan(stops, strength):
    """How bright an even area of each brightness comes out, both in stops below clipping (every 1/100 stop from -24 on).

    Each exposure in `stops` would show it in its own way; those that show it well, and those near the normal one, count
    most (Mertens, Kautz and Van Reeth, 2007)."""
    look = color.table(lambda x: color.encode(color.tone(x))).astype(float)
    n = np.arange(look.size)
    light = 2.0 ** np.linspace(-24, 12, 3601)
    value = total = 0
    for k in np.arange(np.floor(stops[0]), np.ceil(stops[1]) + 0.5):
        y = np.interp(np.sqrt(np.minimum(light * 2.0 ** k, 1)) * n[-1], n, look)
        w = np.exp(-0.5 * (k / (2.2 * strength)) ** 2 - 0.5 * ((y - 0.5) / 0.22) ** 2) + 1e-6
        value, total = value + w * y, total + w
    back = np.interp(value / total, look + n * 1e-9, (n / n[-1]) ** 2)
    gain = np.clip(back / light, 2.0 ** (stops[0] - 0.7), 2.0 ** (stops[1] + 0.7))
    return np.maximum.accumulate(np.log2(light * gain)).astype(np.float32)


@nb.njit(inline='always')
def _by(plan, v):
    p = min(max((v + np.float32(24)) * np.float32(100), np.float32(0)), np.float32(3599))
    i = int(p)
    return plan[i] + (plan[i + 1] - plan[i]) * (p - i)


@nb.njit(cache=True, parallel=True, fastmath=True)
def _logs(light, out):
    for y in nb.prange(light.shape[0]):
        for x in range(light.shape[1]):
            out[y, x] = np.log2(light[y, x])


@nb.njit(cache=True, parallel=True, fastmath=True)
def _seen_from(g, stops, plan, span, out):
    """The picture as a place of brightness g needs it: small differences unchanged, large ones as planned."""
    a, up, down = _by(plan, g), _by(plan, g + span), _by(plan, g - span)
    for y in nb.prange(stops.shape[0]):
        for x in range(stops.shape[1]):
            d = stops[y, x] - g
            if d > span:
                out[y, x] = a + span + _by(plan, stops[y, x]) - up
            elif d < -span:
                out[y, x] = a - span + _by(plan, stops[y, x]) - down
            else:
                out[y, x] = a + d


@nb.njit(cache=True, parallel=True, fastmath=True)
def _collect(fine, coarse, at, g, step, first, last, total):
    """Adds the detail of one size (fine - coarse) wherever the picture has about the brightness g."""
    for y in nb.prange(fine.shape[0]):
        for x in range(fine.shape[1]):
            d = at[y, x] - g
            w = np.float32(1) if (first and d < 0) or (last and d > 0) else np.float32(1) - abs(d) / step
            if w > 0:
                total[y, x] += w * (fine[y, x] - coarse[y, x])


@nb.njit(cache=True, parallel=True, fastmath=True)
def _gain(planned, stops, lo, hi):
    """From planned brightness to a gain, in place. The last half stop below white is bent, so that nothing burns out."""
    half = np.float32(0.5)
    for y in nb.prange(planned.shape[0]):
        for x in range(planned.shape[1]):
            v = planned[y, x]
            if v > -half:
                v = half * np.tanh((v + half) / half) - half
            planned[y, x] = np.float32(2) ** min(max(v - stops[y, x], lo), hi)


def local_exposure(light, stops, strength=1.0):
    """A gain for every pixel, so that each region gets a fitting exposure. light: brightness, 1 = clipping at the normal
    exposure. stops: (darkest, brightest) exposure to use, relative to the normal one.

    A local Laplacian filter (Paris, Hasinoff and Kautz, 2011; in steps of brightness as in Aubry et al., 2014): large areas
    come out as planned, small differences keep their contrast, and no dark bands form beside bright areas."""
    plan = _plan(stops, strength)
    low, high = [float(v) for v in np.log2(np.percentile(light[::4, ::4], (0.02, 99.98)))]
    size = light.shape
    levels = max(3, int(np.log2(min(size))) - 3)
    at = [np.empty_like(light)]
    _logs(light, at[0])
    for _ in range(levels):
        at.append(cv2.pyrDown(at[-1]))
    end = at[-1]
    total = [np.zeros_like(a) for a in at[:-1]]
    grey = np.linspace(low, high, max(2, int(np.ceil((high - low) / SPAN)) + 1)) if high > low + 0.01 else np.array([low])
    step = np.float32(grey[1] - grey[0]) if len(grey) > 1 else np.float32(1)
    view = np.empty_like(light)
    for k, g in enumerate(np.float32(grey)):
        _seen_from(g, at[0], plan, np.float32(SPAN), view)
        fine = view
        for i in range(levels):
            coarse = cv2.pyrDown(fine)
            _collect(fine, cv2.pyrUp(coarse, dstsize=(fine.shape[1], fine.shape[0])), at[i], g, step, k == 0, k == len(grey) - 1, total[i])
            fine = coarse
    del view, fine, coarse
    out = np.interp(end, np.linspace(-24, 12, plan.size), plan).astype(np.float32)
    for i in range(levels - 1, -1, -1):
        total[i] += cv2.pyrUp(out, dstsize=(total[i].shape[1], total[i].shape[0]))
        out = total[i]
    _gain(out, at[0], np.float32(stops[0] - 0.7), np.float32(stops[1] + 0.7))
    return out


def finish(r, out, strength=1.0):
    """Puts the merged light r into `out` (a finish.Finish): natural finished rows, and the plain light for the 32-bit file."""
    s = r['series']
    img = r['image']
    mid = np.float32(r['middle'])                            # the bracket's middle exposure is the picture's normal one
    k = color.WIDE_Y @ np.asarray(s.cam if s.cam is not None else np.eye(3), np.float32)
    light = np.empty(img.shape[:2], np.float32)
    _bright(img, np.float32(k * mid), light)
    ev = np.log2(2.0 ** r['ev'] / r['middle'])
    gain = local_exposure(light, (ev.min(), ev.max()), strength)
    del light
    for y in range(0, img.shape[0], 512):
        rows = img[y:y + 512] * mid
        out.put(y, rows * gain[y:y + 512, :, None], light=rows)
