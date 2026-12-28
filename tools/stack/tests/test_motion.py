"""Motion: a made-up figure crosses a scene in which other things move too; the right answer is known."""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import color, exif, frames, motion
from stackphotos.talk import Talk

W, H = 1200, 800


def figure(cx, cy, turn, size, tex):
    """Cover, picture and shadow of a figure with arms and legs."""
    m = np.zeros((H, W), np.uint8)
    c, s = np.cos(turn), np.sin(turn)
    at = lambda x, y: (int((cx + (x * c - y * s) * size) * 16), int((cy + (x * s + y * c) * size) * 16))
    cv2.fillPoly(m, [np.int32([at(-.22, -.5), at(.22, -.5), at(.16, .1), at(-.16, .1)])], 255, cv2.LINE_AA, 4)
    for a, b, t in (((-.1, .1), (-.26, .8), .09), ((.1, .1), (.26, .8), .09), ((-.2, -.42), (-.62, -.2), .07), ((.2, -.42), (.6, -.62), .07)):
        cv2.line(m, at(*a), at(*b), 255, max(2, int(t * size)), cv2.LINE_AA, 4)
    cv2.circle(m, at(0, -.72), int(.17 * size * 16), 255, -1, cv2.LINE_AA, 4)
    pic = np.roll(tex, (int(cy) - H // 2, int(cx) - W // 2), (0, 1)) * np.array([1.5, .7, .5], np.float32)
    shade = np.zeros((H, W), np.float32)
    cv2.ellipse(shade, (int(cx + .2 * size), int(cy + .86 * size)), (int(.6 * size), int(.12 * size)), 0, 0, 360, .55, -1, cv2.LINE_AA)
    return m.astype(np.float32)[..., None] / 255, np.clip(pic, .004, .9), 1 - cv2.GaussianBlur(shade, (0, 0), .05 * size)[..., None]


def put(img, f):
    return img * f[2] * (1 - f[0]) + f[1] * f[0]


def one(d, name, n, hand, jpg, seed, way=850):
    rng = np.random.default_rng(seed)
    scene, tex = synth.scene(W, H, 30 + seed) * .8, synth.scene(W, H, 60 + seed)
    figs = [figure(180 + way * i / (n - 1), 420 - 200 * np.sin(np.pi * i / (n - 1)), .5 * np.sin(i), 120, tex) for i in range(n)]
    os.makedirs(os.path.join(d, name))
    shots = []
    block = lambda v, i: cv2.rectangle(v, (int(-160 + 2100 * i / n), 700), (int(-60 + 2100 * i / n), 750), (.3, .3, .5), -1)    # something else, faster
    for i in range(n):
        v = put(scene, figs[i])
        block(v, i)
        if hand and i != n // 2:
            t, r = rng.normal(size=2) * 4, rng.normal() * .002
            M = np.array([[np.cos(r), -np.sin(r), t[0]], [np.sin(r), np.cos(r), t[1]], [0, 0, 1]])
            v = cv2.warpPerspective(v, M, (W, H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT)
        k = 1 + .04 * rng.normal()                                                                     # the light wavers
        p = os.path.join(d, name, 'M%03d.%s' % (i, 'JPG' if jpg else 'dng'))
        if jpg:
            synth.write_jpg(p, color.develop(np.float32(v * k), synth.CAM, 'srgb', 8), synth.later(i / 5), 1 / 500)
        else:
            synth.write_dng(p, synth.sensor(v, k, 9000, 3, np.random.default_rng(i)), synth.later(i / 5), 1 / 500, iso=800)
        shots.append(exif.read(p))
    r = motion.motion(shots, Talk(True))
    ids = [shots.index(v) for v in r['shown']]
    truth = scene
    for i in ids:                                                                                      # the newest on top
        truth = put(truth, figs[i])
    block(truth, n // 2)
    if jpg:
        truth = color.untone(color.decode(color.develop(np.float32(truth), synth.CAM, 'srgb', 8) / 255.).astype(np.float32))
    single = frames.Photo(shots[n // 2]).ready(None, True, 1.0, True).rgb()
    truth = truth * float(np.median(single[..., 1]) / np.median(truth[..., 1]))
    near = np.zeros((H, W), np.uint8)
    for i in ids:
        near |= np.uint8(figs[i][0][..., 0] > .02) | np.uint8(figs[i][2][..., 0] < .97)
    near = cv2.dilate(near, np.ones((31, 31), np.uint8)) > 0
    inside = np.zeros((H, W), bool)
    inside[20:-20, 20:-20] = True
    f = lambda x: color.encode(np.clip(cv2.GaussianBlur(x, (0, 0), 1.2), 0, 1))                          # one-pixel stripes are not the point
    like = lambda a, m: float(-10 * np.log10(np.mean((f(a) - f(truth))[m & inside] ** 2)))
    a, b, c = like(r['image'], near), like(r['image'], ~near), like(single, ~near)
    plain = []                                                                                          # the simple methods
    for best in (np.maximum, np.minimum):
        v = None
        for i in ids:
            p = frames.Photo(shots[i]).ready(None, True, 1.0, True).rgb()
            p = p * float(np.median(truth[..., 1]) / np.median(p[..., 1]))
            v = p if v is None else best(v, p)
        plain.append(like(v, near))
    print('  %-22s %2d photos, shown in %d places (%s): %.1f dB at the figures (lighten %.1f, darken %.1f), %.1f elsewhere (one photo: %.1f)'
          % (name, n, len(ids), ' '.join(map(str, ids)), a, *plain, b, c))
    assert len(ids) >= 3 and a > 37 and b > c - 0.5
    return shots


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        shots = one(d, 'raw, tripod', 11, False, False, 1)
        one(d, 'raw, hand-held', 10, True, False, 3)
        one(d, 'jpeg, hand-held', 11, True, True, 2)
        one(d, 'raw, slow figure', 18, False, False, 5, 420)
        r = motion.motion(shots, Talk(True), count=3)
        assert len(r['shown']) == 3, [v.name for v in r['shown']]
        r = motion.motion(shots, Talk(True), everything=True)
        assert len(r['shown']) >= 3
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
