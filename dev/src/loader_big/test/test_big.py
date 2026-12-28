"""test_big.py : the 48-mod loader against Sony's real 4.04 menu code (Unicorn). Uses the harness of the original test.
Usage: re_venv/bin/python dev/src/loader_big/test/test_big.py [CORE.bin] ; needs build/upstream (mlv2.req, Hello*.mod) and fw404/lib."""
import os, struct, sys, time
L = os.path.expanduser('~/a7iii-lab'); H = L + '/dev/src/loader_big'; UP = H + '/build/upstream'
CORE_FILE = sys.argv[1] if len(sys.argv) > 1 else H + '/build/core.bin'
src = open(L + '/ext/prism/tools/native_camera/mlv2/test_mlv2_ilce7m3_unicorn.py').read()
sys.argv = ['x', UP, L + '/fw404/lib']
G = {'__name__': 'harness'}; exec(compile(src[:src.index('# ---- 1. menu opens')], 'harness', 'exec'), G)
Base, A, uc = G['Cam'], G['A'], G['uc']; MENU, VB, RF, OI, ROWS, STRIDE, LABEL, VALUE, TITLE, TB = (G[k] for k in ('MENU', 'VB', 'RF', 'OI', 'ROWS', 'STRIDE', 'LABEL', 'VALUE', 'TITLE', 'TB'))
CORE = open(CORE_FILE, 'rb').read(); PAGE = MENU + 0x1D4; bad = []
MODS, REC, NMAX = 0xB84, 0x650, 48


def ok(c, m):
    print(('ok   ' if c else 'FAIL ') + m, flush=True)
    if not c: bad.append(m)


def fnv(b):
    h = 0x811C9DC5
    for x in b: h = (h ^ x) * 0x01000193 & 0xFFFFFFFF
    return h


# on()/off(): keep r0, r1, r4 and a count in the code itself (its memory is writable)
#   adr r2,data ; ldr r3,[r2,#12] ; adds r3,#1 ; str r3,[r2,#12] ; str r0,[r2] ; str r1,[r2,#4] ; str r4,[r2,#8] ; movs r4,#0 ... no: r4 is callee-saved, leave it ; bx lr
CODE = struct.pack('<8H', 0xA203, 0x68D3, 0x3301, 0x60D3, 0x6010, 0x6051, 0x6094, 0x4770) + bytes(16)


def mod(name, flags=0, items=None, extra=b''):
    code = CODE + extra; code += bytes(-len(code) % 4); bss = 0; tail = b''
    if items:
        flags |= 32; bss = 32
        tail = None
    b = struct.pack('<3I', 0x444F4D53, 2, flags) + name.encode().ljust(32, b'\0') + struct.pack('<6I', len(code), fnv(code), bss, 1, 1, 0)
    return b + code


