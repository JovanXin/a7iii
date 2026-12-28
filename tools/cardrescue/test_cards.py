#!/usr/bin/env python3
"""Tries cardrescue.py on pretend cards: real camera files are written to a disk image, wiped in several ways, and must come back byte for byte.
   test_cards.py SAMPLES_FOLDER WORK_FOLDER      (no password needed, no real card is touched)"""
import sys, os, subprocess, hashlib, shutil, json, struct, time, random
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import cardrescue as cr
src, work = map(os.path.abspath, sys.argv[1:3]); only = sys.argv[3:]; os.makedirs(work, exist_ok=True); NAME = 'RESCUETEST'; vol = '/Volumes/' + NAME
def run(*a): return subprocess.run(a, capture_output=True, text=True)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
START = 32768 * 512                                                  # the partition starts at 16 MB, as on a 64 GB card
def attach(img, mount=True):
    o = run('hdiutil', 'attach', *([] if mount else ['-nomount']), '-imagekey', 'diskimage-class=CRawDiskImage', img).stdout.split('\n')
    d = [l.split()[0] for l in o if l.startswith('/dev/')]; time.sleep(.5); return d[0], d[-1]
def detach(d):
    for _ in range(20):
        if run('hdiutil', 'detach', d).returncode == 0: return
        time.sleep(.5)
    sys.exit('could not detach ' + d)
