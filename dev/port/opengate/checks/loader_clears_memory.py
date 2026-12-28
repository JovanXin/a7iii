"""Their shipped core.bin: does its load_code() clear the mod's own memory (bss) at an ON? Runs toggle() on an OFF record with a small fake .mod file and watches what is written behind the code."""
import os, pathlib, struct, sys
sys.path.insert(0, os.environ["OG_SRC"]); sys.argv = ["x", "0", "0"]
import importlib.util
import unicorn.arm_const as A
from unicorn import UC_HOOK_MEM_WRITE
s = importlib.util.spec_from_file_location("same", os.environ["OG_SRC"] + "/same_as_camera_tested.py"); m = importlib.util.module_from_spec(s)
try: s.loader.exec_module(m)
except SystemExit: pass
q = m.One(m.TA); vm, core = q.vm, q.core; q.do("press"); print("ON:", core.state(), "applied byte", vm.mu.mem_read(vm.bss_va + 16, 1)[0]); q.do("press"); print("OFF:", core.state())
vm.mu.mem_write(vm.bss_va, b"\x5a" * 256); seen = []
vm.mu.hook_add(UC_HOOK_MEM_WRITE, lambda mu, a, addr, size, v, u: seen.append((addr - vm.bss_va, size, v, mu.reg_read(A.UC_ARM_REG_PC) - core.BASE)), begin=vm.bss_va, end=vm.bss_va + 255)
old = core.svc; calls = []
raw = m.TA.MOD.read_bytes(); pos = [0]
def svc(mu):
    nr = mu.reg_read(A.UC_ARM_REG_R7); r = [mu.reg_read(x) for x in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2)]; calls.append(nr)
    if nr == 192:
        n = (r[1] + 0xFFF) & ~0xFFF; mu.mem_map(0x0E800000, n); mu.mem_write(0x0E800000, b"\x5a" * n); clen = len(vm.m["code"])
        mu.hook_add(UC_HOOK_MEM_WRITE, lambda mu, a, addr, size, v, u: seen.append((addr - 0x0E800000 - clen, size, v, mu.reg_read(A.UC_ARM_REG_PC) - core.BASE)), begin=0x0E800000 + clen, end=0x0E800000 + clen + 255)
        mu.reg_write(A.UC_ARM_REG_R0, 0x0E800000); return
    if nr == 5: pos[0] = 0; mu.reg_write(A.UC_ARM_REG_R0, 0x60); return
    if nr == 3: b = raw[pos[0]:pos[0] + r[2]]; pos[0] += len(b); mu.mem_write(r[1], b); mu.reg_write(A.UC_ARM_REG_R0, len(b)); return
    if nr == 19: pos[0] = r[1] if r[2] == 0 else pos[0] + r[1]; mu.reg_write(A.UC_ARM_REG_R0, pos[0]); return
    if nr in (6, 91, 125, 140, 180, 0xF0002, 241, 242, 4): mu.reg_write(A.UC_ARM_REG_R0, r[2] if nr == 4 else 0); return
    old(mu)
core.svc = svc
try: core.toggle()
except Exception as e: print("stopped:", type(e).__name__, str(e)[:120])
z = [x for x in seen if x[2] == 0 and 0 <= x[3] < 0x20000]
print("system calls of the loader:", calls[:14], "| writes of the loader itself into the mod's memory:", len(z), "first/last", z[:1], z[-1:], "| state now:", core.state())
