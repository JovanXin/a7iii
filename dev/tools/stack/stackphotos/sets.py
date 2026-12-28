"""Looks through photos and says in plain words which of them belong together and what they are good for.

Order, time gaps and shooting data make the first cut; small previews then show whether neighbours really show the same
scene, whether the camera stood still, and whether the sharp zone travels through the picture (a focus series)."""
import os
import re
from dataclasses import dataclass

import cv2
import numpy as np
import rawpy

from . import Problem, exif
from .align import View, align
from .jobs import OURS, names, seconds, span

NEAR = 35.0                                                  # seconds between two photos of one set; Shot Lab waits up to 30
TILES = (8, 12)


@dataclass
class Set:
    shots: list
    kind: str                                                # bracket, focus, both, night, lapse, same, few
    words: str = ''                                          # what it looks like
    mode: str = ''                                           # what is made of it, or suggested
    sure: bool = False
    ask: tuple = ()                                          # what else could be meant


# ---- finding the files -----------------------------------------------------------------------------------------------

def _inside(folder):
    out = []
    for name in sorted(os.listdir(folder)):
        p = os.path.join(folder, name)
        stem, ext = os.path.splitext(name)
        if name.startswith('.') or ext.lower() not in exif.ALL or not os.path.isfile(p):
            continue
        if re.search(r'(%s)(_\d+)?(_32bit)?$' % '|'.join(OURS), stem):
            continue                                         # one of our own results
        out.append(p)
    return out


def _deeper(folder):
    """Photos in the folder; if there are none, in the folders inside it (a memory card: DCIM/100MSDCF)."""
    level = [folder]
    for _ in range(3):
        found = [p for d in level for p in _inside(d)]
        if found:
            return found
        level = [os.path.join(d, n) for d in level for n in sorted(os.listdir(d))
                 if not n.startswith('.') and n != 'stacked' and os.path.isdir(os.path.join(d, n))]
    return []


def _between(text):
    """FOLDER/DSC00012.ARW..DSC00020: all photos from the first to the last."""
    folder, name = os.path.split(text)
    a, b = name.split('..', 1)
    a, b = [os.path.splitext(v)[0] if os.path.splitext(v)[1].lower() in exif.ALL else v for v in (a, b)]
    if not os.path.isdir(folder or '.'):
        raise Problem('I cannot find the folder %s.' % folder)
    all_ = _inside(folder or '.')
    number = lambda t: int(re.search(r'(\d*)$', t).group(1) or -1)
    x, y = number(a), number(b)
    lead = re.sub(r'\d+$', '', a)
    if x < 0 or y < 0 or not any(os.path.splitext(os.path.basename(p))[0] == a for p in all_):
        raise Problem('I cannot find "%s". Write the first and the last photo like this: DSC00012.ARW..DSC00020' % text)
    out = []
    for p in all_:
        stem = os.path.splitext(os.path.basename(p))[0]
        n = number(stem)
        if re.sub(r'\d+$', '', stem) == lead and (x <= n <= y or (y < x and (n >= x or n <= y))):
            out.append(p)
    return out


def gather(args):
    """The files behind the names the user gave, each once; of raw + JPEG pairs only the raw. Returns paths and whether
    the user picked single files."""
    paths, picked = [], False
    for a in args:
        a = os.path.expanduser(a)
        if '..' in os.path.basename(a) and not os.path.exists(a):
            paths += _between(a)
            picked = True
        elif os.path.isdir(a):
            got = _deeper(a)
            if not got:
                raise Problem('There are no photos (ARW, JPG, TIFF) in %s.' % a)
            paths += got
        elif os.path.isfile(a):
            if os.path.splitext(a)[1].lower() not in exif.ALL:
                raise Problem('%s is not a photo I can read. I take ARW, JPG and TIFF files.' % a)
            paths.append(a)
            picked = True
        else:
            raise Problem('I cannot find "%s". Drag the photos or the folder into the Terminal window: that types the right '
                          'name for you.' % a)
    first = {}
    rank = {e: i for i, e in enumerate(exif.RAW + exif.TIFF + exif.JPEG)}
    for p in paths:
        stem, ext = os.path.splitext(os.path.realpath(p))
        k = rank[ext.lower()]
        if stem not in first or k < first[stem][0]:
            first[stem] = (k, p)
    return [p for _, p in first.values()], picked


