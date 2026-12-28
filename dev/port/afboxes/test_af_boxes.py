#!/usr/bin/env python3
"""test_af_boxes.py : the box reader (wifi_sync/af_boxes.c) against Sony's own code.

Sony's functions run in Unicorn (core_emu.py, needs fw404/av-cam.bin) on the memory of the virtual camera (probe/out) plus made-up focus
results and faces. They build the list of green frames; the reader gets exactly that memory and must find the same frames.
No real camera took part.    re_venv/bin/python test_af_boxes.py"""
import ctypes, json, os, pathlib, random, struct, subprocess, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from core_emu import Core, ACC, HEAP, RET, B, L

OUT = HERE / 'probe' / 'out'
FOCUS, SIZE, TABLE, CUR, FRAMES, PLACE, FACES = 0x641dd218, 0x641dd308, 0x70b14540, 0x641dda58, 0x641ea0c4, 0x641de990, 0x645ff220
AREA, FACE, EYE, TRACK = range(4); GREY, GREEN, SEARCH = range(3)
h = lambda *v: struct.pack(f'<{len(v)}H', *v)

class Box(ctypes.Structure): _fields_ = [(n, ctypes.c_uint16) for n in 'xywh'] + [('kind', ctypes.c_uint8), ('state', ctypes.c_uint8)]
class Seen(ctypes.Structure): _fields_ = [('box', Box * 28), ('n', ctypes.c_uint32), ('picture', ctypes.c_uint32)] + [(n, ctypes.c_uint8) for n in ('state', 'still', 'movie', 'how')]
class Clock(ctypes.Structure): _fields_ = [(n, ctypes.c_uint32) for n in ('picture', 'at', 'on')]
READ = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32)

tmp = tempfile.mkdtemp(); lib = f'{tmp}/af.dylib'
subprocess.run(['cc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-fsanitize=undefined', '-fno-sanitize-recover=undefined', '-shared', '-fPIC', '-o', lib, '-I', str(HERE / 'wifi_sync'), os.environ.get('AF_SRC', str(HERE / 'wifi_sync/af_boxes.c'))], check=True)
AF = ctypes.CDLL(lib); AF.af_json.restype = ctypes.c_void_p

c = Core(); c.u.mem_map(0x70b00000, 0x40000)
IDLE = json.loads((OUT / 'p_idle.json').read_text()); acc0 = (OUT / 'p_idle_acc.bin').read_bytes(); table0 = (OUT / 'p_idle_fl.bin').read_bytes()
VT, THIS, SURF, LIST, RECT, COL, FACE_IN, RET2 = (HEAP + 0x1000 * i for i in range(1, 9)); ST = RET + 0x100
asserts = []
def note(c): asserts.append(c.reg(3)); return 0          # Sony's assert only writes a log line and goes on
def fresh():
    """the memory of the virtual camera in P, nothing in focus"""
    c.w(ACC, acc0); c.w(TABLE, table0); c.w(FOCUS, bytes.fromhex(IDLE['focus'])); c.w(SIZE, bytes.fromhex(IDLE['size'])); c.w32(CUR, TABLE)
    c.w(FACES, bytes.fromhex(IDLE['F'])[:0x10c]); c.w(FRAMES, bytes(0x128)); c.w32(FACES, 1000)
    c.w32(THIS, VT); c.w32(VT + 8, ST | 1); c.w(ST, b'\x70\x47'); c.stub[ST] = lambda c: SURF; c.stub[0x63cb846c] = note
    c.w32(SURF + 0x30, 0x11110000); surface(640, 480)
def surface(w, hh): c.w16(SURF + 8, 640, 480, 640, 480, w, hh, 0, 0)
def focus(**k):
    b = bytearray(bytes.fromhex(IDLE['focus']))
    for o, v in k.items(): o = int(o[1:], 16); b[o:o + len(v)] = bytes(v)
    c.w(FOCUS, b)
def sony_frames():
    """Sony's BuildMapGenParam makes the list, its copy goes where Sony's drawing puts it"""
    c.w(LIST, bytes(0x140)); c.call(0x63744090, THIS, ACC, LIST); b = c.r(LIST, 0x128); c.w(FRAMES, b)
    return [struct.unpack_from('<I4HB', b, 0x18 + 16 * i) for i in range(struct.unpack_from('<I', b, 0x14)[0])]
