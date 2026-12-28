"""callers.py LO HI : BL/B.W callers of every function that starts in LO..HI of av-cam.bin (callers by function start)."""
import sys, struct, importlib.util
import numpy as np
SP = "/Users/jovanxin/a7iii-lab"; B = 0x635C6000
raw = open(SP + "/fw404/av-cam.bin", "rb").read(); hw = np.frombuffer(raw[:len(raw) & ~1], dtype="<u2")
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
a, b = hw[:-1].astype(np.int64), hw[1:].astype(np.int64)
i = np.nonzero(((a & 0xF800) == 0xF000) & (((b & 0xD000) == 0xD000) | ((b & 0xD000) == 0x9000)))[0]
A, C = a[i], b[i]; s = (A >> 10) & 1; j1 = (C >> 13) & 1; j2 = (C >> 11) & 1; i1 = 1 - (j1 ^ s); i2 = 1 - (j2 ^ s)
off = (s << 24) | (i1 << 23) | (i2 << 22) | ((A & 0x3FF) << 12) | ((C & 0x7FF) << 1); off = np.where(s == 1, off - (1 << 25), off)
pc = B + 2 * i + 4; t = pc + off; m = (t >= lo) & (t < hi)
out = {}
for x, y, link in zip(t[m], pc[m] - 4, (C[m] >> 14) & 1): out.setdefault(int(x), []).append(f"{int(y):08x}{'' if link else 'b'}")
for x in sorted(out): print(f"{x:08x} <- {' '.join(out[x][:14])}{' ...' + str(len(out[x])) if len(out[x]) > 14 else ''}")
