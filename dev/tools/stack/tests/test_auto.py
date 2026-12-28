"""Does the automatic mode recognise made-up series for what they are, and keep apart what does not belong together?"""
import os
import shutil
import sys
import tempfile

import cv2
import numpy as np

import synth
from stackphotos import color, sets
from stackphotos.talk import Talk

W, H = 1200, 800


def shake(rng, shift=10.0, turn=0.2):
    a = np.deg2rad(rng.normal() * turn)
    c = np.array([[1, 0, -W / 2], [0, 1, -H / 2], [0, 0, 1.0]])
    r = np.array([[np.cos(a), -np.sin(a), rng.normal() * shift], [np.sin(a), np.cos(a), rng.normal() * shift], [0, 0, 1]])
    return np.linalg.inv(c) @ r @ c


class Card:
    """A folder that fills with photos the way a memory card does."""

    def __init__(self, folder, start=1):
        self.folder, self.n, self.t = folder, start, 0.0
        os.makedirs(folder, exist_ok=True)
        self.names = {}

    def shoot(self, group, light, ev=0.0, shutter=1 / 60, pause=1.0, jpg=False, full=20000.0, raw=None, **kw):
        name = 'DSC%05d' % self.n
        when = synth.later(int(self.t))
        rng = np.random.default_rng(self.n)
        if jpg:
            synth.write_jpg(os.path.join(self.folder, name + '.JPG'), color.develop(light * 2.0 ** ev, synth.CAM, 'srgb', 8), when,
                            shutter * 2.0 ** ev, **kw)
        else:
            synth.write_dng(os.path.join(self.folder, name + '.dng'),
                            raw if raw is not None else synth.sensor(light, 2.0 ** ev, full, 3, rng), when, shutter * 2.0 ** ev, **kw)
        self.names.setdefault(group, []).append(name)
        self.n = self.n + 1 if self.n < 9999 else 1
        self.t += shutter * 2.0 ** ev + pause


def fill(folder):
    rng = np.random.default_rng(1)
    big = [synth.scene(2 * W, 2 * H, k) for k in range(5)]
    c = Card(folder, 9985)                                                    # the counter jumps from 9999 to 1 on the way
    for k in range(3):                                                        # ordinary single photos
        c.shoot('single%d' % k, synth.moved(big[k], np.eye(3), W, H), pause=20)
    c.t += 100
    for ev in (0, -2, 2, -4, 4):                                              # Shot Lab's order, hand-held
        c.shoot('bracket 5', synth.moved(big[0] * 0.5, shake(rng), W, H), ev)
    c.t += 100
    for i in range(9):                                                        # three brackets in a row
        c.shoot('brackets 3', synth.moved(big[1], shake(rng), W, H), (0, -1, 1)[i % 3], pause=0.5)
    c.t += 100
    for i in range(8):
        c.shoot('hand', synth.moved(big[2], shake(rng), W, H), pause=0.3)
    c.t += 100
    layers = synth.depth_scene(W, H, 4)
    for i in range(12):
        c.shoot('focus', synth.depth_view(layers, i / 11, 14.0), pause=5, shutter=1 / 10)
    c.t += 100
    for i in range(15):                                                       # Shot Lab's HDR stack, "Both ways", one photo lost
        if i == 7:
            c.n += 1
        else:
            c.shoot('both', synth.depth_view(layers, (2, 0, 1, 3, 4)[i // 3] / 4, 14.0) * 0.5, (0, -2, 2)[i % 3], pause=1, shutter=1 / 10)
    c.t += 100
    for i in range(9):                                                        # three brackets, a photo of the second deleted
        if i == 4:
            c.n += 1
        else:
            c.shoot('gap', synth.moved(big[4] * 0.6, shake(rng), W, H), (0, -2, 2)[i % 3], pause=0.5)
    c.t += 100
    night = synth.Night(W, H, 12)
    for i in range(12):
        c.shoot('night', None, shutter=30, pause=2, raw=night.raw(i, 4000))
    c.t += 100
    for i in range(8):                                                        # a waterfall from a tripod: a third moves
        a = synth.moved(big[3], np.eye(3), W, H)
        a[:, 400:800] = np.roll(a[:, 400:800], i * 53, 0) * (1 + 0.3 * rng.random())
        c.shoot('still', a, pause=0.5, shutter=1 / 4)
    c.t += 100
    for i in range(2):
        c.shoot('pair', synth.moved(big[4], shake(rng), W, H), pause=1)
    return c


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        card = fill(d)
        paths, picked = sets.gather([d])
        shots = sets.read_all(paths, Talk(True))
        order = [n for g in card.names.values() for n in g]
        assert [s.stem for s in shots] == order, 'wrong order'
        assert not picked
        found = sets.sort_out(shots, Talk(True))
        for s in found:
            print('  %-6s %-5s %s' % (s.kind, 'sure' if s.sure else '', sets.title(s)))
        kinds = {}
        for s in found:
            group = {g for g, n in card.names.items() for v in s.shots if v.stem in n}
            assert len(group) == 1, 'photos of different series together: %s' % group
            kinds.setdefault(group.pop(), []).append((s.kind, s.mode, s.sure, len(s.shots)))
        want = {'bracket 5': [('bracket', 'hdr', True, 5)], 'brackets 3': [('bracket', 'hdr', True, 3)] * 3,
                'hand': [('same', 'clean', False, 8)], 'focus': [('focus', 'focus', True, 12)], 'both': [('both', 'hdrstack', True, 14)],
                'gap': [('bracket', 'hdr', True, 3), ('bracket', 'hdr', True, 2), ('bracket', 'hdr', True, 3)],
                'night': [('night', 'trails', True, 12)], 'still': [('same', 'nd', False, 8)], 'pair': [('few', '', False, 2)]}
        want.update({'single%d' % k: [('few', '', False, 1)] for k in range(3)})
        for g, w in want.items():
            assert kinds[g] == w, '%s: expected %s, got %s' % (g, w, kinds[g])
        print('  all %d series recognised' % len(want))
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
