#!/usr/bin/env python3
"""Runs the finished HdProbe.mod (ARM code, as packed) against a simulated camera memory.

Real: the mod, its addresses as the loader relocates them, Sony's tables from av-cam.bin 4.04, the first bytes of the two libObj
functions. Simulated: the variables that only exist on a running camera (filled from Sony's own timing tables), the clock, the log
files. /dev/mem pages are read-only here too: any store into the camera's memory stops the test.
AVCAM = av-cam.bin 4.04, FW_LIB = folder with libObj.so 4.04.
"""
import os
import pathlib
import re
import struct
import unittest

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_MODE_THUMB, UC_PROT_READ, Uc
from unicorn import arm_const as A

HERE = pathlib.Path(__file__).resolve().parent
IMG, IMG_PA = pathlib.Path(os.environ["AVCAM"]).read_bytes(), 0x035C6000
OBJ_BYTES = (pathlib.Path(os.environ["FW_LIB"]) / "libObj.so").read_bytes()
REF, OBJ, BACKUP, CODE, HEAP, STACK, HALT, MAPS = 0x062C0000, 0x09000000, 0x0C000000, 0x50000000, 0x51000000, 0x52000000, 0x5F000000, 0x60000000
R = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(13)]
SP, LR, PC = A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC
SITES = [(int(p, 16) & 0x0FFFFFFF, int(p, 16) >> 28, int(v, 16)) for p, v in re.findall(r"\{ (0x\w+)u, (0x\w+)u \}", (HERE / "hd_sites.h").read_text())]
SYSDEF = (HERE.parents[1] / "src/cinema_common/cinema_settings.h").read_text()
FPS = {k: bytes(int(x, 16) for x in re.findall(r"0x[0-9a-f]{2}\b", re.search(k + r"\[24\]\s*=\s*\{(.*?)\}", SYSDEF, re.S).group(1))) for k in ("CSET_FP_DSIZE", "CSET_FP_READ")}


def parse(raw):
    magic, ver, flags, name, csz, _, bss, on, off, nh = struct.unpack_from("<III32sIIIIII", raw)
    assert magic == 0x444F4D53 and ver == 2 and nh == 0, "the probe must not have hooks"
    code, pos = bytearray(raw[68:68 + csz]), 68 + csz
    m, nlib, nrel = struct.unpack_from("<IHH", raw, pos); pos += 8
    assert m == 0x31434C52 and nlib == 1 and struct.unpack_from("<I", raw, pos)[0] == REF
    pos += 32
    for _ in range(nrel):
        o = struct.unpack_from("<I", raw, pos)[0] & 0xFFFFFF; pos += 4
        struct.pack_into("<I", code, o, struct.unpack_from("<I", code, o)[0] + OBJ - REF)
    return dict(name=name.split(b"\0")[0].decode(), flags=flags, code=bytes(code), bss=bss, on=on, off=off)


M = parse((HERE / "build/HdProbe.mod").read_bytes())
with open(HERE / "build/hd_probe.elf", "rb") as f:
    e = ELFFile(f); text = e.get_section_by_name(".text")["sh_addr"]
    SYM = {s.name: s["st_value"] - text for s in e.get_section_by_name(".symtab").iter_symbols()}
F = dict(magic=8, on=12, worker=16, page=20, cur_pa=32, cur_va=36, fail=40, blocks=44)
HD = {24: (0x07, 47.952), 30: (0x05, 59.94), 60: (0x05, 59.94), 120: (0x46, 119.88)}


