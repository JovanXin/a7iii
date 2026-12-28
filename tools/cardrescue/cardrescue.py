#!/usr/bin/env python3
"""Finds photos and videos on a wiped exFAT camera card and copies them to another disk.

The card is only ever opened for reading.

  cardrescue.py scan    DEVICE STATE.json [--all]      look through the card once, remember what was found
                                                       (--all: also the files it still lists, for a card that cannot be opened)
  cardrescue.py list    STATE.json [--since DATE]      what can come back
  cardrescue.py extract DEVICE STATE.json OUT [--since DATE] [--max-gb N] [--kind jpg,arw,mp4,mts]
                                                       copy lost files to OUT, newest first; can be repeated

How: 1. old folder entries (they survive a quick format or a delete) give name, date, size and place;
     2. files without an entry are found by their first bytes, their length comes from the file itself;
     3. every copied file is checked: its own structure must fit its length from start to end.
"""
import sys, os, re, stat, struct, fcntl, json, time, datetime, threading, bisect, subprocess
from concurrent.futures import ThreadPoolExecutor

HOLE = b'\0' * 8192                            # never occurs inside picture data
PAD = 32768                                   # the camera rounds JPG and RAW files up to this
KINDS = {'JPG': 'jpg', 'ARW': 'arw', 'MP4': 'mp4', 'MTS': 'mts'}


