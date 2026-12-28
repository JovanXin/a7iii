"""A time-lapse video from a series of photos, with the flicker taken out.

Flicker has two sources: the aperture closes a little differently for every photo, and an automatic exposure moves in
steps. Both show as jumps of the whole picture against the photo before. The brightness curve of the series is measured
from those jumps on the raw light, smoothed, and every photo is brought to the smooth curve. What really happens in the
scene, like a sunset, stays."""
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

import cv2
import numba as nb
import numpy as np

from . import Problem, color
from .frames import Photo, Series
from .output import TURN, _put, upright, made

TILES = (120, 80)
WIDTH = {'hd': 1920, '4k': 3840, 'full': 100000}


def tiles(photo):
    """Brightness of the three colours in small tiles, in stops; NaN where a tile is clipped or almost black."""
    d = photo._data
    if photo.shot.kind == 'raw' and d.ndim == 2:
        out = []
        for (y, x), black in zip(((0, 0), (0, 1), (1, 1)), (photo._black[0], photo._black[1], photo._black[3])):
            p = d[y::2, x::2]
            v = (cv2.resize(p.astype(np.float32), TILES, interpolation=cv2.INTER_AREA) - black) / (photo._white - black)
            burnt = cv2.resize((p > 0.97 * photo._white).astype(np.uint8) * 200, TILES, interpolation=cv2.INTER_AREA) > 4
            v[burnt | (v < 0.003)] = np.nan
            out.append(v)
        v = np.stack(out, -1)
    else:
        a = d[::2, ::2]
        f = color.untone(photo._lut)[a] if photo._lut is not None else a.astype(np.float32)
        v = cv2.resize(f, TILES, interpolation=cv2.INTER_AREA)
        top = np.iinfo(a.dtype).max * 0.985 if a.dtype.kind == 'u' else 0.985
        burnt = cv2.resize((a.max(2) > top).astype(np.uint8) * 200, TILES, interpolation=cv2.INTER_AREA) > 4
        v[burnt] = np.nan
        v[v < 0.003] = np.nan
    return np.log2(v)


def jump(a, b, guess):
    """How much brighter the whole picture b is than a, in stops, for each colour. Moving things do not matter, as long
    as they fill less than half of the picture."""
    out = np.zeros(3)
    for c in range(3):
        d = (b[..., c] - a[..., c]).ravel()
        d = d[np.isfinite(d)]
        if d.size < 200:
            out[c] = guess
            continue
        m = np.median(d)
        near = d[np.abs(d - m) < 3 * 1.4826 * np.median(np.abs(d - m)) + 0.02]
        out[c] = near.mean()
    return out


def smooth(v, half):
    """A smooth curve through v: straight lines fitted to the neighbourhood of every point; single outliers do not count."""
    n = len(v)
    x = np.arange(n, dtype=float)
    out = np.empty(n)
    trust = np.ones(n)
    for _ in range(3):
        for i in range(n):
            t = np.clip(1 - np.abs(x - i) / (half + 1), 0, 1)
            w = (1 - (1 - t) ** 3) ** 3 * trust
            m = (w * x).sum() / w.sum()
            y = (w * v).sum() / w.sum()
            s = (w * (x - m) ** 2).sum()
            out[i] = y + (w * (x - m) * (v - y)).sum() / s * (i - m) if s > 1e-9 else y
        r = np.abs(v - out)
        u = np.clip(r / (6 * np.median(r) + 1e-6), 0, 1)
        trust = (1 - u * u) ** 2 + 1e-6
    return out


def even_out(steps, half):
    """The gain each photo needs, in stops. steps: jumps from photo to photo."""
    curve = np.concatenate([[0.0], np.cumsum(steps)])
    return np.clip(smooth(curve, half) - curve, -2.5, 2.5)


def flicker(steps):
    """Strength of the flicker in stops: how far neighbouring photos lie off the course of the brightness."""
    if len(steps) < 2:
        return 0.0
    return float(np.sqrt(np.mean(np.square(np.diff(steps))) / 6))