class Cam:
    """script: [(from ms, path, mode)], times count from ON."""

    def __init__(self, script=((0, 8, 0x07),), hz=47.952, pal=False, poke=(), backup=(1, 3), bad_lib=False, nap=1, threads=True, nomap=None):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for b, n in ((CODE, 0x10000), (HEAP, 0x10000), (STACK, 0x40000), (HALT, 0x1000), (BACKUP, 0x4000)): u.mem_map(b, n)
        u.mem_map(OBJ, 0x200000); u.mem_write(OBJ, OBJ_BYTES[:0x200000])
        self.base = CODE + 0x100
        u.mem_write(self.base, M["code"]); self.st = self.base + ((len(M["code"]) + 3) & ~3)
        self.phys, self.maps, self.nmap, self.mapped, self.unmapped = {}, {}, MAPS, 0, 0
        self.now, self.t0, self.script, self.hz, self.nap, self.nomap = 1000.0, None, list(script), hz, nap, nomap
        self.files, self.fds, self.nfd, self.backup, self.thread, self.threads, self.opened = {}, {}, 10, backup, None, threads, []
        # variables of a running camera: the runtime timing rows are built from Sony's ROM table at power-on
        rom = (0x63E213C0 if pal else 0x63E20F58) - 0x635C6000
        for n in range(47):
            h, v, _, h2, v2, _ = struct.unpack_from("<6I", IMG, rom + 24 * n)
            for o, x in ((8, h), (12, v), (0x68, h2), (0x6C, v2)): self.put(0x04200000 + n * 0x78 + o, x)
            self.put(0x0420162C + n * 0x30, (24 * h2 + h // 2) // h, 1)
        self.put(0x04326D1C, 0x1800000); self.put(0x047032B8, 0)
        for i in range(23): self.put(0x04356224 + 4 * i, 0x100 + i)
        for pa, v, w in poke: self.put(pa, v, w)
        self.go(0)
        if bad_lib: u.mem_write(OBJ + 0x10430C, b"\0")
        u.mem_write(BACKUP + 0x1174, FPS["CSET_FP_DSIZE"]); u.mem_write(BACKUP + 0x1204, FPS["CSET_FP_READ"])
        self.rec = HEAP + 0x100                                               # the loader's record of this mod
        u.mem_write(self.rec, b"HD OpenGate Probe\0"); u.mem_write(self.rec + 0x8C, bytes([2, 1, 0]))
        u.mem_write(self.rec + 0x94, struct.pack("<I", len(M["code"]))); u.mem_write(self.rec + 0x9C, struct.pack("<I", self.base))
        u.hook_add(UC_HOOK_INTR, self.svc); u.hook_add(UC_HOOK_MEM_INVALID, self.bad)
        for a in (OBJ + 0x10430C, OBJ + 0x101D7C, BACKUP + 0x1204): u.hook_add(UC_HOOK_CODE, self.stub, begin=a, end=a)

    def page(self, pa):
        p = pa >> 12
        if p not in self.phys:
            o = (p << 12) - IMG_PA
            b = IMG[max(o, 0):o + 0x1000] if o + 0x1000 > 0 and o < len(IMG) else b""
            self.phys[p] = bytearray((b"\0" * max(-o, 0) + b).ljust(0x1000, b"\0")[:0x1000])
        return self.phys[p]

    def put(self, pa, v, w=4):
        b = v.to_bytes(w, "little"); self.page(pa)[pa & 0xFFF:(pa & 0xFFF) + w] = b
        for va, p in self.maps.items():
            if p == pa >> 12: self.u.mem_write(va + (pa & 0xFFF), b)

    def go(self, ms):
        while self.script and ms >= self.script[0][0]:
            _, path, mode = self.script.pop(0); self.put(0x04339E28, path); self.put(0x040E1498, mode)

    def tick(self, ms):
        self.now += ms
        if self.t0 is None: return
        t = self.now - self.t0
        self.go(t); self.put(0x0468E3AF, int(t * self.hz / 1000) & 1, 1)
        if t >= self.end: self.u.mem_write(self.st + F["on"], bytes(4))       # what OFF does first

    def bad(self, u, kind, addr, size, value, _):
        self.fault = f"access {kind} at {addr:#x} from {u.reg_read(PC) - self.base:#x}"; return False

    def cstr(self, a):
        out = b""
        while (c := bytes(self.u.mem_read(a, 1))) != b"\0": out += c; a += 1
        return out.decode()

    def svc(self, u, *_):
        n, a, b, c = u.reg_read(A.UC_ARM_REG_R7), *(u.reg_read(r) for r in R[:3]); ret = 0
        if n == 5:
            path = self.cstr(a); self.opened.append((path, b)); ret = self.nfd; self.nfd += 1
            if path == "/dev/mem": assert b == 0x80000, "only O_RDONLY | O_CLOEXEC"
            elif path == "/proc/self/maps": pass
            else: assert re.fullmatch(r"/tmp_bt/mods/hd_probe\d?\.log", path) and b == 0x441, path
            maps = f"{BACKUP:08x}-{BACKUP + 0x4000:08x} r-xp 00000000 1f:05 12 /usr/lib/libbackup.so\n".encode() if self.backup else b""
            self.fds[ret] = [path, maps]
        elif n == 6: del self.fds[a]
        elif n == 3: f = self.fds[a]; d, f[1] = f[1][:c], f[1][c:]; u.mem_write(b, d); ret = len(d)
        elif n == 4: p = self.fds[a][0]; self.files[p] = self.files.get(p, b"") + bytes(u.mem_read(b, c)); ret = c
        elif n == 192:
            fd, off = u.reg_read(R[4]), u.reg_read(R[5]); assert self.fds[fd][0] == "/dev/mem" and b == 0x1000 and c == 1, "PROT_READ, one page"
            if off == self.nomap: ret = 0xFFFFFFFF
            else:
                ret = self.nmap; self.nmap += 0x2000; u.mem_map(ret, 0x1000, UC_PROT_READ); u.mem_write(ret, bytes(self.page(off << 12)))
                self.maps[ret] = off; self.mapped += 1
        elif n == 91: u.mem_unmap(a, b); del self.maps[a]; self.unmapped += 1
        elif n == 162: s, ns = struct.unpack("<II", u.mem_read(a, 8)); self.tick(max(self.nap, s * 1000 + ns / 1e6))
        elif n == 263: ms = int(self.now); u.mem_write(b, struct.pack("<II", ms // 1000, ms % 1000 * 1000000)); self.now += 0.01
        elif n == 144: ret = 0
        else: raise AssertionError(f"system call {n}")
        u.reg_write(R[0], ret & 0xFFFFFFFF)

    def stub(self, u, addr, *_):
        ret = 0
        if addr == OBJ + 0x10430C: self.thread = u.reg_read(R[2]); ret = 0 if self.threads else 11
        elif addr == BACKUP + 0x1204:
            u.mem_write(u.reg_read(R[1]), bytes([self.backup[0] if u.reg_read(R[0]) == 0x01070C9C else self.backup[1]])); ret = 1
        u.reg_write(R[0], ret); u.reg_write(PC, u.reg_read(LR))

    def call(self, fn, *args, sp=STACK + 0x3F000):
        self.fault = None
        for r, v in zip(R, args): self.u.reg_write(r, v)
        self.u.reg_write(R[4], self.rec); self.u.reg_write(SP, sp); self.u.reg_write(LR, HALT | 1)
        try: self.u.emu_start(fn | 1, HALT, count=80_000_000)
        except Exception as ex: raise AssertionError(self.fault or repr(ex)) from ex
        assert self.u.reg_read(PC) == HALT, "did not finish"

    def word(self, name): return struct.unpack("<I", self.u.mem_read(self.st + F[name], 4))[0]
    def on(self): self.call(self.base + (M["on"] & ~1), 1)
    def off(self): self.call(self.base + (M["off"] & ~1), 0)

    def run(self, ms):
        self.on(); assert self.thread, self.text()
        self.t0, self.end = self.now, ms
        self.call(self.thread & ~1, 0, sp=STACK + 0x1F000)
        self.off(); return self.text()

    def text(self): return "".join(v.decode() for _, v in sorted(self.files.items(), key=lambda x: (len(x[0]), x[0])))


class HdProbe(unittest.TestCase):
    def test_header(self):
        self.assertEqual((M["name"], M["bss"], M["flags"] & 8), ("HD OpenGate Probe", 2560, 0))     # flag 8 = switched on by itself: no

    def test_plan_table_is_sonys(self):
        self.assertEqual(len(SITES), 80)
        for pa, w, v in SITES:
            if 0 <= pa - IMG_PA < len(IMG) and pa >> 12 != 0x4200: self.assertEqual(int.from_bytes(IMG[pa - IMG_PA:pa - IMG_PA + w], "little"), v, hex(pa))

    def test_hd24_block(self):
        c = Cam(); t = c.run(7000)
        self.assertIn("on 1 format 01 rate 03 tv 59.94\n", t); self.assertIn("off format 01 rate 03 blocks 1\n", t)
        m = re.search(r"block 1 path 8 mode 0x07 pictures (\d+) in ms (\d+) polls (\d+) og off 6k off\n", t)
        self.assertAlmostEqual(int(m[1]) * 1000 / int(m[2]), 47.95, delta=0.6); self.assertGreater(int(m[3]), 1500)
        self.assertIn("\nrows 16:420x2860/420x2860/24 18:455x2640/910x1154/48 19:455x3300/910x1154/48 20:455x1320/455x1320/24 27:1x1/0x0/0 28:525x2860/836x1718/38\n", t)
        self.assertIn("\nstore 00000000 01800000\n", t); self.assertIn("\nplan 80/80 stock\n", t)
        self.assertEqual(len(re.search(r"\ntables (.*)\n", t)[1].split()), 12); self.assertNotRegex(re.search(r"\ntables (.*)\n", t)[1], r"=(?!ok)")
        self.assertIn("\nreq 00000100 00000101 ", t)
        self.assertEqual((c.maps, c.mapped, c.word("magic"), c.word("worker")), ({}, c.unmapped, 0, 0))   # nothing left mapped

    def test_every_planned_place_is_noticed(self):
        c = Cam(); fn = c.base + (SYM["hp_tables"] & ~1); nf = c.st + 48 + 8
        for pa, w, v in SITES:
            c.put(pa, v ^ 1, w); c.u.mem_write(c.st + 56, bytes(4)); c.call(fn)
            n = struct.unpack("<I", c.u.mem_read(c.st + 56, 4))[0]; t = bytes(c.u.mem_read(c.st + 60 + 128, n)).decode()
            self.assertIn(f"plan 79/80 stock {pa:08x}={v ^ 1:0{2 * w}x}\n", t); c.put(pa, v, w)

    def test_open_gate_is_seen(self):
        t = Cam(poke=((0x03E0D9A6, 6888, 2), (0x035D6432, 0x0E, 1))).run(6500)
        self.assertIn(" og 4K24 ", t); self.assertRegex(t, r"rec10=[0-9a-f]{8}"); self.assertIn("plan 79/80 stock 035d6432=0e", t)

    def test_all_rates_and_repeats(self):
        c = Cam(script=((0, 8, 0x07), (8000, 0, 0), (9000, 8, 0x05), (17000, 0, 0), (18000, 8, 0x46), (26000, 0, 0), (27000, 8, 0x07), (35000, 2, 0x03))); t = c.run(43000)
        self.assertEqual(re.findall(r"block (\d) path (\d) mode (0x\w\w)", t), [("1", "8", "0x07"), ("2", "8", "0x05"), ("3", "8", "0x46"), ("4", "8", "0x07"), ("5", "2", "0x03")])
        self.assertRegex(t, r"block 4 .* same as block 1\n"); self.assertEqual(t.count("same as block"), 1); self.assertEqual(t.count("\nplan "), 4)

    def test_waits_until_the_picture_stands(self):
        for script in (((0, 8, 0x07), (2500, 0, 0)), ((0, 5, 0x07),)):
            t = Cam(script=script).run(9000); self.assertNotIn("block 1 ", t); self.assertIn("blocks 0\n", t)

    def test_pal(self):
        t = Cam(script=((0, 8, 0x89),), pal=True, hz=50, backup=(6, 9)).run(6500)
        self.assertIn("on 1 format 06 rate 09 tv 50\n", t); self.assertIn(" 18:525x2740/910x1154/42 19:1x1/0x0/0 20:525x1370/525x1370/24 27:525x2740/823x1718/38 28:1x1/0x0/0\n", t)

    def test_log_is_split_and_ends(self):
        script = [(9000 * i + o, *v) for i in range(20) for o, v in ((0, (8, 0x07)), (8000, (0, 0)))]
        c = Cam(script=script); n = [0]; old = c.go
        def go(ms): n[0] += 1; c.put(0x04356224, n[0]); old(ms)              # a request that never repeats: full blocks only
        c.go = go; t = c.run(180000)
        self.assertEqual(len(re.findall(r"^block ", t, re.M)), 16); self.assertEqual(t.count("full: switch the probe"), 1)
        self.assertGreater(len(c.files), 1); self.assertTrue(all(len(v) < 14000 for v in c.files.values()), {k: len(v) for k, v in c.files.items()})

    def test_slow_linux_is_visible(self):
        t = Cam(nap=10).run(7000); m = re.search(r"pictures (\d+) in ms (\d+) polls (\d+)", t); self.assertLess(int(m[3]), 260)

    def test_refusals(self):
        for kw, why in ((dict(bad_lib=True), "not firmware 4.04 (libObj)"), (dict(poke=((0x03933290, 0, 1),)), "not firmware 4.04 (av-cam)"),
                        (dict(nomap=0x040E1), "no memory map"), (dict(threads=False), "no thread")):
            c = Cam(**kw); c.on()
            self.assertIn(f"refused: {why}\n", c.text()); self.assertEqual((c.maps, c.word("magic"), c.word("worker"), c.u.mem_read(c.rec + 0x8E, 1)[0]), ({}, 0, 0, 1))
            c.off(); self.assertNotIn("off format", c.text())
        self.assertIn("format ff rate ff", Cam(backup=None).run(100))

    def test_a_page_that_cannot_be_mapped(self):
        t = Cam(nomap=0x04703).run(6500); self.assertIn("plan 80/80 stock unreadable pages 1\n", t)

    def test_on_off_on(self):
        c = Cam(); c.run(6500); c.script, c.t0, c.thread = [(0, 8, 0x05)], None, None; c.go(0); t = c.run(6500)
        self.assertEqual(t.count("on 1 "), 2); self.assertEqual(t.count("\nplan 80/80 stock\n"), 2)

    def test_thread_that_does_not_end(self):
        c = Cam(); c.on(); pages = dict(c.maps); self.assertEqual(len(pages), 3)
        c.off(); self.assertEqual((c.maps, c.word("worker")), (pages, 1)); self.assertNotIn("off format", c.text())      # OFF waits 3 s, then keeps its pages
        c.thread = None; c.on(); self.assertIsNone(c.thread); self.assertEqual(c.u.mem_read(c.rec + 0x8E, 1)[0], 1)       # ON: no second thread, ERR


if __name__ == "__main__":
    unittest.main(verbosity=1)
