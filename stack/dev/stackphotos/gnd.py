"""A graduated grey filter after the fact, like Live GND on OM System cameras: one side of the picture gets darker, with
a smooth change along a line.

The photos of the bracket are merged to plain light first, and the filter works on that light, before the brightness
curve. So the change behaves like real filter glass; laying two finished pictures over each other leaves a grey band.
"""
import cv2
import numba as nb
import numpy as np

from . import Problem, color
from .output import TURN

EDGE = {'hard': 0.05, 'medium': 0.22, 'soft': 0.50}          # width of the change, as a share of the picture's height
SIDES = {'top': 0, 'right': 90, 'bottom': 180, 'left': 270}


def upright_xy(x, y, size, orientation):
    """Where a pixel of the file lies in the picture as it is looked at. size: width, height of the file's picture."""
    w, h = size
    k, flip = TURN.get(orientation, (0, False))
    if k == 1:
        x, y, w, h = y, w - 1 - x, h, w
    elif k == 2:
        x, y = w - 1 - x, h - 1 - y
    elif k == 3:
        x, y, w, h = h - 1 - y, x, h, w
    return (w - 1 - x if flip else x), y


def direction(side, angle):
    """Unit vector to the dark side. angle: the line turned clockwise, in degrees."""
    a = np.radians(SIDES[side] + angle)
    return np.array([np.sin(a), -np.cos(a)])


def find_line(l):
    """Looks for the straight line that best parts a bright from a dark side. l: brightness in stops, upright, small.

    Returns side, line (share of the height or width), angle, difference (stops), quality (0..1)."""
    h, w = l.shape
    yy, xx = np.mgrid[0:h, 0:w]
    x, y = (xx - (w - 1) / 2).ravel(), (yy - (h - 1) / 2).ravel()
    v = l.ravel().astype(float)
    total = v.var() + 1e-9

    def look(phi):
        """Best offset for a direction of the dark side: score, offset from the centre, quality, difference."""
        n = np.array([np.sin(np.radians(phi)), -np.cos(np.radians(phi))])
        t = x * n[0] + y * n[1]
        lo = t.min()
        b = np.minimum((t - lo).astype(int), int(t.max() - lo))
        cnt, s = np.bincount(b).astype(float), np.bincount(b, v)
        c1, s1 = np.cumsum(cnt)[:-1], np.cumsum(s)[:-1]                       # the side that stays as it is
        c2, s2 = c1[-1] + cnt[-1] - c1, s1[-1] + s[-1] - s1
        d = s2 / c2 - s1 / c1
        part = c1 / v.size
        q = part * (1 - part) * d * d / total
        k = max(2, int(0.035 * h))                                            # a real horizon also is a step
        a = np.convolve(s, np.ones(k), 'full')[k - 1:-1] / np.convolve(cnt, np.ones(k), 'full')[k - 1:-1]
        before = np.concatenate([np.full(k - 1, a[0]), a])[:part.size]
        after = np.concatenate([a, np.full(k, a[-1])])[1:part.size + 1]
        jump = np.clip((after - before) / np.maximum(d, 0.3), 0, 1)
        score = np.where((d > 0) & (part > 0.08) & (part < 0.92), q + 0.5 * jump * np.sqrt(np.maximum(q, 0)), -1)
        i = int(score.argmax())
        away = abs((phi + 180) % 360 - 180)                                   # skies are mostly up, and level
        like = np.interp(away, [0, 12, 45, 90, 180], [1, 0.97, 0.80, 0.66, 0.66])
        return score[i] * like, lo + i + 1, q[i], d[i]
    best = max((look(p) + (p,) for p in range(0, 360, 6)), key=lambda r: r[0])
    for step in (2, 0.5):
        best = max((look(p) + (p,) for p in best[4] + step * np.arange(-3, 3.5)), key=lambda r: r[0])
    _, t, q, d, phi = best
    side = min(SIDES, key=lambda s: abs((phi - SIDES[s] + 180) % 360 - 180))
    angle = (phi - SIDES[side] + 180) % 360 - 180
    n = np.array([np.sin(np.radians(phi)), -np.cos(np.radians(phi))])
    # where the line crosses the middle of the picture
    line = 0.5 + (t / n[1] / h if side in ('top', 'bottom') else t / n[0] / w)
    return side, float(line), float(angle), float(d), float(q)


def distance(size, orientation, side, line, angle):
    """The distance of every pixel of the file from the line, towards the dark side, as a*x + b*y + c, in shares of the
    picture's height as it is looked at. Returns (a, b, c)."""
    w, h = size
    W, H = (h, w) if TURN.get(orientation, (0, 0))[0] % 2 else (w, h)
    n = direction(side, angle)
    p = np.array([(W - 1) / 2, line * (H - 1)] if side in ('top', 'bottom') else [line * (W - 1), (H - 1) / 2])

    def at(x, y):
        return float((np.array(upright_xy(x, y, size, orientation), float) - p) @ n) / H
    c = at(0, 0)
    return at(1, 0) - c, at(0, 1) - c, c


