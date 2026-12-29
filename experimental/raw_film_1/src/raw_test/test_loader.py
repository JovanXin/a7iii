#!/usr/bin/env python3
"""RawTest.mod through the whole loader of the pack (core.bin): folder scan, MODS page, settings page, moving the addresses of three libraries, ON, OFF.
SPDX-License-Identifier: GPL-3.0-only
Usage: test_loader.py CORE.bin [more loaders]   FW_LIB=folder with the libraries  LAB=root of the lab
The menu harness is AlphaPrism's own test (ext/prism/.../test_mlv2_ilce7m3_unicorn.py), run from there, not copied. The worker thread is not run here
(test_raw_test_unicorn.py does that): this test shows that the real loader puts the mod where it belongs and that ON and OFF get through."""
import os, pathlib, struct, sys

LAB = pathlib.Path(os.environ.get("LAB", "/Users/jovanxin/a7iii-lab")); H = pathlib.Path(__file__).resolve().parent; FW = pathlib.Path(os.environ["FW_LIB"]); CORES = sys.argv[1:]
sys.path.insert(0, str(H)); sys.argv = ["x"]
import test_raw_test_unicorn as T
from elftools.elf.elffile import ELFFile

src = (LAB / "ext/prism/tools/native_camera/mlv2/test_mlv2_ilce7m3_unicorn.py").read_text(); sys.argv = ["x", str(LAB / "dev/src/loader_big/build/upstream"), str(FW)]
G = {"__name__": "harness"}; exec(compile(src[:src.index("# ---- 1. menu opens")], "harness", "exec"), G)
A, uc, VB, OB, MENU, RF, OI, ROWS, STRIDE, LABEL, VALUE = (G[k] for k in ("A", "uc", "VB", "OB", "MENU", "RF", "OI", "ROWS", "STRIDE", "LABEL", "VALUE")); PAGE = MENU + 0x1D4
FB, GE, HEAP = 0x2A000000, 0x2C000100, 0x2C002000
MOD, OBJ, FS = (H / "build/RawTest.mod").read_bytes(), T.OBJ_BYTES, T.FS_BYTES
with (H / "build/raw_test.elf").open("rb") as f: SYM = {s.name: s["st_value"] for s in ELFFile(f).get_section_by_name(".symtab").iter_symbols()}
REF, LIVE = T.REF, {"libObj.so": OB, "viewUnified2.so": VB, "libInfraFsys.so": FB}
bad = 0


def ok(n, c, more=""):
    global bad
    bad += not c; print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {more}"))


