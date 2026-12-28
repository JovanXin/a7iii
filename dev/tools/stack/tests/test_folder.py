"""What users really do: RAW and JPEG mixed, photos missing, two bursts in one folder, odd folder names, a write-protected
card, a disk without hard links, a full disk."""
import os
import shutil
import subprocess
import sys
import tempfile
from collections import namedtuple

import cv2
import numpy as np

import synth
from stackphotos import Problem, cli, jobs, output
from stackphotos.talk import Talk
from test_auto import H, W, Card, shake
from test_cli import HERE, prints


def run(home, *args):
    """The program with another home folder; returns exit code and text."""
    p = subprocess.run([sys.executable, os.path.join(HERE, '..', 'stack.py')] + list(args), capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, env=dict(os.environ, HOME=home))
    text = p.stdout + p.stderr
    assert 'Traceback' not in text and 'inside the program' not in text, text
    return p.returncode, text


def fill(d):
    """RAW + JPEG pairs with single files missing, an interval series and a focus series with a gap, two bursts in a row."""
    c, rng = Card(d), np.random.default_rng(1)
    big = [synth.scene(2 * W, 2 * H, k) for k in range(3)]

    def pair(group, v, ev=0, **kw):
        t = c.t
        c.shoot(group, v, ev, **kw)
        c.n, c.t = c.n - 1, t
        c.shoot(group, v, ev, jpg=True, **{k: v for k, v in kw.items() if k != 'orientation'})
        c.names[group].pop()
    for i in range(8):
        pair('pairs', synth.moved(big[0], shake(rng), W, H), pause=.3, orientation=6)
    c.t += 100
    for ev in (0, -2, 2):
        pair('bracket', synth.moved(big[1] * .5, shake(rng), W, H), ev, pause=.3)
    c.t += 100
    v = synth.moved(big[2], np.eye(3), W, H)
    for i in range(24):
        if i == 11:
            c.n, c.t = c.n + 1, c.t + 5
        else:
            c.shoot('lapse', v * (1 + .05 * rng.normal()), jpg=True, pause=5 - 1 / 60)
    c.t += 100
    layers = synth.depth_scene(W, H, 4)
    for i in range(9):
        if i == 4:
            c.n, c.t = c.n + 1, c.t + 3
        else:
            c.shoot('focus', synth.depth_view(layers, i / 8, 14.0), pause=3, shutter=.1)
    c.t += 100
    for b in range(2):                                       # two bursts, ten seconds apart; the camera follows fast
        for i in range(10):
            c.shoot('burst %d' % (b + 1), synth.moved(big[b], np.float64([[1, 0, 60 * i + 300 * (i > 5)], [0, 1, 0], [0, 0, 1]]), W, H), jpg=True,
                    pause=.1, shutter=1 / 500)
        c.t += 10
    os.unlink(os.path.join(d, 'DSC00004.dng'))
    os.unlink(os.path.join(d, 'DSC00006.JPG'))
    return c


def main():
    top = tempfile.mkdtemp(prefix='stack-test-')
    d, home = os.path.join(top, "Fotos März ü & Co's (1)"), os.path.join(top, 'home')
    os.makedirs(home)
    try:
        c = fill(d)
        before = prints(d)
        text = run(home, d, '--show')[1]
        text = '\n'.join(t for t in text.splitlines() if ': photo ' not in t and 'photos: photo' not in t and t.strip())
        for want in ('Left out, because only the JPEG is there and the photos around are RAW: DSC00004',
                     'DSC00001 to DSC00008 (7 photos): burst, same exposure (1/60 s), hand-held',
                     'DSC00009 to DSC00011 (3 photos): bracket, 0 / -2 / +2 stops',
                     'DSC00012 to DSC00035 (23 photos): same exposure (1/60 s), the camera stood still, one photo every 5 s, 1 missing',
                     'DSC00036 to DSC00044 (8 photos): focus series', 'DSC00045 to DSC00054 (10 photos): burst',
                     'DSC00055 to DSC00064 (10 photos): burst'):
            assert want in text, '%s\nis missing in\n%s' % (want, text)
        print('  mixed folder: all 6 series found, with the gaps in them')
        code, text = run(home, 'clean', os.path.join(d, 'DSC00001.dng..DSC00008'))
        assert code == 0 and '7 photos' in text and os.path.exists(os.path.join(d, 'stacked', 'DSC00001_clean.tif')), text
        os.chmod(d, 0o500)
        os.chmod(os.path.join(d, 'stacked'), 0o500)
        code, text = run(home, 'nd', os.path.join(d, 'DSC00012.JPG..DSC00015'))
        assert code == 0 and 'I cannot write beside your photos' in text, text
        assert os.path.exists(os.path.join(home, 'Pictures', 'stacked', 'DSC00012_nd.tif')), text
        os.chmod(d, 0o700)
        os.chmod(os.path.join(d, 'stacked'), 0o700)
        print('  write-protected folder: results in Pictures/stacked')

        def refuse(*a):
            raise OSError(45, 'Operation not supported')
        link, usage = os.link, shutil.disk_usage
        try:
            os.link = refuse
            for _ in range(2):
                assert cli.work(['nd', os.path.join(d, 'DSC00012.JPG..DSC00015')], Talk(True)) == 0
            a = os.path.join(top, 'a')
            open(a, 'w').write('new')
            open(a + 'b', 'w').write('old')
            try:
                output._put(a, a + 'b')
                assert False, 'a file was replaced'
            except FileExistsError:
                assert open(a + 'b').read() == 'old'
        finally:
            os.link = link
        assert {'DSC00012_nd.tif', 'DSC00012_nd_2.tif', 'DSC00012_nd_2.jpg'} <= set(os.listdir(os.path.join(d, 'stacked')))
        print('  disk without hard links (memory card, exFAT): saved, nothing replaced')
        try:
            shutil.disk_usage = lambda p: namedtuple('usage', 'total used free')(10 ** 12, 10 ** 12 - 10 ** 8, 10 ** 8)
            for mode in jobs.MODES:
                try:
                    cli.work([mode, os.path.join(d, 'DSC00012.JPG..DSC00025')] if mode != 'double' else
                             [mode, os.path.join(d, 'DSC00012.JPG..DSC00015')], Talk(True))
                    assert False, 'no warning'
                except Problem as e:
                    assert 'The disk is too full' in str(e), e
        finally:
            shutil.disk_usage = usage
        print('  full disk: every mode says so before it starts')
        assert prints(d) == before, 'a photo was changed'
        assert len(c.names) == 6
    finally:
        shutil.rmtree(top)


if __name__ == '__main__':
    main()
