"""trails against a made-up night: stars turning round a pole, land, hot pixels, a passing car and a plane."""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import color, exif, frames, trails
from stackphotos.talk import Talk

W, H, N = 1200, 800, 20


def edge_of_the_window():
    """Stars that move as far as is looked for at all. How far that is depends on lens and interval and is no whole number."""
    p = np.random.default_rng(1).uniform(100, 5900, (300, 2)) * [1, .66]
    for reach in (8.0, 25.3, 25.5, 25.8, 40.99):
        r = trails.drift_of([(p, p + reach * .999)] * 2, (6000, 4000), reach)
        assert r and abs(r['speed'] - reach * .999 * 2 ** .5) < .1, (reach, r and r['speed'])


def hot_on_trails(s):
    """Some more hot pixels, exactly where stars pass. Returns their places and, to compare, other places on the same trails."""
    inside = lambda p: (p > 8).all(1) & (p[:, 0] < W - 8) & (p[:, 1] < .6 * H)
    a, b = [np.round(s.at((N * k + .3) * s.interval)).astype(int) for k in (.4, .6)]
    pick = np.nonzero(inside(a) & inside(b) & (s.flux > np.median(s.flux)))[0][:80]
    s.hot = np.concatenate([s.hot, a[pick][:, ::-1]])
    s.hot_v = np.concatenate([s.hot_v, np.random.default_rng(5).uniform(.05, .5, len(pick))])
    return a[pick], b[pick]


def main():
    edge_of_the_window()
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        s = synth.Night(W, H, N)
        on, beside = hot_on_trails(s)
        shots = []
        for i in range(N):
            p = os.path.join(d, 'DSC%05d.dng' % (i + 1))
            synth.write_dng(p, s.raw(i, 3000.0), synth.later(i * s.interval), 30.0, iso=2000, focal=85)
            shots.append(exif.read(p))
        plain = np.max([frames.Photo(q).ready(hot=False).rgb() for q in shots], 0)
        truth = s.truth(6)
        only = [s.frame(i, False) for i in range(N)]
        extra = np.abs(np.max([s.frame(i) for i in range(N)], 0) - np.max(only, 0)).max(2) > 1e-4                # car and plane
        ok = ~cv2.dilate(extra.astype(np.uint8), np.ones((9, 9))).astype(bool)
        f = lambda a: color.encode(np.clip(a, 0, 1))
        db = lambda a, m: float(-10 * np.log10(np.mean((f(a) - f(truth))[m] ** 2)))
        r = trails.trails(shots, Talk(True))
        a, b = db(plain, ok), db(r['image'], ok)
        sky = (s.ground[..., 0] == 0) & ok
        dark = sky & ((truth - s.sky * (1 + s.drift / 2)).max(2) < .002)
        level = lambda v: float(v[dark].mean() / truth[dark].mean())
        seen = (np.abs(s.at(0) - [W / 2, .35 * H]) < [W / 2, .35 * H]).all(1)                                   # not behind the land
        speed = float(np.median(np.hypot(*(s.at(s.interval) - s.at(0))[seen].T)))
        print('  %d photos: lighten %.1f dB, this tool %.1f dB; dark sky %.2f and %.2f times as bright as it should be; %d hot pixels removed'
              % (N, a, b, level(plain), level(r['image']), r['hot']))
        print('  %d stars followed, %.2f pixels per photo (true: %.2f); gaps closed: %s' % (r['drift']['stars'], r['drift']['speed'], speed, r['filled']))
        off = np.where(ok, np.abs(f(r['image']) - f(truth)).max(2), 0)
        spots = lambda at: np.percentile([off[y - 1:y + 2, x - 1:x + 2].max() for x, y in at], [50, 90])
        print('  %d hot pixels right on trails: error typically %.3f, up to %.3f for 9 in 10; elsewhere on these trails %.3f, %.3f' %
              ((len(on),) + tuple(spots(on)) + tuple(spots(beside))))
        assert len(on) >= 40 and (spots(on) < 1.4 * spots(beside) + .01).all()
        assert b > a + 12 and b > 43 and r['filled'] and abs(level(r['image']) - 1) < .08
        assert abs(r['drift']['speed'] / speed - 1) < .1 and r['hot'] >= 100
        r = trails.trails(shots, Talk(True), ground='average')
        land = s.ground[..., 0] == 1
        car = land & extra
        e = lambda a: float(np.abs(f(a) - f(truth)).max(2)[car].mean())
        right = float(((cv2.resize(r['sky'], (W, H), interpolation=cv2.INTER_LINEAR) > .5) == (s.ground[..., 0] < .5)).mean())
        print('  --ground average: sky and land told apart in %.1f %% of the picture; car lights: error %.3f before, %.3f after' % (100 * right, e(plain), e(r['image'])))
        assert right > .985 and e(r['image']) < .35 * e(plain)
        r = trails.trails(shots, Talk(True), comet=0)
        star = s.at((N - 1) * s.interval + 15) - s.at(15)
        q = [i for i in np.argsort(-s.flux) if all((v > 20).all() and v[0] < W - 20 and v[1] < .6 * H for v in (s.at(15)[i], s.at((N - 1) * s.interval + 15)[i]))
             and np.hypot(*star[i]) > 25][:12]
        near = lambda a, xy: float(a[int(xy[1]) - 2:int(xy[1]) + 3, int(xy[0]) - 2:int(xy[0]) + 3].max())
        first = np.median([near(r['image'], s.at(15)[i]) for i in q])
        last = np.median([near(r['image'], s.at((N - 1) * s.interval + 15)[i]) for i in q])
        print('  --comet: trails begin at %.3f and end at %.3f' % (first, last))
        assert last > 2 * first
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
