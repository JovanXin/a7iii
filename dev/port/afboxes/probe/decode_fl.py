"""decode_fl.py FILE... : FocusLockFrameInfo (window table) from a memory dump"""
import sys, struct
from collections import Counter
for fn in sys.argv[1:]:
    b = open(fn, 'rb').read(); u = lambda o: struct.unpack_from('<H', b, o)[0]
    print('==', fn.split('/')[-1], 'tail', b[0xf3a2:0xf3c0].hex())
    for r in range(15):
        o = r * 0x103e; X, Y, W, H, T, S = ([u(o + k + 2 * i) for i in range(323)] for k in (0, 0x286, 0x50c, 0x792, 0xa18, 0xc9e))
        act = [i for i in range(323) if S[i]]
        g = lambda o2, n: [u(o + o2 + 2 * i) for i in range(n)]
        print(f'win {r}: active {len(act)} first {[(X[i], Y[i], W[i], H[i], T[i], S[i]) for i in act[:4]]} last {[(X[i], Y[i], W[i], H[i], T[i], S[i]) for i in act[-1:]]}')
        print(f'   pattern {u(o+0xf24)} layout {u(o+0xf26)} area {b[o+0xf28]} enabled {b[o+0xf29]:x} sizes {Counter((W[i],H[i]) for i in act).most_common(3)} small w/h {u(o+0xf6c)},{u(o+0xf6e)} type {u(o+0xf90)}'
              f' free {g(0xf92,4)} freeUnl {g(0xf9a,4)} keg {g(0xfa2,8)} fixed {g(0xfb2,24)}')
