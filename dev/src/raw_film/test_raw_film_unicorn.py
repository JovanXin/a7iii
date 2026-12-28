#!/usr/bin/env python3
"""Runs the finished RawFilm.mod (ARM code, as packed) against a simulated camera.

Real: the mod, its addresses as the loader relocates them, the first bytes of Sony's functions, the code pages of av-cam it compares, the
overlay hub, Sony's two memory lists (4K standby and recording a clip, both read from the virtual camera). Simulated: the core's twelve frame
objects (taken last in first out, prepared one frame before the RAW set-up, given back two frames after it), the RAW hardware, Sony's memory
manager, the red button, both cards, the clock. Checked all the time: only the named bytes of the named pages are written, a request is only
written into a frame that is prepared and not yet set up, no slot is written by the hardware while a card reads it, the memory goes back only when nothing uses it.
Parts: python test_raw_film_unicorn.py [normal|modes|cards|memory|core|stop|refuse|random]
"""
import ctypes, os, pathlib, random, re, struct, sys, unittest

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE, UC_MODE_THUMB, UC_PROT_ALL, UC_PROT_READ, UC_PROT_WRITE, Uc
from unicorn import arm_const as A

HERE = pathlib.Path(__file__).resolve().parent
MOD, LIB = pathlib.Path(os.environ.get("MOD_PATH", HERE / "build/RawFilm.mod")), pathlib.Path(os.environ["FW_LIB"])
OBJ, VU, FS = 0x09000000, 0x18000000, 0x17000000
REF = {"libObj.so": 0x062C0000, "viewUnified2.so": 0x1436C000, "libInfraFsys.so": 0x04C50000}
LIVE = {"libObj.so": OBJ, "viewUnified2.so": VU, "libInfraFsys.so": FS}
CODE, HEAP, STACKS, HALT, MAPS = 0x50000000, 0x51000000, 0x52000000, 0x5F000000, 0x60000000
R = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(13)]
SP, LR, PC = A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC
OBJ_BYTES, VU_BYTES, FS_BYTES = (LIB / "libObj.so").read_bytes(), (LIB / "viewUnified2.so").read_bytes(), (LIB.parent / "lib2/libInfraFsys.so").read_bytes()
CORE = (LIB.parent / "av-cam.bin").read_bytes()
CORE_PA = 0x035C6000
GE, CANVAS, REC, PAINT_N, EV_MGR = HEAP + 0x100, HEAP + 0x800, HEAP + 0x2000, 0x12F3430, 0x075E88B8 - 0x062C0000
FN = dict(new=0x100A54, ev=0x8629DC, push=0x863F88, thread=0x10430C, detach=0x101D7C, ge=0x5E1078, canvas=0x60DFB0, scissor=0x611FB4, begin=0x6120E8,
          end=0x61211E, rect=0x812344, open=0x1058FC, write=0x10325C, close=0x103F58, letter=0x101DF8, alloc=0x106244, extent=0x105068, free=0x100AC8, flush=0x101624, mkdir=0x104C88)
DIRECT = 0x1CD2C
CHECKED = ([("libObj", OBJ + 0x5E1426), ("libObj", OBJ + 0x60DCA8 + 0x7000), ("libObj", OBJ + 0x60DCC0 + 0x7000), ("viewUnified2", VU + 0x2EDDB2), ("libInfraFsys", FS + DIRECT)] +
           [("libObj " + k, OBJ + FN[k]) for k in ("open", "write", "close", "letter", "alloc", "extent", "free", "flush", "mkdir")])
REQ, LOCK, WHICH = 0x040E4EF8, 0x043AB4AC, 0x0468D490
PAGES = {0x043AB: "lock", 0x0468D: "which", 0x04339: "path", 0x040E1: "mode", 0x03934: "code", 0x0393C: "code 2", 0x03ADF: "code 3"}
POOL_PAGE, POOL, OBJ_LEN, IN_USE = 0x04349, 0x043496BC, 0xEB8, 0x646BDC10
WRITABLE = {0x043AB, POOL_PAGE}
WRITES = [(LOCK + 0x28 * i + o, 1) for i in (0, 1) for o in (0, 8, 9, 0xA)]
FIELDS = {(0xE29, 1), (0xE2A, 2), (0xE2C, 4), (0xE30, 4), (0xE34, 1)}
QUARTERS = {0: 8, 1: 2, 2: 4, 3: 3, 4: 2}
LAB = HERE.parents[2]
LISTS = {8: (LAB / "t/raw4k/vc/units_4k.txt").read_bytes(), 9: (LAB / "t/raw10/coord/vc/units_hd_rec.txt").read_bytes()}       # Sony's own words, from the virtual camera
UNITS = {0x5056E: (0x3000000, [0x96000000 + 0x3000000 * i for i in range(14)]), 0x36E: (0xC800000, [0x99C00000]), 0x36F: (0x6400000, [0xA7000000, 0xAD400000]), 0x371: (0x6400000, [0xB3800000, 0xB9C00000])}
TAKEN = {8: [], 9: [0xA7000000, 0xB3800000]}                                                                                   # places Sony has itself while a clip records
SIZES = {0x05: (2016, 1136), 0x4D: (4352, 2176), 0x4C: (4352, 2176), 0x13: (5472, 2828), 0x1F: (6208, 3392)}


def parse_mod(raw):
    magic, ver, flags, name, csz, _, bss, on, off, nh = struct.unpack_from("<III32sIIIIII", raw)
    assert magic == 0x444F4D53 and ver == 2 and nh == 0, "the mod must not have hooks"
    pos = 68
    code = bytearray(raw[pos:pos + csz]); pos += csz
    m, nlib, nrel = struct.unpack_from("<IHH", raw, pos); pos += 8
    assert m == 0x31434C52
    libs = []
    for _ in range(nlib):
        lo, = struct.unpack_from("<I", raw, pos)
        n = raw[pos + 8:pos + 32].split(b"\0")[0].decode(); pos += 32
        assert lo == REF[n], (n, hex(lo)); libs.append(LIVE[n] - lo)
    assert nlib == 3
    for _ in range(nrel):
        e, = struct.unpack_from("<I", raw, pos); pos += 4
        o = e & 0xFFFFFF
        struct.pack_into("<I", code, o, (struct.unpack_from("<I", code, o)[0] + libs[e >> 24]) & 0xFFFFFFFF)
    return dict(name=name.split(b"\0")[0].decode(), code=bytes(code), bss=bss, on=on, off=off, tail=raw[pos:])


