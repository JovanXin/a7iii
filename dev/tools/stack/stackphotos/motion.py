"""One moving thing in several places: a skater, a bird or a child at many moments in one picture.

1. The empty scene: at every place the brightness and colour on which most photos agree.
2. What differs clearly from it is the moving thing, with its shadow. The main one is followed through the photos.
3. Photos are chosen in which it does not cover itself. The middle photo is the base; from the others only the moving thing
   is laid on top, with a soft edge around it. Every place comes from one single photo, so the grain stays even.
"""
from types import SimpleNamespace

import cv2
import numba as nb
import numpy as np

from . import Problem, color
from .frames import Series, root
from .merge import NONE, Q1, _even_out, brightness, divide, exposures, lined_up, movements, pack, tiny
from .trails import developed

MOST = 24                                                    # photos looked at; more moments than this crowd any picture
BAND = 256
FREE = 255


@nb.njit(cache=True, parallel=True, fastmath=True)
def _agree(stack, tol, out, votes):
    """The empty scene: per place the largest group of photos that agree in all three colours, averaged.

    stack: photo, row, column, colour as 16-bit numbers. votes: share of the photos in that group."""
    n, h, w, _ = stack.shape
    t0, t1, t2 = tol
    for y in nb.prange(h):
        v = np.empty((n, 3), np.int32)
        count = np.empty(n, np.int32)
        for x in range(w):
            m = 0
            for k in range(n):
                if stack[k, y, x, 0] != NONE:
                    v[m, 0], v[m, 1], v[m, 2] = stack[k, y, x, 0], stack[k, y, x, 1], stack[k, y, x, 2]
                    m += 1
            if m == 0:
                out[y, x, :] = NONE
                votes[y, x] = 0
                continue
            count[:m] = 1
            for i in range(m):
                a, b, c = v[i, 0], v[i, 1], v[i, 2]
                for j in range(i + 1, m):
                    if abs(v[j, 1] - b) < t1 and abs(v[j, 0] - a) < t0 and abs(v[j, 2] - c) < t2:
                        count[i] += 1
                        count[j] += 1
            best = 0
            for i in range(1, m):
                if count[i] > count[best]:
                    best = i
            s0 = s1 = s2 = 0
            a, b, c = v[best, 0], v[best, 1], v[best, 2]
            for j in range(m):
                if abs(v[j, 1] - b) < t1 and abs(v[j, 0] - a) < t0 and abs(v[j, 2] - c) < t2:
                    s0 += v[j, 0]
                    s1 += v[j, 1]
                    s2 += v[j, 2]
            out[y, x, 0], out[y, x, 1], out[y, x, 2] = s0 // count[best], s1 // count[best], s2 // count[best]
            votes[y, x] = np.float32(count[best]) / m


@nb.njit(cache=True, parallel=True, fastmath=True)
def _restless(stack, empty, sd, out):
    """How much a place differs in most photos anyway: leaves, water, fine lines that never line up exactly. Something that
    passes changes a place in few photos only."""
    n, h, w, _ = stack.shape
    k = [np.float32(1.0 / (v * 40000.0)) for v in sd]
    for y in nb.prange(h):
        q = np.empty(n, np.float32)
        for x in range(w):
            m = 0
            for i in range(n):
                if stack[i, y, x, 0] == NONE:
                    continue
                a = (np.float32(stack[i, y, x, 0]) - np.float32(empty[y, x, 0])) * k[0]
                b = (np.float32(stack[i, y, x, 1]) - np.float32(empty[y, x, 1])) * k[1]
                c = (np.float32(stack[i, y, x, 2]) - np.float32(empty[y, x, 2])) * k[2]
                v = (a * a + b * b + c * c) / np.float32(3)
                j = m                                                         # sorted in as it comes
                while j > 0 and q[j - 1] > v:
                    q[j] = q[j - 1]
                    j -= 1
                q[j] = v
                m += 1
            out[y, x] = q[int(0.4 * (m - 1) + 0.5)] if m else np.float32(0)


