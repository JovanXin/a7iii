"""core_diff.py [CORE.bin] : the author's 12 mods under the author's loader and under ours, step by step the same? (Unicorn, camera_sim.py of button_keys)
For every mod, photo and movie mode: ON, every option of every line, OFF, ON, OFF on the MODS page. Compared after every step: what the page shows, the events that were posted, the mods' logs,
which bytes of Sony's libraries and of the camera's memory changed. Open Gate, Full Touch Menu and Fn Tiles need more of the camera than is played here: they say ERR under both loaders,
so for them only the loading and the refusal are compared. Differences by design: a hook is a short jump over a bridge in ours; the mod lies at another address."""
import sys, os, re, struct, multiprocessing as mp; L = '/Users/jovanxin/a7iii-lab'
if len(sys.argv) > 1: os.environ['CORE_BIN'] = sys.argv[1]
sys.argv = ['x']; sys.path.insert(0, L + '/dev/src/button_keys')
import numpy as np, tarfile
from test_button_keys_unicorn import Mod, Cam, AUTHOR_CORE, OBJ, VIEW
HIS = {m.name.split('/')[-1]: t.extractfile(m).read() for t in [tarfile.open(L + '/ext/upstream_main/experimental/final_update_v2/MLV2.TAR')] for m in t.getmembers() if m.name.endswith('.mod')}
SIZE = {'obj': (OBJ, 0x11F6000), 'view': (VIEW, 0x84A000)}

def run(f, movie, ours):
    m = Mod(HIS[f]); raw = m.setup(auto=False).raw if m.smnu > 0 else bytes(bytearray(HIS[f][:8]) + bytes([HIS[f][8] & ~8]) + HIS[f][9:])
    c = Cam({f: raw}, core=None if ours else AUTHOR_CORE.read_bytes(), movie=movie); c.open_menu(); c.close_menu(); c.go(600)
    lib = lambda: {k: np.frombuffer(bytes(c.u.mem_read(a, n)), np.uint8) for k, (a, n) in SIZE.items()}; ram = lambda: {'ram': np.frombuffer(c.ram.raw, np.uint8), **{hex(b): np.frombuffer(p.raw, np.uint8) for b, p in c.regs_pages.items()}}
    l0, r0, out = lib(), ram(), []; hooks = [struct.unpack_from('<IB', m.raw, 68 + 40 * i) for i in range(m.hooks)]
    def note(step):
        l1, r1 = lib(), ram(); base = c.base(m.name); size = m.code_size + m.bss + 0x1000
        own = lambda v: 'own' if base and base <= v < base + size else 'pool' if 0x40000000 <= v < 0x4FF00000 else hex(v)
        logs = [re.sub(r'\b[0-9a-f]{8}\b', lambda x: own(int(x[0], 16)), t) for k in sorted(c.files) if k.endswith('.log') and 'mod_loader' not in k for t in c.files[k].decode(errors='replace').splitlines()]
        ch = {}
        for k in l1:
            d = np.flatnonzero(l1[k] != l0[k])
            if k == 'obj' or k == 'view':
                ref = {'obj': 0x062C0000, 'view': 0x1436C000}[k]
                for at, n in hooks: d = d[(d < at - ref) | (d >= at - ref + n)] if 0 <= at - ref < len(l1[k]) else d
            ch[k] = sorted({int(x) & ~3 for x in d}); ch[k] = [(hex(a), own(struct.unpack_from('<I', l1[k].tobytes()[a:a + 4])[0])) for a in ch[k][:400]]
        for k in r1:
            old = r0.get(k); d = np.flatnonzero(r1[k] != (old if old is not None else 0)); w = sorted({int(x) & ~3 for x in d}); ch[k] = [(hex(a), own(struct.unpack('<I', r1[k][a:a + 4].tobytes())[0])) for a in w[:2000]]
        ho = [bytes(c.u.mem_read(at - (0x062C0000 if at < 0x14000000 else 0x1436C000) + (OBJ if at < 0x14000000 else VIEW), n)) != m.raw[68 + 40 * i + 8:68 + 40 * i + 8 + n] for i, (at, n) in enumerate(hooks)]
        out.append({'step': step, 'state': c.state(m.name), 'events': [hex(e) for e in c.events], 'menu open': c.menu_open, 'log': logs, 'hooked': ho, 'odd': list(c.odd), **{'bytes in ' + k: v for k, v in ch.items()}})
    line = 'Mod Status' if m.smnu > 0 else None
    def pick(what, *a):
        if c.menu_open: c.close_menu(); c.go(300)
        c.open_menu(); c.pick(*a); c.go(300); note(what)
    try:
        for step in ('ON', 'OFF', 'ON again'): pick(step, m.name, line)
        if m.smnu > 0:
            for label, _, opts in m.items:
                for k in range(len(opts)): pick(f'{label}: {k + 1}. press', m.name, label)
        pick('OFF again', m.name, line)
    except AssertionError as e: out.append({'step': 'stopped', 'why': str(e)[:300]})
    return out

def one(a):
    f, movie = a; his, my = run(f, movie, False), run(f, movie, True); bad = []
    for x, y in zip(his, my):
        for k in x.keys() | y.keys():
            if x.get(k) != y.get(k):
                p, q = x.get(k), y.get(k)
                if isinstance(p, list) and isinstance(q, list): p, q = [t for t in p if t not in q][:6], [t for t in q if t not in p][:6]
                bad.append(f'      {x["step"]} | {k}: author {str(p)[:260]} | ours {str(q)[:260]}')
    if len(his) != len(my): bad.append(f'      {len(his)} steps, ours {len(my)}: {his[-1]} {my[-1]}')
    return f, movie, len(his), his[0].get('state', 'does not start here') if his else '', bad     # a step that stops the test ("why") is compared like every other

if __name__ == '__main__':
    with mp.Pool(3) as p:
        n = 0
        for f, movie, steps, st, bad in p.imap_unordered(one, [(f, m) for f in HIS for m in (False, True)]):
            n += bool(bad); print(f'{"DIFF" if bad else "same"} {f:20} {"movie" if movie else "photo"} {steps:2} steps, first ON: {st}', *bad[:14], sep='\n' if bad else ' ', flush=True)
    print(n, 'with differences'); sys.exit(bool(n))
