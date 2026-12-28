"""Sony's own raw files, uncompressed and compressed, made from known numbers: are they read right, and is the result as good?"""
import os
import shutil
import tempfile

import numpy as np
import rawpy

import synth
import test_hdr
from stackphotos import exif, frames, hdr
from stackphotos.merge import average
from stackphotos.talk import Talk
from test_auto import shake

W, H = 1216, 800                                                                # the compressed format wants a multiple of 32


def photos(d, name, views, evs, full, compressed):
    shots = []
    for i, (v, ev) in enumerate(zip(views, evs)):
        p = os.path.join(d, '%s%05d.ARW' % (name, i))
        raw = np.minimum(synth.sensor(v, 2.0 ** ev, full, 3, np.random.default_rng(i)), synth.WHITE)
        synth.write_arw(p, raw, synth.later(i), 2.0 ** ev / 100, compressed, bias=ev)
        with rawpy.imread(p) as r:
            assert np.array_equal(r.raw_image_visible, synth.squeeze(raw)[1] if compressed else raw), 'the numbers come back changed'
        shots.append(exif.read(p))
    return shots


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        test_hdr.W = W
        synth.WHITE = 16383              # the camera writes its own limit (15360) into a block these files do not have
        rng, evs = np.random.default_rng(3), (0, -2, 2)
        views = lambda big, n: [synth.moved(big, shake(rng) if i else np.eye(3), W, H) for i in range(n)]
        still, room = views(synth.scene(2 * W, 2 * H, 5), 8), views(test_hdr.wide(2), 3)
        light = lambda s: frames.Photo(s).ready().rgb()
        got = []
        for compressed in (False, True):
            shots = photos(d, 'CLE%d' % compressed, still, [0] * 8, 1500, compressed)
            r = average(shots, Talk(True), ghosts=True)
            truth = still[r['ref']]
            a, b = synth.psnr(light(shots[r['ref']]), truth), synth.psnr(r['image'], truth)
            shots = photos(d, 'HDR%d' % compressed, room, evs, 30000, compressed)
            r = hdr.merge(shots, Talk(True))
            truth = room[r['ref']] * 2.0 ** evs[r['ref']]
            e, f = test_hdr.stops(light(shots[r['ref']]), truth), test_hdr.stops(r['image'], truth)
            print('  %-13s clean: one photo %.1f, 8 photos %.1f dB; hdr: one photo %.3f, 3 photos %.3f stops error'
                  % ('compressed' if compressed else 'uncompressed', a, b, e, f))
            assert b > a + 3 and f < 0.4 * e
            got.append((b, f))
        assert got[1][0] > got[0][0] - 0.5 and got[1][1] < got[0][1] + 0.02, 'compressed files give a worse result'
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
