"""Hdmi4kInfo.mod against Sony's own code: viewUnified2.so and libObj.so 4.04 in Unicorn, switched ON and OFF by the real loader's code.
SPDX-License-Identifier: GPL-3.0-only
FW_LIB=folder with the libraries  CORE_BIN=the loader (default: components/core.bin)  LAB=root of the lab (for the clash test)"""
import importlib.util, io, json, os, pathlib, random, re, struct, sys, tarfile
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_INTR, UC_HOOK_CODE
import unicorn.arm_const as A
H = pathlib.Path(__file__).resolve().parent; FW = pathlib.Path(os.environ["FW_LIB"]); LAB = pathlib.Path(os.environ.get("LAB", "/Users/jovanxin/a7iii-lab"))
SRC = pathlib.Path(os.environ.get("LAB_SRC") or next(p for p in (H.parent, H.parent.parent / "src") if (p / "mod_common").is_dir()))
sp = importlib.util.spec_from_file_location("core_sim", SRC / "mod_common/core_sim.py"); CS = importlib.util.module_from_spec(sp); sp.loader.exec_module(CS)
VREF, OREF, MODB, STK, HEAP, END, FEXT = 0x1436C000, 0x062C0000, 0x40000000, 0x60000000, 0x50000000, 0x70000000, 0x100
VH, OH, ENTER, EXIT, USB, RULE = 0x2D2B7C, 0xB49448, 0x2D2B10, 0x2D2A88, 0x2D29F8, 0xB3F520
bad = 0
def ok(n, c, more=""):
    global bad
    bad += not c; print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {more}"))
VRAW, ORAW = (FW / "viewUnified2.so").read_bytes(), (FW / "libObj.so").read_bytes()
def segs(raw): return [(p["p_vaddr"], p.data()) for p in ELFFile(io.BytesIO(raw)).iter_segments() if p["p_type"] == "PT_LOAD" and p["p_filesz"]]
VSEG, OSEG = segs(VRAW), segs(ORAW)

class Mod:                                        # the .mod file, read as the loader reads it
    def __init__(s, b):
        s.magic, s.ver, s.flags = struct.unpack_from("<3I", b); s.name = b[12:44].split(b"\0")[0].decode("latin1"); s.hooks = []
        s.csz, _, s.bss, s.on, s.off, n = struct.unpack_from("<6I", b, 44)
        for i in range(n):
            t, size, fix = struct.unpack_from("<IBB", b, 68 + 40 * i); o = 68 + 40 * i + 8; s.hooks.append((t, b[o:o + size], bytearray(b[o + 16:o + 16 + size]), fix))
        s.code = bytearray(b[68 + 40 * n:68 + 40 * n + s.csz]); t = b[68 + 40 * n + s.csz:]; s.rel, s.libs = [], []
        if s.flags & 4:
            _, nl, nr = struct.unpack_from("<IHH", t)
            s.libs = [struct.unpack_from("<II24s", t, 8 + 32 * i) for i in range(nl)]; s.rel = [struct.unpack_from("<I", t, 8 + 32 * nl + 4 * i)[0] for i in range(nr)]
    def at(s, base):                              # hooks and code for libraries at other places (RLC1), base: name -> start
        d = [base[n.split(b"\0")[0].decode()] - lo for lo, hi, n in s.libs]; code = bytearray(s.code)
        for r in s.rel: o, l = r & 0xFFFFFF, r >> 24; struct.pack_into("<I", code, o, struct.unpack_from("<I", code, o)[0] + d[l])
        out = []
        for t, orig, tmpl, fix in s.hooks:
            tm = bytearray(tmpl)
            if fix < len(orig) - 3: struct.pack_into("<I", tm, fix, struct.unpack_from("<I", tm, fix)[0] + MODB)
            out.append((t + next(x for x, (lo, hi, _) in zip(d, s.libs) if lo <= t < hi), bytes(orig), bytes(tm)))
        return bytes(code), out
MOD = Mod((H / "build/Hdmi4kInfo.mod").read_bytes())
STUBS = {0x2838B4: "obj", 0x2838E6: "mode", 0x40E924: "layout", 0x40E58C: "end", 0x2D125C: "line4", 0x2D190C: "hdmi", 0x2D193C: "infodisp", 0x2D1444: "path",
         0x2D26BC: "refresh", 0x2D196C: "info=1", 0x2D1A0C: "info=0", 0x2D19BC: "face=3", 0x2D1A5C: "face=7", 0x3B6A04: "util", 0x3BACE4: "not4k"}