class Code:
    """Brightness as numbers in which noise is about equally strong everywhere: the square root for raw light, the
    finished value for JPEG and TIFF."""

    def __init__(self, series):
        self.c = np.float32(series.soft)
        self.table = None if series.cam is not None else color.table(color.encode) if isinstance(series.code, str) else series.code

    def go(self, v):
        if self.table is None:
            return root(v, self.c)
        gone = np.isnan(v)
        out = np.interp(np.sqrt(np.clip(np.nan_to_num(v), 0, 1)) * color.N, np.arange(color.N + 1), self.table).astype(np.float32)
        out[gone] = np.nan
        return out

    def back(self, r):
        if self.table is None:
            return r * np.abs(r) - self.c
        return np.square(np.interp(r, self.table, np.arange(color.N + 1) / color.N)).astype(np.float32)


def _numbers(packed):
    """16-bit numbers back to coded brightness; NaN where there is no data."""
    r = (packed.astype(np.float32) - 4000.0) / Q1
    r[packed[..., 0] == NONE] = np.nan
    return r


@nb.njit(cache=True, parallel=True, fastmath=False)
def _brighter(a, k):
    """a *= k, but clipped places stay white."""
    for y in nb.prange(a.shape[0]):
        for x in range(a.shape[1]):
            for c in range(a.shape[2]):
                v = a[y, x, c]
                a[y, x, c] = np.float32(1) if v >= np.float32(0.97) else min(v * k, np.float32(1))


def solid(m, r):
    """Closes gaps up to r and fills holes."""
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    m = cv2.morphologyEx(cv2.copyMakeBorder(m, r, r, r, r, cv2.BORDER_REPLICATE), cv2.MORPH_CLOSE, k)[r:-r, r:-r].copy()
    edges, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(m, edges, -1, 1, -1)
    return m


class Empty:
    """The empty scene, ready to be compared with the photos. Differences count in units of the noise in the photos."""

    def __init__(self, packed, stack, use, code):
        """packed: the empty scene. stack: all photos, of which `use` count."""
        self.ref, self.code = np.nan_to_num(_numbers(packed)), code
        self.lit = np.maximum(code.back(self.ref[::2, ::2]), 1e-4)
        part = packed[::3, ::3].astype(np.int32)
        ok = (part.min(2) > 4000 + 0.05 * Q1) & (part.max(2) < 4000 + 0.93 * Q1)
        sd = []
        for i in use:                                                         # half of the picture stays the same, surely
            v = stack[i, ::3, ::3].astype(np.int32)
            here = ok & (v[..., 0] != NONE)
            sd.append([1.4826 * np.median(np.abs(v[here][:, c] - part[here][:, c])) for c in range(3)] if here.sum() > 500 else [160.0] * 3)
        self.sd = np.maximum(np.median(sd, 0) / Q1, 0.0015).astype(np.float32)
        l = (self.ref / self.sd) @ np.full(3, 1 / 3, np.float32)
        gx, gy = cv2.Sobel(l, cv2.CV_32F, 1, 0, ksize=3, scale=1 / 8), cv2.Sobel(l, cv2.CV_32F, 0, 1, ksize=3, scale=1 / 8)
        slope = cv2.GaussianBlur(cv2.dilate(gx * gx + gy * gy, np.ones((3, 3), np.uint8)), (0, 0), 1.2)
        m = cv2.GaussianBlur(l, (0, 0), 2)
        busy = np.maximum(cv2.GaussianBlur(l * l, (0, 0), 2) - m * m, 0)
        self.edges = slope + 0.6 * busy                                       # where a misfit of a fraction of a pixel shows
        self.wide_edges = cv2.GaussianBlur(slope + 1.3 * busy, (0, 0), 3)
        rest = np.empty(l.shape, np.float32)
        _restless(stack, packed, tuple(float(v) for v in self.sd), rest)
        rest = np.maximum(rest - 0.8, 0)
        rest = cv2.GaussianBlur(cv2.dilate(cv2.GaussianBlur(rest, (0, 0), 1.0), np.ones((3, 3), np.uint8)), (0, 0), 1.5)
        self.calm = 1 + 4 * rest
        self.uneven = 0.11 + np.square(0.02 * np.maximum(m, 0)) + 0.25 * cv2.GaussianBlur(rest, (0, 0), 3)
        few = self.edges[1::3, 1::3]
        self.marked = few > max(30.0, float(np.quantile(few, 0.7)))

    def compare(self, r):
        """Returns how clearly each place differs (above 1 = surely), where larger faint things like shadows are, and the
        plain difference."""
        d = (r - self.ref) / self.sd
        gone = np.isnan(d[..., 0])
        d[gone] = 0
        q = np.minimum(d * d, 1e4).sum(2) / 3
        # how well this photo's edges lie on those of the empty scene; most of them belong to things that stand still
        some = self.marked & ~gone[1::3, 1::3]
        k = 4 * float(np.median(np.maximum(q[1::3, 1::3][some] - 1, 0) / self.edges[1::3, 1::3][some])) if some.sum() > 200 else 0.02
        k = min(max(k, 0.004), 0.06)
        sure = cv2.GaussianBlur(q, (0, 0), 1.2) / (2.2 * (self.calm + k * self.edges))
        sure[gone] = 0
        m = cv2.GaussianBlur(d, (0, 0), 3)
        faint = ((m * m).sum(2) / 3 > self.uneven + 0.06 * k * self.wide_edges) & ~gone
        return sure, faint, q