@nb.njit(cache=True, parallel=True, fastmath=True)
def _gain(img, g):
    """Brightens in place. Clipped places stay white, whatever the gain, so that they do not flicker."""
    for y in nb.prange(img.shape[0]):
        for x in range(img.shape[1]):
            m = max(img[y, x, 0], img[y, x, 1], img[y, x, 2])
            b = min(max((m - np.float32(0.8)) * np.float32(5.5), np.float32(0)), np.float32(1))
            b = b * b * (3 - 2 * b)
            for c in range(3):
                v = img[y, x, c] * g[c]
                img[y, x, c] = v + b * (max(img[y, x, c], min(v, np.float32(1))) - v)


def find_ffmpeg():
    """The Mac's ffmpeg, if there is one that can write ProRes."""
    for p in (shutil.which('ffmpeg'), '/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg'):
        if p and os.access(p, os.X_OK):
            r = subprocess.run([p, '-hide_banner', '-encoders'], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            if ' prores_ks ' in r.stdout:
                return p
    return None


class Film:
    """Takes finished pictures and writes the video. With ffmpeg: ProRes 422 HQ, 10 bit. Otherwise H.264."""

    def __init__(self, folder, size, fps, when=None):
        self.size, self.fps, self.frames = size, fps, 0
        self.part = os.path.join(folder, '.stack-photos-%d.mov' % os.getpid())
        made(self.part)
        self.tool, self.err, self.writer = find_ffmpeg(), None, None
        w, h = size
        if self.tool:
            self.err = tempfile.TemporaryFile()
            stamp = ['-metadata', 'creation_time=%s' % when.strftime('%Y-%m-%dT%H:%M:%S')] if when else []
            self.run = subprocess.Popen(
                [self.tool, '-hide_banner', '-loglevel', 'error', '-f', 'rawvideo', '-pixel_format', 'rgb48le', '-video_size',
                 '%dx%d' % (w, h), '-framerate', '%g' % fps, '-i', 'pipe:0', '-an', '-vf',
                 'scale=in_range=full:out_range=limited:out_color_matrix=bt709:flags=bicubic+accurate_rnd+full_chroma_int'
                 '+full_chroma_inp,format=yuv422p10le,setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
                 '-c:v', 'prores_ks', '-profile:v', '3', '-vendor', 'apl0', '-threads', '3',
                 '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv'] + stamp +
                ['-f', 'mov', self.part], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self.err)
        else:
            self.writer = cv2.VideoWriter(self.part, cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*'avc1'), fps, (w, h))
            if not self.writer.isOpened():
                raise Problem('This Mac cannot write the video. Install ffmpeg (brew install ffmpeg) and try again.')

    def add(self, a16):
        """a16: (h, w, 3) 16-bit RGB."""
        if self.writer:
            self.writer.write(np.ascontiguousarray(a16 >> 8).astype(np.uint8)[..., ::-1].copy())
        else:
            try:
                self.run.stdin.write(memoryview(np.ascontiguousarray(a16)).cast('B'))
            except BrokenPipeError:
                self._failed()
        self.frames += 1

    def _failed(self):
        self.run.wait()
        self.err.seek(0)
        text = self.err.read().decode(errors='replace').strip().splitlines()
        raise Problem('The video could not be written%s.' % (' (%s)' % text[-1][:120] if text else ''))

    def close(self):
        if self.writer:
            self.writer.release()
        else:
            self.run.stdin.close()
            if self.run.wait():
                self._failed()
            self.err.close()
        return self

    def drop(self):
        """Ends early and leaves nothing behind."""
        if not self.writer and self.run.poll() is None:
            self.run.kill()
            self.run.wait()
        if os.path.exists(self.part):
            os.unlink(self.part)

    def save(self, folder, name, shot, note):
        from .output import free_name
        path = free_name(folder, name, ['.mov']) + '.mov'
        _put(self.part, path)
        return [path]