class Cam:
    def __init__(s, cfg=(0, 1), vb=VREF, ob=OREF, spoil=None):
        s.uc = u = Uc(UC_ARCH_ARM, UC_MODE_THUMB); s.vb, s.ob = vb, ob; u.mem_map(vb, 0xA62000); u.mem_map(ob, 0x12F0000)
        for a, n in ((MODB, 0x10000), (STK, 0x20000), (HEAP, 0x10000), (END, 0x1000)): u.mem_map(a, n)
        for b, sg in ((vb, VSEG), (ob, OSEG)):
            for v, d in sg: u.mem_write(b + v, d)
        s.calls, s.ret, s.set, s.syslog = [], {"line4": 1, "hdmi": 1, "infodisp": 0, "util": HEAP, "not4k": 0}, {0x01070C9A: 3, 0x01070EE6: 0}, b""
        if spoil: u.mem_write(spoil, b"\0")
        s.msgs = 0; u.mem_write(END + 0x100, b"\x70\x47"); u.hook_add(UC_HOOK_CODE, s.reader, begin=END + 0x100, end=END + 0x100)
        s.plt(0x101FC4, ob + 0x15B2CD); s.plt(0x1058F0, END | 0x101)      # Sony's own Bkup_Read runs; only libbackup's message is answered here
        u.mem_write(ob + 0x126AE58 + 0x6C40, struct.pack("<I", HEAP + 0x200))   # its trace switches: all off
        s.stock = s.image(); s.real = {a: bytes(u.mem_read(vb + a, 2)) for a in STUBS}
        code, hooks = MOD.at({"viewUnified2.so": vb, "libObj.so": ob}); u.mem_write(MODB, code + bytes(MOD.bss)); u.mem_write(MODB + SYM["__smod_bss"], bytes(cfg))
        s.core = CS.CoreSim(u, END, STK + 0x1F000, MOD.name, MODB, MOD.csz, MOD.bss, MOD.on, MOD.off, MOD.flags)
        for a, o, t in hooks: s.core.hook(a, o, t)
        u.hook_add(UC_HOOK_INTR, s.svc)
    def svc(s, u, n, d):
        if s.core.owns(u.reg_read(A.UC_ARM_REG_PC)): return s.core.svc(u)
        nr = u.reg_read(A.UC_ARM_REG_R7); assert nr in (4, 5, 6), nr
        if nr == 4: s.syslog += bytes(u.mem_read(u.reg_read(A.UC_ARM_REG_R1), u.reg_read(A.UC_ARM_REG_R2)))
        u.reg_write(A.UC_ARM_REG_R0, {4: u.reg_read(A.UC_ARM_REG_R2), 5: 0x50, 6: 0}[nr])
    def image(s): return bytes(s.uc.mem_read(s.vb, 0x849000)), bytes(s.uc.mem_read(s.ob, 0x11F6000))
    def stub(s, name):
        def f(u, a, n, d):
            r = [u.reg_read(getattr(A, f"UC_ARM_REG_R{i}")) for i in range(4)]
            s.calls.append((name, r[1] if name == "path" else None)); u.reg_write(A.UC_ARM_REG_R0, s.ret.get(name, r[0]))
        return f
    def plt(s, a, to):                             # point a library's import stub (three ARM instructions) at a function
        i = struct.unpack("<3I", s.uc.mem_read(s.ob + a, 12)); im = lambda w: (w & 0xFF) >> 2 * (w >> 8 & 15) | (w & 0xFF) << (32 - 2 * (w >> 8 & 15)) & 0xFFFFFFFF
        assert i[0] >> 12 == 0xE28FC and i[1] >> 12 == 0xE28CC and i[2] >> 12 == 0xE5BCF, [hex(x) for x in i]
        s.uc.mem_write(s.ob + a + 8 + im(i[0]) + im(i[1]) + (i[2] & 0xFFF), struct.pack("<I", to))
    def reader(s, u, a, n, d):                     # Backup_read(id, buffer) of libbackup.so: 1 = good, -1 = not. A message that waits for its answer
        i, p = u.reg_read(A.UC_ARM_REG_R0), u.reg_read(A.UC_ARM_REG_R1); v = s.set.get(i); s.msgs += 1
        if v is not None: u.mem_write(p, bytes([v]))
        u.reg_write(A.UC_ARM_REG_R0, 0xFFFFFFFF if v is None else 1)
    def call(s, fn, r0=0, r1=0, r2=0, r3=0, stack=()):
        u = s.uc; keep = {getattr(A, f"UC_ARM_REG_R{i}"): 0x1000 + i for i in range(4, 12)}; top = STK + 0x10000
        for k, v in keep.items(): u.reg_write(k, v)
        for i, v in enumerate((r0, r1, r2, r3)): u.reg_write(getattr(A, f"UC_ARM_REG_R{i}"), v)
        if stack: u.mem_write(top, struct.pack(f"<{len(stack)}I", *stack))
        u.reg_write(A.UC_ARM_REG_SP, top); u.reg_write(A.UC_ARM_REG_LR, END | 1); u.emu_start(fn | 1, END, count=20000)
        assert u.reg_read(A.UC_ARM_REG_PC) == END and u.reg_read(A.UC_ARM_REG_SP) == top and all(u.reg_read(k) == v for k, v in keep.items()), f"registers or return {hex(u.reg_read(A.UC_ARM_REG_PC))}"
        return u.reg_read(A.UC_ARM_REG_R0)
    def view(s, fn=ENTER, flag=0):                 # Sony's function with its helpers answered from here; what it calls, in order
        hk = []
        for a, n in STUBS.items(): s.uc.mem_write(s.vb + a, b"\x70\x47"); hk.append(s.uc.hook_add(UC_HOOK_CODE, s.stub(n), begin=s.vb + a, end=s.vb + a))
        s.uc.ctl_flush_tb(); s.calls = []; s.call(s.vb + fn, HEAP + 0x100, flag)
        for h in hk: s.uc.hook_del(h)
        for a, b in s.real.items(): s.uc.mem_write(s.vb + a, b)
        s.uc.ctl_flush_tb(); return [n if p is None else f"{n}({p})" for n, p in s.calls]
    def rules(s, qs):                              # Sony's rule function: (cause, its value, forced setting, its value now) -> (answer, forced?, forced value)
        out, before = [], s.msgs
        for q in qs: s.uc.mem_write(HEAP + 0x40, bytes(8)); r = s.call(s.ob + RULE, 0, q[0], q[1], q[2], (q[3], HEAP + 0x40)); out.append((r, *struct.unpack("<II", s.uc.mem_read(HEAP + 0x40, 8))))
        s.waits = s.msgs - before; return out
