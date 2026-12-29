#!/usr/bin/env python3
"""Runs the finished RawTest.mod (ARM code, as packed) against a simulated camera.

Real: the mod, its addresses as the loader relocates them, the first bytes of Sony's functions (libObj.so, libInfraFsys.so and
viewUnified2.so of firmware 4.04), the two code pages of av-cam it compares, the overlay hub. Simulated: av-cam's variables and the
core that takes a picture once per frame, Sony's memory manager, both memory cards behind Sony's file functions, the screen, the clock.
Every /dev/mem page must be one of the nine named in the source, only two may be writable, and in those two only the bytes named in
WRITES may be stored to. The picture memory itself must never be mapped. Sony's own code is run together with the mod in test_with_sony.py.
FW_LIB = folder with libObj.so and viewUnified2.so from firmware 4.04, libInfraFsys.so in ../lib2, av-cam.bin in ..
Parts: python test_raw_test_unicorn.py [normal|cards|memory|core|stop|refuse|random]
"""
import ctypes, os, pathlib, random, re, struct, sys, unittest

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE, UC_MODE_THUMB, UC_PROT_ALL, UC_PROT_READ, UC_PROT_WRITE, Uc
from unicorn import arm_const as A

HERE = pathlib.Path(__file__).resolve().parent
MOD, LIB = pathlib.Path(os.environ.get("MOD_PATH", HERE / "build/RawTest.mod")), pathlib.Path(os.environ["FW_LIB"])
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
          end=0x61211E, rect=0x812344, open=0x1058FC, write=0x10325C, close=0x103F58, letter=0x101DF8, remove=0x102EE8, alloc=0x106244, extent=0x105068, free=0x100AC8, flush=0x101624)
DIRECT = 0x1CD2C
CHECKED = ([("libObj", OBJ + 0x5E1426), ("libObj", OBJ + 0x60DCA8 + 0x7000), ("libObj", OBJ + 0x60DCC0 + 0x7000), ("viewUnified2", VU + 0x2EDDB2), ("libInfraFsys", FS + DIRECT)] +
           [("libObj " + k, OBJ + FN[k]) for k in ("open", "write", "close", "letter", "remove", "alloc", "extent", "free", "flush")])
REQ, LOCK, WHICH = 0x040E4EF8, 0x043AB4AC, 0x0468D490
PAGES = {0x040E4: "request", 0x043AB: "lock", 0x0468D: "which", 0x04356: "args", 0x04339: "path", 0x040E1: "mode", 0x040E2: "permit", 0x03935: "code", 0x03ADF: "code 2"}
WRITABLE = {0x040E4, 0x043AB}
WRITES = [(REQ + 0x1A, 1), (REQ + 0x1E, 2), (REQ + 0x20, 4), (REQ + 0x24, 4), (REQ + 0x60, 1)] + [(LOCK + 0x28 * i + o, 1) for i in (0, 1) for o in (0, 8, 9, 0xA)]
QUARTERS = {0: 8, 1: 2, 2: 4, 3: 3, 4: 2}
LIST = b"".join(b"%08x type:1 status:2 alloc:1 open:1 rdv:0 serial:%d relation:0 0x%08x 0x%08x ext:%d\n" % (0x40000000 + i, i, 0x1000000 * i, 0x10000, i) for i in range(60))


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
    src = (HERE / "raw_test.c").read_text()
    body = re.search(r"struct rt_state \{(.*?)\n\};", src, re.S).group(1)
    out, off = {}, 0
    for typ, names in re.findall(r"^\s*(uint8_t|uint32_t|char)\s+([^;]+);", body, re.M):
        for n in names.split(","):
            name, *dims = re.split(r"[\[\]]+", n.strip().rstrip("]"))
            size = {"uint8_t": 1, "char": 1, "uint32_t": 4}[typ]
            off = (off + size - 1) // size * size
            out[name] = off
            for d in dims: size *= {"P_N": 9, "MAX_TAKES": 12}.get(d) or int(d)
            off += size
    return out


F, M = fields(), parse_mod(MOD.read_bytes())
assert M["name"] == "RAW Test" and M["bss"] == 512 and b"SMNU" in M["tail"]
ERR = dict(zip("FINE CARD NAME OPEN WRITE CLOSE MEM BUSY NOT_TAKEN NOT_DONE SIZE STOPPED".split(), range(12)))


