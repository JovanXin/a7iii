"""The graduated filter: does it find the horizon, and does it do what filter glass does to the light?"""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import Problem, color, exif, frames, gnd
from stackphotos.talk import Talk

W, H = 1200, 800


def horizons(n=60):
    rng = np.random.default_rng(1)
    wrong, off = 0, []
    for k in range(n):
        h, w = (107, 160) if k % 3 else (160, 107)
        side, line, angle = rng.choice(['top', 'top', 'top', 'bottom', 'left', 'right']), rng.uniform(.25, .75), rng.uniform(-14, 14)
        more = rng.uniform(1.2, 4)
        d = gnd.distance((w, h), 1, side, line, angle)
        yy, xx = np.mgrid[0:h, 0:w]
        t = d[0] * xx + d[1] * yy + d[2]
        l = np.log2(np.maximum(cv2.resize(synth.scene(w * 4, h * 4, 100 + k), (w, h), interpolation=cv2.INTER_AREA).mean(2), .02))
        ridge = 0.02 * np.sin(xx / 9 + k) + 0.012 * np.sin(xx / 3.1)
        sky = 1 / (1 + np.exp(-(t + ridge) / 0.004))
        got = gnd.find_line(((0.35 * l - 3) * (1 - sky) + (-3 + more + 0.12 * l + .5 * t) * sky).astype(np.float32))
        wrong += not (got[0] == side and abs(got[1] - line) < .05 and abs(got[2] - angle) < 5)
        off.append(abs(got[1] - line))
    print('  %d of %d horizons found, typically %.1f %% of the picture height off' % (n - wrong, n, 100 * np.median(off)))
    assert wrong <= 1


def view(orientation):
    """Bright sky over land with a wavy border, 1 = clipping at the normal exposure, as the sensor sees it."""
    d = gnd.distance((W, H), orientation, 'top', .42, 3.0)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    t = d[0] * xx + d[1] * yy + d[2]
    along = xx if orientation == 1 else yy
    sky = np.clip((t + .012 * np.sin(along / 70) + .008 * np.sin(along / 23)) / .002 + .5, 0, 1)[..., None]
    clouds = cv2.GaussianBlur(synth.scene(W, H, 77), (0, 0), 14)
    air = (np.array([.55, .75, 1.05], np.float32) * (.5 + .5 * np.clip(t, 0, 1)[..., None]) + clouds * .6) * 2.2
    return (synth.scene(W, H, 31) * .55 * (1 - sky) + air * sky).astype(np.float32), t


class Keep:
    def __init__(self):
        self.a = np.empty((H, W, 3), np.float32)

    def put(self, y, rows, **kw):
        self.a[y:y + len(rows)] = rows


def picture(d, evs, orientation, edge):
    s, t = view(orientation)
    shots = []
    for i, e in enumerate(evs):
        p = os.path.join(d, 'g%02d.dng' % i)
        synth.write_dng(p, synth.sensor(s, 2.0 ** e, 9000, 3, np.random.default_rng(270 + i)), synth.later(i), 0.01 * 2.0 ** e,
                        orientation=orientation)
        shots.append(exif.read(p))
    r = gnd.merge(shots, Talk(True))
    side, line, angle, stops, found = gnd.settle(r)
    assert found and side == 'top' and abs(line - .42) < .03 and abs(angle - 3) < 2.5, (side, line, angle)
    out = Keep()
    gnd.finish(r, out, 'top', .42, 3.0, 3.0, edge)
    k = np.clip(t / gnd.EDGE[edge] + .5, 0, 1)
    k = (k * k * (3 - 2 * k))[..., None]
    truth = np.minimum(s * 2.0 ** (-3 * k), 1)
    look = lambda a: color.encode(color.tone(np.clip(a, 0, 1)))
    db = lambda a: 10 * np.log10(1 / np.mean((look(a) - look(truth)) ** 2))
    at = int(np.argsort(evs)[len(evs) // 2])
    one = frames.Photo(shots[at]).ready().rgb() * 2.0 ** (-3 * k)
    lum = lambda a: np.maximum(a.mean(2), 1e-6)
    off = np.log2(lum(out.a) / lum(truth))[(s.max(2) < 3) & (s.min(2) > .02)]
    print('  photos at %s, %s edge%s: %.1f dB, darkening one photo %.1f; typically %.3f stops off the filter\'s own curve'
          % ('/'.join('%+g' % e for e in evs), edge, ', upright' if orientation != 1 else '', db(out.a), db(one), abs(np.median(off))))
    assert db(out.a) > 34 and db(out.a) > db(one) + 9 and abs(np.median(off)) < 0.01


def main():
    horizons()
    try:
        gnd.settle(dict(series=type('S', (), dict(cam=None)), image=np.full((80, 120, 3), .2, np.float32), base=1.0, turn=1))
        raise AssertionError('found a line in a plain grey picture')
    except Problem as e:
        assert '--line' in str(e)
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        picture(d, (0, -2, 2), 1, 'medium')
        picture(d, (0, -3), 6, 'hard')
        picture(d, (0, 0, 0, 0, -2), 8, 'soft')
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
