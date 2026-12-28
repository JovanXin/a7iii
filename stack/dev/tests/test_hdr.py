"""hdr and hdrstack against made-up scenes of wide range: error in stops, moving things, a stack with lost photos."""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import color, exif, focus, frames, hdr, hdrstack
from stackphotos.talk import Talk
from test_auto import shake

W, H = 1200, 800


def wide(over=1):
    """A room with a bright window."""
    w, h = W * over, H * over
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) / h
    win = np.zeros((h, w), np.float32)
    cv2.rectangle(win, (int(.85 * h), int(.15 * h)), (int(1.25 * h), int(.65 * h)), 1.0, -1)
    light = 0.10 + 6.0 * cv2.GaussianBlur(win, (0, 0), 1.0) + 0.25 * np.exp(-((xx - 1.05) ** 2 + (yy - .5) ** 2) / (2 * .25 ** 2))
    light *= 1 - 0.7 * np.exp(-((xx - .2) ** 2 + (yy - .75) ** 2) / (2 * .2 ** 2))
    return (synth.scene(w, h, 5) * light[..., None]).astype(np.float32)


def stops(a, truth, floor=1e-4, cut=20):
    d = np.log2(np.maximum(a, floor) / np.maximum(truth, floor))[cut:-cut, cut:-cut]
    return float(np.sqrt(np.mean(np.clip(d, -2, 2) ** 2)))


def bracket(d, evs, jpg):
    """Hand-held, with two things that move. Returns the photos and what each of them saw."""
    os.makedirs(d)
    rng, big = np.random.default_rng(3), wide(2)
    shots, seen = [], []
    for i, ev in enumerate(evs):
        b = big.copy()
        cv2.circle(b, (int(700 + i * 130), 1200), 75, (.10, .05, .03), -1, cv2.LINE_AA)
        cv2.circle(b, (int(1440 + i * 145), 480), 65, (1.2, 1.0, .5), -1, cv2.LINE_AA)
        v = synth.moved(b, shake(rng, 8, .2) if i else np.eye(3), W, H)
        p = os.path.join(d, 'DSC%05d.%s' % (i + 1, 'JPG' if jpg else 'dng'))
        if jpg:
            synth.write_jpg(p, color.develop(v * 2.0 ** ev, synth.CAM, 'srgb', 8), synth.later(i), 2.0 ** ev / 60, bias=ev)
        else:
            synth.write_dng(p, synth.sensor(v, 2.0 ** ev, 30000, 3, np.random.default_rng(50 + i)), synth.later(i), 2.0 ** ev / 60, bias=ev)
        shots.append(exif.read(p))
        seen.append(v)
    return shots, seen


def merged(d, name, evs):
    shots, seen = bracket(os.path.join(d, name), evs, False)
    r = hdr.merge(shots, Talk(True))
    k = 2.0 ** evs[r['ref']]
    truth = seen[r['ref']] * k
    one, all_ = stops(frames.Photo(shots[r['ref']]).ready().rgb(), truth), stops(r['image'], truth)
    m = np.zeros((H, W), np.uint8)                           # where the moving things were in the other photos
    for i in range(len(evs)):
        for x, y, q in ((350 + i * 65, 600, 38), (720 + i * 72, 240, 33)):
            cv2.circle(m, (x, y), q + 25, 1, -1)
    e = np.abs(np.log2(np.maximum(r['image'], 1e-3) / np.maximum(truth, 1e-3))).mean(2)
    ghosts = float(np.median(e[m > 0]))
    print('  hdr %-13s one photo %.3f stops error, merged %.3f; where things moved %.3f' % ('/'.join('%+g' % e for e in evs), one, all_, ghosts))
    return one, all_, ghosts