class Cam(G["Cam"]):
    def __init__(s, core, files, spoil=None, libs=("libObj.so", "viewUnified2.so", "libInfraFsys.so")):
        super().__init__(files, core=core); m = s.m; s.now, s.threads, s.draw, s.opened = 1000, [], 0, []
        m.mem_map(OB, 0x11F6000, uc.UC_PROT_READ | uc.UC_PROT_EXEC); m.mem_write(OB, OBJ[:0x11F6000]); m.mem_map(OB + 0x11FD000, 0x130000)
        m.mem_map(FB, (len(FS) + 0xFFF) & ~0xFFF, uc.UC_PROT_READ | uc.UC_PROT_EXEC); m.mem_write(FB, FS); m.mem_map(0x2C000000, 0x4000); m.mem_write(OB + T.EV_MGR, struct.pack("<I", 0x1234))
        s.pages = {p: bytes(b) for p, b in T.Cam(path=2).buf.items()}
        s.traps = {OB + T.FN["ge"]: GE, OB + T.FN["canvas"]: GE, OB + T.FN["new"]: HEAP, OB + T.FN["ev"]: HEAP, OB + T.FN["push"]: 1, OB + T.FN["detach"]: 0, OB + T.FN["thread"]: 0}
        if spoil: m.mem_write(spoil, bytes([m.mem_read(spoil, 1)[0] ^ 1]))
        size = {"libObj.so": 0x11F6000, "viewUnified2.so": 0x84A000, "libInfraFsys.so": (len(FS) + 0xFFF) & ~0xFFF}
        s.files["/proc/self/maps"] = "".join(f"{LIVE[x]:08x}-{LIVE[x] + size[x]:08x} r-xp 00000000 fc:0f 2111       /usr/lib/{x}\n" for x in libs).encode()
        s.stock = s.image()

    def image(s): return [bytes(s.m.mem_read(a, n)) for a, n in ((VB, 0x84A000), (OB, 0x11F6000), (FB, len(FS)))]
    def at(s, a, n): return bytes(s.m.mem_read(a, n))
    def code(s, m, pc, size, d):
        if pc in s.traps:
            if pc == OB + T.FN["thread"]: s.threads.append(m.reg_read(A.UC_ARM_REG_R2) & ~1)
            return s.ret(s.traps[pc])
        super().code(m, pc, size, d)

    def syscall(s, m, intno, x):
        r = [m.reg_read(getattr(A, f"UC_ARM_REG_R{i}")) for i in range(8)]; n = r[7]; out = lambda v: m.reg_write(A.UC_ARM_REG_R0, v & 0xFFFFFFFF)
        if n == 195:                               # stat64: the 48-place loader asks for size and time
            p = s.cstr(r[0])
            if p not in s.files: return out(-2)
            b = bytearray(104); struct.pack_into("<Q", b, 48, len(s.files[p])); struct.pack_into("<2I", b, 80, 5, 7); struct.pack_into("<Q", b, 96, 1000 + len(p)); m.mem_write(r[1], bytes(b)); return out(0)
        if n == 5 and s.cstr(r[0]) == "/dev/mem": s.nfd += 1; s.fds[s.nfd] = ["/dev/mem", r[1]]; s.opened.append(r[1]); return out(s.nfd)
        if n == 192 and r[4] in s.fds and s.fds[r[4]][0] == "/dev/mem":
            n = (r[1] + 0xFFF) >> 12; a = s.mm; s.mm += (n + 1) << 12; m.mem_map(a, n << 12); m.mem_write(a, b"".join(s.physical(r[5] + i) for i in range(n))); return out(a)
        if n == 91: return out(0)
        if n == 144:                               # msync: the mod asks whether a page exists before it looks for its own line in the list
            try: m.mem_read(r[0], 1); return out(0)
            except uc.UcError: return out(-12)
        if n == 263: m.mem_write(r[1], struct.pack("<II", s.now // 1000, s.now % 1000 * 1000000)); return out(0)
        if n == 162:                               # OFF waits: now the worker thread ends
            s.now += 10
            if s.threads: m.mem_write(s.base() + SYM["__smod_bss"] + T.F["worker"], b"\0\0\0\0")
            return out(0)
        super().syscall(m, intno, x)

    def physical(s, p):                            # av-cam's variables of this test, else its program (the loader looks at that for other mods)
        o = (p << 12) - T.CORE_PA; return s.pages.get(p) or (T.CORE[o:o + 0x1000] if 0 <= o < len(T.CORE) else b"").ljust(0x1000, b"\0")
    def base(s): return s.threads[-1] - (SYM["rt_worker"] & ~1)
    def rows(s): t = dict(s.texts); return [(t.get(ROWS + i * STRIDE + LABEL), t.get(ROWS + i * STRIDE + VALUE)) for i in range(6)]
    def page(s, r=0): s.m.mem_write(PAGE, struct.pack("<3I", 7, 1, r)); s.texts.clear(); s.call(VB + RF, MENU, 0); return s.rows()
    def menu(s): G["set_root_resume"](s); s.call(VB + 0x5828C8, MENU, s.root); G["refresh_resume"](s); return s.page()
    def press(s, r):
        tab = s.u32(s.u32(s.root + 4) + 24); leaf = s.u32(s.u32(s.u32(s.u32(tab + 4)) + 4) + 4 * r); s.m.mem_write(PAGE, struct.pack("<3I", 7, 1, r)); s.texts.clear(); s.call(VB + OI, MENU, leaf); return s.page(r)


if __name__ == "__main__":
    for core in CORES:
        blob = pathlib.Path(core).read_bytes(); print(f"== {core} ({len(blob)} bytes)")
        new = lambda **k: Cam(blob, {"/tmp_bt/mods/RawTest.mod": MOD, "/tmp_bt/mods/Hello.mod": G["HELLO"]}, **k)
        c = new(); p = c.menu(); names = [a for a, _ in p]
        ok("the file is accepted and listed, switched OFF", "RAW Test" in names and p[names.index("RAW Test")][1].startswith("OFF"), p); row = names.index("RAW Test")
        ok("listing it runs nothing and changes nothing", c.image() == c.stock and not c.threads and not c.opened)
        p = c.press(row); ok("its settings page with the defaults", [x[0] for x in p[:4]] == ["< Back", "Mod Status", "Pictures", "Card speed test"] and (p[2][1], p[3][1]) == ("All 5 kinds", "Yes"), p)
        p = c.press(1); log = c.files.get("/tmp_bt/mods/raw_test.log", b"").decode()
        ok("Mod Status: ON, one thread started", p[1][1] == "ON" and len(c.threads) == 1 and "rt_on 00000000" in log, (p, c.threads, log))
        if c.threads:
            b = c.base()
            for name, n, lib in (("rt_api", 24, "libObj.so"), ("rt_fs_api", 1, "libInfraFsys.so"), ("rt_vu_api", 1, "viewUnified2.so")):
                want = [w - REF[lib] + LIVE[lib] for w in struct.unpack(f"<{n}I", MOD[68 + SYM[name]:68 + SYM[name] + 4 * n])]
                got = list(struct.unpack(f"<{n}I", c.at(b + SYM[name], 4 * n))); ok(f"{n} addresses into {lib} are moved to the running library", got == want, ([hex(x) for x in got], [hex(x) for x in want]))
            ok("no byte of the three libraries is changed while ON", c.image() == c.stock)
            ok("/dev/mem opened 9 times, 2 of them for writing", len(c.opened) == 9 and sum(x & 3 == 2 for x in c.opened) == 2, [hex(x) for x in c.opened])
            p = c.press(2); ok("Pictures changed while ON", p[2][1] == "Only 2 kinds" and c.at(b + SYM["__smod_bss"], 1) == b"\1", p)
            p = c.press(1); log = c.files["/tmp_bt/mods/raw_test.log"].decode(); ok("Mod Status: OFF, nothing left changed", p[1][1] == "OFF" and c.image() == c.stock and "rt_off 0" in log, (p, log))
            p = c.press(1); ok("ON again, the chosen setting is kept", p[1][1] == "ON" and len(c.threads) == 2 and p[2][1] == "Only 2 kinds", p); c.press(1)
        for n, a in (("libInfraFsys", FB + T.DIRECT + 4), ("libObj", OB + T.FN["alloc"] + 2), ("viewUnified2", VB + 0x2EDDB3)):
            d = new(spoil=a); d.menu(); d.press(row); p = d.press(1); ok(f"one foreign byte in {n}: refused, no thread, no memory opened, the page says so", d.image() == d.stock and p[1][1] not in ("ON", "Active") and not d.threads and not d.opened, p)
        d = new(libs=("libObj.so", "viewUnified2.so")); p = d.menu(); ok("libInfraFsys.so not found in the program: the mod is not run", not d.threads and not d.opened and d.image() == d.stock, p); print("     list:", [x for x in p if x[0]])
    print("failed:", bad); sys.exit(bool(bad))