class Cam(Base):
    def __init__(s, files, core=CORE, **k):
        s.stat, s.opened, s.ncode = {}, [], 0
        super().__init__(files, core=core, **k)
        for i, f in enumerate(files): s.stat[f] = [1000 + i, 5]

    def syscall(s, m, intno, x):
        r = [m.reg_read(getattr(A, f'UC_ARM_REG_R{i}')) for i in range(8)]
        out = lambda v: m.reg_write(A.UC_ARM_REG_R0, v & 0xFFFFFFFF)
        if r[7] == 195:
            p = s.cstr(r[0])
            if p not in s.files: return out(-2)
            ino, t = s.stat.get(p, [1, 1]); b = bytearray(104)
            struct.pack_into('<Q', b, 48, len(s.files[p])); struct.pack_into('<2I', b, 80, t, 7); struct.pack_into('<Q', b, 96, ino); m.mem_write(r[1], bytes(b)); return out(0)
        if r[7] == 91: return out(0)
        if r[7] == 217:                                  # a real directory listing in pieces that fit the buffer, with folders
            f = s.fds.get(r[0]); d = f[0].rstrip('/') + '/'; names = {}
            for k in s.files:
                if k.startswith(d):
                    a, _, rest = k[len(d):].partition('/'); names[a] = 4 if rest else 8
            L_ = [('.', 4), ('..', 4)] + sorted(names.items()); blob = b''
            while f[1] < len(L_):
                nm, ty = L_[f[1]]; b = nm.encode() + b'\0'; rl = (19 + len(b) + 7) & ~7
                if len(blob) + rl > r[2]: break
                blob += struct.pack('<QqHB', f[1] + 1, f[1] + 1, rl, ty) + b + bytes(rl - 19 - len(b)); f[1] += 1
            m.mem_write(r[1], blob); return out(len(blob))
        if r[7] == 5:
            p = s.cstr(r[0]); s.opened.append(p)
            if any(k.startswith(p.rstrip('/') + '/') for k in s.files) and p not in s.files:
                s.fds[s.nfd] = [p, 0]; s.nfd += 1; return out(s.nfd - 1)
        super().syscall(m, intno, x)

    def open_menu(s):
        G['set_root_resume'](s); n = len(s.opened); s.call(VB + 0x5828C8, MENU, s.root)
        s.ctx = [s.u32(TB + 0x2800 + o) for o in range(0, 0x100, 4)]
        return s.opened[n:]

    def C(s):                                            # the block, found through its magic in the mmap area
        for a in range(G['MMAP0'], s.mm, 0x1000):
            try:
                if s.m.mem_read(a, 4) == b'2CTX' and s.u32(a + 4) == 0x4C00007: return a
            except uc.UcError: pass

    def rec(s, i): return s.C() + MODS + REC * i
    def name(s, i): return s.cstr(s.rec(i))
    def on(s, i): return s.m.mem_read(s.rec(i) + 0x8D, 1)[0]
    def err(s, i): return s.m.mem_read(s.rec(i) + 0x8E, 1)[0]
    def count(s): return s.u32(s.C() + 8)
    def tab(s): return s.u32(s.u32(s.root + 4) + 24)
    def npages(s): return s.u32(s.tab() + 8)
    def leaf_at(s, p, r): return s.u32(s.u32(s.u32(s.u32(s.tab() + 4) + 4 * p) + 4) + 4 * r)
    def rows(s, p): return s.u32(s.u32(s.u32(s.tab() + 4) + 4 * p) + 8)
    def draw(s, p, r=0):
        s.m.mem_write(PAGE, struct.pack('<3I', 7, p + 1, r)); G['refresh_resume'](s); s.texts.clear(); s.call(VB + RF, MENU, 0)
        t = dict(s.texts); return [(t.get(ROWS + i * STRIDE + LABEL), t.get(ROWS + i * STRIDE + VALUE)) for i in range(6)]
    def enter(s, p, r): s.texts.clear(); return s.call(VB + OI, MENU, s.leaf_at(p, r))
    def data(s, i): return struct.unpack('<4I', s.m.mem_read(s.u32(s.rec(i) + 0x9C) + 16, 16))


def files(n, w='Mod', **k): return {f'/tmp_bt/mods/M{i:02d}.mod': mod(f'{w} {i:02d}', **k) for i in range(n)}      # the loader sorts by name


SEL = 24                                              # Node.selected_idx
t0 = time.time()
# 1 -- the layout, 48 mods, 8 pages
c = Cam(files(48)); o1 = c.open_menu()
ok(c.count() == 48 and c.npages() == 8 and [c.rows(p) for p in range(8)] == [6] * 8, f'48 mods on {c.npages()} pages of 6')
seen = [c.draw(p) for p in range(8)]
ok([x for pg in seen for x in pg] == [(f'Mod {i:02d}', 'OFF') for i in range(48)], 'every page shows its six names, all OFF')
# 2 -- every one of the 48 can be switched ON, all at once, with r4 = its record; and OFF
good = True
for i in range(48):
    p, r = divmod(i, 6); c.m.mem_write(PAGE, struct.pack('<3I', 7, p + 1, r)); c.enter(p, r); d = c.data(i)
    good &= c.on(i) == 1 and d[0] == 1 and d[1] == 1 and d[2] == c.rec(i) and d[3] == 1 and (ROWS + r * STRIDE + VALUE, 'ON') in c.texts
ok(good and sum(c.on(i) for i in range(48)) == 48, 'all 48 ON at the same time; on() got r0 = r1 = 1 and r4 = its own record, its row reads ON')
ok(len({c.u32(c.rec(i) + 0x9C) for i in range(48)}) == 48, 'each has memory of its own')
ok(c.draw(7) == [(f'Mod {i:02d}', 'ON') for i in range(42, 48)], 'page 8 reads ON six times')
# 3 -- opened again without a change: no .mod file is read
o2 = c.open_menu(); n1, n2 = (sum(x.endswith('.mod') for x in o) for o in (o1, o2))
ok(n1 == 48 and n2 == 0 and sum(c.on(i) for i in range(48)) == 48, f'second opening of the menu reads {n2} mod files (first: {n1}); all still ON')
good = True
for i in range(48):
    p, r = divmod(i, 6); c.m.mem_write(PAGE, struct.pack('<3I', 7, p + 1, r)); c.enter(p, r); d = c.data(i); good &= c.on(i) == 0 and d[0] == 0 and d[1] == 0 and d[2] == c.rec(i) and d[3] == 2
