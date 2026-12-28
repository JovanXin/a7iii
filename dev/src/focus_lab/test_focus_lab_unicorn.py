#!/usr/bin/env python3
"""Runs the finished FocusLab.mod (ARM code, as packed) against the real 4.04 libraries and a simulated camera and lens.

The simulated lens follows the camera core as read in the 4.04 file: a step moves it by coef * unit / 1024 (times 1.2 or
1.25 for some lenses), its position falls towards infinity, focus steps are refused in every AF mode and with the lens's
own switch on MF, and Sony's model shows the distance in MF only. FW_LIB = folder with libObj.so and viewUnified2.so.
"""
import heapq
import math
import os
import pathlib
import re
import struct
import sys

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_MODE_THUMB, Uc
from unicorn import arm_const as A

HERE = pathlib.Path(__file__).resolve().parent
LIB = pathlib.Path(os.environ["FW_LIB"])
OBJ, VU = 0x09000000, 0x18000000                         # where the libraries sit here
REF = {"libObj.so": 0x062C0000, "viewUnified2.so": 0x1436C000}
LIVE = {"libObj.so": OBJ, "viewUnified2.so": VU}
CODE, HEAP, UI_SP, WK_SP, PAGES, HALT = 0x50000000, 0x51000000, 0x52100000, 0x52200000, 0x53000000, 0x5F000000
UI_TP, WK_TP = 0x40001000, 0x40002000
KEYTAB, WORD, STUB, GE, REC = HEAP + 0x10000, HEAP + 0x30000, HEAP + 0x31000, HEAP + 0x32000, HEAP + 0x33000
COEF = [36, 96, 256, 675, 1783, 4702, 12413, 32768]
R = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(13)]
SP, LR, PC, TP = A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC, A.UC_ARM_REG_C13_C0_3
C1, C1B, C2, C3, TRASH = 0x150102E0, 0x150103A0, 0x150103B0, 0x150103E0, 0x15010100
S1, S2, POWER = 0x15010020, 0x15010030, 0x15010010
KEYS = [0x15010440, POWER, S1, S2, TRASH, C1, C1B, C2, C3]
PAINT_N, LENS_SWITCH = 0x12F3430, 0x913
AF = {1: 0x138, 2: 0x139, 3: 0x13A, 4: 0x13B, 5: 0x13C, 6: 0x13D, 7: 0x408, 8: 0xB47}
MENU, PLAYBACK, FN = 2, 0x10, 0x08000000
PAGE = [0x430E, 0x4307, 0x4339, 0x4312, 0x3869]
FP_CORE = bytes.fromhex("c4f898001b78c4f8a00084f89d306b6bc4f8b030ab6bc4f8")


def segments(name):
    raw = (LIB / name).read_bytes()
    with open(LIB / name, "rb") as f:
        return [(p["p_vaddr"], raw[p["p_offset"]:p["p_offset"] + p["p_filesz"]]) for p in ELFFile(f).iter_segments() if p["p_type"] == "PT_LOAD"]


SEGS = {OBJ: segments("libObj.so"), VU: segments("viewUnified2.so")}


def lib(base, a, n):
    return next(b[a - v:a - v + n] for v, b in SEGS[base] if v <= a < v + len(b))


def parse_mod(raw):
    magic, ver, flags, name, csz, _, bss, on, off, nh = struct.unpack_from("<III32sIIIIII", raw)
    assert magic == 0x444F4D53 and ver == 2 and nh == 0, "this mod must not hook anything"
    code, pos = bytearray(raw[68:68 + csz]), 68 + csz
    m, nlib, nrel = struct.unpack_from("<IHH", raw, pos)
    assert m == 0x31434C52
    pos, libs = pos + 8, []
    for _ in range(nlib):
        lo, = struct.unpack_from("<I", raw, pos)
        n = raw[pos + 8:pos + 32].split(b"\0")[0].decode()
        assert lo == REF[n]
        libs.append(LIVE[n] - lo)
        pos += 32
    for _ in range(nrel):
        e, = struct.unpack_from("<I", raw, pos)
        pos, o = pos + 4, e & 0xFFFFFF
        struct.pack_into("<I", code, o, (struct.unpack_from("<I", code, o)[0] + libs[e >> 24]) & 0xFFFFFFFF)
    return dict(name=name.split(b"\0")[0].decode(), code=code, bss=bss, tail=raw[pos:])


MODF = parse_mod((HERE / "build/FocusLab.mod").read_bytes())
SRC = (HERE / "focus_lab.c").read_text()
with open(HERE / "build/focus_lab.elf", "rb") as _f:
    SYMS = {s.name: s["st_value"] for s in ELFFile(_f).get_section_by_name(".symtab").iter_symbols()}


def fields():
    """Offsets of struct fl_state, from the C source."""
    out, off = {}, 0
    body = re.search(r"struct fl_state \{(.*?)\n\};", SRC, re.S)[1]
    for typ, names in re.findall(r"^\s*(uint8_t|uint32_t|int32_t|char)\s+([^;]+);", body, re.M):
        for n in names.split(","):
            name, _, dim = n.strip().partition("[")
            size = 1 if typ in ("uint8_t", "char") else 4
            off = (off + size - 1) // size * size
            out[name], off = off, off + size * (int(dim.rstrip("]")) if dim else 1)
    return out


F = fields()


def rotated(x):
    """The immediate of an ARM add."""
    r = (x >> 8 & 15) * 2
    return ((x & 255) >> r | (x & 255) << (32 - r)) & 0xFFFFFFFF


