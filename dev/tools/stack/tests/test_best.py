"""Best: bursts in which the blur of every photo is known. The sharpest photos must be found, and only copies be made."""
import hashlib
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
import test_motion
from stackphotos import best, color, exif
from stackphotos.talk import Talk

W, H, N = test_motion.W, test_motion.H, 12


def streak(length, turn):
    """The mark that a movement during the exposure leaves."""
    n = max(int(np.ceil(length)) | 1, 3)
    k, c = np.zeros((n * 8 + 8, n * 8 + 8), np.float32), n * 4
    a, b = np.cos(turn) * length * 4, np.sin(turn) * length * 4
    cv2.line(k, (int(c - a), int(c - b)), (int(c + a), int(c + b)), 1, 8)
    k = cv2.resize(k[:n * 8, :n * 8], (n, n), interpolation=cv2.INTER_AREA)
    return k / k.sum()


def burst(folder, seed, mover, shake, jpg):
    """Returns the photos and the blur in pixels that counts: of the moving figure and of the camera."""
    rng = np.random.default_rng(seed)
    os.makedirs(folder)
    scene = synth.scene(W, H, 30 + seed) * .8
    rough = synth._bands(np.random.default_rng(seed + 99), H, W, 14, 1.3, .3)[..., None]
    skin = (np.array([.45, .3, .2]) * np.exp(.45 * rough)).astype(np.float32)
    all_, own = rng.uniform(.1, 3, N) if shake else np.full(N, .3), rng.uniform(.1, 6, N) if mover else np.zeros(N)
    turn, shots = rng.uniform(0, 3, N), []
    for i in range(N):
        v = scene
        if mover:
            f = test_motion.figure(180 + 800 * i / (N - 1), 420 - 120 * np.sin(np.pi * i / (N - 1)), .5 * np.sin(i), 200, skin)
            k = streak(own[i], turn[i])
            c = cv2.filter2D(f[0], -1, k)[..., None]
            v = scene * f[2] * (1 - c) + cv2.filter2D(f[1] * f[0], -1, k)
        v = cv2.filter2D(np.float32(v), -1, streak(all_[i], turn[i] + 1))
        t = rng.normal(size=2) * (3 if shake else 0)
        v = cv2.warpAffine(v, np.float32([[1, 0, t[0]], [0, 1, t[1]]]), (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
        p = os.path.join(folder, 'DSC%05d' % (i + 1))
        if jpg:
            synth.write_jpg(p + '.JPG', color.develop(v, synth.CAM, 'srgb', 8), synth.later(i // 5), 1 / 500)
        else:
            synth.write_dng(p + '.dng', synth.sensor(v, 1, 7500, 3, np.random.default_rng(i)), synth.later(i // 5), 1 / 500, iso=800)
        shots.append(exif.read(p + ('.JPG' if jpg else '.dng')))
    return shots, np.hypot(all_, own)


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    place = lambda v: np.argsort(np.argsort(v))
    try:
        for name, seed, mover, shake, jpg, least in (('camera shake, raw', 1, 0, 1, 0, .75), ('camera shake, jpeg', 2, 0, 1, 1, .75),
                                                     ('something moves, raw', 1, 1, 0, 0, .8), ('something moves, jpeg', 2, 1, 0, 1, .55)):
            shots, blur = burst(os.path.join(d, name), seed, mover, shake, jpg)
            found, moving = best.rank(shots, Talk(True))
            order = float(np.corrcoef(place(found), place(blur))[0, 1])
            first = int(np.argmin(found))
            more = np.sqrt(np.maximum(blur ** 2 - blur[first] ** 2, 0))
            print('  %-22s order agrees to %.2f; the first has %.1f px of blur (%.1f to %.1f in the series); blur found to %.1f px'
                  % (name, order, blur[first], blur.min(), blur.max(), np.abs(found - more).mean()))
            assert order > least and moving == bool(mover) and blur[first] <= np.sort(blur)[2]
        folder = os.path.join(d, 'something moves, raw')
        for i in (1, 2, 3):                                                   # raw and JPEG together, and Lightroom's notes
            open(os.path.join(folder, 'DSC%05d.JPG' % i), 'wb').write(b'x' * 100)
        open(os.path.join(folder, 'DSC00001.xmp'), 'wb').write(b'y')
        sums = lambda: {n: hashlib.sha1(open(os.path.join(folder, n), 'rb').read()).hexdigest() for n in sorted(os.listdir(folder))
                        if os.path.isfile(os.path.join(folder, n))}
        before = sums()
        made = [best.Copies(best.family(os.path.join(folder, 'DSC00001.dng'))).save(os.path.join(folder, 'stacked'), 'DSC00001_best', None, '')[0]
                for _ in range(2)]
        assert [os.path.basename(p) for p in made] == ['DSC00001_best', 'DSC00001_best_2']
        assert sorted(os.listdir(made[0])) == ['DSC00001.JPG', 'DSC00001.dng', 'DSC00001.xmp'] and sums() == before
        assert best.choose(np.array([0, .1, .2, .3, .4, 7, 7.1, 7.2]), 2) == [0, 4]
        assert best.choose(np.array([0, .1, .2, .3, 7.4, 7, 7.1, 7.2]), 2) == [0, 1]
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