SYM = json.loads((H / "build/symbols.json").read_text())

ok("the loader has two places to change, each 12 bytes of Sony's code", [(t, len(o)) for t, o, _, _ in MOD.hooks] == [(VREF + VH, 12), (OREF + OH, 12)])
ok("those bytes are the ones in the 4.04 files", VRAW[VH:VH + 12] == MOD.hooks[0][1] and ORAW[OH:OH + 12] == MOD.hooks[1][1])
DY = {s["st_value"] & ~1: s.name for s in ELFFile(io.BytesIO(VRAW)).get_section_by_name(".dynsym").iter_symbols() if s["st_value"]}
ok("the functions called are Sony's: 4K test, its object, the HDMI mode", (DY[0x3BACE4], DY[0x3B6A04], DY[ENTER]) == ("_ZN19CmnViewBigModelUtil11isNot4kModeEv", "_ZN19CmnViewBigModelUtil11getInstanceEv", "_ZN27CmnViewDisplayDeviceControl23enterConcurrentHdmiModeEb"))
ok("the settings reader is Sony's BackupManager::Bkup_Read", json.loads((LAB / "fw404/libObj_plt.json").read_text()).get("0x101fc4") == "_ZN13BackupManager9Bkup_ReadEiPv")

c = Cam(); STOCKSEQ = c.view(); ok("without the mod: info layer off, face frame on camera only", STOCKSEQ[-3:] == ["info=0", "face=3", "end"], STOCKSEQ)
ok("OFF at the start", c.core.state() in ("OFF", ""), c.core.state())
usb = c.view(USB); ok("Sony itself joins this video path and the info layer (HDMI + USB mode)", [x for x in usb if x.startswith(("path", "info=", "face="))] == [next(x for x in STOCKSEQ if x.startswith("path")), "info=1", "face=3"], usb)
c.core.press(); ok("ON", c.core.state() not in ("ERR", "OFF"), c.core.state()); on = c.view()
want = STOCKSEQ[:-3] + ["util", "not4k", "info=1", "face=7", "end"]
ok("ON, 4K 24p, card + HDMI: same steps, then info layer on and face frame on HDMI too", on == want, on)
ok("the video path is asked for exactly as before", [x for x in on if x.startswith("path")] == [x for x in STOCKSEQ if x.startswith("path")])
def like_stock(name, **k):
    r, st = dict(c.ret), dict(c.set); c.ret.update({a: b for a, b in k.items() if isinstance(a, str) and a in c.ret}); c.set.update(k.get("sets", {})); got = [x for x in c.view(flag=k.get("flag", 0)) if x not in ("util", "not4k")]
    c.core.press(); ref = c.view(flag=k.get("flag", 0)); c.core.press(); c.ret, c.set = r, st; ok(name, got == ref, (got, ref))