def film_size(size, orientation, kind, wide):
    """Size of the video for photos of this size: whole pictures, or cut to 16:9. Returns the size of the whole picture
    before cutting (as the file lies) and the size of the video."""
    w, h = size
    k = min(1.0, WIDTH[kind] / max(w, h))
    w, h = int(round(w * k)) // 2 * 2, int(round(h * k)) // 2 * 2
    W, H = (h, w) if TURN.get(orientation, (0, 0))[0] % 2 else (w, h)
    if wide and W > H:
        H = min(H, W * 9 // 16 // 2 * 2)
    elif wide:
        W = min(W, H * 9 // 16 // 2 * 2)
    return (w, h), (W, H)


def timelapse(shots, talk, folder, fps=30, kind='4k', wide=False, even=True):
    """The whole job. Returns a dict: film, before and after (flicker in stops), changed (stops the exposure of the photos
    spans), size."""
    n = len(shots)
    if n < 10:
        raise Problem('A time-lapse needs at least 10 photos. You gave %d.' % n)
    s = Series(shots, scene=True)                                             # light as in the scene: gains are exact there
    s.set_reference(n // 2)
    nominal = np.array([v.exposure for v in shots], float)
    ev = np.log2(nominal) if np.all(nominal > 0) else np.zeros(n)
    steps, last = np.zeros((n - 1, 3)), None
    if even:
        with ThreadPoolExecutor(1) as pool:
            job = pool.submit(lambda i: tiles(Photo(shots[i])), 0)
            for i in range(n):
                talk.step('Measuring the brightness', i + 1, n)
                now = job.result()
                if i + 1 < n:
                    job = pool.submit(lambda j: tiles(Photo(shots[j])), i + 1)
                if last is not None:
                    steps[i - 1] = jump(last, now, ev[i] - ev[i - 1])
                last = now
        talk.done()
    raw = s.cam is not None
    if raw:                                                                   # one white balance for all: colours cannot jump
        steps[:] = np.median(steps, 1, keepdims=True)
    half = min(40 if np.ptp(ev) > 0.3 else 20, max(4, n // 3))
    gain = np.stack([even_out(steps[:, c], half) for c in range(3)], 1) if even else np.zeros((n, 3))
    small, out = film_size(s.size, shots[0].orientation, kind, wide)
    w, h = s.size
    film = Film(folder, out, fps, shots[0].taken)
    after, last = np.zeros(n - 1), None
    try:
        for i, p in s.each(range(n)):
            talk.step('Writing the video', i + 1, n)
            if small[0] <= 0.46 * w:                                          # half-size light is plenty for a small video
                img = p.small()
            else:
                img = p.rgb()
            img = cv2.resize(img, small, interpolation=cv2.INTER_AREA) if (img.shape[1], img.shape[0]) != small else img.copy()
            del p
            if even:
                _gain(img, np.float32(2.0 ** gain[i]))
                t = cv2.resize(img, TILES, interpolation=cv2.INTER_AREA)
                t[(t < 0.003) | (t.max(2, keepdims=True) > 0.8)] = np.nan
                t = np.log2(t)
                if last is not None:
                    after[i - 1] = np.median(jump(last, t, 0.0))
                last = t
            if raw:
                a = color.develop(img, s.cam, 'srgb', 16)
            else:
                a = color.code_only(img, s.code, 16)
                if shots[0].adobe_rgb:
                    v = color.decode(a / np.float32(65535), color.SPACES['adobe'][3]).astype(np.float32)
                    a = color.develop(v, color.between('adobe', 'wide'), 'srgb', 16, curve=False)
            a = upright(a, shots[0].orientation)
            y, x = (a.shape[0] - out[1]) // 2, (a.shape[1] - out[0]) // 2
            film.add(a[y:y + out[1], x:x + out[0]])
            del img, a
        talk.done()
        film.close()
    except BaseException:
        film.drop()
        raise
    return dict(film=film, before=flicker(np.median(steps, 1)), after=flicker(after), changed=float(np.ptp(ev)), size=out,
                gain=gain, steps=steps, tool=film.tool)
