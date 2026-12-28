"""Time-lapse: made-up series with known flicker; what counts is what a player sees in the finished video."""
import os
import shutil
import subprocess
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import color, exif, timelapse
from stackphotos.talk import Talk

W, H, N = 900, 600, 40


def series(folder, jpg, auto):
    """Clouds, something big driving through, a strip that is always burnt out. auto: dusk, the exposure follows in thirds
    of a stop. The aperture closes a little differently every time."""
    os.makedirs(folder)
    rng = np.random.default_rng(7)
    base, clouds = synth.scene(W, H, 12) * .5, cv2.GaussianBlur(synth.scene(W * 3, H, 13), (0, 0), 12)
    base[:20] = 1.6
    light = -1.0 * np.arange(N) / N if auto else .1 * np.sin(np.arange(N) / 9)
    ev = np.round(-light * 3) / 3 if auto else np.zeros(N)
    off = rng.normal(size=N) * .08
    out = []
    for i in range(N):
        v = base.copy()
        v[60:260] = clouds[60:260, i * 23:i * 23 + W] * .7
        x = int(i * W / N)
        v[320:420, max(x - 70, 0):x + 70] = (.9, .85, .8)
        k, shutter = 2.0 ** (light[i] + off[i] + ev[i]), .01 * 2.0 ** ev[i]
        p = os.path.join(folder, 'DSC%05d.%s' % (i + 1, 'JPG' if jpg else 'dng'))
        if jpg:
            tint = np.float32([1 + .02 * (i % 2), 1, 1 - .02 * (i % 3)])                                 # the white balance wanders
            synth.write_jpg(p, color.develop(np.float32(v * k) * tint, synth.CAM, 'srgb', 8), synth.later(5 * i), shutter)
        else:
            synth.write_dng(p, synth.sensor(v, k, 15000, 3, np.random.default_rng(i)), synth.later(5 * i), shutter)
        out.append(exif.read(p))
    return out


def watch(path):
    """Brightness of the land below in every frame, in stops, for each colour; and the first frame."""
    c, rows, first = cv2.VideoCapture(path), [], None
    while True:
        ok, f = c.read()
        if not ok:
            break
        first = f if first is None else first
        k = H // 6
        rows.append([np.log2(color.untone(np.float32(v))) for v in color.decode(f[-k:, :, ::-1] / 255.).mean((0, 1))])
    return np.array(rows, float), first


def one(d, name, jpg, auto):
    shots = series(os.path.join(d, name), jpg, auto)
    seen = {}
    for even in (False, True):
        r = timelapse.timelapse(shots, Talk(True), d, even=even)
        path, = r['film'].save(d, '%s_%s' % (name, even), shots[0], '')
        a, first = watch(path)
        assert len(a) == N and first.shape == (H, W, 3), (len(a), first.shape)
        seen[even] = max(timelapse.flicker(np.diff(a[:, c])) for c in range(3))
        assert first[4:14].min() >= (253 if timelapse.find_ffmpeg() else 250), 'the burnt strip turned grey'
    print('  %-34s flicker in the video %.4f stops, without the correction %.4f' % (name, seen[True], seen[False]))
    assert seen[False] > 0.03 and seen[True] < seen[False] / 15
    return path


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        path = one(d, 'raw, fixed exposure', False, False)
        one(d, 'raw, automatic exposure at dusk', False, True)
        one(d, 'jpeg, white balance wanders', True, False)
        p = shutil.which('ffprobe')
        if p and timelapse.find_ffmpeg():
            t = subprocess.run([p, '-v', 'error', '-show_entries', 'stream=codec_name,profile,pix_fmt,color_space,nb_frames', '-of',
                                'csv=p=0', path], capture_output=True, text=True).stdout.strip()
            print('  the file: ' + t)
            assert t == 'prores,HQ,yuv422p10le,bt709,%d' % N
        there, timelapse.find_ffmpeg = timelapse.find_ffmpeg, lambda: None
        one(d, 'raw, on a Mac without ffmpeg', False, False)
        timelapse.find_ffmpeg = there
        assert timelapse.film_size((6000, 4000), 1, '4k', False) == ((3840, 2560), (3840, 2560))
        assert timelapse.film_size((6000, 4000), 8, '4k', True) == ((3840, 2560), (2160, 3840))
        left = [n for n in os.listdir(d) if n.startswith('.')]
        assert not left, left
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
