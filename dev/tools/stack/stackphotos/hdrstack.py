"""Several exposures at every focus position: merges the exposures of each position first, then joins the positions into one
picture that is sharp from front to back and holds the full range of light.

The merged positions wait in a temporary file, so the memory needed does not grow with their number."""
import os
import tempfile

import numpy as np

from . import Problem, hdr
from .focus import in_line, stack
from .frames import Photo, Series, noise_of
from .talk import Talk


def positions(shots):
    """Splits the photos into focus positions. Every position repeats the same exposures in the same order; one that lacks
    a photo is still recognised. Returns (list of positions, exposure steps against the first), or None."""
    e = np.array([s.exposure for s in shots], float)
    if len(e) < 4 or np.any(e <= 0):
        return None
    ev = np.log2(e)

    def split(plan):
        """Reads the photos along the plan (exposures of one full position). None if one of them fits nowhere."""
        out, last = [], len(plan)
        for i, v in enumerate(ev):
            near = np.abs(plan - v)
            k = int(near.argmin())
            if near[k] > 0.3:
                return None
            if k <= last:
                out.append([])
            out[-1].append((k, i))
            last = k
        return out
    best = None
    for start in range(min(len(ev) - 1, 16)):                                 # the plan is a stretch somewhere at the start
        for n in range(2, 10):
            plan = ev[start:start + n]
            if len(plan) < n or np.diff(np.sort(plan)).min() < 0.4:
                break
            got = split(plan)
            if got is None or len(got) < 2:
                continue
            full = sum(len(g) == n for g in got)
            if full * 2 > len(got) and (best is None or full * n > best[0]):
                best = full * n, got, plan
    if best is None:
        return None
    _, got, plan = best
    return [[shots[i] for _, i in g] for g in got], plan - plan[0]


class Merged(Series):
    """The merged positions, handed out like photos."""

    def __init__(self, shots, folder):
        super().__init__(shots)
        self.folder = folder
        self.files, self.raw = [], None

    def store(self, image, scale):
        """Keeps one position: light times scale, as square roots in 16 bits."""
        raw = image.ndim == 2
        if self.raw is None:
            self.raw = raw
        path = os.path.join(self.folder, 'p%03d' % len(self.files))
        with open(path, 'wb') as f:
            for y in range(0, len(image), 256):
                v = np.sqrt(np.clip(image[y:y + 256] * np.float32(scale) + np.float32(self.LOW), 0, 1.0 + self.LOW))
                f.write(np.ascontiguousarray(np.round(v * np.float32(self.FULL))).astype(np.uint16).tobytes())
        self.files.append((path, raw))

    LOW, FULL = 1 / 1024, 65000.0

    def load(self, i, then=None):
        path, raw = self.files[i]
        w, h = self.size
        v = np.fromfile(path, np.uint16).astype(np.float32)
        v *= np.float32(1 / self.FULL)
        v *= v
        v -= np.float32(self.LOW)
        p = Photo.__new__(Photo)
        p.shot, p._data, p.hot, p.top = self.shots[i], None, (), 1.0
        p.cam, p.icc, p.code, p.wb = self.cam, self.icc, self.code, self.wb
        p.mosaic = v.reshape(h, w) if raw else None
        p._rgb = None if raw else v.reshape(h, w, 3)
        p.noise = noise_of(p.mosaic[0::2, 1::2] if raw else p._rgb[::2, ::2, 1].copy())
        p.fixed_soft = self.soft
        return p

    def set_reference(self, i):
        self.soft = None
        p = self.load(i)
        self.soft = p.fixed_soft = p.soft
        return p


def merge(shots, talk, how='auto', ghosts=True):
    """Returns the finished stack as hdr.merge returns a bracket, with some more facts: positions, short (positions that lack
    a photo), order."""
    got = positions(shots)
    if got is None:
        raise Problem('I cannot tell the focus positions apart. Every position needs the same exposures in the same order, for '
                      'example 0, -2, +2. If all photos have one exposure, use "focus".')
    groups, plan = got
    if len(groups) > 255:
        raise Problem('At most 255 focus positions fit into one stack. These are %d; leave some out.' % len(groups))
    longest = max(len(g) for g in groups)
    first = [g[0] for g in groups]
    order = in_line(first)
    groups = [groups[i] for i in order]
    photos = [next(k for k, v in enumerate(shots) if v is g[0]) for g in groups]
    quiet = Talk(True)
    nominal = shots[0].exposure                              # all light counts against the first exposure of the plan
    top = 2.0 ** -plan.min()                                 # light at which the darkest photo clips
    with tempfile.TemporaryDirectory(prefix='stack-photos-') as folder:
        s = Merged([g[0] for g in groups], folder)
        stills = 0
        for k, g in enumerate(groups):
            talk.step('Merging the exposures', k + 1, len(groups), 'position')
            if len(g) > 1:
                r = hdr.merge(g, quiet, how, ghosts, mosaic=s.raw is not False)
                image, src = r['image'], r['series']
                e = 2.0 ** r['ev']                           # each photo against the reference photo
                scale = float(np.median([v / (p.exposure / nominal) for v, p in zip(e, g)]))
                stills += r['still']
            else:
                src = Series(g, scene=True)
                q = src.set_reference(0)
                image = q.mosaic if q.mosaic is not None and s.raw is not False else q.rgb()
                scale = nominal / g[0].exposure
                stills += 1
            if s.size is None:
                s.size, s.wb, s.cam, s.icc, s.code = src.size, src.wb, src.cam, src.icc, src.code
            if s.raw and image.ndim == 3:                    # the camera was bumped: from here on finished colours
                s.raw = False
            s.store(image, scale / top)
            del image, src
        talk.done()
        if not all(raw == s.files[0][1] for _, raw in s.files):
            _all_rgb(s)
        r = stack(s, talk, how)
    r['image'] *= np.float32(top)
    r.update(order=order, photos=photos, positions=len(groups), short=sum(len(g) < longest for g in groups), plan=plan, ev=plan,
             middle=float(2.0 ** ((plan.max() + plan.min()) / 2)), still=stills == len(groups))
    return r


def _all_rgb(s):
    """Positions kept as raw light are turned into colours, when others could not be."""
    for i, (path, raw) in enumerate(s.files):
        if raw:
            s.soft = None
            p = s.load(i)
            img = p.rgb()
            s.files[i] = (path + 'c', False)
            with open(path + 'c', 'wb') as f:
                for y in range(0, len(img), 256):
                    v = np.sqrt(np.clip(img[y:y + 256] + np.float32(s.LOW), 0, 1.0 + s.LOW))
                    f.write(np.ascontiguousarray(np.round(v * np.float32(s.FULL))).astype(np.uint16).tobytes())
            os.unlink(path)
