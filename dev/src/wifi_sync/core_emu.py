"""core_emu.py : runs single functions of Sony's camera core (av-cam.bin 4.04) in Unicorn, on made-up autofocus data. No camera needed."""
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED, UcError
from unicorn.arm_const import *
L = '/Users/jovanxin/a7iii-lab'; B = 0x635C6000; ACC = 0x641ddf3c; DATA = ACC + 4; HEAP = 0x70000000; STACK = 0x7f000000; RET = 0x7e000000

class Core:
    def __init__(s, avcam=L + '/fw404/av-cam.bin'):
        raw = open(avcam, 'rb').read(); s.u = u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.mem_map(0x63000000, 0x2000000); u.mem_write(B, raw); u.mem_map(HEAP, 0x400000); u.mem_map(STACK - 0x100000, 0x100000); u.mem_map(RET, 0x1000)
        u.reg_write(UC_ARM_REG_C1_C0_2, u.reg_read(UC_ARM_REG_C1_C0_2) | (0xf << 20)); u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        s.stub = {0x63acd134: lambda c: 0}; s.trace = []      # 0x63acd134 = remember the destructor (not needed here)
        u.hook_add(UC_HOOK_CODE, s._code); s.call(0x6374c78c)  # Sony's own constructor of the display driver's data
        assert s.r32(ACC) == 0x646b57b0
    def _code(s, u, a, n, _):
        f = s.stub.get(a)
        if f: r = f(s); u.reg_write(UC_ARM_REG_R0, (r or 0) & 0xffffffff); u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    def w(s, a, b): s.u.mem_write(a, bytes(b))
    def w32(s, a, *v): s.w(a, struct.pack(f'<{len(v)}I', *[x & 0xffffffff for x in v]))
    def w16(s, a, *v): s.w(a, struct.pack(f'<{len(v)}H', *[x & 0xffff for x in v]))
    def r(s, a, n): return bytes(s.u.mem_read(a, n))
    def r32(s, a): return struct.unpack('<I', s.r(a, 4))[0]
    def r16(s, a): return struct.unpack('<H', s.r(a, 2))[0]
    def reg(s, i): return s.u.reg_read(UC_ARM_REG_R0 + i)
    def call(s, fn, *args, limit=3_000_000):
        u = s.u; sp = STACK - 0x1000; extra = args[4:]
        for i, a in enumerate(args[:4]): u.reg_write(UC_ARM_REG_R0 + i, a & 0xffffffff)
        for i, a in enumerate(extra): s.w32(sp + 4 * i, a)
        u.reg_write(UC_ARM_REG_SP, sp); u.reg_write(UC_ARM_REG_LR, RET | 1); u.emu_start(fn | 1, RET, count=limit)
        if u.reg_read(UC_ARM_REG_PC) != RET: raise RuntimeError(f'{fn:#x} did not return, pc {u.reg_read(UC_ARM_REG_PC):#x}')
        return u.reg_read(UC_ARM_REG_R0)
