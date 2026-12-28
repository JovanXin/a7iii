"""vcam_probe.py RUN OUT_FOLDER : looks (read only) at the autofocus places of the core in a running virtual camera."""
import sys, os, struct, json, time
L = '/Users/jovanxin/a7iii-lab'; sys.path[:0] = [L + '/tools', L + '/t/soak']; RUN, OUT, PART = sys.argv[1], sys.argv[2], (sys.argv[3:] or ['photo'])[0]; sys.argv = ['x']
from soak import Cam
c = Cam(RUN, 'afboxes', quiet=True); os.makedirs(OUT, exist_ok=True)
P = lambda va: va - 0x60000000
u32 = lambda b, o=0: struct.unpack_from('<I', b, o)[0]; u16 = lambda b, o: struct.unpack_from('<H', b, o)[0]
def ram(va): return 0x60000000 <= va < 0x80000000
def look(tag, more=False):
    r = {'tag': tag, 't': time.time()}
    acc = c.phys(P(0x641ddf3c), 0x2400); r['vt'] = hex(u32(acc))
    fi, sz, fl = (u32(acc, 4 + o) for o in (0x206c, 0x2070, 0x2074)); rw = u32(c.phys(P(0x641dda58), 4)); r['ptr'] = [hex(x) for x in (fi, sz, fl, rw)]
    for n, va, ln in (('list', 0x641ea0c4, 0x128), ('listst', 0x641ea064, 0x20), ('pinface', 0x6435654c, 0x100), ('F', 0x645ff220, 0x150), ('vdfface', 0x641defb0, 0x1b0), ('ctr', 0x646943f7, 1)):
        r[n] = c.phys(P(va), ln).hex()
    for n, p, ln in (('focus', fi, 0xf0), ('size', sz, 0x3c)): r[n] = c.phys(P(p), ln).hex() if ram(p) else None
    if more:
        open(f'{OUT}/{tag}_acc.bin', 'wb').write(acc)
        for n, p in (('fl', fl), ('rw', rw)):
            q = P(p) if ram(p) else p
            try: open(f'{OUT}/{tag}_{n}.bin', 'wb').write(c.phys(q, 0xf400))
            except BaseException as e: r[n + '_err'] = repr(e)[:200]
    f = bytes.fromhex(r['focus']) if r['focus'] else b''
    print(tag, r['ptr'], 'count', u32(bytes.fromhex(r['list']), 0x14), 'faces', bytes.fromhex(r['pinface'])[0xf7], 'ctr', r['ctr'])
    if f: print('   focus', dict(cmd=f[0], lock=f[1], wtype=f[2], ing=f[3], pd=f[4], area=f[5], movie=f[0xec], free=f[0x46], fw=f[0x47], fh=f[0x48], asp=f[0x49], vw=u16(f, 0x4a), vh=u16(f, 0x4c), xy=[u16(f, 0x50 + 2 * i) for i in range(4)], fixed=f[0x96]))
    json.dump(r, open(f'{OUT}/{tag}.json', 'w')); return r
def key(k, ms): c.hmp(f'sendkey {k} {ms}')
if PART == 'movie':                                                    # only the movie mode; the dial needs a slow key, and c.live() waits for the live picture
    c.hmp('cont'); c.live(); c.key('5', 150, 2.6); c.live(); c.pic(OUT + '/mov.png'); look('mov_idle', True)
    for i in range(6): look(f'mov_idle{i}'); time.sleep(.1)
    key('s', 3000)
    for i in range(8): look(f'mov_half{i}'); time.sleep(.25)
    time.sleep(2); c.live(); c.key('1', 150, 2.6); c.live(); look('mov_back_in_p'); sys.exit(0)
c.hmp('cont'); time.sleep(3); c.pic(OUT + '/p.png'); look('p_idle', True)
for i in range(6): look(f'p_idle{i}'); time.sleep(.1)
key('s', 4000)
for i in range(12): look(f'p_half{i}'); time.sleep(.25)
c.pic(OUT + '/half.png'); time.sleep(3); look('p_after')
key('5', 200); time.sleep(6); c.pic(OUT + '/movie.png'); look('m_idle', True); key('s', 3000)
for i in range(8): look(f'm_half{i}'); time.sleep(.25)
time.sleep(3); key('m', 200); time.sleep(3); c.pic(OUT + '/menu.png'); look('m_menu'); key('m', 200); time.sleep(2)
key('1', 200); time.sleep(5); look('p_again', True)