ok(good, 'all 48 OFF again; off() got r0 = r1 = 0 and r4 = its record')
# 4 -- a changed file is seen: new time, new size, new file, removed file
f = '/tmp_bt/mods/M20.mod'; c.m.mem_write(PAGE, struct.pack('<3I', 7, 4, 2)); c.enter(3, 2); c.files[f] = mod('Mod 20', extra=b'\0\xbf\0\xbf'); c.stat[f][1] += 1; o = c.open_menu()
ok(sum(x.endswith('.mod') for x in o) == 48 and c.m.mem_read(c.rec([c.name(i) for i in range(48)].index('Mod 20')) + 0x92, 1)[0] == 1 and sum(c.on(i) for i in range(48)) == 1, 'a rewritten file: everything read again, the running mod is marked as changed and stays ON')
del c.files['/tmp_bt/mods/M05.mod']; c.open_menu(); ok(c.count() == 47 and c.npages() == 8 and c.rows(7) == 5, 'a removed file: 47 mods, last page has 5')
c.files['/tmp_bt/mods/M05.mod'] = mod('Mod 05'); c.stat['/tmp_bt/mods/M05.mod'] = [77, 9]; c.open_menu(); ok(c.count() == 48, 'and back: 48')
c.stat['/tmp_bt/mods/M05.mod'][1] = 10; ok(sum(x.endswith('.mod') for x in c.open_menu()) == 48, 'same size, other time: read again')
# 5 -- too many files, long names, page counts
c = Cam(files(60)); c.open_menu(); end = c.C() + 0x3B000 - 0x100
ok(c.count() == 48 and c.npages() == 8, f'60 files: 48 are listed'); ok(sum(x.endswith('.mod') for x in c.open_menu()) == 0, 'and the 60 are not read again either')
for n in (1, 6, 7, 12, 13, 17, 18, 19, 47):
    c = Cam(files(n)); c.open_menu(); w = [min(6, n - 6 * p) for p in range((n + 5) // 6)]
    ok(c.npages() == len(w) and [c.rows(p) for p in range(len(w))] == w, f'{n} mods: pages {w}')
c = Cam({**files(3), '/tmp_bt/mods/' + 'x' * 70 + '.mod': mod('Too long'), '/tmp_bt/mods/' + 'y' * 62 + '.mod': mod('Just fits')}); c.open_menu()
ok(sorted(c.name(i) for i in range(c.count())) == ['Just fits', 'Mod 00', 'Mod 01', 'Mod 02'], 'a path of 80 characters or more is skipped, 79 works')
# 6 -- auto-ON at the first appearance only
c = Cam({**files(2), '/tmp_bt/mods/Z.mod': mod('Auto', flags=8)}); c.open_menu(); i = [c.name(k) for k in range(3)].index('Auto'); a1 = c.on(i); c.enter(*divmod(i, 6)); a2 = c.on(i); c.open_menu()
ok((a1, a2, c.on(i)) == (1, 0, 0), 'a mod with the auto-ON mark comes up ON once, stays OFF after the user switched it off')
# 7 -- a settings page deep in the list: Back returns to page 8, row 5
opt = open(UP + '/HelloOptions.mod', 'rb').read(); c = Cam({**files(46, 'Abc'), '/tmp_bt/mods/N.mod': opt}, libobj=True); c.open_menu(); G['refresh_resume'](c); i = [c.name(k) for k in range(47)].index('Hello Options'); p, r = divmod(i, 6)
c.m.mem_write(PAGE, struct.pack('<3I', 7, p + 1, r)); c.enter(p, r); sub = [t for _, t in c.texts]
ok((p, r) == (7, 4) and '< Back' in sub and 'Mod Status' in sub and c.npages() == 1 and struct.unpack('<2I', c.m.mem_read(PAGE + 4, 8)) == (1, 1), 'settings page of number 47 opens on line "Mod Status"')
c.enter(0, 1); c.enter(0, 3); c.enter(0, 0)
ok(struct.unpack('<2I', c.m.mem_read(PAGE + 4, 8)) == (8, 4) and c.npages() == 8 and c.on(i) == 1 and (TITLE, 'Mods') in c.texts, 'Back: page 8, line 5, the mod is ON')
ok(c.draw(7, 4)[4] == ('Hello Options', 'ON >'), 'its row reads "ON >"')
# 7b -- the menu opens on the line that was used last
sel = lambda n: struct.unpack('<i', c.m.mem_read(n + SEL, 4))[0]
focus = lambda: (sel(c.tab()), [sel(c.u32(c.u32(c.tab() + 4) + 4 * p)) for p in range(c.npages())])
c = Cam(files(24)); c.open_menu(); G['refresh_resume'](c); ok(focus() == (1, [1] * 4), 'nothing used yet: page 1, line 1')
c.m.mem_write(PAGE, struct.pack('<3I', 7, 4, 2)); c.enter(3, 2); c.open_menu(); ok(focus() == (4, [1, 1, 1, 3]) and c.on(20) == 1, f'number 21 was switched on: page 4, line 3 {focus()}')
c.files['/tmp_bt/mods/A.mod'] = mod('A new one'); c.open_menu(); ok(focus() == (4, [1, 1, 1, 4, 1]), f'a new mod before it in the list: page 4, line 4 {focus()}')
del c.files['/tmp_bt/mods/M20.mod']; c.open_menu(); ok(focus()[0] == 1 or c.name(21) == 'Mod 20', f'its file is gone: page 1, or still listed while it is ON {focus()}')
c = Cam({**files(3), '/tmp_bt/mods/N1.mod': mod('Mod'), '/tmp_bt/mods/N2.mod': mod('N' * 31), '/tmp_bt/mods/N3.mod': mod('N' * 30)}); c.open_menu(); G['refresh_resume'](c); good = True
for i in range(6): c.m.mem_write(PAGE, struct.pack('<3I', 7, 1, i)); c.enter(0, i); c.open_menu(); good &= focus() == (1, [i + 1])
ok(good, 'names that begin alike, and one of 31 letters, are told apart')
c = Cam({**files(46, 'Abc'), '/tmp_bt/mods/N.mod': opt}, libobj=True); c.open_menu(); G['refresh_resume'](c); c.m.mem_write(PAGE, struct.pack('<3I', 7, 8, 4)); c.enter(7, 4); c.open_menu()
ok(focus() == (8, [1] * 7 + [5]) and c.npages() == 8, f'closed on a settings page: opens on the list, on that mod {focus()}')
# 8 -- another loader's memory is not taken over while it holds mods
def other(count, ver):
    c = Cam(files(2)); c.m.mem_map(0x60000000, 0x40000); c.m.mem_write(0x60000000, struct.pack('<4s3I', b'2CTX', ver, count, 1))
    st = next(a for a in range(TB + 0x2800, TB + 0x3000, 4) if c.m.mem_read(a, 4) == struct.pack('<I', G['shim_magic'])) if 'shim_magic' in G else None
    return c, st
# 9 -- a hook goes in over a bridge and out again; the code of a mod is never written over itself (a thread may still be inside)
class CamB(Cam):
    """With a hole between code and data of libObj.so for the bridge page, two threads in /proc/self/task and a record of what the loader writes where."""
    def __init__(s, files, **k):
        super().__init__(files, libobj=True, **k); s.kernel, s.unmapped, s.own = [], [], []
        m0 = s.files['/proc/self/maps'].decode().split('\n', 1); s.files['/proc/self/maps'] = (m0[0] + f'\n{G["OB"] + 0x11F6000:08x}-{G["OB"] + 0x11FD000:08x} ---p 011f6000 fc:0f 2111       /usr/lib/libObj.so\n' + m0[1]).encode()
        for tid in (1201, 1202): s.files[f'/proc/self/task/{tid}/stat'] = (f'{tid} (Ev) x) S ' + '1 ' * 26 + '1073746484 0 0 0\n').encode()
        s.m.hook_add(uc.UC_HOOK_MEM_WRITE, lambda m, a, addr, size, v, _: s.own.append((addr, size)))
    def syscall(s, m, intno, x):
        r = [m.reg_read(getattr(A, f'UC_ARM_REG_R{i}')) for i in range(8)]
        if r[7] == 192 and r[3] & 0x10: m.mem_map(r[0], 0x1000); return
        if r[7] == 162: return m.reg_write(A.UC_ARM_REG_R0, 0)
        if r[7] == 3: s.kernel.append((r[1], r[2]))
        if r[7] == 91: s.unmapped.append((r[0], r[1]))
        super().syscall(m, intno, x)
    def written(s, lo, n): return sum(a < lo + n and lo < a + k for a, k in s.own + s.kernel)


AT, STOCK = G['OB'] + 0x863F40, bytes.fromhex('2de9f04184b0044602af0846')             # 12 bytes in a page of libObj.so that the harness has mapped
def hooked(name, code): return struct.pack('<3I', 0x444F4D53, 2, 0) + name.encode().ljust(32, b'\0') + struct.pack('<6I', len(code), fnv(code), 64, 1, 1, 1) + \
    struct.pack('<IBB2x16s16s', AT, 12, 8, STOCK, bytes.fromhex('dff804f000bf00bf') + struct.pack('<I', 5)) + code
one, two = b'\x70\x47\x00\xbf' * 40, b'\x70\x47\xc0\x46' * 40; F = '/tmp_bt/mods/H.mod'
c = CamB({F: hooked('Hooked', one)}); c.m.mem_write(AT, STOCK); c.open_menu(); place = lambda: bytes(c.m.mem_read(AT, 12)); addr = lambda: c.u32(c.rec(0) + 0x9C)
def press(): c.m.mem_write(PAGE, struct.pack('<3I', 7, 1, 0)); c.own.clear(); c.kernel.clear(); c.unmapped.clear(); c.enter(0, 0)
press(); a1 = addr(); jump = bytes.fromhex('dff804f000bf00bf') + struct.pack('<I', a1 + 5); log = c.log()
ok(c.on(0) == 1 and place() == jump and c.u32(c.C() + 0x3A1E8 + 16) == 1 and not any(w in log for w in ('hook_plain', 'hook_blind', 'hook_short', 'tgl_err')), f'ON: the jump to the mod stands in the place, over a bridge ({[l for l in log.split(chr(10)) if l]})')
c.m.mem_write(a1 + len(one), b'\x55' * 64); press(); ok(c.on(0) == 0 and place() == STOCK, "OFF: Sony's 12 bytes are back")
press(); ok(c.on(0) == 1 and addr() == a1 and place() == jump and c.written(a1, len(one)) == 0 and bytes(c.m.mem_read(a1, len(one))) == one, f'second ON: the same copy, not one byte of its code written again ({c.written(a1, len(one))} writes)')
ok(bytes(c.m.mem_read(a1 + len(one), 64)) == bytes(64) and len(c.unmapped) == 1 and c.unmapped[0][0] != a1, 'its data starts at zero, and only the new copy was given back')
press(); c.files[F] = hooked('Hooked', two); c.stat[F][1] += 1; c.open_menu(); press(); a2 = addr()
ok(c.on(0) == 1 and a2 != a1 and place()[8:] == struct.pack('<I', a2 + 5) and bytes(c.m.mem_read(a2, len(two))) == two and bytes(c.m.mem_read(a1, len(one))) == one and c.written(a1, len(one)) == 0 and not c.unmapped, 'a new version of the file gets memory of its own; the old code stays whole for whoever is still in it')
press(); good = c.files[F]; c.files[F] = good[:-4] + b'\0\0\0\0'; press(); ok(c.on(0) == 0 and place() == STOCK and addr() == a2 and c.written(a2, len(two)) == 0, 'a damaged file: stays OFF, nothing written')
c.files[F] = good
# 10 -- the event that closes the menu behind an action mod: MENU; but a mod that looks at events in front of the queue of EventManager::push gets the one
# that the core of the 2026-12-22 pack posts. Film Sims 3D and Recipe Lab wait for it, a real MENU would end their arrow keys.
def act(name, at, flags):
    b = bytearray(mod(name) if at is None else hooked(name, one)); struct.pack_into('<I', b, 8, flags)
    if at is not None: struct.pack_into('<I', b, 68, G['OB'] + G['EV_PUSH'] + at)
    return bytes(b)
for what, at, flags, want in (('without a hook', None, 16, 0x15010112), ('hook at +0x14, as Film Sims 3D', 0x14, 16, 0x15010102), ('hook at +0, as Recipe Lab', 0, 16, 0x15010102),
                              ('hook behind the queue, +0x40', 0x40, 16, 0x15010112), ('hook in front of the function', -0x48, 16, 0x15010112), ('hook at +0, but a mod that stays ON', 0, 0, None)):
    c = CamB({F: act('Act', at, flags)})
    if at is not None: c.m.mem_write(G['OB'] + G['EV_PUSH'] + at, STOCK)
    c.open_menu(); press(); got = [e[2] for e in c.events if e[0] == 'ctor']; n = sum(e[0] == 'push' for e in c.events); press()
    ok(c.log().count('mod_on') == 1 and got == ([want] if want else []) and n == len(got) and sum(e[0] == 'push' for e in c.events) == n and c.on(0) == 0,
       f'{what}: {" ".join(map(hex, got)) or "no event"} after ON, nothing after OFF')
print('     bridges:', [hex(x) for x in struct.unpack('<8I', c.m.mem_read(c.C() + 0x3A1E8, 32))], 'log:', c.log().split()[-12:])
print(f'{len(bad)} failed, {time.time() - t0:.0f} s'); sys.exit(1 if bad else 0)
