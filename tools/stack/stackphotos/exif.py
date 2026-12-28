"""Reads the shooting data of ARW, JPEG and TIFF files, and packs it again for the finished pictures.

Written from the TIFF 6.0 and Exif descriptions. The Sony fields (drive mode, position in a bracket or burst, focus
mode, exact shutter time) follow the public tag tables at https://exiftool.org/TagNames/Sony.html.
"""
import datetime
import mmap
import os
import struct
from dataclasses import dataclass, field

SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}
_ITEM = {3: 2, 8: 2, 4: 4, 9: 4, 11: 4, 13: 4, 5: 4, 10: 4, 12: 8}          # bytes that swap together
_plain = {(i * i * i) % 249: i for i in range(249)}
SONY_PLAIN = bytes(_plain.get(i, i) for i in range(256))                     # Sony scrambles 0x94xx with x^3 mod 249

KEEP0 = (270, 271, 272, 306, 315, 33432)                                     # picture data copied from the main folder
DROP_EXIF = {0x927c, 0xa005, 0xa001, 0xa002, 0xa003, 0x9101, 0x9102, 0xa000, 0xa20e, 0xa20f, 0xa210, 0x9286}


def read_dir(b, off, base, e):
    """One TIFF directory: {tag: (type, count, position, bytes)}, plus the offset of the next one."""
    n = struct.unpack_from(e + 'H', b, base + off)[0]
    if n > 2000 or base + off + 2 + 12 * n > len(b):
        raise ValueError('bad directory')
    tags = {}
    for i in range(n):
        p = base + off + 2 + 12 * i
        t, ty, c = struct.unpack_from(e + 'HHI', b, p)
        size = SIZE.get(ty, 1) * c
        q = p + 8 if size <= 4 else base + struct.unpack_from(e + 'I', b, p + 8)[0]
        if q + size <= len(b):
            tags[t] = (ty, c, q, size)
    p = base + off + 2 + 12 * n
    return tags, struct.unpack_from(e + 'I', b, p)[0] if p + 4 <= len(b) else 0


def value(b, tag, e):
    """The value of a tag as text, a number or a tuple of numbers."""
    ty, c, p, size = tag
    if ty == 2:
        return bytes(b[p:p + size]).split(b'\0')[0].decode('utf-8', 'replace').strip()
    if ty in (5, 10):
        v = struct.unpack_from(e + '%d%s' % (2 * c, 'I' if ty == 5 else 'i'), b, p)
        out = tuple(v[i] / v[i + 1] if v[i + 1] else 0.0 for i in range(0, 2 * c, 2))
    else:
        code = {1: 'B', 3: 'H', 4: 'I', 6: 'b', 7: 'B', 8: 'h', 9: 'i', 11: 'f', 12: 'd', 13: 'I'}.get(ty)
        if not code:
            return None
        out = struct.unpack_from(e + '%d%s' % (c, code), b, p)
    return out[0] if len(out) == 1 else out


def _raw(b, tag, e):
    """A tag as (type, count, little-endian bytes)."""
    ty, c, p, size = tag
    d = bytes(b[p:p + size])
    n = _ITEM.get(ty)
    if n and e == '>':
        d = b''.join(d[i:i + n][::-1] for i in range(0, len(d), n))
    return ty, c, d


@dataclass
class Shot:
    """What is known about one photo before its pixels are read."""
    path: str
    kind: str = ''                 # raw, jpeg, tiff
    width: int = 0
    height: int = 0
    camera: str = ''
    lens: str = ''
    taken: datetime.datetime = None
    shutter: float = 0.0           # seconds, as exact as the file allows
    shutter_text: str = ''
    aperture: float = 0.0
    iso: float = 0.0
    bias: float = 0.0
    focal: float = 0.0
    orientation: int = 1
    drive: str = ''                # bracket, burst, other bracket, single, or empty when not stated
    seq: int = 0                   # position in the bracket or burst, from 1
    seq_len: int = 0
    manual_focus: bool = False
    focus_pos: int = -1
    adobe_rgb: bool = False
    tags: dict = field(default_factory=dict)       # 0: main, 1: Exif, 2: GPS -> {tag: (type, count, bytes)}

    @property
    def name(self):
        return os.path.basename(self.path)

    @property
    def stem(self):
        return os.path.splitext(self.name)[0]

    @property
    def exposure(self):
        """Light gathered times amplification; doubles with every stop."""
        if not self.shutter:
            return 0.0
        return self.shutter * (self.iso or 100) / (self.aperture or 1.0) ** 2