class Cam:
    """core: how the camera core answers: ok | deaf (takes nothing) | hangs (never ends) | late (takes in the last moment) | bad size | bad address | bad number"""
    def __init__(self, cfg=(0, 0), fps=23.976, path=8, mode=0x1F, size=(6208, 3392), cards=(1, 2), files=(), mem="ok", core="ok", which=0, busy=None, bad=None, bad_core=None,
                 fail=None, rate=(148, 68), threads=True, hub=True, pages=True, buffer=True, listing=True, phase=0.0, held=None, speed=60000):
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
        for p in (0x03935, 0x03ADF): ctypes.memmove(self.buf[p], CORE[(p << 12) - CORE_PA:(p << 12) - CORE_PA + 0x1000], 0x1000)
        if bad_core is not None: self.buf[bad_core >> 12][bad_core & 0xFFF] ^= 1
        self.w32(0x04339E28, path); self.w32(0x040E1498, mode); self.w32(0x040E2828, 0x640C93A0); self.w8(WHICH, which)
        self.lock = LOCK + 0x28 * which
        for a in (0x0435617C, 0x043560C0): self.w32(a, 0x640E4EF8); self.w32(a + 4, 0x643AB4AC + 0x28 * which)
        for o in (0x24, 0x26): self.w8(REQ + o, 0)
        if busy: self.w8(busy[0], busy[1])
        self.before = {p: bytes(self.buf[p]) for p in PAGES}
        self.maps, self.next_map, self.fds, self.nfd = {}, MAPS, {}, 10
        self.log, self.brk, self.th = [], HEAP + 0x10000, []
        self.cards, self.rate, self.fail, self.handles, self.made, self.removed = cards, rate, fail, {}, [], []
        self.files = {n: ("old", 1) for n in files}; self.on_card = {}       # on_card: what survives when the battery is taken out
        self.texts, self.draws, self.rects, self.scene, self.last_draw = [], 0, 0, 0, 0
        self.events, self.shot, self.frames, self.shots, self.inside = [], None, 0, [], ("old photo",)
        self.reserved, self.allocs, self.writing, self.peak = None, 0, {}, 0
        self.ok_threads, self.ok_hub, self.ok_pages, self.ok_buffer, self.listing = threads, hub, pages, buffer, listing
        self.rec_flag = path == 9
        self.cur = None
        if bad is not None:
            a = CHECKED[bad][1]; b0, = u.mem_read(a + 1, 1); u.mem_write(a + 1, bytes([b0 ^ 1]))
        u.mem_write(REC, b"RAW Test\0"); u.mem_write(REC + 0x8C, bytes([2, 1, 0])); u.mem_write(REC + 0x94, struct.pack("<I", len(M["code"]))); u.mem_write(REC + 0x9C, struct.pack("<I", self.base))
        u.mem_write(OBJ + EV_MGR, struct.pack("<I", 0x1234))
        self.fn = {OBJ + a: getattr(self, "f_" + k) for k, a in FN.items()}
        self.fn[VU + 0x2EDDB2] = lambda r: self.rec_flag
        self.fn[FS + DIRECT] = self.f_direct
        for a in self.fn: u.hook_add(UC_HOOK_CODE, self.code, begin=a, end=a)
        u.hook_add(UC_HOOK_INTR, self.svc)
        u.hook_add(UC_HOOK_MEM_INVALID, self.wrong)

    # ---- av-cam's variables
    def at_(self, a): return self.buf[a >> 12], a & 0xFFF
    def r8(self, a): b, o = self.at_(a); return b[o]
    def r16(self, a): return self.r8(a) | self.r8(a + 1) << 8
    def r32(self, a): return self.r16(a) | self.r16(a + 2) << 16
    def w8(self, a, v): b, o = self.at_(a); b[o] = v & 0xFF
    def w16(self, a, v): self.w8(a, v); self.w8(a + 1, v >> 8)
    def w32(self, a, v): self.w16(a, v); self.w16(a + 2, v >> 16)

    def set_path(self, p): self.path, self.rec_flag = p, p == 9; self.w32(0x04339E28, p)
    def set_mode(self, m, size=None): self.mode = m; self.size = size or self.size; self.w32(0x040E1498, m)

    # ---- the core: once per frame it looks at the request (0x63935380), one and a half frames later the picture is finished (0x63adfe20)
    def frame(self):
        self.frames += 1
        if self.path not in (8, 9) or self.core == "deaf": return
        if self.core == "late" and self.frames % 9: return
        if self.r8(self.lock + 0xA) or not self.r8(REQ + 0x1A): return
        no, pa, n, kind = self.r16(REQ + 0x1E), self.r32(REQ + 0x20), self.r32(REQ + 0x24), self.r8(REQ + 0x60)
        w, h = self.size
        assert self.reserved and (no, pa, n) == self.reserved[1:4], "the core gets memory that is not reserved"
        need = w * h // 4 * QUARTERS[kind]
        assert need <= n, f"kind {kind} needs {need} bytes, there are {n}"
        assert not self.shot and not self.writing, "a picture while another one is taken or saved"
        self.w8(self.lock + 0xA, 1)
        self.shot = (self.now + self.period * 1.5, kind, no, pa, w, h)
        self.shots.append((kind, self.mode, self.path))

    def finish(self):
        _, kind, no, pa, w, h = self.shot
        if self.core == "hangs": return
        self.shot = None
        assert self.reserved, "the memory was given back while the picture was still being written"
        self.inside = ("picture", kind, len(self.shots))
        if self.core == "bad size": w += 8
        if self.core == "bad address": pa += 0x1000
        if self.core == "bad number": no ^= 1
        l = self.lock
        self.w16(l + 0xC, no); self.w32(l + 0x10, pa)
        for i, v in enumerate((w, h, w, h, w - 12, h - 4, 0, 0, 6, 2)): self.w16(l + 0x14 + 2 * i, v)
        self.w8(l + 0xA, 2); self.w8(l, 1); self.w8(l + 9, 1)

    def tick(self):
        self.now += 1
        if self.shot and self.now >= self.shot[0]: self.finish()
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
        """Nothing left behind: record and lock as before, memory returned, no thread, no map."""
        assert bytes(self.buf[0x040E4]) == self.before[0x040E4], "the request record is not as before"
        a, b = bytearray(self.buf[0x043AB]), bytearray(self.before[0x043AB])
        o = self.lock & 0xFFF
        a[o + 0xC:o + 0x28] = b[o + 0xC:o + 0x28]                            # Sony's own note of the last picture stays, as after Sony's stop
        assert a == b, "the lock is not as before"
        assert self.reserved is None and not self.writing and not self.shot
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
            assert (name, a[1]) in ((b"/dev/mem", 0x80000), (b"/dev/mem", 0x80002), (b"/proc/udm/dmm_units", 0x80000), (b"/tmp_bt/mods/raw_test.log", 0x441)), (name, hex(a[1]))
            if name[:5] == b"/proc" and not self.listing: v = -2
            else: self.nfd += 1; self.fds[self.nfd] = [name, a[1], 0]; v = self.nfd
        elif nr == 3:
            f = self.fds[a[0]]; assert f[0] == b"/proc/udm/dmm_units"
            b = LIST[f[2]:f[2] + min(a[2], 1000)]; f[2] += len(b); u.mem_write(a[1], b); v = len(b)
        elif nr == 4:
            assert self.fds[a[0]][0].endswith(b".log"); self.log.append(bytes(u.mem_read(a[1], a[2])).decode().strip()); v = a[2]
        elif nr == 6: del self.fds[a[0]]
        elif nr == 192:
            n = (a[1] + 0xFFF) & ~0xFFF
            v = self.next_map; self.next_map += n + 0x1000
            if a[4] in self.fds:
                f, p = self.fds[a[4]], a[5]
                assert f[0] == b"/dev/mem" and a[3] == 1 and p in PAGES and a[1] == 0x1000, f"map of {p << 12:#x}"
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
        assert any(a == w and size == n for w, n in WRITES), f"a store of {size} bytes to {a:#x}"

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
        self.th.append(dict(pc=r[2] & ~1, arg=r[3], ctx=None, wake=self.now + 2, done=False, then=None, sp=STACKS + 0x40000 * (len(self.th) % 2 + 1)))
        assert sum(not t["done"] for t in self.th) <= 2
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
        assert r[1] == 0 and r[0] in (0x5056E, 0x50505) and self.cur, "only the two photo RAW slots, never on Sony's UI thread"
        assert self.reserved is None
        self.allocs += 1
        if self.mem == "none" or (self.mem == "24" and r[0] == 0x5056E):
            self.wait = (10000, None); return 0x80000005
        n, pa = {0x5056E: (0x3000000, 0x84000000), 0x50505: (0x1800000, 0x82800000)}[r[0]]
        if self.mem == "odd address": pa = 0x80000000
        if self.mem == "odd size": n -= 0x1000
        h, self.brk = self.brk, self.brk + 32
        self.u.mem_write(h, struct.pack("<7I", 0, 0, 0, r[0] ^ (self.mem == "odd unit"), 0x1234, 1 + (self.mem == "two pieces"), 0))
        self.u.mem_write(r[2], struct.pack("<I", h))
        self.reserved = (h, 0x1234, pa, n)
        return 0

    def f_extent(self, r):
        assert r[0] == self.reserved[0] and r[1] == 0
        self.u.mem_write(r[2], struct.pack("<II", *self.reserved[2:4]))
        return 0x80000001 if self.mem == "no extent" else 0

    def f_free(self, r):
        assert r[0] == self.reserved[0], "somebody else's memory is given back"
        assert not self.shot, "the memory is given back while the core still writes to it"
        assert not self.writing, "the memory is given back while a card still reads it"
        assert not self.shots or (self.r8(self.lock + 0xA) == 0 and self.r8(REQ + 0x1A) == 0), "the memory is given back while the request still names it"
        self.reserved = None; return 0

    # the cards: A: = slot 2 (mmca), E: = slot 1 (mmcb)
    def f_letter(self, r):
        dev = bytes(self.u.mem_read(r[0], 12)).split(b"\0")[0]
        return {b"/dev/mmca": ord("A") * (2 in self.cards), b"/dev/mmcb": ord("E") * (1 in self.cards)}[dev]

    def name(self, a, what):
        n = bytes(self.u.mem_read(a, 24)).split(b"\0")[0].decode()
        assert re.fullmatch(r"[AE]:/RT\d{4}(K[0-4]\.RAW|T[AB]\.TXT|S[12]\.TMP)", n), n
        assert {"A": 2, "E": 1}[n[0]] in self.cards
        return n

    def f_open(self, r):
        n = self.name(r[0], "open")
        if r[2] == 1:
            if n not in self.files: return 0x80000002
        else:
            assert r[2] == 7 and n not in self.files, "an existing file is opened for writing"
            if self.fail == ("open", n[-6:]): return 0x80000030
            self.files[n] = b""; self.made.append(n)
        h = 0x40 + len(self.log) * 100 + len(self.made) + len(self.handles) * 7 + 1
        while h in self.handles: h += 1
        self.handles[h] = [n, r[2]]
        self.u.mem_write(r[1], struct.pack("<I", h)); return 0

    def f_write(self, r):
        n, mode = self.handles[r[0]]; assert mode == 7 and n.endswith("TXT")
        k = r[2] // 2 if self.fail == ("write", n[-6:]) else r[2]
        self.files[n] += bytes(self.u.mem_read(r[1], k)); return k

    def f_flush(self, r):
        n, mode = self.handles[r[0]]; assert mode == 7 and self.cur, "only a file that is being written, never on Sony's UI thread"
        if self.fail == ("flush", n[-6:]): return 0x80000088
        self.on_card = dict(self.files); return 0

    def f_close(self, r):
        n, mode = self.handles.pop(r[0]); return 0x80000031 if mode == 7 and self.fail == ("close", n[-6:]) else 0

    def f_remove(self, r):
        n = self.name(r[0], "remove")
        assert n in self.made and n.endswith("TMP") and n not in self.writing, f"{n} must not be deleted"
        del self.files[n]; self.removed.append(n); return 0

    def f_direct(self, r):
        n, count = self.name(r[0], "direct"), self.word(self.u.reg_read(SP))
        when = struct.unpack("<11H", self.u.mem_read(r[1], 22))
        assert when == (0, 0x6000, 0x5D9C, 0x6000, 0x5D9C, 0xFFFF, 0, 0xFFFF, 0, 0xFFFF, 0x6000)
        assert 1 <= count <= 8 and self.cur, "at most 8 pieces, never on Sony's UI thread"
        lst = struct.unpack(f"<{2 * count}I", self.u.mem_read(r[3], 8 * count))
        total = sum(lst[1::2])
        assert total - 0x1000 < r[2] <= total and r[2] <= 0x20000000, "Sony's rule for the sum of the pieces"       # mcmn_buf_SetDirectFileArea 0xa0e8
        _, no, pa, size = self.reserved
        for a, k in zip(lst[::2], lst[1::2]): assert pa <= a and a + k <= pa + size and not a & 0xFFF and not k & 0xFFF, "a piece outside the reserved memory"
        assert n not in self.files, "an existing file is overwritten"
        assert not self.shot, "saved before the picture was finished"
        slot = {"A": 2, "E": 1}[n[0]]
        assert slot not in [s for s, _ in self.writing.values()], "two files at once on one card"
        ms = max(1, round(r[2] / self.rate[slot - 1] / 1e6 * 1000))
        self.files[n] = (self.inside, r[2]); self.made.append(n)
        self.writing[n] = (slot, self.now)
        self.peak = max(self.peak, len(self.writing))
        self.wait = (ms, lambda: self.writing.pop(n))
        if self.fail == ("direct", n[-6:]): self.wait = (5, lambda: self.writing.pop(n)); return 0x80010003
        return 0

    # ---- what the text file says
    def lines(self, n):
        return [dict(x.split("=", 1) for x in l.split() if "=" in x) | {"": l.split()[0]} for l in self.files[n].decode().splitlines() if l]


