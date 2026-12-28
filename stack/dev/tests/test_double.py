"""double: all five blends of three photos against the exact answer."""
import os
import shutil
import tempfile

import numpy as np

import synth
from stackphotos import double, exif, frames
from stackphotos.talk import Talk

W, H = 1200, 800


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        moon = np.clip((50 - np.hypot(xx - 840, yy - 210)) / 1.5 + .5, 0, 1)[..., None] * (.45 + .35 * synth.scene(W, H, 5))
        pics = [synth.scene(W, H, 41) * .8, np.minimum(moon + .004, 1), synth.scene(W, H, 43) * np.clip(1.3 - xx / W * 1.5, .01, 1)[..., None]]
        s, shots = np.stack(pics).astype(np.float32), []
        for i, v in enumerate(s):
            p = os.path.join(d, 'DSC%05d.dng' % (i + 1))
            synth.write_dng(p, synth.sensor(v, 1, 4000, 3, np.random.default_rng(370 + i)), synth.later(60 * i), .01)
            shots.append(exif.read(p))
        truth = dict(lighten=s.max(0), darken=s.min(0), add=np.minimum(s.sum(0), 1), average=s.mean(0), screen=1 - np.prod(1 - s, 0))
        one = synth.psnr(frames.Photo(shots[0]).ready().rgb(), s[0])
        text = []
        for name, right in truth.items():
            got = synth.psnr(np.minimum(double.double(shots, Talk(True), name)['image'], 1), right)
            text.append('%s %.1f' % (name, got))
            assert got > one - 1.5, name
        print('  one photo has %.1f dB; blends: %s' % (one, ', '.join(text)))
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
