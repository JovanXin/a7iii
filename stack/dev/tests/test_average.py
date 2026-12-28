"""clean and nd against made-up series with known truth: noise, movement of the camera, moving things, uneven exposure."""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import Problem, color, exif, frames
from stackphotos.jobs import run
from stackphotos.merge import average
from stackphotos.talk import Talk
from test_auto import shake

W, H = 1200, 800
QUIET = Talk(True)
THINGS = [(240, 240, 30, 20, (.5, .3, .1)), (720, 400, 45, 30, (.05, .05, .05)), (560, 640, 60, 30, 1.25)]


def photos(d, n, full, ev, move, things=True, jpg=False, seed=5):
    """Writes a series; returns its shots and each photo as it would be without noise, at the even exposure."""
    rng = np.random.default_rng(seed)
    big = synth.scene(2 * W, 2 * H, seed)
    shots, truth = [], []
    for i in range(n):
        b = big.copy()
        for k, (x, y, rx, ry, c) in enumerate(THINGS if things else []):
            m = np.zeros(b.shape[:2], np.uint8)
            p = (int(2 * (x + (i - n // 2) * (20, -25, 14)[k])), int(2 * (y + (i - n // 2) * (7, 7, -11)[k])))
            cv2.ellipse(m, p, (2 * rx, 2 * ry), 20 * i, 0, 360, 255, -1, cv2.LINE_AA)
            m = m[..., None].astype(np.float32) / 255
            b = b * (1 - m) + m * (b * c if isinstance(c, float) else np.array(c, np.float32))
        v = synth.moved(b, shake(rng) if move else np.eye(3), W, H)
        truth.append(v)
        p = os.path.join(d, 'a%02d.%s' % (i, 'jpg' if jpg else 'dng'))
        e = 2.0 ** ev[i % len(ev)]
        if jpg:
            noisy = v * e + np.random.default_rng(i).normal(size=v.shape).astype(np.float32) * np.sqrt(v * e / full)
            synth.write_jpg(p, color.develop(noisy, synth.CAM, 'srgb', 8), synth.later(i), 1 / 60 * e)
        else:
            synth.write_dng(p, synth.sensor(v, e, full, 3, np.random.default_rng(100 + i)), synth.later(i), 1 / 60 * e)
        shots.append(exif.read(p))
    return shots, truth


def light(shot):
    return frames.Photo(shot).ready().rgb()


def clean(d, name, n, full, ev):
    shots, truth = photos(d, n, full, ev, True)
    r = average(shots, QUIET, ghosts=True)
    ref = r['ref']
    e = 2.0 ** ev[ref % len(ev)]
    one = light(shots[ref])
    flat = np.mean([light(s) for s in shots], 0)
    t = truth[ref] * e
    a, b, c = synth.psnr(one, t), synth.psnr(flat, t), synth.psnr(r['image'], t)
    print('  clean, %-27s one photo %.1f, plain average %.1f, result %.1f dB; %.1f of %d photos used per place'
          % (name + ':', a, b, c, np.median(r['kept']), n))
    return a, b, c, float(np.median(r['kept']))


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        a, b, c, k = clean(d, '8 photos', 8, 1500, (0,))
        assert c > a + 3 and c > b + 8 and k > 7
        a, b, c2, k = clean(d, 'exposure drifts by 2/3 stop', 8, 1500, (0, .33, -.33, .15, 0, -.2, .33, .1))
        assert c2 > c - 1.2 and k > 7, 'uneven exposure costs too much'
        # nd: the average of what each photo saw, moving things included
        shots, truth = photos(d, 16, 6000, (0,), False)
        want = np.mean(truth, 0)
        r = average(shots, QUIET)
        one, got = synth.psnr(light(shots[8]), want), synth.psnr(r['image'], want)
        p = os.path.join(d, 'free.dng')                      # the colour filters set a limit when the camera stands still
        synth.write_dng(p, synth.sensor(want, 1, 6000), synth.later(0), 1 / 60)
        limit = synth.psnr(light(exif.read(p)), want)
        print('  nd, tripod, 16 photos:             one photo %.1f, result %.1f dB (without any noise: %.1f)' % (one, got, limit))
        assert r['still'] and got > one + 4 and got > limit - 1
        shots, truth = photos(d, 16, 6000, (0,), True, things=False)
        r = average(shots, QUIET)
        one, got = synth.psnr(light(shots[8]), truth[8]), synth.psnr(r['image'], truth[8])
        flat = synth.psnr(np.mean([light(s) for s in shots], 0), truth[8])
        print('  nd, hand-held, 16 photos:          one photo %.1f, plain average %.1f, result %.1f dB' % (one, flat, got))
        assert not r['still'] and got > one and got > flat + 8
        # nothing stands still: must not fail, must simply average
        shots = []
        for i in range(6):
            p = os.path.join(d, 'w%d.dng' % i)
            synth.write_dng(p, synth.sensor(synth.moved(synth.scene(2 * W, 2 * H, 20 + i), np.eye(3), W, H), 1, 6000, 3), synth.later(i), 1)
            shots.append(exif.read(p))
        r = average(shots, QUIET)
        assert r['loose'] and r['used'] == 6
        try:
            average(shots, QUIET, ghosts=True)
            raise AssertionError('different scenes went through as one')
        except Problem as e:
            print('  different scenes: "%s"' % e)
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
