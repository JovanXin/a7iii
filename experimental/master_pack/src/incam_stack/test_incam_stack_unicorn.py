#!/usr/bin/env python3
"""Runs the finished MultiShot.mod (ARM code, as packed) together with Sony's own code from firmware 4.04.

Real: the mod; the loader (components/core.bin: writes the hooks, calls ON and OFF, puts Sony's bytes back, makes the text of the
MODS page); Sony's two functions that fill in the commands for the image processor (libObj +0xace064 capture mode, +0xabc694 ISO
and noise reduction level), entered through the hooks. Simulated: Sony's store of camera settings, the message objects, the
order in which Sony sends the two commands, the image processor (takes 1, 4 or 12 photos, as its settings say), the UI and
the user. Every thread can be stopped after any instruction of the mod, so that the others get in between ("grain").
FW_LIB = folder with libObj.so and viewUnified2.so from firmware 4.04.
"""
import collections
import hashlib
import heapq
import os
import pathlib
import random
import re
import struct
import sys

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_READ, UC_MODE_THUMB, Uc
from unicorn import arm_const as A

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent
MOD = pathlib.Path(os.environ.get("MOD_PATH", HERE / "build/MultiShot.mod"))
LIB = pathlib.Path(os.environ["FW_LIB"])
sys.path.insert(0, str(SRC / "mod_common"))
import core_sim as CS                                     # the places in core.bin (CORE_BIN), for the author's loader and for src/loader_big
OBJ, VU = 0x09000000, 0x18000000                         # where the libraries sit here
REF = {"libObj.so": 0x062C0000, "viewUnified2.so": 0x1436C000}
LIVE = {"libObj.so": OBJ, "viewUnified2.so": VU}
CODE, HEAP, STACKS, PAGES, LOADER, RECORD, HALT = 0x50000000, 0x51000000, 0x52000000, 0x53000000, 0x54000000, 0x54100000 + CS.REC0, 0x5F000000
R = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(13)]
SP, LR, PC, TP = A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC, A.UC_ARM_REG_C13_C0_3
OBJ_BYTES = (LIB / "libObj.so").read_bytes()
ENABLE, TOGGLE, STATE = CS.ENABLE, CS.TOGGLE, CS.STATE     # core.bin: enable_loaded(), toggle(), state_text()

CAP_FN, ISO_FN = 0xACE064, 0xABC694
STATUS, PAINT_N = 0xA85DD4, 0x12F3430
MENU, PLAY, MOVIE, ZOOMED = 1 << 1, 1 << 29, 1 << 11, 1 << 28
GE, CANVAS, STORE, CAMOBJ, UI_CAM, UI_REC, UI_LIST, UI_ALL = (HEAP + 0x1000 * i for i in range(1, 9))
ISO_SET, ISO_ACT, EXP, DRIVE, FORMAT, HDR, INTERVAL, WB_STBY, FLASH = 0x9700, 0x9703, 0x95CA, 0x9541, 0x9583, 0x95D0, 0x9A90, 0x977C, 0x9571
PROFILE, EFFECT = 0x9A6D, 0x9764                          # Picture Profile: 0x50c off, 0x50d on; Picture Effect: 0x279 off, else on
DRO, SILENT = 0x95CD, 0x9985                              # DRO: 0x113 off, 0x114 AUTO to 0x11a, 0x11b not available; silent shooting: 0x450, 0x451 on
P, AV, TV, M = 0xF2, 0xF3, 0xF4, 0xF5
JPEG, RAW, BOTH = 0xBD, 0xBE, 0xBF
SINGLE, CONT, BRACKET = 0x5E, 0x5F, 0x60
MULTI, NIGHT = 0x14, 8                                    # capture modes: noise reduction with 4 or 12 photos, hand-held twilight with 4
KINDS = (4, 12, "night")                                  # the setting "Photos per press"
NORMAL = {ISO_SET: 0x21, ISO_ACT: 0x21, EXP: P, DRIVE: SINGLE, FORMAT: JPEG, HDR: 0x11C, INTERVAL: 0x532, WB_STBY: 0x2BA, FLASH: 0xA8,
          0x956C: 0xA6, 0x956D: 0xA6, 0x972B: 0x22B, 0x9730: 0x23B, 0x9542: 0, 0x9543: 0x67, 0x9544: 0x6A, 0x9568: 0xA1, EFFECT: 0x279, PROFILE: 0x50C, DRO: 0x113, SILENT: 0x450,
          0x977B: 0x2B7, 0x986A: 0x344, 0x9651: 0x195, 0xC142: 0, 0x9641: 0x189, 0x9B39: 0, 0x9AD5: 0, 0x954D: 0x6A, 0x954E: 0x6F}
OWN_NAMES = {1: "SHOT LAB", 2: "FOCUS LAB", 4: "PRE-CAPTURE"}
T4, T12, TN = "MULTI SHOT: 4 PHOTOS IN 1", "MULTI SHOT: 12 PHOTOS IN 1", "MULTI SHOT: 4 PHOTOS IN 1 - NIGHT"
TEXT = {4: T4, 12: T12, "night": TN}
COUNT = {4: 4, 12: 12, "night": 4}


def parse_mod(raw):
    magic, ver, flags, name, csz, _, bss, on, off, nh = struct.unpack_from("<III32sIIIIII", raw)
    assert magic == 0x444F4D53 and ver == 2 and flags & 4 and flags & 32 and not flags & (8 | 16), hex(flags)
    hooks = [raw[68 + 40 * i:108 + 40 * i] for i in range(nh)]
    pos = 68 + 40 * nh
    code = bytearray(raw[pos:pos + csz])
    pos += csz
    m, nlib, nrel = struct.unpack_from("<IHH", raw, pos)
    assert m == 0x31434C52
    pos += 8
    libs, words = [], []
    for _ in range(nlib):
        lo, _ = struct.unpack_from("<II", raw, pos)
        n = raw[pos + 8:pos + 32].split(b"\0")[0].decode()
        assert lo == REF[n]
        libs.append(LIVE[n] - lo)
        pos += 32
    for _ in range(nrel):
        e, = struct.unpack_from("<I", raw, pos)
        pos += 4
        o = e & 0xFFFFFF
        words.append(struct.unpack_from("<I", code, o)[0])
        struct.pack_into("<I", code, o, (words[-1] + libs[e >> 24]) & 0xFFFFFFFF)
    return dict(name=name.split(b"\0")[0].decode(), code=code, bss=bss, on=on, off=off, hooks=hooks, tail=raw[pos:], words=words, flags=flags)


def fields():
    """Offsets inside the mod's state, from the C source."""
    src = (HERE / "incam_stack.c").read_text()
    body = re.search(r"struct is_state \{(.*?)\n\};", src, re.S).group(1)
    out, off = {}, 0
    for typ, names in re.findall(r"^\s*(uint8_t|uint32_t)\s+([^;]+);", body, re.M):
        for n in names.split(","):
            name, *dims = re.split(r"[\[\]]+", n.strip().rstrip("]"))
            size = {"uint8_t": 1, "uint32_t": 4}[typ]
            off = (off + size - 1) // size * size
            out[name] = off
            for d in dims:
                size *= int(d)
            off += size
    return out, off


def letters():
    """The glyphs of cinema_draw.h: columns -> letter."""
    src = (SRC / "cinema_common/cinema_draw.h").read_text()
    out = {(0,) * 5: " "}
    for name, chars in (("g_digits", "0123456789"), ("g_alpha", "ABCDEFGHIJKLMNOPQRSTUVWXYZ"), ("g_colon", ":"), ("g_dash", "-"), ("g_dot", "."), ("g_slash", "/")):
        body = re.search(name + r"\[.*?\]\s*=\s*\{(.*?)\};", src, re.S).group(1)
        v = [int(x, 16) for x in re.findall(r"0x([0-9a-f]{2})", body)]
        for i, c in enumerate(chars):
            out[tuple(v[5 * i:5 * i + 5])] = c
    return out


F, STATE_LEN = fields()
GLYPHS = letters()
MODF = parse_mod(MOD.read_bytes())
assert MODF["name"] == "Multi Shot" and b"SMNU" in MODF["tail"] and STATE_LEN <= MODF["bss"] == 256


def symbols():
    with (MOD.parent / "incam_stack.elf").open("rb") as f:
        t = ELFFile(f).get_section_by_name(".symtab")
        return {s.name: s["st_value"] & ~1 for s in t.iter_symbols() if s["st_info"]["type"] == "STT_FUNC"}


SYMS = symbols()


class Thread:
    def __init__(self, i, name):
        self.name, self.tp, self.sp = name, 0x40001000 + i * 0x1000, STACKS + (i + 1) * 0x20000 - 0x100
        self.jobs, self.ctx, self.wake, self.done = collections.deque(), None, 0, None


