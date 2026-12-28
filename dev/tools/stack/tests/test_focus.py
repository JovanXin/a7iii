"""focus against made-up series: focus breathing, a little shake, noise; and the order of series that start in the middle."""
import os
import shutil
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import color, exif, focus, frames
from stackphotos.talk import Talk

W, H = 1200, 800


def series(d, n, strength, full):
    """Returns the photos and the movement of each (picture pixels to scene pixels)."""
    os.makedirs(d)
    rng = np.random.default_rng(3)
    layers = synth.depth_scene(W + 60, H + 40, 5)
    c = np.array([[1, 0, -(W + 59) / 2], [0, 1, -(H + 39) / 2], [0, 0, 1.0]])
    shots, ways = [], []
    for i in range(n):
        s = 1 + 0.04 * i / (n - 1)                           # the picture grows as the focus moves
        t = np.eye(3)
        t[:2, 2] = rng.normal(size=2) * 0.8
        m = np.linalg.inv(c) @ np.diag([s, s, 1.0]) @ t @ c @ np.array([[1, 0, 30], [0, 1, 20], [0, 0, 1.0]])
        v = np.clip(view(synth.depth_view(layers, i / (n - 1), strength), m), 0, 1)
        p = os.path.join(d, 'DSC%05d.dng' % (i + 1))
        synth.write_dng(p, synth.sensor(v, 1, full, 3, np.random.default_rng(i)), synth.later(3 * i), 1 / 60)
        shots.append(exif.read(p))
        ways.append(m)
    return shots, ways, layers


def view(a, m):
    return cv2.warpPerspective(a, m, (W, H), flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT_101)


def simple(pics):
    """The usual recipe: the photo with the strongest Laplacian at every pixel."""
    e = np.stack([cv2.GaussianBlur(np.abs(cv2.Laplacian(np.sqrt(np.maximum(v.mean(2), 0)), cv2.CV_32F)), (0, 0), 3) for v in pics])
    return np.take_along_axis(np.stack(pics), e.argmax(0)[None, ..., None], 0)[0]


def quality(d, n, strength, full):
    shots, ways, layers = series(os.path.join(d, 'q%d' % n), n, strength, full)
    r = focus.focus(shots, Talk(True))
    ref = ways[r['order'][r['ref']]]
    truth = np.clip(view(synth.depth_view(layers, 0, 0), ref), 0, 1)
    edge = view(synth.near_edges(layers, 14).astype(np.float32), ref) > .5
    f = lambda a: color.encode(np.clip(a, 0, 1))

    def db(a, m=None):
        e = ((f(a) - f(truth)) ** 2).mean(2)[24:-24, 24:-24]
        return float(-10 * np.log10(e.mean() if m is None else e[m[24:-24, 24:-24]].mean()))
    lined = [view_back(frames.Photo(s).ready().rgb(), w, ref) for s, w in zip(shots, ways)]
    a, b = simple(lined), r['image']
    print('  %d photos: simple method %.1f dB (at edges in depth %.1f), this tool %.1f dB (%.1f)' % (n, db(a), db(a, edge), db(b), db(b, edge)))
    return db(a), db(b), db(a, edge), db(b, edge)


def view_back(photo, m, ref):
    """A photo lined up with the known movement, so that only the choice of the sharp parts is compared."""
    return cv2.warpPerspective(photo, np.linalg.inv(m) @ ref, (W, H), flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP,
                               borderMode=cv2.BORDER_REFLECT_101)


def orders(d):
    """Shot Lab's three directions."""
    w, h = 600, 400
    layers = synth.depth_scene(w, h, 4)
    right = tried = 0
    for n in (5, 9, 16):
        mid = (n - 1) // 2
        for k, order in enumerate((list(range(n)), list(range(n))[::-1], [mid] + list(range(mid)) + list(range(mid + 1, n)))):
            for full in (20000.0, 3000.0):
                f = os.path.join(d, 'o%d_%d_%d' % (n, k, full))
                os.makedirs(f)
                shots = []
                for j, i in enumerate(order):
                    p = os.path.join(f, 'DSC%05d.dng' % (j + 1))
                    v = synth.depth_view(layers, i / (n - 1), 6.0)
                    synth.write_dng(p, synth.sensor(v, 1, full, 3, np.random.default_rng(100 * k + j)), synth.later(3 * j), 1 / 10)
                    shots.append(exif.read(p))
                got = [order[i] for i in focus.in_line(shots)]
                tried += 1
                right += got in (list(range(n)), list(range(n))[::-1])
    print('  order of the focus found: %d of %d series' % (right, tried))
    return right, tried


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        a, b, ae, be = quality(d, 8, 12.0, 60000.0)          # low ISO, coarse steps
        assert b > a and be > ae and b > 38
        a, b, ae, be = quality(d, 20, 16.0, 2500.0)          # high ISO, fine steps
        assert b > a + 2 and be > ae + 1.5
        right, tried = orders(d)
        assert right == tried
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