class Moment:
    """What moves in one photo: all separate things, the clearest first."""

    def __init__(self, scene, r):
        sure, faint, q = scene.compare(r)
        self.sure = np.uint8(sure > 1)
        self.strength = np.minimum(sure, 60)
        top = cv2.dilate(q, np.ones((7, 7), np.uint8))
        self.core = self.sure & np.uint8(cv2.GaussianBlur(q, (0, 0), 0.6) > 0.2 * top)                  # without a rim of background
        # places that are only darker, by the same share in all colours: shadow
        k = scene.code.back(np.nan_to_num(r[::2, ::2])) / scene.lit
        lo, hi = k.min(2), k.max(2)
        dark = cv2.medianBlur(np.uint8((hi < 0.97) & (lo > 0.15) & (hi - lo < 0.13)), 3)
        self.shade = cv2.resize(dark, (r.shape[1], r.shape[0]), interpolation=cv2.INTER_NEAREST)
        m = solid(np.uint8(faint) | self.sure, max(2, r.shape[1] // 750))
        count, self.label, stats, mid = cv2.connectedComponentsWithStats(m, connectivity=8)
        flat = self.label.ravel()
        body = np.bincount(flat, self.sure.ravel(), count)
        hold = np.bincount(flat, np.minimum(np.sqrt(self.strength), 4).ravel() * self.sure.ravel(), count)
        # shake and blur change hair-thin edges only; a thing that moved is an area
        firm = np.bincount(flat, cv2.morphologyEx(self.core, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)).ravel(), count)
        whole = np.maximum(np.bincount(flat, self.core.ravel(), count), 1)
        least = max(60, 1.2e-5 * m.size)
        rows = sorted((i for i in range(1, count) if body[i] >= least), key=lambda i: -hold[i])
        self.things = [dict(id=i, hold=float(hold[i]), size=float(body[i]), at=mid[i], box=stats[i, :4].astype(int),
                            shadow=False, firm=firm[i] > 0.35 * whole[i]) for i in rows[:40]]
        for t in self.things[:12]:                                            # a shadow: darker, of the same colour
            x, y, w, h = t['box']
            on = (self.label[y:y + h, x:x + w] == t['id']) & (self.sure[y:y + h, x:x + w] > 0)
            t['shadow'] = bool(self.shade[y:y + h, x:x + w][on].mean() > 0.7)
        self.share = float(m.mean())
        self.chosen = []
        # up to 24 of these are kept: store them compactly, and only the numbers of the things
        number = np.zeros(count, np.uint8)
        for k, t in enumerate(self.things):
            number[t['id']] = k + 1
            t['id'] = k + 1
        self.label = number[self.label]
        self.strength = self.strength.astype(np.float16)

    def region(self, most=None):
        """Mask of the chosen things (or of the first `most` of them)."""
        table = np.zeros(self.label.max() + 1, np.uint8)
        table[[t['id'] for t in self.chosen[:most]]] = 1
        return table[self.label]


def _gap(a, b):
    """Distance between two boxes (x, y, width, height)."""
    dx = max(a[0] - b[0] - b[2], b[0] - a[0] - a[2], 0)
    dy = max(a[1] - b[1] - b[3], b[1] - a[1] - a[3], 0)
    return float(np.hypot(dx, dy))


def _follow(moments, diagonal):
    """Finds the main moving thing in every photo: large and clear, and from photo to photo of about the same size and not
    far away. Photos without it get nothing."""
    able = [[t for t in m.things if t['firm']][:8] for m in moments]
    top = max((t['hold'] for a in able for t in a), default=0)
    if not top:
        return
    before, links = {None: 0.0}, []
    last = {None: None}
    for things in able:
        now, link, here = {}, {}, {None: None}
        for j, t in [(None, None)] + list(enumerate(things)):
            gain = 0.0 if t is None else np.sqrt(t['hold'] / top) - 0.08
            best = None
            for i, value in before.items():
                p = last[i]
                cost = 0.0
                if t is not None and p is not None:
                    cost = 0.35 * min(abs(np.log(t['size'] / p['size'])), 1.5) + min(np.hypot(*(t['at'] - p['at'])) / diagonal, 0.6)
                elif (t is None) != (p is None):
                    cost = 0.05
                if best is None or value - cost > best[0]:
                    best = value - cost, i
            now[j], link[j] = best[0] + gain, best[1]
            here[j] = t
        links.append(link)
        before, last = now, here
    j = max(before, key=before.get)
    for m, things, link in zip(reversed(moments), reversed(able), reversed(links)):
        m.chosen = [] if j is None else [things[j]]
        j = link[j]
    for m in moments:                                                         # what belongs to it: a ball, a separate shadow
        if m.chosen:
            main = m.chosen[0]
            long = max(main['box'][2:])
            clear = lambda t: t['hold'] / t['size']
            m.chosen += [t for t in m.things if t is not main and t['hold'] > 0.004 * main['hold'] and (
                t['size'] < 0.25 * main['size'] and _gap(t['box'], main['box']) < 0.4 * long and clear(t) > 0.55 * clear(main)
                or t['shadow'] and t['size'] < 1.5 * main['size'] and _gap(t['box'], main['box']) < long and clear(t) > 1.3)]


def _odd(bodies):
    """Photos in which the thing is clearly larger or smaller than just before and after: it touches something else that
    moves, or is half hidden."""
    size = {i: float(b.sum()) for i, b in enumerate(bodies) if b is not None}
    out = set()
    for i, v in size.items():
        near = sorted(size, key=lambda j: (abs(j - i), j))[1:5]
        if len(near) >= 3 and abs(np.log(v / np.median([size[j] for j in near]))) > 0.22:
            out.add(i)
    return out


def _choose(bodies, base, count, at):
    """Which photos to show. bodies: small masks of the thing in each photo (None = not there). at: its position."""
    there = [i for i, b in enumerate(bodies) if b is not None]
    good = [i for i in there if i == base or i not in _odd(bodies)]
    if count:
        there = good if len(good) >= count else there
        path = np.array([at[i] for i in there], float)
        way = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))]) if len(there) > 1 else np.zeros(1)
        want = np.linspace(0, way[-1], count)
        got = {there[int(np.abs(way - v).argmin())] for v in want}
        if base in there and base not in got and got:
            got.discard(min(got, key=lambda i: abs(i - base)))
        return sorted(got | ({base} if base in there else set()))
    for limit, use in ((0.03, good), (0.03, there), (0.25, there), (0.6, there)):
        got = [base] if base in there else []
        for side in ([i for i in use if i > base], [i for i in reversed(use) if i < base]):
            for i in side:
                a = bodies[i]
                if all((a & bodies[j]).sum() <= limit * min(a.sum(), bodies[j].sum()) for j in got):
                    got.append(i)
        if len(got) >= min(3, len(there)):
            break
    return sorted(got)