RAW = ('.arw', '.sr2', '.srf', '.dng', '.nef', '.cr2', '.cr3', '.raf', '.orf', '.rw2', '.pef')
JPEG = ('.jpg', '.jpeg')
TIFF = ('.tif', '.tiff')
ALL = RAW + JPEG + TIFF


def _jpeg_parts(b):
    """Finds the Exif block and the picture size of a JPEG."""
    p, exif, size = 2, None, (0, 0)
    while p + 4 < len(b) and b[p] == 0xff:
        m = b[p + 1]
        if m == 0xff:
            p += 1
            continue
        if m == 0xda or m == 0xd9:
            break
        n = struct.unpack_from('>H', b, p + 2)[0]
        if m == 0xe1 and bytes(b[p + 4:p + 10]) == b'Exif\0\0' and exif is None:
            exif = (p + 10, n - 8)
        if m in (0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb):
            h, w = struct.unpack_from('>HH', b, p + 5)
            size = (w, h)
        p += 2 + n
    return exif, size


def _sony(b, base, e, note, s):
    """Drive mode, place in the series, focus mode and exact shutter time from Sony's own block."""
    off = note[2] - base
    if bytes(b[note[2]:note[2] + 4]) == b'SONY':
        off += 12
    m, _ = read_dir(b, off, base, e)

    def block(tag, need):
        if tag in m and m[tag][3] >= need:
            return bytes(b[m[tag][2]:m[tag][2] + m[tag][3]]).translate(SONY_PLAIN)
        return None
    known = any(k in s.camera for k in ('ILCE-7M3', 'ILCE-7RM3', 'ILCE-7RM2', 'ILCE-7M2', 'ILCE-9', 'ILCE-6'))
    if not known:
        return
    d = block(0x9400, 31)
    if d:
        rel = d[9]
        shot = struct.unpack_from('<I', d, 18)[0]
        s.drive = {0: 'single', 1: 'burst', 2: 'bracket', 23: 'bracket', 3: 'other bracket', 5: 'burst', 17: 'burst',
                   19: 'burst', 26: 'burst'}.get(rel, '')
        s.seq = shot if 0 < shot < 100000 else 0
        s.seq_len = d[22] if d[22] <= 16 else 0
    d = block(0x9402, 46)
    if d:
        s.manual_focus = (d[22] & 0x7f) == 0
        s.focus_pos = d[45]
    d = block(0x9405, 24)
    if d:
        t = 2.0 ** (16 - struct.unpack_from('<H', d, 14)[0] / 256)
        if s.shutter and 0.7 < t / s.shutter < 1.4:                          # 1/100 on the dial is really 1/101.6
            s.shutter = t


def read(path):
    """Shooting data of one file. Files without any still give a Shot; only unreadable files raise."""
    ext = os.path.splitext(path)[1].lower()
    s = Shot(path, 'raw' if ext in RAW else 'jpeg' if ext in JPEG else 'tiff')
    with open(path, 'rb') as f:
        if os.fstat(f.fileno()).st_size < 64:
            raise ValueError('empty file')
        b = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            base = 0
            if bytes(b[:2]) == b'\xff\xd8':
                part, (s.width, s.height) = _jpeg_parts(b)
                if not part:
                    return s
                base = part[0]
            head = bytes(b[base:base + 4])
            if head[:2] not in (b'II', b'MM'):
                return s
            e = '<' if head[:2] == b'II' else '>'
            try:
                _fill(b, base, e, s)
            except (ValueError, struct.error, IndexError):
                pass                                                         # odd or damaged data: use what was found
        finally:
            b.close()
    return s


