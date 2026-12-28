"""load_pack.py PACK_FOLDER : the pack's own core.bin reads the pack's own .mod files, with Sony's real 4.04 menu code (Unicorn).
Auto-on is taken out of a COPY in memory (flag 8), because this harness has none of the libraries the mods work on: this checks reading, listing, options; not switching ON."""
import sys, io, os, tarfile, hashlib, struct
pack = sys.argv[1]; L = '/Users/jovanxin/a7iii-lab'; T = L + '/dev/src/loader_big/test/test_big.py'
t = tarfile.open(pack + '/MLV2.TAR'); get = {m.name.rsplit('/', 1)[-1]: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}
core = get['core.bin']; cf = os.environ['TMPDIR'].rstrip('/') + '/core_%d.bin' % os.getpid(); open(cf, 'wb').write(core)
big = b'lab loader: 48 mods' in core; sys.argv2 = sys.argv[2:]
sys.argv = ['x', cf]; src = open(T).read(); G = {'__name__': 'big'}
exec(compile(src[:src.index('def files(')], 'big', 'exec'), G); os.remove(cf)
Cam = G['Cam']; mods = {n: b for n, b in get.items() if n.endswith('.mod')}
MODS, REC = (0xB84, 0x650) if big else (0x528, 0x644)
def noauto(b): f = struct.unpack_from('<I', b, 8)[0]; return b[:8] + struct.pack('<I', f & ~8) + b[12:]
print('core.bin', hashlib.sha256(core).hexdigest()[:16], '48 places' if big else '16 places', '|', len(mods), 'files')
import re
libs = sorted({x.decode() for b in mods.values() for x in re.findall(rb'[A-Za-z0-9_]+\.so', b)}); print('libraries named by the mods:', libs)
from elftools.elf.elffile import ELFFile
UC = G['uc']; g = G['G']
base = {n: 0x70000000 + 0x02000000 * k for k, n in enumerate(libs)}; base.update({'libObj.so': g['OB'], 'viewUnified2.so': g['VB']})
seg = {n: [(s['p_vaddr'], s['p_memsz'], s['p_offset'], s['p_flags'], s.data()) for s in ELFFile(open(f'{L}/fw404/lib/{n}', 'rb')).iter_segments() if s['p_type'] == 'PT_LOAD'] for n in libs if os.path.exists(f'{L}/fw404/lib/{n}')}
print('not on disk:', [n for n in libs if n not in seg])
pg = lambda x: x & ~0xFFF
maps = ''.join(f"{base[n] + pg(va):08x}-{base[n] + pg(va + sz + 0xFFF):08x} {'r-xp' if fl & 1 else 'rw-p'} {pg(off):08x} fc:0f {2111 + libs.index(n)}       /usr/lib/{n}\n"
               for n in sorted(seg, key=base.get) for va, sz, off, fl, _ in seg[n])
def image(m):
    """the real 4.04 libraries at their live places, one call per free stretch (what the harness has already is left alone)"""
    for n in seg:
        for va, sz, off, fl, d in seg[n]:
            lo, hi = base[n] + pg(va), base[n] + pg(va + sz + 0xFFF); have = sorted((max(x, lo), min(y + 1, hi)) for x, y, _ in m.mem_regions() if x < hi and y >= lo)
            free, at = [], lo
            for x, y in have:
                if x > at: free.append((at, x))
                at = max(at, y)
            if at < hi: free.append((at, hi))
            buf = bytes(va & 0xFFF) + d
            for x, y in free:
                m.mem_map(x, y - x); part = buf[x - lo:y - lo]
                if part: m.mem_write(x, part)
class Cam2(Cam):
    def C(s):
        for a in range(G['G']['MMAP0'], s.mm, 0x1000):
            try:
                if s.m.mem_read(a, 4) == b'2CTX': return a
            except Exception: pass
files = {'/tmp_bt/mods/' + n: noauto(b) for n, b in mods.items()}; files['/proc/self/maps'] = maps.encode()
c = Cam2(files, core=core); image(c.m); c.open_menu()
u = c.u32; C = c.C(); n = u(C + 8); print('version %x' % u(C + 4), 'listed', n, 'pages', c.npages(), 'rows', [c.rows(p) for p in range(c.npages())])
names = {}
for i in range(n):
    r = C + MODS + REC * i; b = lambda o: c.m.mem_read(r + o, 1)[0]; file = c.cstr(r + 0x20).rsplit('/', 1)[-1]; names[file] = (i, b(0x1F4))
    print('  %2d %-18s %-19s %s hooks %d options %d' % (i, c.cstr(r), file, 'ERR' if b(0x8E) else 'ON' if b(0x8D) else 'OFF', b(0x90), b(0x1F4)))
import contextlib
print('switched ON one at a time by the loader itself (auto-on mark set in memory for that one mod only); the code is loaded and its addresses are moved before the mod runs:')
auto = lambda b: noauto(b)[:8] + struct.pack('<I', struct.unpack_from('<I', b, 8)[0] | 8) + b[12:]
for file in sys.argv2 or list(names):
    c = Cam2({**files, '/tmp_bt/mods/' + file: auto(mods[file])}, core=core); c.files['/proc/self/maps'] = maps.encode(); image(c.m); i, opts = names[file]; why = 'ran to its end'
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            c.open_menu()
    except BaseException as e: why = 'stopped in this harness: %s %s' % (type(e).__name__, str(e)[:60])
    u = c.u32; r = c.C() + MODS + REC * i; b = lambda o: c.m.mem_read(r + o, 1)[0]; size, at = u(r + 0x94), u(r + 0x9C)
    raw = mods[file]; hooks = struct.unpack_from('<I', raw, 64)[0]; code = raw[68 + 40 * hooks:][:size]
    if not at: print('  %-19s not loaded, %s | loader log: %s' % (file, why, c.files.get('/tmp_bt/mods/mod_loader.log', b'')[-60:])); continue
    live = bytes(c.m.mem_read(at, size)); d = {}; hit = {v: k for k, v in base.items()}; words = set()
    tail = raw[raw.index(b'RLC1'):] if b'RLC1' in raw else b''
    for o in range(0, size - 3, 4):
        x, y = struct.unpack_from('<I', live, o)[0], struct.unpack_from('<I', code, o)[0]
        if x != y:
            words.add(x); own = [n_ for n_ in seg if base[n_] <= x < base[n_] + max(v + z for v, z, *_ in seg[n_])]; d[own[0] if own else 'other'] = d.get(own[0] if own else 'other', 0) + 1
    print('  %-19s %s | words moved into: %s | %s' % (file, 'ERR' if b(0x8E) else 'ON' if b(0x8D) else 'OFF', d, why))
    if file == 'CinemaHUD.mod': print('      the three words of the patch = live libObj +0x614ca9, +0x614cc1, +0x12f3430:', {base['libObj.so'] + x for x in (0x614CA9, 0x614CC1, 0x12F3430)} <= words)
