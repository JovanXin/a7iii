"""Ranks the photos of one scene by sharpness and copies the best few. For bursts and for the Pre-Capture mod.

Sharp means: at the edges in the picture there is much fine contrast for the coarse contrast that is there. That compares
photos of the same scene, whatever their brightness and noise. What it means in pixels is found by blurring the sharpest
photo on purpose. If something moves through the photos, its own blur counts as well: the larger of the two."""
import os
import shutil
import tempfile

import cv2
import numba as nb
import numpy as np

from . import Problem, color, exif, motion
from .frames import Series
from . import output
from .output import free_name

ACROSS = 375                                                 # cells in the width of the picture
MOST = 100                                                   # with more photos, moving things are not looked for
STREAKS = (0.0, 1.5, 2.83, 4.9, 8.94)                        # blur tried out on the sharpest photo, pixels


@nb.njit(cache=True, parallel=True, fastmath=True)
def _steep(v, c, out):
    """Mean squared change of brightness per cell of c x c pixels, in four directions."""
    _, h, w = out.shape
    top, right = v.shape[0] - 1, v.shape[1] - 1
    for j in nb.prange(h):
        for i in range(w):
            a = b = d = e = np.float32(0)
            for y in range(max(j * c, 1), min((j + 1) * c, top)):
                for x in range(max(i * c, 1), min((i + 1) * c, right)):
                    q = v[y, x + 1] - v[y, x - 1]
                    a += q * q
                    q = v[y + 1, x] - v[y - 1, x]
                    b += q * q
                    q = v[y + 1, x + 1] - v[y - 1, x - 1]
                    d += q * q
                    q = v[y - 1, x + 1] - v[y + 1, x - 1]
                    e += q * q
            k = np.float32(0.25 / (c * c))
            out[0, j, i], out[1, j, i], out[2, j, i], out[3, j, i] = a * k, b * k, d * k * np.float32(.5), e * k * np.float32(.5)


