"""highres against a made-up scene photographed by a shaking hand: is there more real detail, and does it say so honestly?"""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import exif, frames, highres
from stackphotos.talk import Talk

W, H, O = 900, 600, 4                                        # O: how much finer the scene is than the photos


class Out:
    def __init__(self, size, series):
        self.a = np.empty((size[1], size[0], 3), np.float32)

    def put(self, y, rows):
        self.a[y:y + len(rows)] = rows


def view(big, m, s=1):
    """What a sensor with s times finer pixels sees."""
    t = np.array([[1 / s, 0, (1 / s - 1) / 2], [0, 1 / s, (1 / s - 1) / 2], [0, 0, 1]])
    m = m @ t
    out = np.zeros((H * s, W * s, 3), np.float32)
    yy, xx = np.mgrid[0:H * s, 0:W * s].astype(np.float64)
    n = O // s
    for a in range(n):
        for c in range(n):
            x, y = xx + (a + .5) / n - .5, yy + (c + .5) / n - .5
            u = (m[0, 0] * x + m[0, 1] * y + m[0, 2] + .5) * O - .5
            v = (m[1, 0] * x + m[1, 1] * y + m[1, 2] + .5) * O - .5
            out += cv2.remap(big, u.astype(np.float32), v.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
    return out / n / n


def series(d, big, n, full, still=False):
    os.makedirs(d)
    rng = np.random.default_rng(7)
    c = np.array([[1, 0, -W / 2], [0, 1, -H / 2], [0, 0, 1.0]])
    shots, ways = [], []
    for i in range(n):
        a = 0 if still else np.deg2rad(rng.normal() * .25)
        t = (0, 0) if still else rng.normal(size=2) * 10
        m = np.linalg.inv(c) @ np.array([[np.cos(a), -np.sin(a), t[0]], [np.sin(a), np.cos(a), t[1]], [0, 0, 1]]) @ c
        p = os.path.join(d, 'DSC%05d.dng' % (i + 1))
        synth.write_dng(p, synth.sensor(view(big, m), 1, full, 3, np.random.default_rng(100 + i)), synth.later(i // 5), 1 / 250, iso=400)
        shots.append(exif.read(p))
        ways.append(m)
    return shots, ways


def limit(a, truth, n=256):
    """Up to which fineness is at least half of what the picture shows true?"""
    f, total = lambda v: np.sqrt(np.maximum(v, 0) + .003), 0
    for y in range(40, truth.shape[0] - n - 40, n):
        for x in range(40, truth.shape[1] - n - 40, n):
            total = total + np.stack(highres._rings(f(a[y:y + n, x:x + n, 1]), f(truth[y:y + n, x:x + n, 1])))
    c = total[0] / np.sqrt(total[1] * total[2])
    return highres._limit(c * np.abs(c))


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        big = cv2.GaussianBlur(synth.scene(O * W, O * H, 5), (0, 0), .35 * O)
        said = []
        for n, least in ((8, 3.0), (20, 5.5)):
            shots, ways = series(os.path.join(d, str(n)), big, n, 15000.0)
            r = highres.highres(shots, Talk(True), 2.0, Out)
            truth = view(big, ways[r['ref']], 2)
            one = frames.Photo(shots[r['ref']]).ready().rgb()
            x, y = np.meshgrid((np.arange(2 * W) + .5) / 2 - .5, (np.arange(2 * H) + .5) / 2 - .5)
            one = cv2.remap(one, x.astype(np.float32), y.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
            a, b = synth.psnr(one, truth, 40), synth.psnr(r['out'].a, truth, 40)
            real = limit(r['out'].a, truth) / min(limit(one, truth), 0.5)
            print('  %2d photos, 2 times larger: one photo enlarged %.1f dB, this tool %.1f dB; it says the detail is %.2f times finer, really %.2f'
                  % (n, a, b, r['gain'], real))
            assert b > a + least and r['gain'] < 1.03 * real
            said.append(r['gain'])
        assert said[1] > said[0] and said[1] > 1.2
        shots, _ = series(os.path.join(d, 'still'), big, 6, 15000.0, True)
        r = highres.highres(shots, Talk(True), None, Out)
        print('  tripod: it says there is nothing to gain')
        assert r['still'] and r['scale'] == 1
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
