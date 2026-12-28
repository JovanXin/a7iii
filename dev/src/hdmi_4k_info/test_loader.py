"""Hdmi4kInfo.mod through a whole loader (core.bin): folder scan, MODS page, settings page, byte check, ON, OFF, against Sony's 4.04 menu code.
SPDX-License-Identifier: GPL-3.0-only
Usage: test_loader.py CORE.bin [more loaders]   FW_LIB=folder with the libraries  LAB=root of the lab
The menu harness is AlphaPrism's own test (ext/prism/.../test_mlv2_ilce7m3_unicorn.py), run from there, not copied."""
import json, os, pathlib, struct, sys
LAB = pathlib.Path(os.environ.get("LAB", "/Users/jovanxin/a7iii-lab")); H = pathlib.Path(__file__).resolve().parent; FW = pathlib.Path(os.environ["FW_LIB"]); CORES = sys.argv[1:]
UP = LAB / "dev/src/loader_big/build/upstream"
src = (LAB / "ext/prism/tools/native_camera/mlv2/test_mlv2_ilce7m3_unicorn.py").read_text(); sys.argv = ["x", str(UP), str(FW)]
G = {"__name__": "harness"}; exec(compile(src[:src.index("# ---- 1. menu opens")], "harness", "exec"), G)
A, uc, VB, OB, MENU, RF, OI, ROWS, STRIDE, LABEL, VALUE = (G[k] for k in ("A", "uc", "VB", "OB", "MENU", "RF", "OI", "ROWS", "STRIDE", "LABEL", "VALUE")); PAGE = MENU + 0x1D4
MOD, OBJ = (H / "build/Hdmi4kInfo.mod").read_bytes(), (FW / "libObj.so").read_bytes(); SYM = json.loads((H / "build/symbols.json").read_text())
PLACES = [(VB + 0x2D2B7C, "b8f1000f02d12046fef742ff", "h4_view"), (OB + 0xB49448, "8a4273f0f7a84cf2a1029342", "h4_rule")]
WORDS = [VB + 0x2D2B89, VB + 0x2D2B8F, VB + 0x2D196D, VB + 0x2D1A0D, VB + 0x2D1A5D, OB + 0xB49455, OB + 0xC3C63D, OB + 0x101FC4, VB + 0x3B6A05, VB + 0x3BACE5]
bad = 0
def ok(n, c, more=""):
    global bad
    bad += not c; print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {more}"))

class Cam(G["Cam"]):
    def __init__(s, core, files, spoil=None):
        super().__init__(files, core=core); s.fps, s.reads = 3, 0
        s.m.mem_map(OB, 0x11F6000, uc.UC_PROT_READ | uc.UC_PROT_EXEC); s.m.mem_write(OB, OBJ[:0x11F6000])     # like the camera: not writable until the loader asks
        s.m.mem_write(OB + 0x101FC4, bytes.fromhex("1eff2fe1")); s.m.hook_add(uc.UC_HOOK_CODE, s.read, begin=OB + 0x101FC4, end=OB + 0x101FC4)
        if spoil: s.m.mem_write(spoil, b"\0")
        s.files["/proc/self/maps"] = "".join(f"{b:08x}-{b + n:08x} r-xp 00000000 fc:0f 2111       /usr/lib/{x}\n" for b, n, x in ((OB, 0x11F6000, "libObj.so"), (VB, 0x84A000, "viewUnified2.so"))).encode()
        s.stock = s.image()
    def read(s, m, a, n, d):                       # Bkup_Read: good (0), one byte
        s.reads += 1; m.mem_write(m.reg_read(A.UC_ARM_REG_R1), bytes([s.fps])); m.reg_write(A.UC_ARM_REG_R0, 0)
    def image(s): return bytes(s.m.mem_read(VB, 0x84A000)), bytes(s.m.mem_read(OB, 0x11F6000))
    def syscall(s, m, intno, x):
        n, r0, r1 = (m.reg_read(getattr(A, f"UC_ARM_REG_R{i}")) for i in (7, 0, 1))
        if n == 195:                               # stat64: the 48-place loader asks for size and time
            p = s.cstr(r0)
            if p not in s.files: return m.reg_write(A.UC_ARM_REG_R0, 0xFFFFFFFE)
            b = bytearray(104); struct.pack_into("<Q", b, 48, len(s.files[p])); struct.pack_into("<2I", b, 80, 5, 7); struct.pack_into("<Q", b, 96, 1000 + len(p)); m.mem_write(r1, bytes(b)); return m.reg_write(A.UC_ARM_REG_R0, 0)
        if n == 91: return m.reg_write(A.UC_ARM_REG_R0, 0)
        super().syscall(m, intno, x)
    def menu(s): G["set_root_resume"](s); s.call(VB + 0x5828C8, MENU, s.root); G["refresh_resume"](s); return s.page()
    def rows(s):                                   # what the page prints now
        t = dict(s.texts); return [(t.get(ROWS + i * STRIDE + LABEL), t.get(ROWS + i * STRIDE + VALUE)) for i in range(6)]
    def page(s, r=0): s.m.mem_write(PAGE, struct.pack("<3I", 7, 1, r)); s.texts.clear(); s.call(VB + RF, MENU, 0); return s.rows()
    def press(s, r):
        tab = s.u32(s.u32(s.root + 4) + 24); leaf = s.u32(s.u32(s.u32(s.u32(tab + 4)) + 4) + 4 * r); s.m.mem_write(PAGE, struct.pack("<3I", 7, 1, r)); s.texts.clear(); s.call(VB + OI, MENU, leaf); return s.page(r)
    def code(s, m, pc, size, _): super().code(m, pc, size, _)
    def at(s, a, n): return bytes(s.m.mem_read(a, n))