ALL = [2, 1, 4, 3, 0]


class Case(unittest.TestCase):
    def done(self, c, ms=40000):
        self.assertTrue(c.until(lambda: c.tag("rt_end") or "NO MEMORY CARD" in c.text() or "TOO LITTLE" in c.text(), ms), c.log)
        c.go(50)

    def pictures(self, c, no=1, card="E", kinds=ALL, size=(6208, 3392)):
        for i, k in enumerate(kinds):
            what, n = c.files[f"{card}:/RT{no:04d}K{k}.RAW"]
            self.assertEqual((what[:2], n), (("picture", k), size[0] * size[1] // 4 * QUARTERS[k]))


class Normal(Case):
    def test_both_cards(self):
        c = Cam().on(); self.assertEqual(c.err(), 0)
        c.go(2500); self.assertEqual((c.shots, c.allocs, c.made), ([], 0, []))
        self.done(c); c.clean()
        self.assertEqual([k for k, m, p in c.shots], ALL)
        self.pictures(c)
        self.assertEqual(sorted(c.files), sorted(["E:/RT0001TA.TXT", "E:/RT0001TB.TXT"] + [f"E:/RT0001K{k}.RAW" for k in ALL]))
        self.assertEqual((sorted(c.removed), c.peak), (["A:/RT0001S2.TMP"] * 2 + ["E:/RT0002S1.TMP"] * 2, 2))
        a = c.files["E:/RT0001TA.TXT"]; self.assertTrue(a.startswith(b"RAW Test 1, before\nmode=0000001f\n") and a.endswith(LIST))
        t = c.lines("E:/RT0001TB.TXT")
        pics = [l for l in t if l[""] == "picture"]
        self.assertEqual([(int(l["kind"]), l["result"], l["saved"], l["width"], l["height"], l["file"]) for l in pics], [(k, "0", "0", "6208", "3392", f"RT0001K{k}.RAW") for k in ALL])
        for l in pics:
            w = [int(x, 16) for x in l["lock"].split(",")]
            self.assertEqual(w[4:], [0x84000000, 3392 << 16 | 6208, 3392 << 16 | 6208, 3388 << 16 | 6196, 0, 2 << 16 | 6]); self.assertEqual(w[3] & 0xFFFF, 0x1234)
        sp = [l for l in t if l[""] == "speed"]
        self.assertAlmostEqual(int(sp[1]["bytes"]) / int(sp[1]["ms"]) / 1000, 148, delta=1); self.assertAlmostEqual(int(sp[2]["bytes"]) / int(sp[2]["ms"]) / 1000, 68, delta=1)
        self.assertTrue(abs(int(sp[3]["slot1_ms"]) - int(sp[1]["ms"])) < 5 and abs(int(sp[3]["slot2_ms"]) - int(sp[2]["ms"])) < 5, sp)
        self.assertEqual((t[-1][""], t[-1]["result"], t[-1]["pictures"], t[-1]["error"]), ("end", "0", "5", "00000000"))
        self.assertTrue([x for x in c.texts if "HOLD STILL - PICTURE 5 OF 5" in x] and "RAW TEST: DONE - 5 PICTURES SAVED" in c.texts, c.texts)
        self.assertEqual(c.on_card, c.files)                                          # everything really on the card, not only in the file system's memory
        c.go(12000); self.assertEqual((len(c.shots), c.texts[-1]), (5, ""))         # once is enough
        c.off(); c.clean(); c.gone()
        print("   messages:", " | ".join(x for x in c.texts if x))

    def test_next_mode_next_number(self):
        c = Cam().on(); self.done(c); c.log.clear()
        c.set_mode(0x4C, (4352, 2176)); self.done(c); c.clean(); self.pictures(c, 2, size=(4352, 2176))
        self.assertEqual(len(c.removed), 4)                                           # the speed test runs once
        c.log.clear(); c.set_mode(0x1F, (6208, 3392)); c.go(8000); self.assertEqual(len(c.shots), 10)     # seen already
        c.off(); c.gone()

    def test_settings(self):
        for cfg, kinds, tmp in (((1, 1), [2, 1], 0), ((2, 0), [], 4), ((0, 1), ALL, 0), ((2, 1), [], 0)):
            c = Cam(cfg).on(); self.done(c); c.clean()
            self.assertEqual(([k for k, m, p in c.shots], len(c.removed)), (kinds, tmp)); c.off(); c.gone()

    def test_other_lock(self):
        c = Cam(which=1).on(); self.done(c); c.clean(); self.pictures(c); c.off()

    def test_photo_mode_and_menu(self):
        for p in (2, 0, 9, 5):
            c = Cam(path=p).on(); c.go(8000); self.assertEqual((c.allocs, c.shots, c.made), (0, [], [])); c.off(); c.clean(); c.gone()

    def test_frame_rates_and_timing(self):
        for fps in (23.976, 25, 29.97, 59.94):
            for ph in (0.0, 0.4, 0.95):
                c = Cam((1, 1), fps=fps, phase=ph).on(); self.done(c); c.clean(); self.pictures(c, kinds=[2, 1]); c.off()


class Cards(Case):
    def test_one_card(self):
        for cards, letter, n in (((1,), "E", 1), ((2,), "A", 1)):
            c = Cam(cards=cards).on(); self.done(c); c.clean(); self.pictures(c, card=letter)
            self.assertEqual((len(c.removed), c.peak), (n, 1)); c.off(); c.gone()

    def test_no_card(self):
        c = Cam(cards=()).on(); self.done(c); c.go(500); self.assertIn("RAW TEST: NO MEMORY CARD", c.texts); self.assertEqual((c.allocs, c.shots), (0, [])); c.off(); c.clean(); c.gone()

    def test_nothing_is_overwritten(self):
        old = ["E:/RT0001K3.RAW", "E:/RT0002TB.TXT", "E:/RT0003S1.TMP", "E:/RT0004TA.TXT", "A:/RT0001S2.TMP"]
        c = Cam(files=old).on(); self.done(c); c.clean(); self.pictures(c, 5)
        self.assertEqual([c.files[n] for n in old], [("old", 1)] * 5)
        self.assertEqual(set(c.removed), {"E:/RT0006S1.TMP", "A:/RT0005S2.TMP"}); c.off()

    def test_no_number_left(self):
        c = Cam(files=[f"E:/RT{n:04d}TA.TXT" for n in range(1, 400)]).on(); self.done(c); c.clean()
        self.assertEqual((c.shots, c.made, c.tag("rt_end")[0] >> 24), ([], [], ERR["NAME"])); c.off()

    def test_errors(self):
        for fail, code, shots in ((("open", "TA.TXT"), "OPEN", 0), (("write", "TA.TXT"), "WRITE", 0), (("close", "TA.TXT"), "CLOSE", 0), (("direct", "K2.RAW"), "WRITE", 1), (("direct", "K4.RAW"), "WRITE", 3),
                                  (("open", "TB.TXT"), "OPEN", 0), (("write", "TB.TXT"), "WRITE", 0), (("close", "TB.TXT"), "CLOSE", 5)):
            c = Cam((0, 1), fail=fail).on(); self.done(c); c.clean()
            self.assertEqual((c.tag("rt_end")[0] >> 24, len(c.shots)), (ERR[code], shots), fail)
            self.assertTrue([x for x in c.texts if x.endswith(f"STOPPED, ERROR {ERR[code]}")], c.texts); c.off(); c.gone()

    def test_flush_error_is_only_noted(self):
        c = Cam((0, 1), fail=("flush", "TB.TXT")).on(); self.done(c); c.clean(); self.pictures(c); self.assertTrue(c.tag("rt_not_flushed")[0] == 0x80000088 and c.tag("rt_end")[0] >> 24 == 0); c.off(); c.gone()

    def test_battery_out_at_any_moment(self):
        """whatever the moment: the report on the card names every picture that was taken before it, and every picture it calls saved is there"""
        seen = set()
        for t in range(3000, 9000, 97):
            c = Cam((0, 1)).on(); c.go(t); b = c.on_card.get("E:/RT0001TB.TXT", b"").decode().splitlines(); n = sum(l.startswith("next") for l in b); k = [l for l in b if l.startswith("picture")]
            self.assertTrue(len(c.shots) <= n, (t, len(c.shots), b))
            for l in k: self.assertIn("E:/" + l.split("file=")[1], c.on_card)
            seen.add((n, len(k))); c.off()
        self.assertTrue({(1, 0), (3, 2), (5, 4), (5, 5)} <= seen, seen)

    def test_speed_errors(self):
        for fail, removed in ((("direct", "S1.TMP"), {"E:/RT0002S1.TMP", "A:/RT0001S2.TMP"}), (("direct", "S2.TMP"), {"E:/RT0002S1.TMP", "A:/RT0001S2.TMP"})):
            c = Cam((2, 0), fail=fail).on(); self.done(c); c.clean(); self.assertEqual((set(c.removed), c.peak), (removed, 1)); self.assertEqual(c.tag("rt_end")[0] >> 24, 0); c.off(); c.gone()


class Memory(Case):
    def test_small_slot(self):
        c = Cam(mem="24").on(); self.done(c); c.clean(); self.pictures(c, kinds=[2, 1, 4, 3])
        self.assertEqual(([k for k, m, p in c.shots], c.allocs), ([2, 1, 4, 3], 2)); c.off(); c.gone()

    def test_no_memory(self):
        c = Cam(mem="none").on(); self.done(c, 60000); c.clean(); self.assertEqual((c.shots, c.allocs, c.tag("rt_end")[0] >> 24), ([], 2, ERR["MEM"]))
        self.assertIn(b"end result=6", c.files["E:/RT0001TB.TXT"]); c.off(); c.gone()

    def test_odd_answers(self):
        for mem in ("odd address", "odd size", "odd unit", "two pieces", "no extent"):
            c = Cam(mem=mem).on(); self.done(c); c.clean(); self.assertEqual((c.shots, c.tag("rt_end")[0] >> 24), ([], ERR["MEM"]), mem); c.off(); c.gone()

    def test_no_buffer_no_list(self):
        c = Cam(buffer=False).on(); self.done(c); c.go(300); self.assertIn("RAW TEST: TOO LITTLE MEMORY", c.texts); self.assertEqual((c.allocs, c.made), (0, [])); c.off(); c.gone()
        c = Cam((1, 1), listing=False).on(); self.done(c); self.pictures(c, kinds=[2, 1]); self.assertIn(b"no list fffffffe", c.files["E:/RT0001TA.TXT"]); c.off()


class Core(Case):
    def test_not_taken(self):
        c = Cam(core="deaf").on(); self.done(c); c.clean(); self.assertEqual((c.tag("rt_end")[0] >> 24, c.reserved), (ERR["NOT_TAKEN"], None)); c.off(); c.gone()

    def test_late(self):
        for ph in (0, .2, .5, .8):
            c = Cam((1, 1), core="late", phase=ph).on(); self.done(c); c.clean(); self.pictures(c, kinds=[2, 1]); c.off()

    def test_never_finished(self):
        c = Cam(core="hangs").on(); self.done(c); c.go(300)
        self.assertEqual((c.tag("rt_end")[0] >> 24, len(c.shots)), (ERR["NOT_DONE"], 1))
        self.assertTrue(c.reserved and c.tag("rt_kept_reserved") == [0x84000000] and c.r8(c.lock + 0xA) == 1 and c.r8(REQ + 0x1A) == 0)
        self.assertEqual(c.texts[-1], "RAW TEST: STOP - TAKE THE BATTERY OUT")
        self.assertIn(b"picture kind=2 result=9", c.on_card["E:/RT0001TB.TXT"])
        c.set_mode(0x13); c.go(8000); self.assertEqual(len(c.shots), 1)
        self.assertIn(b"picture kind=2 result=9", c.files["E:/RT0001TB.TXT"])
        c.off(); c.gone(); self.assertTrue(c.reserved)
        c.on(); self.assertEqual((c.err(), bool(c.tag("rt_battery_first"))), (1, True)); c.go(5000); self.assertEqual(len(c.shots), 1); c.gone()

    def test_odd_note(self):
        for core in ("bad size", "bad address", "bad number"):
            c = Cam(core=core).on(); self.done(c); c.clean(); self.assertEqual((c.tag("rt_end")[0] >> 24, [n for n in c.files if "K" in n]), (ERR["SIZE"], []), core); c.off(); c.gone()

    def test_somebody_else(self):
        for a, v in ((LOCK + 0xA, 1), (LOCK + 0xA, 2), (LOCK + 8, 1), (LOCK + 9, 0xFF), (REQ + 0x14, 1), (REQ + 0x16, 1), (REQ + 0x17, 1), (REQ + 0x18, 1), (REQ + 0x1A, 1), (REQ + 0x1C, 1),
                     (0x0435617D, 0), (0x043560C1, 0), (0x04356180, 0), (0x043560C4, 0), (0x040E2828, None), (WHICH, 2)):
            c = Cam(core="deaf", busy=(a, v if v is not None else 0) if v is not None else None)
            if v is None: c.w32(a, 0); c.before = {p: bytes(c.buf[p]) for p in PAGES}
            c.on(); self.done(c); c.clean(); self.assertEqual((c.tag("rt_end")[0] >> 24, c.shots), (ERR["BUSY"], []), hex(a)); c.off(); c.gone()

    def test_somebody_else_for_a_moment(self):
        c = Cam((1, 1), busy=(LOCK + 0xA, 2)); c.before = {p: bytes(c.buf[p]) for p in PAGES}
        def free(): c.w8(LOCK + 0xA, 0); c.before = {p: bytes(c.buf[p]) for p in PAGES}
        c.at(4000, free); c.on(); self.done(c); c.clean(); self.pictures(c, kinds=[2, 1]); c.off()


class Stop(Case):
    def test_record_or_mode_or_off_any_time(self):
        rng = random.Random(5)
        for i in range(60):
            what = ("record", "mode", "photo", "off")[i % 4]
            c = Cam((0, i // 4 % 2), phase=rng.random()).on(); t = 3000 + rng.randrange(1, 9000 if not i // 4 % 2 else 2600)
            c.go(t)
            if what == "record": c.set_path(9)
            elif what == "mode": c.set_mode(0x13, (5472, 2828))
            elif what == "photo": c.set_path(2)
            else:
                c.off(); c.clean(); c.gone(); self.assertEqual(c.tag("rt_off_busy"), []); continue
            self.done(c); c.go(30); n = len(c.shots)
            if what != "mode": c.clean(); c.go(5000); self.assertEqual(len(c.shots), n)
            c.off(); c.clean(); c.gone()
            for f, v in c.files.items():
                if f.endswith("RAW"): self.assertEqual(v[0][1], int(f[-5]))

    def test_off_while_the_manager_waits(self):
        c = Cam(mem="none").on(); c.go(4000); self.assertEqual(c.allocs, 1); t = c.now; c.off(); c.clean(); c.gone()
        self.assertEqual((c.allocs, c.tag("rt_off_busy")), (1, [])); self.assertTrue(8000 < c.now - t < 10200, c.now - t)

    def test_on_off_on(self):
        c = Cam((1, 1)).on(); self.done(c); c.off(); c.gone(); c.log.clear(); c.on(); self.done(c); self.pictures(c, 1, kinds=[2, 1]); self.pictures(c, 2, kinds=[2, 1]); c.off(); c.gone(); c.clean()


class Refuse(Case):
    def test_other_bytes(self):
        for i, (n, a) in enumerate(CHECKED):
            c = Cam(bad=i).on(); self.assertEqual((c.err(), len(c.tag("rt_refused"))), (1, 1), n); c.go(6000); self.assertEqual((c.th, c.allocs, c.made), ([], 0, [])); c.off(); c.clean(); c.gone()
        for a in (0x03935380, 0x0393539F, 0x03ADFE20, 0x03ADFE3F):
            c = Cam(bad_core=a).on(); self.assertEqual((c.err(), len(c.tag("rt_other_core"))), (1, 1)); c.go(6000); self.assertEqual((c.th, c.allocs), ([], 0)); c.off(); c.clean(); c.gone()

    def test_no_map_no_hub_no_thread(self):
        for p in PAGES:
            c = Cam(pages=p).on(); self.assertEqual((c.err(), len(c.tag("rt_nomap"))), (1, 1)); c.clean(); c.gone()
        c = Cam(hub=False).on(); self.assertEqual((c.err(), len(c.tag("rt_nohub"))), (1, 1)); c.clean(); c.gone()
        c = Cam(threads=False).on(); self.assertEqual((c.err(), len(c.tag("rt_nothread"))), (1, 1)); c.clean(); c.gone()
        c = Cam((2, 0), threads="one").on(); self.done(c); c.clean(); self.assertEqual((len(c.removed), c.peak), (2, 1)); c.off(); c.gone()        # no second thread: single speeds only


class Random(Case):
    def test_random(self):
        seed = int(os.environ.get("SEED", "1"))
        for i in range(int(os.environ.get("RUNS", "40"))):
            rng = random.Random(seed * 1000 + i)
            c = Cam((rng.randrange(3), rng.randrange(2)), fps=rng.choice((23.976, 25, 29.97, 59.94, 100)), phase=rng.random(), held=rng, which=rng.randrange(2), core=rng.choice(("ok", "ok", "ok", "late", "bad size")),
                    mem=rng.choice(("ok", "ok", "ok", "24", "none")), cards=rng.choice(((1, 2), (1,), (2,))), rate=(rng.randrange(20, 200), rng.randrange(10, 90)), size=rng.choice(((6208, 3392), (4352, 2176), (5472, 2828), (2496, 1136)))).on()
            for _ in range(rng.randrange(4)):
                c.go(rng.randrange(5000)); x = rng.randrange(5)
                if x == 0: c.set_path(rng.choice((2, 8, 9, 0)))
                elif x == 1: c.set_mode(rng.choice((0x1F, 0x13, 0x4C, 0x46)))
                elif x == 2: c.off(); c.clean(); c.on()
            c.go(rng.randrange(3000)); c.off(); c.clean(); c.gone(); self.assertEqual(c.tag("rt_off_busy"), [], (seed, i))
            for f, v in c.files.items():
                if f.endswith("RAW"): self.assertEqual(v[0][1], int(f[-5]), (seed, i))
                self.assertFalse(f.endswith("TMP"), f)


if __name__ == "__main__":
    names = {"normal": Normal, "cards": Cards, "memory": Memory, "core": Core, "stop": Stop, "refuse": Refuse, "random": Random}
    parts = [a for a in sys.argv[1:] if a in names] or list(names)
    s = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(names[p]) for p in parts)
    sys.exit(not unittest.TextTestRunner(verbosity=1).run(s).wasSuccessful())