def fields():
    src = (HERE / "raw_film.c").read_text()
    body = re.search(r"struct rf_state \{(.*?)\n\};", src, re.S).group(1)
    out, off = {}, 0
    for typ, names in re.findall(r"^\s*(uint8_t|uint32_t|char)\s+([^;]+);", body, re.M):
        for n in names.split(","):
            name, *dims = re.split(r"[\[\]]+", n.strip().rstrip("]"))
            size = {"uint8_t": 1, "char": 1, "uint32_t": 4}[typ]
            off = (off + size - 1) // size * size
            out[name] = off
            for d in dims: size *= {"P_N": 7, "X": 1}.get(d) or int(d)
            off += size
    return out


F, M = fields(), parse_mod(MOD.read_bytes())
assert M["name"] == "RAW Film" and M["bss"] == 512 and b"SMNU" in M["tail"]
ERR = dict(zip("FINE CARD NAME OPEN WRITE CLOSE MEM BUSY MODE NOT_DONE SIZE FULL THREAD".split(), range(13)))


class Cam:
    """cfg: start (0 red button, 1 test), picture (0 whole, 1 2:1, 2 2.4:1), format (0 normal, 1 / 2 half size), cards (0 both), frames (1 every 2nd), length
    core: ok | hangs (a RAW never ends) | refuses (every 7th set-up fails) | slow prepare (up to 3 ms after the object was taken)"""
    def __init__(self, cfg=(0, 2, 0, 0, 0, 1), fps=23.976, path=8, mode=0x4D, cards=(1, 2), files=(), mem="ok", core="ok", which=0, busy=None, bad=None, bad_core=None,
                 fail=None, rate=(148, 68), threads=True, hub=True, pages=True, buffer=True, listing=True, phase=0.0, held=None, speed=60000, sony=None, folders=()):
        size = SIZES.get(mode, (1952, 1096))
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size_ in ((CODE, 0x100000), (HEAP, 0x400000), (STACKS, 0x100000), (HALT, 0x1000)): u.mem_map(base, size_)
        for base, b in ((OBJ, OBJ_BYTES), (VU, VU_BYTES), (FS, FS_BYTES)):
            u.mem_map(base, (len(b) + 0x200000) & ~0xFFFFF); u.mem_write(base, b)
        self.base = CODE + 0x100
        u.mem_write(self.base, M["code"])
        self.st = self.base + ((len(M["code"]) + 3) & ~3)
        for i, v in enumerate(cfg): u.mem_write(self.st + i, bytes([v]))
        self.now, self.speed, self.period, self.t0 = 1000, speed, 1000 / fps, 1000 - phase * 1000 / fps
        self.path, self.mode, self.size, self.core, self.mem, self.held = path, mode, size, core, mem, held
        self.buf = {p: (ctypes.c_uint8 * 0x1000)() for p in PAGES}           # av-cam's pages: shared with every map of them
        self.buf[POOL_PAGE] = (ctypes.c_uint8 * 0xC000)()
        for p in (0x03934, 0x0393C, 0x03ADF): ctypes.memmove(self.buf[p], CORE[(p << 12) - CORE_PA:(p << 12) - CORE_PA + 0x1000], 0x1000)
        if bad_core is not None: self.buf[bad_core >> 12][bad_core & 0xFFF] ^= 1
        self.w32(0x04339E28, path); self.w32(0x040E1498, mode); self.w8(WHICH, which)
        self.lock = LOCK + 0x28 * which
        self.pool = [POOL + i * OBJ_LEN for i in range(12)]; self.life, self.hw, self.mem_is, self.fno, self.asked, self.sony, self.folders = [], [], {}, 0, 0, sony or TAKEN, {"A": set(), "E": set()}
        for n in folders: self.folders[n[0]].add(n)
        self.log_saved, self.wiped, self.refused = [], 0, 0
        if busy: self.w8(busy[0], busy[1])
        self.before = {p: bytes(self.buf[p]) for p in PAGES}
        self.maps, self.next_map, self.fds, self.nfd = {}, MAPS, {}, 10
        self.log, self.brk, self.th = [], HEAP + 0x10000, []
        self.cards, self.rate, self.fail, self.handles, self.made, self.removed = cards, rate, fail, {}, [], []
        self.files = {n: ("old", 1) for n in files}; self.on_card = {}       # on_card: what survives when the battery is taken out
        self.texts, self.draws, self.rects, self.scene, self.last_draw = [], 0, 0, 0, 0
        self.events, self.shot, self.frames, self.shots, self.inside = [], None, 0, [], ("old photo",)
        self.reserved, self.allocs, self.writing, self.peak = {}, 0, {}, 0
        self.ok_threads, self.ok_hub, self.ok_pages, self.ok_buffer, self.listing = threads, hub, pages, buffer, listing
        self.rec_flag = path == 9
        self.cur = None
        if bad is not None:
            a = CHECKED[bad][1]; b0, = u.mem_read(a + 1, 1); u.mem_write(a + 1, bytes([b0 ^ 1]))
        u.mem_write(REC, b"RAW Film\0"); u.mem_write(REC + 0x8C, bytes([2, 1, 0])); u.mem_write(REC + 0x94, struct.pack("<I", len(M["code"]))); u.mem_write(REC + 0x9C, struct.pack("<I", self.base))
        u.mem_write(OBJ + EV_MGR, struct.pack("<I", 0x1234))
        self.fn = {OBJ + a: getattr(self, "f_" + k) for k, a in FN.items()}
        self.fn[VU + 0x2EDDB2] = lambda r: self.rec_flag
        self.fn[FS + DIRECT] = self.f_direct
        for a in self.fn: u.hook_add(UC_HOOK_CODE, self.code, begin=a, end=a)
        u.hook_add(UC_HOOK_INTR, self.svc)
        u.hook_add(UC_HOOK_MEM_INVALID, self.wrong)

    # ---- av-cam's variables
    def at_(self, a): return (self.buf[POOL_PAGE], a - (POOL_PAGE << 12)) if POOL_PAGE <= a >> 12 < POOL_PAGE + 12 else (self.buf[a >> 12], a & 0xFFF)
    def r8(self, a): b, o = self.at_(a); return b[o]
    def r16(self, a): return self.r8(a) | self.r8(a + 1) << 8
    def r32(self, a): return self.r16(a) | self.r16(a + 2) << 16
    def w8(self, a, v): b, o = self.at_(a); b[o] = v & 0xFF
    def w16(self, a, v): self.w8(a, v); self.w8(a + 1, v >> 8)
    def w32(self, a, v): self.w16(a, v); self.w16(a + 2, v >> 16)

    def set_path(self, p): self.path, self.rec_flag = p, p == 9; self.w32(0x04339E28, p)
    def set_mode(self, m, size=None): self.mode = m; self.size = size or self.size; self.w32(0x040E1498, m)

    # ---- the core. One frame: set up what was prepared a frame ago, give back what is two frames old, take and prepare the next
    def frame(self):
        self.frames += 1
        movie = self.path in (8, 9)
        for f in list(self.life):
            f["age"] += 1
            if f["age"] == 1 and movie: self.setup(f)
            elif f["age"] == 3:
                if f["raw"] and f["raw"]["on"]: f["age"] = 2; continue                     # not before the hardware is done with it
                self.w32(f["o"], 0x646BDBF0); self.life.remove(f); self.pool.append(f["o"])
        if not self.pool or not movie: return                                               # the last frames run out
        o = self.pool.pop(); self.fno += 1
        f = dict(o=o, age=0, no=self.fno, raw=None, ready=False, asked=False); self.life.append(f)
        self.w32(o, IN_USE); self.w32(o + 0x16C, 0); self.w32(o + 0x1B0, self.mode); self.w16(o + 0xBC, 0xFFFF)
        def prepared():
            if f["asked"]: self.wiped += 1                                                       # the mark of its last use may still stand: that is not a request
            for a in range(0xE28, 0xE36): self.w8(o + a, 0)
            f["ready"] = True
        if self.core == "slow prepare": self.at(self.frames % 4, prepared)
        else: prepared()

    def setup(self, f):
        o, (w, h) = f["o"], self.size
        if self.r8(o + 0xE29) == 1:
            pa, n, kind, no = self.r32(o + 0xE2C), self.r32(o + 0xE30), self.r8(o + 0xE34), self.r16(o + 0xE2A); need = w * h // 4 * QUARTERS[kind]; self.asked += 1
            assert any(a <= pa and pa + n <= a + k and no == x for a, k, x in self.reserved.values()), "the core gets memory that is not reserved"
            assert not pa & 0xFFF
            if need > n: self.refused += 1; return                                                                                    # the video mode has changed: Sony's code refuses a slot that is too small (t/raw4k/exact.py)
            assert not any(a < pa + n and pa < a + k for wr in self.writing.values() for a, k in wr[2]), "the hardware writes into a slot that a card still reads"
            assert not any(x["on"] and x["pa"] < pa + n and pa < x["pa"] + x["n"] for x in self.hw), "two frames in one slot"
            if self.core == "refuses" and self.asked % 7 == 0: self.refused += 1; return                                              # Sony's 0x2406: this frame has no RAW, its size note stays 0
            f["raw"] = r = dict(pa=pa, n=n, no=no, on=True, frame=f["no"], until=self.now + self.period * 0.9); self.hw.append(r); self.mem_is[pa] = None
        self.w32(o + 0x16C, w); self.w32(o + 0x170, h)

    def finish(self):
        for r in [r for r in self.hw if self.now >= r["until"]]:
            if self.core == "hangs" and r["frame"] % 40 == 0: continue
            self.hw.remove(r); r["on"] = False; self.mem_is[r["pa"]] = r["frame"]; l = self.lock
            self.w16(l + 0xC, r["no"]); self.w32(l + 0x10, r["pa"]); self.w32(l + 0x14, r["n"]); self.w8(l + 0xA, 2); self.w8(l, 1); self.w8(l + 9, 1)

    def tick(self):
        self.now += 1
        self.finish()
        if int((self.now - self.t0) / self.period) != int((self.now - 1 - self.t0) / self.period): self.frame()
        for t, f in [e for e in self.events if e[0] <= self.now]: self.events.remove((t, f)); f()

    def at(self, ms, f): self.events.append((self.now + ms, f))

    # ---- threads: the worker, the second writer, and Sony's UI thread between its steps
    def word(self, a): return struct.unpack("<I", self.u.mem_read(a, 4))[0]
    def get(self, n): return self.word(self.st + F[n])
    def text(self): return bytes(self.u.mem_read(self.st + F["text"], 44)).split(b"\0")[0].decode()

    def call(self, addr, *args, limit=1 << 24):
        """A call on the UI thread, to its end. Its naps let the others run."""
        u, saved, cur = self.u, self.u.context_save(), self.cur
        self.cur = None
        for i, v in enumerate(args): u.reg_write(R[i], v)
        for i in range(4, 12): u.reg_write(R[i], 0x700 + i)
        u.reg_write(R[4], REC)
        u.reg_write(SP, STACKS + 0xF0000); u.reg_write(LR, HALT | 1)
        pc = addr | 1
        while True:
            self.nap = None
            u.emu_start(pc, HALT, count=limit)
            pc = u.reg_read(PC) & ~1
            if pc == HALT: break
            assert self.nap is not None, f"a call does not come to an end, pc {pc:#x}"
            ctx = u.context_save(); self.go(self.nap, ui=False); u.context_restore(ctx); pc |= 1
        assert u.reg_read(SP) == STACKS + 0xF0000 and u.reg_read(R[4]) == REC and [u.reg_read(R[i]) for i in range(5, 12)] == [0x700 + i for i in range(5, 12)]
        r = u.reg_read(R[0]); u.context_restore(saved); self.cur = cur
        return r

    def step(self, t):
        """One simulated millisecond of a thread (speed = instructions per ms), or its nap."""
        if t["done"] or t["wake"] > self.now: return
        if t["then"]: t["then"](); t["then"] = None
        if self.held and self.held.random() < 0.1: t["wake"] = self.now + self.held.choice((3, 6, 9, 14, 20, 28, 40, 90)); return    # Linux runs something else
        u, self.cur = self.u, t
        if t["ctx"]: u.context_restore(t["ctx"])
        else: u.reg_write(SP, t["sp"]); u.reg_write(LR, HALT | 1); u.reg_write(R[0], t["arg"])
        self.nap = None
        u.emu_start(t["pc"] | 1, HALT, count=self.speed)
        t["pc"] = u.reg_read(PC) & ~1
        self.cur = None
        if t["pc"] == HALT:
            assert u.reg_read(SP) == t["sp"]; t["done"] = True; return
        t["ctx"], t["wake"] = u.context_save(), self.now + (self.nap or 1)

    def go(self, ms, ui=True):
        for _ in range(int(ms)):
            self.tick()
            for t in list(self.th): self.step(t)
            n, = self.u.mem_read(OBJ + PAINT_N, 1)
            if ui and (n or self.now - self.last_draw >= 500): self.draw(n)

    def until(self, f, ms):
        for _ in range(ms // 20):
            if f(): return True
            self.go(20)
        return f()

    def draw(self, n):
        self.last_draw = self.now
        if n: self.u.mem_write(OBJ + PAINT_N, bytes([n - 1]))
        cb = self.word(GE + 0x22C)
        if not cb: return
        self.rects = 0
        self.call(cb & ~1)
        assert self.scene == 0
        s = self.text() if self.rects else ""
        if not self.texts or self.texts[-1] != s: self.texts.append(s)

    def on(self): self.call(self.base + (M["on"] & ~1), 1); return self
    def off(self): self.call(self.base + (M["off"] & ~1), 0)
    def err(self): return self.u.mem_read(REC + 0x8E, 1)[0]
    def tag(self, t): return [int(l.split()[1], 16) for l in self.log if l.split()[0] == t]

    def clean(self):
        """Nothing left behind: lock as before, memory returned, no request left in a frame, nothing running."""
        a, b = bytearray(self.buf[0x043AB]), bytearray(self.before[0x043AB]); o = self.lock & 0xFFF
        a[o + 0xC:o + 0x28] = b[o + 0xC:o + 0x28]                            # Sony's own note of the last picture stays, as after Sony's stop
        assert a == b, ("the lock is not as before", a[o:o + 12].hex(), b[o:o + 12].hex(), self.now, self.path, self.log[-9:])
        assert not self.reserved and not self.writing and not self.hw, (self.reserved, self.writing, self.hw)
    def gone(self):
        left = [m for m in self.maps.values() if m != (0, 0x1000)]            # the two hub pages are permanent (lab_hub.h)
        assert all(t["done"] for t in self.th) and not left and len(self.maps) <= 2 and not self.fds and not self.handles, (self.maps, self.fds, self.handles)

    def wrong(self, u, access, addr, size, value, ud): raise AssertionError(f"forbidden memory access at {addr:#x}, pc {u.reg_read(PC):#x} (mod +{u.reg_read(PC) - self.base:#x})")

    # ---- Linux
    def svc(self, u, intno, ud):
        nr, a = u.reg_read(R[7]), [u.reg_read(x) for x in R[:6]]
        v = 0
        if nr == 263: u.mem_write(a[1], struct.pack("<II", self.now // 1000, self.now % 1000 * 1000000))
        elif nr == 162:
            s, ns = struct.unpack("<II", u.mem_read(a[0], 8)); self.nap = max(1, s * 1000 + ns // 1000000); u.reg_write(R[0], 0); u.emu_stop(); return
        elif nr == 5:
            name = bytes(u.mem_read(a[0], 40)).split(b"\0")[0]
            assert (name, a[1]) in ((b"/dev/mem", 0x80000), (b"/dev/mem", 0x80002), (b"/proc/udm/dmm_units", 0x80000), (b"/tmp_bt/mods/raw_film.log", 0x441)), (name, hex(a[1]))
            if name[:5] == b"/proc" and not self.listing: v = -2
            else: self.nfd += 1; self.fds[self.nfd] = [name, a[1], 0]; v = self.nfd
        elif nr == 3:
            f = self.fds[a[0]]; assert f[0] == b"/proc/udm/dmm_units"
            b = LISTS[9 if self.path == 9 else 8][f[2]:f[2] + min(a[2], 1000)]; f[2] += len(b); u.mem_write(a[1], b); v = len(b)
        elif nr == 4:
            assert self.fds[a[0]][0].endswith(b".log"); self.log.append(bytes(u.mem_read(a[1], a[2])).decode().strip()); v = a[2]
        elif nr == 6: del self.fds[a[0]]
        elif nr == 192:
            n = (a[1] + 0xFFF) & ~0xFFF
            v = self.next_map; self.next_map += n + 0x1000
            if a[4] in self.fds:
                f, p = self.fds[a[4]], a[5]
                assert f[0] == b"/dev/mem" and a[3] == 1 and (p in PAGES and a[1] == 0x1000 or p == POOL_PAGE and a[1] == 0xC000), f"map of {p << 12:#x}"
                assert a[2] == (3 if p in WRITABLE else 1) and f[1] == (0x80002 if p in WRITABLE else 0x80000), "a page is mapped for writing that must not be"
                if self.ok_pages is not True and p == self.ok_pages: v = -12
                else:
                    u.mem_map_ptr(v, n, UC_PROT_READ | (UC_PROT_WRITE if p in WRITABLE else 0), ctypes.addressof(self.buf[p]))
                    self.maps[v] = (p << 12, n)
                    if p in WRITABLE: u.hook_add(UC_HOOK_MEM_WRITE, self.stored, (v, p << 12), begin=v, end=v + n - 1)
            else:
                assert a[3] == 0x22
                if a[1] > 0x1000 and not self.ok_buffer: v = -12
                else: u.mem_map(v, n, UC_PROT_ALL); self.maps[v] = (0, n)
        elif nr == 91:
            pa, n = self.maps[a[0]]; assert n == (a[1] + 0xFFF) & ~0xFFF; del self.maps[a[0]]; u.mem_unmap(a[0], n)
        elif nr not in (0x0F0002, 144): raise AssertionError(f"unexpected system call {nr}")
        u.reg_write(R[0], v & 0xFFFFFFFF)

    def stored(self, u, access, addr, size, value, ud):
        if ud[0] not in self.maps: return
        a = addr - ud[0] + ud[1]
        if a >> 12 == 0x043AB: assert any(a == w and size == n for w, n in WRITES), f"a store of {size} bytes to {a:#x}"; return
        o = POOL + (a - POOL) // OBJ_LEN * OBJ_LEN; f = next((x for x in self.life if x["o"] == o), None)
        assert (a - o, size) in FIELDS, f"a store of {size} bytes to +{a - o:#x} of a frame"
        assert f and f["age"] == 0, "a request is written into a frame that is not waiting for its set-up"
        assert (self.now - self.t0) % self.period < self.period * 0.75, "a request is written too close to the set-up"
        if a - o == 0xE29: f["asked"] = True

    # ---- Sony's functions
    def code(self, u, addr, size, ud):
        self.wait = None
        v = self.fn[addr]([u.reg_read(x) for x in R[:4]])
        u.reg_write(R[0], (v or 0) & 0xFFFFFFFF); u.reg_write(PC, u.reg_read(LR))
        if self.wait:
            assert self.cur, "Sony's UI thread is made to wait"
            self.nap, self.cur["then"] = self.wait; u.emu_stop()

    def f_new(self, r): self.brk += 32; return self.brk - 32
    def f_ev(self, r): assert r[1] == 0x150701A0
    def f_push(self, r): assert r[0] == 0x1234
    def f_thread(self, r):
        if self.ok_threads is False or (self.ok_threads == "one" and self.th): return 11
        self.th.append(dict(pc=r[2] & ~1, arg=r[3], ctx=None, wake=self.now + 2, done=False, then=None, sp=STACKS + 0x30000 * (1 + (min(set(range(3)) - {x['k'] for x in self.th if not x['done']}))), k=min(set(range(3)) - {x['k'] for x in self.th if not x['done']})))
        assert sum(not t["done"] for t in self.th) <= 3
        return 0
    def f_detach(self, r): return 0
    def f_ge(self, r): return GE if self.ok_hub else 0
    def f_canvas(self, r): return CANVAS
    def f_scissor(self, r): return 0
    def f_begin(self, r): self.scene += 1
    def f_end(self, r): self.scene -= 1
    def f_rect(self, r):
        x, y, w, h = struct.unpack("<4h", self.u.mem_read(r[2], 8)); self.rects += 1
        assert self.scene == 1 and 0 <= x and x + w <= 640 and 0 <= y and y + h <= 480 and w > 0 and h > 0

    # the memory manager
    def f_alloc(self, r):
        assert r[1] == 0 and r[0] in UNITS and self.cur and (r[0] == 0x5056E) == (self.path != 9), "only the units of this state, never on Sony's UI thread"
        self.allocs += 1; n, places = UNITS[r[0]]; left = [p for p in places if p not in self.sony[9 if self.path == 9 else 8] and p not in [x[0] for x in self.reserved.values()]]
        if self.mem == "none" or not left or (self.mem == "few" and len(self.reserved) >= 2): self.wait = (10000, None); return 0x80000005
        h, self.brk = self.brk, self.brk + 32; no = 0x1200 + self.allocs
        self.u.mem_write(h, struct.pack("<7I", 0, 0, 0, r[0], no, 1 + (self.mem == "two pieces"), 0)); self.u.mem_write(r[2], struct.pack("<I", h)); self.reserved[h] = (left[0], n, no); return 0

    def f_extent(self, r): self.u.mem_write(r[2], struct.pack("<II", *self.reserved[r[0]][:2])); return 0

    def f_free(self, r):
        a, n, _ = self.reserved.pop(r[0])
        assert not any(x["on"] and a <= x["pa"] < a + n for x in self.hw), "the memory is given back while the hardware still writes to it"
        assert not any(a <= p < a + n for w in self.writing.values() for p, k in w[2]), "the memory is given back while a card still reads it"
        for f in self.life: assert not (f["age"] == 0 and self.r8(f["o"] + 0xE29) and a <= self.r32(f["o"] + 0xE2C) < a + n), "the memory is given back while a frame still names it"
        return 0

    # the cards: A: = slot 2 (mmca), E: = slot 1 (mmcb)
    def f_letter(self, r):
        dev = bytes(self.u.mem_read(r[0], 12)).split(b"\0")[0]
        return {b"/dev/mmca": ord("A") * (2 in self.cards), b"/dev/mmcb": ord("E") * (1 in self.cards)}[dev]

    def name(self, a, what):
        n = bytes(self.u.mem_read(a, 24)).split(b"\0")[0].decode()
        assert re.fullmatch(r"[AE]:/RF\d{4}(/F\d{7}\.RAW|/INFO\.TXT|)", n), n
        assert {"A": 2, "E": 1}[n[0]] in self.cards
        return n

    def f_open(self, r):
        n = self.name(r[0], "open")
        if r[2] == 1:
            if n not in self.files: return 0x80000002
        else:
            assert r[2] == 7 and n not in self.files, "an existing file is opened for writing"
            if self.fail == ("open", n[0]): return 0x80000030
            self.files[n] = b""; self.made.append(n)
        h = 0x40 + len(self.log) * 100 + len(self.made) + len(self.handles) * 7 + 1
        while h in self.handles: h += 1
        self.handles[h] = [n, r[2]]
        self.u.mem_write(r[1], struct.pack("<I", h)); return 0

    def f_write(self, r):
        n, mode = self.handles[r[0]]; assert mode == 7 and n.endswith("TXT")
        k = r[2] // 2 if self.fail == ("write", n[0]) else r[2]
        self.files[n] += bytes(self.u.mem_read(r[1], k)); return k

    def f_flush(self, r):
        n, mode = self.handles[r[0]]; assert mode == 7 and self.cur, "only a file that is being written, never on Sony's UI thread"
        if self.fail == ("flush", "INFO"): return 0x80000088
        self.on_card = dict(self.files); return 0

    def f_close(self, r):
        n, mode = self.handles.pop(r[0]); return 0x80000031 if mode == 7 and self.fail == ("close", n[0]) else 0

    def f_mkdir(self, r):
        n = self.name(r[0], "mkdir")
        if n in self.folders[n[0]]: return 0x80010001
        if self.fail == ("mkdir", n[0]): return 0x80000030
        self.folders[n[0]].add(n); return 0

    def f_direct(self, r):
        n, count = self.name(r[0], "direct"), self.word(self.u.reg_read(SP)); assert n[:9] in self.folders[n[0]] and n not in self.files
        assert struct.unpack("<11H", self.u.mem_read(r[1], 22)) == (0, 0x6000, 0x5D9C, 0x6000, 0x5D9C, 0xFFFF, 0, 0xFFFF, 0, 0xFFFF, 0x6000)
        assert 1 <= count <= 8 and self.cur, "at most 8 pieces, never on Sony's UI thread"
        lst = struct.unpack(f"<{2 * count}I", self.u.mem_read(r[3], 8 * count)); P = list(zip(lst[::2], lst[1::2])); assert sum(k for a, k in P) == r[2] <= 0x20000000
        what = []
        for a, k in P:
            assert any(b <= a and a + k <= b + m for b, m, _ in self.reserved.values()) and not a & 0xFFF and not k & 0xFFF, "a piece outside the reserved memory"
            assert not any(x["on"] and x["pa"] < a + k and a < x["pa"] + x["n"] for x in self.hw), "a card reads a slot the hardware is writing"
            what.append(self.mem_is[max(p for p in self.mem_is if p <= a)])
        slot = {"A": 2, "E": 1}[n[0]]; assert slot not in [w[0] for w in self.writing.values()], "two files at once on one card"
        bad = self.fail and self.fail[0] == "direct" and self.fail[1] == slot and len(self.log_saved) >= self.fail[2]
        self.writing[n] = (slot, self.now, P); self.peak = max(self.peak, len(self.writing)); self.made.append(n)
        def done():
            assert None not in what and [self.mem_is[max(p for p in self.mem_is if p <= a)] for a, k in P] == what, "a frame changed while it was being saved"
            del self.writing[n]
            if not bad: self.files[n] = (what, r[2]); self.log_saved.append(n)
        self.wait = (5 if bad else max(1, round(r[2] / self.rate[slot - 1] / 1e3)), done); return 0x80010003 if bad else 0

    # ---- what the text file says
    def lines(self, n):
        return [dict(x.split("=", 1) for x in l.split() if "=" in x) | {"": l.split()[0]} for l in self.files[n].decode().splitlines() if l]




def shape(mode, picture, fmt):
    """What the mod has to save, calculated here on its own."""
    w, h = SIZES[mode]; vw, vh, top = {0x05: (2000, 1124, 6), 0x4D: (3840, 2160, 8), 0x4C: (3840, 2160, 8), 0x13: (5012, 2820, 4), 0x1F: (6000, 3376, 8)}[mode]
    lb = w // 4 * QUARTERS[(2, 4, 1)[fmt]]; lines = h if picture == 0 else (vw // 2 if picture == 1 else vw * 5 // 12) & ~1
    first = 0 if picture == 0 else (top + (vh - lines) // 2) & ~1
    return lb, first, lines


class Case(unittest.TestCase):
    def ended(self, c, ms=60000, n=1): self.assertTrue(c.until(lambda: len(c.tag("rf_end")) >= n, ms), c.log[-8:]); c.go(60)

    def film(self, c, no=1, step=1, lost=0, result=0, cards="EA"):
        """Reads the film as the Mac tool will: all files of both cards by number. Every frame must be the right one of the core's."""
        info = {}
        for l in c.files[f"{cards[0]}:/RF{no:04d}/INFO.TXT"].decode().splitlines():
            for x in l.split():
                if "=" in x: info.setdefault(x.split("=", 1)[0], x.split("=", 1)[1])
        for k in cards[1:]: self.assertEqual(c.files[f"{k}:/RF{no:04d}/INFO.TXT"], c.files[f"{cards[0]}:/RF{no:04d}/INFO.TXT"])
        fb, got = int(info["frame_bytes"]), {}
        for n, (what, size) in ((n, v) for n, v in c.files.items() if f":/RF{no:04d}/F" in n):
            self.assertTrue(size % fb == 0 and size // fb == len(what) and 1 <= len(what) <= 5, (n, size, len(what)))
            for i, w in enumerate(what): self.assertNotIn(int(n[11:18]) + i, got); got[int(n[11:18]) + i] = w
        base = {w - k * step for k, w in got.items()}
        self.assertEqual(len(base), 1 if got else 0, "a frame has the wrong number")
        self.assertEqual((int(info["result"]), int(info["frames"])), (result, len(got)), info)
        holes = sorted(set(range(max(got) + 1)) - set(got)) if got else []
        if lost is not None: self.assertEqual((int(info["lost"]), len(holes)), (lost, lost), (info, holes[:9]))
        return info, got


class Normal(Case):
    def test_red_button(self):
        c = Cam().on(); self.assertEqual(c.err(), 0)
        c.go(6000); self.assertEqual((c.allocs, c.made, c.asked), (0, [], 0)); self.assertIn("RAW FILM: READY FOR THE RED BUTTON", c.texts)      # only armed: nothing is held
        c.set_path(9); c.go(3000); self.assertEqual(sorted(a for a, n, x in c.reserved.values()), [0x99C00000, 0xAD400000, 0xB9C00000])
        c.set_path(8); self.ended(c); c.clean(); i, g = self.film(c)
        self.assertGreater(len(g), 40); self.assertEqual((i["film"], i["mode"], i["kind"], i["width"], i["height"], i["joined"]), ("1", "0000004d", "2", "4352", "2176", "3864"))
        self.assertAlmostEqual(int(i["period_us"]), 41708, delta=400)
        self.assertEqual(c.on_card, c.files); self.assertEqual(c.peak, 2); self.assertEqual(c.wiped, 0)
        print("   both cards:", len(g), "frames,", {k: i[k] for k in ("slots", "free_min", "look_ms_max", "late", "wiped", "odd", "frame_bytes")}, "messages:", " | ".join(x for x in c.texts if x))
        c.set_path(9); c.go(2500); c.set_path(8); self.ended(c, n=2); self.film(c, 2); c.off(); c.clean(); c.gone()                              # a second clip
        for f in c.life: self.assertEqual(c.r8(f["o"] + 0xE29), 0)

    def test_in_standby(self):
        c = Cam((1, 2, 0, 0, 0, 1)).on(); self.ended(c); c.clean(); i, g = self.film(c); self.assertAlmostEqual(len(g), 120, delta=3); self.assertEqual((i["slots"], i["path"]), ("70", "8"))
        self.assertIn(f"RAW FILM: {len(g)} FRAMES SAVED, LOST 0", c.texts); c.go(9000); self.assertEqual(len(c.tag("rf_film")), 1); c.off(); c.clean(); c.gone()

    def test_every_2nd(self):
        c = Cam((1, 2, 0, 0, 1, 1)).on(); self.ended(c); c.clean(); i, g = self.film(c, step=2); self.assertAlmostEqual(len(g), 60, delta=2); c.off(); c.gone()


class Modes(Case):
    def test_all(self):
        for mode, fps in ((0x05, 59.94), (0x05, 23.976), (0x4D, 23.976), (0x4C, 29.97), (0x13, 29.97), (0x1F, 23.976)):
            for picture in (0, 1, 2):
                for fmt in (0, 1, 2):
                    path = 8 + (picture + fmt) % 2; c = Cam((9 - path, picture, fmt, 0, 0, 0), fps=fps, mode=mode, path=8).on(); c.go(600)
                    if path == 9: c.set_path(9); c.go(2600); c.set_path(8)
                    self.ended(c); c.clean(); r = c.tag("rf_end")[0] >> 24; i, g = self.film(c, result=r); self.assertIn(r, (0, ERR["FULL"]))
                    lb, first, lines = shape(mode, picture, fmt); off, fb = int(i["offset"]), int(i["frame_bytes"])
                    self.assertEqual((int(i["line_bytes"]), int(i["from_line"]), int(i["lines"])), (lb, first, lines))
                    self.assertTrue(off % 4096 == 0 == fb % 4096 and off <= first * lb < off + 4096 and off + fb - 4096 < (first + lines) * lb <= off + fb <= (lb * SIZES[mode][1] + 4095) & ~4095, i)
                    self.assertGreater(len(g), 15); c.off(); c.gone()

    def test_other_mode(self):
        c = Cam(mode=0x46).on(); c.set_path(9); c.go(3000); self.assertIn("RAW FILM: NOT IN THIS VIDEO MODE 70", c.texts); self.assertEqual((c.allocs, c.made), (0, [])); c.off(); c.clean(); c.gone()


class Cards(Case):
    def test_one_card(self):
        for cards, k, rate in (((1,), "E", (148, 68)), ((2,), "A", (148, 90))):
            c = Cam((1, 2, 1, 0, 0, 0), cards=cards, rate=rate).on(); self.ended(c); c.clean(); i, g = self.film(c, cards=k); self.assertGreater(len(g), 45); self.assertEqual(c.peak, 1); c.off(); c.gone()
        for cfg, k in ((1, "E"), (2, "A")):
            c = Cam((1, 2, 1, cfg, 0, 0), rate=(148, 90)).on(); self.ended(c); c.clean(); self.film(c, cards=k); self.assertTrue(all(n[0] == k for n in c.files)); c.off(); c.gone()

    def test_too_slow(self):
        c = Cam((1, 0, 0, 0, 0, 4), mode=0x1F).on(); self.ended(c); c.clean(); i, g = self.film(c, result=ERR["FULL"]); self.assertGreater(len(g), 28)          # full frame: ends by itself, without holes
        self.assertIn(f"RAW FILM: CARDS TOO SLOW, {len(g)} FRAMES SAVED", c.texts); print("   full frame 24p whole, normal format:", len(g), "frames,", round(int(i["film_ms"]) / 1000, 1), "s"); c.off(); c.gone()

    def test_no_card(self):
        c = Cam(cards=()).on(); c.set_path(9); c.go(2000); self.assertIn("RAW FILM: NO MEMORY CARD", c.texts); c.off(); c.clean(); c.gone(); self.assertEqual(c.allocs, 0)

    def test_folder_there(self):
        c = Cam((1, 2, 1, 0, 0, 0), folders=("E:/RF0001", "A:/RF0001", "A:/RF0002")).on(); self.ended(c); c.clean(); self.film(c, 3); c.off(); c.gone()

    def test_card_fails(self):
        for slot in (1, 2):
            c = Cam((1, 2, 0, 0, 0, 1), fail=("direct", slot, 5)).on(); self.ended(c); c.clean(); r = c.tag("rf_end")[0] >> 24; self.assertEqual(r, ERR["WRITE"])
            i, g = self.film(c, result=r, lost=None); self.assertGreater(len(g), 20); self.assertEqual(i["error"], "80010003"); c.off(); c.gone()
        for what in (("open", "E"), ("open", "A"), ("write", "E"), ("write", "A"), ("flush", "INFO"), ("mkdir", "E"), ("mkdir", "A")):
            c = Cam((1, 2, 0, 0, 0, 0), fail=what).on(); self.ended(c); c.clean(); self.assertNotEqual(c.tag("rf_end")[0] >> 24, 0, what); self.assertEqual(c.asked, 0, what); c.off(); c.gone()
        c = Cam((1, 2, 0, 0, 0, 0), fail=("close", "E")).on(); self.ended(c); c.clean(); self.assertEqual(c.tag("rf_end")[0] >> 24, ERR["CLOSE"]); self.film(c); c.off(); c.gone()

    def test_battery_out(self):
        """Taken out at any moment: what the card holds then is INFO with everything that is needed to read the frames."""
        c = Cam().on(); c.go(1000); c.set_path(9); c.go(2000)
        for n in ("E:/RF0001/INFO.TXT", "A:/RF0001/INFO.TXT"):
            t = c.on_card[n].decode()
            for k in ("mode=0000004d", "kind=2", "width=4352", "height=2176", "line_bytes=4352", "offset=", "frame_bytes=", "joined=3864", "visible_width=3840"): self.assertIn(k, t)
            self.assertNotIn("result=", t)
        c.off(); c.clean(); c.gone()


class Memory(Case):
    def test_less(self):
        c = Cam((1, 2, 0, 0, 0, 0), mem="few").on(); self.ended(c, 90000); c.clean(); i, g = self.film(c, result=ERR["FULL"]); self.assertEqual((i["slots"], len(g) >= 10), ("10", True)); c.off(); c.gone()      # a short film, but whole
        c = Cam((1, 2, 0, 0, 0, 0), mem="none").on(); self.ended(c, 90000); c.clean(); self.assertEqual((c.tag("rf_end")[0] >> 24, c.allocs, c.asked), (ERR["MEM"], 1, 0)); c.off(); c.gone()
        c = Cam((1, 2, 0, 0, 0, 0), mem="two pieces").on(); self.ended(c); c.clean(); self.assertEqual((c.tag("rf_end")[0] >> 24, c.asked), (ERR["MEM"], 0)); c.off(); c.gone()
        c = Cam(buffer=False).on(); c.set_path(9); c.go(2000); self.assertIn("RAW FILM: TOO LITTLE MEMORY", c.texts); self.assertEqual(c.allocs, 0); c.off(); c.clean(); c.gone()

    def test_sony_uses_a_place(self):
        """A place that stands in Sony's list is not asked for, because the manager would wait 10 s for it."""
        for busy, unit, n in ((0x99C00000, "36e", 0xC800000), (0xAD400000, "36f", 0x6400000), (0xB9C00000, "371", 0x6400000)):
            old = LISTS[9]; LISTS[9] = old.rstrip(b"\n") + b"\n0291 0000%s 1 0 1 1 0 0 %08x %08x 0291\n" % (unit.encode(), busy, n)
            try:
                c = Cam(sony={8: [], 9: TAKEN[9] + [busy]}).on(); c.go(700); c.set_path(9); c.go(2000); self.assertEqual((c.allocs, len(c.reserved)), (2, 2)); self.assertNotIn(busy, [x[0] for x in c.reserved.values()])
                c.set_path(8); self.ended(c); c.clean(); self.assertEqual(c.tag("rf_mem_used"), [busy]); c.off(); c.gone()
            finally: LISTS[9] = old


class Core(Case):
    def test_slow_prepare(self):
        c = Cam((1, 2, 0, 0, 0, 1), core="slow prepare").on(); self.ended(c); c.clean(); i, g = self.film(c); print("   preparation takes up to 3 ms:", len(g), "frames, wiped", i["wiped"]); c.off(); c.gone()

    def test_some_refused(self):
        c = Cam((1, 2, 0, 0, 0, 1), core="refuses").on(); self.ended(c); c.clean(); i, g = self.film(c, lost=None); self.assertGreater(c.refused, 10); self.assertGreaterEqual(int(i["lost"]), c.refused - 1); self.assertGreater(len(g), 80); c.off(); c.gone()

    def test_never_finished(self):
        c = Cam(core="hangs").on(); c.go(700); c.set_path(9); c.go(4000); c.set_path(8); self.ended(c)
        self.assertEqual(c.tag("rf_end")[0] >> 24, ERR["NOT_DONE"]); self.assertTrue(c.reserved and c.tag("rf_kept_reserved")); self.assertEqual(c.texts[-1], "RAW FILM: STOP - TAKE THE BATTERY OUT")
        c.off(); c.gone(); self.assertTrue(c.reserved); c.on(); self.assertEqual((c.err(), bool(c.tag("rf_battery_first"))), (1, True)); c.gone()

    def test_somebody_else(self):
        for a, v in ((LOCK + 0xA, 1), (LOCK + 0xA, 2), (LOCK + 8, 1), (LOCK + 9, 1)):
            c = Cam(busy=(a, v)).on(); c.go(700); c.set_path(9); c.go(2500); self.assertIn("RAW FILM: CAMERA BUSY", c.texts); self.assertEqual((c.allocs, c.asked, c.made), (0, 0, [])); c.off(); c.clean(); c.gone()

    def test_other_lock(self):
        c = Cam((1, 2, 0, 0, 0, 0), which=1).on(); self.ended(c); c.clean(); self.film(c); c.off(); c.gone()


class Stop(Case):
    def test_any_time(self):
        rng = random.Random(5)
        for i in range(48):
            what = ("stop", "off", "mode", "photo")[i % 4]; c = Cam((0, 2, rng.randrange(3), 0, 0, 1), phase=rng.random(), rate=(rng.randrange(30, 150), rng.randrange(20, 70))).on(); c.go(700); c.set_path(9); c.go(rng.randrange(1, 2600))
            if what == "stop": c.set_path(8)
            elif what == "mode": c.set_mode(0x13, SIZES[0x13])
            elif what == "photo": c.set_path(2)
            else: c.off(); c.clean(); c.gone(); self.assertEqual(c.tag("rf_off_busy"), [])
            if what != "off": c.go(3500 if what == "mode" else 9000); c.off()
            c.clean(); c.gone()
            for n in range(1, 1 + len(c.tag("rf_end"))):
                if f"E:/RF{n:04d}/INFO.TXT" in c.files and b"result=" in c.files[f"E:/RF{n:04d}/INFO.TXT"]: self.film(c, n, result=c.tag("rf_end")[n - 1] >> 24, lost=None)

    def test_on_off_on(self):
        c = Cam((1, 2, 1, 0, 0, 0)).on(); self.ended(c); c.off(); c.gone(); c.log.clear(); c.on(); self.ended(c); self.film(c, 1); self.film(c, 2); c.off(); c.gone(); c.clean()


class Refuse(Case):
    def test_other_bytes(self):
        for i, (n, a) in enumerate(CHECKED):
            c = Cam(bad=i).on(); self.assertEqual((c.err(), len(c.tag("rf_refused"))), (1, 1), n); c.set_path(9); c.go(2000); self.assertEqual((c.th, c.allocs, c.made), ([], 0, [])); c.off(); c.clean(); c.gone()
        for a in (0x039345D8, 0x039345F7, 0x0393CA30, 0x0393CA4F, 0x0393CB40, 0x0393CB5F, 0x03ADFE20, 0x03ADFE3F):
            c = Cam(bad_core=a).on(); self.assertEqual((c.err(), len(c.tag("rf_other_core"))), (1, 1), hex(a)); c.set_path(9); c.go(2000); self.assertEqual((c.th, c.allocs), ([], 0)); c.off(); c.clean(); c.gone()

    def test_no_map_no_hub_no_thread(self):
        for p in list(PAGES) + [POOL_PAGE]:
            c = Cam(pages=p).on(); self.assertEqual((c.err(), len(c.tag("rf_nomap"))), (1, 1), hex(p)); c.clean(); c.gone()
        c = Cam(hub=False).on(); self.assertEqual((c.err(), len(c.tag("rf_nohub"))), (1, 1)); c.clean(); c.gone()
        c = Cam(threads=False).on(); self.assertEqual((c.err(), len(c.tag("rf_nothread"))), (1, 1)); c.clean(); c.gone()
        c = Cam((1, 2, 0, 0, 0, 0), threads="one").on(); self.ended(c); c.clean(); self.assertEqual((c.tag("rf_end")[0] >> 24, c.asked), (ERR["THREAD"], 0)); c.off(); c.gone()


class Random(Case):
    def test_random(self):
        seed = int(os.environ.get("SEED", "1")); frames = lost = 0
        for i in range(int(os.environ.get("RUNS", "25"))):
            rng = random.Random(seed * 1000 + i); mode, fps = rng.choice(((0x05, 59.94), (0x05, 23.976), (0x4D, 23.976), (0x4C, 29.97), (0x13, 29.97), (0x1F, 23.976)))
            c = Cam((rng.randrange(2), rng.randrange(3), rng.randrange(3), rng.choice((0, 0, 0, 1, 2)), rng.choice((0, 0, 1)), rng.randrange(2)), mode=mode, fps=fps, phase=rng.random(), held=rng if rng.random() < 0.7 else None, which=rng.randrange(2),
                    core=rng.choice(("ok", "ok", "ok", "slow prepare", "refuses")), mem=rng.choice(("ok", "ok", "few")), cards=rng.choice(((1, 2), (1, 2), (1,), (2,))), rate=(rng.randrange(20, 200), rng.randrange(10, 90)), speed=rng.choice((60000, 60000, 8000))).on(); step = 1 + (c.u.mem_read(c.st + 4, 1)[0] == 1)
            for _ in range(rng.randrange(2, 6)):
                x = rng.randrange(8)
                if x < 4: c.set_path(9 if c.path == 8 else 8)
                elif x == 4: c.off(); c.clean(); c.on()
                elif x == 5: c.set_path(rng.choice((2, 8, 9, 0)))
                c.go(rng.randrange(4500))
            c.set_path(8); c.go(rng.randrange(2500)); c.off(); c.clean(); c.gone(); self.assertEqual(c.tag("rf_off_busy"), [], (seed, i))
            for n in range(1, 1 + len(c.tag("rf_film"))):
                k = "".join(k for k in "EA" if f"{k}:/RF{n:04d}/INFO.TXT" in c.files)
                if k and b"result=" in c.files[f"{k[0]}:/RF{n:04d}/INFO.TXT"]:
                    r = int(re.search(rb"result=(\d+)", c.files[f"{k[0]}:/RF{n:04d}/INFO.TXT"]).group(1)); inf, g = self.film(c, n, step=step, result=r, lost=None, cards=k); frames += len(g); lost += int(inf["lost"])
        print(f"   seed {seed}: {frames} frames saved, {lost} lost, every saved one is the right one")


if __name__ == "__main__":
    names = {"normal": Normal, "modes": Modes, "cards": Cards, "memory": Memory, "core": Core, "stop": Stop, "refuse": Refuse, "random": Random}
    parts = [a for a in sys.argv[1:] if a in names] or list(names)
    s = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(names[p]) for p in parts)
    sys.exit(not unittest.TextTestRunner(verbosity=1).run(s).wasSuccessful())