like_stock("HD movie or photo: as Sony", not4k=1)
like_stock("4K Output Sel. = HDMI Only: clean picture for the recorder, as Sony", sets={0x01070EE6: 1})
like_stock("30p with 'Frame rates: 24p only': as Sony", sets={0x01070C9A: 2})
like_stock("a setting that cannot be read: as Sony", sets={0x01070C9A: None})
like_stock("no HDMI cable: nothing", hdmi=0); like_stock("HDMI Info. Display On: as Sony", infodisp=1); like_stock("Sony's own flag set: as Sony", flag=1); like_stock("no helper object yet: as Sony", util=0)
c.uc.mem_write(MODB + SYM["__smod_bss"], b"\1\1"); c.set[0x01070C9A] = 2; ok("30p with '24p, 25p, 30p': info and face frame on HDMI", c.view() == want, c.view())
c.uc.mem_write(MODB + SYM["__smod_bss"], b"\0\0"); c.set[0x01070C9A] = 3; ok("Face tracking Off: only the info layer, face frame as Sony", c.view() == STOCKSEQ[:-3] + ["util", "not4k", "info=1", "face=3", "end"], c.view())

d = Cam(cfg=(0, 0)); d.core.press(); ok("as it comes (Face tracking Off): only the info layer", d.view() == STOCKSEQ[:-3] + ["util", "not4k", "info=1", "face=3", "end"], d.view())
LOST = (0xC0A0, 0x23DA, 0xC0A1, 0x23DD); FACE = (0xC0A1, 0x23DE, 0x9F6A, 0xFFFF)
ref = Cam(); a = ref.rules([LOST, FACE]); ok("without the mod: HDMI takes the face resource, that state forces Face AF off", a[0] == (0x3A, 1, 0x23DE) and a[1][1] == 1, a)
c = Cam(); c.core.press(); ok("ON at 24p, before Sony has set up the monitor even once: HDMI does not take it any more", c.rules([LOST]) == [(0, 0, 0)], c.rules([LOST]))
ok("the rule hook reads no setting, so it never waits for another task", c.waits == 0 and c.msgs == 1, (c.waits, c.msgs))
c.set[0x01070C9A] = 2; ok("frame rate changed, monitor not set up again yet: still the old answer (README step 4)", c.rules([LOST]) == [(0, 0, 0)])
c.view(); ok("30p with '24p only', once the monitor is set up: Sony's rule counts again", c.rules([LOST]) == a[:1]); c.uc.mem_write(MODB + SYM["__smod_bss"], b"\1\1"); ok("30p with all rates: lifted", c.rules([LOST]) == [(0, 0, 0)])
e = Cam(); e.set[0x01070C9A] = 2; e.core.press(); ok("switched ON at 30p with '24p only': Sony's rule counts", e.rules([LOST]) == a[:1])
d = Cam(cfg=(0, 0)); d.core.press(); ok("as it comes (Face tracking Off): Sony's rule counts", d.rules([LOST]) == a[:1])
e = Cam(); e.set[0x01070C9A] = None; e.core.press(); ok("frame rate not readable at ON: Sony's rule counts", e.rules([LOST]) == a[:1])
c.uc.mem_write(MODB + SYM["__smod_bss"], b"\1\0"); ok("Face tracking Off: Sony's rule counts", c.rules([LOST]) == a[:1]); c.uc.mem_write(MODB + SYM["__smod_bss"], b"\0\1"); c.set[0x01070C9A] = 3; c.view()
import numpy as np
hw = np.frombuffer(ORAW[RULE:0xC55A14], "<u2").astype(np.int64); x, y = hw[:-1], hw[1:]; k = np.nonzero(((x & 0xFBF0) == 0xF240) & ((y & 0x8000) == 0))[0]; X, Y = x[k], y[k]
imm = sorted({int(v) for v in ((X & 15) << 12) | (((X >> 10) & 1) << 11) | (((Y >> 12) & 7) << 8) | (Y & 255)}); par = [v for v in imm if v >= 0x9500]; val = [v for v in imm if v < 0x9500] + list(range(0x40)); R = random.Random(404)
Q = [(p, v, 0xC0A1, n) for p, v in ((0x9507, 0x4CB), (0x9507, 0x23CC), (0x9503, 3), (0x9AE1, 0x573), (0x9AE1, 0x575), (0x9ACD, 0x557), (0x9ACD, 0x558)) for n in (0x23DB, 0x23DC, 0x23DD, 0x23DE, 0x23DF)]
Q += [(0xC0A1, v, f, 0) for v in (0x23DE, 0x23DF) for f in par] + [(0xC0A0, v, f, 0x23DD) for v in (0x23D9, 0x23DB) for f in (0xC0A1, 0x9F6A)]
Q += [(0xC0A0, 0x23DA, f, n) for f in par if f != 0xC0A1 for n in (0, 0x23DD)]
Q += [(R.choice(par), R.choice(val), R.choice(par), R.choice(val)) for _ in range(12000)]
r0, r1 = ref.rules(Q), c.rules(Q); ok(f"all other rules answer as before ({len(Q)} questions, {sum(1 for r in r0 if r[1])} of them hit a rule)", r0 == r1, [(q, m, n) for q, m, n in zip(Q, r0, r1) if m != n][:3])
ok("and none of them waited for another task", c.waits == 0, c.waits)
ok("4K movie with proxy still switches faces off", c.rules([(0x9ACD, 0x557, 0xC0A1, 0x23DD)]) == [(0x3A, 1, 0x23DF)])

