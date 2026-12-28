"""Light painting and multiple exposure: made-up photos whose right answer is the brightest (sum, average ...) of the
noise-free photos."""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import color, double, exif, frames, light
from stackphotos.talk import Talk

W, H = 1200, 800


def files(folder, photos, full, hot=None, **kw):
    """hot: (rows, columns, sensor numbers) of hot pixels."""
    out = []
    for i, v in enumerate(photos):
        p = os.path.join(folder, 'p%02d.dng' % i)
        raw = synth.sensor(v, 1, full, 3, np.random.default_rng(170 + i))
        if hot:
            raw[hot[0], hot[1]] = np.minimum(raw[hot[0], hot[1]].astype(int) + hot[2], synth.WHITE)
        synth.write_dng(p, raw, synth.later(20 * i), 10, iso=1600, **kw)
        out.append(exif.read(p))
    return out


def lamps(n):
    """A dark place that stays the same, a lamp waved in every second photo, a torch spot in one."""
    base = synth.scene(W, H, 21) * 0.04
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rng = np.random.default_rng(3)
    out = []
    for i in range(n):
        v = base.copy()
        if i == 4:
            v += synth.scene(W, H, 21) * (0.5 * np.exp(-((xx - 900) ** 2 + (yy - 240) ** 2) / (2 * 80 ** 2)))[..., None]
        if i % 2:
            line = np.zeros((H, W), np.uint8)
            t, a, r = np.linspace(0, 1, 150), rng.uniform(0, 6), rng.uniform(80, 220)
            x, y = rng.uniform(.25, .75) * W, rng.uniform(.3, .7) * H
            cv2.polylines(line, [np.int32(np.stack([x + r * np.cos(a + 4 * t), y + r * np.sin(a + 4 * t) * .7], 1) * 16)], False, 255,
                          2 + i % 3, cv2.LINE_AA, 4)
            l = cv2.GaussianBlur(line.astype(np.float32) / 255, (0, 0), .8)
            c = np.array([(.9, .4, .1), (.15, .5, .95), (.3, .9, .3)][i // 2 % 3], np.float32) * (1.0 if i % 4 == 1 else .12)
            v += (l + .15 * cv2.GaussianBlur(l, (0, 0), 12))[..., None] * c
        out.append(np.minimum(v, 1).astype(np.float32))
    return out


def plain(shots):
    top = None
    for s in shots:
        v = frames.Photo(s).ready().rgb()
        top = v if top is None else np.maximum(top, v)
    return top


def painting(d):
    ph = lamps(12)
    truth, shots = np.max(ph, 0), files(d, ph, 3000)
    r = light.light(shots, Talk(True))
    got, simple = synth.psnr(r['image'], truth), synth.psnr(plain(shots), truth)
    never = (truth - np.min(ph, 0)).max(2) < 1e-5
    level = r['image'][never].mean() / truth[never].mean()
    print('  light painting: %.1f dB, plain lighten %.1f; places never lit: brightness %.1f %% off' % (got, simple, 100 * (level - 1)))
    assert got > 40 and got > simple + 7 and abs(level - 1) < 0.01 and 0.1 < r['lit'] < 0.3 and r['moved'] < 0.5
    ph = synth.painted(W, H, 8)                                                # nearly every place lit in some photo
    rng = np.random.default_rng(6)
    y, x, k = rng.integers(8, H - 8, 300), rng.integers(8, W - 8, 300), np.arange(300) < 200                  # 200 hot pixels, 100 good ones
    truth, shots = np.max(ph, 0), files(d, ph, 3000, (y[k], x[k], np.int32(rng.uniform(.04, .4, 200) * synth.WHITE)))
    r = light.light(shots, Talk(True))['image']
    got, simple = synth.psnr(r, truth), synth.psnr(plain(shots), truth)
    off = np.abs(synth.color.encode(np.clip(r, 0, 1)) - synth.color.encode(np.clip(truth, 0, 1))).max(2)
    off = np.array([off[j - 1:j + 2, i - 1:i + 2].max() for j, i in zip(y, x)])
    hot, good = [np.percentile(off[q], [50, 90]) for q in (k, ~k)]
    print('  hot pixels: error typically %.3f, up to %.3f for 9 in 10; other places %.3f, %.3f' % (*hot, *good))
    assert (hot < 1.4 * good + .01).all()
    print('  painted with a torch all over: %.1f dB, plain lighten %.1f' % (got, simple))
    assert got > 34.5 and got > simple - 0.7


def exposures(d):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    moon = np.clip((50 - np.hypot(xx - 850, yy - 210)) / 1.5 + .5, 0, 1)[..., None] * (.45 + .35 * synth.scene(W, H, 5)) + .004
    ph = [synth.scene(W, H, 41) * .8, moon.astype(np.float32), synth.scene(W, H, 43) * np.clip(1.3 - xx / W * 1.5, 0.01, 1)[..., None]]
    ph = [np.minimum(v, 1).astype(np.float32) for v in ph]
    shots, a = files(d, ph, 4000), np.stack(ph)
    one = synth.psnr(frames.Photo(shots[0]).ready().rgb(), ph[0])
    right = dict(lighten=a.max(0), darken=a.min(0), add=np.minimum(a.sum(0), 1), average=a.mean(0), screen=1 - np.prod(1 - a, 0))
    got = {m: synth.psnr(np.minimum(double.double(shots, Talk(True), m)['image'], 1), v) for m, v in right.items()}
    print('  multiple exposure: ' + ', '.join('%s %.1f' % kv for kv in got.items()) + ' dB; noise of one photo alone %.1f' % one)
    assert min(got.values()) > one - 1.0 and got['average'] > one + 3
    # one photo taken with the camera held the other way up
    v = np.ascontiguousarray(ph[0][::-1, ::-1])
    a, b = files(d, [ph[2]], 1e6, orientation=6), None
    p = os.path.join(d, 'turned.dng')
    synth.write_dng(p, synth.sensor(v, 1, 1e6, 0, np.random.default_rng(1)), synth.later(99), 10, orientation=8)
    b = double.double(a + [exif.read(p)], Talk(True), 'average')['image']
    err = synth.psnr(b, (ph[2] + ph[0]) / 2)
    print('  one photo held the other way up: %.1f dB' % err)
    assert err > 37


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        painting(d)
        exposures(d)
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