def watch(shots, talk, how='auto', shrink=2, also=None):
    """Finds what moves. Returns series, ref, moves, still, stack (all photos lined up, 1/shrink of the size, as 16-bit
    numbers), gain, lost, code and moments (None for photos that could not be lined up; .chosen is the main thing).

    also(i, photo, series): is called with every photo while it is in memory."""
    n = len(shots)
    s = Series(shots, scene=True)
    ref = n // 2
    moves, still = movements(s, ref, talk, how)
    base = s.set_reference(ref)
    w, h = s.size
    hh, hw = h // shrink, w // shrink
    code = Code(s)
    noise = (np.sqrt(np.maximum(base.noise[0], 1e-9) * np.array(s.wb if s.wb is not None else (1, 1, 1)) / shrink ** 2)
             if s.cam is not None else 0.006)
    first = tiny(base)
    nominal = exposures(shots)
    change = np.ones(n) if nominal is None else nominal / nominal[ref]
    del base

    # all photos small, lined up and equally bright
    stack = np.empty((n, hh, hw, 3), np.uint16)
    gain, lost = np.ones(n), []
    for k, (i, p) in enumerate(s.each(range(n))):
        talk.step('Looking for what moves', k + 1, n)
        if also:
            also(i, p, s)
        m = moves[i]
        if i != ref and not still and (m is None or not m.ok):
            lost.append(i)
            stack[i] = NONE
            continue
        if i != ref:
            q = brightness(first, tiny(p), change[i], m.H if m is not None else np.eye(3), s.size)
            if abs(q - 1) > 0.004:
                gain[i] = 1 / q
        if still or i == ref:
            small = p.small()
        else:
            small = np.empty((h // 2, w // 2, 3), np.float32)
            for y in range(0, h, BAND):
                e = min(y + BAND, h)
                small[y // 2:e // 2] = cv2.resize(lined_up(p, m, y, e), (w // 2, (e - y) // 2), interpolation=cv2.INTER_AREA)
        if shrink > 2:
            small = cv2.resize(small[:hh * shrink // 2, :hw * shrink // 2], (hw, hh), interpolation=cv2.INTER_AREA)
        if gain[i] != 1:
            _brighter(small, np.float32(gain[i]))
        pack(code.go(small), stack[i])
        del p, small
    talk.done()

    # the empty scene, and what differs from it
    tol = tuple(int(v) for v in (5.0 * np.ones(3) * noise * np.sqrt([1, .5, 1]) + 0.012) * Q1)
    empty, votes = np.empty((hh, hw, 3), np.uint16), np.empty((hh, hw), np.float32)
    _agree(stack, tol, empty, votes)
    scene = Empty(empty, stack, [i for i in range(n) if i not in lost], code)
    moments = []
    for i in range(n):
        talk.step('Following it', i + 1, n)
        moments.append(Moment(scene, _numbers(stack[i])) if i not in lost else None)
    talk.done()
    live = [m for m in moments if m is not None]
    _follow(live, np.hypot(hh, hw))
    return SimpleNamespace(series=s, ref=ref, moves=moves, still=still, stack=stack, gain=gain, lost=lost, code=code,
                           moments=moments, live=live, restless=float(np.median([m.share for m in live])))


def motion(shots, talk, how='auto', count=None, everything=False):
    """The whole job. Returns a dict: image, series, shown (photos), base, looked (photos looked at), still, overlap (True if
    the thing covers itself)."""
    if len(shots) < 3:
        raise Problem('This needs at least 3 photos of something that moves. You gave %d.' % len(shots))
    if len(shots) > MOST:
        shots = [shots[i] for i in np.round(np.linspace(0, len(shots) - 1, MOST)).astype(int)]
    n = len(shots)
    seen = watch(shots, talk, how)
    if seen.restless > 0.6:
        raise Problem('Almost everything changes from photo to photo. Keep the camera as still as you can (best on a tripod) and '
                      'the exposure fixed (M).')
    s, ref, moves, still, stack = seen.series, seen.ref, seen.moves, seen.still, seen.stack
    gain, lost, code, moments, live = seen.gain, seen.lost, seen.code, seen.moments, seen.live
    del seen
    w, h = s.size
    hh, hw = stack.shape[1:3]
    plain = s.cam is not None and still and s.raw_pattern
    f = max(1, hw // 750)
    bodies, at = [], []
    for m in moments:
        if m is None or not m.chosen:
            bodies.append(None)
            at.append(None)
            continue
        b = m.region(1) & m.sure
        b = cv2.resize(b * 255, (hw // f, hh // f), interpolation=cv2.INTER_AREA) > 60
        b = solid(np.uint8(b), 3) > 0
        bodies.append(b if b.any() else None)
        at.append(m.chosen[0]['at'])
    if sum(b is not None for b in bodies) < 2:
        raise Problem('I find nothing that clearly moves through these photos. It must change its place against a background that '
                      'stays the same.')
    shown = _choose(bodies, ref, count, at)
    if len(shown) < 2:
        raise Problem('The moving thing stays in almost the same place in all photos, so there is nothing to show twice.')
    if everything:
        for m in live:
            m.chosen = m.things
    cover = max([float((bodies[a] & bodies[b]).sum() / max(min(bodies[a].sum(), bodies[b].sum()), 1))
                 for k, a in enumerate(shown) for b in shown[k + 1:]], default=0.0)

    # 3. which photo shows which place: the thing itself first (the newest on top), then its surroundings
    owner, rim, best = np.full((hh, hw), FREE, np.uint8), np.full((hh, hw), ref, np.uint8), np.zeros((hh, hw), np.float32)
    soft_edge = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    outer = {}
    for i in shown:
        m = moments[i]
        area = cv2.dilate(m.region(), soft_edge) & np.uint8(stack[i, ..., 0] != NONE)
        core = solid(area & m.core, 2) & area
        owner[core > 0] = i
        clear = m.strength.astype(np.float32) + 0.01
        near = (area > 0) & (clear > best)
        rim[near] = i
        best[near] = clear[near]
        outer[i] = area
    label = np.where(owner != FREE, owner, rim)
    tight = cv2.GaussianBlur(cv2.dilate(np.uint8(owner != FREE), np.ones((7, 7), np.uint8)).astype(np.float32), (0, 0), 2.0)
    del owner, rim, best

    # 4. the same brightness on both sides of every edge
    ring = np.ones((31, 31), np.uint8)
    for i in shown:
        if i == ref:
            continue
        free = np.ones((hh, hw), bool)
        for j in shown:
            free &= outer[j] == 0
        r = (cv2.dilate(outer[i], ring) > 0) & free & (stack[i, ..., 0] != NONE)
        a, b = [(stack[j][r].astype(np.float32) - 4000) / Q1 for j in (ref, i)]
        ok = (np.minimum(a, b) > 0.07) & (np.maximum(a, b) < 0.85)
        if ok.sum() > 1500:
            gain[i] *= float(np.clip(np.median(code.back(a[ok]) / code.back(b[ok])), 0.8, 1.25))
    del stack, moments, live

    # 5. putting it together at full size
    total = np.zeros((h, w, 1 if plain else 3), np.float32)
    weight = np.zeros((h, w), np.float32)
    tmp = np.empty((BAND, w, total.shape[2]), np.uint16)
    order = [ref] + [i for i in shown if i != ref]
    for k, (i, p) in enumerate(s.each(order)):
        talk.step('Putting it together', k + 1, len(order))
        mine = (label == i).astype(np.float32)
        share = cv2.GaussianBlur(mine, (0, 0), 0.9) * tight + cv2.GaussianBlur(mine, (0, 0), 3.5) * (1 - tight)
        if gain[i] != 1:
            _even_out(p.mosaic if p.mosaic is not None else p.rgb(), np.float32(gain[i]), np.float32(1))
        m = moves[i]
        for y in range(0, h, BAND):
            e = min(y + BAND, h)
            part = share[max(y // 2 - 1, 0):min(e // 2 + 1, hh)]
            if not (part > 0.002).any():
                continue
            img = p.mosaic[y:e, :, None] if plain else p.rows(y, e) if still or i == ref else lined_up(p, m, y, e)
            pack(img, tmp[:e - y])
            _add_rows(total, weight, tmp[:e - y], share, y)
        del p
    talk.done()
    divide(total, weight)
    image = developed(total, code.c) if plain else total
    return dict(image=image, series=s, shown=[shots[i] for i in shown], base=shots[ref], looked=n, still=still, overlap=cover > 0.1,
                lost=[shots[i].name for i in lost], places=len([i for i in shown if bodies[i] is not None]))


@nb.njit(cache=True, parallel=True, fastmath=True)
def _add_rows(total, weight, img, share, y0):
    """total += img * share for rows from y0 on. share is half the size of the picture."""
    hh, ww = share.shape
    for r in nb.prange(img.shape[0]):
        y = y0 + r
        fy = max(min((y - 0.5) * 0.5, hh - 1.0), 0.0)
        a = min(int(fy), hh - 2)
        fy = np.float32(fy - a)
        for x in range(img.shape[1]):
            if img[r, x, 0] == NONE:
                continue
            fx = max(min((x - 0.5) * 0.5, ww - 1.0), 0.0)
            b = min(int(fx), ww - 2)
            fx = np.float32(fx - b)
            k = (share[a, b] * (1 - fx) + share[a, b + 1] * fx) * (1 - fy) + (share[a + 1, b] * (1 - fx) + share[a + 1, b + 1] * fx) * fy
            if k <= 0.002:
                continue
            weight[y, x] += k
            for c in range(img.shape[2]):
                total[y, x, c] += k * ((np.float32(img[r, x, c]) - np.float32(4000.0)) * np.float32(1 / Q1))
