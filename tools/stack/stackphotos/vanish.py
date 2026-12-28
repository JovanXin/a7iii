"""People and cars disappear: every place shows what it shows most of the time (a median over the photos).

Each channel has its middle value found on its own. With 7 or more photos the pixel is then the average of all photos
whose colour lies within the noise of those middle values: the same photos for all three channels, so there are no colour
fringes, and the noise is lower than that of a single middle value. The lined-up photos wait in a temporary file and are
combined strip by strip, so the memory needed does not grow with their number. The file never holds more than TEMP bytes:
larger series are read again for each section of the picture, with the same result."""
import tempfile

import numba as nb
import numpy as np

from . import Problem
from .align import lined_up
from .frames import Series
from .merge import NONE, Q0, Q1, _even_out, brightness, exposures, movements, pack, pick_reference, tiny

BAND = 256
AVERAGE_FROM = 7                                             # fewer photos: the middle value itself
TEMP = 1.48e9                                                # bytes the temporary file may hold


@nb.njit(cache=True, parallel=True, fastmath=False)
def _most(stack, na, nb_, robust, out, odd):
    """stack: (photos, rows, width, 3) packed light. na, nb_: noise of each channel. odd: 1 where some photo differs."""
    n, h, w = stack.shape[:3]
    q1, q0 = np.float32(1 / Q1), np.float32(Q0)
    for y in nb.prange(h):
        v = np.empty(n, np.float32)
        mid = np.empty(3, np.float32)
        var = np.empty(3, np.float32)
        add = np.empty(3, np.float32)
        for x in range(w):
            for c in range(3):
                k = 0
                for i in range(n):
                    u = stack[i, y, x, c]
                    if u == NONE:
                        continue
                    a = (np.float32(u) - q0) * q1
                    j = k
                    while j > 0 and v[j - 1] > a:
                        v[j] = v[j - 1]
                        j -= 1
                    v[j] = a
                    k += 1
                mid[c] = np.float32(0.5) * (v[(k - 1) // 2] + v[k // 2]) if k else np.float32(0)
                var[c] = na[c] * max(mid[c], np.float32(0)) + nb_[c] + np.float32(0.0004) * mid[c] * mid[c] + np.float32(2e-9)
            count, total, other = 0, 0, False
            add[:] = 0
            for i in range(n):
                if stack[i, y, x, 0] == NONE:
                    continue
                total += 1
                d = np.float32(0)
                for c in range(3):
                    e = (np.float32(stack[i, y, x, c]) - q0) * q1 - mid[c]
                    d += e * e / var[c]
                if d < 3 * 6.25:
                    count += 1
                    for c in range(3):
                        add[c] += (np.float32(stack[i, y, x, c]) - q0) * q1
                if d > 3 * 25:
                    other = True
            odd[y, x] = other
            for c in range(3):
                out[y, x, c] = add[c] / count if robust and count * 2 > total else mid[c]


def vanish(shots, talk, how, finish):
    """Returns a dict: out (a filled Finish), used, lost (names), changed (share of the picture something passed over)."""
    nominal = exposures(shots)
    if nominal is not None and nominal.max() / nominal.min() > 2.6:
        raise Problem('These photos have clearly different exposures (%.1f stops apart). For this I need the same settings in '
                      'every photo.' % np.log2(nominal.max() / nominal.min()))
    s = Series(shots)
    s.set_reference(len(shots) // 2)
    ref = pick_reference(s, talk)
    base = s.set_reference(ref)
    moves, still = movements(s, ref, talk, how)
    n = len(shots)
    change = np.ones(n) if nominal is None else nominal / nominal[ref]
    first = tiny(base)
    w, h = s.size
    g = np.array(s.wb if s.wb is not None and base.mosaic is not None else (1, 1, 1), np.float32)
    # which photos take part is known from the lining up; the order is the reference first
    order, lost = [ref], []
    for i in range(n):
        if i != ref:
            if not still and (moves[i] is None or not moves[i].ok):
                lost.append(shots[i].name)
            else:
                order.append(i)
    used = len(order)
    if used < 3:
        raise Problem('Only %d of the photos could be lined up with %s. Do they all show the same scene, from a tripod?'
                      % (used, shots[ref].name))
    del base
    # The temporary file holds 6 bytes per pixel and photo. So that it stays small, the picture is made in sections from
    # top to bottom: every section reads the photos again and keeps only its own rows.
    section = max(int(TEMP // (used * w * 6)) // BAND, 1) * BAND
    sections = range(0, h, section)
    bands = -(-h // BAND)
    noise, turn = np.zeros(2), {}
    packed = np.empty((BAND, w, 3), np.uint16)
    out, changed, band = None, 0, 0
    light = np.empty((BAND, w, 3), np.float32)
    odd = np.empty((BAND, w), np.uint8)
    with tempfile.TemporaryFile(prefix='stack-photos-') as f:
        for top in sections:
            end = min(top + section, h)
            f.seek(0)
            for k, (i, p) in enumerate(s.each(order)):
                talk.step('Reading', top // section * used + k + 1, len(sections) * used)
                m = moves[i]
                if top == 0:
                    noise += p.noise
                    if i != ref:
                        turn[i] = brightness(first, tiny(p), change[i], m.H if m is not None else np.eye(3), s.size)
                if i != ref and abs(turn[i] - 1) > 0.004:
                    _even_out(p.mosaic if p.mosaic is not None else p.rgb(), np.float32(1 / turn[i]),
                              np.float32(np.nan if turn[i] > 1 else 1))
                for y in range(top, end, BAND):
                    e = min(y + BAND, end)
                    pack(lined_up(p, None if i == ref else m, y, e), packed[:e - y])
                    f.write(packed[:e - y].data)
                del p
            if out is None:
                a, b = noise / used
                na, nb_ = np.float32(a) * g, np.float32(max(b, 0)) * g * g
                out = finish(s.size, s)
            f.flush()
            rows = end - top
            for y in range(top, end, BAND):
                band += 1
                talk.step('Clearing the scene', band, bands, 'part')
                e = min(y + BAND, end)
                part = np.empty((used, e - y, w, 3), np.uint16)
                for j in range(used):
                    f.seek((j * rows + y - top) * w * 6)
                    f.readinto(memoryview(part[j]).cast('B'))
                _most(part, na, nb_, used >= AVERAGE_FROM, light[:e - y], odd[:e - y])
                out.put(y, light[:e - y])
                changed += int(odd[:e - y].sum())
        talk.done()
    return dict(out=out, used=used, lost=lost, changed=changed / (w * h))
