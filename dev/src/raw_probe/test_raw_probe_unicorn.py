#!/usr/bin/env python3
"""Runs the finished RawProbe.mod (ARM code, as packed) against a simulated camera.

Real: the mod, its addresses as the loader relocates them, the first bytes of Sony's functions (libObj.so and viewUnified2.so of
firmware 4.04), the overlay hub. Simulated: av-cam's variables, the ring of two pictures that the hardware overwrites all the
time, the memory card behind Sony's file functions, the screen, the clock. Every /dev/mem page is mapped read-only and only the
pages named in the source may be mapped, so any store into the camera's memory and any other read stops the test.
FW_LIB = folder with libObj.so and viewUnified2.so from firmware 4.04.
"""
import random, os, pathlib, re, struct, sys, unittest

import numpy as np
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_READ, UC_MODE_THUMB, UC_PROT_ALL, UC_PROT_READ, Uc
from unicorn import arm_const as A

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools/rawvideo"))
import rawvideo

MOD, LIB = pathlib.Path(os.environ.get("MOD_PATH", HERE / "build/RawProbe.mod")), pathlib.Path(os.environ["FW_LIB"])
OBJ, VU = 0x09000000, 0x18000000
REF = {"libObj.so": 0x062C0000, "viewUnified2.so": 0x1436C000}
LIVE = {"libObj.so": OBJ, "viewUnified2.so": VU}
CODE, HEAP, STACKS, HALT, MAPS = 0x50000000, 0x51000000, 0x52000000, 0x5F000000, 0x60000000
R = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(13)]
SP, LR, PC = A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC
OBJ_BYTES, VU_BYTES = (LIB / "libObj.so").read_bytes(), (LIB / "viewUnified2.so").read_bytes()
GE, CANVAS, REC, PAINT_N, EV_MGR = HEAP + 0x100, HEAP + 0x800, HEAP + 0x2000, 0x12F3430, 0x075E88B8 - 0x062C0000
HEAD, H0, HALF = 1024, 0xFE413E80, 0x2F000
FN = dict(new=0x100A54, ev=0x8629DC, push=0x863F88, thread=0x10430C, detach=0x101D7C, ge=0x5E1078, canvas=0x60DFB0, scissor=0x611FB4, begin=0x6120E8,
          end=0x61211E, rect=0x812344, open=0x1058FC, read=0x1039EC, write=0x10325C, close=0x103F58, letter=0x101DF8)
CHECKED = [OBJ + 0x5E1426, OBJ + 0x60DCA8 + 0x7000, OBJ + 0x60DCC0 + 0x7000, VU + 0x2EDDB2] + [OBJ + FN[k] for k in ("open", "read", "write", "close", "letter")]
PAGES = {0x4339: "path", 0x40E1: "mode", 0x4326: "cap", 0x45CA: "size", 0x45CB: "addr", 0x468E: "swap", 0x4703: "store", 0x4751: "hand"}


def parse_mod(raw):
    magic, ver, flags, name, csz, _, bss, on, off, nh = struct.unpack_from("<III32sIIIIII", raw)
    assert magic == 0x444F4D53 and ver == 2 and nh == 0, "the probe must not have hooks"
    pos = 68
    code = bytearray(raw[pos:pos + csz]); pos += csz
    m, nlib, nrel = struct.unpack_from("<IHH", raw, pos); pos += 8
    assert m == 0x31434C52
    libs = []
    for _ in range(nlib):
        lo, = struct.unpack_from("<I", raw, pos)
        n = raw[pos + 8:pos + 32].split(b"\0")[0].decode(); pos += 32
        assert lo == REF[n]; libs.append(LIVE[n] - lo)
    for _ in range(nrel):
        e, = struct.unpack_from("<I", raw, pos); pos += 4
        o = e & 0xFFFFFF
        struct.pack_into("<I", code, o, (struct.unpack_from("<I", code, o)[0] + libs[e >> 24]) & 0xFFFFFFFF)
    return dict(name=name.split(b"\0")[0].decode(), code=bytes(code), bss=bss, on=on, off=off, tail=raw[pos:])


