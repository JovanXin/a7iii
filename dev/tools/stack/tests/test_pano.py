"""pano: a big known picture on a cylinder, photographed by a turning camera: overlapping, slightly tilted, differently exposed."""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import Problem, exif, pano
from stackphotos.finish import Finish
from stackphotos.talk import Talk

F = 1300.0                                                   # focal length in pixels


def view(world, yaw, pitch, roll, w, h):
    """What a camera sees that stands inside the cylinder the picture is painted on."""
    R = (cv2.Rodrigues(np.array([0, yaw, 0.0]))[0] @ cv2.Rodrigues(np.array([pitch, 0, 0.0]))[0]
         @ cv2.Rodrigues(np.array([0, 0, roll * 1.0]))[0])
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    q = np.stack([(x - (w - 1) / 2) / F, (y - (h - 1) / 2) / F, np.ones_like(x)], -1) @ R.T.astype(np.float32)
    u = np.arctan2(q[..., 0], q[..., 2]) * F + world.shape[1] / 2
    v = q[..., 1] / np.hypot(q[..., 0], q[..., 2]) * F + world.shape[0] / 2
    assert u.min() > 0 and u.max() < world.shape[1] - 1 and v.min() > 0 and v.max() < world.shape[0] - 1
    return cv2.remap(world, u.astype(np.float32), v.astype(np.float32), cv2.INTER_LANCZOS4)


def take(d, world, yaws, w, h, gains, raw=False, turned=False, blob=False):
    os.makedirs(d)
    rng = np.random.default_rng(7)
    shots = []
    for i, yaw in enumerate(yaws):
        scene = world
        if blob:                                             # someone walking through the overlaps
            scene = world.copy()
            cv2.circle(scene, (int(world.shape[1] / 2 - 420 + 240 * i), world.shape[0] // 2), 60, (.5, .05, .05), -1, cv2.LINE_AA)
        v = np.clip(view(scene, np.radians(yaw), *np.radians(rng.normal(size=2)), w, h) * gains[i], 0, 1)
        orientation = 1
        if turned:                                           # the up-and-down sweep: the world lies on its side
            v, orientation = np.ascontiguousarray(np.rot90(v, -1)), 1
        p = os.path.join(d, 'DSC%05d.%s' % (i + 1, 'dng' if raw else 'JPG'))
        if raw:
            synth.write_dng(p, synth.sensor(v, 1, 30000, 3, np.random.default_rng(i)), synth.later(4 * i), 1 / 100)
        else:
            synth.write_jpg(p, np.uint8(synth.color.encode(v) * 255 + 0.5), synth.later(4 * i), 1 / 100)
        shots.append(exif.read(p))
    return shots


def compare(picture, world_look):
    """Finds the picture in the world (a shift, a little turn and scale), returns PSNR after one brightness factor."""
    sift = cv2.SIFT_create(4000)
    grey = [cv2.cvtColor(v, cv2.COLOR_BGR2GRAY) for v in (picture, world_look)]
    (ka, da), (kb, db) = [sift.detectAndCompute(g, None) for g in grey]
    got = [m[0] for m in cv2.BFMatcher().knnMatch(da, db, 2) if m[0].distance < 0.7 * m[1].distance]
    M, keep = cv2.estimateAffinePartial2D(np.float32([ka[m.queryIdx].pt for m in got]), np.float32([kb[m.trainIdx].pt for m in got]),
                                          ransacReprojThreshold=2)
    size = (picture.shape[1], picture.shape[0])
    t = cv2.warpAffine(world_look, M, size, flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP)
    a, b = [(v.astype(np.float32) / 255) ** 2.2 for v in (picture, t)]
    b *= np.median(a[::7, ::7]) / np.median(b[::7, ::7])
    a, b = np.clip(a, 0, 1) ** (1 / 2.2), np.clip(b, 0, 1) ** (1 / 2.2)
    return synth.psnr(a, b), float(np.hypot(*M[:, 0])), np.abs(a - b).max(2)


def run(d, name, shots):
    r = pano.pano(shots, Talk(True), Finish)
    paths = r['out'].save(d, name, shots[0], 'test')
    return cv2.imread(paths[1]), r['said']


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        world = synth.scene(3200, 1400, 12, high=0.6)
        look = np.uint8(synth.color.encode(world) * 255 + 0.5)[..., ::-1]
        cases = (('sideways JPEG', dict(yaws=(-30, -10, 10, 30), gains=(1, .7, 1.35, 1)), 29),
                 ('right to left, raw', dict(yaws=(24, 0, -24), gains=(1, 1, .8), raw=True), 23),
                 ('with a walker', dict(yaws=(-24, -8, 8, 24), gains=(1, 1, 1, 1), blob=True), 24))
        for k, (name, kw, least) in enumerate(cases):
            shots = take(os.path.join(d, str(k)), world, w=800, h=1000, **kw)
            out, said = run(d, 'p%d' % k, shots)
            seen = look
            if kw.get('raw'):                                # the world through the same raw development
                seen = np.ascontiguousarray(synth.color.develop(world, synth.CAM, 'srgb', 8)[..., ::-1])
            got, scale, off = compare(out, seen)
            print('  %s: %d x %d, %.1f dB, scale %.3f, %.2f %% clearly off | %s'
                  % (name, out.shape[1], out.shape[0], got, scale, 100 * (off > 0.15).mean(), ' '.join(said)))
            assert got > least and abs(scale - 1) < 0.05 and out.shape[1] > 1600 and out.shape[0] > 850, name
            if k == 2:                                       # the walker shows whole or not at all, never twice
                there = cv2.morphologyEx((off > 0.25).astype(np.uint8), cv2.MORPH_OPEN, np.ones((15, 15), np.uint8))
                _, _, stats, _ = cv2.connectedComponentsWithStats(there)
                times = [v for v in stats[1:, cv2.CC_STAT_AREA] if v > 2000]
                print('  the walker shows %d time(s), %s pixels' % (len(times), times))
                assert len(times) <= 1
        shots = take(os.path.join(d, 'v'), np.ascontiguousarray(world), (-22, 0, 22), 800, 1000, (1, 1, 1), turned=True)
        out, said = run(d, 'pv', shots)
        got = compare(out, np.ascontiguousarray(np.rot90(look, -1)))
        print('  up and down: %d x %d, %.1f dB | %s' % (out.shape[1], out.shape[0], got[0], said[0]))
        assert got[0] > 27 and out.shape[0] > 1500 and 'up and down' in said[0]
        # small tiles: photos are let go of while the picture is being joined; it must come out as good
        keep, pano.TILE = pano.TILE, 256
        try:
            for k, name, least, seen in ((0, 'sideways', 29, look), ('v', 'up and down', 27, np.ascontiguousarray(np.rot90(look, -1)))):
                shots = [exif.read(os.path.join(d, str(k), v)) for v in sorted(os.listdir(os.path.join(d, str(k))))]
                got = compare(run(d, 'pt%s' % k, shots)[0], seen)[0]
                print('  small tiles, %s: %.1f dB' % (name, got))
                assert got > least
        finally:
            pano.TILE = keep
        other = take(os.path.join(d, 'x'), synth.scene(3200, 1400, 99), (0,), 800, 1000, (1,))
        try:
            run(d, 'px', take(os.path.join(d, 'y'), world, (-10, 10), 800, 1000, (1, 1)) + other)
            raise AssertionError('photos that do not overlap were joined')
        except Problem as e:
            print('  no overlap: %s' % e)
            assert 'do not overlap' in str(e)
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