def read_all(paths, talk):
    shots, bad = [], []
    for p in paths:
        try:
            shots.append(exif.read(p))
        except (OSError, ValueError):
            bad.append(os.path.basename(p))
    if bad:
        talk.note('Skipped, cannot be read: %s' % ', '.join(bad[:5]) + (' and %d more' % (len(bad) - 5) if len(bad) > 5 else ''))
    if not shots:
        raise Problem('None of these files could be read.')
    return in_order(shots)


def _number(shot):
    m = re.search(r'(\d+)\D*$', shot.stem)
    return int(m.group(1)) if m else 0


def in_order(shots):
    """As taken. The camera only notes whole seconds, so the file number decides within one; it jumps from 9999 to 1."""
    if any(s.taken is None for s in shots):
        return sorted(shots, key=lambda s: (_number(s), s.name))
    groups = {}
    for s in shots:
        groups.setdefault(s.taken, []).append(s)
    out = []
    for t in sorted(groups):
        g = groups[t]
        wrap = max(map(_number, g)) - min(map(_number, g)) > 5000
        out += sorted(g, key=lambda s: (_number(s) + (10000 if wrap and _number(s) < 5000 else 0), s.name))
    return out


# ---- looking at small previews ---------------------------------------------------------------------------------------

def preview(shot, width=1600):
    """A grey picture of at most about `width` pixels, as the camera shows it (0..1)."""
    g = None
    if shot.kind == 'raw':
        try:
            with rawpy.imread(shot.path) as r:
                try:
                    t = r.extract_thumb()
                    if t.format == rawpy.ThumbFormat.JPEG:
                        g = cv2.imdecode(np.frombuffer(t.data, np.uint8), cv2.IMREAD_GRAYSCALE | cv2.IMREAD_IGNORE_ORIENTATION)
                    if g is not None and max(g.shape) < 700:
                        g = None                             # a mere thumbnail
                except rawpy.LibRawError:
                    pass
                if g is None and r.raw_image_visible is not None and r.raw_image_visible.ndim == 2:
                    m = r.raw_image_visible
                    k = max(2, int(np.ceil(m.shape[1] / width / 2)) * 2)
                    h, w = m.shape[0] // k * k, m.shape[1] // k * k
                    s = cv2.resize(m[:h, :w].astype(np.float32), (w // k, h // k), interpolation=cv2.INTER_AREA)
                    b = float(np.mean(r.black_level_per_channel))
                    g = np.sqrt(np.clip((s - b) / max(r.white_level - b, 1) * 1.6, 0, 1))
        except (rawpy.LibRawError, OSError):
            return None
    else:
        part = 4 if shot.width > 2.5 * width else 2 if shot.width > 1.3 * width else 1
        flag = {1: cv2.IMREAD_GRAYSCALE, 2: cv2.IMREAD_REDUCED_GRAYSCALE_2, 4: cv2.IMREAD_REDUCED_GRAYSCALE_4}[part]
        g = cv2.imread(shot.path, flag | cv2.IMREAD_IGNORE_ORIENTATION)
    if g is None:
        return None
    if g.dtype != np.float32:
        g = g.astype(np.float32) / (np.iinfo(g.dtype).max if g.dtype.kind == 'u' else 1)
    k = max(g.shape) / width
    if k > 1.3:
        g = cv2.resize(g, (int(g.shape[1] / k), int(g.shape[0] / k)), interpolation=cv2.INTER_AREA)
    return g


class Look:
    """What a preview tells: brightness, detail in each part of the picture, and a view for lining up."""

    def __init__(self, g):
        h, w = g.shape
        d = g - cv2.GaussianBlur(g, (0, 0), 1.2)
        e = cv2.GaussianBlur(d * d, (0, 0), 3)
        self.fine = cv2.resize(e, (max(w // 8, TILES[1]), max(h // 8, TILES[0])), interpolation=cv2.INTER_AREA)
        self.place = np.eye(3)                               # from the first photo of the run to this one, in picture widths
        self.detail = np.log(cv2.resize(e, TILES[::-1], interpolation=cv2.INTER_AREA) + 2e-6)
        self.light = float(np.median(g))
        half = cv2.resize(g[:h // 2 * 2, :w // 2 * 2], (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        self.view = View.of(half)


def _alike(a, b):
    """Do two looks show the same scene? Returns how far b moved in shares of the picture width, and the movement itself
    (a matrix in picture widths), or None."""
    if a is None or b is None or a.view.size != b.view.size:
        return None
    m = align(a.view, b.view, 'similar', points=600)
    w = a.view.size[0]
    if not m.ok or m.shift() > 0.2 * w:
        return None
    t = _widths(w)
    return m.shift() / w, t @ m.H @ np.linalg.inv(t)


def _widths(w):
    """Pixels of a picture w pixels wide to picture widths."""
    return np.array([[1 / w, 0, .5 / w], [0, 1 / w, .5 / w], [0, 0, 1.0]])


def _spots(looks):
    """Detail in the parts of the first picture, followed through all photos (photos x parts). Without this, a camera that
    follows a bird would look like a focus series: the detail of the background wanders through the picture."""
    h, w = looks[0].fine.shape
    t = _widths(w)
    out = []
    for v in looks:
        m = np.linalg.inv(t) @ v.place @ np.linalg.inv(looks[0].place) @ t
        e = cv2.warpPerspective(v.fine, m, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT,
                                borderValue=float('nan'))
        out.append(np.log(cv2.resize(e, TILES[::-1], interpolation=cv2.INTER_AREA) + 2e-6).ravel())
    e = np.stack(out)
    return e[:, np.isfinite(e).all(0)]


def travelling(e):
    """Does the sharp zone move through the picture along the series? Returns how clearly (above 1 = yes). e: see _spots().

    In a focus series every part of the picture has its own photo in which it is sharpest, and its sharpness rises and
    falls smoothly. Shake makes whole photos soft and moving things change single parts at random; neither looks like that."""
    n = len(e)
    if n < 3 or e.shape[1] < 6:
        return 0.0
    busy = e.max(0) > np.log(3e-5)                           # parts that hold detail at all
    if busy.sum() < 6:
        return 0.0
    e = e[:, busy]
    if n >= 6:                                               # single photos count less than the run of the curve
        e = _smooth(e, min(1.0, n / 12))
    r = e - np.median(e, 1, keepdims=True)                   # shake: the whole photo is softer
    r = r - r.mean(0)
    rise = np.median(r.max(0) - r.min(0))                    # how much each part changes against the others
    peak = r.argmax(0)
    spread = np.ptp(np.quantile(peak, [.1, .9])) / (n - 1)
    return float(min(rise / 0.7, spread / 0.3))


def _travel(looks):
    """travelling(), also for a series that started in the middle and went both ways."""
    from .focus import order_of
    e = _spots(looks)
    if e.shape[1] < 6:
        return 0.0
    order = order_of(list(e))
    return max(travelling(e), travelling(e[order]) if order[0] else 0.0)


def _smooth(e, sigma):
    n = len(e)
    d = np.arange(n)[:, None] - np.arange(n)[None]
    k = np.exp(-0.5 * (d / sigma) ** 2)
    return (k / k.sum(1, keepdims=True)) @ e


# ---- which photos belong together ------------------------------------------------------------------------------------

def _kin(a, b):
    return (a.kind == b.kind and a.camera == b.camera and (a.width, a.height) == (b.width, b.height) and a.lens == b.lens
            and abs(a.focal - b.focal) <= 0.03 * max(a.focal, 1))


def _steps(shots):
    """Seconds from start to start; None where the files do not tell."""
    return [None if a.taken is None or b.taken is None else (b.taken - a.taken).total_seconds() for a, b in zip(shots, shots[1:])]


def _lost(step, usual):
    """How many photos are missing in a step of an even series: 0, 1 or 2; None if it does not fit."""
    for k in (1, 2, 3) if usual >= 2 else (1,):
        if abs(step - k * usual) <= max(1.01, 0.03 * step):
            return k - 1
    return None


def _regular(steps, least=8):
    """Marks steps that belong to an even series (an interval timer), whatever its interval. Single photos may be missing."""
    out = [False] * len(steps)
    i = 0
    while i < len(steps):
        j = i
        while j < len(steps) and steps[j] is not None and steps[i] and _lost(steps[j], steps[i]) is not None:
            j += 1
        if j - i >= least:
            out[i:j] = [True] * (j - i)
        i = max(j, i + 1)
    return out


def _fast(shots):
    """Marks steps inside a burst: at most a second, and the camera says so or took three photos and more in that second."""
    second = [s.taken.replace(microsecond=0) if s.taken else None for s in shots]
    many = {t for t in second if t and second.count(t) >= 3}
    out = []
    for i, d in enumerate(_steps(shots)):
        a, b = shots[i], shots[i + 1]
        out.append(d is not None and d - a.shutter <= 1 and (a.drive == b.drive == 'burst' or bool({second[i], second[i + 1]} & many))
                   and (not a.exposure or not b.exposure or abs(np.log2(b.exposure / a.exposure)) < 1))
    return out


def _bursts(shots):
    """Cuts a series where one burst ended and another began. Returns the first place of every part."""
    fast = _fast(shots)
    if sum(fast) < 0.6 * len(fast):
        return [0]
    out = [0]
    for i, d in enumerate(_steps(shots)):
        if not fast[i] and d is not None and d - shots[i].shutter > 2 and i + 1 - out[-1] >= 5 and len(shots) - i - 1 >= 5:
            out.append(i + 1)
    return out


def runs(shots, talk):
    """Cuts the photos into runs of the same scene. Returns [(shots, looks, movements)]."""
    steps = _steps(shots)
    even, fast = _regular(steps), _fast(shots)
    near = []
    for i, (a, b) in enumerate(zip(shots, shots[1:])):
        d = steps[i]
        close = d is None or d - a.shutter <= max(NEAR, 1.3 * a.shutter) or even[i]
        near.append(close and _kin(a, b))
    out, run, looks, moved = [], [], [], []
    for i, s in enumerate(shots):
        joined = i > 0 and near[i - 1]
        needed = joined or (i < len(shots) - 1 and near[i])
        if needed:
            talk.step('Looking at the photos', i + 1, len(shots))
        look = None
        if needed:
            g = preview(s)
            look = Look(g) if g is not None else None
        shift = None
        if joined:
            shift = _alike(looks[-1], look)
            if look is not None and looks[-1] is not None:
                look.place = (shift[1] if shift else np.eye(3)) @ looks[-1].place
            shift = shift and shift[0]
            a = shots[i - 1]
            if shift is None:                                # dark or changing pictures: trust the rhythm and the camera
                dark = a.shutter >= 2 and (even[i - 1] or (steps[i - 1] or 0) - a.shutter < 5) and abs(a.shutter - s.shutter) < 0.1
                own = a.drive == s.drive == 'bracket' and (steps[i - 1] or 0) - a.shutter < 3
                timer = even[i - 1] and steps[i - 1] >= 2    # clouds may change everything between two photos
                joined = dark or own or timer or fast[i - 1]
        if not joined and run:
            out.append((run, looks, moved))
            run, looks, moved = [], [], []
        if run:
            moved.append(shift)
        run.append(s)
        looks.append(look)
    talk.done()
    if run:
        out.append((run, looks, moved))
    return out


def patterns(shots):
    """Splits a run whose exposure changes into brackets: the shortest pattern of exposures that repeats.

    Returns (list of brackets, photos left over at the start, at the end), or None."""
    e = np.array([s.exposure for s in shots], float)
    if len(e) < 2 or np.any(e <= 0):
        return None
    ev = np.log2(e)
    if np.ptp(ev) < 0.5:
        return None
    n = len(ev)
    for skip in range(0, min(3, n - 1)):                     # a test photo or two before the bracket
        v = ev[skip:]
        for p in range(2, min(len(v), 15) + 1):
            a = v[:p] - v[0]
            if np.diff(np.sort(a)).min() < 0.22 or np.ptp(a) < 0.55:
                continue
            m = len(v) // p
            rest = len(v) - m * p
            b = v[:m * p].reshape(m, p)
            if np.abs(b - b[:, :1] - a).max() > 0.2 or (m > 1 and np.abs(np.diff(b[:, 0])).max() > 0.4):
                continue
            tail = v[m * p:]
            if rest and (np.abs(tail - tail[0] - a[:rest]).max() > 0.2 or abs(tail[0] - b[-1, 0]) > 0.4):
                if not (m >= 1 and p >= 3 and rest <= 2 and np.abs(tail - b[-1, 0]).max() < 0.2):      # photos after it
                    continue
            if skip and (p < 3 or np.abs(ev[:skip] - v[0]).max() > 0.4):
                continue
            return [shots[skip + i * p:skip + (i + 1) * p] for i in range(m)], skip, rest
    return None


def _gappy(shots):
    """Brackets of which single photos are missing (deleted, or lost). Returns (list of brackets, photos of a full one)."""
    from .hdrstack import positions
    got = positions(shots)
    if got and len(got[1]) >= 3 and all(_planned(g) for g in got[0] if len(g) == len(got[1])):
        return got[0], len(got[1])
    # a single bracket: one step is twice as wide as the others
    e = np.array([s.exposure for s in shots], float)
    if 3 <= len(e) <= 9 and np.all(e > 0):
        d = np.diff(np.sort(np.log2(e)))
        if d.min() > 0.6 and np.abs(d / d.min() - np.round(d / d.min())).max() < 0.25 and np.round(d / d.min()).sum() == len(d) + 1:
            return [shots], len(shots) + 1
    return None


def _planned(shots):
    """Are the steps of this bracket even, as a camera or a careful photographer makes them? Only the outermost may be
    smaller, where the camera's exposure compensation ends."""
    d = np.diff(np.sort(np.log2([s.exposure for s in shots])))
    m = np.median(d)
    inner = d[1:-1] if len(d) >= 4 else d
    return bool(np.abs(inner - m).max() < 0.25 and d.max() < m + 0.25)


def _by_camera(shots):
    """Cuts a run where the camera's own notes change: bracket or not, and a new bracket when its counter starts again."""
    parts = [[shots[0]]]
    for a, b in zip(shots, shots[1:]):
        if (a.drive == 'bracket') != (b.drive == 'bracket') or (
                b.drive == 'bracket' and a.seq_len in (3, 5, 9) and b.seq and a.seq and b.seq <= a.seq):
            parts.append([])
        parts[-1].append(b)
    return parts


def _stops(shots, ref=None):
    """0 / -2 / +2. ref: the exposure that counts as 0, if it is known."""
    ev = np.log2([s.exposure for s in shots])
    if ref is None:
        ref = ev[0] if abs(ev[0] - np.median(ev)) < 0.2 else np.median(ev)
    else:
        ref = np.log2(ref)
    text = []
    for v in ev - ref:
        v = round(v * 3) / 3
        text.append('0' if abs(v) < 0.1 else '%+g' % round(v, 1))
    return ' / '.join(text)


def _moving(moved):
    known = [m for m in moved if m is not None]
    return bool(known) and float(np.median(known)) > 0.0003


def _one(shots, looks, moved, talk):
    """The sets in one run of the same scene."""
    n = len(shots)
    if n == 1:
        return [Set(shots, 'few')]
    if any(s.drive == 'bracket' for s in shots):
        parts = _by_camera(shots)
        if len(parts) > 1:
            out, at = [], 0
            for p in parts:
                out += _one(p, looks[at:at + len(p)], moved[at:at + len(p) - 1], talk)
                at += len(p)
            return _join_stacks(out, shots, looks)
    got = patterns(shots)
    own = got and got[0][0][0].drive == 'bracket'
    if got and (own or all(_planned(v) for v in got[0])):
        sets, skip, rest = got
        p = len(sets[0])
        sure = p >= 3 or own
        out = [Set(s, 'bracket', 'bracket, %s stops' % _stops(s), 'hdr', sure, ('hdr',)) for s in sets]
        if skip:
            out.insert(0, Set(shots[:skip], 'few'))
        if rest:
            out.append(Set(shots[n - rest:], 'few'))
        return _join_stacks(out, shots, looks)
    gappy = _gappy(shots)
    if gappy:
        out = []
        ref = next((g[0].exposure for g in gappy[0] if len(g) == gappy[1]), None)
        for g in gappy[0]:
            lost = gappy[1] - len(g)
            words = 'bracket, %s stops' % _stops(g, ref) + (', %d photo%s missing' % (lost, 's' if lost > 1 else '') if lost else '')
            sure = len(gappy[0]) > 1 or n > 3
            out.append(Set(g, 'bracket', words, 'hdr', sure, ('hdr',)) if len(g) > 1 else Set(g, 'few'))
        return _join_stacks(out, shots, looks)
    if got:
        return [Set(shots, 'few')]                           # somebody tried out exposures
    s = shots[0]
    exposures = np.array([v.exposure for v in shots])
    ev = np.ptp(np.log2(exposures)) if np.all(exposures > 0) else 0.0
    d = [v for v in _steps(shots) if v is not None]
    every = float(np.median(d)) if d else 0.0
    timer = n >= 20 and len(d) == n - 1 and every - s.shutter > 1.5 and all(_regular(_steps(shots)))
    gone = sum(_lost(v, every) or 0 for v in d) if timer else 0
    pace = 'one photo every %s' % seconds(every) + (', %d missing' % gone if gone else '')
    if timer and ev > 0.7:
        return [Set(shots, 'lapse', pace + ', the exposure follows the light', 'timelapse', True,
                    ('timelapse',))]
    if ev > 1.3:
        return [Set(shots, 'few')]
    known = [v for v in looks if v is not None]
    hand = _moving(moved) and s.shutter < 1                  # nobody holds a camera still for longer
    how = 'hand-held' if hand else 'the camera stood still'
    fast = _fast(shots)
    blind = any(m is None and f for m, f in zip(moved, fast))                  # a burst in which the camera swung away
    clear = _travel(known) if len(known) == n and not blind else 0.0
    if clear >= 1 and n >= 4:
        return [Set(shots, 'focus', 'focus series, the sharp zone moves through the picture', 'focus', True, ('focus', 'clean'))]
    light = float(np.median([v.light for v in known])) if known else 0.5
    if s.shutter >= 4 and n >= 10 and light < 0.45 and not hand:
        return [Set(shots, 'night', 'night series, %s each' % seconds(s.shutter), 'trails', True,
                    ('trails', 'light', 'nd') + (('timelapse',) if n >= 20 else ()))]
    if n < 4:
        return [Set(shots, 'few')]
    cuts = _bursts(shots) + [n]
    if len(cuts) > 2:
        return [v for a, b in zip(cuts, cuts[1:]) for v in _one(shots[a:b], looks[a:b], moved[a:b - 1], talk)]
    words = '%s exposure (%s), %s' % ('same' if ev < 0.25 else 'similar', seconds(s.shutter, True), how) if s.shutter else 'same scene, ' + how
    if timer:
        words += ', ' + pace
    burst = n >= 5 and sum(fast) >= 0.6 * (n - 1)
    quick = ('best', 'motion') if burst else ()
    if burst:
        words = 'burst, ' + words
    if hand:
        ask = ('clean', 'highres', 'nd') + quick + ('focus',)
    else:
        ask = ('timelapse', 'nd', 'clean', 'light', 'trails') if timer else ('nd', 'clean') + quick + ('light', 'trails', 'focus')
    if burst and any(m is None for m in moved):              # the picture changes much from photo to photo
        ask = quick + tuple(m for m in ask if m not in quick)
    return [Set(shots, 'same', words, ask[0], False, ask)]


def _join_stacks(sets, shots, looks):
    """Brackets whose sharp zone moves from one to the next belong to one HDR focus stack."""
    b = [s for s in sets if s.kind == 'bracket']
    p = max([len(s.shots) for s in b], default=0)
    if len(b) < 3 or sum(len(s.shots) == p for s in b) * 2 <= len(b):
        return sets
    where = {id(s): v for s, v in zip(shots, looks)}
    first = [where[id(s.shots[0])] for s in b]
    if any(v is None for v in first) or _travel(first) < 1:
        return sets
    full = next(s for s in b if len(s.shots) == p)
    at = [i for i, s in enumerate(sets) if s.kind == 'bracket']
    whole = [v for s in sets[at[0]:at[-1] + 1] for v in s.shots]               # with single photos of positions that lack the rest
    lost = p * len(b) - sum(len(s.shots) for s in b)
    words = 'HDR focus stack: %d focus positions with %d exposures each (%s stops)' % (len(b), p, _stops(full.shots))
    words += ', %d photo%s missing' % (lost, 's' if lost > 1 else '') if lost else ''
    return sets[:at[0]] + [Set(whole, 'both', words, 'hdrstack', True, ('hdrstack',))] + sets[at[-1] + 1:]


def _strays(shots):
    """Photos of which only the JPEG is there, in the middle of a RAW series (the RAW file was deleted or lost)."""
    out = []
    for i, s in enumerate(shots):
        if s.kind == 'raw':
            continue
        a = next((v for v in reversed(shots[max(0, i - 2):i]) if v.kind == 'raw'), None)
        b = next((v for v in shots[i + 1:i + 3] if v.kind == 'raw'), None)
        if a and b and a.camera == s.camera == b.camera and a.taken and b.taken and \
                (b.taken - a.taken).total_seconds() < NEAR + a.shutter + s.shutter:
            out.append(s)
    return out


def sort_out(shots, talk):
    """All sets in the photos, in the order they were taken."""
    out = []
    lone = _strays(shots)
    if lone:
        talk.say('Left out, because only the JPEG is there and the photos around are RAW: %s' % names([s.stem for s in lone]))
        shots = [s for s in shots if s not in lone]
    for run, looks, moved in runs(shots, talk):
        out += _one(run, looks, moved, talk)
    return out


def title(s):
    n = len(s.shots)
    return '%s (%d photo%s)%s' % (span(s.shots), n, '' if n == 1 else 's', ': ' + s.words if s.words else '')