def fields():
    body = re.search(r"struct rp_state \{(.*?)\n\};", (HERE / "raw_probe.c").read_text(), re.S).group(1)
    out, off = {}, 0
    for typ, names in re.findall(r"^\s*(uint8_t|uint32_t|char)\s+([^;]+);", body, re.M):
        for n in names.split(","):
            name, *dims = re.split(r"[\[\]]+", n.strip().rstrip("]"))
            size = {"uint8_t": 1, "char": 1, "uint32_t": 4}[typ]
            off = (off + size - 1) // size * size
            out[name] = off
            for d in dims: size *= {"P_N": 8, "MAX_TAKES": 8}.get(d) or int(d)
            off += size
    return out


F, M = fields(), parse_mod(MOD.read_bytes())
assert M["name"] == "RAW Probe" and M["bss"] == 512 and b"SMNU" in M["tail"]


class Cam:
    def __init__(self, cfg=(1, 0), fps=24, path=8, mode=0x9B, speed=40000, card=True, free=60000, files=(), room=1 << 30, half=HALF, h0=H0, still=False,
                 fail=None, bad=None, slot="a", geo=None, geo2=None, counters="sony", phase=0.0, busy=None, pause=None):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((CODE, 0x100000), (HEAP, 0x400000), (STACKS, 0x100000), (HALT, 0x1000)): u.mem_map(base, size)
        for base, b in ((OBJ, OBJ_BYTES), (VU, VU_BYTES)):
            u.mem_map(base, (len(b) + 0x200000) & ~0xFFFFF); u.mem_write(base, b)
        self.base = CODE + 0x100
        u.mem_write(self.base, M["code"])
        self.st = self.base + ((len(M["code"]) + 3) & ~3)
        for i, v in enumerate(cfg): u.mem_write(self.st + i, bytes([v]))
        self.now, self.speed, self.period, self.still = 1000, speed, 1000 / fps, still
        self.path, self.mode, self.rec_flag, self.half, self.h0 = path, mode, path == 9, half, h0
        self.phys = {p: bytearray(0x1000) for p in PAGES}                    # av-cam's pages
        self.maps, self.next_map, self.fds, self.nfd = {}, MAPS, {}, 10
        self.log, self.brk, self.th = [], HEAP + 0x10000, {}
        self.files, self.room, self.letter, self.fail, self.handles, self.fops = dict(files), room, card, fail, {}, []
        self.slot, self.free = slot, free
        self.seen, self.draws, self.rects, self.scene, self.last_draw, self.writes_rec = [], 0, 0, 0, 0, 0
        self.events, self.frame_no, self.t0, self.rows, self.swapped = [], 0, 1000.0 - phase * 1000 / fps, 0, False
        self.geo, self.geo2, self.counters, self.busy, self.pause = geo, geo2, counters, busy, pause
        self.pics = {}
        self.vars()
        if bad is not None:
            a = CHECKED[bad]; b0, = u.mem_read(a + 1, 1); u.mem_write(a + 1, bytes([b0 ^ 1]))
        u.mem_write(REC, b"RAW Probe\0"); u.mem_write(REC + 0x8C, bytes([2, 1, 0])); u.mem_write(REC + 0x94, struct.pack("<I", len(M["code"]))); u.mem_write(REC + 0x9C, struct.pack("<I", self.base))
        u.mem_write(OBJ + EV_MGR, struct.pack("<I", 0x1234))
        self.stubs()
        u.hook_add(UC_HOOK_INTR, self.svc)
        u.hook_add(UC_HOOK_MEM_INVALID, self.bad)

    # ---- the camera around the mod
    def vars(self):
        def w(p, o, v): struct.pack_into("<I", self.phys[p], o, v); self.sync(p, o)
        w(0x4339, 0xE28, self.path); w(0x40E1, 0x498, self.mode); w(0x45CA, 0xC00, self.half)
        w(0x45CB, 0x0D8, self.h0); w(0x45CB, 0x318, self.h0 + self.half if self.h0 else 0)
        w(0x4326, 0xD1C, 0x1800000); w(0x4703, 0x2B8, 0x0E000000)
        self.w, self.h = self.geo or ((352, 240) if self.path == 2 else (384, 208))
        w(0x45CA, 0x960, self.h << 16 | self.w); w(0x45CA, 0xF14, (self.h << 16 | self.w) if self.geo2 is None else self.geo2)

    def sync(self, p, o):
        for a, (pa, n) in self.maps.items():
            if pa and pa >> 12 == p: self.u.mem_write(a + (o & ~3), bytes(self.phys[p][o & ~3:(o & ~3) + 4]))

    def picture(self, n):
        k = (n, self.w, self.h)
        if k not in self.pics: self.pics[k] = ((np.arange(self.w * self.h, dtype=np.int64) * 7 + n * 977) & 0x3FFF).astype("<u2").tobytes()
        return self.pics[k]

    def ring_write(self, half, at, data):
        for a, (pa, n) in self.maps.items():
            if pa and pa >= 0xFE000000: self.u.mem_write(a + (self.h0 + half * self.half - pa) + at, data)

    def ring_fill(self):
        """What the ring holds at this moment, for a map that is made now."""
        p, line = self.frame_no, self.w * 2
        if self.w * self.h * 2 > self.half: return
        self.ring_write(~p & 1, 0, self.picture(p - 1))
        self.ring_write(p & 1, 0, self.picture(p)[:self.rows * line] + self.picture(p - 2)[self.rows * line:])

    def hardware(self):
        """The small picture is written line by line during 90 % of each frame; Sony's counters change somewhere in between."""
        if self.still or self.path not in (2, 8, 9): return
        n = int((self.now - self.t0) / self.period)
        if n != self.frame_no:
            if self.rows < self.h: self.lines(self.h)
            self.frame_no, self.rows, self.swapped = n, 0, False
        x = (self.now - self.t0) / self.period - n
        self.lines(min(self.h, int(x / 0.9 * self.h)))
        if x > 0.67 and not self.swapped:
            self.swapped = True
            nxt = (n + 1) & 1
            if self.counters == "other way": nxt ^= 1
            if self.counters != "dead":
                self.phys[0x468E][0x3AF], self.phys[0x468E][0x3B0] = nxt ^ 1, nxt
                struct.pack_into("<I", self.phys[0x45CA], 0xE4C, self.h0 + nxt * self.half)
                self.sync(0x468E, 0x3AC); self.sync(0x468E, 0x3B0); self.sync(0x45CA, 0xE4C)

    def held_up(self, *a):
        """Linux takes the processor away right before the first pixel of a half is read, and the hardware goes on."""
        if self.pause.random() < 0.5:
            for _ in range(self.pause.choice((2, 5, 9, 14, 20, 30, 45))): self.tick()

    def lines(self, to):
        line = self.w * 2
        if to > self.rows and self.w * self.h * 2 <= self.half: self.ring_write(self.frame_no & 1, self.rows * line, self.picture(self.frame_no)[self.rows * line:to * line])
        self.rows = max(self.rows, to)

    def tick(self):
        self.now += 1
        self.hardware()
        for t, f in [e for e in self.events if e[0] <= self.now]: self.events.remove((t, f)); f()

    def at(self, ms, f): self.events.append((self.now + ms, f))

    def set_path(self, p): self.path, self.rec_flag = p, p == 9; self.vars()

    # ---- threads: the worker, and Sony's UI thread between its steps
    def word(self, a): return struct.unpack("<I", self.u.mem_read(a, 4))[0]
    def get(self, n): return self.word(self.st + F[n])
    def text(self): return bytes(self.u.mem_read(self.st + F["text"], 44)).split(b"\0")[0].decode()

    def call(self, addr, *args, limit=1 << 24):
        """A call on the UI thread, to its end. Its naps let the worker run."""
        u, saved = self.u, self.u.context_save()
        for i, v in enumerate(args): u.reg_write(R[i], v)
        for i in range(4, 12): u.reg_write(R[i], 0x700 + i)
        u.reg_write(R[4], REC)
        u.reg_write(SP, STACKS + 0xF0000); u.reg_write(LR, HALT | 1)
        pc, r4 = addr | 1, REC
        while True:
            self.nap = None
            u.emu_start(pc, HALT, count=limit)
            pc = u.reg_read(PC) & ~1
            if pc == HALT: break
            assert self.nap is not None, f"a call does not come to an end, pc {pc:#x}"
            ctx = u.context_save(); self.go(self.nap, ui=False); u.context_restore(ctx); pc |= 1
        assert u.reg_read(SP) == STACKS + 0xF0000 and u.reg_read(R[4]) == r4 and [u.reg_read(R[i]) for i in range(5, 12)] == [0x700 + i for i in range(5, 12)]
        r = u.reg_read(R[0]); u.context_restore(saved)
        return r

    def step(self):
        """The worker for one simulated millisecond (speed = instructions per ms), or its nap."""
        t = self.th
        if not t or t["done"]: return
        if t["wake"] > self.now: return
        if self.busy and self.busy.random() < 0.12: t["wake"] = self.now + self.busy.choice((3, 6, 9, 14, 20, 28, 40)); return    # Linux runs something else
        u = self.u
        u.context_restore(t["ctx"]) if t["ctx"] else self.start(t)
        self.nap = None
        u.emu_start(t["pc"] | 1, HALT, count=self.speed)
        t["pc"] = u.reg_read(PC) & ~1
        if t["pc"] == HALT:
            assert u.reg_read(SP) == STACKS + 0x80000; t["done"] = True; return
        t["ctx"], t["wake"] = u.context_save(), self.now + (self.nap or 1)

    def start(self, t):
        self.u.reg_write(SP, STACKS + 0x80000); self.u.reg_write(LR, HALT | 1); self.u.reg_write(R[0], 0)

    def go(self, ms, ui=True):
        for _ in range(int(ms)):
            self.tick(); self.step()
            n, = self.u.mem_read(OBJ + PAINT_N, 1)
            if ui and (n or self.now - self.last_draw >= 500): self.draw(n)

    def draw(self, n):
        self.last_draw = self.now
        if n: self.u.mem_write(OBJ + PAINT_N, bytes([n - 1]))
        cb = self.word(GE + 0x22C)
        if not cb: return
        self.rects = 0
        self.call(cb & ~1)
        assert self.scene == 0
        s = self.text() if self.rects else ""
        if not self.seen or self.seen[-1] != s: self.seen.append(s)

    def on(self): self.call(self.base + (M["on"] & ~1), 1); return self
    def off(self): self.call(self.base + (M["off"] & ~1), 0)
    def err(self): return self.u.mem_read(REC + 0x8E, 1)[0]
    def hub_empty(self):
        cb = self.word(GE + 0x22C)
        if not cb: return True
        lab = self.word((cb & ~0xFFF) + 0x20 + 0) if False else None
        page = cb & ~0xFFF
        slots = [self.word(page + 8 + 4 * i) for i in range(8)]
        inner = slots[7] & ~0xFFF
        return not inner or self.word(inner + 8 + 4 * 3) == 0

    def bad(self, u, access, addr, size, value, ud): raise AssertionError(f"forbidden memory access at {addr:#x}, pc {u.reg_read(PC):#x} (mod +{u.reg_read(PC) - self.base:#x})")

    # ---- Linux
    def svc(self, u, intno, ud):
        nr, a = u.reg_read(R[7]), [u.reg_read(x) for x in R[:6]]
        v = 0
        if nr == 263: u.mem_write(a[1], struct.pack("<II", self.now // 1000, self.now % 1000 * 1000000))
        elif nr == 162:
            s, ns = struct.unpack("<II", u.mem_read(a[0], 8)); self.nap = max(1, s * 1000 + ns // 1000000); u.reg_write(R[0], 0); u.emu_stop(); return
        elif nr == 5:
            name = bytes(u.mem_read(a[0], 40)).split(b"\0")[0]
            assert (name, a[1]) in ((b"/dev/mem", 0x80000), (b"/dev/mem", 0x101000), (b"/proc/meminfo", 0x80000), (b"/tmp_bt/mods/raw_probe.log", 0x441)), (name, hex(a[1]))
            self.nfd += 1; self.fds[self.nfd] = name; v = self.nfd
        elif nr == 3:
            assert self.fds[a[0]] == b"/proc/meminfo"
            b = (b"MemTotal:         112512 kB\nMemFree:            1260 kB\nBuffers:            1852 kB\nCached:            51612 kB\nActive(file):      26632 kB\nInactive(file):%9d kB\nDirty: 0 kB\n" % (self.free - 1260))[:a[2]]
            u.mem_write(a[1], b); v = len(b)
        elif nr == 4:
            assert self.fds[a[0]].endswith(b".log"); self.log.append(bytes(u.mem_read(a[1], a[2])).decode().strip()); v = a[2]
        elif nr == 6: del self.fds[a[0]]
        elif nr == 192:
            n = (a[1] + 0xFFF) & ~0xFFF
            v = self.next_map; self.next_map += n + 0x1000
            if a[4] in self.fds:
                assert self.fds[a[4]] == b"/dev/mem" and (a[2], a[3]) == (1, 1), "only read-only maps of the camera's memory"
                p = a[5]
                assert (p in PAGES and a[1] == 0x1000) or (p << 12 == self.h0 & ~0xFFF and (p << 12) + a[1] <= 0xFE600000), hex(p)
                u.mem_map(v, n, UC_PROT_READ)
                self.maps[v] = (p << 12, n)
                if p in PAGES: u.mem_write(v, bytes(self.phys[p]))
                else:
                    self.ring = v
                    self.ring_fill()
                    for half in (0, 1) if self.pause else ():
                        at = v + self.h0 + half * self.half - (p << 12); u.hook_add(UC_HOOK_MEM_READ, self.held_up, begin=at, end=at + 3)
                    u.hook_add(UC_HOOK_MEM_READ, self.ring_read, begin=v, end=v + n - 1)
            else:
                assert a[3] == 0x22; u.mem_map(v, n, UC_PROT_ALL); self.maps[v] = (0, n)
        elif nr == 91:
            pa, n = self.maps.pop(a[0]); assert n == (a[1] + 0xFFF) & ~0xFFF; u.mem_unmap(a[0], n)
        elif nr not in (0x0F0002, 144): raise AssertionError(f"unexpected system call {nr}")
        u.reg_write(R[0], v & 0xFFFFFFFF)

    def ring_read(self, u, access, addr, size, value, ud): assert size in (4, 8, 16, 32) and addr % 4 == 0, "the on-chip memory is read in whole words"

    # ---- Sony's functions
    def stubs(self):
        fn = {OBJ + FN[k]: getattr(self, "f_" + k) for k in FN}
        fn[VU + 0x2EDDB2] = lambda r: self.rec_flag
        self.fn = fn
        for a in fn: self.u.hook_add(UC_HOOK_CODE, self.code, begin=a, end=a)

    def code(self, u, addr, size, ud):
        v = self.fn[addr]([u.reg_read(x) for x in R[:4]])
        u.reg_write(R[0], (v or 0) & 0xFFFFFFFF); u.reg_write(PC, u.reg_read(LR))

    def f_new(self, r): self.brk += 32; return self.brk - 32
    def f_ev(self, r): assert r[1] == 0x150701A0
    def f_push(self, r): assert r[0] == 0x1234
    def f_thread(self, r): self.th = dict(pc=r[2] & ~1, ctx=None, wake=self.now + 2, done=False); return 0
    def f_detach(self, r): return 0
    def f_ge(self, r): return GE
    def f_canvas(self, r): return CANVAS
    def f_scissor(self, r): return 0
    def f_begin(self, r): self.scene += 1
    def f_end(self, r): self.scene -= 1
    def f_rect(self, r):
        x, y, w, h = struct.unpack("<4h", self.u.mem_read(r[2], 8)); self.rects += 1
        assert self.scene == 1 and 0 <= x and x + w <= 640 and 0 <= y and y + h <= 480 and w > 0 and h > 0

    def f_letter(self, r):
        dev = bytes(self.u.mem_read(r[0], 12)).split(b"\0")[0]
        assert dev in (b"/dev/mmca", b"/dev/mmcb")
        return ord("A" if dev[-1:] == b"a" else "E") if self.letter and dev[-1:].decode() == self.slot else 0

    def f_open(self, r):
        name = bytes(self.u.mem_read(r[0], 32)).split(b"\0")[0].decode()
        assert re.fullmatch(r"[A-Z]:/RAWP\d{4}\.RPB", name), name
        self.fops.append(("open", name, r[2]))
        if r[2] == 1:
            if name not in self.files: return 0x80000002
        else:
            assert r[2] == 7 and name not in self.files, "an existing file is opened for writing"
            if self.fail == "open": return 0x80000030
            self.files[name] = b""
        h = 0x40 + len(self.fops); self.handles[h] = [name, 0, r[2]]
        self.u.mem_write(r[1], struct.pack("<I", h)); return 0

    def f_write(self, r):
        h = self.handles[r[0]]; assert h[2] == 7
        assert self.path != 9, "the card is written while Sony records a movie"
        n = min(r[2], self.room - sum(map(len, self.files.values())))
        if self.fail == "write" and len(self.files[h[0]]) > 400000: return -5
        self.files[h[0]] += bytes(self.u.mem_read(r[1], n)); return n

    def f_read(self, r):
        h = self.handles[r[0]]; assert h[2] == 1
        b = self.files[h[0]][h[1]:h[1] + r[2]]; h[1] += len(b)
        if self.fail == "check" and h[1] > 300000: b = b[:-1] + bytes([b[-1] ^ 4])
        self.u.mem_write(r[1], b); return len(b)

    def f_close(self, r): del self.handles[r[0]]; return 0x80000005 if self.fail == "close" and self.fops[-1][2] == 7 else 0


class Probe(unittest.TestCase):
    def saved(self, c, name="A:/RAWP0001.RPB"):
        p = pathlib.Path(self.tmp) / "x.rpb"; p.write_bytes(c.files[name]); r = rawvideo.read_rpb(str(p)); p.unlink()
        return r

    @classmethod
    def setUpClass(cls):
        import tempfile; cls.tmp = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls): os.rmdir(cls.tmp)

    def done(self, c):
        """Nothing is left behind after OFF."""
        c.off()
        self.assertTrue(c.th["done"]); self.assertEqual(c.handles, {}); self.assertEqual(c.fds, {}); self.assertTrue(c.hub_empty())
        self.assertEqual([hex(p) for p, _ in c.maps.values() if p], []); self.assertLessEqual(len(c.maps), 2)      # the two hub pages stay
        self.assertEqual(c.err(), 0)

    def frames_right(self, c, r, n, size=(384, 208)):
        self.assertEqual((len(r["frames"]), r["width"], r["height"], r["bytes"]), (n, *size, size[0] * size[1] * 2))
        first = next(k[0] for k, p in c.pics.items() if p == r["frames"][0][1])
        for i, (h, b) in enumerate(r["frames"]):
            self.assertTrue(h["whole"]); self.assertEqual(h["no"], i); self.assertEqual(b, c.pics[(first + i, *size)], f"frame {i} is not picture {first + i}")
            self.assertEqual(h["addr"], H0 + HALF * h["half"])

    def test_clip_in_every_length(self):
        for i, n in enumerate((12, 24, 48)):
            c = Cam(cfg=(i, 0)).on()
            c.go(2900); self.assertEqual(c.files, {})                                        # the picture has to stand for 3 s first
            c.go(6000)
            self.frames_right(c, self.saved(c), n)
            self.assertIn(f"RAW PROBE: SAVED RAWP0001.RPB - {n} FRAMES", c.seen)
            c.go(12000); self.assertEqual(c.seen[-1], ""); self.assertEqual(len(c.files), 1)  # the box goes away, no second clip in the same mode
            self.done(c)

    def test_frame_rates(self):
        for fps, path, size in ((24, 8, (384, 208)), (30, 8, (384, 208)), (60, 8, (384, 208)), (120, 8, (384, 208)), (60, 2, (352, 240))):
            c = Cam(cfg=(1, 0), fps=fps, path=path).on(); c.go(7000)
            self.frames_right(c, self.saved(c), 24, size); self.done(c)

    def test_does_not_need_sonys_counters(self):
        for counters in ("other way", "dead"):
            for phase in (0.0, 0.3, 0.62, 0.7, 0.95):
                c = Cam(cfg=(0, 0), fps=60, counters=counters, phase=phase).on(); c.go(6000); self.frames_right(c, self.saved(c), 12); self.done(c)

    def test_a_busy_linux_never_gives_a_torn_frame(self):
        """The thread is held up for 3 to 40 ms at any moment, also between looking at the ring and copying."""
        whole = torn = 0
        for fps in (30, 60, 120):
            for seed in range(8):
                c = Cam(cfg=(0, 0), fps=fps, speed=(20000, 9000)[seed % 2], phase=seed / 8, busy=random.Random(seed)).on(); c.go(9000)
                pics = set(c.pics.values())
                for h, b in self.saved(c)["frames"]:
                    if h["whole"]: self.assertIn(b, pics, (fps, seed, h)); whole += 1
                    else: torn += 1
                self.done(c)
        self.assertGreater(whole, 100); self.assertGreater(torn, 5)

    def test_held_up_right_before_the_copy(self):
        whole = torn = 0
        for fps in (24, 60, 120):
            for seed in range(8):
                c = Cam(cfg=(0, 0), fps=fps, phase=seed / 8, pause=random.Random(seed)).on(); c.go(9000)
                pics = set(c.pics.values())
                for h, b in self.saved(c)["frames"]:
                    if h["whole"]: self.assertIn(b, pics, (fps, seed, h)); whole += 1
                    else: torn += 1
                self.done(c)
        self.assertGreater(whole, 100); self.assertGreater(torn, 20)

    def test_a_whole_frame_is_never_torn(self):
        """Slow memory, all kinds of timing: what is marked as whole is exactly one picture."""
        whole = torn = 0
        for fps in (60, 120):
            for speed in (900, 1200, 1500, 1800, 2200, 2700, 3300):
                for phase in (0.1, 0.55):
                    c = Cam(cfg=(0, 0), fps=fps, speed=speed, phase=phase).on()
                    while not c.th["done"] and not c.get("takes"): c.go(20)
                    c.go(700); c.speed = 60000; c.go(3000)
                    pics = set(c.pics.values())
                    for h, b in self.saved(c)["frames"]:
                        if h["whole"]: self.assertIn(b, pics, (fps, speed, phase, h)); whole += 1
                        else: torn += 1
                    self.done(c)
        self.assertGreater(whole, 60); self.assertGreater(torn, 60)

    def test_slow_memory_marks_spoiled_frames(self):
        c = Cam(cfg=(0, 0), fps=60, speed=1000).on(); c.go(60000)
        r = self.saved(c)
        self.assertTrue(r["frames"]); self.assertFalse(any(h["whole"] for h, _ in r["frames"]))
        c = Cam(cfg=(0, 0), fps=60, speed=2600).on(); c.go(60000); self.frames_right(c, self.saved(c), 12); self.done(c)

    def test_second_card_slot(self):
        c = Cam(cfg=(0, 0), slot="b").on(); c.go(7000); self.assertEqual(list(c.files), ["E:/RAWP0001.RPB"]); self.done(c)

    def test_never_touches_old_files(self):
        old = {"A:/RAWP0001.RPB": b"mine", "A:/RAWP0002.RPB": b"mine too"}
        c = Cam(cfg=(0, 0), files=old).on(); c.go(7000)
        self.assertEqual({k: v for k, v in c.files.items() if k in old}, old); self.frames_right(c, self.saved(c, "A:/RAWP0003.RPB"), 12); self.done(c)

    def test_card_trouble(self):
        for kw, text, left in ((dict(card=False), "NO MEMORY CARD", 0), (dict(fail="open"), "CARD REFUSED - ERROR 3", 0), (dict(fail="write"), "CARD REFUSED - ERROR 4", 1),
                               (dict(room=500000), "CARD REFUSED - ERROR 4", 1), (dict(fail="close"), "CARD REFUSED - ERROR 5", 1), (dict(fail="check"), "CARD REFUSED - ERROR 6", 1)):
            c = Cam(cfg=(0, 0), **kw).on(); c.go(8000)
            self.assertIn("RAW PROBE: " + text, c.seen, kw); self.assertEqual(len(c.files), left, kw); self.done(c)

    def test_recording_is_left_alone(self):
        c = Cam(cfg=(0, 0), path=9).on(); c.go(9000); self.assertEqual((c.files, c.get("takes")), ({}, 0)); self.done(c)

    def test_recording_is_saved_afterwards(self):
        c = Cam(cfg=(0, 1), path=9).on(); c.go(6000)
        self.assertEqual((c.files, c.get("takes")), ({}, 1)); self.assertIn("RAW PROBE: TAKING WHILE RECORDING", c.seen)
        c.go(4000); self.assertEqual(c.files, {}); c.set_path(8); c.go(2500); self.assertEqual(c.files, {}); c.go(2500)
        r = self.saved(c); self.frames_right(c, r, 12); self.assertTrue(all(h["rec"] for h, _ in r["frames"])); self.done(c)

    def test_recording_starts_while_saving(self):
        c = Cam(cfg=(2, 0), speed=60000).on()
        while not c.files: c.go(1)
        c.go(4); c.set_path(9); c.go(200); n = len(c.files["A:/RAWP0001.RPB"]); self.assertEqual(c.handles, {}); c.go(3000)
        r = self.saved(c); self.assertEqual(n, len(c.files["A:/RAWP0001.RPB"])); self.assertTrue(0 < len(r["frames"]) < 48); self.frames_right(c, r, len(r["frames"])); self.done(c)

    def test_no_picture(self):
        for kw in (dict(h0=0), dict(h0=0x10000000), dict(h0=0xFE5E0000), dict(half=0x20000), dict(h0=0xFE413E84), dict(still=True),
                   dict(geo=(0, 0)), dict(geo=(380, 208)), dict(geo=(1040, 90)), dict(geo=(384, 300)), dict(geo2=0x00D00170)):
            c = Cam(cfg=(0, 0), **kw).on(); c.go(6000)
            self.assertIn("RAW PROBE: NO RAW PICTURE IN THIS MODE", c.seen, kw); self.assertEqual(c.files, {}); self.done(c)

    def test_menu_and_modes(self):
        c = Cam(cfg=(0, 0), path=5).on(); c.go(8000); self.assertEqual(c.files, {})                  # a menu is open: no live picture
        c.set_path(8); c.go(5000); self.assertEqual(len(c.files), 1)
        c.set_path(5); c.go(500); c.set_path(8); c.go(5000); self.assertEqual(len(c.files), 1)       # the same mode again: no
        c.mode = 0xA2; c.vars(); c.go(2500); self.assertEqual(len(c.files), 1); c.go(2500); self.assertEqual(len(c.files), 2)
        for m in range(12): c.mode = 0x40 + m; c.vars(); c.go(4500)
        self.assertEqual(len(c.files), 8); self.done(c)

    def test_little_memory(self):
        for free, n in ((60000, 48), (8192 + 7000, 24), (8192 + 3000, 12), (8192 + 1100, 6), (8192 + 500, 0), (1260, 0)):
            c = Cam(cfg=(2, 0), free=free).on(); c.go(9000)
            if n: self.frames_right(c, self.saved(c), n)
            else: self.assertIn("RAW PROBE: TOO LITTLE MEMORY", c.seen); self.assertEqual(c.files, {})
            self.done(c)

    def test_off_at_any_moment(self):
        for ms in (1, 700, 2999, 3010, 3100, 3400, 4005, 4010, 4030, 4060, 4100, 5000):
            c = Cam(cfg=(1, 0)).on(); c.go(ms); self.done(c)
            for f in c.files: self.saved(c, f)                                                          # whatever was written can be read
            c.on(); c.go(6000); self.assertTrue(c.files); self.done(c)

    def test_other_firmware_is_refused(self):
        for i in range(len(CHECKED)):
            c = Cam(bad=i).on(); c.go(4000)
            self.assertEqual((c.err(), c.files, c.th, c.get("magic")), (1, {}, {}, 0), hex(CHECKED[i])); self.assertEqual([p for p, _ in c.maps.values() if p], [])
            self.assertTrue(any(l.startswith("rp_refused") for l in c.log)); c.off()


if __name__ == "__main__":
    unittest.main(verbosity=1)
