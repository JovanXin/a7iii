#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Runs the finished PhotoMotion.mod (ARM code, as packed) with the real loader (CORE_BIN), against the bytes of the real 4.04 libraries and the
made-up camera of t/photo_motion/sim.py. The camera core's pages are mapped READ-ONLY: a write by the mod would stop the test.
  test_photo_motion_unicorn.py [group ...]     groups: basic refuse burst life card noise long both wide
FW_LIB, AVCAM, CORE_BIN: tools/kitenv.sh. Files the mod writes are kept in OUT (default: t/photo_motion/out)."""
import ctypes, json, mmap, os, pathlib, struct, sys
sys.dont_write_bytecode = True
from unicorn import *
from unicorn.arm_const import *
HERE = pathlib.Path(__file__).resolve().parent; LAB = HERE.parents[2]
sys.path[:0] = [str(LAB / "t/photo_motion"), str(HERE.parent / "mod_common"), str(HERE)]
import sim; from sim import Photo, Session
import core_sim; from core_sim import CoreSim
import photo_motion_read as rd
RAW = pathlib.Path(os.environ.get("MOD_PATH", HERE / "build/PhotoMotion.mod")).read_bytes()
SYM = json.loads((HERE / "build/symbols.json").read_text())
REF = {"libObj.so": 0x062C0000, "libInfraFsys.so": 0x04C50000}; LIVE = {"libObj.so": 0x09000000, "libInfraFsys.so": 0x07000000}
LIBS = {k: next(p for d in os.environ["FW_LIB"].split(":") for p in (pathlib.Path(d) / k, pathlib.Path(d + "2") / k) if p.exists()).read_bytes() for k in REF}
AV = pathlib.Path(os.environ["AVCAM"]).read_bytes()
magic, ver, flags, name, CSZ, _, BSS, ON, OFF, NH = struct.unpack_from("<III32sIIIIII", RAW)
assert magic == 0x444F4D53 and ver == 2 and flags & 4 and not flags & 32 and NH == 0 and name.split(b"\0")[0] == b"Photo Motion"
def placed(raw, csz):
    """The code of a .mod with its library addresses moved to where the libraries stand here, as the loader does it (RLC1)."""
    code = bytearray(raw[68:68 + csz]); pos = 68 + csz; tag, nl, nr = struct.unpack_from("<IHH", raw, pos); pos += 8; mv = []
    if tag != 0x31434C52: return code
    for _ in range(nl): mv.append(LIVE[raw[pos + 8:pos + 32].split(b"\0")[0].decode()] - struct.unpack_from("<I", raw, pos)[0]); pos += 32
    for _ in range(nr):
        e, = struct.unpack_from("<I", raw, pos); pos += 4; o = e & 0xFFFFFF; struct.pack_into("<I", code, o, (struct.unpack_from("<I", code, o)[0] + mv[e >> 24]) & 0xFFFFFFFF)
    return code
CODE = placed(RAW, CSZ)
FN = [next(r - REF[k] + LIVE[k] for k in ("libObj.so", "libInfraFsys.so") if r >= REF[k]) for r in (0x063C430C, 0x063C1D7C, 0x04C6BFE5, 0x04C68811, 0x04C683E9, 0x04C69ECD, 0x04C67DD1)]
NAMES = dict(zip((f & ~1 for f in FN), ("thread", "detach", "open", "write", "close", "mkdir", "drives"))); FSYS = 0x04CF99B8 - REF["libInfraFsys.so"] + LIVE["libInfraFsys.so"]
B, HEAP, UISP, WKSP, HALT, BIG, MEM = 0x50000000, 0x51000000, 0x52100000, 0x52200000, 0x5F000000, 0x60000000, 0x250000
VIEWS = {0x0460E: 2, 0x040BD: 1, 0x04681: 1, 0x0432F: 1, 0x04685: 1, 0x04310: 1, 0x04339: 1, 0x04312: 1, 0x0467E: 3, 0x046FB: 1, 0x04613: 1, 0x0431F: 2, 0x04617: 1, 0x04702: 1, 0x04614: 1, 0x03877: 1, 0x035C6: 1}
AT = {p: 0x70000000 + 0x10000 * i for i, p in enumerate(VIEWS)}
REGS = [globals()[f"UC_ARM_REG_R{i}"] for i in range(13)] + [UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR]
R = REGS[:13]


class Core(CoreSim):
    def call(self, fn):                                    # as in core_sim.py, but the mod may sleep in it while its thread goes on
        mu, cam = self.mu, self.cam
        mu.reg_write(UC_ARM_REG_R0, self.REC); mu.reg_write(UC_ARM_REG_SP, self.sp); mu.reg_write(UC_ARM_REG_LR, self.stop | 1)
        mu.ctl_flush_tb(); mu.reg_write(UC_ARM_REG_CPSR, mu.reg_read(UC_ARM_REG_CPSR) & ~0x0600FC00); pc = (self.BASE + fn) | 1
        while True:
            cam.who, cam.slept = "ui", None; mu.emu_start(pc, self.stop)
            if cam.slept is None: return mu.reg_read(UC_ARM_REG_R0)
            keep = {r: mu.reg_read(r) for r in REGS}; cam.until(cam.us + cam.slept)
            for r, v in keep.items(): mu.reg_write(r, v)
            pc = keep[UC_ARM_REG_PC] | 1


class Cam:
    def __init__(s, ses=None, start=1_000_000, no_thread=False, no_mem=False, no_view=None, bad=None, cards=("mmca1",), full=False, late=0.0, slow=3000, wlimit=None):
        u = s.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB); s.ses = ses or Session(); s.us0 = start; s.us = start
        s.opt = dict(no_thread=no_thread, no_mem=no_mem, no_view=no_view, full=full, late=late, slow=slow); s.cards = list(cards)
        for b, n in ((B, 0x20000), (HEAP, 0x100000), (UISP - 0x100000, 0x100000), (WKSP - 0x100000, 0x100000), (HALT, 0x1000), (BIG, MEM)): u.mem_map(b, n)
        for k, b in LIBS.items():
            u.mem_map(LIVE[k], (len(b) + 0x400000) & ~0xFFFFF); u.mem_write(LIVE[k], b)
            u.hook_add(UC_HOOK_CODE, s.sony, begin=LIVE[k], end=LIVE[k] + 0x3FFFFF); u.hook_add(UC_HOOK_MEM_WRITE, s.bad_write, begin=LIVE[k], end=LIVE[k] + 0x3FFFFF)
        for p, n in VIEWS.items(): u.mem_map(AT[p], 0x1000 * n, UC_PROT_READ)
        s.poke(0x03877000, AV[0x2B1000:0x2B2000]); s.poke(0x035C6000, AV[:0x1000]); s.poke(0x04702000, AV[0x04702000 - 0x035C6000:][:0x1000]); s.poke(0x04614A9E, sim.routine1.b)
        import bk
        s.pages = {(pg, k): bytearray(bk.item(0x170000 + pg)[1]) for pg in (4, 5, 6, 16) for k in (0, 1)}; s.pages[16, 1][0xB8] ^= 1
        for (pg, k), at in {(4, 0): 0x857, (4, 1): 0x957, (5, 0): 0x1F57, (5, 1): 0x1A57, (6, 0): 0x2157, (6, 1): 0x1B57, (16, 0): 0xB57, (16, 1): 0x2657}.items():
            s.poke(0x0467E000 + at, s.pages[pg, k]); s.poke(0x046FB000 + (0xA50 if k else 0x9F4) + 4 * pg, struct.pack("<I", 0x6467E000 + at))
        for pg, item, at in ((0x100, 0x170000, 0x0460EB2C), (0x101, 0x030099, 0x04617126)): s.pages[pg, 0] = bk.item(item)[1]; s.poke(at, s.pages[pg, 0])
        for pg, at in ((0x102, 0x04702EE4), (0x103, 0x04614A9E)): s.pages[pg, 0] = bytes(u.mem_read(AT[at >> 12] + (at & 0xFFF), 256))
        if bad == "core": s.poke(0x03877DC4, b"\0")
        elif bad == "other firmware": s.poke(0x035C6004, b"XXXX")
        elif bad: a = next(k for k, v in NAMES.items() if v == bad); u.mem_write(a + 5, bytes([u.mem_read(a + 5, 1)[0] ^ 1]))
        for i, d in enumerate(["nflasha10"] + s.cards): u.mem_write(FSYS + 4 * (2 + i), struct.pack("<I", HEAP + 0x1000 * i)); u.mem_write(HEAP + 0x1000 * i + 0x954, b"/dev/" + d.encode() + b"\0")
        s.maps, s.log, s.files, s.open, s.thread, s.dirs, s.nopen, s.writes, s.other = {}, [], {}, {}, None, set(), 0, [], None
        u.mem_write(B, bytes(CODE)); u.hook_add(UC_HOOK_INTR, s.svc); u.hook_add(UC_HOOK_MEM_INVALID, s.oops)
        s.core = Core(u, HALT, UISP - 0x100, "Photo Motion", B, CSZ, BSS, ON, OFF, flags); s.core.cam = s
        s.ses.go(0, s.poke)
    def at(s, pa): p = pa >> 12; q = next(x for x in (p, p - 1, p - 2) if x in AT and p - x < VIEWS[x]); return AT[q] + pa - (q << 12)
    def poke(s, pa, b): s.u.mem_write(s.at(pa), bytes(b))
    def oops(s, u, acc, a, n, v, _): raise AssertionError(f"{s.who}: access type {acc} at {a:#x} from {u.reg_read(UC_ARM_REG_PC) - B:#x}")
    def bad_write(s, u, acc, a, n, v, _): raise AssertionError(f"write to a Sony library {a:#x}")
    def cstr(s, a): return bytes(s.u.mem_read(a, 60)).split(b"\0")[0].decode()
    def sony(s, u, pc, n, _):
        f = NAMES.get(pc); assert f, hex(pc); a = [u.reg_read(R[i]) for i in range(4)]; r = 0
        if f == "thread":
            if s.other and s.other.owns(u.reg_read(UC_ARM_REG_LR)): s.other.thread = dict(fn=a[2], wake=s.us, regs=None, done=False, who="other", sp=WKSP - 0x40000)
            elif s.opt["no_thread"]: r = 11
            else: s.thread = dict(fn=a[2], wake=s.us, regs=None, done=False)
        elif f == "drives": r = (1 << (3 + len(s.cards))) - 4
        elif f == "mkdir": s.dirs.add(s.cstr(a[0]))
        elif f == "open":
            assert a[2] == 6 and s.who == "worker"; s.nopen += 1; s.open[s.nopen] = s.cstr(a[0]); s.files[s.cstr(a[0])] = bytearray(); u.mem_write(a[1], struct.pack("<I", s.nopen))
        elif f == "write":
            assert 0 < a[2] <= 65536; s.writes.append((s.now(), a[2])); p = s.open[a[0]]
            if s.opt["full"] and len(s.files[p]) + a[2] > 5000: r = 0xFFFFFFFF
            else: s.files[p] += u.mem_read(a[1], a[2]); r = a[2]
            s.us += s.opt["slow"]; s.ses.go(s.us - s.us0, s.poke)
        elif f == "close": del s.open[a[0]]
        u.reg_write(R[0], r)
        for i in (1, 2, 3, 12): u.reg_write(R[i], 0xDEAD0000 + i)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    def now(s): return (s.us - s.us0) / 1e6
    def svc(s, u, i, _):
        if s.core.owns(u.reg_read(UC_ARM_REG_PC)): return s.core.svc(u)
        if s.other and s.other.owns(u.reg_read(UC_ARM_REG_PC)): return s.other.svc(u)
        n = u.reg_read(UC_ARM_REG_R7); a = [u.reg_read(R[i]) for i in range(6)]; r = 0
        if n == 5:
            p = s.cstr(a[0]); assert (p, a[1]) in (("/dev/mem", 0x80000), ("/tmp_bt/mods/photo_motion.log", 0x441)), (p, hex(a[1])); r = 9 if p == "/dev/mem" else 7
        elif n == 4: assert a[0] == 7; s.log.append(bytes(u.mem_read(a[1], a[2])).decode().strip()); r = a[2]
        elif n == 6: pass
        elif n == 192:
            if a[4] == 9:
                assert a[2] == 1 and a[1] == 0x1000 * VIEWS[a[5]], "the camera core's memory is only read"; r = AT[a[5]] if a[5] != s.opt["no_view"] else -12
            else: assert a[3] == 0x4022 and a[1] <= MEM; r = -12 if s.opt["no_mem"] else BIG
            if r > 0: s.maps[r] = a[1]
        elif n == 91: assert s.maps.pop(a[0]) == a[1]
        elif n == 263:
            s.us += 3; s.ses.go(s.us - s.us0, s.poke) if s.who == "worker" else None; t = s.us if a[0] else 1_766_600_000_000_000 + s.us; u.mem_write(a[1], struct.pack("<2i", t // 1000000 % (1 << 31), t % 1000000 * 1000))
        elif n == 162: q, ns = struct.unpack("<2i", u.mem_read(a[0], 8)); s.slept = q * 1000000 + ns // 1000; u.reg_write(R[0], 0); u.emu_stop(); return
        elif n == 144: r = 0 if s.core.mapped(a[0], a[1]) else -12
        else: raise AssertionError(f"system call {n}")
        u.reg_write(R[0], r & 0xFFFFFFFF)
    def worker(s, t):
        u = s.u; s.ses.go(s.us - s.us0, s.poke); s.who, s.slept = t.get("who", "worker"), None
        if t["regs"]:
            for r, v in t["regs"].items(): u.reg_write(r, v)
            pc = t["regs"][UC_ARM_REG_PC] | 1
        else: u.reg_write(UC_ARM_REG_SP, t.get("sp", WKSP - 0x100)); u.reg_write(UC_ARM_REG_LR, HALT | 1); u.reg_write(UC_ARM_REG_CPSR, u.reg_read(UC_ARM_REG_CPSR) & ~0x0600FC00); pc = t["fn"] | 1
        u.emu_start(pc, HALT)
        if s.slept is None: t["done"] = True; return
        late = s.ses.rnd.choice((10, 20)) * 1000 if s.ses.rnd.random() < s.opt["late"] else 0
        t["regs"] = {r: u.reg_read(r) for r in REGS}; t["wake"] = (s.us + s.slept) // 10000 * 10000 + 10013 + late      # HZ = 100
    def until(s, us):
        while True:
            q = [t for t in (s.thread, s.other and s.other.thread) if t and not t["done"] and t["wake"] <= us]
            if not q: break
            t = min(q, key=lambda t: t["wake"]); s.us = max(s.us, t["wake"]); s.worker(t)
        s.us = max(s.us, us)
    def to(s, sec): s.until(s.us0 + round(sec * 1e6)); return s
    def press(s): return s.core.press()
    def shots(s): return {k: v for k, v in s.files.items() if k[10] == "P"}


BAD = 0
def ok(what, good, more=""):
    global BAD; BAD += not good; print(("ok   " if good else "FAIL ") + what + ("" if good else f"   {more}"), flush=True)
def truth(c, data, what, before=1.0, after=0.3, miss=0, busy=()):
    """Every packet of the file against what the made-up chip sent, and is the whole stretch there? busy: (from, to) in which it could not look."""
    f = rd.File(bytes(data)); sent = {}
    for t, i, b in c.ses.sent: sent.setdefault((i, b), t)
    got = [(sent.get((p.which, p.data)), p) for p in f.slots if p.which < 4]
    wrong = sum(t is None for t, _ in got); lag = [p.t - c.us0 - t for t, p in got if t is not None]
    ph = [p for p in c.ses.photos if p.at < got[-1][0] / 1e6]; ph = [p for p in ph if p.end > got[0][0] / 1e6]; lo, hi = max(0.02, ph[0].at - before + .02), ph[-1].shut + after - .02
    want = [(i, b) for t, i, b in c.ses.sent if lo <= t / 1e6 <= hi and t / 1e6 > c.t_on + .05]; have = {(p.which, p.data) for _, p in got}; gone = sum(w not in have for w in want)
    if busy: when = [t / 1e6 for t, i, b in c.ses.sent if lo <= t / 1e6 <= hi and (i, b) not in have]; print(f"        {len(when)} missing while the card was busy ({sum(b - a for a, b in busy):.2f} s)"); gone = sum(not any(a - .017 <= t <= b for a, b in busy) for t in when)
    ok(f"{what}: {len(got)} packets, all as sent, {gone} of {len(want)} missing, seen {min(lag) / 1e3:.0f} to {max(lag) / 1e3:.0f} ms later", not wrong and gone <= miss * len(want) and got and max(lag) < 40000, (wrong, gone, lo, hi))
    return f
def rest(c, what):
    c.ok_pages = True; ok(f"{what}: thread gone, memory given back, no file open", (not c.thread or c.thread["done"]) and not c.maps and not c.open, (c.maps, c.open))
def on(ses, at=0.0, **k):
    c = Cam(ses, **k); c.to(at); c.t_on = c.now(); c.said = c.press(); return c


def basic():
    kinds = [("mech", 1 / 8, 1), ("mech", 1 / 4, 2), ("efcs", 1 / 2, 1), ("silent", 1 / 10, 3), ("trap", 1 / 10, 3), ("mech", 1 / 500, 3)]
    for kind, sec, how in kinds:
        c = on(Session([Photo(5.5, sec, kind, how=how)], seed=round(9 * sec) + len(kind), drift=how - 1)); ok(f"{kind} 1/{1 / sec:.0f} s: the page says {c.said}", c.said != "ERR"); c.to(5.0)
        s = [k for k in c.files if k[10] == "S"]; f = rd.File(bytes(c.files[s[0]])) if s else None
        ok("   the settings alone are saved once, 3 s after ON", len(s) == 1 and not f.slots and all(bytes(c.pages[k]) == v[2] and v[0] == v[1] for k, v in f.pages.items()) and len(f.pages) == 12 and c.dirs == {"D:/MOTION"}, list(c.files))
        n = len(c.writes); c.to(8.3 + sec); ok("   not saved within 3 s of the photo", len(c.writes) == n); c.to(11 + sec); q = c.shots(); ok("   one file", len(q) == 1 and len(c.files) == 2, list(c.files))
        f = truth(c, next(iter(q.values())), "   the photo"); out = pathlib.Path(os.environ.get("OUT", LAB / "t/photo_motion/out")); out.mkdir(exist_ok=True); (out / f"{kind}_{round(1 / sec)}.PHM").write_bytes(next(iter(q.values())))
        w = [p for p in f.slots if p.exposing and not p.prepared]; ok("   the words of the photo", len(w) and w[0].seq == 70 and w[0].expo == sim.code(sec) and w[-1].silent == (kind in ("silent", "trap")) and w[0].kind == c.ses.photos[0].how and w[0].kind_sent == {1: 1, 2: 0, 3: 3}[how] and w[0].path == 2 and (w[0].um_live, w[0].um_expo, w[0].um_table, w[0].focal, w[0].um_lens1, w[0].um_lens2, w[0].lens) == (172, 350, 350, 528, 210, 220, 4) and (w[0].told, w[0].kind_press, w[0].kind_setup, w[0].kind_usual) == ({"mech": 0x10, "efcs": 0x50}.get(kind, 0x52), 2 if kind == "trap" else how, 3 if kind == "trap" else 255, 2) and rd.photos(f)[0].shutter == {"mech": "mechanical", "efcs": "electronic first curtain"}.get(kind, "silent") and (w[0].k, w[0].table) == (1340, sim.TABLE) and f.photos == 1, f.photos)
        ok("   half-written packets were looked at", c.ses.ntorn > 3); c.press(); rest(c, "   OFF")

def refuse():
    for b in list(NAMES.values()) + ["core", "other firmware"]:
        c = on(Session(), bad=b); ok(f"{b} changed: refused, the page says ERR", c.said == "ERR" and not c.thread and any("pm_refused" in x for x in c.log), c.said); rest(c, "   ")
    for k in (dict(no_thread=True), dict(no_mem=True), *(dict(no_view=p) for p in VIEWS)):
        c = on(Session(), **k); ok(f"{k}: refused, ERR", c.said == "ERR" and not c.thread, c.said); rest(c, "   ")

def burst():
    ph = [Photo(2 + .4 * i, .05, "mech", lead=.06, last=i == 5) for i in range(6)]; c = on(Session(ph)); c.to(12.9); ok("burst of 6: nothing written up to 3 s + 6 x 1 s after it", not c.writes, c.writes[:2]); c.to(15); f = truth(c, next(iter(c.shots().values())), "   one file"); ok("   6 photos counted", f.photos == 6 and len(c.shots()) == 1, f.photos)
    c = on(Session([Photo(5, .125), Photo(7, .25), Photo(20, .125)])); c.to(26); q = list(c.shots().values()); ok("two photos 2 s apart and one much later: two files", len(q) == 2, list(c.files)); truth(c, q[0], "   first"); truth(c, q[1], "   second"); c.press(); rest(c, "   OFF")
    c = on(Session([Photo(5, .125), Photo(9.6, .125)]), slow=150000); c.to(22); q = list(c.shots().values())
    ok("a photo begins while the file is written: the writing stops, a second file has both", len(q) == 2 and any("pm_photo_first" in x for x in c.log), c.log); during = [t for t, _ in c.writes if 9.62 < t < 13.7]; ok("   nothing was written during that photo and 3 s after", len(during) <= 1, during); a = rd.File(bytes(q[0])); ok("   the first file knows that it is incomplete", a.short); f = truth(c, q[1], "   the second", busy=[(t, t + .15) for t, _ in c.writes if 9 < t < 9.8]); ok("   2 photos", f.photos == 2, f.photos)

def life():
    c = on(Session([Photo(6, .25)], frozen=((2.0, 4.5),))); c.to(11); truth(c, next(iter(c.shots().values())), "the chip was silent for 2.5 s (sleep, playback) before"); c.press(); rest(c, "   OFF")
    c = on(Session([Photo(3, .25)], frozen=((2.5, 9.0),))); c.to(8); f = rd.File(bytes(next(iter(c.shots().values())))); ok("no packet at all during the photo: the file has the words and says so", not any(p.which < 4 and p.exposing for p in f.slots) and any(p.which == 4 and p.exposing for p in f.slots)); print("   " + rd.report(f).splitlines()[-1])
    c = on(Session([Photo(2, .125)], movie=(4, 12))); c.to(13); ok("a movie begins before the file is written: nothing is written during it", not [t for t, _ in c.writes if 3.9 < t < 12.05], c.writes[:3]); c.to(16); truth(c, next(iter(c.shots().values())), "   saved after it")
    c = on(Session([Photo(2, .25)])); c.to(4.2); c.press(); ok("OFF 2 s after a photo: it is saved first", len(c.shots()) == 1, c.log); rest(c, "   "); c.to(6); s = c.press(); ok(f"   ON again: {s}", s != "ERR" and c.thread and not c.thread["done"]); c.press(); rest(c, "   OFF")
    c = on(Session([Photo(2, .25)])); c.to(2.2); c.press(); ok("OFF during a photo: no file, nothing written", not c.files, list(c.files)); rest(c, "   ")
    c = on(Session([Photo(3000, 1)])); c.ses.words = lambda *a: None; c.poke(sim.PA_FLAG + 1, b"\1"); c.poke(sim.PA_FLAG + 4, b"\1"); c.to(62); ok("the words stay at 'prepared' for ever: after 40 s it stops believing them and saves", len(c.shots()) == 1, c.log); c.press(); rest(c, "   OFF")

def card():
    c = on(Session([Photo(2, .125)]), cards=()); c.to(24); ok("no card: no file, said in the log, no endless trying", not c.files and sum("pm_not_saved" in x for x in c.log) == 3, c.log); c.press(); rest(c, "   OFF")
    c = on(Session([Photo(2, .125)]), full=True); c.to(24); ok("card full: said in the log, files closed", not c.open and sum("pm_not_saved" in x for x in c.log) == 3, c.log); c.press(); rest(c, "   OFF")
    for cards, d in ((("mmcb1", "mmca1"), "E"), (("mmcb1",), "D"), (("msa1",), "D")):
        c = on(Session([Photo(2, .125)]), cards=cards); c.to(8); ok(f"cards {cards}: drive {d}", len(c.shots()) == 1 and all(k[0] == d for k in c.files), list(c.files))


def noise():
    c = on(Session([Photo(3, .25)], seed=5, half=.2), late=.1); c.to(9); f = truth(c, next(iter(c.shots().values())), "one look in ten is 10 or 20 ms late, one packet in five half written", miss=.15)
    c = on(Session([Photo(3, .25)], fps=50)); c.to(9); truth(c, next(iter(c.shots().values())), "PAL, 50 pictures")
    c = on(Session([Photo(3, .25)], fps=47.952)); c.to(9); truth(c, next(iter(c.shots().values())), "47.95 pictures")
    c = on(Session([Photo(3, .25)]), start=(1 << 32) - 3_100_000); c.to(9); f = truth(c, next(iter(c.shots().values())), "the clock starts again during the photo") if False else rd.File(bytes(next(iter(c.shots().values())))); ts = [p.t for p in f.slots]; ok("the clock starts again during the photo: the reader carries on", all(0 <= b - a < 60000 for a, b in zip(ts, ts[1:])) and len(ts) > 300, len(ts))

def long():
    c = on(Session([Photo(2, 8, "mech")])); c.to(20); ok("8 s: not saved before 4 s + 8 s (noise reduction) are over", not c.shots()); c.to(24.5); truth(c, next(iter(c.shots().values())), "8 s exposure"); c.press(); rest(c, "   OFF")
    c = on(Session([Photo(2, 60, "mech")])); c.to(55); ok("60 s: the memory is full, nothing is written during the exposure", not c.shots() and len(c.maps) == 16, len(c.maps)); c.to(128); f = rd.File(bytes(next(iter(c.shots().values())))); ok("   the first 51 s are kept, the rest is counted", len(f.slots) == 12288 and f.full > 1000 and f.slots[0].t < f.slots[-1].t, (len(f.slots), f.full)); c.press(); rest(c, "   OFF")

class Other:
    """A second real .mod without hooks, in the same loader's list, with its own WRITABLE view of the same memory."""
    B2, VIEW2 = 0x53000000, 0x54000000
    def __init__(s, c, path, pages):
        raw = pathlib.Path(path).read_bytes(); _, ver, flags, name, csz, _, bss, on_, off, hooks = struct.unpack_from("<III32sIIIIII", raw); assert ver == 2 and hooks == 0; u = s.u = c.u; s.c = c
        s.name = name.split(b"\0")[0].decode(); s.sym = json.loads((pathlib.Path(path).parent / "symbols.json").read_text())["symbols"]; u.mem_map(s.B2, 0x20000); u.mem_write(s.B2, bytes(placed(raw, csz))); s.at, s.maps, s.keep, s.thread, s.log = {}, 0, [], None, []
        for i, p in enumerate(pages):                      # the same memory twice: read-only for Photo Motion, writable for this one
            m = mmap.mmap(-1, 0x4000); b = (ctypes.c_char * 0x4000).from_buffer(m); s.keep.append((m, b)); here = c.at(p << 12); was = bytes(u.mem_read(here, 0x1000)); u.mem_unmap(here, 0x1000)
            u.mem_map_ptr(here, 0x1000, UC_PROT_READ, ctypes.addressof(b)); s.at[p] = s.VIEW2 + 0x10000 * i; u.mem_map_ptr(s.at[p], 0x1000, UC_PROT_READ | UC_PROT_WRITE, ctypes.addressof(b)); u.mem_write(here, was)
        k = c.core; rec = bytearray(core_sim.REC_SIZE); rec[0:len(s.name)] = s.name.encode(); rec[0x8C], rec[0x8F], rec[0x91] = 2, flags & 0xFF, 1
        struct.pack_into("<3I", rec, 0x94, csz, bss, s.B2); struct.pack_into("<2I", rec, 0xA8, on_, off); s.rec = k.REC + core_sim.REC_SIZE; u.mem_write(s.rec, bytes(rec)); u.mem_write(k.block + 8, struct.pack("<I", 2)); c.other = s
    def owns(s, pc): return s.B2 <= pc < s.B2 + 0x20000
    def svc(s, u):
        n = u.reg_read(UC_ARM_REG_R7); a = [u.reg_read(R[i]) for i in range(6)]; r = 0
        if n == 5: r = 9 if s.c.cstr(a[0]) == "/dev/mem" else 7
        elif n == 192: r = s.at[a[5]]; s.maps += 1
        elif n == 91: s.maps -= 1
        elif n == 4: r = a[2]; s.log.append(bytes(u.mem_read(a[1], a[2])).decode())
        elif n == 162: q, ns = struct.unpack("<2i", u.mem_read(a[0], 8)); s.c.slept = q * 1000000 + ns // 1000; u.reg_write(R[0], 0); u.emu_stop(); return
        elif n == 144: r = 0 if s.c.core.mapped(a[0], a[1]) else 0xFFFFFFF4
        elif n != 6: raise AssertionError(f"the other mod: system call {n}")
        u.reg_write(R[0], r)
    def press(s):
        k = s.c.core; mine, k.REC = k.REC, s.rec
        try: return k.press()
        finally: k.REC = mine
    def option(s, *v): s.u.mem_write(s.B2 + (s.sym["__smod_bss"] & ~1), bytes(v))


