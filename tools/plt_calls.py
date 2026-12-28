"""plt_calls.py LIB NAME [N before]: every call of an imported function, with the instructions before it that set r0-r3."""
import sys, struct
from elftools.elf.elffile import ELFFile
import capstone
p, name = sys.argv[1], sys.argv[2]; b = open(p, 'rb').read(); e = ELFFile(open(p, 'rb'))
def off(va):
    for s in e.iter_segments():
        if s['p_type'] == 'PT_LOAD' and s['p_vaddr'] <= va < s['p_vaddr'] + s['p_filesz']: return va - s['p_vaddr'] + s['p_offset']
got = [r['r_offset'] for r in e.get_section_by_name('.rel.plt').iter_relocations() if e.get_section_by_name('.dynsym').get_symbol(r['r_info_sym']).name == name][0]
plt = e.get_section_by_name('.plt'); a0, n = plt['sh_addr'], plt['sh_size']; stub = None
A = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM); va = a0
while va < a0 + n - 8:                      # add ip, pc, #x ; add ip, ip, #y ; ldr pc, [ip, #z]!
    w = struct.unpack_from('<3I', b, off(va))
    if w[0] & 0xfffff000 == 0xe28fc000 and w[1] & 0xfffff000 == 0xe28cc000 and w[2] & 0xfffff000 == 0xe5bcf000:
        im = lambda x: ((x & 0xff) >> (2 * (x >> 8 & 15)) | (x & 0xff) << (32 - 2 * (x >> 8 & 15))) & 0xffffffff if x >> 8 & 15 else x & 0xff
        if (va + 8 + im(w[0]) + im(w[1]) + (w[2] & 0xfff)) & 0xffffffff == got: stub = va; break
    va += 4
t = e.get_section_by_name('.text'); T = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB); lo, hi = t['sh_addr'], t['sh_addr'] + t['sh_size']; o = off(lo)
print('stub', hex(stub) if stub else None)
import numpy as np
hw = np.frombuffer(b[o:o + (hi - lo & ~1)], '<u2').astype(np.int64); x, y = hw[:-1], hw[1:]
i = np.nonzero(((x & 0xF800) == 0xF000) & ((y & 0xD000) == 0xC000))[0]; X, Y = x[i], y[i]
s = X >> 10 & 1; j1 = Y >> 13 & 1; j2 = Y >> 11 & 1; v = (s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22) | ((X & 0x3ff) << 12) | ((Y & 0x7ff) << 1); v = np.where(s == 1, v - (1 << 25), v)
pc = lo + 2 * i + 4; tgt = (pc & ~3) + v; k = int(sys.argv[3]) if len(sys.argv) > 3 else 14
for c in (pc - 4)[tgt == stub]:
    c = int(c); L = [f"{q.mnemonic} {q.op_str}" for q in T.disasm(b[off(c - 2 * k):off(c)], c - 2 * k)]; print(hex(c), '|', '; '.join(z for z in L if any(z.split(' ', 1)[-1].startswith(r) for r in ('r0', 'r1', 'r2', 'r3')))[-150:])