c = Cam(); c.core.press(); c.view(); c.core.press(); ok("OFF: every byte of both libraries is Sony's again", c.image() == c.stock and c.core.state() in ("OFF", ""), c.core.state()); ok("OFF: the next call is as before", c.view() == STOCKSEQ); ok("OFF: the rule counts again", c.rules([LOST]) == a[:1])
c.core.press(); ok("ON a second time", c.view() == want); c.core.press(); ok("and OFF", c.image() == c.stock)
ok("log", b"h4_on" in c.syslog and b"h4_given" in c.syslog, c.syslog[:80])
def why(**k):                                    # the last line of the log after one call of Sony's function and OFF
    c = Cam(); c.ret.update({a: b for a, b in k.items() if a in c.ret}); c.set.update(k.get("sets", {})); c.core.press(); c.view(); c.core.press(); return c.syslog.decode().strip().splitlines()[-1].split()
w = [why(), why(not4k=1), why(sets={0x01070EE6: 2}), why(sets={0x01070C9A: 2})]
ok("the log says why it held back: fine, not 4K, HDMI Only, not 24p", [x[0] for x in w] == ["h4_last"] * 4 and [int(x[1], 16) for x in w] == [0x10000, 0x10001, 0x10200, 0], w)
d = Cam(vb=0x20000000, ob=0x10000000); d.core.press(); ok("libraries at other addresses: the same", d.view() == want and d.rules([LOST]) == [(0, 0, 0)]); d.core.press(); ok("and OFF there", d.image() == d.stock)