class Cam:
    """The mod plus a simulated camera, lens and user. Time runs in milliseconds."""

    def __init__(self, cfg=(), f=50, fno=560, near=9000, far=1000, pos=5000, unit=40, gain=1.0, mfd=450.0, speed=8.0, af=2, rev=False,
                 marked=True, stop_at=0, lens_mf=False, apsc=0, no_dist=False, lose=(), refuse_at=None, coarse=0, dead=False, spoil=None,
                 view=0, rec=0, flicker=0, mode_rc=0, stuck_in_af=False, no_thread=False):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)                                  # VFPv4 like the camera's A5, switched on
        u.reg_write(A.UC_ARM_REG_C1_C0_2, u.reg_read(A.UC_ARM_REG_C1_C0_2) | 0xF << 20)
        u.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
        for base, size in ((CODE, 0x100000), (HEAP, 0x100000), (UI_SP - 0x10000, 0x10000), (WK_SP - 0x10000, 0x10000), (PAGES, 0x10000), (HALT, 0x1000)):
            u.mem_map(base, size)
        for base in (OBJ, VU):
            u.mem_map(base, 0x1800000)
            for v, b in SEGS[base]:
                u.mem_write(base + v, b)
        self.base = CODE + 0x100
        u.mem_write(self.base, bytes(MODF["code"]))
        self.st = self.base + ((len(MODF["code"]) + 3) & ~3)
        self.now, self.q, self.n, self.log, self.cmds, self.posts = 5000, [], 0, [], [], 0
        self.f, self.fno, self.near, self.far, self.pos, self.unit, self.gain = f, fno, near, far, float(pos), unit, gain
        self.goal, self.mfd, self.speed, self.rev, self.stop_at, self.marked = float(pos), mfd, speed, rev, stop_at, marked
        self.af, self.act, self.set, self.lens_mf, self.apsc, self.no_dist = af or 1, 2 if af else 1, 2 if af else 1, lens_mf, apsc, no_dist
        self.lose, self.refuse_at, self.coarse, self.dead, self.mode_cmds, self.steps = set(lose), refuse_at, coarse, dead, 0, 0
        self.flicker, self.mode_rc, self.stuck_in_af, self.no_thread, self.silent = flicker, mode_rc, stuck_in_af, no_thread, False
        self.lists, self.objs, self.pars, self.inh, self.rects, self.scene, self.maxrect = {}, {}, {}, [], [], 0, 0
        self.pages, self.maps, self.allocs, self.thread, self.sleep, self.worker_ctx, self.wake = 0, 0, 0, None, None, None, 0
        u.mem_write(OBJ + 0x13288B8, struct.pack("<I", 0x12340))
        for i, ident in enumerate(KEYS):                                             # Sony's button table: two listeners, the second is it
            u.mem_write(KEYTAB + 0x400 + 0x44 * i, struct.pack("<6I", i, ident, 0, ident, 0, 0))
        u.mem_write(KEYTAB + 0x9C, struct.pack("<I", KEYTAB + 0x100))
        u.mem_write(KEYTAB + 0x100, struct.pack("<13I", KEYTAB + 0x200, 0, 0, 0, 0, 1, *[0] * 7))
        u.mem_write(KEYTAB + 0x200, struct.pack("<13I", 0, 0, 0, 0, 0, 3, 0, 0, 0, 0, len(KEYS), KEYTAB + 0x400, 0))
        u.mem_write(OBJ + 0x1328D04, struct.pack("<I", KEYTAB))
        u.mem_write(VU + 0x8E8C88, struct.pack("<I", WORD))
        self.view(view)
        self.page(4, 0x99C, FP_CORE)
        self.page(2, 0xE28, struct.pack("<I", 2))
        self.page(3, 0x2AD, bytes([rec]))
        self.report()
        u.mem_write(REC, b"Focus Lab".ljust(0x8C, b"\0") + struct.pack("<4B4I", 2, 1, 0, 0, 0, len(MODF["code"]), 0, self.base))
        self.stubs()
        if spoil:
            u.mem_write(spoil, bytes([u.mem_read(spoil, 1)[0] ^ 1]))
        u.hook_add(UC_HOOK_INTR, self.svc)
        u.hook_add(UC_HOOK_MEM_INVALID, self.bad)
        for i, v in enumerate(cfg):
            u.mem_write(self.st + i, bytes([v]))

    # ---- memory
    def get(self, name):
        return struct.unpack("<I", self.u.mem_read(self.st + F[name], 4))[0]

    def msg(self):
        """The last message, shown or not any more."""
        return bytes(self.u.mem_read(self.st + F["msg"], 36)).split(b"\0")[0].decode()

    def page(self, i, off, b):
        self.u.mem_write(PAGES + 0x1000 * i + off, b)

    def view(self, w, page=0):
        self.u.mem_write(WORD, struct.pack("<I", w))
        self.u.mem_write(WORD + 0x11, bytes([page]))

    def key(self, ident, down):
        self.u.mem_write(KEYTAB + 0x414 + 0x44 * KEYS.index(ident), struct.pack("<I", int(down)))

    def bad(self, u, access, addr, size, value, ud):
        raise AssertionError(f"bad memory access at {addr:#x}, pc {u.reg_read(PC):#x}")

    # ---- the lens
    def dist(self):
        p = round(self.pos)
        if self.no_dist:
            return 0
        if p <= self.far:
            return -1
        d = self.mfd * (self.near - self.far) / (p - self.far)
        if self.coarse:
            d = 1000 * 2 ** (round(math.log2(d / 1000) * self.coarse) / self.coarse)
        return -1 if d > 999999 else int(d)

    def report(self):
        self.page(0, 0xA18, struct.pack("<H", round(self.pos) + (self.flicker and self.now // 16 % 2)))
        self.page(0, 0xA34, struct.pack("<H", self.unit))
        self.page(0, 0xA44, struct.pack("<II", self.near if self.marked else 0, self.far if self.marked else 0))
        self.page(1, 0xD60, struct.pack("<iBB", self.dist(), 0, 0 if self.no_dist else 1))

    def lens(self):
        if self.pos != self.goal or self.flicker:
            self.pos += max(-self.speed, min(self.speed, self.goal - self.pos))
            self.report()

    # ---- Sony's functions
    def stubs(self):
        u = self.u
        arm = {0x100A54: self.f_new, 0x10303C: self.f_msg, 0x102FD4: self.f_msg0, 0x102838: self.f_unmsg, 0x104E18: self.f_add,
               0x102FE0: self.f_relay, 0x103B94: lambda r: self.f_par(r, "i"), 0x102190: self.f_unpar, 0x106454: lambda r: self.f_par(r, "u"),
               0x100AEC: self.f_unpar, 0x103764: lambda r: self.f_send(r, True), 0x100A98: lambda r: self.f_send(r, False),
               0x10430C: self.f_thread, 0x101D7C: lambda r: 0, 0x105E8C: self.f_inh, 0x10598C: lambda r: HEAP + 0x500,
               0x103194: lambda r: HEAP + 0x504, 0x102804: lambda r: bool(self.inh), 0x103C90: self.f_words}
        h1, h2 = struct.unpack("<HH", lib(OBJ, 0x3AC566, 4))                          # the handle getter's tail call
        s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
        tail = ((s << 24) | ((1 ^ j1 ^ s) << 23) | ((1 ^ j2 ^ s) << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)) - (s << 25)
        thumb = {0x3AC566 + 4 + tail: lambda r: 0xCA3E8A, 0x5E1078: lambda r: GE, 0x60DFB0: lambda r: HEAP + 0x600,
                 0x611FB4: lambda r: 0, 0x6120E8: lambda r: self.f_scene(1), 0x61211E: lambda r: self.f_scene(-1), 0x812344: self.f_rect}
        self.fn, self.whole = {}, set()
        for a, f in arm.items():
            u.mem_write(OBJ + a, bytes.fromhex("1eff2fe1"))
            self.fn[OBJ + a] = f
        for a, f in thumb.items():
            u.mem_write(OBJ + a, b"\x70\x47")
            self.fn[OBJ + a] = f
        for a, f in {OBJ + 0x8629DC: self.f_ev, OBJ + 0x863F88: self.f_push, VU + 0x161814: self.f_find, VU + 0x161754: self.f_find,
                     VU + 0x2BB3B8: lambda r: self.apsc}.items():                   # the mod checks these bytes: leave them
            self.fn[a] = f
            self.whole.add(a)
        for i, (a, f) in enumerate(((0x15D230, self.f_list), (0x15CB30, self.f_unlist), (0x15DFF0, self.f_model))):
            w = struct.unpack("<3I", lib(VU, a, 12))                                # jump table entries: use their slots
            u.mem_write(VU + a + 8 + rotated(w[0]) + rotated(w[1]) + (w[2] & 0xFFF), struct.pack("<I", STUB + 4 * i | 1))
            u.mem_write(STUB + 4 * i, b"\x70\x47")
            self.fn[STUB + 4 * i] = f
        for a in self.fn:
            u.hook_add(UC_HOOK_CODE, self.code, begin=a, end=a)

    def code(self, u, addr, size, ud):
        v = self.fn[addr]([u.reg_read(x) for x in R[:4]])
        u.reg_write(R[0], (v or 0) & 0xFFFFFFFF)
        if addr in self.whole:
            u.reg_write(PC, u.reg_read(LR))

    def f_new(self, r):
        self.allocs += 1
        return HEAP + 0x40000 + 32 * (self.allocs % 64)

    def f_ev(self, r):
        self.u.mem_write(r[0], struct.pack("<IIBB", 0, r[1], r[2] & 255, r[3] & 255))

    def f_push(self, r):
        assert r[0] == 0x12340 and r[2] == 1 and self.u.reg_read(TP) == WK_TP
        assert struct.unpack("<IIBB", self.u.mem_read(r[1], 10))[1:] == (0x150701A0, 4, 1), "the mod must never imitate a button"
        self.posts += 1

    def f_list(self, r):
        assert self.u.reg_read(TP) == UI_TP, "Sony's model asked from the wrong thread"
        self.lists[r[0]] = {}

    def f_unlist(self, r):
        del self.lists[r[0]]

    def f_model(self, r):
        assert bytes(self.u.mem_read(r[0], 6)) == b"@M00B\0" and r[3] == 0
        d = self.dist() if self.act == 1 else 0
        self.lists[r[2]] = {0x34: {0x27E: self.fno > 0, 0x1B5: self.fno or 0xFFFF}, 0x8F: {0x3CE: round(self.f * 10), 0x3CF: 10},
                            0x0E: {0x126: self.act, 0x125: self.set, 0x128: self.af}, 0x73: {0x30C: int(self.no_dist)},
                            0x04: {0x10A: d & 0xFFFFFFFF, 0x1A1: d < 0}}[r[1]]
        return 1

    def f_find(self, r):
        v = self.lists[r[0]].get(r[1])
        if v is None:
            return 0
        self.u.mem_write(HEAP + 0x700, struct.pack("<5I", 0, 0, 0, 0, int(v)))
        return HEAP + 0x700

    def blocked(self):
        return ([LENS_SWITCH] if self.lens_mf else []) + ([0x9CB] if (self.act != 1 and self.af != 6) or self.stuck_in_af else [])

    def f_inh(self, r):
        assert r[0] == 0x346 and r[2] == 1 and self.objs[r[1]] == "reply"
        self.inh = self.blocked()

    def f_words(self, r):
        w = [1] + [0] * 192
        for c in self.inh:
            w[c >> 5] |= 1 << (c & 31)
        self.u.mem_write(HEAP + 0x800, struct.pack("<193I", *w))
        return HEAP + 0x800

    def f_msg(self, r):
        assert r[0] not in self.objs and r[1] == 0x3100
        self.objs[r[0]] = dict(id=r[2], par={}, relay=None)

    def f_msg0(self, r):
        assert r[0] not in self.objs
        self.objs[r[0]] = "reply"

    def f_unmsg(self, r):
        del self.objs[r[0]]

    def f_par(self, r, t):
        assert r[0] not in self.pars
        self.pars[r[0]] = (t, r[1])

    def f_unpar(self, r):
        del self.pars[r[0]]

    def f_add(self, r):
        self.objs[r[0]]["par"][r[1]] = self.pars[r[2]]

    def f_relay(self, r):
        assert r[1] == 1 and self.pars[r[2]][0] == "u"
        self.objs[r[0]]["relay"] = self.pars[r[2]][1]

    def f_thread(self, r):
        if self.no_thread:
            return 11
        self.thread = r[2]
        self.u.mem_write(r[0], struct.pack("<I", 77))

    def f_scene(self, d):
        self.scene += d

    def f_rect(self, r):
        x, y, w, h = struct.unpack("<4h", self.u.mem_read(r[2], 8))
        assert self.scene == 1 and x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 640 and y + h <= 480, (x, y, w, h)
        self.rects.append((x, y, w, h, bytes(self.u.mem_read(r[1], 4))))

    def f_send(self, r, sync):
        assert r[0] == 0xCA3E8A and self.u.reg_read(TP) == WK_TP and (not sync or self.objs[r[2]] == "reply")
        m = self.objs[r[1]]
        assert m["relay"] and all(t == "i" for t, _ in m["par"].values())
        p = {k: v for k, (_, v) in m["par"].items()}
        self.cmds.append((self.now, m["id"], p))
        if m["id"] == 0x7564:
            assert not sync and list(p) == [0x95DF] and p[0x95DF] in (0x137, *AF.values())
            self.mode_cmds += 1
            if self.mode_rc == 0xA000:
                return self.mode_rc
            if self.mode_cmds not in self.lose:
                self.at(120, self.set_mode, p[0x95DF])
            return self.mode_rc                                                                    # -1: busy with an earlier one, and does it all the same
        assert m["id"] == 0x650A and sync and set(p) == {0x95DE, 0x95DD} and p[0x95DE] in (0x135, 0x136) and 1 <= p[0x95DD] <= 7
        self.steps += 1
        if self.blocked() or (self.refuse_at is not None and self.steps >= self.refuse_at):
            return 0xA000
        if not self.dead:
            d = ((COEF[p[0x95DD]] * self.unit + 0x200) >> 10) * self.gain * (1 if p[0x95DE] == 0x135 else -1) * (-1 if self.rev else 1)
            self.goal = float(max(self.stop_at, min(0x7FFF, self.near + 60, round(self.goal + d))))
        return 0

    def set_mode(self, v):
        self.act = self.set = 1 if v == 0x137 else 2
        if v != 0x137:
            self.af = {b: a for a, b in AF.items()}[v]

    # ---- time and threads
    def at(self, ms, f, *a):
        self.n += 1
        heapq.heappush(self.q, (self.now + ms, self.n, f, a))

    def svc(self, u, intno, ud):
        nr, a, v = u.reg_read(R[7]), [u.reg_read(x) for x in R[:6]], 0
        if nr == 263:
            u.mem_write(a[1], struct.pack("<II", self.now // 1000, self.now % 1000 * 1000000))
        elif nr == 162:
            sec, ns = struct.unpack("<II", u.mem_read(a[0], 8))
            self.sleep = max(1, sec * 1000 + ns // 1000000)
            u.reg_write(R[0], 0)
            u.emu_stop()
            return
        elif nr == 5:
            assert (bytes(u.mem_read(a[0], 40)).split(b"\0")[0], a[1]) in ((b"/dev/mem", 0x80000), (b"/tmp_bt/mods/focus_lab.log", 0x441))
            v = 9
        elif nr == 4:
            self.log.append(bytes(u.mem_read(a[1], a[2])).decode().strip())
        elif nr == 192:
            if a[4] == 9:
                assert a[2] == 1 and a[3] == 1, "camera memory must be mapped read only"
                v = PAGES + 0x1000 * PAGE.index(a[5])
                self.maps += 1
            else:                                                                   # the two pages of the draw hub
                v = HEAP + 0x80000 + 0x1000 * self.pages
                self.pages += 1
        elif nr == 91:
            self.maps -= 1
        elif nr == 144:
            v = 0 if any(lo <= a[0] and a[0] + a[1] <= hi + 1 for lo, hi, _ in u.mem_regions()) else -12 & 0xFFFFFFFF
        else:
            assert nr in (6, 0x0F0002, 125), nr
        u.reg_write(R[0], v)

    def run(self, pc):
        self.sleep = None
        self.u.emu_start(pc | 1, HALT, count=5000000)
        return self.sleep

    def advance(self, ms):
        for _ in range(ms):
            self.now += 1
            while self.q and self.q[0][0] <= self.now:
                _, _, f, a = heapq.heappop(self.q)
                f(*a)
            self.lens()

    def call(self, pc, *args, r4=0):
        """Run one function to its end on Sony's UI thread; the worker goes on while it sleeps."""
        u, ctx = self.u, self.u.context_save()
        for i, v in enumerate(args):
            u.reg_write(R[i], v)
        for reg, v in ((R[4], r4), (TP, UI_TP), (SP, UI_SP), (LR, HALT | 1)):
            u.reg_write(reg, v)
        while (ms := self.run(pc & ~1)) is not None:
            pc, mine = u.reg_read(PC), u.context_save()
            self.step_worker(ms)
            u.context_restore(mine)
        assert u.reg_read(PC) & ~1 == HALT
        u.context_restore(ctx)

    def step_worker(self, ms):
        end, u = self.now + ms, self.u
        while self.worker_ctx is not None and self.wake <= end:
            self.advance(max(0, self.wake - self.now))
            u.context_restore(self.worker_ctx)
            nap = self.run(self.worker_pc)
            if nap is None:
                assert u.reg_read(PC) & ~1 == HALT
                self.worker_ctx = None
                break
            self.worker_pc, self.worker_ctx, self.wake = u.reg_read(PC), u.context_save(), self.now + nap
        self.advance(max(0, end - self.now))

    def on(self):
        self.call(self.base + SYMS["fl_on"], 1, 1, r4=REC)
        if self.thread:
            u = self.u
            for reg, v in ((TP, WK_TP), (SP, WK_SP), (LR, HALT | 1)):
                u.reg_write(reg, v)
            self.worker_pc, self.worker_ctx, self.wake = self.thread & ~1, u.context_save(), self.now
        return self

    def off(self):
        self.call(self.base + SYMS["fl_off"], 0)
        assert self.worker_ctx is None and not self.objs and not self.pars and not self.lists
        assert not self.maps and "fl_off 00000000" in self.log and not self.place(), self.log[-3:]
        self.draw()
        assert not self.rects

    def place(self):
        """This mod's entry in the shared drawing hub: the second of the two pages made here (slots after magic and prev_cb)."""
        return struct.unpack("<I", self.u.mem_read(HEAP + 0x81000 + 8 + 4 * 1, 4))[0] if self.pages == 2 else 0

    def owner(self, who=None):                                                       # the word "who moves the lens" in our mods' page
        at = HEAP + 0x81000 + 0x800
        if who is not None:
            self.u.mem_write(at, struct.pack("<I", who))
        return struct.unpack("<I", self.u.mem_read(at, 4))[0]

    def go(self, ms):
        for _ in range(ms // 10):
            self.step_worker(10)
            n, = self.u.mem_read(OBJ + PAINT_N, 1)
            if n and not self.silent:                                               # Sony repaints everything
                self.u.mem_write(OBJ + PAINT_N, bytes([n - 1]))
                self.draw()
        return self

    def draw(self):
        """Sony's end-of-frame callback, through the real dispatcher pages that lab_hub.h builds."""
        self.rects = []
        cb, = struct.unpack("<I", self.u.mem_read(GE + 0x22C, 4))
        if cb:
            self.call(cb, GE)
        assert self.scene == 0
        self.maxrect = max(self.maxrect, len(self.rects))

    def press(self, ident, ms=80, then=0):
        self.key(ident, 1)
        self.go(ms)
        self.key(ident, 0)
        return self.go(then) if then else self

    def numbers(self):
        """The three texts, from the mod's own function."""
        buf = HEAP + 0x20000
        self.call(self.base + SYMS["numbers"], buf)
        raw = bytes(self.u.mem_read(buf, 64)).replace(b"\x01", b"~")
        return [raw[a:b].split(b"\0")[0].decode() for a, b in ((0, 12), (12, 28), (28, 64))]


# ---- references
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-.~:"                                   # ~ stands for the infinity sign
GLYPHS = [[tuple(map(int, t.split(","))) for t in re.findall(r"R\(([\d,]+)\)", row)] for row in
          re.findall(r"^    \{ (R\(.*?) \},", re.search(r"FONT\[\]\[7\] = \{(.*?)\n\};", SRC, re.S)[1], re.M)]
FONT = dict(zip(CHARS, GLYPHS))
ADV = {".": 3, ":": 3, " ": 4, "I": 4, "~": 8}


def pixels(text, x, y, k):
    out = set()
    for ch in text:
        for a, b, w, h in FONT.get(ch, []):
            out |= {(x + a * k + i, y + b * k + j) for i in range(w * k) for j in range(h * k)}
        x += ADV.get(ch, 6) * k
    return out


def reference(d, f, n, coc, feet=False):
    """The usual depth of field formulas in Python floats, distances counted from the sensor."""
    def t(mm):
        v = mm / (304.8 if feet else 1000)
        return "~" if mm >= 1e6 else f"{v:.{2 if v < 9.995 else 1 if v < 99.95 else 0}f}"
    hl = f * f / (n * coc) + f
    near, far = hl, 1e9
    if d is not None:
        s = (d + math.sqrt(max(d * d - 4 * f * d, 0))) / 2 if d > 4 * f else 2 * f
        near = s * (hl - f) / (hl + s - 2 * f) + d - s
        far = s * (hl - f) / (hl - s) + d - s if s < hl else 1e9
    deep = far - near
    v = deep / 25.4 if feet else deep
    return ["~" if d is None else t(d) + (" FT" if feet else " M"),
            f"DEPTH {v:.{(2 if v < .995 else 1) if feet else (1 if v < 9.95 else 0)}f} {'IN' if feet else 'MM'}" if far < 1e6 and deep < 100
            else f"{t(near)} - {t(far)}", "HYPER " + t(hl + f)]


TESTS = []


def test(f):
    TESTS.append(f)
    return f


@test
def settings_page():
    items = re.findall(r'^    "([^":]+):(\d):([^"]+)",', (HERE / "build_focus_lab.py").read_text(), re.M)
    assert len(items) == 8 and all(len(t) <= 23 and 2 <= len(o.split("|")) <= 6 and all(len(x) <= 17 for x in o.split("|")) for t, _, o in items), items
    assert b"SMNU" in MODF["tail"] and MODF["bss"] == 512 and MODF["name"] == "Focus Lab"


@test
def refuses_another_firmware():
    spots = [OBJ + a for a in (0x8629DC, 0x863F88, 0x3AC55E, 0x5E1426, 0x614CA8, 0x614CC0, 0x884340)]
    spots += [VU + a for a in (0x15D230, 0x15CB30, 0x15DFF0, 0x161814, 0x161754, 0x2BB3B8, 0x2F2FCC)] + [PAGES + 0x4000 + 0x99C]
    for a in spots:
        c = Cam(spoil=a).on()
        assert not c.thread and any(x.startswith("fl_refused") for x in c.log) and "shown_err" in c.log[-1] and not c.maps, (hex(a), c.log)
        assert c.u.mem_read(REC + 0x8E, 1)[0] == 1 and c.u.mem_read(GE + 0x22C, 4) == b"\0" * 4
        c.call(c.base + SYMS["fl_off"], 0)                                          # OFF after a refusal does nothing
    return f"{len(spots)} places"


@test
def recipe_lab_is_on_already():
    """Recipe Lab hooks EventManager::push: the loader's jump, byte for byte as in RecipeLab.mod, stands in front of it."""
    c = Cam()
    c.u.mem_write(OBJ + 0x863F88, bytes.fromhex("dff804f000bf00bf") + struct.pack("<I", 0x50008001))
    c.on()
    assert c.thread and not any(x.startswith("fl_refused") for x in c.log), c.log
    c = Cam()
    c.u.mem_write(OBJ + 0x863F88, bytes.fromhex("dff800f000bf00bf") + struct.pack("<I", 0x50008001))
    c.on()
    assert not c.thread, "another jump is not known"
    return "ON; another jump there: refused"


@test
def numbers_are_right():
    n = 0
    for sharp, feet, apsc in ((0, 0, 0), (1, 1, 0), (2, 0, 1), (0, 1, 1), (1, 0, 1), (2, 1, 0)):
        c = Cam((0, feet, sharp), apsc=apsc).on().go(400)
        coc = [[30, 20, 12], [20, 13, 12]][apsc][sharp] / 1000
        for f, fno in ((16.3, 280), (24, 800), (28.4, 350), (50, 180), (85, 560), (200, 400), (400, 1100)):
            for pos in (900, 1002, 1040, 1300, 2500, 5000, 9000):
                c.f, c.fno, c.pos, c.mfd = f, fno, float(pos), 280.0 if f < 60 else 900.0
                c.goal = c.pos
                c.report()
                c.draw()
                d = c.dist()
                want, got = reference(None if d < 0 else d, f, fno / 100, coc, feet), c.numbers()
                assert [re.sub(r"[\d.]+", "#", x) for x in got] == [re.sub(r"[\d.]+", "#", x) for x in want], (got, want)
                for g, w in zip(got, want):                                         # 32-bit floats: the last digit may differ by one
                    for a, b in zip(re.findall(r"[\d.]+", g), re.findall(r"[\d.]+", w)):
                        assert abs(float(a) - float(b)) <= 1.01 * 10 ** -len(b.partition(".")[2]), (got, want)
                n += 1
    return f"{n} combinations of lens, aperture, distance, unit and sharpness"


@test
def the_box():
    assert len(GLYPHS) == 40 and len({frozenset(pixels(ch, 0, 0, 1)) for ch in CHARS}) == 40, "every character looks different"
    assert all(a + w <= (7 if ch == "~" else 5) and b + h <= 7 for ch in CHARS for a, b, w, h in FONT[ch])
    worst = 0
    for pos, fno in ((3000, 560), (900, 560), (9000, 280), (1400, 800), (1100, 2200), (5000, 0)):
        for place, y in ((0, 341), (1, 404), (2, 84)):
            c = Cam((0, 0, 0, place), pos=pos, fno=fno).on().go(400)
            a, b, h = c.numbers()
            w = 22 + 120 * bool(a) + 140 * bool(b) + 130 * bool(h)
            x = (640 - w) // 2
            want = pixels(a, x + 12, y + 4, 3) | pixels(b, x + 146, y + 8, 2) | pixels(h, x + 286, y + 8, 2)
            got = {(r[0] + i, r[1] + j) for r in c.rects[2:] for i in range(r[2]) for j in range(r[3])}
            assert c.rects[0][:4] == (x, y, w, 30) and got == want, (a, b, h, c.rects[:3])
            assert all(x + 4 < px < x + w and y < py < y + 30 for px, py in got), (a, b, h)
            assert not pixels(a, x + 12, y + 4, 3) & pixels(b, x + 146, y + 8, 2) and max(p[0] for p in pixels(a, x + 12, 0, 3)) < x + 142
            worst = max(worst, len(c.rects))
    assert worst <= 120
    for place, path, pre, x, y in ((0, 2, 1, 114, 305), (0, 2, 2, 114, 265), (0, 8, 2, 114, 341), (0, 8, 1, 114, 341), (0, 8, 0, 114, 341), (1, 2, 1, 114, 404), (1, 8, 0, 140, 404), (1, 9, 1, 140, 404),
                                   (2, 8, 1, 114, 84)):                              # free of Pre-Capture's box and of Sony's recording time
        c = Cam((0, 0, 0, place), pos=3000).on().go(400)
        c.page(2, 0xE28, struct.pack("<I", path))
        c.u.mem_write(HEAP + 0x81000 + 8 + 4 * 5, struct.pack("<I", (HEAP + 0x38000) | 1 if pre else 0))
        c.u.mem_write(HEAP + 0x81000 + 8 + 4 * 2, struct.pack("<I", (HEAP + 0x38000) | 1 if pre == 2 else 0))         # 2 = Multi Shot is ON too
        c.u.mem_write(HEAP + 0x38000, b"\x70\x47")
        c.go(400).draw()
        assert c.rects[0][:4] == (x, y, 412, 30), (place, path, pre, c.rects[0])
    return f"at most {worst} rectangles"


@test
def every_message_fits():
    texts = {t for t in re.findall(r'"([A-Z][A-Z0-9 .:-]{3,})"', SRC)}
    count = {t: 2 + sum(len(FONT[ch]) for ch in t if ch != " ") for t in texts}
    count["FOCUS REFUSED - CODE 40960"] = 2 + sum(len(FONT[ch]) for ch in "FOCUS REFUSED - CODE 40960" if ch != " ")
    assert all(len(t) <= 35 and sum(ADV.get(ch, 6) for ch in t) * 2 + 22 <= 440 for t in count)
    assert max(count.values()) <= 120, max(count.items(), key=lambda e: e[1])
    return f"{len(texts)} texts, at most {max(count.values())} rectangles"


@test
def quiet_when_nothing_changes():
    c = Cam().on().go(1500)
    assert c.place() == c.base + SYMS["fl_draw"] | 1
    n = c.posts
    c.go(20000)
    assert c.posts == n and not c.cmds, (n, c.posts)
    c.goal = 4000.0
    c.go(1500)
    assert n < c.posts <= n + 4, c.posts - n
    c.speed, c.goal = .5, 1200.0                                                    # focus runs for 5.6 s
    n = c.posts
    c.go(6000)
    assert 10 < c.posts - n <= 42, c.posts - n
    m = c.posts - n
    c.off()
    assert not c.cmds
    return f"0 repaints in 20 s, {m} in 6 s of moving focus"


@test
def no_old_box_left_behind():
    """Sony also repaints parts of the screen, without clearing our place: until the next full repaint the same box must come
    again, however often the distance comes and goes (seen in the virtual camera: a short box on top of a long one)."""
    c = Cam((0,)).on().go(1000)
    drawn, sizes = c.rects, set()
    for i in range(400):
        if i % 41 in (0, 5, 9, 28):
            c.no_dist = not c.no_dist
        c.step_worker(10)
        n, = c.u.mem_read(OBJ + PAINT_N, 1)
        c.draw()
        if n:
            c.u.mem_write(OBJ + PAINT_N, bytes([n - 1]))                                           # this one clears the screen first
            drawn = c.rects
            sizes.add(drawn[0][2])
        assert c.rects == drawn, (i, n, c.rects[0], drawn[0])
    assert len(sizes) == 2, "both boxes were on the screen"


@test
def when_it_shows():
    c = Cam((1,)).on().go(1000)
    assert not c.rects
    c.key(S1, 1)
    assert c.go(300).rects
    c.key(S1, 0)
    assert c.go(2500).rects and not c.go(1000).rects
    c = Cam((2,)).on().go(5000)
    assert not c.rects
    c.fno = 800
    c.draw()
    assert c.go(400).rects and not c.go(4000).rects
    c = Cam((3,)).on().go(3000)
    assert not c.rects and not c.maxrect
    for w, page in ((MENU, 0), (PLAYBACK, 0), (0x20000000, 0), (FN, 0), (0x800000, 0), (0x4000, 0), (0, 1)):
        c = Cam().on()
        c.view(w, page)
        c.go(1000)
        c.u.mem_write(c.st + F["ask"], struct.pack("<I", 1))                                       # the thread wants the focus mode: read, not drawn
        c.draw()
        assert not c.maxrect and not c.get("ask"), hex(w)
        c.view(0)
        c.go(400)
        assert c.rects, "the box is back without waiting for Sony"


@test
def lens_without_distance():
    c = Cam((0, 0, 0, 0, 1, 1), no_dist=True).on().go(2500)
    assert c.msg() == "NO DISTANCE FROM THIS LENS" and c.rects
    c.go(4500)
    assert c.numbers()[:2] == ["", ""] and re.fullmatch(r"HYPER [\d.]+ M", c.numbers()[2]) and c.rects
    c.press(C1, then=3000)
    assert c.msg() == "NO DISTANCE FROM THIS LENS" and not c.cmds and c.set == 2 and c.af == 2
    c = Cam((0, 0, 0, 0, 1, 1), fno=0).on().go(500)
    assert c.numbers()[1:] == ["", ""] and c.rects
    c.press(C1, then=3000)
    assert c.msg() == "NO APERTURE FROM THIS LENS" and not c.cmds and c.set == 2
    c = Cam((0, 0, 0, 0, 1), lens_mf=True).on().go(500).press(C1, then=3000)
    assert c.msg() == "SET LENS SWITCH TO AF" and not c.cmds, "nothing is sent that could not work"
    c = Cam((0, 0, 0, 0, 1)).on().go(500).press(C1, then=5000)
    c.no_dist = True
    c.go(8000)
    held(c, "AT INFINITY - HELD IN MF")                                                            # not covered by "no distance"
    c.press(C1, then=5500)
    assert c.msg() == "NO DISTANCE FROM THIS LENS"


def held(c, text):
    assert c.msg() == text and c.get("held") == 1 and c.act == 1, (c.msg(), c.log[-6:])


@test
def to_infinity_and_back():
    out = []
    for kw in (dict(), dict(gain=1.25), dict(gain=1.2, unit=7), dict(unit=2), dict(rev=True), dict(near=1700, far=1500, pos=1690), dict(af=6),
               dict(af=3, speed=1.5), dict(unit=200, near=30000, far=300, pos=29000)):
        c = Cam((0, 0, 0, 0, 1), **kw).on().go(800)
        af = c.af
        c.press(C1, then=12500)
        held(c, "AT INFINITY - HELD IN MF")
        fine = COEF[1] * c.unit / 1024 * c.gain + 2
        assert c.far - fine <= c.pos <= c.far and c.steps <= (75 if kw.get("unit") == 2 else 40), (kw, c.pos, c.steps)
        out.append(c.steps)
        n = len(c.cmds)
        c.press(S1, 400, 3000)
        assert len(c.cmds) == n and c.get("held"), "taking a picture must not end the hold"
        c.press(C1, then=1500)
        assert c.msg() == "AF IS BACK" and c.set == 2 and c.af == af and c.cmds[-1][1:] == (0x7564, {0x95DF: AF[af]})
        c.off()
    return f"steps {out}"


@test
def already_in_mf():
    c = Cam((0, 0, 0, 0, 4), af=0).on().go(500).press(TRASH, then=5000)
    assert c.msg() == "AT INFINITY" and c.pos <= c.far and not [x for x in c.cmds if x[1] == 0x7564] and not c.get("held")


@test
def odd_lenses():
    for kw, text, most in ((dict(dead=True), "LENS DID NOT MOVE", 2), (dict(unit=0), "LENS DID NOT MOVE", 2), (dict(stop_at=3000), "THE LENS STOPS BEFORE THAT", 25),
                           (dict(lens_mf=True), "SET LENS SWITCH TO AF", 0), (dict(refuse_at=1), "FOCUS REFUSED - CODE 40960", 1),
                           (dict(refuse_at=3), "FOCUS REFUSED - CODE 40960", 3), (dict(marked=False, dead=True), "LENS DID NOT MOVE", 2)):
        for target in (0, 1):
            c = Cam((0, 0, 0, 0, 1, target), **kw).on().go(500).press(C1, then=6000)
            assert c.msg() == text or (target and "stop_at" in kw), (kw, target, c.msg())
            assert c.steps <= most + target and (c.set, c.af) == (1 if c.get("held") else 2, 2), (kw, c.steps, c.log[-5:])
    c = Cam((0, 0, 0, 0, 1), marked=False, stop_at=950).on().go(500).press(C1, then=10000)
    held(c, "AT INFINITY - HELD IN MF")
    assert c.pos == 950 and c.steps < 80


@test
def to_hyperfocal():
    out = []
    for f, fno, mfd in ((24, 800, 280.0), (50, 560, 450.0), (85, 180, 800.0), (200, 560, 1500.0), (16, 1100, 280.0), (600, 400, 4500.0)):
        for kw in (dict(pos=8500), dict(pos=1000), dict(pos=1100, gain=1.25), dict(pos=5000, rev=True), dict(pos=7000, coarse=6), dict(pos=1000, unit=5)):
            c = Cam((0, 0, 0, 0, 2, 1), f=f, fno=fno, mfd=mfd, **kw).on().go(500).press(C2, then=13000)
            h = f * f / (fno / 100 * .03) + 2 * f
            held(c, "AT HYPERFOCAL - HELD IN MF")
            place = 1000 + mfd * 8000 / h if h < 970000 else 1000                    # position where the lens stands at exactly h
            real = mfd * 8000 / (c.pos - 1000) if c.pos > 1000 else math.inf
            fine = 2 * (COEF[1] * c.unit / 1024 * c.gain + 2)
            if "coarse" in kw:                                                       # the lens only knows six distances per doubling
                assert real > h * .87 and (real < h * 1.4 or c.pos > place - 2 * fine), (f, fno, kw, real, h)
            else:
                assert real >= h * .999 and (real <= h * 1.09 or c.pos >= place - fine), (f, fno, kw, real, h, c.pos, place)
            out.append(c.steps)
            c.off()
    return f"steps {min(out)} to {max(out)}"


@test
def nearer_than_the_lens_can():
    c = Cam((0, 0, 0, 0, 1, 1), f=16, fno=2200, mfd=900.0).on().go(500).press(C1, then=13000)       # hyperfocal 0.42 m, lens to 0.9 m
    held(c, "AT HYPERFOCAL - HELD IN MF")
    assert c.pos >= c.near - 5 and c.numbers()[1].endswith("~")


@test
def what_stops_a_move():
    for what in ("half", "full", "menu", "go", "power", "drive page"):
        c = Cam((0, 0, 0, 0, 1), speed=.6, pos=8900).on().go(500).press(C1, then=1500)
        assert c.get("moving") and c.steps
        if what in ("half", "full"):
            c.press(S1 if what == "half" else S2, 300)
        elif what == "menu":
            c.view(MENU)
        elif what == "drive page":
            c.view(0, 1)
        elif what == "go":
            c.press(C1)
        else:
            c.key(POWER, 1)
        c.go(700)
        n = c.steps
        c.go(3000)
        assert c.steps == n and c.set == 2 and c.af == 2 and not c.get("held"), (what, c.log[-4:])
        assert what == "power" or c.msg() == "STOPPED - AF IS BACK", (what, c.msg())
        c.view(0)
        c.key(POWER, 0)
        c.go(3000)
        assert not c.get("locked") and c.steps == n
        c.off()


@test
def nothing_gets_lost():
    c = Cam((0, 0, 0, 0, 1), lose=(2,)).on().go(500).press(C1, then=5000).press(C1, then=4000)     # the AF command got lost: sent again
    assert c.set == 2 and c.msg() == "AF IS BACK" and c.mode_cmds == 3
    c = Cam((0, 0, 0, 0, 1), lose=(2, 3, 4)).on().go(500).press(C1, then=5000).press(C1, then=6000)
    assert c.set == 1 and c.msg() == "STILL IN MF - SET AF YOURSELF"
    c = Cam((0, 0, 0, 0, 1)).on().go(500).press(C1, then=5000)                                    # power off while focus is held
    c.key(POWER, 1)
    c.go(1000)
    assert c.set == 2 and not c.get("held")
    c.key(POWER, 0)
    c.go(2500)
    assert not c.get("locked")
    c = Cam((0, 0, 0, 0, 1), lose=(2,)).on().go(500).press(C1, then=5000)                         # and the camera slept over that command
    c.key(POWER, 1)
    c.go(1000)
    c.key(POWER, 0)
    c.go(4000)
    assert c.set == 2 and not c.get("locked")
    for kw, wait in ((dict(), 5000), (dict(speed=.6, pos=8900), 1200)):                           # OFF while holding / in the middle of a move
        c = Cam((0, 0, 0, 0, 1), **kw).on().go(500).press(C1, then=wait)
        assert c.act == 1
        c.off()
        c.advance(300)
        assert c.set == 2 and c.af == 2
    c = Cam((0, 0, 0, 0, 1)).on().go(500).press(C1, then=5000)                                    # you choose AF-S yourself
    c.set_mode(0x138)
    n = len(c.cmds)
    c.draw()
    c.go(1000)
    assert not c.get("held") and not c.get("locked") and len(c.cmds) == n and c.af == 1
    c = Cam((0, 0, 0, 0, 1)).on().go(500).press(C1, then=5000)                                    # menus and playback do not end it
    c.view(PLAYBACK)
    c.go(500).press(C1, then=500)
    c.view(MENU)
    c.press(C1, then=500)
    c.view(0)
    c.go(500)
    assert c.get("held") and c.act == 1
    c.u.mem_write(c.st + 4, b"\0")                                                                # the Go button is taken away
    c.go(1500)
    assert not c.get("held") and c.set == 2


@test
def when_the_camera_will_not():
    c = Cam((0, 0, 0, 0, 1), no_thread=True).on()
    assert not c.thread and "fl_refused 00000044" in c.log and not c.maps and c.pages == 2 and not c.place()
    c = Cam((0, 0, 0, 0, 1)).on().go(500)                                                         # Sony's UI does not answer: nothing is sent
    c.silent = True
    c.press(C1, then=3000)
    assert c.msg() == "THE CAMERA DID NOT ANSWER" and not c.cmds
    c.silent = False
    c.go(4000).press(C1, then=5000)
    held(c, "AT INFINITY - HELD IN MF")
    c.silent = True                                                                                # ... and not when AF is to come back
    c.press(C1, then=6000)
    assert c.set == 2, "the command goes out all the same"
    c.silent = False
    c.go(4000)
    assert not c.get("locked") and c.af == 2
    c.off()
    c = Cam((0, 0, 0, 0, 1), mode_rc=0xA000).on().go(500).press(C1, then=4000)
    assert c.msg() == "FOCUS REFUSED - CODE 2507" and not c.steps and c.set == 2 and not c.get("locked")
    c = Cam((0, 0, 0, 0, 1), mode_rc=0xFFFFFFFF).on().go(500).press(C1, then=5000)                 # -1 = "busy, will do": seen in the virtual camera
    held(c, "AT INFINITY - HELD IN MF")
    c.press(C1, then=1500)
    assert c.set == 2 and c.af == 2 and not c.get("held") and not c.get("locked") and c.msg() == "AF IS BACK"
    c = Cam((0, 0, 0, 0, 1), stuck_in_af=True).on().go(500).press(C1, then=4000)
    assert c.msg() == "FOCUS REFUSED - CODE 2507" and not c.steps and c.set == 2
    c = Cam((0, 0, 0, 0, 1), unit=1, speed=.3, pos=8900).on().go(500).press(C1, then=20000)       # crawls: ends by time or by steps
    assert c.msg() == "STOPPED - TOOK TOO LONG" and c.steps <= 80 and c.set == 2
    c.off()


@test
def flickering_reports():
    for go_to in (0, 1):
        c = Cam((0, 0, 0, 0, 1, go_to), flicker=1).on().go(500).press(C1, then=9000)
        held(c, "AT HYPERFOCAL - HELD IN MF" if go_to else "AT INFINITY - HELD IN MF")
        assert c.steps <= 20
        c.off()
    c = Cam((0, 0, 0, 0, 1), flicker=1, dead=True).on().go(500).press(C1, then=9000)
    assert c.msg() == "LENS DID NOT MOVE" and c.steps == 2


@test
def buttons():
    for ident, opt in ((C1, 1), (C1B, 1), (C2, 2), (C3, 3), (TRASH, 4)):
        c = Cam((0, 0, 0, 0, opt)).on().go(500)
        for other in {C1, C1B, C2, C3, TRASH} - {ident} - ({C1, C1B} if opt == 1 else set()):
            c.press(other, then=60)
        assert not c.cmds
        assert c.press(ident, then=4000).get("held")
    c = Cam().on().go(500)
    for b in (C1, C1B, C2, C3, TRASH, S1, S2):
        c.press(b, then=100)
    assert not c.cmds, "off by default"
    c = Cam((0, 0, 0, 0, 1), rec=1).on().go(500).press(C1, then=1000)
    assert c.msg() == "NOT WHILE RECORDING" and not c.cmds


@test
def single_steps():
    for size in range(4):
        c = Cam((0, 0, 0, 0, 1, 0, 3, size)).on().go(500).press(C2, then=300)
        assert c.press(C3, then=300).msg() == "STEPS NEED MF" and not c.steps
        c.press(C1, then=5000)
        a, n = c.pos, c.steps
        for _ in range(3):
            c.press(C3, then=300)
        one = (COEF[size + 1] * 40 + 0x200) >> 10
        assert c.msg() == "3 STEPS CLOSER" and c.pos == a + 3 * one and c.steps == n + 3, (c.msg(), c.pos - a, one)
        c.press(C3, 1000, 300)                                                       # held: two steps farther
        assert c.msg() == "1 STEP CLOSER" and c.pos == a + one, (c.msg(), c.pos - a)
        assert {x[2][0x95DD] for x in c.cmds[-5:]} == {size + 1}
        c.view(MENU)
        c.press(C3, 1000, 300)
        assert c.steps == n + 5
    c = Cam((0, 0, 0, 0, 0, 0, 3), lens_mf=True).on().go(500).press(C3, then=300)
    assert c.msg() == "SET LENS SWITCH TO AF" and not c.cmds
    c = Cam((0, 0, 0, 0, 3, 0, 3)).on().go(500).press(C3, then=5000)                 # both options on one button: it is the Go button
    assert c.get("held") and not c.get("net")


@test
def one_mod_at_a_time():
    names = {1: "SHOT LAB", 3: "MULTI SHOT", 4: "PRE-CAPTURE", 9: "ANOTHER MOD"}
    for who, name in names.items():                                                  # somebody else is at work: nothing is sent
        c = Cam((0, 0, 0, 0, 1, 0, 3)).on().go(500)
        c.owner(who)
        c.press(C1, then=1500)
        assert c.msg() == f"NOT NOW: {name} IS RUNNING" and not c.cmds and c.owner() == who and not c.get("held"), (c.msg(), c.owner())
        c.go(5000).press(C3, then=300)
        assert c.msg() == f"NOT NOW: {name} IS RUNNING" and not c.cmds
        c.press(C3, 1500, 300)
        assert not c.cmds and c.owner() == who
        c.off()
        assert c.owner() == who, "OFF leaves another mod's claim alone"
    c = Cam((0, 0, 0, 0, 1, 0, 3), speed=.6, pos=5000).on().go(500)
    assert c.owner() == 0
    c.press(C1, then=1000)
    assert c.get("moving") and c.owner() == 2
    c.go(9000)
    assert c.get("held") and c.owner() == 0, "the lens stands still: the others may take photos"
    c.press(C3, then=500)
    assert c.msg() == "1 STEP CLOSER" and c.owner() == 0
    c.owner(3)                                                                       # one of them is at it: focus stays as it is
    n = len(c.cmds)
    c.press(C1, then=1500).press(C3, then=300)
    assert c.get("held") and len(c.cmds) == n and c.owner() == 3 and c.msg() == "NOT NOW: MULTI SHOT IS RUNNING"
    c.u.mem_write(c.st + 4, b"\0")                                                   # the Go button is taken away: AF comes back when it is free
    c.go(1500)
    assert c.get("held") and len(c.cmds) == n
    c.owner(0)
    c.go(1500)
    assert not c.get("held") and c.set == 2 and c.owner() == 0
    c.u.mem_write(c.st + 4, b"\1")
    c.press(C1, then=9000).press(C1, then=2000)
    assert c.msg() == "AF IS BACK" and c.owner() == 0
    c = Cam((0, 0, 0, 0, 1), lose=(2,)).on().go(500).press(C1, then=5000)            # AF is owed, and another mod has started
    c.key(POWER, 1)
    c.go(1000)
    c.owner(4)
    c.key(POWER, 0)
    c.go(3000)
    assert c.get("locked") and c.set == 1 and c.owner() == 4
    c.owner(0)
    c.go(3000)
    assert c.set == 2 and not c.get("locked") and c.owner() == 0
    for kw in (dict(dead=True), dict(lens_mf=True), dict(refuse_at=2), dict(mode_rc=0xA000), dict(stuck_in_af=True), dict(af=0), dict(lose=(2, 3, 4), dead=True)):
        c = Cam((0, 0, 0, 0, 1), **kw).on().go(500).press(C1, then=9000)
        assert not c.get("held") and c.owner() == 0, (kw, c.msg())
    c = Cam((0, 0, 0, 0, 0, 0, 3), af=0).on().go(500).press(C3, then=500)            # a single step in your own MF
    assert c.msg() == "1 STEP CLOSER" and c.owner() == 0
    c = Cam((0, 0, 0, 0, 1)).on().go(500).press(C1, then=5000)                       # you choose AF yourself
    c.set_mode(0x138)
    c.draw()
    c.go(1000)
    assert not c.get("held") and c.owner() == 0
    c = Cam((0, 0, 0, 0, 1), lose=(2,)).on().go(500).press(C1, then=5000)            # asleep in between: ours until AF is really back
    c.key(POWER, 1)
    c.go(1000)
    assert c.owner() == 2 and c.get("locked")
    c.key(POWER, 0)
    c.go(4000)
    assert c.set == 2 and c.owner() == 0
    for kw, wait in ((dict(), 5000), (dict(speed=.6, pos=8900), 1200)):              # OFF while holding / in the middle of a move
        c = Cam((0, 0, 0, 0, 1), **kw).on().go(500).press(C1, then=wait)
        assert c.owner() == (0 if c.get("held") else 2)
        c.off()
        assert c.owner() == 0, "free as soon as OFF is through"
        c.advance(300)
        assert c.set == 2 and c.af == 2


@test
def orange_edge_while_held():
    c = Cam((0, 0, 0, 0, 1)).on().go(500)
    assert c.rects[1][4] == b"\xff\xff\xff\xff"
    c.press(C1, then=9000)
    assert c.rects[1][4] == b"\xff\x8c\x1a\xff" and c.numbers()[0] == "~"


failed = 0
for fn in TESTS:
    if len(sys.argv) > 1 and sys.argv[1] not in fn.__name__:
        continue
    try:
        print("ok  ", fn.__name__.replace("_", " "), "-", fn() or "")
    except AssertionError as e:
        tb = e.__traceback__
        while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
            tb = tb.tb_next
        failed += 1
        print("FAIL", fn.__name__, "line", tb.tb_lineno, str(e)[:500])
print("all passed" if not failed else f"{failed} failed")
sys.exit(bool(failed))
