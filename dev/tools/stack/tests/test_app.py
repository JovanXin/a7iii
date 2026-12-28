"""--app: only JSON lines, exactly one "done" or "error" at the end, nothing half-written left; depth.png of a focus series."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import cv2
import numpy as np

import synth
import test_cli
from test_vanish import street

HERE = os.path.dirname(os.path.abspath(__file__))
STACK = os.path.join(HERE, '..', 'stack.py')
W, H = 900, 600


def check(out, code):
    lines = [json.loads(t) for t in out.decode().splitlines()]                # anything else fails here
    ends = [v for v in lines if 'done' in v or 'error' in v]
    assert len(ends) == 1 and ends[0] is lines[-1], lines
    parts = [v['part'] for v in lines[:-1]]
    assert all(set(v) == {'text', 'part'} and (p == -1 or 0 <= p <= 1) for v, p in zip(lines, parts)), lines
    known = [p for p in parts if p != -1]
    assert known == sorted(known), 'part went backwards: %s' % known
    assert code == (0 if 'done' in lines[-1] else 1), (code, lines[-1])
    return lines[-1]


def app(*args, env=None):
    p = subprocess.run([sys.executable, STACK] + list(args) + ['--app'], capture_output=True, stdin=subprocess.DEVNULL, env=env)
    assert not p.stderr, p.stderr
    return check(p.stdout, p.returncode)


def focus_set(d, n=8, orientation=1):
    """Three sharp zones at known places: bands of the picture, each sharp in one photo."""
    os.makedirs(d)
    scene = synth.scene(W, H, 8)
    want = np.zeros((H, W), int)
    zones = (1, 4, 6)
    want[:, W // 3:], want[:, 2 * W // 3:] = 1, 2
    want = np.array(zones)[want]
    for i in range(n):
        v = np.empty_like(scene)
        for z, x in zip(zones, (0, W // 3, 2 * W // 3)):
            r = 1.6 * abs(i - z)
            soft = cv2.GaussianBlur(scene, (0, 0), r) if r else scene
            v[:, x:x + W // 3] = soft[:, x:x + W // 3]
        synth.write_dng(os.path.join(d, 'DSC%05d.dng' % (i + 1)), synth.sensor(v, 1, 20000, 3, np.random.default_rng(i)),
                        synth.later(3 * i), 1 / 60, orientation=orientation)
    return [os.path.join(d, 'DSC%05d.dng' % (i + 1)) for i in range(n)], want


def depth(d):
    for turn, first in ((1, 0), (6, 0), (1, 2)):
        files, want = focus_set(os.path.join(d, 'f%d%d' % (turn, first)), orientation=turn)
        out = os.path.join(d, 'out%d%d' % (turn, first))
        given = files[first:7] if first else files[::-1]                       # any order; or only some of the set
        r = app('focus', *given, '--out', out)
        assert os.path.dirname(r['depth']) == out and os.path.dirname(r['show']) == out and r['show'].endswith('.jpg'), r
        a = cv2.imread(r['depth'], cv2.IMREAD_UNCHANGED)
        full = cv2.imread(r['show'])
        assert a.dtype == np.uint8 and a.ndim == 2 and max(a.shape) == 480, a.shape
        assert abs(a.shape[0] / a.shape[1] - full.shape[0] / full.shape[1]) < 0.01
        if turn == 6:
            a = np.rot90(a, 1)
        w = cv2.resize(np.clip(want - first, 0, len(given) - 1).astype(np.uint8), (a.shape[1], a.shape[0]), interpolation=cv2.INTER_NEAREST)
        sure = a != 255
        sure[:, [a.shape[1] // 3 + k for k in range(-12, 13)] + [2 * a.shape[1] // 3 + k for k in range(-12, 13)]] = False
        good = (a.astype(int) == w)[sure].mean()
        near = (np.abs(a.astype(int) - w) <= 1)[sure].mean()
        print('  depth%s%s: sure for %.0f %% of places; %.0f %% right, %.0f %% right or one off'
              % (', upright photos' if turn == 6 else '', ', photos 3 to 7 only' if first else '', 100 * sure.mean(), 100 * good, 100 * near))
        assert sure.mean() > 0.4 and good > 0.85 and near > 0.95
        refocus(r, np.clip(want - first, 0, len(given) - 1))


def refocus(r, want):
    """The files a web page needs: the picture, the depth at the same size, and the photo number of every depth value."""
    base = r['depth'][:-4] + '_refocus'
    with open(base + '.json') as f:
        about = json.load(f)
    folder = os.path.dirname(base)
    picture, level = [cv2.imread(os.path.join(folder, about[k]), cv2.IMREAD_UNCHANGED) for k in ('picture', 'depth')]
    full = cv2.imread(r['show'])
    assert level.ndim == 2 and level.dtype == np.uint8 and picture.shape[:2] == level.shape == (about['height'], about['width'])
    assert about['width'] == min(1600, full.shape[1]) and len(about['photo']) == 256
    assert not any(v in r['done'] for v in (base + '.json', base + '.jpg', base + '.png'))
    small = cv2.resize(full, (about['width'], about['height']), interpolation=cv2.INTER_AREA)
    assert np.abs(small.astype(int) - picture).mean() < 3                       # the finished picture, not a new one
    got = np.asarray(about['photo'])[level]
    if got.shape[0] > got.shape[1]:
        got = np.rot90(got, 1)                                                  # want is in the sensor's direction
    w = cv2.resize(want.astype(np.uint8), (got.shape[1], got.shape[0]), interpolation=cv2.INTER_NEAREST)
    wd = got.shape[1]
    inner = np.ones(got.shape, bool)
    for edge in (wd // 3, 2 * wd // 3):
        inner[:, edge - wd // 30:edge + wd // 30] = False
    near = (np.abs(got - w.astype(int)) <= 1)[inner].mean()
    print('  refocus files: %d x %d, %d kB together, depth within one photo for %.0f %% of places'
          % (about['width'], about['height'], sum(os.path.getsize(base + e) for e in ('.jpg', '.png', '.json')) / 1000, 100 * near))
    assert near > 0.9


def ways_to_fail(d):
    files, _ = focus_set(os.path.join(d, 'g'), 4)
    out = os.path.join(d, 'o')
    nothing = lambda: not os.path.isdir(out) or os.listdir(out) == []
    assert 'cannot find' in app('focus', os.path.join(d, 'no.ARW'), '--out', out)['error']
    assert 'I do not know' in app('focus', '--strong', *files)['error']
    assert 'at least 5' in app('vanish', *files, '--out', out)['error']
    broken = os.path.join(d, 'g', 'DSC00009.dng')
    open(broken, 'wb').write(open(files[0], 'rb').read()[:200000])
    assert 'could not be read' in app('nd', files[0], broken, '--out', out)['error'] and nothing()
    empty = os.path.join(d, 'g', 'DSC00008.dng')
    open(empty, 'wb').close()
    r = app('nd', files[0], files[1], empty, '--out', out)                      # one unreadable file is left out, and said
    assert any('Skipped' in n for n in r['notes']), r
    shutil.rmtree(out)
    os.mkdir(out, 0o500)
    assert 'cannot write' in app('nd', *files, '--out', out)['error']
    os.chmod(out, 0o700)
    pair = files[0][:-4] + '.JPG'                                               # a RAW + JPEG pair counts once
    synth.write_jpg(pair, np.full((H, W, 3), 90, np.uint8), synth.later(0), 1 / 60)
    assert 'at least 2' in app('nd', files[0], pair, '--out', out)['error']
    print('  7 ways to fail or nearly fail: one plain line each')
    # a full disk, and a fault inside the program
    hook = os.path.join(d, 'hook')
    os.makedirs(hook)
    for code, want in (('OSError(28, "No space left")', 'disk is full'), ('RuntimeError("boom")', 'inside the program')):
        open(os.path.join(hook, 'sitecustomize.py'), 'w').write(
            'from PIL import Image\ndef save(*a, **k):\n    raise %s\nImage.Image.save = save\n' % code)
        r = app('nd', *files, '--out', out, env=dict(os.environ, PYTHONPATH=hook, TMPDIR=hook))
        assert want in r['error'] and nothing(), (r, os.listdir(out))          # the TIFF was already there: removed
    print('  full disk and a fault while saving: an error line, no files left')


def stopping(d):
    shots, _, _ = street(os.path.join(d, 's'), 7)
    files = [s.path for s in shots]
    out, temp = os.path.join(d, 'stopped'), os.path.join(d, 'tmp')
    os.mkdir(temp)
    said = []
    for how, when in ((signal.SIGTERM, 'Reading:'), (signal.SIGINT, 'Lining up'), (signal.SIGKILL, 'Reading:')):
        p = subprocess.Popen([sys.executable, STACK, 'vanish'] + files + ['--out', out, '--app'], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=dict(os.environ, TMPDIR=temp))
        lines, sent = [], False
        for line in p.stdout:
            lines.append(line)
            if not sent and when.encode() in line:
                sent = True
                if how == signal.SIGKILL:                       # the working process dies without a word
                    kid = int(subprocess.run(['pgrep', '-P', str(p.pid)], capture_output=True, text=True).stdout.split()[0])
                    os.kill(kid, how)
                else:
                    p.send_signal(how)
        p.wait()
        assert not p.stderr.read()
        r = check(b''.join(lines), p.returncode)
        assert sent and 'error' in r, (when, r)
        assert ('unexpectedly' if how == signal.SIGKILL else 'Stopped') in r['error'], r
        assert not os.path.isdir(out) or os.listdir(out) == [], os.listdir(out)
        assert os.listdir(temp) == [], os.listdir(temp)
        said.append(how.name)
    print('  stopped by %s: an error line, no files and no temporary files left' % ', '.join(said))
    hook = os.path.join(d, 'slow')                              # stopped while the second file is being written
    os.mkdir(hook)
    open(os.path.join(hook, 'sitecustomize.py'), 'w').write(
        'import time\nfrom PIL import Image\ndef save(*a, **k):\n    open(%r, "w").close()\n    time.sleep(30)\n'
        'Image.Image.save = save\n' % os.path.join(hook, 'there'))
    p = subprocess.Popen([sys.executable, STACK, 'nd'] + files + ['--out', out, '--app'], stdout=subprocess.PIPE,
                         env=dict(os.environ, PYTHONPATH=hook, TMPDIR=temp))
    while not os.path.exists(os.path.join(hook, 'there')):
        assert p.poll() is None
        time.sleep(0.05)
    assert any(n.endswith('.tif') for n in os.listdir(out))
    p.send_signal(signal.SIGTERM)
    text = p.communicate(timeout=20)[0]
    assert 'Stopped' in check(text, p.returncode)['error'] and os.listdir(out) == [] and os.listdir(temp) == [], os.listdir(out)
    print('  stopped while saving: the finished TIFF and the half-written JPEG are removed')
    r = app('vanish', *files, '--out', out)
    assert r['done'] and r['show'].endswith('.jpg') and r['notes'] and 'depth' not in r and len(r['done']) == 2, r
    assert app('pano', files[0], files[1], '--out', out)['done']


def every_mode(d):
    card = test_cli.series(os.path.join(d, 'all'), True)
    for mode, group in list(test_cli.MODES.items()) + [('auto', None)]:
        files = ([os.path.join(d, 'all', v + '.JPG') for v in card.names[group]] if group else [os.path.join(d, 'all')])
        out = os.path.join(d, 'every', mode)
        r = app(mode, *test_cli.MORE.get(mode, []), *files, '--out', out)
        assert 'done' in r and all(os.path.exists(f) and f.startswith(out + '/') for f in r['done']) and os.path.exists(r['show']), (mode, r)
        assert ('depth' in r) == (mode in ('focus', 'hdrstack', 'auto')), (mode, r)
        assert not [n for n in os.listdir(out) if n.startswith('.') or n.endswith('.part')], os.listdir(out)
        if mode == 'timelapse':
            assert r['show'].endswith('.mov'), r
    print('  every other mode and auto: one "done" line each, with the files it names')


def main():
    d = tempfile.mkdtemp(prefix='stack-test-')
    try:
        depth(d)
        ways_to_fail(d)
        stopping(d)
        every_mode(d)
    finally:
        shutil.rmtree(d)


if __name__ == '__main__':
    main()