def jumps(raw, lo, hi, place):                    # follow the function's own control flow from its start: who jumps between the ends of `place`
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    md, seen, todo, hit, tables = Cs(CS_ARCH_ARM, CS_MODE_THUMB), set(), [lo], [], 0
    while todo:
        a = todo.pop()
        while a not in seen and lo <= a < hi:
            i = next(md.disasm_lite(raw[a:a + 4], a), None)
            if i is None: break
            seen.add(a); _, n, m, op = i; m = m.split(".")[0]
            if m in ("cbz", "cbnz") or (re.fullmatch(r"b(eq|ne|cs|hs|cc|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le)?", m) and "#" in op):
                t = int(op.split("#")[1], 0); todo.append(t); hit += [(hex(a), hex(t))] if place < t < place + 12 else []
            if m in ("tbb", "tbh"):                   # a table of forward distances right behind the instruction; it ends where its nearest target begins
                w, b, k, near, tables = 1 + (m == "tbh"), a + 4, 0, hi, tables + 1
                while b + k * w < near:
                    t = b + 2 * int.from_bytes(raw[b + k * w:b + k * w + w], "little"); k += 1
                    if t > b: near = min(near, t); todo.append(t); hit += [(hex(a), hex(t))] if place < t < place + 12 else []
                break
            if m in ("b", "bx") or (m == "pop" and "pc" in op) or op.startswith("pc,"): break
            a += n
    return hit, tables, len(seen), {place, place + 12} <= seen | {place + 12}
for n, raw, lo, hi, pl in (("viewUnified2", VRAW, ENTER, 0x2D2BB0, VH), ("libObj", ORAW, RULE, 0xC55A40, OH)):
    hit, tb, cnt, there = jumps(raw, lo, hi, pl); ok(f"{n}: nothing in Sony's function jumps into the middle of the place ({cnt} instructions and {tb} jump tables followed)", not hit and there and cnt > 40, (hit, tb, cnt, there))

ok("and the scan finds a jump where there is one", jumps(ORAW, RULE, 0xC55A40, 0xB49440)[0] and jumps(VRAW, ENTER, 0x2D2BB0, VH - 4)[0])

# clash: every other mod's places against ours (12 bytes each), and every address-like number in the sources
MINE = [(VREF + VH, VREF + VH + 12), (OREF + OH, OREF + OH + 12)]; mods = {}
for p in sorted([*(LAB / "dev/src").glob("*/build/*.mod"), *(LAB / "dev/components").rglob("*.mod"), *(LAB / "dev/port").glob("*/build/*.mod")]):
    if p.name != "Hdmi4kInfo.mod": mods[str(p.relative_to(LAB))] = p.read_bytes()          # not itself, nor a copy of it
for t in (LAB / "ext/upstream_main").rglob("MLV2.TAR"):
    with tarfile.open(t) as f:
        for m in f.getmembers():
            if m.name.endswith(".mod"): mods[f"{t.parent.name}:{m.name}"] = f.extractfile(m).read()
hits, n, odd = [], 0, []
for name, b in mods.items():
    if struct.unpack_from("<I", b, 4)[0] != 2: odd.append(name); continue
    m = Mod(b); n += len(m.hooks); odd += [name] if m.flags & 64 else []
    hits += [(name, hex(t)) for t, o, _, _ in m.hooks if any(t < hi and t + len(o) > lo for lo, hi in MINE)]
ok(f"no place of {len(mods)} other mod files ({n} hooks) touches ours", n > 50 and not hits, (n, hits)); ok("all of them could be read", not odd, odd)
near, files = [], 0
for root in (LAB / "dev/src", LAB / "ext/upstream_main/src"):
    for p in root.rglob("*"):
        if p.suffix in (".c", ".h", ".S", ".py", ".json") and p.is_file() and p.parent != H:
            files += 1
            for g in re.finditer(r"0x([0-9a-fA-F]{5,8})\b", p.read_text(errors="replace")):
                v = int(g[1], 16)
                if any(lo - 32 <= v < hi for lo, hi in MINE + [(VH, VH + 12), (OH, OH + 12), (0x2D2B3C, 0x2D2B8E)]): near.append((str(p.relative_to(LAB)), g[0]))
ok(f"no number in {files} source files names one of our places", files > 100 and not near, near[:6])
print("failed:", bad); sys.exit(bool(bad))
