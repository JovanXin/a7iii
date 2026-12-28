"""vanish: a street whose empty background is known, with people and cars passing through it."""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import exif, frames, vanish
from stackphotos.finish import Finish
from stackphotos.talk import Talk

W, H = 1200, 800


def view(a, m):
    return cv2.warpPerspective(a, m, (W, H), flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT_101)


def street(d, n, raw=True, full=20000.0, shake=1.2):
    """n photos from a tripod that shook a little; returns the photos and the background and the passers-by as each photo sees them."""
    os.makedirs(d)
    rng = np.random.default_rng(5)
    base = synth.scene(W + 40, H + 40, 31)
    shots, moves, passing = [], [], []
    speed, y0 = rng.uniform(260, 420, 7), 80 + 105 * rng.permutation(7)
    colour = rng.uniform(0.02, 0.7, (7, 3))
    for i in range(n):
        v = base.copy()
        for k in range(7):                                      # each moves on by more than its own width
            x = int((140 * k + speed[k] * i) % (W + 200)) - 100
            y = int(y0[k])
            if k % 2:
                cv2.circle(v, (x, y), 45 + 5 * k, tuple(map(float, colour[k])), -1, cv2.LINE_AA)
            else:
                cv2.rectangle(v, (x - 80, y - 35), (x + 80, y + 35), tuple(map(float, colour[k])), -1)
        m = np.eye(3)
        m[:2, 2] = 20 + rng.normal(size=2) * shake
        p = os.path.join(d, 'DSC%05d.%s' % (i + 1, 'dng' if raw else 'JPG'))
        seen = np.clip(view(v, m), 0, 1)
        if raw:
            synth.write_dng(p, synth.sensor(seen, 1, full, 3, np.random.default_rng(40 + i)), synth.later(5 * i), 1 / 60)
        else:
            synth.write_jpg(p, np.uint8(synth.color.encode(seen) * 255 + 0.5), synth.later(5 * i), 1 / 60)
        shots.append(exif.read(p))
        moves.append(m)
        passing.append(view((np.abs(v - base).max(2) > 0.06).astype(np.float32), m) > 0.5)
    return shots, passing, [np.clip(view(base, m), 0, 1) for m in moves]


def measure(shots, truths):
    """PSNR against the background as the reference photo sees it (whichever it chose)."""
    got = {}
    keep = vanish.lined_up, vanish.pick_reference
    vanish.pick_reference = lambda s, talk: got.setdefault('ref', keep[1](s, talk))
    try:
        r = vanish.vanish(shots, Talk(True), 'auto', Finish)
    finally:
        vanish.pick_reference = keep[1]
    return r, got['ref']


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        for n, raw, shake, least in ((5, True, 1.2, 28), (9, True, 1.2, 28), (9, True, 0, 38), (9, False, 1.2, 32)):
            tag = '%d%d%d' % (n, raw, bool(shake))
            shots, passing, truths = street(os.path.join(d, tag), n, raw, shake=shake)
            r, ref = measure(shots, truths)
            paths = r['out'].save(d, 'v' + tag, shots[0], 'test')
            a = cv2.imread(paths[0], cv2.IMREAD_UNCHANGED)[..., ::-1].astype(np.float32) / 65535
            want = truths[ref]
            if raw:
                clean = os.path.join(d, 'truth%s.dng' % tag)        # the empty street through the same camera, no noise
                synth.write_dng(clean, synth.sensor(want, 1, 20000, 3), synth.later(0), 1 / 60)
                s = r_series(shots)
                t = Finish((W, H), s).whole(frames.Photo(exif.read(clean)).ready(s.wb).rgb()).p16.astype(np.float32) / 65535
            else:
                t = synth.color.encode(want)
            got = synth.psnr(a, t)
            off = np.abs(a - t).max(2)
            gone = (off < 0.12)[passing[ref]].mean()
            print('  %d %s photos, shake %g: %.1f dB from the empty street; where someone stood: %.1f %% as the street; '
                  '%.2f %% of places off' % (n, 'raw' if raw else 'JPEG', shake, got, 100 * gone, 100 * (off > 0.12).mean()))
            assert got > least and gone > 0.97 and (off > 0.12).mean() < 0.03 and r['used'] == n and not r['lost']
            assert 0.1 < r['changed'] < 0.9
        sections(shots, r)
    finally:
        shutil.rmtree(d)


def sections(shots, whole):
    """Made section by section (a small temporary file, the photos read again and again) it is the same to the last bit."""
    keep, vanish.TEMP = vanish.TEMP, 1
    try:
        r = vanish.vanish(shots, Talk(True), 'auto', Finish)
    finally:
        vanish.TEMP = keep
    assert np.array_equal(r['out'].p16, whole['out'].p16) and r['changed'] == whole['changed']
    print('  made in 4 sections: the same to the last bit')


def r_series(shots):
    s = vanish.Series(shots)
    s.set_reference(len(shots) // 2)
    return s


if __name__ == '__main__':
    main()