class Cam:
    """The mod, the loader, Sony's two functions, and a simulated camera around them.

    photos: 4, 12 or "night", the mod's setting. settings: what is set before ON. shutter: (numerator, denominator) or None = the camera has not reported one.
    refuse(n): does the camera refuse the mod's n-th command (True), or lose it (None)? half_ok: does the image processor take
    commands while the button is half-way down? lag: ms from a command to the image processor."""

    def __init__(self, photos=4, settings=None, shutter=(1, 250), refuse=lambda n: False, half_ok=True, lag=8, seed=0, grain=0, movie=False,
                 bad=None, thread_ok=True, map_ok=True, hub=True, late=0, play_ok=True, class_fmt=None):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((CODE, 0x100000), (HEAP, 0x200000), (STACKS, 0x200000), (PAGES, 0x10000), (LOADER, max(0x4000, CS.ROOM)),
                           (RECORD & ~0xFFF, 0x2000), (HALT, 0x1000), (VU + (STATUS & ~0xFFF), 0x1000)):
            u.mem_map(base, size)
        u.mem_map(OBJ, (len(OBJ_BYTES) + 0x200000) & ~0xFFFFF)
        u.mem_write(OBJ, OBJ_BYTES)
        u.mem_write(LOADER, CS.BLOB[CS.HEADER:])
        self.base, self.loaded = CODE + 0x100, 0
        self.st = self.base + ((len(MODF["code"]) + 3) & ~3)
        self.rnd, self.grain = random.Random(seed), grain
        self.now, self.q, self.n = 1000, [], 0
        self.photos, self.refuse, self.half_ok, self.lag, self.thread_ok, self.map_ok, self.late, self.play_ok = photos, refuse, half_ok, lag, thread_ok, map_ok, late, play_ok
        self.store, self.class_fmt = {**NORMAL, **(settings or {})}, class_fmt
        self.store.setdefault(ISO_ACT, self.store[ISO_SET])
        if settings and ISO_SET in settings:
            self.store[ISO_ACT] = settings[ISO_SET]
        self.shutter, self.model_gone, self.movie, self.ee = shutter, False, movie, 3 if movie else 4
        self.ui, self.cam, self.keys = (Thread(i, n) for i, n in enumerate(("ui", "camera", "keys")))
        self.workers, self.threads, self.cur = [], [self.ui, self.cam, self.keys], None
        self.log, self.sent, self.core_got, self.errors, self.events, self.seen, self.taken = [], [], [], [], [], [], []
        self.objs, self.pars, self.free = {}, {}, collections.defaultdict(list)
        self.brk, self.syscalls, self.mapped, self.fds = HEAP + 0x100000, collections.Counter(), {}, {}
        self.scene, self.rects, self.screen, self.last_draw, self.drawn_at = 0, [], "", 0, 0
        self.look, self.look_at, self.stall = None, 1, 0
        # image processor
        self.cap, self.level, self.fmt, self.path = 6 if movie else 0, 0, {JPEG: 0, RAW: 1, BOTH: 2}[self.store[FORMAT]], 8 if movie else 2
        self.finger, self.shooting, self.t_change, self.t_cmd = 0, False, 0, 0
        self.core_put()
        w = lambda a, v: u.mem_write(a, struct.pack("<I", v))
        w(OBJ + 0x12F0204, UI_ALL)
        w(UI_ALL + 0x18, UI_LIST)
        w(UI_REC + 0x1C, UI_CAM)
        w(UI_CAM, OBJ + 0x12433F8)
        w(OBJ + 0x13288B8, 0x12340)                                                  # EventManager
        self.shutter_put()
        self.screen_is(MOVIE if movie else 0)
        self.fresh = {}
        for a, n in ((OBJ + CAP_FN, 64), (OBJ + ISO_FN, 64), (GE, 0x300)):
            self.fresh[a] = bytes(u.mem_read(a, n))
        if bad is not None:
            u.mem_write(OBJ + bad, b"\0\0\0\0")
        if not hub:
            w(GE + 0x22C, 0x11223345)                                               # something unknown sits in the draw callback
        self.stubs()
        u.hook_add(UC_HOOK_INTR, self.svc)
        u.hook_add(UC_HOOK_MEM_INVALID, self.bad_access)
        u.hook_add(UC_HOOK_MEM_READ, self.page_read, begin=PAGES, end=PAGES + 0xFFFF)
        if grain:
            self.inside = set()
            u.hook_add(UC_HOOK_CODE, self.slicer, begin=self.base, end=self.st - 1)
        self.record()

    # ---- memory
    def word(self, a):
        return struct.unpack("<I", self.u.mem_read(a, 4))[0]

    def put_word(self, a, v):
        self.u.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))

    def get(self, name):
        return self.word(self.st + F[name])

    def core_put(self):
        self.put_word(PAGES + 0x7E4, self.fmt)
        self.put_word(PAGES + 0x7FC, self.cap)
        self.put_word(PAGES + 0x9B0, self.level)
        self.put_word(PAGES + 0x1E28, self.path)

    def shutter_put(self):
        n, d = self.shutter or (0, 0)
        self.u.mem_write(UI_CAM + 0x20C, struct.pack("<III", 0xAB00 | (1 if self.shutter else 0), n, d))

    def screen_is(self, word, playing=0, review=0):
        self.status = word
        self.u.mem_write(VU + STATUS, struct.pack("<I", word))
        self.u.mem_write(VU + STATUS + 0x20, bytes([playing, 0, 0, review]))

    def alloc(self, n):
        n = (n + 15) & ~15
        if self.free[n]:
            return self.free[n].pop()
        self.brk += n
        assert self.brk < HEAP + 0x200000
        return self.brk - n

    def bad_access(self, u, access, addr, size, value, ud):
        raise AssertionError(f"bad memory access at {addr:#x}, pc {u.reg_read(PC):#x}, thread {self.cur.name}")

    def page_read(self, u, access, addr, size, value, ud):
        page = (addr - PAGES) >> 12
        if not self.mapped.get(page):
            self.errors.append(f"page {page} read after it was unmapped, pc {u.reg_read(PC):#x}")

    # ---- the loader's record of the mod, and its three functions
    def record(self):
        u, r = self.u, bytearray(CS.REC_SIZE)
        r[0:10] = b"Multi Shot"
        r[0x8C], r[0x8F], r[0x90], r[0x91] = 2, MODF["flags"] & 0xFF, len(MODF["hooks"]), 1
        struct.pack_into("<4I", r, 0x94, len(MODF["code"]), MODF["bss"], self.base, 0x10000)
        struct.pack_into("<2I", r, 0xA8, MODF["on"], MODF["off"])
        for i, h in enumerate(MODF["hooks"]):
            h = bytearray(h)
            struct.pack_into("<I", h, 0, struct.unpack_from("<I", h)[0] - REF["libObj.so"] + OBJ)
            r[0xB4 + 40 * i:0xDC + 40 * i] = h
        u.mem_write(RECORD, bytes(r))

    def press_mod(self):
        """The user's press on the mod's line in the MODS page (UI thread). For an ON the loader first reads the .mod file anew and
        clears its memory; that part is done here."""
        on = self.u.mem_read(RECORD + 0x8D, 1)[0] or self.u.mem_read(RECORD + 0x8E, 1)[0]
        if not on:
            self.u.mem_write(self.base, bytes(MODF["code"]) + b"\0" * (self.st - self.base - len(MODF["code"])) + b"\0" * MODF["bss"])
            self.u.mem_write(self.st, bytes([KINDS.index(self.photos)]))
            self.u.ctl_flush_tb()
            self.loaded += 1
        done = []
        self.job(self.ui, LOADER + (TOGGLE if on else ENABLE), (RECORD,), done.append)
        t = self.now
        while not done:
            self.go(10)
            assert self.now - t < 20000, "the UI thread hangs"
        self.took = self.now - t
        return self.page()

    def page(self):
        """What the MODS page prints behind the mod's name."""
        done = []
        self.job(self.ui, LOADER + STATE, (RECORD,), done.append)
        while not done:
            self.go(1)
        return bytes(self.u.mem_read(done[0], 32)).split(b"\0", 1)[0].decode()

    def listed(self):
        return bytes(self.u.mem_read(RECORD, 32)).split(b"\0")[0].decode()

    # ---- time and threads
    def at(self, ms, f, *a):
        self.n += 1
        heapq.heappush(self.q, (self.now + ms, self.n, f, a))

    def job(self, th, addr, args=(), done=None, before=None):
        if not th.jobs and th.ctx is None:
            th.wake = self.now
        th.jobs.append((self.base + SYMS[addr] if isinstance(addr, str) else addr, args, done, before))

    def slicer(self, u, addr, size, ud):
        """Stop after any instruction of the mod, but not inside an IT block."""
        i, = struct.unpack("<H", u.mem_read(addr, 2))
        if i >> 8 == 0xBF and i & 15:
            a = addr + 2
            for _ in range(4 - (i & -i & 15).bit_length() + 1):
                self.inside.add(a)
                a += 4 if struct.unpack("<H", u.mem_read(a, 2))[0] >> 11 in (0x1D, 0x1E, 0x1F) else 2
        self.left -= 1
        if self.left <= 0 and addr not in self.inside:
            self.cut = True
            u.emu_stop()

    def slice(self, th):
        u = self.u
        self.cur = th
        if th.ctx is None:
            addr, args, th.done, before = th.jobs.popleft()
            if before:
                before()
            for i, v in enumerate(args):
                u.reg_write(R[i], v)
            for i in range(4, 12):
                u.reg_write(R[i], 0x700 + i)
            u.reg_write(TP, th.tp)
            u.reg_write(SP, th.sp)
            u.reg_write(LR, HALT | 1)
            u.reg_write(A.UC_ARM_REG_CPSR, u.reg_read(A.UC_ARM_REG_CPSR) & ~0x0600FC00)
            pc = addr
        else:
            u.context_restore(th.ctx)
            pc = th.pc
        self.sleep, self.cut, self.left = None, False, self.rnd.randrange(1, self.grain) if self.grain else 0
        u.emu_start(pc | 1, HALT, count=5000000)
        pc = u.reg_read(PC) & ~1
        if pc == HALT:
            assert u.reg_read(SP) == th.sp and [u.reg_read(R[i]) for i in range(4, 12)] == [0x700 + i for i in range(4, 12)], th.name
            th.ctx, th.wake, r = None, self.now, u.reg_read(R[0])
            if th.done:
                th.done(r)
            return
        assert self.cut or self.sleep is not None, f"{th.name} does not come to an end, pc {pc:#x}"
        th.pc, th.ctx = pc, u.context_save()
        th.wake = self.now + (self.sleep if self.sleep is not None else self.stall or self.rnd.choice((0, 0, 0, 0, 1, 3)))
        self.stall = 0

    def until_sent(self):
        """Until the mod has sent a command, at most 5 s."""
        for _ in range(5000):
            if self.sent:
                return
            self.go(1)
        raise AssertionError("the mod sent no command in 5 s")

    def go(self, ms):
        end = self.now + ms
        while True:
            t = self.q[0][0] if self.q else 1 << 60
            ready = [x for x in self.threads if x.ctx is not None or x.jobs]
            th = min(ready, key=lambda x: (max(x.wake, self.now), self.rnd.random() if self.grain else 0), default=None)
            tt = max(th.wake, self.now) if th else 1 << 60
            if min(t, tt) > end:
                break
            if t <= tt:
                t, _, f, a = heapq.heappop(self.q)
                self.now = max(self.now, t)
                f(*a)
            else:
                self.now = tt
                self.slice(th)
            if not self.ui.jobs and self.ui.ctx is None:
                n, = self.u.mem_read(OBJ + PAINT_N, 1)
                if n or self.now - self.last_draw >= 1000:
                    self.last_draw = self.now
                    if n:
                        self.u.mem_write(OBJ + PAINT_N, bytes([n - 1]))
                    self.rects = []
                    cb = self.lab_slot(2)
                    if cb:
                        self.job(self.ui, cb & ~1, (), lambda r, n=n: self.drawn(n))
                        self.ui.wake = self.now + 4
                    else:
                        self.drawn(n)
        self.now = end
        assert not self.errors, self.errors

    def wait(self, what, ms=20000):
        t = self.now
        while not what():
            self.go(10)
            assert self.now - t < ms, "it never happens"
        return self.now - t

    # ---- the draw hub (cinema_pr_hub.h, lab_hub.h)
    def main_hub(self):
        cb = self.word(GE + 0x22C)
        return cb & ~0xFFF if cb and cb & 0xFFF == 0x41 else 0

    def lab_page(self):
        h = self.main_hub()
        s = self.word(h + 8 + 4 * 7) if h else 0
        return s & ~0xFFF if s and s & 0xFFF == 0x41 else 0

    def lab_slot(self, i):
        x = self.lab_page()
        return self.word(x + 8 + 4 * i) if x else 0

    def owner(self):
        x = self.lab_page()
        return self.word(x + 0x800) if x else 0

    def claim(self, who):
        """Another mod of ours takes the word (lab_claim), or gives it back (0)."""
        self.put_word(self.lab_page() + 0x800, who)

    def shot_lab(self, on):
        self.put_word(self.main_hub() + 8 + 4 * 4, 0x12345 if on else 0)

    def drawn(self, whole):
        assert self.scene == 0
        s = self.decode() if self.rects else "" if whole else self.screen
        if self.status & (MENU | PLAY | ZOOMED):
            assert not self.rects, "the box is drawn over a menu"
        self.drawn_at = self.now
        if s != self.screen:
            self.screen = s
            self.seen.append(s)

    def decode(self):
        """The rectangles that were drawn, read back as text; the place and the colours are checked on the way."""
        (x, y, w, h, bg), (bx, by, bw, bh, bar), *dots = self.rects
        assert (y, h, by, bh, bw, bx) == (300, 26, 300, 26, 4, x) and x >= 0 and x + w <= 640 and abs(2 * x + w - 640) <= 1 and (w - 16) % 12 == 0
        n = (w - 16) // 12
        cells = [[0] * 5 for _ in range(n)]
        for dx, dy, dw, dh, c in dots:
            i, col = divmod(dx - x - 10, 12)
            assert dw == 2 and col % 2 == 0 and col < 10 and c == 0xFFFFFFFF
            for k in range(dh // 2):
                cells[i][col // 2] |= 1 << ((dy - y - 6) // 2 + k)
        s = "".join(GLYPHS[tuple(c)] for c in cells)
        self.bar = "orange" if bar == 0xFF1A8CFF else "white" if bar == 0xFFFFFFFF else hex(bar)
        return s

    # ---- system calls
    def svc(self, u, intno, ud):
        nr = u.reg_read(R[7])
        a = [u.reg_read(x) for x in R[:6]]
        self.syscalls[(self.cur.name, nr)] += 1
        v = 0
        if nr == 263:
            u.mem_write(a[1], struct.pack("<II", self.now // 1000, self.now % 1000 * 1000000))
        elif nr == 162:
            sec, ns = struct.unpack("<II", u.mem_read(a[0], 8))
            self.sleep = max(1, sec * 1000 + ns // 1000000)
            u.reg_write(R[0], 0)
            u.emu_stop()
            return
        elif nr == 5:
            name = bytes(u.mem_read(a[0], 64)).split(b"\0")[0]
            if name == b"/dev/mem" and not self.map_ok:
                v = -13
            else:
                want = {b"/dev/mem": 0x80000, b"/proc/self/mem": 0x80000, b"/tmp_bt/mods/multi_shot.log": 0x441}
                assert name in want and a[1] == want[name] or self.pc_in_loader(), (name, hex(a[1]))
                v = 20 + len(self.fds)
                self.fds[v] = name
        elif nr == 4:
            if self.fds.get(a[0]) == b"/tmp_bt/mods/multi_shot.log":
                self.log.append(bytes(u.mem_read(a[1], a[2])).decode().strip())
            v = a[2]
        elif nr == 6:
            assert self.fds.get(a[0]), f"fd {a[0]} closed twice"
            self.fds[a[0]] = None
        elif nr == 180:
            at = a[4]
            assert self.fds.get(a[0]) == b"/proc/self/mem" and a[5] == 0
            if self.model_gone:
                v = -5
            else:
                assert at == UI_CAM + 0x20C and a[2] == 12
                u.mem_write(a[1], bytes(u.mem_read(at, a[2])))
                v = a[2]
        elif nr == 192:
            if self.fds.get(a[4]) == b"/dev/mem" and a[4] < 0x80000000:
                assert (a[2], a[3]) == (1, 1) and a[5] in (0x45FF, 0x4339)              # read only, shared, the two pages
                page = (0x45FF, 0x4339).index(a[5])
                self.mapped[page] = True
                v = PAGES + 0x1000 * page
            else:
                self.brk = (self.brk + 0xFFF) & ~0xFFF
                v = self.alloc(max(a[1], 0x1000))
        elif nr == 91:
            assert PAGES <= a[0] < PAGES + 0x2000 and self.mapped[(a[0] - PAGES) >> 12]
            self.mapped[(a[0] - PAGES) >> 12] = False
        elif nr == 144:
            v = 0 if RECORD & ~0xFFF <= a[0] < (RECORD & ~0xFFF) + 0x2000 else -12
        elif nr == 242 and self.pc_in_loader():                                     # the loader clears the caches of both cores
            u.mem_write(a[2], struct.pack("<I", 3))
            v = 4
        elif nr == 19 and self.pc_in_loader():                                       # how long is the loader's log? (src/loader_big keeps it below 64 KB)
            assert self.fds.get(a[0]) and a[2] == 2
            v = 0
        elif nr not in (125, 0x0F0002) and not (nr in (158, 241) and self.pc_in_loader()):
            raise AssertionError(f"unexpected system call {nr} from {self.cur.name}, pc {u.reg_read(PC):#x}")
        u.reg_write(R[0], v & 0xFFFFFFFF)

    def pc_in_loader(self):
        return LOADER <= self.u.reg_read(PC) < LOADER + 0x4000

    # ---- Sony's functions around the real ones
    def stubs(self):
        zero = lambda r: 0
        plt = {0x105754: lambda r: self.objs[r[0]]["id"], 0x10598C: lambda r: self.objs[r[0]]["par"].get(r[1], 0), 0x102E34: lambda r: self.word(r[0]),
               0x1012D0: lambda r: self.word(r[0]), 0x104F94: zero, 0x100704: zero, 0x10354C: lambda r: 77, 0x102804: zero, 0x101630: zero, 0x107884: zero,
               0x10303C: self.f_msg, 0x102838: self.f_unmsg, 0x104E18: self.f_add, 0x102FE0: self.f_relay, 0x103B94: self.f_par, 0x102190: self.f_unpar,
               0x106454: self.f_par, 0x100AEC: self.f_unpar, 0x100A98: self.f_send, 0x10430C: self.f_thread, 0x101D7C: zero, 0x100A54: lambda r: self.alloc(r[0])}
        whole = {0xA24B20: lambda r: STORE, 0xA39364: self.f_stored, 0x9FC92C: lambda r: CAMOBJ, 0xA8D390: self.f_error, 0xA55064: zero,
                 0xB0C59C: lambda r: self.class_fmt or self.store[FORMAT], 0x3AC55E: self.f_handle, 0x8629DC: self.f_ev, 0x863F88: self.f_push, 0x5E1078: lambda r: GE,
                 0x60DFB0: lambda r: CANVAS, 0x611FB4: zero, 0x6120E8: self.f_begin, 0x61211E: self.f_end, 0x812344: self.f_rect, 0x86AA2E: self.f_model}
        self.fn = {**plt, **whole}
        for a in whole:
            self.u.hook_add(UC_HOOK_CODE, self.code, begin=OBJ + a, end=OBJ + a)
        self.u.hook_add(UC_HOOK_CODE, self.code, begin=OBJ + 0x100000, end=OBJ + 0x107FFF)

    def code(self, u, addr, size, ud):
        f = self.fn.get(addr - OBJ)
        assert f, f"Sony's function {addr - OBJ:#x} is not simulated, called from {u.reg_read(LR):#x}"
        u.reg_write(R[0], (f([u.reg_read(x) for x in R[:4]]) or 0) & 0xFFFFFFFF)
        u.reg_write(PC, u.reg_read(LR))

    def f_stored(self, r):
        assert r[0] == STORE
        if r[1] not in self.store:
            return 0xFFFF
        self.u.mem_write(r[2], struct.pack("<II", self.store[r[1]], 0x7777))
        if self.look and r[1] == ISO_SET and self.cur in self.workers:                 # right after the mod has looked at the ISO (look_at times) something happens
            self.look_at -= 1
            if not self.look_at:
                f, self.look, self.left, self.stall = self.look, None, 1, 30
                f()
        return 0

    def f_error(self, r):
        self.errors.append("Sony's function says: " + bytes(self.u.mem_read(r[0], 90)).split(b"\0")[0].decode())

    def f_msg(self, r):
        assert r[0] not in self.objs
        self.objs[r[0]] = dict(cat=r[1], id=r[2], par={}, relay=None, mine=True)

    def f_unmsg(self, r):
        del self.objs[r[0]]

    def f_par(self, r):
        assert r[0] not in self.pars
        self.pars[r[0]] = r[1]

    def f_unpar(self, r):
        del self.pars[r[0]]

    def f_add(self, r):
        self.objs[r[0]]["par"][r[1]] = self.pars[r[2]]

    def f_relay(self, r):
        assert r[1] == 1
        self.objs[r[0]]["relay"] = self.pars[r[2]]

    def f_handle(self, r):
        assert r[0] == 8
        return 0x4444

    def f_ev(self, r):
        self.put_word(r[0] + 4, r[1])
        return r[0]

    def f_push(self, r):
        assert r[0] == 0x12340
        self.events.append(self.word(r[1] + 4))
        self.free[16].append(r[1])

    def f_thread(self, r):
        if not self.thread_ok:
            return 11
        th = Thread(4 + len(self.workers) % 12, f"worker{len(self.workers)}")
        self.workers.append(th)
        self.threads.append(th)
        self.put_word(r[0], 77)
        th.jobs.append((r[2] & ~1, (r[3],), None, None))
        th.wake = self.now + self.late

    def f_model(self, r):
        assert self.cur is self.ui and r[0] == UI_LIST and r[1] == 11
        return UI_REC

    def f_begin(self, r):
        self.scene += 1

    def f_end(self, r):
        self.scene -= 1

    def f_rect(self, r):
        assert r[0] == CANVAS and self.scene == 1 and self.cur is self.ui
        self.rects.append((*struct.unpack("<4h", self.u.mem_read(r[2], 8)), self.word(r[1])))

    # ---- Sony's camera object: a setting has changed
    def f_send(self, r):
        """The mod's command (ObjIf::IssueCommandAsync)."""
        o = self.objs[r[1]]
        assert r[0] == 0x4444 and o["cat"] == 0x3100
        if self.get("on") and not self.grain and self.now - self.t_cmd < 280:
            self.errors.append("the mod sends right behind another command")
        self.sent.append((self.now, o["id"], dict(o["par"]), o["relay"]))
        no = self.refuse(len(self.sent))
        if no:
            return 0xFFFF000E
        if no is None or self.path in (8, 9) or (not self.play_ok and self.status & PLAY):
            return 0
        self.at(self.lag, self.sony, {ISO_SET: o["par"][0x951E]}, True)
        return 0

    def sony(self, new, iso=False):
        """Sony's camera object takes new values into its store and tells the image processor: ISO (if that changed), capture mode."""
        def take():
            self.store.update(new)
            if ISO_SET in new:
                self.store[ISO_ACT] = new[ISO_SET] if self.store[0x9568] != 0xA3 else 0x21
        if iso:
            self.command(ISO_FN, 0x75D0, lambda: {0x951E: self.store[ISO_ACT], 0x96FE: 0x24, 0x96FF: 0x3E, 0x989E: 0x24, 0x98A1: 0x3E, 0x9989: 0x454}, 14, self.core_iso, take)
            take = None
        self.command(CAP_FN, 0xA01A, lambda: {0x9503: self.ee}, 16, self.core_cap, take)

    def command(self, fn, mid, par, n, done, first=None):
        """One of Sony's two real functions on the camera thread, as Sony's dispatcher calls it: f(message, buffer, running number)."""
        msg, buf = self.alloc(64), self.alloc(64)
        cells = []

        def before():
            if first:
                first()
            p = {}
            for k, v in par().items():
                cells.append(self.alloc(16))
                self.put_word(cells[-1], v)
                p[k] = cells[-1]
            self.objs[msg] = dict(cat=0x3100, id=mid, par=p, relay=None, mine=False)
            self.u.mem_write(buf, b"\xCC" * n + b"\xEE" * (64 - n))

        def after(rc):
            assert rc == 0, f"Sony's function {fn:#x} answers {rc:#x}"
            b = bytes(self.u.mem_read(buf, 64))
            assert b[n:] == b"\xEE" * (64 - n)
            del self.objs[msg]
            for c in cells + [msg, buf]:
                self.free[16 if c in cells else 64].append(c)
            self.t_cmd = self.now
            self.at(self.lag, done, b[:n])

        self.job(self.cam, OBJ + fn, (msg, buf, 0x1234), after, before)

    # ---- the image processor
    def taken_now(self):
        return self.half_ok or self.path in (2, 8, 9)

    def core_iso(self, b):
        assert b[0] == 5 and b[2:4] == b"\x32\x40" and b[0xD] in (0, 1), b.hex()
        self.core_got.append((self.now, "iso", b[0xD]))
        if self.taken_now():
            self.level = b[0xD]
            self.core_put()

    def core_cap(self, b):
        assert b[0] == 5 and b[2:4] == b"\x1b\x40", b.hex()
        self.core_got.append((self.now, "cap", b[8], b[0xB]))
        if self.taken_now():
            self.cap, self.fmt = b[8] if not self.movie else 6, b[0xB]
            self.core_put()

    def walk(self, p):
        self.path = p
        self.core_put()

    def frames(self):
        return 4 if self.cap == NIGHT else 1 if self.cap != MULTI else 12 if self.level else 4

    def half(self):
        self.finger = 1
        if self.path == 2 and not self.status & (MENU | PLAY):
            self.walk(0x11)
            self.at(120, lambda: self.path == 0x11 and self.walk(0x3B))
            self.at(180, lambda: self.path == 0x3B and self.walk(0x48))

    def full(self):
        if self.path not in (0x11, 0x3B, 0x48) or self.shooting:
            return
        n, d = self.shutter or (1, 250)
        ms = 1000 * n // d if n != 0xFFFF else 3000
        self.shooting = True
        self.taken.append(dict(t=self.now, n=self.frames(), cap=self.cap, fmt=self.fmt, slow=ms >= 1000, owner=[], text=self.screen, change=self.t_change))
        self.walk(0x13)
        self.at(60, self.expose, self.taken[-1], self.frames(), ms)

    def expose(self, shot, left, ms):
        shot["owner"].append(self.owner())
        if not left:
            self.walk(0x45)
            self.at(150, self.walk, 0x49)
            self.at(300, self.shot_over)
            return
        self.walk(0x0B)
        self.at(ms + 1, self.walk, 0x2A)
        self.at(ms + 80, self.expose, shot, left - 1, ms)

    def shot_over(self):
        self.shooting = False
        self.walk(2)
        if self.finger:
            self.half()

    def release(self):
        self.finger = 0
        if self.path in (0x11, 0x3B, 0x48):
            self.walk(2)

    # ---- the user
    def set(self, new, ms=1500):
        """A setting is changed in the menu or with a dial."""
        self.t_change = self.now
        self.sony(new, ISO_SET in new or EXP in new)
        self.go(ms)

    def dial_shutter(self, n, d, ms=1500):
        self.t_change = self.now
        self.shutter = (n, d) if n else None
        self.shutter_put()                                                          # the model changes, no command is sent
        self.go(ms)

    def cover(self, word, ms=300, **kw):
        """A menu, playback ... opens (word) or closes (0), on the UI thread. Sony paints everything anew."""
        while self.ui.ctx is not None or self.ui.jobs:
            self.go(1)
        self.screen_is(word | (MOVIE if self.movie else 0), **kw)
        self.u.mem_write(OBJ + PAINT_N, b"\2")
        self.go(ms)

    def shoot(self, half=300, hold=100, wait=None):
        k = len(self.taken)
        self.half()
        self.go(half)
        self.full()
        self.go(hold)
        self.release()
        self.wait(lambda: not self.shooting, 60000)
        self.go(400 if wait is None else wait)
        return [(x["n"], x["fmt"]) for x in self.taken[k:]]

    def on(self, menu=True):
        """MENU, the MODS page, a press on "Multi Shot", and out again."""
        if menu:
            self.cover(MENU)
        s = self.press_mod()
        self.go(300)
        if menu:
            self.cover(0, 1200)
        return s

    def off(self, menu=True):
        if menu:
            self.cover(MENU)
        s = self.press_mod()
        if menu:
            self.cover(0)
        return s

    # ---- checks
    def armed(self):
        return "night" if (self.cap, self.level) == (NIGHT, 0) else self.cap == MULTI and (12 if self.level else 4)

    def nothing_left(self, cap=0):
        """After OFF: Sony's bytes, Sony's values, no thread, no box, no place in the hub, no lock, no page, nothing unusual ever sent."""
        for a, b in self.fresh.items():
            if a != GE:
                assert bytes(self.u.mem_read(a, len(b))) == b, hex(a)
        self.go(50)
        assert (self.cap, self.level) == (cap, 0), (self.cap, self.level)
        assert all(t.ctx is None and not t.jobs for t in self.workers), "a thread is left"
        assert not self.objs and not self.pars and not any(self.fds.values()), (self.objs, self.pars, self.fds)
        assert not any(self.mapped.values()) and not self.lab_slot(2) and self.owner() != 3
        assert self.screen == "", self.screen
        self.honest()

    def honest(self):
        """The mod has only ever sent the ISO that the user had set, in the menu's form."""
        for t, mid, par, relay in self.sent:
            assert mid == 0x75D0 and list(par) == [0x951E] and relay >> 16 == 0x5C00, (hex(mid), par, relay)
            assert menu_iso(par[0x951E]), hex(par[0x951E])


def menu_iso(v):
    return 0x21 <= v <= 0x4A or v in (0x274, 0x275, 0x276, 0x277, 0x3FD, 0x3FE, 0x3FF) or 0x50E <= v <= 0x513


# ---------------------------------------------------------------- tests

def test_hooks_are_sonys_bytes():
    want = [(0x06D8E064, "2de9f04f9db000af83460c46"), (0x06D7C694, "2de9f04100af05460c469046")]
    assert len(MODF["hooks"]) == 2
    for h, (va, b) in zip(MODF["hooks"], want):
        a, n = struct.unpack_from("<IB", h)
        assert (a, n) == (va, 12) and h[8:20].hex() == b == OBJ_BYTES[va - 0x062C0000:][:12].hex()
        assert OBJ_BYTES.count(h[8:20] + OBJ_BYTES[va - 0x062C0000 + 12:][:12]) == 1
    # behind the loader's jump the same 12 bytes stand in the mod, then the way back to the 13th
    code = MODF["code"]
    for name, h in (("is_cap_sony", MODF["hooks"][0]), ("is_iso_sony", MODF["hooks"][1])):
        at = SYMS[name]
        assert bytes(code[at:at + 12]) == h[8:20], name
        resume, = [w for w in MODF["words"] if w == struct.unpack_from("<I", h)[0] + 13]
        assert struct.pack("<I", resume - REF["libObj.so"] + OBJ) in bytes(code[at + 12:at + 24])


def test_hooks_are_invisible():
    """Sony's two functions through the hooks, with the mod loaded and its magic word not set: every combination of settings gives
    the same bytes as without the hooks."""
    def table(hooked):
        c = Cam()
        if hooked:                                                                  # the state between the loader's hooks and on()
            c.u.mem_write(c.base, bytes(MODF["code"]) + b"\0" * 0x400)
            for h in MODF["hooks"]:
                a = struct.unpack_from("<I", h)[0] - REF["libObj.so"] + OBJ
                fn = c.base + SYMS["is_cap_hook" if a == OBJ + CAP_FN else "is_iso_hook"]
                c.u.mem_write(a, bytes.fromhex("dff804f000bf00bf") + struct.pack("<I", fn | 1))
        out = []
        grab = lambda b: out.append(b)
        for drive in (SINGLE, CONT, BRACKET, 0x61, 0x62, 0x63, 0x64, 0x65, 0x66, 0x562, 0x563, 0x564, 0x580):
            for fmt in (JPEG, RAW, BOTH):
                for hdr in (0x11C, 0x11D):
                    c.store.update({DRIVE: drive, FORMAT: fmt, HDR: hdr})
                    c.command(CAP_FN, 0xA01A, lambda: {0x9503: 4}, 16, grab)
                    c.go(20)
        c.store.update(NORMAL)
        for iso in (0x21, 0x29, 0x38, 0x3E, 0x277):
            for level in (0x454, 0x455):
                c.command(ISO_FN, 0x75D0, lambda: {0x951E: iso, 0x96FE: 0x24, 0x96FF: 0x3E, 0x989E: 0x24, 0x98A1: 0x3E, 0x9989: level}, 14, grab)
                c.go(20)
        return out
    a, b = table(False), table(True)
    assert a == b and len(a) == 13 * 3 * 2 + 10


def test_four_twelve_and_night():
    for k in KINDS:
        n = COUNT[k]
        c = Cam(photos=k)
        assert c.shoot() == [(1, 0)]
        assert c.on() == "ON" or "ON" in c.page(), c.page()
        assert c.armed() == k and c.screen == TEXT[k] and c.bar == "orange"
        assert len(c.sent) == 1
        for _ in range(3):
            assert c.shoot() == [(n, 0)]
        assert len(c.sent) == 1                                                     # nothing more to do
        assert f"HOLD STILL: TAKING {n} PHOTOS" in c.seen
        assert all(set(x["owner"][1:]) == {3} for x in c.taken[1:]) and c.owner() == 0       # nobody else moves the lens meanwhile
        assert c.off() == "OFF"
        c.nothing_left()
        assert c.shoot() == [(1, 0)]


def test_the_box_goes_away_and_comes_back():
    c = Cam()
    c.on()
    c.go(4000)
    assert c.screen == T4
    c.go(4000)
    assert c.screen == ""                                                           # after 6 seconds the picture is free
    c.half()
    c.go(400)
    assert c.screen == T4                                                           # half press: there it is again
    c.release()
    c.go(2500)
    assert c.screen == T4
    c.go(2000)
    assert c.screen == ""
    n = len(c.events)
    c.go(20000)
    assert len(c.events) == n and set(c.events) == {0x150701A0}                      # no repaints without a reason
    for word, kw in ((MENU, {}), (PLAY, {}), (0x10, {}), (ZOOMED, {}), (0, dict(playing=1)), (0, dict(review=1))):
        c.half()
        c.go(400)
        c.release()
        assert c.screen == T4
        c.cover(word, 500, **kw)
        assert c.screen == "" and not c.rects                                       # nothing over menus, playback, review, magnifier
        c.cover(0)
    c.off()
    c.nothing_left()


def test_one_option_after_the_other():
    for a, b, d in ((4, 12, "night"), (12, "night", 4), ("night", 4, 12), (12, 4, "night")):
        c = Cam(photos=a)
        c.on()
        assert c.armed() == a
        for k in (b, d, a):
            c.u.mem_write(c.st, bytes([KINDS.index(k)]))                            # the settings page writes the new choice there
            c.go(1500)
            assert c.armed() == k and c.screen == TEXT[k] and c.shoot() == [(COUNT[k], 0)], (a, k)
        c.off()
        c.nothing_left()


WHY = [  # what is set, what the box says
    ({FORMAT: RAW}, "NORMAL PHOTO: SET FILE FORMAT TO JPEG", (1, 1)),
    ({FORMAT: BOTH}, "NORMAL PHOTO: SET FILE FORMAT TO JPEG", (1, 2)),
    ({DRIVE: CONT}, "NORMAL PHOTO: SET DRIVE MODE TO SINGLE", (1, 0)),
    ({DRIVE: BRACKET}, "NORMAL PHOTO: SET DRIVE MODE TO SINGLE", (1, 0)),
    ({DRIVE: 0x563}, "NORMAL PHOTO: SET DRIVE MODE TO SINGLE", (1, 0)),
    ({HDR: 0x11D}, "NORMAL PHOTO: TURN HDR OFF", (1, 0)),
    ({DRO: 0x114}, "NORMAL PHOTO: TURN DRO OFF", (1, 0)),
    ({DRO: 0x119}, "NORMAL PHOTO: TURN DRO OFF", (1, 0)),
    ({SILENT: 0x451}, "NORMAL PHOTO: TURN SILENT SHOOTING OFF", (1, 0)),
    ({ISO_SET: 0x29}, "NORMAL PHOTO: SET ISO TO 100 OR MORE", (1, 0)),
    ({PROFILE: 0x50D}, "NORMAL PHOTO: TURN PICTURE PROFILE OFF", (1, 0)),
    ({EFFECT: 0x27A}, "NORMAL PHOTO: TURN PICTURE EFFECT OFF", (1, 0)),
    ({INTERVAL: 0x533}, "NORMAL PHOTO: INTERVAL SHOOTING IS ON", (1, 0)),
    ({0x956C: 0xA7}, "NORMAL PHOTO: FLASH IS ON", (1, 0)),
    ({0x972B: 0x22C}, "NORMAL PHOTO: FLASH IS ON", (1, 0)),
    ({EXP: 0xF6, 0x9568: 0xA2}, "NORMAL PHOTO: TURN DIAL TO P/A/S/M", (1, 0)),
    ({WB_STBY: 0x2B9}, "", (1, 0)),
]


def test_reasons_for_a_normal_photo():
    """Before ON, and as a change while ON; then back again."""
    for n in KINDS:
        for new, text, photo in WHY:
            c = Cam(photos=n, settings=new)
            c.on()
            assert not c.armed() and c.screen == text and (not text or c.bar == "white"), (new, c.screen)
            assert c.shoot() == [photo] and not c.sent, (new, c.sent)               # nothing to send: everything is Sony's
            c.set({k: NORMAL[k] for k in new})
            assert c.armed() == n and c.screen == TEXT[n], (new, c.screen)
            c.set(new)
            assert not c.armed() and c.screen == text and c.shoot() == [photo], (new, c.screen)
            assert c.level == 0 or EXP in new                                       # exactly Sony's values, also the level
            assert c.off() == "OFF"
            c.set(NORMAL)
            c.nothing_left()


def test_what_sony_rules_out():
    """Picture Profile, Picture Effect, silent shooting and DRO, as in Sony's own table for its multi-shot noise reduction. Every effect and
    every DRO level counts; "not available" does not, and neither does a setting the camera has never heard of."""
    for new, text in (({EFFECT: 0x27B}, "PICTURE EFFECT"), ({EFFECT: 0x281}, "PICTURE EFFECT"), ({EFFECT: 0x284}, "PICTURE EFFECT"),
                      ({PROFILE: 0x50D}, "PICTURE PROFILE"), ({PROFILE: 0x50D, EFFECT: 0x27A}, "PICTURE PROFILE"), ({SILENT: 0x451}, "SILENT SHOOTING"),
                      ({DRO: 0x115}, "DRO"), ({DRO: 0x11A}, "DRO"), ({HDR: 0x11D, DRO: 0x11B}, "HDR")):
        c = Cam(photos=12)
        c.on()
        assert c.shoot() == [(12, 0)]
        c.set(new)
        assert not c.armed() and c.level == 0 and c.screen == f"NORMAL PHOTO: TURN {text} OFF" and c.shoot() == [(1, 0)], (new, c.screen)
        c.set({k: NORMAL[k] for k in new})
        assert c.shoot() == [(12, 0)]
        c.off()
        c.nothing_left()
    for iso, n in ((0x2B, 0), (0x2C, 4), (0x29, 0), (0x21, 4), (0x2A, 0), (0x3E, 4)):       # 80, 100, 50, AUTO, 64, 6400: Sony's own list begins at 100
        c = Cam()
        c.on()
        c.set({ISO_SET: iso})
        assert c.armed() == n and c.shoot() == [(n or 1, 0)] and c.store[ISO_SET] == iso, hex(iso)
        assert n or c.screen == "NORMAL PHOTO: SET ISO TO 100 OR MORE", c.screen
        c.off()
        c.nothing_left()
    c = Cam(settings={DRO: 0x11B})
    for k in (PROFILE, SILENT):
        c.store.pop(k)
    c.on()
    assert c.armed() == 4 and c.shoot() == [(4, 0)]
    c.off()
    c.nothing_left()


def test_sonys_own_scene_mode():
    """In the scene mode "Hand-held Twilight" (0x103) Sony itself sends capture mode 8. That is Sony's: the mod does not touch it, also at OFF."""
    for k in KINDS:
        c = Cam(photos=k, settings={EXP: 0x103})
        c.sony({EXP: 0x103})
        c.go(100)
        assert c.cap == NIGHT
        c.on()
        c.go(2000)
        assert c.cap == NIGHT and not c.sent and c.screen == "NORMAL PHOTO: TURN DIAL TO P/A/S/M"
        c.off()
        assert not c.sent
        c.nothing_left(cap=NIGHT)
        c.on()
        c.set({EXP: P})                                                             # the dial goes to P: from there on it is the mod's
        assert c.armed() == k
        c.set({EXP: 0x103})
        assert (c.cap, c.level) == (NIGHT, 0)
        c.set({EXP: M})
        assert c.armed() == k
        c.off()
        c.nothing_left()


def test_the_command_has_the_last_word():
    """Sony keeps the file format in two places. If the command itself says RAW, it stays a normal photo whatever the store says."""
    for fmt in (RAW, BOTH):
        c = Cam(class_fmt=fmt)
        c.on()
        c.go(5000)
        assert not c.armed() and c.screen == "NORMAL PHOTO: CAMERA REFUSED" and c.shoot()[0][0] == 1
        c.off()
        c.nothing_left()


def test_self_timer_and_all_four_modes():
    for new in ({DRIVE: 0x64}, {DRIVE: 0x65}, {DRIVE: 0x562}, {EXP: AV}, {EXP: TV}, {EXP: M}, {FLASH: 0xAB, 0x972B: 0x22C}, {ISO_SET: 0x38}, {ISO_SET: 0x277}):
        c = Cam(settings=new)
        c.on()
        assert c.armed() == 4 and c.shoot() == [(4, 0)], new
        c.off()
        c.nothing_left()
        assert c.store[ISO_SET] == new.get(ISO_SET, 0x21)


def test_shutter_speed():
    """The shutter speed comes with no command of its own: the thread has to see it."""
    slow, bulb = "NORMAL PHOTO: SHUTTER TOO SLOW", "NORMAL PHOTO: NOT WITH BULB"
    for mode in (TV, M):
        c = Cam(settings={EXP: mode})
        c.on()
        for n, d, text in ((1, 1, slow), (1, 250, T4), (30, 1, slow), (8, 10, T4), (13, 10, slow), (1, 8000, T4), (0xFFFF, 1, bulb), (1, 60, T4)):
            c.dial_shutter(n, d)
            assert c.screen == text and bool(c.armed()) == (text == T4), (n, d, c.screen)
            assert c.shoot(wait=1500) == [(4 if text == T4 else 1, 0)], (n, d)
        c.off()
        c.nothing_left()
    for mode in (P, AV):                                                            # the camera moves it by itself: a gap in between
        c = Cam(settings={EXP: mode})
        c.on()
        for n, d, ok in ((1, 2, 1), (6, 10, 1), (7, 10, 1), (8, 10, 0), (7, 10, 0), (6, 10, 0), (1, 2, 1), (4, 1, 0), (1, 30, 1)):
            c.dial_shutter(n, d)
            assert bool(c.armed()) == bool(ok) and c.screen == (T4 if ok else slow), (n, d, c.screen)
        k = len(c.sent)
        for i in range(20):                                                         # flickering light around one of the limits
            c.dial_shutter(*((6, 10) if i % 2 else (7, 10)), ms=300)
        assert len(c.sent) == k
        c.off()
        c.nothing_left()


def test_shutter_turned_at_the_last_moment():
    """From 1/250 to 2 s with the button already half-way down, then pressed: a normal photo if a quarter of a second is left."""
    for half_ok in (True, False):
        c = Cam(settings={EXP: M}, half_ok=half_ok)
        c.on()
        c.half()
        c.go(300)
        c.dial_shutter(2, 1, 250)
        if half_ok:
            assert not c.armed()
            c.full()
            c.release()
            c.wait(lambda: not c.shooting)
            assert c.taken[-1]["n"] == 1
        else:
            assert c.armed() and c.screen == "MULTI SHOT: JUST A MOMENT"            # the box does not promise a normal photo
            c.release()
            c.go(1500)
            assert not c.armed()
        c.off()
        c.nothing_left()


def test_no_shutter_speed():
    c = Cam(shutter=None)
    c.on()
    assert not c.armed() and c.screen == "NORMAL PHOTO: NO SHUTTER SPEED YET" and c.shoot() == [(1, 0)]
    c.dial_shutter(1, 60)
    assert c.armed() == 4
    c.dial_shutter(0, 0, 500)                                                       # gone for a moment: nothing happens
    assert c.armed() == 4 and len(c.sent) == 1
    c.dial_shutter(1, 60)
    assert len(c.sent) == 1
    c.model_gone = True                                                             # Sony's camera model is not there any more
    c.go(3000)
    assert not c.armed() and c.screen == "NORMAL PHOTO: NO SHUTTER SPEED YET"
    c.off()
    c.nothing_left()


def test_movie_mode_is_left_alone():
    c = Cam(movie=True)
    c.on()
    c.go(5000)
    assert not c.sent and c.screen == "" and c.cap == 6
    c.off()
    c.nothing_left(cap=6)
    c = Cam()
    c.on()
    assert c.armed()
    c.movie, c.ee = True, 3                                                         # the dial goes to the movie mode
    c.cover(0, 5)
    c.walk(8)
    k = len(c.sent)
    c.set({EXP: P}, 5000)
    assert c.cap == 6 and len(c.sent) == k and c.screen == ""
    c.movie, c.ee = False, 4
    c.cover(0, 5)
    c.walk(2)
    c.set({EXP: P})
    assert c.armed() == 4 and c.screen == T4
    c.off()
    c.nothing_left()
    c = Cam(photos=12)                                                              # the level of the photos is still there: not in movie mode
    c.on()
    c.movie, c.ee = True, 3
    c.cover(0, 5)
    c.walk(8)
    k = len(c.sent)
    c.sony({EXP: P}, False)
    c.go(5000)
    assert c.level == 1 and len(c.sent) == k
    c.off()
    assert len(c.sent) == k and not any(c.mapped.values())


def test_only_the_photo_live_view():
    """The dial goes to movie: the command may be made before the screen knows. The kind of live view in it decides."""
    c = Cam()
    c.on()
    for view, mode in ((4, MULTI), (3, 0), (5, 0), (0x3A6, 0), (4, MULTI)):
        got = []
        c.command(CAP_FN, 0xA01A, lambda: {0x9503: view}, 16, got.append)
        c.go(50)
        assert [b[8] for b in got] == [mode], (view, got)
    c.go(1500)
    c.off()
    c.nothing_left()


def test_shot_lab_is_on():
    """Rule 1: while Shot Lab is ON the mod takes normal photos only, and says so."""
    text = "MULTI SHOT: OFF WHILE SHOT LAB IS ON"
    for n in KINDS:
        c = Cam(photos=n)
        c.on()
        assert c.shoot() == [(COUNT[n], 0)]
        c.shot_lab(True)                                                            # Shot Lab is switched ON
        c.go(400)
        assert (c.cap, c.level) == (0, 0) and c.screen == text and c.bar == "white"
        for new in ({ISO_SET: 0x38}, {DRIVE: CONT}, {DRIVE: SINGLE}, {EXP: M}):     # Sony's own commands stay Sony's as well
            c.set(new)
            assert c.cap in (0, 1) and c.level == 0 and c.screen in (text, "")
        assert c.shoot() == [(1, 0)] and c.owner() == 0
        c.shot_lab(False)
        c.go(1500)
        assert c.armed() == n and c.shoot() == [(COUNT[n], 0)]
        c.shot_lab(True)
        c.off()
        c.nothing_left()
    c = Cam()                                                                       # Shot Lab was there first
    c.on()
    c.off()
    c.shot_lab(True)
    k = len(c.sent)
    c.on()
    assert not c.armed() and c.screen == text and c.shoot() == [(1, 0)] and len(c.sent) == k
    c.off()
    c.nothing_left()


def test_another_mod_is_running():
    """The shared word of lab_hub.h: Focus Lab moves the lens, Pre-Capture takes photos."""
    for who, name in OWN_NAMES.items():
        c = Cam()
        c.on()
        c.claim(who)
        c.go(400)
        assert not c.armed() and c.screen == f"NOT NOW: {name} IS RUNNING", c.screen
        assert c.shoot() == [(1, 0)] and c.owner() == who                           # and the word stays theirs
        c.claim(0)
        c.go(1500)
        assert c.armed() == 4 and c.screen == T4
        c.claim(who)
        c.go(400)
        c.off()
        assert c.owner() == who
        c.claim(0)
        c.nothing_left()


def test_pre_capture_is_on():
    """The real Pre-Capture (src/pre_capture, owner 4) next to this mod. It needs continuous shooting, this mod needs single shooting,
    so a press belongs to one of them only: Pre-Capture does not start as long as Multi Shot has its place in the hub."""
    sys.path.insert(0, str(SRC / "pre_capture"))
    import test_pre_capture_unicorn as pre
    p = pre.Cam().start()
    lab = p.word(p.word(pre.GE + 0x22C) - 0x41 + 8 + 4 * 7) - 0x41
    assert p.word(lab) == 0x3142414C and p.word(lab + 8 + 4 * 5) and not p.word(lab + 8 + 4 * 2)
    p.u.mem_write(lab + 8 + 4 * 2, struct.pack("<I", pre.HALT | 1))                 # Multi Shot is ON: its place is taken
    p.half(1500)
    assert p.screen == "PRE-CAPTURE: SWITCH MULTI SHOT OFF FIRST" and not p.cmds and not p.photos, p.screen
    assert p.word(lab + 0x800) == 0
    p.let_go(5000)
    p.u.mem_write(lab + 8 + 4 * 2, struct.pack("<I", 0))                            # and OFF again
    p.half(1500)
    assert p.cmds and p.photos and p.word(lab + 0x800) == 4                         # it runs, and says so in the shared word
    c = Cam()                                                                       # this side: its place is taken, it runs, it has ended
    c.on()
    c.put_word(c.lab_page() + 8 + 4 * 5, 0x12345)
    c.go(1000)
    assert c.armed() == 4 and c.shoot() == [(4, 0)]
    c.set({DRIVE: CONT})                                                            # what Pre-Capture needs
    assert not c.armed() and c.screen == "NORMAL PHOTO: SET DRIVE MODE TO SINGLE"
    k = len(c.sent)
    c.claim(4)
    c.go(3000)
    assert c.screen == "NOT NOW: PRE-CAPTURE IS RUNNING" and len(c.sent) == k and c.owner() == 4
    c.claim(0)
    c.go(1000)
    assert c.screen == "NORMAL PHOTO: SET DRIVE MODE TO SINGLE" and len(c.sent) == k
    c.set({DRIVE: SINGLE})
    assert c.armed() == 4
    c.off()
    c.nothing_left()


def test_the_camera_refuses():
    text = "NORMAL PHOTO: CAMERA REFUSED"
    for answer in (True, None):                                                     # it says no / the command gets lost
        c = Cam(refuse=lambda n: answer)
        c.on()
        c.go(6000)
        assert not c.armed() and text in c.seen and 4 <= len(c.sent) <= 5, (c.sent, c.seen)
        assert c.shoot() == [(1, 0)]
        c.go(60000)
        assert len(c.sent) <= 9                                                     # no hammering
        c.refuse = lambda n: False
        c.go(16000)
        assert c.armed() == 4
        c.off()
        c.nothing_left()
    c = Cam(settings={0x977B: 0x2B6})                                               # Sony's own capture mode is another one (0x19)
    c.on()
    c.go(5000)
    assert c.cap == 0 or c.cap == 0x19
    assert not c.armed() and c.shoot()[0][0] == 1
    c.off()
    c.nothing_left(cap=c.cap)


def test_nothing_unusual_is_sent():
    """If Sony's store holds an ISO with multi-shot noise reduction (it never should), the mod does not send it on."""
    for iso in (0x224, 0x21F, 0x3F3, 0x51D, 0xFFFFFFFF):
        c = Cam(settings={ISO_SET: iso, ISO_ACT: 0x21})
        c.store[ISO_ACT] = 0x21
        c.on()
        c.go(5000)
        assert not c.sent and not c.armed()
        c.off()
        c.nothing_left()


def test_the_iso_of_the_user():
    """The ISO may change at any moment; what the camera has at the end is what the user has set last."""
    for ms in range(0, 460, 23):
        c = Cam()
        c.cover(MENU)
        c.press_mod()
        c.go(ms)
        c.set({ISO_SET: 0x38}, 20)
        c.go(ms // 2)
        c.set({ISO_SET: 0x3C}, 1500)
        assert c.store[ISO_SET] == 0x3C and c.armed() == 4, ms
        c.off()
        c.nothing_left()


def test_an_iso_turned_at_the_same_moment():
    """You turn the ISO while the mod's own command is on its way and comes in behind yours: your number counts in the end."""
    again = 0
    for ms in range(0, 60, 3):
        for n in KINDS:
            c = Cam(photos=n, lag=40, settings={EXP: M}, shutter=(2, 1))
            c.on()
            assert not c.armed() and not c.sent
            c.dial_shutter(1, 250, 0)
            c.until_sent()
            c.go(ms)
            c.set({ISO_SET: 0x38}, ms // 3)
            c.set({ISO_SET: 0x3A}, 2500)
            assert c.store[ISO_SET] == 0x3A and c.armed() == n, (ms, hex(c.store[ISO_SET]))
            again += len(c.sent) > 1
            c.honest()
            assert c.off() == "OFF" and c.store[ISO_SET] == 0x3A
            c.nothing_left()
    assert again >= 10                                                              # it did happen
    for n in KINDS:                                                                 # you turn it right after the mod has looked at the old one, at its 1st, 2nd, .. look
        twice = 0
        for k in range(1, 8):
            c = Cam(photos=n, settings={EXP: M}, shutter=(2, 1), grain=1 << 30)
            c.on()
            c.look, c.look_at = (lambda: c.sony({ISO_SET: 0x38}, True)), k
            c.dial_shutter(1, 250, 3000)
            isos = [x[2][0x951E] for x in c.sent]
            assert not c.look and isos in ([], [0x38], [0x21], [0x21, 0x38]), (n, k, isos)                # []: your own turn has armed it already
            assert c.store[ISO_SET] == 0x38 and c.armed() == n, (n, k)
            twice += len(isos) == 2                                                 # the mod's own command had the old number: it sends yours behind it
            c.off()
            c.nothing_left()
        assert twice, n
    for ms in range(0, 60, 5):                                                      # and with an OFF right behind it
        c = Cam(photos=4, lag=40)
        c.on()
        c.cover(MENU)
        c.sony({ISO_SET: 0x38}, True)
        c.go(ms)
        assert c.press_mod() == "OFF"
        c.cover(0)
        assert c.store[ISO_SET] == 0x38
        c.nothing_left()


def test_a_command_that_gets_lost():
    """The mod's command never arrives. Two seconds later the ISO is turned there and back: the mod does not touch it."""
    c = Cam(refuse=lambda n: None if n == 1 else False, settings={EXP: M}, shutter=(2, 1))
    c.on()
    c.dial_shutter(1, 250, 0)
    c.until_sent()
    c.go(100)
    c.set({ISO_SET: 0x38}, 2000)                                                    # this one arms it by itself
    assert c.armed() == 4
    c.set({ISO_SET: 0x21}, 2000)
    c.set({ISO_SET: 0x38}, 2000)
    assert c.store[ISO_SET] == 0x38 and len(c.sent) == 1 and c.armed() == 4
    c.off()
    c.nothing_left()


def test_a_level_that_was_left_over():
    """The image processor still has level 1 (12 photos) from somewhere: put back also for 4 photos and for the night choice."""
    for k in (4, "night"):
        c = Cam(photos=k)
        c.on()
        assert c.armed() == k
        c.level = 1
        c.core_put()
        c.go(3000)
        assert (c.level, c.armed()) == (0, k), (c.level, c.cap)
        c.off()
        c.nothing_left()


def test_refuses_unknown_firmware():
    """A wrong byte in any of Sony's functions: the page says ERR, nothing is changed, and the next press can try again."""
    spots = [w for w in MODF["words"][2:] if w < 0x07000000]
    assert len(spots) == 29
    for w in spots:
        c = Cam(bad=(w & ~1) - REF["libObj.so"])
        c.cover(MENU)
        assert c.press_mod() == "ERR", hex(w)
        c.go(500)
        assert not c.workers and not c.sent and not c.lab_slot(2) and any("ms_refused" in x for x in c.log), hex(w)
        assert c.press_mod() == "OFF"
        for a in (OBJ + CAP_FN, OBJ + ISO_FN):
            assert bytes(c.u.mem_read(a, 64)) == c.fresh[a]
        c.cover(0)
        assert c.screen == "" and c.shoot() == [(1, 0)]
    for site in (CAP_FN, ISO_FN):                                                   # a wrong byte at a hook: the loader itself says no
        c = Cam(bad=site)
        c.cover(MENU)
        k = bytes(c.u.mem_read(OBJ + site, 64))
        done = []
        c.job(c.ui, LOADER + TOGGLE, (RECORD,), done.append)
        c.wait(lambda: done)
        assert c.page() == "ERR" and bytes(c.u.mem_read(OBJ + site, 64)) == k and not c.workers


def test_refused_start():
    """Everything else that can go wrong at ON: ERR, and nothing is left behind."""
    for kw, tag in ((dict(thread_ok=False), "ms_nothread"), (dict(map_ok=False), "ms_nomem"), (dict(hub=False), None)):
        c = Cam(**kw)
        c.cover(MENU)
        s = c.press_mod()
        if tag is None:                                                             # an unknown draw callback: the hub is put in front of it
            assert "ON" in s
            continue
        assert s == "ERR" and any(tag in x for x in c.log), (kw, s, c.log)
        c.thread_ok = c.map_ok = True
        c.go(500)
        assert c.press_mod() == "OFF"
        c.cover(0)
        c.nothing_left()
        assert "ON" in c.on() and c.armed() == 4                                    # and the next try works
        c.off()
        c.nothing_left()
    for off, v in ((0x7FC, 0x77), (0x9B0, 9), (0x7E4, 5)):                          # the image processor's memory does not look right
        c = Cam()
        c.put_word(PAGES + off, v)
        c.cover(MENU)
        assert c.press_mod() == "ERR" and any("ms_strange" in x for x in c.log)
        assert c.press_mod() == "OFF" and not c.workers and not any(c.mapped.values())


def test_recipe_lab_is_on():
    """Recipe Lab's jump stands at EventManager::push: that is no reason to refuse."""
    c = Cam()
    c.u.mem_write(OBJ + 0x863F88, bytes.fromhex("dff804f000bf00bf"))
    assert "ON" in c.on() and c.armed() == 4
    c.off()
    c.nothing_left()


def test_off_at_any_moment():
    """OFF during a set of 4 or 12 photos, in the middle of ON, with the finger on the button, right after a change."""
    for n in KINDS:
        for ms in list(range(0, 1700, 90)):
            c = Cam(photos=n)
            c.on()
            c.half()
            c.go(200)
            c.full()
            c.go(ms)
            c.release()
            s = c.press_mod()
            assert s == "OFF" and c.took < 6500, (n, ms, s, c.took)
            c.wait(lambda: not c.shooting)
            c.go(300)
            c.nothing_left()
            assert c.shoot() == [(1, 0)]
    for ms in range(0, 700, 29):
        c = Cam()
        c.cover(MENU)
        c.press_mod()
        c.go(ms)
        assert c.press_mod() == "OFF"
        c.cover(0)
        c.nothing_left()
        assert c.shoot() == [(1, 0)]
    for ms in range(0, 400, 37):
        c = Cam(settings={EXP: M})
        c.on()
        c.dial_shutter(2, 1, ms)
        assert c.press_mod() == "OFF"
        c.nothing_left()
    for lag in (8, 40, 100):                                                        # Sony's own command, already changed, is on its way
        for ms in range(0, 120, 7):
            c = Cam(photos=12, settings={FORMAT: RAW}, lag=lag)
            c.on()
            c.set({FORMAT: JPEG, ISO_SET: 0x38}, ms)
            assert c.press_mod() == "OFF"
            c.go(500)
            c.nothing_left()


def test_off_from_playback():
    """The menu was opened from playback: the image processor is not in live view. OFF still works."""
    for n in KINDS:
        c = Cam(photos=n)
        c.on()
        c.cover(PLAY)
        c.walk(0)
        c.go(1000)
        c.cover(MENU)
        assert c.press_mod() == "OFF" and c.took < 3500, c.took
        c.walk(2)
        c.cover(0)
        c.nothing_left()


def test_off_during_a_long_set():
    """12 photos of 0.7 s: OFF does not hang, and nothing is left behind however long the set still takes."""
    c = Cam(photos=12, shutter=(7, 10), settings={EXP: M})
    c.on()
    c.half()
    c.go(200)
    c.full()
    c.go(500)
    s = c.press_mod()
    assert c.took < 6500
    c.release()
    if s == "OFF":
        c.wait(lambda: not c.shooting)
        c.go(500)
        c.nothing_left()
    assert c.shoot(wait=1000) == [(1, 0)]


def test_off_that_cannot_work():
    """The camera takes no command (here: none at all): the page says ERR and what to do, and the next press is an OFF again."""
    c = Cam()
    c.on()
    assert c.armed() == 4
    c.refuse = lambda n: None
    c.cover(MENU)
    assert c.press_mod() == "ERR" and c.listed() == "Multi Shot: press OFF again" and c.took < 7000, (c.listed(), c.took)
    assert all(t.ctx is None and not t.jobs for t in c.workers)
    for a in (OBJ + CAP_FN, OBJ + ISO_FN):
        assert bytes(c.u.mem_read(a, 64)) == c.fresh[a]                             # Sony's bytes are back all the same
    assert c.press_mod() == "ERR" and c.listed() == "Multi Shot: press OFF again"
    c.refuse = lambda n: False
    assert c.press_mod() == "OFF" and c.listed() == "Multi Shot"
    c.cover(0)
    c.nothing_left()
    assert "ON" in c.on() and c.armed() == 4
    c.off()
    c.nothing_left()


def test_a_thread_that_does_not_get_a_turn():
    """The mod's thread stands still for 9 s in the middle of an OFF. The page says ERR and the next press works."""
    c = Cam()
    c.on()
    c.cover(MENU)
    c.workers[0].wake = c.now + 9000
    assert c.press_mod() == "ERR" and c.listed() == "Multi Shot: press OFF again" and c.took < 7000
    c.go(4000)
    assert c.workers[0].ctx is None and not c.armed()
    assert c.press_mod() == "OFF" and c.listed() == "Multi Shot"
    c.cover(0)
    c.nothing_left()
    c = Cam()                                                                       # the same with a loader that cannot say ERR: OFF, then ON
    c.on()
    c.cover(MENU)
    c.u.mem_write(RECORD, b"Multi_Shot")
    c.workers[0].wake = c.now + 9000
    assert c.press_mod() == "OFF" and any("ms_off_busy" in x for x in c.log)
    c.u.mem_write(RECORD, b"Multi Shot")
    assert "ON" in c.press_mod() and len(c.workers) == 2
    c.cover(0, 4000)
    assert c.workers[0].ctx is None and not c.workers[0].jobs and c.workers[1].ctx     # the old thread went when it saw the new one
    assert c.armed() == 4 and c.shoot() == [(4, 0)]
    c.mapped = {0: True, 1: True}
    c.off()
    c.nothing_left()
    c = Cam()                                                                       # and OFF without an ON behind it: the thread ends by itself
    c.on()
    c.cover(MENU)
    c.u.mem_write(RECORD, b"Multi_Shot")
    c.workers[0].wake = c.now + 9000
    assert c.press_mod() == "OFF" and any("ms_off_busy" in x for x in c.log)
    c.go(8000)
    assert c.workers[0].ctx is None and not c.workers[0].jobs


def test_on_and_off_many_times():
    c = Cam()
    for i in range(12):
        c.photos = KINDS[i % 3]
        assert "ON" in c.on() and c.armed() == c.photos and c.shoot() == [(COUNT[c.photos], 0)]
        assert c.off() == "OFF"
        c.nothing_left()
    assert len(c.workers) == 12


def test_power_switch_and_battery():
    """Power off and on: Sony sends all settings anew. Without the mod (battery out) the camera starts with Sony's values."""
    c = Cam(photos=12)
    c.on()
    for _ in range(3):
        c.walk(0)                                                                   # asleep
        k = len(c.sent)
        c.go(5000)
        assert len(c.sent) == k
        c.cap = c.level = 0                                                         # the image processor starts anew
        c.walk(2)
        c.sony({}, True)
        c.go(1500)
        assert c.armed() == 12 and c.shoot() == [(12, 0)]
    assert c.store == {**NORMAL}                                                    # nothing in Sony's store was ever changed
    c.off()
    c.nothing_left()


def test_quiet():
    """What it costs while nothing happens: no log lines, no commands, and few system calls."""
    c = Cam()
    c.on()
    c.go(8000)
    k, n, e = len(c.log), len(c.sent), sum(c.syscalls.values())
    c.go(10000)
    assert len(c.log) == k and len(c.sent) == n
    per_s = (sum(c.syscalls.values()) - e) / 10
    assert per_s <= 32, per_s                                                       # sleep, clock and the shutter speed, 10 times a second
    c.cover(PLAY, 3000)
    e = sum(c.syscalls.values())
    c.go(10000)
    assert (sum(c.syscalls.values()) - e) / 10 <= 17                                # and 5 times in menus and playback
    c.cover(0)
    for i in range(400):                                                            # the log does not grow without end
        c.set({DRIVE: CONT if i % 2 == 0 else SINGLE}, 60)
    assert len(c.log) <= 101
    c.off()
    c.nothing_left()


def test_lines_fit():
    src = (HERE / "incam_stack.c").read_text()
    body = re.search(r"static const char LINES\[\] =(.*?);\n", src, re.S).group(1)
    body = re.sub(r"/\*.*?\*/", "", body)
    lines = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', body)).split("\\0")
    names = re.findall(r"[A-Z]_[A-Z_0-9]+", re.search(r"enum \{ (R_OK.*?)\};", src, re.S).group(1))
    assert names[-1] == "L_N" and len(lines) == len(names) - 1 + 1 and lines[-1] == ""
    for s in lines:
        assert len(s) <= 38 and all(ch in GLYPHS.values() for ch in s), s
    assert lines[names.index("R_BUSY_SHOT") + 3] == "NOT NOW: PRE-CAPTURE IS RUNNING" and lines[names.index("L_ACTIVE_12")] == T12


def play(seed, grain):
    """A user who does anything at any time. Whatever happens: never several photos in RAW, burst, with Shot Lab ..., the right number as soon
    as the camera has had a moment, and nothing left after OFF."""
    r = random.Random(seed)
    c = Cam(photos=r.choice(KINDS), seed=seed, grain=grain, lag=r.choice((1, 8, 40)), half_ok=r.random() < .7, late=r.choice((0, 0, 30)))
    changes = [{FORMAT: JPEG}, {FORMAT: JPEG}, {FORMAT: BOTH}, {DRIVE: SINGLE}, {DRIVE: SINGLE}, {DRIVE: 0x65}, {DRIVE: CONT}, {HDR: 0x11C}, {HDR: 0x11D},
               {PROFILE: 0x50C}, {PROFILE: 0x50D}, {EFFECT: 0x279}, {EFFECT: 0x27A}, {DRO: 0x113}, {DRO: 0x114}, {SILENT: 0x450}, {SILENT: 0x451},
               {EXP: P}, {EXP: M}, {EXP: AV}, {EXP: 0xF6}, {ISO_SET: 0x21}, {ISO_SET: 0x38}, {ISO_SET: 0x40}, {ISO_SET: 0x29}, {0x972B: 0x22B}, {0x972B: 0x22C}]
    on = lab = False
    who, iso = 0, c.store[ISO_SET]
    for _ in range(r.randrange(12, 26)):
        k = r.randrange(12)
        if k <= 2:
            new = r.choice(changes)
            iso = new.get(ISO_SET, iso)
            c.set(new, r.choice((5, 60, 300, 900, 1600)))
        elif k == 3:
            c.dial_shutter(*r.choice(((1, 250), (1, 250), (1, 30), (2, 1), (4, 10))), ms=r.choice((5, 100, 1600)))
        elif k <= 5:
            c.cover(MENU, r.choice((5, 200)))
            c.photos = r.choice(KINDS) if not on else c.photos
            s = c.press_mod()
            on = not on
            assert ("ON" in s) if on else s == "OFF", s
            if not on:
                c.cover(0)
                c.nothing_left(cap=c.cap if c.cap not in (MULTI, NIGHT) else 0)
            c.cover(0, r.choice((5, 200, 1500)))
        elif k == 6 and c.main_hub():
            lab = not lab
            c.shot_lab(lab)
            c.go(r.choice((5, 100, 1500)))
        elif k == 7 and c.lab_page() and c.owner() in (0, 2, 4):
            who = r.choice((0, 0, 2, 4))
            c.claim(who)
            c.go(r.choice((5, 100, 1500)))
        elif k == 8:
            c.half()
            c.go(r.choice((5, 100, 400)))
            c.release()
        else:
            wait = r.choice((0, 50, 1700))
            c.go(wait)
            st, n = dict(c.store), len(c.taken)
            fits = (on and not lab and c.owner() in (0, 3) and st[FORMAT] == JPEG and st[DRIVE] in (SINGLE, 0x65) and st[HDR] == 0x11C and
                    P <= st[EXP] <= M and st[0x972B] == 0x22B and st[PROFILE] == 0x50C and st[EFFECT] == 0x279 and
                    st[DRO] == 0x113 and st[SILENT] == 0x450 and not 0x22 <= st[ISO_SET] <= 0x2B and c.shutter[0] * 2 <= c.shutter[1])
            c.shoot(half=r.choice((10, 150, 300)), hold=r.choice((20, 400)), wait=r.choice((0, 300)))
            if wait == 1700:
                assert c.store[ISO_SET] == iso, (hex(c.store[ISO_SET]), hex(iso))
            for x in c.taken[n:]:
                assert x["n"] == 1 or x["fmt"] == 0, "several photos with RAW"
                if wait == 1700 and x is c.taken[n]:
                    assert x["n"] == (COUNT[c.photos] if fits else 1), (fits, x, c.screen)
                    assert not (x["slow"] and x["n"] > 1)
    if on:
        c.cover(MENU)
        assert c.press_mod() == "OFF"
        c.cover(0)
        c.nothing_left(cap=c.cap if c.cap not in (MULTI, NIGHT) else 0)
    assert c.store[ISO_SET] == iso
    c.honest()
    return c


def test_random_users_1():
    for s in range(0, 250):
        play(s, 0)


def test_random_users_2():
    for s in range(1000, 1250):
        play(s, 0)


def test_random_users_interrupted_1():
    for s in range(2000, 2060):
        play(s, 300)


def test_random_users_interrupted_2():
    for s in range(3000, 3040):
        play(s, 60)


if __name__ == "__main__":
    import time
    names = sys.argv[1:] or [n for n in list(globals()) if n.startswith("test_")]
    failed = 0
    for n in names:
        t = time.time()
        try:
            globals()[n]()
            print(f"ok   {n}  {time.time() - t:.1f} s", flush=True)
        except Exception as e:
            failed += 1
            tb = e.__traceback__
            where = []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    where.append(tb.tb_lineno)
                tb = tb.tb_next
            print(f"FAIL {n}  line {where}: {type(e).__name__} {str(e)[:600]}", flush=True)
    print(f"{len(names) - failed} of {len(names)} tests passed")
    sys.exit(bool(failed))
