"""Loads photos as linear light: raw mosaics or RGB, white balanced alike, one at a time.

Values run from 0 (black) to 1 (clipped). Small negative values are kept: cutting them off would tint the shadows of
an average.
"""
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

import cv2
import numba as nb
import numpy as np
import rawpy

from . import Problem, color, exif, output
from .demosaic import demosaic

BAYER = [[0, 1], [1, 2]]


@nb.njit(cache=True, parallel=True, fastmath=True)
def _prepare(raw, black, gain, top, out):
    """Sensor numbers to white-balanced light."""
    for y in nb.prange(raw.shape[0]):
        for x in range(raw.shape[1]):
            k = (y & 1) * 2 + (x & 1)
            out[y, x] = min((np.float32(raw[y, x]) - black[k]) * gain[k], top)


@nb.njit(cache=True, parallel=True, fastmath=True)
def _fix_hot(m, noise_a, noise_b, factor, found):
    """Repairs single pixels that shine alone. A star or a lamp also lights the pixels right beside it; a defect does not.

    found: gets for each row how many were repaired, and the columns of the first ones."""
    h, w = m.shape
    src = m.copy()
    for y in nb.prange(2, h - 2):
        for x in range(2, w - 2):
            v = src[y, x]
            if v < 0.004:
                continue
            same = max(max(src[y, x - 2], src[y, x + 2]), max(src[y - 2, x], src[y + 2, x]))
            if v <= factor * same + 0.002:
                continue
            a, b, c, d = src[y, x - 1], src[y, x + 1], src[y - 1, x], src[y + 1, x]
            near = max(max(a, b), max(c, d))
            near = max(near, max(max(src[y - 1, x - 1], src[y - 1, x + 1]), max(src[y + 1, x - 1], src[y + 1, x + 1])))
            base = 0.25 * (src[y, x - 2] + src[y, x + 2] + src[y - 2, x] + src[y + 2, x])
            sd = np.sqrt(max(noise_a * max(base, 0.0), 0.0) + noise_b)
            low = min(min(a, b), min(c, d))
            if v - base > 8 * sd and near - low < 0.25 * (v - base) + 4 * sd and near < 0.4 * v:
                m[y, x] = base
                found[y, 0] += 1
                if found[y, 0] < found.shape[1]:
                    found[y, found[y, 0]] = x


def fix_hot(m, noise_a, noise_b, factor):
    """Repairs the hot pixels of a raw photo. Returns their places (row, column)."""
    found = np.zeros((m.shape[0], 64), np.int32)
    _fix_hot(m, np.float32(noise_a), np.float32(noise_b), np.float32(factor), found)
    y, k = np.nonzero(np.arange(63) < found[:, :1])
    return np.stack([y, found[y, k + 1]], 1)