def blank(img, mb):
    with open(img, 'wb') as f:
        f.truncate(mb << 20); m = bytearray(512); m[446:462] = struct.pack('<B3sB3sII', 0, b'\0\0\0', 7, b'\0\0\0', 32768, ((mb << 20) - START) // 512); m[510:512] = b'\x55\xaa'; f.seek(0); f.write(m)
def fmt(img, *opt):
    d, p = attach(img, False); r = run('newfs_exfat', *opt, '-v', NAME, p.replace('/dev/disk', '/dev/rdisk')); detach(d)
    if r.returncode: sys.exit('newfs_exfat: ' + r.stderr)
def quick(img):
    """a format as small devices do it: only the table, the list of used clusters and the main folder are written new"""
    g = cr.geometry(cr.Dev(img)); f = open(img, 'r+b'); f.seek(g.off(g.root)); head = f.read(96)
    f.seek(g.fat); f.write(struct.pack('<5I', 0xFFFFFFF8, *[0xFFFFFFFF] * 4) + b'\0' * (g.fatlen - 20)); f.seek(g.off(2)); f.write(b'\x07' + b'\0' * (g.cs - 1)); f.seek(g.off(g.root)); f.write(head + b'\0' * (g.cs - 96)); f.close()
def files(root): return sorted(os.path.relpath(os.path.join(d, f), root) for d, _, fs in os.walk(root) for f in fs if not f.startswith('.'))
def fill(img, names):
    d, _ = attach(img)
    for f in names:
        p = os.path.join(vol, f); os.makedirs(os.path.dirname(p), exist_ok=True); shutil.copyfile(os.path.join(src, f), p); s = os.stat(os.path.join(src, f)); os.utime(p, (s.st_mtime, s.st_mtime))
    os.sync(); return d
fails = []
def look(title, img, want, everything=False):
    """scan, copy back and compare; want = the sample files that must return whole"""
    st, out = work + '/state.json', work + '/out'; shutil.rmtree(out, ignore_errors=True); say = []; t = time.time()
    cr.scan(img, st, 8, say.append, everything); s = json.load(open(st)); cr.extract(img, st, out, s['files'], s, None, say.append); s = json.load(open(st))
    got = {sha(os.path.join(out, x['done'])): x for x in s['files']}; back = {f: got.get(sha(os.path.join(src, f))) for f in want}
    miss = [f for f, x in back.items() if not x]; wrong = [f for f, x in back.items() if x and x['check'] != 'ok']; names = sum(1 for f, x in back.items() if x and x['name'] == os.path.basename(f))
    dates = sum(1 for f, x in back.items() if x and x['time'] and abs(x['time'] - os.path.getmtime(os.path.join(src, f))) < 2.1); lies = [x['done'] for h, x in got.items() if x['check'] == 'ok' and h not in {sha(os.path.join(src, f)) for f in files(src)}]
    ok = not miss and not wrong and not lies
    if not ok: fails.append(title)
    print('%-4s %s: %d of %d back byte for byte, %d with their name, %d with their date, %.0f s%s' % ('ok' if ok else 'FAIL', title, len(want) - len(miss), len(want), names, dates, time.time() - t, '' if ok else '; missing %s; wrongly called damaged %s; wrongly called whole %s' % (miss, wrong, lies)), flush=True)
    return s, say
base = work + '/base.img'; every = files(src); clone = lambda n: (run('cp', '-c', base, work + '/' + n), work + '/' + n)[1]
if not os.path.exists(base):
    blank(base, 760); fmt(base, '-R', '-b', '131072'); detach(fill(base, every))
def case(n): return not only or n in only
if case('full'):                                                     # nothing was wiped: nothing may be reported
    img = clone('a.img'); s, _ = look('card not wiped', img, []); print('     lost files reported:', len(s['files']))
if case('delete'):
    img = clone('a.img'); d, _ = attach(img)
    for x in ('DCIM', 'PRIVATE'): shutil.rmtree(vol + '/' + x)
    detach(d); look('all deleted', img, every)
if case('format'):
    img = clone('a.img'); quick(img); look('quick format', img, every)
if case('mac'):                                                      # macOS also blanks the first 20 MB or so: what lay there is gone for good
    img = clone('a.img'); fmt(img); s, say = look('format by macOS', img, []); print('     whole again: %d of %d; %s; %s' % (len({x['name'] for x in s['files'] if x['check'] == 'ok'}), len(every), {x['name']: x['check'] for x in s['files'] if x['check'] != 'ok'}, say[-1]))
if case('camera'):                                                   # formatted, then the camera made its folders again and took one picture
    img = clone('a.img'); quick(img); d, _ = attach(img); new = work + '/new.bin'; open(new, 'wb').write(b'\xff\xd8\xff' + random.Random(1).randbytes(3 << 20))
    for x in ('DCIM/100MSDCF', 'PRIVATE/M4ROOT/CLIP', 'PRIVATE/M4ROOT/THMBNL', 'AVF_INFO'): os.makedirs(vol + '/' + x)
    shutil.copyfile(new, vol + '/DCIM/100MSDCF/DSC09999.JPG'); detach(d); s, say = look('format, new folders and one new photo', img, []); back = {x['name'] for x in s['files'] if x['check'] == 'ok'}
    print('     whole again: %d of %d; overwritten: %s; %s' % (len(back), len(every), [x['name'] for x in s['gone']], say[-1]))
if case('nofolders'):                                                # the old folders are gone too: by content alone
    img = clone('a.img'); quick(img); dev = cr.Dev(img); g = cr.geometry(dev); f = open(img, 'r+b')
    for c in range(2, g.n + 2):
        if cr.kind(dev.read(g.off(c), 512)) == 'dir': f.seek(g.off(c)); f.write(b'\0' * g.cs)
    f.close(); look('format, folder lists destroyed', img, every)
if case('noboot'):                                                   # the start of the card is destroyed as well
    img = clone('a.img'); f = open(img, 'r+b'); f.write(b'\0' * 512); f.seek(START); f.write(b'\0' * 512); f.close(); look('partition table and boot sector destroyed', img, every, True)
if case('pieces'):                                                   # files written into gaps between others, then a format
    img = work + '/b.img'; blank(img, 760); fmt(img, '-R', '-b', '131072'); d, _ = attach(img); hole = []; os.makedirs(vol + '/DCIM/100MSDCF')
    for i in range(300):
        p = vol + '/DCIM/100MSDCF/h%03d.bin' % i; open(p, 'wb').write(b'\x11' * (1 << 20)); hole.append(p)
    os.sync()
    for i, p in enumerate(hole):
        if i % 6 == 3: os.remove(p)
    os.sync(); detach(d); some = [f for f in every if not f.endswith('.ARW')]; detach(fill(img, some)); dev = cr.Dev(img); g = cr.geometry(dev); fat = dev.read(g.fat, g.fatlen); rising = []
    for c in range(2, g.n + 2):                                      # which files lie in rising order (only those can be put together again)
        b = dev.read(g.off(c), g.cs)
        for e in cr.entries(b) if cr.kind(b[:512]) == 'dir' else []:
            f = next((f for f in some if os.path.basename(f) == e['name']), None); q = e['first']; k = []
            while f and not e['whole'] and g.ok(q): k.append(q); q = struct.unpack('<I', fat[4 * q:4 * q + 4])[0]
            if f and (e['whole'] or k == sorted(k)): rising.append(f)
    quick(img); s, say = look('files in pieces, then a format', img, rising)
    print('     in rising pieces: %d of %d; the others reported as: %s' % (len(rising), len(some), sorted({x['check'][:60] for x in s['files'] if x['check'] != 'ok'})))
shutil.rmtree(work + '/out', ignore_errors=True)
print('%d failed %s' % (len(fails), fails)); sys.exit(bool(fails))