def _fill(b, base, e, s):
    main, _ = read_dir(b, struct.unpack_from(e + 'I', b, base + 4)[0], base, e)

    def get(d, t, default=None):
        try:
            return value(b, d[t], e) if t in d else default
        except struct.error:
            return default

    def num(d, t, default=0.0):
        v = get(d, t, default)
        v = v[0] if isinstance(v, tuple) else v
        return v if isinstance(v, (int, float)) else default
    s.camera = str(get(main, 272, '') or '')
    s.orientation = int(num(main, 274, 1)) or 1
    if s.kind == 'tiff' or (s.kind == 'raw' and not s.width):
        s.width, s.height = int(num(main, 256)), int(num(main, 257))
    s.tags[0] = {t: _raw(b, main[t], e) for t in KEEP0 if t in main}
    ex = {}
    if 34665 in main:
        ex, _ = read_dir(b, int(num(main, 34665)), base, e)
        s.tags[1] = {t: _raw(b, v, e) for t, v in ex.items() if t not in DROP_EXIF and v[3] < 4096}
    if 34853 in main:
        gps, _ = read_dir(b, int(num(main, 34853)), base, e)
        s.tags[2] = {t: _raw(b, v, e) for t, v in gps.items() if v[3] < 4096}
    s.shutter = float(num(ex, 0x829a))
    if s.shutter:
        s.shutter_text = '%g s' % round(s.shutter, 1) if s.shutter >= 0.35 else '1/%d s' % round(1 / s.shutter)
    s.aperture = float(num(ex, 0x829d))
    s.iso = float(num(ex, 0x8832) or num(ex, 0x8827))
    s.bias = float(num(ex, 0x9204))
    s.focal = float(num(ex, 0x920a))
    s.lens = str(get(ex, 0xa434, '') or '')
    s.adobe_rgb = int(num(ex, 0xa001, 1)) == 65535 or s.name.startswith('_')
    if s.kind == 'raw' or not s.width:
        s.width, s.height = int(num(ex, 0xa002, s.width)), int(num(ex, 0xa003, s.height))
    t = get(ex, 0x9003) or get(ex, 0x9004) or get(main, 306)
    if t:
        try:
            s.taken = datetime.datetime.strptime(t[:19], '%Y:%m:%d %H:%M:%S')
            sub = str(get(ex, 0x9291, '') or '').strip()
            if sub.isdigit():
                s.taken += datetime.timedelta(seconds=float('0.' + sub))
        except ValueError:
            pass
    if 0x927c in ex and 'SONY' in str(get(main, 271, '')).upper():
        try:
            _sony(b, base, e, ex[0x927c], s)
        except (ValueError, struct.error, IndexError):
            pass


# ---- writing ---------------------------------------------------------------------------------------------------------

def _text(t):
    d = t.encode('utf-8') + b'\0'
    return 2, len(d), d


def pack_dir(tags, at, nxt=0):
    """A directory for file position `at`; big values follow it. Returns bytes of even length."""
    n = len(tags)
    head = [struct.pack('<H', n)]
    extra = b''
    free = at + 2 + 12 * n + 4
    for t in sorted(tags):
        ty, c, d = tags[t]
        if len(d) <= 4:
            head.append(struct.pack('<HHI', t, ty, c) + d.ljust(4, b'\0'))
        else:
            head.append(struct.pack('<HHII', t, ty, c, free + len(extra)))
            extra += d + b'\0' * (len(d) & 1)
    head.append(struct.pack('<I', nxt))
    return b''.join(head) + extra


def tag_sets(shot, width, height, note, srgb=True):
    """Main, Exif and GPS tags for a finished picture made from `shot` (its pixels are already upright)."""
    from . import __version__
    main = dict(shot.tags.get(0, {}))
    main.pop(270, None)
    main[270] = _text(note)
    main[274] = (3, 1, struct.pack('<H', 1))
    main[305] = _text('stack-photos ' + __version__)
    if 306 not in main and shot.taken:
        main[306] = _text(shot.taken.strftime('%Y:%m:%d %H:%M:%S'))
    ex = dict(shot.tags.get(1, {}))
    ex[0x9000] = (7, 4, b'0232')
    ex[0xa001] = (3, 1, struct.pack('<H', 1 if srgb else 65535))
    ex[0xa002] = (4, 1, struct.pack('<I', width))
    ex[0xa003] = (4, 1, struct.pack('<I', height))
    return main, ex, dict(shot.tags.get(2, {}))


def pack_all(main, ex, gps, at):
    """Main directory with its Exif and GPS sub-directories, starting at file position `at` (even)."""
    main = dict(main)
    main[34665] = (4, 1, b'\0\0\0\0')
    if gps:
        main[34853] = (4, 1, b'\0\0\0\0')
    p1 = at + len(pack_dir(main, at))
    d1 = pack_dir(ex, p1)
    main[34665] = (4, 1, struct.pack('<I', p1))
    d2 = b''
    if gps:
        main[34853] = (4, 1, struct.pack('<I', p1 + len(d1)))
        d2 = pack_dir(gps, p1 + len(d1))
    return pack_dir(main, at) + d1 + d2


def jpeg_block(shot, width, height, note, srgb=True):
    """The Exif block for a JPEG."""
    main, ex, gps = tag_sets(shot, width, height, note, srgb)
    return b'Exif\0\0II*\0' + struct.pack('<I', 8) + pack_all(main, ex, gps, 8)