class Edges:
    """How steep the edges are in one photo, seen finely and coarsely, in four directions and small cells, without the
    noise. Four directions because a movement blurs in one of them only. Works on full-size pixels: a blur of one or two
    pixels no longer shows in a smaller picture."""

    def __init__(self, photo, code=None, streak=None):
        """code: turns the light of a JPEG or TIFF back into its finished values. streak: (length, upright or not), blurs
        the photo first, as a movement during the exposure would."""
        if photo.mosaic is None and code is not None and not isinstance(code, str):
            v = color.code_only(photo.rgb(), code, 16) @ np.array([.25, .5, .25], np.float32) / np.float32(65535)
        else:
            v = photo.luma(photo.root_c)
        if streak and streak[0]:
            a = streak[0] ** 2 / 24                                           # a kernel with the spread of such a streak
            k = np.float32([a, 1 - 2 * a, a] if streak[0] < 2 else np.ones(int(round(np.sqrt(streak[0] ** 2 + 1)))))
            v = cv2.filter2D(v, -1, (k if streak[1] else k[None]) / k.sum(), borderType=cv2.BORDER_REFLECT)
        self.cell = c = max(1, v.shape[1] // ACROSS)
        self.shape = h, w = v.shape[0] // c, v.shape[1] // c
        fine, self.coarse = np.empty((4, h, w), np.float32), np.empty((4, h, w), np.float32)
        _steep(cv2.GaussianBlur(v, (0, 0), 0.5 if photo.mosaic is not None else 0.85), c, fine)          # luma() smooths raw
        _steep(cv2.GaussianBlur(v, (0, 0), 2.0), c, self.coarse)
        self.power = self.coarse.mean(0)
        flat = self.power <= np.quantile(self.power, 0.10)                    # cells without edges show the noise alone
        self.fine = np.maximum(fine - np.array([np.median(f[flat]) for f in fine])[:, None, None], 0)

    def score(self, usual, mask=None):
        """Sharpness in stops: about one less when edges are four times as wide. usual: contrast of a clear edge, the same
        for all photos."""
        k = 1 / (self.power + usual)                                          # clear edges count alike, faint ones less
        if mask is not None:
            k = k * mask
        f, c = (self.fine * k).sum((1, 2)), (self.coarse * k).sum((1, 2))
        return float(np.mean(0.5 * np.log2((f + 1e-9) / (c + 1e-9)))) if c.min() > 0 else None


def _place(a, m, size, edges):
    """A mask of the lined-up series in the cells of one photo as it was taken. m: that photo's movement."""
    h, w = edges.shape
    k = size[0] / a.shape[1]                                                  # mask pixels to photo pixels
    j = float(edges.cell)                                                     # cells to photo pixels
    S = np.array([[k, 0, (k - 1) / 2], [0, k, (k - 1) / 2], [0, 0, 1.0]])
    C = np.array([[j, 0, (j - 1) / 2], [0, j, (j - 1) / 2], [0, 0, 1.0]])
    a = cv2.GaussianBlur(a.astype(np.float32), (0, 0), max(0.5, j / k / 2.5))
    return cv2.warpPerspective(a, np.linalg.inv(C) @ (np.eye(3) if m is None else m.H) @ S, (w, h), flags=cv2.INTER_LINEAR)


def _inside(moment, m, size, edges):
    """Where the moving thing itself is: not its shadow, and not its outline, which also shows what is behind it."""
    a = motion.solid(moment.region(1) & moment.core & (1 - moment.shade), 1)
    a = _place(cv2.dilate(a, np.ones((3, 3), np.uint8)), m, size, edges)
    inside = cv2.erode(np.float32(a > 0.9), np.ones((3, 3), np.uint8))
    return inside if inside.sum() > max(12, 0.15 * a.sum()) else a


def _pixels(scores, series, code, usual, mask):
    """Blur of each photo in pixels against the sharpest, from the scores. mask(i, edges): what counted in photo i."""
    known = [v for v in scores if v is not None]
    if not known:
        return np.zeros(len(scores))
    top = int(np.argmax([v if v is not None else -np.inf for v in scores]))
    p = series.load(top)
    curve = []
    for length in STREAKS:
        tried = [Edges(p, code, (length, up)) for up in ((0,) if not length else (0, 1))]
        curve.append(np.mean([e.score(usual, mask(top, e)) for e in tried]))
    curve = np.minimum.accumulate(np.array(curve) - 1e-6 * np.arange(len(curve)))
    out = np.interp([-(v if v is not None else -9.0) for v in scores], -curve, STREAKS)
    return np.where([v is None for v in scores], STREAKS[-1], out)


def rank(shots, talk, how='auto'):
    """Returns (blur, moving): how much blurrier each photo is than the sharpest one, in pixels, and whether something moving
    counted."""
    n = len(shots)
    edges = [None] * n
    seen = None
    if 4 <= n <= MOST:
        def look(i, photo, series):
            edges[i] = Edges(photo, series.code)
        try:
            seen = motion.watch(shots, talk, how, 4 if max(shots[0].width, shots[0].height) >= 4000 else 2, look)
        except Problem:
            seen = None
    s = seen.series if seen else Series(shots)
    if not seen:
        s.set_reference(n // 2)
    if any(e is None for e in edges):
        for i, p in s.each(range(n)):
            talk.step('Measuring the sharpness', i + 1, n)
            edges[i] = Edges(p, s.code)
        talk.done()
    talk.say('   Comparing ...')
    usual = float(np.median([np.quantile(e.power, 0.95) for e in edges])) * 0.3 + 1e-9

    def blur(mask):
        return _pixels([edges[i].score(usual, mask(i, edges[i])) if mask(i, edges[i]) is not False else None for i in range(n)],
                       s, s.code, usual, mask)
    all_ = lambda i, e: None
    there = [m for m in seen.live if m.chosen] if seen and seen.restless <= 0.6 else []
    if len(there) < max(3, 0.3 * n):
        return blur(all_), False
    # something moves: its own sharpness, and that of the places where it never is, which shows how steady the camera was
    move = lambda i: None if seen.still else seen.moves[i]
    size = s.size
    path = cv2.dilate(np.max([m.region() for m in there], 0), np.ones((5, 5), np.uint8))
    around = lambda i, e: False if i in seen.lost else 1 - np.clip(_place(path, move(i), size, e) * 3, 0, 1)

    def itself(i, e):
        m = seen.moments[i]
        return _inside(m, move(i), size, e) if m is not None and m.chosen else False
    # its own blur already contains the shake of the camera, so the larger of the two is the blur of the photo
    both = np.maximum(blur(around if path.mean() < 0.75 else all_), blur(itself))
    return np.sqrt(np.maximum(both ** 2 - both.min() ** 2, 0)), True


def choose(blur, count, limit=4.0):
    """The sharpest photo of each stretch of the series, so that the copies show different moments; a stretch without a
    usable photo (more blur than `limit`) gives its place to the next best."""
    n = len(blur)
    got = []
    for part in np.array_split(np.arange(n), min(count, n)):
        k = int(part[np.argmin(blur[part])])
        if blur[k] <= limit:
            got.append(k)
    for k in np.argsort(blur, kind='stable'):
        if len(got) >= min(count, n):
            break
        if k not in got:
            got.append(int(k))
    return sorted(got, key=lambda k: blur[k])


def family(path):
    """A photo and what belongs to it: the JPEG beside the raw file, Lightroom's .xmp."""
    folder, name = os.path.split(os.path.abspath(path))
    stem = os.path.splitext(name)[0].lower()
    out = [os.path.join(folder, v) for v in sorted(os.listdir(folder))
           if os.path.splitext(v)[0].lower() == stem and os.path.splitext(v)[1].lower() in exif.ALL + ('.xmp', '.hif', '.heic')
           and os.path.isfile(os.path.join(folder, v))]
    return out or [path]


class Copies:
    """Files to be copied into one new folder."""

    def __init__(self, files):
        self.files = files

    def save(self, folder, name, shot, note):
        os.makedirs(folder, exist_ok=True)
        part = tempfile.mkdtemp(prefix='.stack-photos-', dir=folder)
        output.made(part)
        try:
            for f in self.files:
                shutil.copy2(f, os.path.join(part, os.path.basename(f)))
            os.chmod(part, 0o755)
            path = free_name(folder, name, [''])
            os.rename(part, path)
            output.made(path)
        except BaseException:
            for v in os.listdir(part):
                os.unlink(os.path.join(part, v))
            os.rmdir(part)
            raise
        return [path]