for core in CORES:
    blob = pathlib.Path(core).read_bytes(); print(f"== {core} ({len(blob)} bytes)")
    new = lambda **k: Cam(blob, {"/tmp_bt/mods/Hdmi4kInfo.mod": MOD, "/tmp_bt/mods/Hello.mod": G["HELLO"]}, **k)
    c = new(); p = c.menu(); names = [a for a, _ in p]; ok("the file is accepted and listed, switched OFF", "HDMI 4K Info" in names and p[names.index("HDMI 4K Info")][1].startswith("OFF"), p)
    ok("listing it changes nothing", c.image() == c.stock and c.reads == 0); row = names.index("HDMI 4K Info")
    p = c.press(row); ok("its settings page: the two settings and their defaults", [x[0] for x in p[:4]] == ["< Back", "Mod Status", "Frame rates", "Face tracking"] and (p[2][1], p[3][1]) == ("24p only", "Off"), p)
    ok("opening the settings page changes nothing", c.image() == c.stock)
    p = c.press(1); ok("Mod Status: ON", p[1][1] == "ON", p); b = [c.at(a, 12) for a, _, _ in PLACES]; to = [struct.unpack("<I", x[8:])[0] for x in b]
    ok("both places hold the jump into the mod", all(x[:8].hex() == "dff804f000bf00bf" for x in b) and to[0] - to[1] == SYM["h4_view"] - SYM["h4_rule"], [x.hex() for x in b]); base = to[0] - (SYM["h4_view"] | 1)
    ok("nothing else in either library is changed", all(bytes(x) == y for x, y in zip([bytearray(i) for i in c.image()], [bytes(bytearray(st[:o]) + bytearray(n) + bytearray(st[o + 12:])) for st, o, n in ((c.stock[0], 0x2D2B7C, b[0]), (c.stock[1], 0xB49448, b[1]))])))
    ok("every address in the mod points at the right place of the running libraries", list(struct.unpack("<10I", c.at(base + (SYM["h4_view_back"] & ~1), 40))) == WORDS, [hex(x) for x in struct.unpack("<10I", c.at(base + (SYM["h4_view_back"] & ~1), 40))])
    bss = base + SYM["__smod_bss"]; st = lambda: (c.at(bss, 2), struct.unpack("<2I", c.at(bss + 16, 8)))
    ok("it runs with the defaults and has read the frame rate once", st() == (b"\0\0", (1, 1)) and c.reads == 1, (st(), c.reads))
    p = c.press(2); ok("Frame rates changed while ON: the page and the running mod agree", p[2][1] == "24p, 25p, 30p" and st()[0] == b"\1\0", (p, st())); p = c.press(3); ok("Face tracking changed while ON: the same", p[3][1] == "On" and st()[0] == b"\1\1", (p, st()))
    p = c.press(1); ok("Mod Status: OFF, every byte is Sony's again", p[1][1] == "OFF" and c.image() == c.stock, p)
    p = c.press(1); ok("ON again: the chosen settings are kept", p[1][1] == "ON" and st()[0] == b"\1\1", (p, st())); c.press(1); ok("OFF again", c.image() == c.stock)
    for n, a in (("viewUnified2", PLACES[0][0] + 3), ("libObj", PLACES[1][0] + 2)):
        d = new(spoil=a); d.menu(); d.press(row); p = d.press(1); ok(f"one foreign byte in {n} (other firmware, other mod): refused, nothing changed, the page says so", d.image() == d.stock and p[1][1] not in ("ON", "Active") and d.reads == 0, p); print("     the page says:", p[1])
    d = new(); d.files["/proc/self/maps"] = d.files["/proc/self/maps"].splitlines(True)[1]; p = d.menu(); ok("libObj.so not found: the mod is not run", d.image() == d.stock and d.reads == 0, p); print("     list:", [x for x in p if x[0]])
print("failed:", bad); sys.exit(bool(bad))