@nb.njit(cache=True, parallel=True, fastmath=True)
def _filter(src, y0, d, width, stops, base, clip, out):
    """out = src * base, darker by up to `stops`. clip: light that even the darkest photo could not hold; it stays white."""
    for y in nb.prange(src.shape[0]):
        for x in range(src.shape[1]):
            t = min(max((d[0] * x + d[1] * (y0 + y) + d[2]) / width + 0.5, 0.0), 1.0)
            t = t * t * (3 - 2 * t)
            g = np.float32(base * 2.0 ** (-stops * t))
            m = max(src[y, x, 0], src[y, x, 1], src[y, x, 2]) / clip
            b = np.float32(min(max((m - 0.75) / 0.25, 0.0), 1.0))
            b = b * b * (3 - 2 * b)
            for c in range(3):
                v = src[y, x, c] * g
                out[y, x, c] = v + b * max(np.float32(1.0) - v, np.float32(0))


def small_light(r, size=160):
    """The merged picture's brightness in stops against clipping at the normal exposure, small and upright."""
    from .output import upright
    s, img = r['series'], r['image']
    k = color.WIDE_Y @ np.asarray(s.cam if s.cam is not None else np.eye(3), np.float32)
    h, w = img.shape[:2]
    f = size / max(h, w)
    a = cv2.resize(img, (max(int(w * f), 8), max(int(h * f), 8)), interpolation=cv2.INTER_AREA) @ np.float32(k)
    return np.ascontiguousarray(upright(np.log2(np.maximum(a, 2.0 ** -9) * r['base']), r['turn']))


def merge(shots, talk, how='auto', ghosts=True):
    """The light of all photos together, and what counts as the normal exposure (base)."""
    from . import hdr
    r = hdr.merge(shots, talk, how, ghosts)
    e = 2.0 ** r['ev']
    r['base'] = float(np.sort(e)[len(e) // 2])                                # the middle photo; of two the brighter one
    r['clip'] = float(1 / e.min())
    r['turn'] = shots[0].orientation
    return r


def settle(r, stops=None, side=None, line=None, angle=None):
    """Fills in what the user left open. Returns side, line, angle, stops, found (whether the line was looked for)."""
    l = small_light(r)
    found = line is None
    if found:
        s, p, a, d, q = find_line(l)
        if q < 0.22 or d < 0.8:
            raise Problem('I see no clear border between a bright and a dark side. Say where the line runs, for example '
                          '--line 40 for 40 percent from the top.')
        if side is not None and side != s:
            raise Problem('The bright side seems to be the %s one. Say where the line runs, for example --dark %s --line 40.'
                          % (s, side))
        side, line, angle = s, min(max(p, 0.0), 1.0), a if angle is None else angle
    side, angle = side or 'top', angle or 0.0
    if stops is None:
        h, w = l.shape
        d = distance((w, h), 1, side, line, angle)
        yy, xx = np.mgrid[0:h, 0:w]
        t = d[0] * xx + d[1] * yy + d[2]
        if (t > 0.02).any() and (t < -0.02).any():
            up, down = l[t > 0.02], l[t < -0.02]
            want = max(np.median(up) - np.median(down) - 1.0, np.quantile(up, 0.95) + 0.3)
        else:
            want = 2.0
        stops = float(np.clip(np.round(want * 2) / 2, 1.0, 3.0))
    return side, float(line), float(angle), float(stops), found


def finish(r, out, side, line, angle, stops, edge='medium'):
    img = r['image']
    h, w = img.shape[:2]
    d = np.array(distance((w, h), r['turn'], side, line, angle))
    for y in range(0, h, 512):
        rows = np.empty_like(img[y:y + 512])
        _filter(img[y:y + 512], y, d, EDGE[edge], stops, r['base'], np.float32(r['clip']), rows)
        out.put(y, rows)


def words(side, line, angle):
    """38 percent from the top, right end 3 degrees lower"""
    at = '%d percent from the %s' % (round(100 * line), 'top' if side in ('top', 'bottom') else 'left')
    if abs(angle) < 0.75:
        return at
    if side in ('top', 'bottom'):
        return '%s, tilted by %.0f degrees (%s end lower)' % (at, abs(angle), 'right' if angle > 0 else 'left')
    return '%s, tilted by %.0f degrees (lower end further %s)' % (at, abs(angle), 'left' if angle > 0 else 'right')