def stack(d, lost):
    """7 focus positions in Shot Lab's order "Both ways", -2/0/+2 at each."""
    os.makedirs(d)
    layers = synth.depth_scene(W, H, 4)
    xx = np.mgrid[0:H, 0:W][1].astype(np.float32)
    light = (2.0 ** (-3.5 + 6 / (1 + np.exp(-(xx - W * .55) / 70))))[..., None]
    shots, k = [], 0
    for i in (3, 0, 1, 2, 4, 5, 6):
        v = synth.depth_view(layers, i / 6, 10.0) * light
        for ev in (0, -2, 2):
            k += 1
            if k not in lost:
                p = os.path.join(d, 'DSC%05d.dng' % k)
                synth.write_dng(p, synth.sensor(v, 2.0 ** ev, 12000, 3, np.random.default_rng(900 + k)), synth.later(k), .02 * 2.0 ** ev, bias=ev)
                shots.append(exif.read(p))
    truth = synth.depth_view(layers, 0, 0) * light
    r = hdrstack.merge(shots, Talk(True))
    e = lambda a: stops(a + .004, truth + .004)
    normal = focus.focus([s for s in shots if abs(np.log2(s.exposure / shots[0].exposure)) < .1], Talk(True))
    out = e(normal['image']), e(r['image'])
    print('  hdrstack 7 positions, %d photos lost: focus stack of the normal photos %.3f stops error, all together %.3f; order %s'
          % ((len(lost),) + out + (r['order'],)))
    assert list(r['order']) == [1, 2, 3, 0, 4, 5, 6] and r['short'] == len({(k - 1) // 3 for k in lost})
    return out


def beside_the_window(slope):
    """An evenly lit wall, once with a bright window and once without: how many stops does the finished picture darken the
    wall beside the window, at 1 and 5 percent of the picture's width from it?"""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32) / H
    ramp = lambda v: np.clip(v * slope, 0, 1)
    wall = synth.scene(W, H, 5) @ np.float32([.25, .6, .15]) * .12
    window = wall * (1 + 40 * ramp(xx - .6) * ramp(1.1 - xx) * ramp(.7 - yy))
    dark = np.log2(hdr.local_exposure(wall, (-4, 4)) / hdr.local_exposure(window, (-4, 4)))
    row, edge = np.median(dark[120:440], 0), int(.6 * H)
    return [float(row[edge - k - 6:edge - k + 6].mean()) for k in (W // 100, W // 20)]


def border(d):
    """A bright sky up to the edge, and a hand that moved: the darker photos do not reach the edge everywhere. How far off
    is the sky in the outermost 24 pixels?"""
    os.makedirs(d)
    big = synth.scene(2 * W, 2 * H, 7) * np.where(np.arange(2 * H) < H, 5.0, .25).astype(np.float32)[:, None, None]
    shots, truth = [], synth.moved(big, np.eye(3), W, H)
    for i, (ev, x, y) in enumerate(((0, 0, 0), (-2, 9, 22), (2, -14, -8))):
        v = synth.moved(big, np.array([[1, 0, x], [0, 1, y], [0, 0, 1.]]), W, H)
        p = os.path.join(d, 'DSC%05d.dng' % (i + 1))
        synth.write_dng(p, synth.sensor(v, 2.0 ** ev, 30000, 3, np.random.default_rng(i)), synth.later(i), 2.0 ** ev / 60, bias=ev)
        shots.append(exif.read(p))
    r = hdr.merge(shots, Talk(True))
    far = lambda a: np.log2(np.maximum(cv2.blur(a, (25, 9)), 1e-3) / np.maximum(cv2.blur(truth, (25, 9)), 1e-3))[:24]
    one = np.minimum(truth, 1)
    white = (truth[:24].max(2) > 1.2) & (truth[:24].max(2) < 3.8)
    return float(np.abs(far(one)[white]).mean()), float(np.abs(far(r['image'])[white]).mean())


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        soft, hard = beside_the_window(8), beside_the_window(400)
        print('  a bright window darkens the wall beside it by %.2f stops (%.2f farther away), with a hard edge %.2f (%.2f)' % (*soft, *hard))
        assert soft[0] < .25 and hard[0] < .3 and max(soft[1], hard[1]) < .1
        a, b = border(os.path.join(d, 'edge'))
        print('  blown sky at the edge that no darker photo shows: %.2f stops too dark in the one photo, %.2f off in the result' % (a, b))
        assert b < .35 and b < a / 2
        for evs, most in (((0, -2, 2), .20), ((0, -2, 2, -4, 4), .22)):
            one, all_, ghosts = merged(d, 'b%d' % len(evs), evs)
            assert all_ < most and all_ < one / 3 and ghosts < 0.1
        shots, seen = bracket(os.path.join(d, 'jpg'), (0, -2, 2), True)
        r = hdr.merge(shots, Talk(True))
        lost = lambda a: float((a[::4, ::4].min(2) > .985).mean())
        one = frames.Photo(shots[0]).ready().rgb()
        print('  hdr from JPEG: %.1f %% of the picture was white in the middle photo, %.1f %% after' % (100 * lost(one), 100 * lost(r['image'] / r['image'].max())))
        assert lost(r['image'] / r['image'].max()) < 0.3 * lost(one)
        a, b = stack(os.path.join(d, 's0'), ())
        assert b < .10 and b < a / 2
        a, b = stack(os.path.join(d, 's1'), (5, 12))
        assert b < .15 and b < a / 1.5
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