class Dev:
    def __init__(s, path):
        s.fd = os.open(path, os.O_RDONLY); s.bad = []; st = os.fstat(s.fd)
        if stat.S_ISREG(st.st_mode): s.size = st.st_size
        else:
            s.size = struct.unpack('I', fcntl.ioctl(s.fd, 0x40046418, b'\0' * 4))[0] * struct.unpack('Q', fcntl.ioctl(s.fd, 0x40086419, b'\0' * 8))[0]

    def _get(s, a, n):
        try: return os.pread(s.fd, n, a)
        except OSError:
            if n <= 4096: s.bad.append(a); return b'\0' * n          # unreadable spot: zeros, and remembered
            return b''.join(s._get(a + i, min(4096, n - i)) for i in range(0, n, 4096))

    def read(s, off, n):
        a = off - off % 512; e = min(s.size, (off + n + 511) // 512 * 512); out = []; p = a
        while p < e:
            b = s._get(p, min(e - p, 1 << 20))
            if not b: break
            out.append(b); p += len(b)
        return b''.join(out)[off - a:off - a + n]


class Geo:
    """where the clusters of the exFAT volume are"""
    def __init__(s, part, b):
        s.part = part; s.fat, s.fatlen, s.heap, s.n, s.root, s.serial = struct.unpack('<6I', b[80:104])
        s.bps = 1 << b[108]; s.cs = s.bps << b[109]; s.fat = part + s.fat * s.bps; s.fatlen *= s.bps; s.heap = part + s.heap * s.bps
    def off(s, c): return s.heap + (c - 2) * s.cs
    def ok(s, c): return 2 <= c < s.n + 2


def geometry(dev):
    def at(q, p):
        b = dev.read(q, 512)
        if b[3:11] == b'EXFAT   ' and 9 <= b[108] <= 12 and b[109] <= 16: return Geo(p, b)
    m = dev.read(0, 512); starts = [0]
    if m[510:512] == b'\x55\xaa': starts += [struct.unpack('<I', m[454 + 16 * i:458 + 16 * i])[0] * 512 for i in range(4) if m[450 + 16 * i]]
    for p in starts:
        g = at(p, p) or at(p + 6144, p)                              # the boot sector or its spare copy
        if g: return g
    for a in range(0, min(dev.size, 64 << 20), 1 << 20):             # no partition table left: look for the volume
        b = dev.read(a, 1 << 20); i = b.find(b'EXFAT   ')
        while i >= 0:
            q = a + i - 3; both = [g for g in (at(q, q), at(q, q - 6144)) if g and g.part >= 0] if q % 512 == 0 else []
            for g in both:                                           # which of the two copies is it? the table's first word tells
                if dev.read(g.fat, 4) == b'\xf8\xff\xff\xff': return g
            if both: return both[0]
            i = b.find(b'EXFAT   ', i + 1)


DIRT = {0x81, 0x82, 0x83, 0x85, 0xA0, 0xC0, 0xC1, 0xE0, 0xE1, 0x01, 0x02, 0x03, 0x05, 0x40, 0x41, 0x61, 0x60}
def kind(b):
    """what a cluster starts with"""
    if len(b) < 512: return None
    if b[:3] == b'\xff\xd8\xff': return 'jpg'
    if b[:4] == b'II*\0': return 'arw' if b'SONY' in b else None
    if b[4:8] == b'ftyp': return 'mp4'
    if b[4:7] == b'\x47\x40\x00' and b[196:199] == b'\x47\x41\x00' and b[388] == 0x47: return 'mts'
    t = b[0::32]
    if t[0] in DIRT and all(x in DIRT or x == 0 for x in t) and (next(entries(b), None) or {0x83, 0x81, 0x82} <= {x | 0x80 for x in t[:4]} and b[32:64].count(0) > 15): return 'dir'


def checksum(s):
    c = 0
    for i, b in enumerate(s):
        if i not in (2, 3): c = (((c << 15) | (c >> 1)) + b) & 0xFFFF
    return c

def when(v, off):
    try: d = datetime.datetime(1980 + (v >> 25), v >> 21 & 15, v >> 16 & 31, v >> 11 & 31, v >> 5 & 63, min(59, (v & 31) * 2))
    except ValueError: return None
    if off & 0x80:
        o = off & 0x7F; o = o - 128 if o >= 64 else o
        return (d - datetime.timedelta(minutes=15 * o)).replace(tzinfo=datetime.timezone.utc).timestamp()
    return d.timestamp()

def entries(buf):
    """the files and folders named in a folder's bytes, deleted ones too; only sets whose check sum fits"""
    i = 0
    while i + 96 <= len(buf):
        if buf[i] & 0x7F == 5 and 2 <= buf[i + 1] <= 18 and i + 32 * (buf[i + 1] + 1) <= len(buf) and buf[i + 32] & 0x7F == 0x40:
            n = buf[i + 1]; s = bytearray(buf[i:i + 32 * (n + 1)]); live = bool(s[0] & 0x80)
            for k in range(n + 1): s[32 * k] |= 0x80
            if checksum(s) == struct.unpack('<H', s[2:4])[0]:
                name = b''.join(bytes(s[32 * k + 2:32 * k + 32]) for k in range(2, n + 1) if s[32 * k] == 0xC1).decode('utf-16le', 'replace')[:s[35]]
                first, size = struct.unpack('<IQ', s[52:64])
                yield dict(at=i, name=name, dir=bool(s[4] & 16), size=size, first=first, whole=bool(s[33] & 2), live=live,
                           made=when(struct.unpack('<I', s[8:12])[0], s[22]), time=when(struct.unpack('<I', s[12:16])[0], s[23]))
                i += 32 * (n + 1); continue
        i += 32


class Runs:
    """a lost file's bytes, spread over runs of clusters"""
    def __init__(s, dev, g, runs): s.dev, s.g, s.runs = dev, g, runs; s.size = sum(n for _, n in runs) * g.cs
    def read(s, o, n):
        out = []; base = 0
        for c, k in s.runs:
            z = k * s.g.cs
            if o < base + z and n > 0:
                m = min(n, base + z - o); out.append(s.dev.read(s.g.off(c) + o - base, m)); o += m; n -= m
            base += z
        return b''.join(out)

class File:
    def __init__(s, p): s.f = open(p, 'rb'); s.size = os.path.getsize(p)
    def read(s, o, n): s.f.seek(o); return s.f.read(n)


def up(n): return (n + PAD - 1) // PAD * PAD

def jpg_end(r):
    b = r.read(0, 262144); p = 2; end = 0; r.main = 0
    while p + 4 < len(b) and b[p] == 0xFF and b[p + 1] != 0xDA:
        n = struct.unpack('>H', b[p + 2:p + 4])[0]
        if b[p + 1] == 0xE2 and b[p + 4:p + 8] == b'MPF\0':
            o = p + 8; e = '<' if b[o:o + 2] == b'II' else '>'
            try:
                d = o + struct.unpack(e + 'I', b[o + 4:o + 8])[0]
                for i in range(struct.unpack(e + 'H', b[d:d + 2])[0]):
                    tag, typ, num, val = struct.unpack(e + 'HHII', b[d + 2 + 12 * i:d + 14 + 12 * i])
                    if tag == 0xB002:
                        for k in range(min(num // 16, 8)):
                            size, at = struct.unpack(e + 'II', b[o + val + 16 * k + 4:o + val + 16 * k + 12]); end = max(end, (o + at if at else 0) + size); r.main = r.main or size
            except struct.error: return None
        p += 2 + n
    r.data = p
    if end or p + 4 >= len(b) or b[p:p + 2] != b'\xff\xda': return end or None
    while p < min(r.size, 64 << 20):
        b = r.read(p, 1 << 20); i = b.find(b'\xff\xd9')
        if i >= 0: return p + i + 2
        if len(b) < 2: return None
        p += len(b) - 1

def arw_end(r):
    h = r.read(0, 262144); end = 0; seen = set()
    try:
        todo = [struct.unpack('<I', h[4:8])[0]]
        while todo:
            o = todo.pop()
            if not o or o in seen or o + 2 > len(h): continue
            seen.add(o); k = struct.unpack('<H', h[o:o + 2])[0]; t = {}
            if k > 200: return None
            for i in range(k):
                tag, typ, num, val = struct.unpack('<HHII', h[o + 2 + 12 * i:o + 14 + 12 * i]); t[tag] = (num, val)
            todo.append(struct.unpack('<I', h[o + 2 + 12 * k:o + 6 + 12 * k])[0])
            if 0x14A in t: todo += [t[0x14A][1]] if t[0x14A][0] == 1 else struct.unpack('<%dI' % t[0x14A][0], h[t[0x14A][1]:t[0x14A][1] + 4 * t[0x14A][0]])
            for a, z in ((0x111, 0x117), (0x201, 0x202)):
                if a in t and z in t and t[a][0] == 1 and t[a][1] + t[z][1] > end: end = t[a][1] + t[z][1]; r.raw = t[a][1]; r.exact = t.get(0x103, (0, 0))[1] & 0xFFFF == 1
    except struct.error: return None
    return end or None

BOX = {b'ftyp', b'uuid', b'mdat', b'moov', b'meta', b'free', b'skip', b'wide', b'udta', b'moof', b'mfra'}
def boxes(r):
    o = 0; out = []
    while o + 8 <= r.size:
        h = r.read(o, 16)
        if len(h) < 16: break
        n, t = struct.unpack('>I4s', h[:8])
        if n == 1: n = struct.unpack('>Q', h[8:16])[0]
        if t not in BOX or n < 8 or o + n > r.size: break
        out.append((t, o, n)); o += n
    return out, o
def mp4_end(r):
    b, o = boxes(r)
    return o if {b'ftyp', b'mdat', b'moov'} <= {t for t, _, _ in b} else None

def mts_end(r):
    o = 0; z = 6144 * 128
    while o < r.size:
        b = r.read(o, z); k = len(b) // 192
        good = next((i for i in range(k) if b[192 * i + 4] != 0x47), k)
        o += good * 192
        if good < k or not k: break
    return o // 6144 * 6144 or None

END = dict(jpg=jpg_end, arw=arw_end, mp4=mp4_end, mts=mts_end)


def video_samples(r):
    """(place, size) of every video picture in an MP4, from its index"""
    top, _ = boxes(r); mo, mn = next((o, n) for t, o, n in top if t == b'moov'); b = r.read(mo, mn)
    def kids(a, e):
        while a + 8 <= e:
            n, t = struct.unpack('>I4s', b[a:a + 8])
            if n < 8: return
            yield t, a + 8, a + n
            a += n
    def find(a, e, *path):
        for t, x, y in kids(a, e):
            if t == path[0]:
                if len(path) == 1: yield x, y
                else: yield from find(x, y, *path[1:])
    for x, y in find(8, mn, b'trak'):
        hd = next(find(x, y, b'mdia', b'hdlr'))
        if b[hd[0] + 8:hd[0] + 12] != b'vide': continue
        st = next(find(x, y, b'mdia', b'minf', b'stbl')); tab = {t: (p, q) for t, p, q in kids(*st)}
        p = tab[b'stsz'][0]; fix, n = struct.unpack('>II', b[p + 4:p + 12]); sizes = [fix] * n if fix else struct.unpack('>%dI' % n, b[p + 12:p + 12 + 4 * n])
        p = tab[b'stsc'][0]; k = struct.unpack('>I', b[p + 4:p + 8])[0]; sc = [struct.unpack('>III', b[p + 8 + 12 * i:p + 20 + 12 * i]) for i in range(k)]
        big = b'co64' in tab; p = tab[b'co64' if big else b'stco'][0]; k = struct.unpack('>I', b[p + 4:p + 8])[0]
        ch = struct.unpack('>%d%s' % (k, 'Q' if big else 'I'), b[p + 8:p + 8 + k * (8 if big else 4)]); s = 0; j = 0
        for i, o in enumerate(ch):
            while j + 1 < len(sc) and sc[j + 1][0] <= i + 1: j += 1
            for _ in range(sc[j][1]):
                if s < len(sizes): yield o, sizes[s]; o += sizes[s]; s += 1

def check(path, kd):
    """'' when the whole file fits together, else what is wrong"""
    r = File(path)
    if kind(r.read(0, 512)) != kd: return 'wrong start'
    end = END[kd](r)
    if not end: return 'its own list of parts is damaged'
    if kd in ('jpg', 'arw') and not end <= r.size <= up(end): return 'length does not fit (%d, should be %d)' % (r.size, up(end))
    if kd in ('mp4', 'mts') and end != r.size: return 'breaks off after %d of %d bytes' % (end, r.size)
    if kd == 'jpg':
        b = r.read(0, r.size)
        if b.rstrip(b'\0')[-2:] != b'\xff\xd9': return 'has no proper end'
        if HOLE in b[r.data:r.main or end]: return 'has an empty stretch at %d' % b.find(HOLE, r.data)
        try:
            from PIL import Image
            with Image.open(path) as im: im.load()
        except ImportError: pass
        except Exception as x: return 'cannot be decoded: %s' % x
    if kd == 'arw':
        for o in range(131072, end - 4096, 131072):                  # foreign or empty pieces in the RAW data
            if kind(r.read(o, 512)): return 'has another file inside at %d' % o
        b = r.read(r.raw, end - r.raw)
        for h in (HOLE, b'\xff' * 8192):
            if h in b: return 'has an empty stretch at %d' % (r.raw + b.find(h))
    if kd == 'mp4':
        for k, (o, n) in enumerate(video_samples(r)):                # every picture must be a clean row of NAL units
            a = 0; b = r.read(o, n)
            if len(b) < n: return 'picture %d is cut off' % k
            while a < n:
                m = struct.unpack('>I', b[a:a + 4])[0] if a + 5 <= n else 0
                if not m or b[a + 4] & 0x80 or a + 4 + m > n: return 'picture %d is damaged' % k
                a += 4 + m
            if HOLE in b: return 'picture %d has an empty stretch' % k
    return ''


def ranges(xs):
    out = []
    for x in sorted(xs):
        if out and x == out[-1][0] + out[-1][1]: out[-1][1] += 1
        else: out.append([x, 1])
    return out

def scan(devpath, statepath, threads=8, say=print, everything=False):
    dev = Dev(devpath); g = geometry(dev)
    if not g: sys.exit('no exFAT volume found on ' + devpath)
    say('volume at %d, %d clusters of %d KB, serial %08x' % (g.part, g.n, g.cs // 1024, g.serial)); t0 = time.time()
    fat = dev.read(g.fat, min(g.fatlen, 4 * (g.n + 2))); nxt = lambda c: struct.unpack('<I', fat[4 * c:4 * c + 4])[0] if 4 * c + 4 <= len(fat) else 0
    def chain(c, n):
        out = []
        while g.ok(c) and len(out) < n: out.append(c); c = nxt(c)
        return out
    def clusters(e):
        n = -(-e['size'] // g.cs)
        if e['whole']: return list(range(e['first'], e['first'] + n))
        return chain(e['first'], n)
    # what the card itself still shows
    listed = []; live, livedirs, used, todo = {}, {}, set(), [('', chain(g.root, 1 << 20) or [g.root])]
    while todo:
        path, cl = todo.pop(); data = b''.join(dev.read(g.off(c), g.cs) for c in cl if g.ok(c)); used.update(cl)
        for c in cl: livedirs[c] = path
        i = 0
        while i + 32 <= len(data) and data[i]:                       # the list of used clusters and the letter table
            if data[i] in (0x81, 0x82):
                c, n = struct.unpack('<IQ', data[i + 20:i + 32]); k = chain(c, -(-n // g.cs)) or list(range(c, c + -(-n // g.cs))); used.update(k)
            i += 32
        for e in entries(data):
            if not e['live']: continue
            k = clusters(e); used.update(k)
            if e['dir']:
                if k and k[0] not in livedirs: todo.append((path + '/' + e['name'], k))
            else:
                live[(e['first'], e['name'])] = path; kd = KINDS.get(e['name'].rsplit('.', 1)[-1].upper())
                if everything and kd and k and not e['name'].startswith('._'): listed.append(dict(name=e['name'], folder=path.strip('/'), size=e['size'], first=e['first'], time=e['time'] or e['made'], kind=kd, how='still listed', runs=ranges(k) if k == sorted(k) else [[c, 1] for c in k], sure=True, state='fits'))
    say('the card itself shows %d files in %d folders' % (len(live), len(livedirs)))
    # the start of every cluster
    heads, done, lock = {}, [0], threading.Lock()
    def part(a):
        out = []
        for c in range(a, min(a + 256, g.n + 2)):
            k = kind(dev.read(g.off(c), 512))
            if k: out.append((c, k))
        with lock:
            done[0] += 1
            if done[0] % 200 == 0: say('  %3d %%  %4.0f s' % (100 * done[0] * 256 // g.n, time.time() - t0))
        return out
    with ThreadPoolExecutor(threads) as ex:
        for o in ex.map(part, range(2, g.n + 2, 256)): heads.update(o)
    dirs = sorted(c for c, k in heads.items() if k == 'dir'); say('found %s in %.0f s' % ({k: sum(v == k for v in heads.values()) for k in ('dir', 'jpg', 'arw', 'mp4', 'mts')}, time.time() - t0))
    # old folders: neighbouring ones are read in one go, so that entries across the border count too
    ents = []
    for a, n in ranges(dirs):
        for e in entries(b''.join(dev.read(g.off(c), g.cs) for c in range(a, a + n))): e['in'] = a + e['at'] // g.cs; ents.append(e)
    owner = {}
    for e in ents:
        if e['dir'] and g.ok(e['first']):
            for c in range(e['first'], e['first'] + (max(1, -(-e['size'] // g.cs)) if e['whole'] else 1)):
                if c not in owner or (e['time'] or 0) > (owner[c]['time'] or 0): owner[c] = e
    def path(c, depth=0):
        if c in livedirs and c not in owner: return livedirs[c]
        e = owner.get(c)
        return '' if not e or depth > 8 else path(e['in'], depth + 1) + '/' + e['name']
    lost = {}
    for e in ents:
        if e['dir'] or not e['size'] or not g.ok(e['first']) or (e['live'] and (e['first'], e['name']) in live): continue
        kd = KINDS.get(e['name'].rsplit('.', 1)[-1].upper())
        if not kd or e['name'].startswith('._'): continue
        cl = [] if e['whole'] else chain(e['first'], -(-e['size'] // g.cs)); full = len(cl) == -(-e['size'] // g.cs)
        x = dict(name=e['name'], folder=path(e['in']).strip('/') or 'folder unknown', size=e['size'], first=e['first'], time=e['time'] or e['made'], kind=kd, how='folder entry',
                 runs=ranges(cl) if full and not e['whole'] else [[e['first'], -(-e['size'] // g.cs)]], sure=e['whole'] or full)
        old = lost.get(e['first'])
        if not old or (x['time'] or 0) > (old['time'] or 0): lost[e['first']] = x
    limit = lambda c, n: min(n, g.n + 2 - c)
    good = {}
    others = [[e['first'], e['first'] + (max(1, -(-e['size'] // g.cs)) if e['whole'] else 1), e['first']] for e in ents if e['live'] and g.ok(e['first'])] + [[c, c + 1, 0] for c in dirs]
    for c, x in lost.items():                                        # the start must still be this very file
        if heads.get(c) != x['kind'] or c in used: x['state'] = 'overwritten'; continue
        x['runs'] = [[a, limit(a, n)] for a, n in x['runs']]; r = Runs(dev, g, x['runs']); end = END[x['kind']](r) if x['kind'] != 'mts' else x['size']
        fits = end and (end == x['size'] or x['kind'] in ('jpg', 'arw') and end <= x['size'] <= up(end))
        x['state'] = 'fits' if fits else 'start fits'
        hit = sum(1 for a, n in x['runs'] for k in range(a, a + n) if k in used)
        if hit: x['state'] = 'partly overwritten (%d of %d pieces)' % (hit, sum(n for _, n in x['runs']))
        good[c] = x
    first = {x['first'] for x in good.values()} | {c for c, _ in live}
    for c, k in sorted(heads.items()):                               # files that no folder names any more
        if k == 'dir' or c in first or c in used: continue
        r = Runs(dev, g, [[c, limit(c, (64 << 30) // g.cs)]]); end = END[k](r)
        if not end: continue
        size = up(end) if k in ('jpg', 'arw') and not getattr(r, 'exact', False) and not r.read(end, up(end) - end).strip(b'\0') else end
        good[c] = dict(name='', folder='without a name', size=size, first=c, time=taken(r, k), kind=k, how='found by its content', runs=[[c, -(-size // g.cs)]], sure=False, state='fits')
        hit = sum(1 for q in range(c, c + -(-size // g.cs)) if q in used)
        if hit: good[c]['state'] = 'partly overwritten (%d of %d pieces)' % (hit, -(-size // g.cs))
    same = {}                                                        # nameless files get their shooting time as name, a JPG and its RAW the same one
    for c, x in sorted(good.items()):
        if x['name']: continue
        base = datetime.datetime.fromtimestamp(x['time']).strftime('%Y-%m-%d_%H-%M-%S') if x['time'] else 'no date'; n = same[base, x['kind']] = same.get((base, x['kind']), 0) + 1
        x['name'] = '%s%s.%s' % (base, '_%d' % n if n > 1 else '', x['kind'].upper())
    files = sorted(list(good.values()) + listed, key=lambda x: -(x['time'] or 0))
    json.dump(dict(device=devpath, serial=g.serial, part=g.part, size=dev.size, used=ranges(used), others=others, files=files, gone=[x for x in lost.values() if x['state'] == 'overwritten'], live=len(live), bad=dev.bad[:1000], seconds=time.time() - t0), open(statepath, 'w'))
    say('%d lost files found, %.1f GB; %d entries whose files were overwritten; %d unreadable spots; %.0f s' % (len(files), sum(x['size'] for x in files) / 1e9, sum(x['state'] == 'overwritten' for x in lost.values()), len(dev.bad), time.time() - t0))

def taken(r, k):
    """the date inside a file without a name"""
    try:
        if k in ('jpg', 'arw'):
            m = re.search(rb'(20\d\d):(\d\d):(\d\d) (\d\d):(\d\d):(\d\d)', r.read(0, 131072))
            return datetime.datetime(*map(int, m.groups())).timestamp() if m else None
        if k == 'mp4':
            top, _ = boxes(r); o = next(o for t, o, n in top if t == b'moov'); b = r.read(o, 64); i = b.find(b'mvhd')
            return struct.unpack('>I', b[i + 8:i + 12])[0] - 2082844800 if b[i + 4] == 0 else struct.unpack('>Q', b[i + 8:i + 16])[0] - 2082844800
    except Exception: pass


def pick(st, since=None, kinds=None):
    t = datetime.datetime.strptime(since, '%Y-%m-%d').timestamp() if since else None
    return [x for x in st['files'] if (not t or (x['time'] or 0) >= t) and (not kinds or x['kind'] in kinds)]

def show(st, files):
    day = lambda x: datetime.datetime.fromtimestamp(x['time']).strftime('%Y-%m-%d') if x['time'] else 'no date'
    print('%d files, %.1f GB' % (len(files), sum(x['size'] for x in files) / 1e9))
    for d in sorted({day(x) for x in files}):
        k = [x for x in files if day(x) == d]; n = lambda q: sum(x['kind'] == q for x in k)
        print('  %-10s %4d JPG %4d RAW %3d MP4 %3d MTS %7.2f GB   %s' % (d, n('jpg'), n('arw'), n('mp4'), n('mts'), sum(x['size'] for x in k) / 1e9, {s: sum(x['state'].split(' (')[0] == s for x in k) for s in sorted({x['state'].split(' (')[0] for x in k})}))

def extract(devpath, statepath, out, files, st, maxgb=None, say=print):
    dev = Dev(devpath); g = geometry(dev)
    if not g or g.part != st['part'] or dev.size != st['size']: sys.exit('this is not the card that was scanned')
    real = os.path.realpath(out); up1 = real                         # the disk is checked before anything is created
    while not os.path.isdir(up1): up1 = os.path.dirname(up1)
    on = subprocess.run(['/bin/df', up1], capture_output=True, text=True).stdout.split('\n')[1].split()[0]; whole = lambda n: (re.match(r'(?:/dev/)?r?(disk\d+)', n) or [n, n])[1]
    if devpath.startswith('/dev/') and whole(on) == whole(devpath): sys.exit('the output folder is on the card itself; choose another disk')
    os.makedirs(real, exist_ok=True)
    room = maxgb * 1e9 if maxgb else None; res = []
    taken_by = [tuple(x) for x in st['others']]                      # clusters of the other files, for files in several pieces
    for x in st['files']:
        if x['sure'] or x['state'] == 'fits': taken_by += [(a, a + n, x['first']) for a, n in x['runs']]
    taken_by += [(a, a + n, 0) for a, n in st['used']]; taken_by.sort(); starts = [a for a, _, _ in taken_by]
    longest = max((b - a for a, b, _ in taken_by), default=0)
    def foreign(c, me):
        i = bisect.bisect_right(starts, c) - 1
        while i >= 0 and starts[i] + longest > c:
            a, b, f = taken_by[i]
            if a <= c < b and f != me: return b
            i -= 1
    for x in files:
        if x.get('done'): continue
        if room is not None and x['size'] > room and res: break
        d = os.path.join(real, *[p for p in x['folder'].split('/') if p not in ('', '.', '..')]); os.makedirs(d, exist_ok=True)
        name = x['name'].replace('/', '_'); p = os.path.join(d, name); i = 2
        while os.path.exists(p): p = os.path.join(d, '%s_%d.%s' % (name.rsplit('.', 1)[0], i, name.rsplit('.', 1)[-1])); i += 1
        def save(runs):
            left = x['size']
            with open(p, 'wb') as f:
                for a, n in runs:
                    o = 0
                    while o < n * g.cs and left > 0:
                        b = dev.read(g.off(a) + o, min(4 << 20, n * g.cs - o, left))
                        if not b: break
                        f.write(b); o += len(b); left -= len(b)
        try:
            save(x['runs']); bad = check(p, x['kind'])
            if bad and not x['sure']:                                # maybe written around other files
                need = -(-x['size'] // g.cs); c = x['first']; got = []
                while len(got) < need and g.ok(c):
                    j = foreign(c, x['first']) if got else None
                    if j: c = j; continue
                    got.append(c); c += 1
                other = ranges(got)
                if other != x['runs']:
                    save(other); b2 = check(p, x['kind'])
                    if b2: save(x['runs'])
                    else: bad = ''; x['runs'] = other; x['how'] += ', in %d pieces' % len(other)
        except OSError as e: sys.exit('could not write %s: %s' % (p, e))
        if x['time']: os.utime(p, (x['time'], x['time']))
        x['done'] = os.path.relpath(p, real); x['check'] = bad or 'ok'; res.append(x)
        if room is not None: room -= x['size']
        if bad: say('  %s: %s' % (x['done'], bad))
        json.dump(st, open(statepath + '.new', 'w')); os.replace(statepath + '.new', statepath)
    ok = sum(x['check'] == 'ok' for x in res); say('%d files copied, %d of them checked and whole, %d damaged; %d still to copy' % (len(res), ok, len(res) - ok, sum(not x.get('done') for x in files)))


def main(a):
    def opt(n, d=None):
        if n in a: i = a.index(n); v = a[i + 1]; del a[i:i + 2]; return v
        return d
    allof = '--all' in a; a = [x for x in a if x != '--all']; since, gb, kinds, th = opt('--since'), opt('--max-gb'), opt('--kind'), int(opt('--threads', 8)); kinds = kinds and set(kinds.split(','))
    if len(a) == 3 and a[0] == 'scan': return scan(a[1], a[2], th, everything=allof)
    if len(a) == 2 and a[0] == 'list': st = json.load(open(a[1])); return show(st, pick(st, since, kinds))
    if len(a) == 4 and a[0] == 'extract': st = json.load(open(a[2])); return extract(a[1], a[2], a[3], pick(st, since, kinds), st, float(gb) if gb else None)
    sys.exit(__doc__)

if __name__ == '__main__': main(sys.argv[1:])