def faces(lst, asp=1, eyes=(), track=None, tasp=1):
    """lst: (x, y, w, h, white?)"""
    b = bytearray(bytes.fromhex(IDLE['F'])[:0x10c]); b[0xf7] = len(lst); b[0xfb] = asp; struct.pack_into('<I', b, 0, 1000)
    for i, (x, y, w, hh, white) in enumerate(lst): struct.pack_into('<4H', b, 8 + 0x18 * i, x, y, w, hh); b[0x18 * i + 0x1c] = 1; b[0x18 * i + 0x17] = white
    for i, e in enumerate(eyes):
        if e: b[0xfe + i] = 1; struct.pack_into('<2H', b, 0x100 + 4 * i, *e)
    if track: struct.pack_into('<4H', b, 0xe8, *track); b[0xf4] = b[0xfa] = 1; b[0xfd] = tasp
    c.w(FACES, b)

asked, fail_at, torn = [], None, 0
def rd(va, to, n):
    global torn
    asked.append((va, n))
    if fail_at is not None and va <= fail_at < va + n: return 0
    b = bytearray(c.r(va, n))
    if torn: torn -= 1; b[n // 2] ^= torn & 0xff or 1
    ctypes.memmove(to, bytes(b), n); return 1
cb = READ(rd)
def look():
    s = Seen(); r = AF.af_look(cb, ctypes.byref(s))
    if not r: return None, s
    return [(b.x, b.y, b.w, b.h, b.kind, b.state) for b in s.box[:s.n]], s
def js(s): b = ctypes.create_string_buffer(960); AF.af_json(b, ctypes.byref(s)); t = b.value.decode(); assert len(t) < 959; return json.loads('{"relay":1' + t + '}')

done = 0
def check(name, ok, *more):
    global done
    if not ok: print('FAILED', name, *more); sys.exit(1)
    done += 1
def near(a, b, tol=3): return len(a) == len(b) and all(abs(p - q) <= tol for p, q in zip(a, b))
T = lambda x, y, w, hh, W, H: tuple(round(v * 1000 / s) for v, s in ((x, W), (y, H), (w, W), (hh, H)))

# 1. the camera core is recognised, and nothing else is
fresh(); check('known', AF.af_known(cb) == 1)
raw = pathlib.Path(L + '/fw404/av-cam.bin').read_bytes()
for at in (0x635c6004, 0x63744093, 0x6376289f, 0x63731b90, 0x63748840, 0x63bd880f):
    c.w(at, bytes([raw[at - B] ^ 1])); check(f'changed code at {at:#x} is refused', AF.af_known(cb) == 0); c.w(at, raw[at - B:at - B + 1])
c.w32(ACC, 0); check('driver not running is refused', AF.af_known(cb) == 0)

# 2. nothing in focus, no faces
fresh(); r, s = look(); check('idle', r == [] and s.state == GREY and js(s)['boxes'] == [] and js(s)['af'] == '', r)

# 3. wide pattern: every single window of the 5 x 5, both lock words of photo mode, the movie one, two surfaces
import re
place = (0, 0, 640, 428)
centre = lambda i: struct.unpack_from('<H', table0, 2 * i)[0], lambda i: struct.unpack_from('<H', table0, 0x286 + 2 * i)[0]
for surf in ((640, 480), (1024, 768), (1280, 960)):
    for lock in (dict(_1=[1]), dict(_1=[4]), dict(_1=[0], _ec=[2])):
        for i in range(25):
            fresh(); surface(*surf); focus(_6=[(1 << i >> 8 * k) & 255 for k in range(4)], **lock); lst = sony_frames(); r, s = look()
            check(f'one window {i} {surf} {lock}', s.state == GREEN and len(r) == 1 and r[0][4:] == (AREA, GREEN) and len([e for e in lst if e[0] != 5]) == 1, r, lst)
            check('its place', near(r[0][:4], T(centre[0](i) - 50, centre[1](i) - 35, 100, 70, 640, 428)), r, centre[0](i), centre[1](i))
n0 = len(asserts); fresh(); focus(_1=[1], _6=[0xff, 0xff, 0xff, 0x01]); lst = sony_frames(); r, s = look(); check('all windows: as many as Sony draws', len(r) == len([e for e in lst if e[0] != 5]) and 1 <= len(r) <= 17, len(r), len(lst))
check('the lamp in the corner is no box', lst[0][0] == 5)
c.w16(PLACE, 0, 0, 640, 480); r, s = look(); check('not even when the picture fills the screen', len(r) == len(lst) - 1, len(r), len(lst))

# 4. the list of the last lock stays in memory: it must not count when the focus is lost
fresh(); focus(_1=[1], _6=[0x80]); sony_frames()
for st, want in ((0, GREY), (2, SEARCH), (3, SEARCH), (5, GREY), (255, GREY)): focus(_1=[st], _6=[0x80]); r, s = look(); check(f'stale list, AfLockState {st}', r == [] and s.state == want, r, s.state)
focus(_1=[0], _ec=[1], _6=[0x80]); r, s = look(); check('movie searching', r == [] and s.state == SEARCH and js(s)['af'] == 'search')

# 5. small free windows (flexible spot, eyes, tracking) through Sony's builder
free = lambda *xy: dict(_1=[1], _46=[len(xy)], _47=[14], _48=[14], _49=[2], _4a=h(640, 428), _50=h(*[v for p in xy for v in p]))
fresh(); focus(**free((320, 214), (100, 300))); sony_frames(); r, s = look()
check('two free windows', len(r) == 2 and near(r[0][:4], T(313, 207, 14, 14, 640, 428)) and near(r[1][:4], T(93, 293, 14, 14, 640, 428)), r)

# 6. faces and eyes; the same coordinates through Sony's own converter for the screen
def sony_faces():
    c.w(FACE_IN, c.r(FACES, 0x10c)); c.w(RECT, bytes(0xd8)); c.w(COL, bytes(0x44)); c.call(0x63740b04, RECT, COL, FACE_IN, ACC, 0); d = c.r(RECT, 0xd8)
    return [struct.unpack_from('<4H', d, 4 + 8 * i) for i in range(12) if struct.unpack_from('<I', d, 0x70 + 8 * i)[0]]
rnd = random.Random(4)
for asp, (W, H) in ((1, (640, 427)), (2, (640, 360)), (3, (480, 480))):
    for _ in range(40):
        w, hh = rnd.randrange(24, 200), rnd.randrange(24, 200); x, y = rnd.randrange(0, W - w), rnd.randrange(0, H - hh)
        fresh(); faces([(x, y, w, hh, 0)], asp); r, s = look(); sy = sony_faces()
        check('one grey face', len(r) == 1 and r[0][4:] == (FACE, GREY) and near(r[0][:4], T(x, y, w, hh, W, H), 2), r)
        # Sony's screen has 480 lines for the whole 3:2 picture; 16:9 stands in its middle
        k, top = (480 / 427, 0) if asp == 1 else (480 / 427, (480 - 360 * 480 / 427) / 2) if asp == 2 else (1, 0); kx = 640 / 480 if asp == 3 else 1
        check('Sony puts it at the same place', len(sy) == 1 and near(sy[0], (x * kx, y * k + top, w * kx, hh * k), 2), sy, (x, y, w, hh), asp)
fresh(); faces([(50, 50, 60, 60, 0), (300, 100, 100, 120, 1), (500, 60, 50, 50, 0)], eyes=((330, 150), (370, 150))); r, s = look()
check('the white face comes first, its eyes after the faces', [b[4] for b in r] == [FACE] * 3 + [EYE] * 2 and near(r[0][:4], T(300, 100, 100, 120, 640, 427)) and near(r[3][:4], T(318, 138, 24, 24, 640, 427)), r)
focus(_1=[3]); r, s = look(); check('searching: the eyes say so', [b[5] for b in r] == [0, 0, 0, SEARCH, SEARCH] and js(s)['af'] == 'search', r)
focus(**free((330, 150))); sony_frames(); r, s = look(); check('green frame on an eye: one box, the eye is in focus', len(r) == 5 and r[3][4:] == (EYE, GREEN) and r[4][4:] == (EYE, GREY) and near(r[3][:4], T(323, 143, 14, 14, 640, 428)), r)
focus(_1=[1], _6=[0x80]); sony_frames(); r, s = look(); check('green area somewhere else stays an area', len(r) == 6 and r[5][4:] == (AREA, GREEN), r)

# 7. tracked object
fresh(); faces([], track=(200, 100, 120, 90)); r, s = look(); check('tracked object', r == [(*T(200, 100, 120, 90, 640, 427), TRACK, GREY)] or near(r[0][:4], T(200, 100, 120, 90, 640, 427)) and r[0][4:] == (TRACK, GREY), r)
faces([], track=(200, 100, 120, 90), tasp=2); r, s = look(); check('tracked object 16:9', near(r[0][:4], T(200, 100, 120, 90, 640, 360)), r)

# 8. nonsense in memory: never a box outside of the picture, never a crash, reads only where allowed
fresh(); faces([(600, 10, 100, 50, 0), (10, 400, 50, 50, 0)]); r, s = look(); check('faces that leave the picture are dropped (as Sony does)', r == [], r)
fresh(); faces([(0, 0, 0, 0, 0)], eyes=((0, 0), (65535, 3))); r, s = look(); check('empty face, eyes nowhere', r == [], r)
fresh(); faces([(1, 1, 9, 9, 0)] * 8); c.w(FACES + 0xf7, [9]); check('nine faces are refused', look()[0] is None)
fresh(); c.w32(0x641dffac, 0); faces([(50, 50, 60, 60, 0)]); r, s = look(); check('no focus result yet: faces only', len(r) == 1 and s.state == GREY, r)
focus(_1=[1], _6=[0x80]); sony_frames()
for p in (0x641dd21c, 0xffffffff, 0x70b14540): c.w32(0x641dffac, p); r, s = look(); check('pointer to somewhere else is not followed', len(r) == 1 and s.state == GREY)
fresh(); focus(_1=[1], _6=[0x80]); sony_frames(); check('one green frame', len(look()[0]) == 1)
for n in (18, 255, 0x80000000, 0xffffffff): c.w32(FRAMES + 0x14, n); check(f'a list of {n} is refused', look()[0] == [])
A, BB = range(0x641dd000, 0x641eb000), range(0x645ff000, 0x64600000)
for n in range(3000):
    fresh() if n % 50 == 0 else None
    c.w(FACES, rnd.randbytes(0x10c)); c.w(FOCUS, rnd.randbytes(0xf0)); c.w(FRAMES, rnd.randbytes(0x128)); c.w(PLACE, rnd.randbytes(8))
    if n % 2: c.w(FACES + 0xf7, [rnd.randrange(9)]); c.w(FACES + 0xfb, [rnd.randrange(4)]); c.w(FOCUS + 1, [1]); c.w32(FRAMES + 0x14, rnd.randrange(18)); c.w16(FRAMES + 0x10, rnd.choice((640, 1024, 3200)), rnd.choice((480, 768, 3200))); c.w16(PLACE, 0, 0, 640, 428)
    if n % 4 == 1:
        for i in range(17): c.w32(FRAMES + 0x18 + 16 * i, rnd.randrange(8)); c.w(FRAMES + 0x24 + 16 * i, [1])
        for i in range(8): c.w(FACES + 0x1c + 0x18 * i, [1]); c.w16(FACES + 8 + 0x18 * i, *[rnd.randrange(300) for _ in range(4)])
    del asked[:]; r, s = look()
    check('reads stay inside the two places', all(va in A and va + k - 1 in A or va in BB and va + k - 1 in BB for va, k in asked))
    if r is None: continue
    check('boxes stay inside the picture', all(w >= 1 and hh >= 1 and x + w <= 1000 and y + hh <= 1000 and k < 4 and st < 3 for x, y, w, hh, k, st in r) and len(r) <= 28, r); js(s)
worst = Seen(); worst.n = 28; worst.state = SEARCH; worst.still = worst.movie = worst.how = 255
for b in worst.box: b.x = b.y = b.w = b.h = 1000; b.kind = 3; b.state = 2
check('longest answer fits', len(js(worst)['boxes']) == 28)

# 9. the core writes while we read; a read fails
fresh(); faces([(50, 50, 60, 60, 0)]); torn = 3; r, s = look(); check('torn copy is read again', r is not None and len(r) == 1, r)
torn = 1000; r, s = look(); check('never steady: no answer', r is None); torn = 0
fail_at = FACES; check('faces cannot be read: no answer', look()[0] is None); fail_at = FRAMES; focus(_1=[1], _6=[0x80]); r, s = look(); check('green list cannot be read: faces stay', len(r) == 1); fail_at = None

# 10. the picture counter stands still: menu, playback, standby
k = Clock(); f = lambda p, t: AF.af_fresh(ctypes.byref(k), p, t)
check('fresh', f(5, 100) and f(5, 700) and not f(5, 900) and not f(5, 5000) and f(6, 5100) and f(6, 5700) and not f(6, 5801))
k = Clock(); check('clock runs over', f(1, 0xffffff00) and f(1, 0x00000100) and not f(1, 0x00000300))
print(f'test_af_boxes: {done} checks passed; Sony wrote {len(asserts)} assert lines (more than 16 windows at once)')