def both():
    """Together with the finished SteadyRange.mod (changes K) in the same list, and with something that changes the lens table."""
    peek = lambda c: (bytes(c.u.mem_read(AT[0x04702] + 0xEE4, 9)), struct.unpack("<H", c.u.mem_read(AT[0x04614] + 0xABA, 2))[0]); wide = bytes(min(255, x * 3 // 2) for x in sim.TABLE)
    for first in (0, 1):
        c = Cam(Session([Photo(3, .125), Photo(5, .125), Photo(7, .125), Photo(9, .125)], seed=3)); o = Other(c, HERE.parent / "steady_range/build/SteadyRange.mod", (0x04614, 0x035C6)); c.ses.memory = lambda: peek(c); o.option(1)
        if first: ok("Steady Range is ON (2x) first: its page says ON", o.press() != "ERR" and peek(c)[1] == 2680); c.to(.5)
        c.t_on = c.now(); ok("Photo Motion goes ON beside it", c.press() != "ERR")
        if not first: c.to(4); ok("Steady Range goes ON (2x) while Photo Motion runs", o.press() != "ERR" and peek(c)[1] == 2680)
        c.to(6); ok("   Steady Range goes OFF: Sony's K is back", o.press() != "ERR" and peek(c)[1] == 1340 and o.maps == 0)
        c.to(8); c.poke(0x04702EE4, wide); c.to(18); q = list(c.shots().values()); ok("   one file", len(q) == 1, list(c.files)); f = truth(c, q[0], "   four photos"); P = rd.photos(f)
        ok("   K and the limits of each photo", [(r.um.k, r.um.um_live, r.um.um_expo) for r in P] == [(2680 if first else 1340, 345 if first else 172, 350), (2680, 345, 350), (1340, 172, 350), (1340, 172, 530)], [(r.um.k, r.um.um_live, r.um.um_expo) for r in P])
        t = ["\n".join(rd.in_force(r.um, r.xs, r.cap)) for r in P]; ok("   the reader says so", "CHANGED K 2680" in t[1] and "CHANGED" not in t[2] and "Sony's own K 1340" in t[2] and "the change IS in force" in t[3] and " ".join(map(str, wide)) in t[3], t)
        ok("   the settings block has the table and K as they stand", f.pages[0x102, 0][2][:9] == wide and f.pages[0x103, 0][2][0x1C:0x1E] == b"\x3c\x05")
        o.press(); c.press(); rest(c, "   Photo Motion OFF"); ok("   and Steady Range is still ON, its K still stands", peek(c)[1] == 2680); o.press(); ok("   Steady Range OFF: Sony's K", peek(c)[1] == 1340)


def wide():
    """Together with the finished SteadyWide.mod (changes the lens table, its focal lengths, K and the cap, and has a thread of its own) in the same list."""
    def peek(c): t = bytes(c.u.mem_read(c.at(0x04702EE4), 48)); return (t[:9], *struct.unpack("<H", c.u.mem_read(c.at(0x04614ABA), 2)), struct.unpack_from("<9I", t, 12), *struct.unpack("<H", c.u.mem_read(c.at(0x04614AB8), 2)))
    sony, xs, table = (sim.TABLE, 1340, sim.XS, 500), (16, 128, 560, 896, 1904, 2558, 3200, 4805, 6748), bytes((75, 75, 75, 75, 75, 90, 108, 98, 75)); most = (table, 8041, xs, 750)
    for first in (0, 1):
        ph = [Photo(3, .125, "efcs", how=2), Photo(5, .125, "efcs", how=2), Photo(16, .125, "efcs", how=2)]; c = Cam(Session(ph, seed=3, focal=70)); o = Other(c, HERE.parent / "steady_wide/build/SteadyWide.mod", (0x04614, 0x04702, 0x0431F, 0x04613, 0x04320, 0x035C6)); c.ses.memory = lambda: peek(c); o.option(3, 3); c.to(.2)
        ok("the camera has Sony's numbers", peek(c) == sony, peek(c))
        if first: ok("Steady Wide is ON (Max, Max) first", o.press() != "ERR" and peek(c) == most and not o.thread["done"], (peek(c), o.log)); c.to(.8)
        c.t_on = c.now(); ok("Photo Motion goes ON beside it", c.press() != "ERR")
        if not first: c.to(4); ok("Steady Wide goes ON (Max, Max) while Photo Motion runs", o.press() != "ERR" and peek(c) == most, (peek(c), o.log))
        c.to(13); q = list(c.shots().values()); ok("   one file so far", len(q) == 1, list(c.files)); f = truth(c, q[0], "   two photos"); P = rd.photos(f); t = [" / ".join(rd.in_force(r.um, r.xs, r.cap)) for r in P]
        ok("   limits of both photos", [(r.um.um_live, r.um.um_expo) for r in P] == [(750, 750) if first else (366, 560), (750, 750)], [(r.um.um_live, r.um.um_expo) for r in P])
        ok("   the reader names Sony's numbers and Steady Wide's, with its focal lengths", ("Sony's own lens table" in t[0]) == (not first) and "at 1 8 35 56 119 159.875 200 300.312 421.75 mm" in t[1] and "it gives 750 um at 70 mm, Sony's 560 um; the camera worked with 750 um: the change IS in force" in t[1] and "CHANGED K 8041" in t[1] and "NOT" not in "".join(t), t)
        s = o.press(); ok("   Steady Wide goes OFF: Sony's numbers are back, its thread is gone", s != "ERR" and peek(c) == sony and o.maps == 0 and o.thread["done"], (s, peek(c), o.maps, o.log)); c.to(22); q = list(c.shots().values()); ok("   a second file", len(q) == 2, list(c.files))
        f = truth(c, q[1], "   the photo after it"); a = " / ".join(rd.in_force(rd.photos(f)[0].um, *(lambda r: (r.xs, r.cap))(rd.photos(f)[0]))); ok("   Sony's numbers again", "CHANGED" not in a and "it gives 560 um at 70 mm; the camera worked with 560 um" in a, a); c.press(); rest(c, "   Photo Motion OFF")


if __name__ == "__main__":
    for g in sys.argv[1:] or ["basic", "refuse", "burst", "life", "card", "noise", "long", "both", "wide"]: globals()[g]()
    print("ALL GOOD" if not BAD else f"{BAD} FAILED"); sys.exit(bool(BAD))
