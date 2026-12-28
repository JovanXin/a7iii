"""Runs the program the way a user does: every mode, ordinary mistakes, and nothing of the user's is ever changed."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image

import synth
from stackphotos import exif, sets
from stackphotos.output import upright
from test_auto import H, W, Card, shake

HERE = os.path.dirname(os.path.abspath(__file__))
MODES = {'hdr': 'bracket', 'focus': 'focus', 'nd': 'water', 'clean': 'hand', 'highres': 'hand', 'trails': 'night', 'light': 'night',
         'gnd': 'bracket', 'double': 'hand', 'hdrstack': 'stack', 'timelapse': 'night',
         'motion': 'ball', 'best': 'hand'}
MORE = {'gnd': ['--line', '40', '--angle', '-5', '--stops', '2', '--edge', 'soft'], 'double': ['--blend', 'average'],
        'timelapse': ['--fps', '24', '--size', 'hd']}
TURNED = {'bracket': 6, 'focus': 8, 'water': 3, 'hand': 8, 'night': 6, 'stack': 6, 'ball': 8}       # how the raw photos were held


def stack(*args, ok=True):
    """Runs stack.py; returns what it printed. ok=False: it must end with an error, in one plain sentence."""
    p = subprocess.run([sys.executable, os.path.join(HERE, '..', 'stack.py')] + list(args), capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    text = p.stdout + p.stderr
    assert 'Traceback' not in text and 'inside the program' not in text, text
    assert (p.returncode == 0) == ok, 'exit %d: %s' % (p.returncode, text)
    if not ok:
        assert len(p.stderr.strip().splitlines()) == 1, p.stderr
    return text


def prints(folder):
    return {n: (hashlib.sha1(open(os.path.join(folder, n), 'rb').read()).hexdigest(), os.stat(os.path.join(folder, n)).st_mtime_ns)
            for n in sorted(os.listdir(folder)) if os.path.isfile(os.path.join(folder, n))}


def series(folder, jpg=False):
    held = lambda g: {} if jpg else {'orientation': TURNED[g]}
    rng = np.random.default_rng(2)
    a, b, c = [synth.scene(2 * W, 2 * H, k) for k in (1, 2, 3)]
    card = Card(folder, 101)
    for ev in (0, -2, 2):
        card.shoot('bracket', synth.moved(a * 0.6, shake(rng), W, H), ev, jpg=jpg, **held('bracket'))
    card.t += 100
    layers = synth.depth_scene(W, H, 4)
    for i in range(5):
        card.shoot('focus', synth.depth_view(layers, i / 4, 10.0), pause=3, shutter=1 / 10, jpg=jpg, **held('focus'))
    card.t += 100
    for i in range(8):
        w = synth.moved(b, np.eye(3), W, H)
        w[:, 400:700] = np.roll(w[:, 400:700], i * 53, 0)
        card.shoot('water', w, pause=0.5, shutter=1 / 4, jpg=jpg, **held('water'))
    card.t += 100
    for i in range(8):
        card.shoot('hand', synth.moved(c, shake(rng), W, H), pause=0.3, jpg=jpg, **held('hand'))
    card.t += 100
    night = synth.Night(W, H, 10)
    for i in range(10):
        card.shoot('night', night.frame(i) * 4 if jpg else None, shutter=30, pause=2, raw=None if jpg else night.raw(i, 4000), jpg=jpg,
                   **held('night'))
    card.t += 100
    for i in range(12):
        card.shoot('stack', synth.depth_view(layers, i // 3 / 3, 10.0) * 0.6, (0, -2, 2)[i % 3], pause=2, shutter=1 / 10, jpg=jpg,
                   **held('stack'))
    card.t += 100
    for i in range(8):
        v = synth.moved(c, np.eye(3), W, H)
        cv2.circle(v, (80 + 145 * i, 300 + 6 * i * i), 50, (.6, .3, .1), -1, cv2.LINE_AA)
        card.shoot('ball', v, pause=0.2, shutter=1 / 500, jpg=jpg, **held('ball'))
    return card


def same_way_up(result, first):
    """Does the finished picture (grey) stand the way the camera was held?"""
    s = exif.read(first)
    small = lambda a: cv2.resize(a, (60, 60), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
    a, b = small(result), np.ascontiguousarray(upright(sets.preview(s, 300), s.orientation))
    right, wrong = [np.corrcoef(a, small(np.ascontiguousarray(np.rot90(b, k))))[0, 1] for k in (0, 2)]
    return right > 0.5 and right > wrong + 0.15


def check_file(path, first, size):
    s, f = exif.read(path), exif.read(first)
    assert s.taken == f.taken and s.camera == f.camera and s.lens == f.lens and abs(s.shutter - f.shutter) < 1e-3, path
    assert (s.width, s.height) == size, (path, s.width, s.height)
    if path.endswith('.jpg'):
        with Image.open(path) as im:
            a = np.asarray(im)
        assert same_way_up(a.mean(2), first), 'turned the wrong way: ' + path
        assert a.std() > 5 and a[:6].max() > 0 and a[-6:].max() > 0 and a[:, :6].max() > 0 and a[:, -6:].max() > 0, 'empty border'


def every_mode(d, jpg):
    card = series(d, jpg)
    ext = '.JPG' if jpg else '.dng'
    before = prints(d)
    for mode, group in MODES.items():
        n = card.names[group]
        turned = not jpg and TURNED[group] >= 5                                # taken upright: the result stands upright
        text = stack(mode, *MORE.get(mode, []), *[os.path.join(d, v + ext) for v in n])
        print('\n'.join('    ' + t for t in text.strip().splitlines() if not re.search(r': (photo|part) \d+ of', t)))
        if mode == 'timelapse':
            film = cv2.VideoCapture(os.path.join(d, 'stacked', n[0] + '_timelapse.mov'))
            got = [film.get(k) for k in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FRAME_COUNT, cv2.CAP_PROP_FPS)]
            assert got == [H if turned else W, W if turned else H, len(n), 24], got
            assert same_way_up(film.read()[1].mean(2), os.path.join(d, n[0] + ext))
            continue
        if mode == 'best':
            got = os.listdir(os.path.join(d, 'stacked', n[0] + '_best'))
            assert len(got) == 3 and all(prints(os.path.join(d, 'stacked', n[0] + '_best'))[v][0] == before[v][0] for v in got), got
            continue
        ends = ['.tif', '.jpg'] + (['_32bit.tif'] if mode in ('hdr', 'hdrstack') else [])
        assert mode != 'motion' or 'in 8 places' in text, text
        scale = 1.0
        if mode == 'highres':
            scale = float(re.search(r'The picture is ([\d.]+) times', text).group(1))
        size = (int(round(W * scale)) // 2 * 2, int(round(H * scale)) // 2 * 2)
        size = size[::-1] if turned else size
        for e in ends:
            check_file(os.path.join(d, 'stacked', n[0] + '_' + mode + e), os.path.join(d, n[0] + ext), size)
    assert prints(d) == before, 'a photo was changed'
    return card


def mistakes(d):
    p = os.path.join(d, 'DSC00101.dng')
    assert 'cannot find' in stack(os.path.join(d, 'nothing.ARW'), ok=False)
    assert 'Do you mean "trails"' in stack('trailz', d, ok=False)
    assert 'at least 2' in stack('hdr', p, ok=False)
    assert 'at least 4' in stack('highres', p + '..DSC00102', ok=False)
    assert 'same exposure' in stack('hdr', os.path.join(d, 'DSC00109.dng..DSC00112'), ok=False)
    assert 'clearly different exposures' in stack('clean', p + '..DSC00103', ok=False)
    note = os.path.join(d, 'note.txt')
    open(note, 'w').write('x' * 100)
    assert 'not a photo' in stack('nd', p, note, ok=False)
    broken = os.path.join(d, 'broken.dng')
    open(broken, 'wb').write(open(p, 'rb').read()[:300000])
    assert 'could not be read' in stack('nd', p, broken, ok=False)
    small = os.path.join(d, 'small.dng')
    synth.write_dng(small, synth.sensor(synth.scene(600, 400, 1)), synth.later(1), 1 / 60)
    assert 'another size' in stack('nd', p, small, ok=False)
    empty = os.path.join(d, 'empty')
    os.mkdir(empty)
    assert 'no photos' in stack(empty, ok=False)
    locked = os.path.join(d, 'locked')
    os.mkdir(locked, 0o500)
    assert 'cannot write' in stack('nd', os.path.join(d, 'DSC00109.dng..DSC00110'), '--out', os.path.join(locked, 'x'), ok=False)
    os.chmod(locked, 0o700)
    assert 'I do not know' in stack('nd', '--strong', p, ok=False)
    assert 'nothing that clearly moves' in stack('motion', os.path.join(d, 'DSC00117.dng..DSC00124'), ok=False)
    assert 'at least 10' in stack('timelapse', p + '..DSC00103', ok=False)
    assert 'focus positions apart' in stack('hdrstack', os.path.join(d, 'DSC00109.dng..DSC00114'), ok=False)
    assert '2 to 9 photos' in stack('double', p + '..DSC00112', ok=False)
    assert '2 to 9 photos' in stack('double', d, ok=False)
    assert 'lighten, darken' in stack('double', '--blend', 'mix', p, ok=False)
    assert 'belongs to "gnd"' in stack('hdr', '--line', '40', p, ok=False)
    assert 'from 0.5 to 5' in stack('gnd', '--stops', '9', p, ok=False)
    assert 'upright' in stack('double', p, os.path.join(d, 'DSC00109.dng'), ok=False)
    for f in (note, broken, small):
        os.unlink(f)
    print('  22 ordinary mistakes: one plain sentence each')


def raw_photos(d):
    raw = os.path.join(d, 'raw')
    card = every_mode(raw, False)
    first = prints(os.path.join(raw, 'stacked'))
    stack('nd', '--stops', '2', os.path.join(raw, 'DSC00109.dng..DSC00116'))
    again = prints(os.path.join(raw, 'stacked'))
    assert all(again[k] == v for k, v in first.items()) and 'DSC00109_nd_2.tif' in again, 'a result was replaced'
    mistakes(raw)
    text = stack(raw, '--out', os.path.join(d, 'auto'))                        # nobody to ask: clear ones only
    made = sorted(os.listdir(os.path.join(d, 'auto')))
    print('  auto made: ' + ', '.join(made))
    assert [n for n in made if n.endswith('.jpg')] == ['DSC00101_hdr.jpg', 'DSC00104_focus.jpg', 'DSC00125_trails.jpg',
                                                         'DSC00135_hdrstack.jpg'], text
    assert 'clean ' in text and len(card.names) == 7


def main(which=('raw', 'jpg')):
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        if 'raw' in which:
            raw_photos(d)
        if 'jpg' in which:
            every_mode(os.path.join(d, 'jpg'), True)
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main(sys.argv[1:] or ('raw', 'jpg'))
