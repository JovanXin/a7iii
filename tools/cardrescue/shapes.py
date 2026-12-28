# Learns how the camera lays out its files (sizes, padding, parts), so that a lost file's end can be worked out. Reads only.
import os, struct, sys, collections, random
root = sys.argv[1]; random.seed(3)
def pick(sub, ext, n):
    d = os.path.join(root, sub); fs = sorted(f for f in os.listdir(d) if f.upper().endswith(ext) and not f.startswith('._'))
    return [os.path.join(d, f) for f in random.sample(fs, min(n, len(fs)))]
def jpg_end(b):
    """end of the last picture inside a Sony JPG, from its MPF list"""
    p, last = 2, None
    while p < len(b) and b[p] == 0xFF:
        m, n = b[p + 1], struct.unpack('>H', b[p + 2:p + 4])[0]
        if m == 0xE2 and b[p + 4:p + 8] == b'MPF\0':
            base = p + 8; e = '<' if b[base:base + 2] == b'II' else '>'
            ifd = base + struct.unpack(e + 'I', b[base + 4:base + 8])[0]; cnt = struct.unpack(e + 'H', b[ifd:ifd + 2])[0]
            for i in range(cnt):
                tag, typ, num, val = struct.unpack(e + 'HHII', b[ifd + 2 + 12 * i:ifd + 14 + 12 * i])
                if tag == 0xB002:
                    for k in range(num // 16):
                        at, size, off, _ = struct.unpack(e + 'IIII', b[base + val + 16 * k:base + val + 16 * k + 16])
                        last = max(last or 0, (base + off if off else 0) + size)
            return last, base
        if m == 0xDA: break
        p += 2 + n
    return last, None
c = collections.Counter()
for p in pick('DCIM/100MSDCF', '.JPG', 40):
    b = open(p, 'rb').read(); n = len(b); last, _ = jpg_end(b)
    tail = len(b) - len(b.rstrip(b'\0')); eoi = b.rstrip(b'\0')[-2:] == b'\xff\xd9'
    c['jpg', 'size%32768=' + str(n % 32768), 'mpf' if last else 'no mpf', 'end exact' if last and n - last < 32768 and (last + 32767) // 32768 * 32768 == n else 'end differs %s' % (last and n - last), 'eoi' if eoi else 'no eoi', 'SONY in first 512' if b'SONY' in b[:512] else '-'] += 1
for p in pick('DCIM/100MSDCF', '.ARW', 40):
    n = os.path.getsize(p); f = open(p, 'rb'); h = f.read(262144); end = 0; todo = [struct.unpack('<I', h[4:8])[0]]; seen = set()
    while todo:
        o = todo.pop()
        if not o or o in seen or o + 2 > len(h): continue
        seen.add(o); k = struct.unpack('<H', h[o:o + 2])[0]; t = {}
        for i in range(k):
            tag, typ, num, val = struct.unpack('<HHII', h[o + 2 + 12 * i:o + 14 + 12 * i]); t[tag] = (typ, num, val)
        todo.append(struct.unpack('<I', h[o + 2 + 12 * k:o + 6 + 12 * k])[0])
        if 0x14A in t: todo += [t[0x14A][2]] if t[0x14A][1] == 1 else list(struct.unpack('<%dI' % t[0x14A][1], h[t[0x14A][2]:t[0x14A][2] + 4 * t[0x14A][1]]))
        for a, z in ((0x111, 0x117), (0x201, 0x202)):
            if a in t and z in t and t[a][1] == 1: end = max(end, t[a][2] + t[z][2])
    c['arw', 'size%32768=' + str(n % 32768), 'end differs %d' % (n - end), 'SONY in first 512' if b'SONY' in h[:512] else '-'] += 1
for k, v in c.most_common(): print(v, k)
def boxes(p):
    n = os.path.getsize(p); f = open(p, 'rb'); o = 0; out = []
    while o + 8 <= n:
        f.seek(o); s, t = struct.unpack('>I4s', f.read(8)); big = ''
        if s == 1: s = struct.unpack('>Q', f.read(8))[0]; big = '(64)'
        if s < 8: out.append('bad %d' % s); break
        out.append('%s%s:%d' % (t.decode('latin1'), big, s)); o += s
    return out, n - o
for p in pick('PRIVATE/M4ROOT/CLIP', '.MP4', 6): print(os.path.basename(p), os.path.getsize(p), *boxes(p))
for p in pick('PRIVATE/AVCHD/BDMV/STREAM', '.MTS', 5):
    b = open(p, 'rb').read(192 * 8); n = os.path.getsize(p)
    print(os.path.basename(p), n, 'size%6144=', n % 6144, 'sync', [b[192 * i + 4] == 0x47 for i in range(8)].count(True), 'pids', [hex(struct.unpack('>H', b[192 * i + 5:192 * i + 7])[0]) for i in range(8)])