def always_hot(places, width):
    """The pixels that are hot in a good part of the photos. places: the repaired pixels of each photo."""
    at, times = np.unique(np.concatenate([p[:, 0] * width + p[:, 1] for p in places]), return_counts=True)
    at = at[times >= max(2, len(places) / 4)]
    return np.stack([at // width, at % width], 1)


@nb.njit(cache=True)
def across(m, places, up):
    """Where a star or a light passes right over a hot pixel, a single photo does not show that the pixel is hot. Its place is
    known from the other photos: the light is drawn on there from the pixels of the same colour on both sides.

    up: the value may also become higher."""
    h, w = m.shape
    for i in range(len(places)):
        y, x = places[i]
        if 2 <= y < h - 2 and 2 <= x < w - 2:
            d = 1 if (y + x) & 1 else 2                                      # green has neighbours of its colour nearer by
            v = max(max(min(m[y, x - 2], m[y, x + 2]), min(m[y - 2, x], m[y + 2, x])),
                    max(min(m[y - d, x - d], m[y + d, x + d]), min(m[y - d, x + d], m[y + d, x - d])))
            if up or v < m[y, x]:
                m[y, x] = v


@nb.njit(cache=True, parallel=True, fastmath=True)
def binned(m):
    """Half-size RGB: every 2x2 cell of the mosaic becomes one pixel."""
    h, w = m.shape[0] // 2, m.shape[1] // 2
    out = np.empty((h, w, 3), np.float32)
    for y in nb.prange(h):
        for x in range(w):
            out[y, x, 0] = m[2 * y, 2 * x]
            out[y, x, 1] = 0.5 * (m[2 * y, 2 * x + 1] + m[2 * y + 1, 2 * x])
            out[y, x, 2] = m[2 * y + 1, 2 * x + 1]
    return out


@nb.njit(cache=True, parallel=True, fastmath=True)
def root(x, c):
    """Square-root brightness: noise is about equally strong everywhere and colours keep their ratios."""
    out = np.empty(x.shape, np.float32)
    a, b = x.reshape(-1), out.reshape(-1)
    for i in nb.prange(a.size):
        v = a[i] + c
        b[i] = np.sqrt(v) if v >= 0 else -np.sqrt(-v)
    return out


@nb.njit(cache=True, parallel=True, fastmath=True)
def unroot(x, c, top):
    """Undoes root() in place and cuts overshoots above `top`, so clipped areas stay white."""
    for i in nb.prange(x.shape[0]):
        a = x[i].reshape(-1)
        for j in range(a.size):
            a[j] = min(a[j] * abs(a[j]) - c, top)
    return x


def noise_of(plane):
    """Noise of a one-colour plane as (a, b): variance = a * brightness + b. Picture detail is ignored."""
    p = plane[:plane.shape[0] // 8 * 8, :plane.shape[1] // 8 * 8]
    k = np.array([1, -2, 1], np.float32) / np.sqrt(6)
    r = cv2.sepFilter2D(p, cv2.CV_32F, k, k)
    mean = cv2.resize(p, (p.shape[1] // 8, p.shape[0] // 8), interpolation=cv2.INTER_AREA).ravel()
    var = cv2.resize(r * r, (p.shape[1] // 8, p.shape[0] // 8), interpolation=cv2.INTER_AREA).ravel()
    ok = (mean < 0.7) & (var > 0)
    mean, var = mean[ok], var[ok]
    if mean.size < 500:
        return 1e-4, 1e-7
    # the quietest tenth of the patches in each brightness band is plain noise; 0.63 = that tenth's level for pure noise
    order = np.argsort(mean)
    xs, ys = [], []
    for part in np.array_split(order, min(32, mean.size // 50)):
        xs.append(mean[part].mean())
        ys.append(np.quantile(var[part], 0.10) / 0.63)
    xs, ys = np.maximum(np.array(xs), 0), np.array(ys)
    best = None
    for b in np.concatenate([[0], np.geomspace(1e-9, max(ys.max(), 2e-9), 60)]):
        if b > ys.min() * 1.3:
            break
        a = np.quantile((ys - b) / np.maximum(xs, 1e-4), 0.3)            # detail only ever adds: fit the lower side
        d = np.log(ys / np.maximum(a * xs + b, 1e-12))
        cost = np.minimum(np.where(d > 0, 0.5 * d, -d), 1.0).mean()
        if best is None or cost < best[0]:
            best = cost, a, b
    return max(float(best[1]), 1e-9), max(float(best[2]), 1e-10)


class Photo:
    """One photo's pixels, kept only as long as they are needed.

    Creating it reads the file (safe in a background thread); ready() then turns the numbers into light."""

    def __init__(self, shot):
        self.shot = shot
        self.mosaic = None                                   # raw photos: (h, w) light behind the sensor's filters
        self._rgb = None                                     # other photos: (h, w, 3) light
        self._data = None
        self.cam = None                                      # camera colours to the wide space; None: already finished
        self.icc = None
        self.code = None
        self.wb = None
        self.hot = np.zeros((0, 2), int)                     # places (row, column) of the hot pixels that were repaired
        self.noise = None
        self.fixed_soft = None
        self.top = 1.0
        if shot.kind == 'raw':
            self._read_raw(shot.path)
        else:
            self._read_rgb(shot.path)

    def ready(self, wb=None, hot=True, top=1.0, scene=False):
        """wb: use this white balance instead of the photo's own. top: brighter values are cut to this. scene: see Series."""
        self.top = top
        if self._data is None:
            return self
        if self.shot.kind == 'raw' and self.cam is not None and self._data.ndim == 2:
            use = np.array(wb if wb is not None else self.wb, float)
            self.wb = use = use / use[1]
            gain = np.array([use[c] / (self._white - b) for c, b in zip((0, 1, 1, 2), self._black)], np.float32)
            m = np.empty(self._data.shape, np.float32)
            _prepare(self._data, np.array(self._black, np.float32), gain, np.float32(top), m)
            self.mosaic = m
            self.noise = noise_of(m[0::2, 1::2])
            if hot:
                self.hot = fix_hot(m, *self.noise, 3.0)
        else:
            lut = self._lut
            if scene and lut is not None and self.cam is None:
                lut = color.untone(lut)
            self._rgb = lut[self._data] if lut is not None else np.minimum(self._data.astype(np.float32), top)
            self.noise = noise_of(self._rgb[::2, ::2, 1].copy())
        self._data = self._lut = None
        return self

    # raw ----------------------------------------------------------------------------------------------------------
    def _read_raw(self, path):
        try:
            r = rawpy.imread(path)
        except (rawpy.LibRawError, OSError):
            return self._apple(path)
        with r:
            try:
                pat = None if r.raw_pattern is None else np.asarray(r.raw_pattern)
                raw = r.raw_image_visible
            except (rawpy.LibRawError, ValueError):
                return self._apple(path)
            xyz = np.asarray(r.rgb_xyz_matrix)[:3]
            if pat is None or pat.shape != (2, 2) or raw is None or raw.ndim != 2 or not np.any(xyz):
                return self._other_raw(r)
            pat = np.where(pat == 3, 1, pat)
            s = r.sizes
            y0, x0, h, w = 0, 0, raw.shape[0], raw.shape[1]
            if getattr(s, 'crop_width', 0) and s.crop_width <= w and s.crop_height <= h:
                y0, x0, h, w = s.crop_top_margin & ~1, s.crop_left_margin & ~1, s.crop_height, s.crop_width
            ry, rx = [int(v[0]) for v in np.nonzero(pat == 0)]                 # start on a red pixel
            y0, x0 = y0 + ry, x0 + rx
            h, w = min(h, raw.shape[0] - y0) & ~1, min(w, raw.shape[1] - x0) & ~1
            blk = list(r.black_level_per_channel)
            white = r.white_level
            cw = r.camera_white_level_per_channel
            if cw and min(cw) > max(blk):
                white = min(white, min(cw))
            self._black = [blk[i] for i in (0, 1, 3, 2)]     # red, green beside red, green beside blue, blue
            self._white = white
            self.wb = self._balance(r)
            self.cam = color.camera_matrix(xyz)
            self._data = raw[y0:y0 + h, x0:x0 + w].copy()

    @staticmethod
    def _balance(r):
        wb = np.array(r.camera_whitebalance[:3], float)
        if wb[1] <= 0 or np.any(wb <= 0):
            wb = np.array(r.daylight_whitebalance[:3], float)
        return wb if np.all(wb > 0) else np.ones(3)

    def _other_raw(self, r):
        """Sensors with another colour pattern: LibRaw's own conversion."""
        self._data = r.postprocess(use_camera_wb=True, no_auto_bright=True, gamma=(1, 1), output_bps=16, user_flip=0,
                                   output_color=rawpy.ColorSpace.raw)
        self._lut = np.arange(65536, dtype=np.float32) / 65535
        self.cam = color.camera_matrix(np.asarray(r.rgb_xyz_matrix)[:3])

    def _apple(self, path):
        """Files LibRaw cannot read go through the raw engine built into macOS."""
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'a.tiff')
            p = subprocess.run(['/usr/bin/sips', '-s', 'format', 'tiff', path, '--out', out], capture_output=True)
            if p.returncode or not os.path.exists(out):
                raise Problem('%s could not be read. Is the file complete? Try copying it from the card again.' % self.shot.name)
            self._read_rgb(out)

    # finished pictures ----------------------------------------------------------------------------------------------
    def _read_rgb(self, path):
        a = cv2.imread(path, cv2.IMREAD_UNCHANGED | cv2.IMREAD_IGNORE_ORIENTATION)
        if a is None:
            raise Problem('%s could not be read. Is the file complete? Try copying it again.' % self.shot.name)
        if a.ndim == 2:
            a = np.repeat(a[:, :, None], 3, 2)
        a = cv2.cvtColor(a[:, :, :3], cv2.COLOR_BGR2RGB)
        self.icc = output.icc_of(path)
        self._data = a
        if a.dtype.kind == 'f':
            self._lut, self.code = None, 'linear'
        else:
            both = color.profile_curve(self.icc) if self.icc else None
            if both is None:
                c = 2.19921875 if self.shot.adobe_rgb else 'srgb'
                dec, enc = color.decode(np.linspace(0, 1, color.N + 1), c), color.table(lambda x: color.encode(x, c))
                self.icc = color.profile('adobe' if self.shot.adobe_rgb else 'srgb')
            else:
                dec, enc = both
            top = np.iinfo(a.dtype).max
            self._lut = np.interp(np.linspace(0, 1, top + 1), np.linspace(0, 1, color.N + 1), dec).astype(np.float32)
            self.code = enc

    # views ----------------------------------------------------------------------------------------------------------
    @property
    def size(self):
        a = next(v for v in (self.mosaic, self._rgb, self._data) if v is not None)
        return a.shape[1], a.shape[0]

    @property
    def soft(self):
        """The small offset used in root(): a few times the noise in the dark."""
        return float(np.clip(5 * np.sqrt(self.noise[1]), 3e-4, 0.02)) if self.noise else 0.003

    @property
    def root_c(self):
        """The offset of root() this photo is worked with: the same for a whole series (see Series)."""
        return self.fixed_soft if self.fixed_soft is not None else self.soft

    def rows(self, r0, r1, rooted=False):
        """Rows r0..r1 as RGB: linear light, or its square root (better for resampling: no dark rings round lamps)."""
        c = np.float32(self.root_c)
        if self._rgb is not None:
            a = self._rgb[r0:r1]
            return root(a, c) if rooted else a
        h = self.mosaic.shape[0]
        a, b = max(r0 - 8, 0) & ~1, min(r1 + 8, h)
        out = demosaic(root(self.mosaic[a:b], c), BAYER)[r0 - a:r1 - a]
        return out if rooted else unroot(out, c, np.float32(self.top))

    def rgb(self):
        """Full-size linear RGB."""
        if self._rgb is not None:
            return self._rgb
        w, h = self.size
        out = np.empty((h, w, 3), np.float32)
        for y in range(0, h, 512):
            out[y:y + 512] = self.rows(y, min(y + 512, h))
        return out

    def small(self):
        """Half-size linear RGB."""
        if self.mosaic is not None:
            return binned(self.mosaic)
        w, h = self.size
        return cv2.resize(self._rgb[:h // 2 * 2, :w // 2 * 2], (w // 2, h // 2), interpolation=cv2.INTER_AREA)

    def luma(self, root_c=None):
        """Full-size brightness (red + 2 green + blue) / 4 without demosaicing."""
        c = np.float32(self.soft if root_c is None else root_c)
        k = np.array([0.25, 0.5, 0.25], np.float32)
        if self.mosaic is not None:
            return cv2.sepFilter2D(root(self.mosaic, c), cv2.CV_32F, k, k, borderType=cv2.BORDER_REFLECT_101)
        return root(self._rgb, c) @ np.array([0.25, 0.5, 0.25], np.float32)


class Series:
    """A set of photos to be read one after another, each with the reference photo's white balance."""

    def __init__(self, shots, hot=True, top=1.0, scene=False):
        """scene: take the camera's brightness curve out of JPEG and TIFF photos, so their numbers follow the exposure."""
        self.shots = shots
        self.hot, self.top, self.scene = hot, top, scene
        self.wb = self.size = self.soft = None
        self.known = None                                    # hot pixels of the whole series, see always_hot
        self.raw_pattern = False
        self._pool = ThreadPoolExecutor(1)
        self._next = {}

    def __len__(self):
        return len(self.shots)

    def set_reference(self, i):
        """Photo i decides white balance, colours and size."""
        p = Photo(self.shots[i]).ready(None, self.hot, self.top, self.scene)
        self.wb, self.cam, self.icc, self.code, self.size = p.wb, p.cam, p.icc, p.code, p.size
        self.raw_pattern = p.mosaic is not None              # still behind the colour filters
        self.soft = p.fixed_soft = p.soft
        if self.scene and p.cam is None:
            code = p.code if not isinstance(p.code, str) else color.table(color.encode)
            self.code = np.interp(np.sqrt(np.clip(color.table(color.tone), 0, 1)) * color.N, np.arange(color.N + 1), code)
            self.icc = p.icc or color.profile('srgb')
        return p

    def load(self, i, then=None):
        """Photo i; `then` is the one needed next and is read meanwhile."""
        job = self._next.pop(i, None)
        p = job.result() if job else Photo(self.shots[i])
        self._next.clear()
        if then is not None:
            self._next[then] = self._pool.submit(Photo, self.shots[then])
        if self.size and p.size != self.size:
            raise Problem('%s has another size (%d x %d) than the others (%d x %d). Use photos of one size, for '
                          'example not a mix of full frame and APS-C crop.' % ((p.shot.name,) + p.size + self.size))
        p.ready(self.wb, self.hot, self.top, self.scene)
        if self.known is not None and p.mosaic is not None:
            across(p.mosaic, self.known, False)
        p.fixed_soft = self.soft
        return p

    def each(self, order):
        """Yields (i, photo) along `order`, reading one photo ahead."""
        order = list(order)
        for k, i in enumerate(order):
            yield i, self.load(i, order[k + 1] if k + 1 < len(order) else None)
