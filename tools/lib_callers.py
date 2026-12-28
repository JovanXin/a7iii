"""lib_callers.py LIB LO [HI]: BL callers (Thumb) of code addresses LO..HI in a library, given as file addresses (first LOAD segment at 0)."""
import sys, numpy as np
raw = open(sys.argv[1], 'rb').read(); hw = np.frombuffer(raw[:len(raw) & ~1], '<u2').astype(np.int64); lo = int(sys.argv[2], 16) & ~1; hi = int(sys.argv[3], 16) if len(sys.argv) > 3 else lo + 1
x, y = hw[:-1], hw[1:]; i = np.nonzero(((x & 0xF800) == 0xF000) & (((y & 0xD000) == 0xD000) | ((y & 0xD000) == 0x9000)))[0]; X, Y = x[i], y[i]
s = X >> 10 & 1; v = (s << 24) | ((1 - ((Y >> 13 & 1) ^ s)) << 23) | ((1 - ((Y >> 11 & 1) ^ s)) << 22) | ((X & 0x3ff) << 12) | ((Y & 0x7ff) << 1); v = np.where(s == 1, v - (1 << 25), v); pc = 2 * i + 4; t = pc + v; m = (t >= lo) & (t < hi)
print(' '.join(f'{int(p) - 4:x}>{int(q):x}' for p, q in zip(pc[m], t[m]))[:1500] or 'none')
