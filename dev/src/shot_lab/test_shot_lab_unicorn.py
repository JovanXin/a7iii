#!/usr/bin/env python3
"""Runs the finished ShotLab.mod (ARM code, as packed) against the real 4.04 libraries and a simulated camera.

The simulated A7 III follows what the emulator showed. The shutter button is wired to the camera processor: a real press
takes the picture, and Sony's UI does nothing about it. The mod can take one with the event of Sony's infrared remote, or
with Sony's commands (lock, start, unlock, stop, in Sony's exact form), and these only while that wire is switched off:
otherwise the core reports a failed capture. The wire has to be back at the end, unless Sony had it off itself (self-timer).
The camera reports start and return of live view as events, which pass the mod's real event hook like the user's buttons.
The lens moves by av-cam's own step table and stops at both ends, focus steps are refused in every AF mode (as Sony's own
table says), and the screen keeps old pixels until Sony repaints all of it. Exposure: Sony's UI model answers on the UI
thread only, a little after the camera changed; every picture notes how it was exposed. FW_LIB = folder with libObj.so,
viewUnified2.so and libSysDef.so from firmware 4.04.
"""
import heapq
import os
import pathlib
import re
import struct
import sys

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_MODE_THUMB, Uc, UcError
from unicorn import arm_const as A

HERE = pathlib.Path(__file__).resolve().parent
MOD = pathlib.Path(os.environ.get("MOD_PATH", HERE / "build/ShotLab.mod"))
LIB = pathlib.Path(os.environ["FW_LIB"])
OBJ, VU = 0x09000000, 0x18000000                         # where the libraries sit here
REF = {"libObj.so": 0x062C0000, "viewUnified2.so": 0x1436C000}
LIVE = {"libObj.so": OBJ, "viewUnified2.so": VU}
CODE, HEAP, UI_SP, WK_SP, PAGES, HALT = 0x50000000, 0x51000000, 0x52100000, 0x52200000, 0x53000000, 0x5F000000
UI_TP, WK_TP, KEY_TP = 0x40001000, 0x40002000, 0x40003000
COEF = [36, 96, 256, 675, 1783, 4702, 12413]
R = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(13)]
SP, LR, PC, TP = A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC, A.UC_ARM_REG_C13_C0_3
OBJ_BYTES, VU_BYTES = (LIB / "libObj.so").read_bytes(), (LIB / "viewUnified2.so").read_bytes()

S1, S1U, S1B, S1BU, S1C, S1CU = 0x15010022, 0x15010021, 0x15010252, 0x15010251, 0x150102B2, 0x150102B1
S2, S2U, NOTE = 0x15010032, 0x15010031, 0x150701A0
POWER_OFF, POWER_ON = 0x15010012, 0x15010011
TRASH, TRASHU, MENU, PLAY, FN, ENTER, C1, DIAL = (0x15010102, 0x15010101, 0x15010112, 0x150100F2, 0x15010122, 0x15010062,
                                                  0x150102E2, 0x15070050)
UP, DOWN, LEFT, RIGHT, MOVIE, AEL = 0x15010072, 0x15010082, 0x150100A2, 0x15010092, 0x15010052, 0x15010142
LIVE_VIEW, LOCKED, STARTED, UNLOCKED = 0x31008500, 0x31008501, 0x31008503, 0x31008502
FAILED, WIRE_NOTE = 0x310085E4, 0x31008508
WIRE_OFF, WIRE_ON = (0x7512, 0), (0x7512, 1)
LOCK, S1_ON, START, UNLOCK, STOP, S1_OFF = ((0x7506, 0x489), (0x6532, 0xB40), (0x750A, 0x31D), (0x7508, 0x48B), (0x750C, 0x31F),
                                            (0x6532, 0xB3F))
PRESS = [LOCK, S1_ON, START, UNLOCK, STOP, S1_OFF]                 # one picture, as Sony's self-timer does it
SHUTTER = {0x7506: 0x99AE, 0x6532: 0x9F28, 0x750A: 0x9836, 0x7508: 0x99AF, 0x750C: 0x9837}     # their parameters
AF_CONDITION = {1: 0x9CB, 2: 0x9CC, 3: 0x9CD, 4: 0x9CE, 5: 0x9CF, 7: 0x9D1, 8: 0x1138}      # by kind of AF; 6 blocks nothing
LENS_ON_MF, PAINT_N = 0x913, 0x12F3430
IR, CABLE, BT = 0x15020012, 0x15020202, 0x150703B2                 # the shutter button of Sony's remotes
STACK, HDR, BOTH, SERIES, BULB, PULL = range(6)
P, AV, TV, MAN, AUTO = 1, 2, 3, 4, 5                               # exposure modes as Sony's UI counts them
SPEEDS = {3: """30 25 20 15 13 10 8 6 5 4 3.2 2.5 2 1.6 1.3 1 .8 .6 .5 .4 1/3 1/4 1/5 1/6 1/8 1/10 1/13 1/15 1/20 1/25 1/30 1/40
                1/50 1/60 1/80 1/100 1/125 1/160 1/200 1/250 1/320 1/400 1/500 1/640 1/800 1/1000 1/1250 1/1600 1/2000 1/2500
                1/3200 1/4000 1/5000 1/6400 1/8000""".split(),
          2: """30 20 15 10 8 6 4 3 2 1.5 1 .7 .5 1/3 1/4 1/6 1/8 1/10 1/15 1/20 1/30 1/45 1/60 1/90 1/125 1/180 1/250 1/350
                1/500 1/750 1/1000 1/1500 1/2000 1/3000 1/4000 1/6000 1/8000""".split()}      # one click each, by clicks per EV


def parse_mod(raw):
    magic, ver, flags, name, csz, _, bss, on, off, nh = struct.unpack_from("<III32sIIIIII", raw)
    assert magic == 0x444F4D53 and ver == 2 and flags & 4 and flags & 32 and not flags & (8 | 16), hex(flags)
    hooks = []
    for i in range(nh):
        h = raw[68 + 40 * i:108 + 40 * i]
        va, n, fix = struct.unpack_from("<IBB", h)
        hooks.append((va, n, fix, h))
    pos = 68 + 40 * nh
    code = bytearray(raw[pos:pos + csz])
    pos += csz
    m, nlib, nrel = struct.unpack_from("<IHH", raw, pos)
    assert m == 0x31434C52
    pos += 8
    libs = []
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
        struct.pack_into("<I", code, o, (struct.unpack_from("<I", code, o)[0] + libs[e >> 24]) & 0xFFFFFFFF)
    return dict(name=name.split(b"\0")[0].decode(), code=code, bss=bss, on=on, off=off, hooks=hooks, tail=raw[pos:], nrel=nrel)


def fields():
    """Offsets of struct sl_state, from the C source."""
    body = re.search(r"struct sl_state \{(.*?)\n\};", (HERE / "shot_lab.c").read_text(), re.S).group(1)
    out, off = {}, 0
    for typ, names in re.findall(r"^\s*(uint8_t|uint32_t|int32_t|char)\s+([^;]+);", body, re.M):
        for n in names.split(","):
            name, _, dim = n.strip().partition("[")
            size = 1 if typ in ("uint8_t", "char") else 4
            off = (off + size - 1) // size * size
            out[name] = off
            off += size * (int(dim.rstrip("]")) if dim else 1)
    return out


MODF = parse_mod(MOD.read_bytes())
F = fields()
CFG = re.search(rb"SMNU", MODF["tail"])
assert MODF["name"] == "Shot Lab" and CFG and MODF["bss"] == 512


class Cam:
    """The mod plus a simulated camera, lens and user."""

    def __init__(self, cfg=(), lens=12000, unit=40, exposure=20, write=300, focus=(2, 2, 1), dup=0, refuse=False,
                 broken=False, near_end=0, bad_bytes=False, movie=False, dead_after=None, lens_mf=False, mf_delay=120,
                 busy_until=0, lose=(), burst=False, timer=0, mute=False, no_live=False, odd_path=False, full_until=0,
                 full_code=0xA000, lag=8, ui_knows=True, ir=True, mode=AV, iso=0, tv="1/60", bias=0, per_ev=3, click=-1,
                 ex_lag=40, ev_dial=False, ael=1, lose_clicks=()):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((CODE, 0x100000), (HEAP, 0x100000), (UI_SP - 0x100000, 0x100000), (WK_SP - 0x100000, 0x100000),
                           (PAGES, 0x10000), (HALT, 0x1000), (0x075E8000, 0x1000)):
            u.mem_map(base, size)
        for base, b in ((OBJ, OBJ_BYTES), (VU, VU_BYTES)):
            u.mem_map(base, (len(b) + 0x200000) & ~0xFFFFF)
            u.mem_write(base, b)
        self.base = CODE + 0x100
        u.mem_write(self.base, bytes(MODF["code"]))
        self.st = self.base + ((len(MODF["code"]) + 3) & ~3)
        self.now, self.q, self.n, self.log, self.cmds, self.events = 1000, [], 0, [], [], []
        self.lens, self.unit, self.near_end, self.exposure, self.write = lens, unit, near_end, exposure, write
        self.fm_act, self.fm_set, self.fm_kind = focus
        self.mf = self.fm_act == 1
        self.lens_mf, self.mf_delay, self.busy_until = lens_mf, mf_delay, busy_until
        self.wire, self.held, self.s1_state = {S1: 0, S2: 0}, {S1: 0, S2: 0}, 0      # the finger / Sony's commands
        self.burst, self.timer, self.mute, self.no_live = burst, timer, mute, no_live
        self.direct, self.sony_off = not timer, bool(timer)                          # the shutter button's wire to the core
        self.ui_knows, self.power, self.asked = ui_knows, True, 0
        self.idle = 0x33 if odd_path else 2                                          # the path word after the first picture
        self.full_until, self.full_code, self.lag = full_until, full_code, lag
        self.busy_modes = ()                                                         # focus mode commands that go through although the answer is "busy"
        self.lose, self.mode_cmds = set(lose), 0                                     # focus mode commands that go missing
        self.screen, self.last_draw, self.seen, self.awake = None, 0, [], []
        self.ir, self.remotes, self.live_at = ir, 0, -1000                           # does the infrared remote's event work?
        self.exp_mode, self.iso, self.bias, self.per_ev, self.click = mode, iso, bias, per_ev, click
        self.tv = 0 if tv == "BULB" else 1 + SPEEDS[per_ev].index(tv)                # 0 = BULB, then 30 s ... 1/8000
        self.ex_lag, self.ev_dial, self.ael, self.lose_clicks, self.click_cmds = ex_lag, ev_dial, ael, set(lose_clicks), 0
        self.lists, self.how, self.ui_calls = {}, [], []                             # how every picture was exposed
        self.ui = self.shown()
        self.dup, self.refuse, self.broken, self.movie, self.dead_after = dup, refuse, broken, movie, dead_after
        self.exposing = self.waiting = False
        self.af_runs, self.shots, self.ends, self.saved, self.heap = 0, [], [], 0, HEAP + 0x1000
        self.tr = dict(mode=0, run=0, target=0, a=None, b=None, runs=[])
        self.syscalls, self.objs, self.pars, self.calls, self.rects, self.scene = 0, {}, {}, [], [], 0
        self.thread = None
        self.sleep = None
        self.ge = HEAP + 0x100
        u.mem_write(OBJ + 0x075E88B8 - 0x062C0000, struct.pack("<I", 0x12340))
        u.mem_write(OBJ + PAINT_N, b"\0")
        self.poke_page(0, 0xE28, 8 if movie else 2)
        self.poke_lens()
        self.poke_wire()
        if bad_bytes:
            u.mem_write(OBJ + 0x3AC55E, b"\0" * 8)
        self.stubs()
        u.hook_add(UC_HOOK_INTR, self.svc)
        u.hook_add(UC_HOOK_MEM_INVALID, self.bad)
        for i, v in enumerate(cfg):
            u.mem_write(self.st + i, bytes([v]))

    # ---- memory
    def get(self, name):
        return struct.unpack("<I", self.u.mem_read(self.st + F[name], 4))[0]

    def text(self):
        return bytes(self.u.mem_read(self.st + F["text"], 44)).split(b"\0")[0].decode()

    def poke_page(self, page, off, v, fmt="<I"):
        self.u.mem_write(PAGES + 0x1000 * page + off, struct.pack(fmt, v))

    def poke_lens(self):
        self.poke_page(1, 0xA18, self.lens, "<H")

    def path(self, v=None):
        if v is not None:
            self.poke_page(0, 0xE28, v)
        return struct.unpack("<I", self.u.mem_read(PAGES + 0xE28, 4))[0]

    def bad(self, u, access, addr, size, value, ud):
        raise AssertionError(f"bad memory access at {addr:#x}, pc {u.reg_read(PC):#x}")

    # ---- Sony's functions
    def stubs(self):
        u = self.u
        arm = {0x100A54: self.f_new, 0x10303C: self.f_msg, 0x102FD4: self.f_msg0, 0x102838: self.f_unmsg,
               0x104E18: self.f_add, 0x102FE0: self.f_relay, 0x103B94: lambda r: self.f_par(r, "i"),
               0x102190: self.f_unpar, 0x106454: lambda r: self.f_par(r, "u"), 0x100AEC: self.f_unpar,
               0x103FF0: lambda r: self.f_par(r, "b"), 0x107360: self.f_unpar,
               0x106408: lambda r: self.f_par(r, "c"), 0x101494: self.f_unpar,
               0x103764: lambda r: self.f_send(r, True), 0x100A98: lambda r: self.f_send(r, False),
               0x10430C: self.f_thread, 0x101D7C: lambda r: 0,
               0x105E8C: self.f_inhibited, 0x10598C: lambda r: self.f_inh_part(r, 0x1000),
               0x103194: lambda r: self.f_inh_part(r, 0x1001), 0x102804: self.f_inh_any, 0x103C90: self.f_inh_words}
        b, = struct.unpack("<H", b"\x70\x47")
        h1, h2 = struct.unpack_from("<HH", OBJ_BYTES, 0x3AC566)                    # the handle getter's tail call
        s, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
        off = ((s << 24) | ((1 ^ j1 ^ s) << 23) | ((1 ^ j2 ^ s) << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)) - (s << 25)
        whole = {0x114444: self.f_awake, 0x9FC92C: lambda r: HEAP + 0x600}             # the mod checks these bytes: leave them
        thumb = {0x8629DC: self.f_ev, 0x863F88: self.f_push, (0x3AC566 + 4 + off): self.f_handle,
                 0x5E1078: lambda r: self.ge, 0x60DFB0: lambda r: HEAP + 0x400, 0x611FB4: self.f_scissor,
                 0x71F308: lambda r: not self.sony_off, 0x710E90: self.f_wire_ask, 0x6120E8: self.f_begin, 0x61211E: self.f_end, 0x812344: self.f_rect}
        self.fn = {}
        for a, f in arm.items():
            u.mem_write(OBJ + a, bytes.fromhex("1eff2fe1"))
            self.fn[OBJ + a] = f
        for a, f in thumb.items():
            u.mem_write(OBJ + a, struct.pack("<H", b))
            self.fn[OBJ + a] = f
        for a, f in whole.items():
            self.fn[OBJ + a] = f
        model = {0x15D230: self.f_list, 0x15CB30: self.f_unlist, 0x15DFF0: self.f_model, 0x161814: self.f_find,
                 0x2CCFEC: self.f_set_bias, 0x2AC45C: self.f_set_ael}
        for a, f in model.items():
            self.fn[VU + a] = f
        self.whole = {OBJ + a for a in whole} | {VU + a for a in model}
        for a, k in ((0x3E09A4, "fm_act"), (0x3E0CEC, "fm_set"), (0x3E0AB0, "fm_kind")):
            u.mem_write(VU + a + 8, bytes.fromhex("07b090bd"))                      # add sp,#0x1c; pop {r4,r7,pc}
            self.fn[VU + a + 8] = lambda r, k=k: self.vu(k)
        for a in self.fn:
            u.hook_add(UC_HOOK_CODE, self.code, begin=a, end=a)

    def code(self, u, addr, size, ud):
        r = [u.reg_read(x) for x in R[:4]]
        v = self.fn[addr](r)
        u.reg_write(R[0], (v or 0) & 0xFFFFFFFF)
        if addr in self.whole:
            u.reg_write(PC, u.reg_read(LR))

    def vu(self, k):
        assert self.u.reg_read(TP) == UI_TP, "Sony's UI model asked from the wrong thread"
        return getattr(self, k)

    # Sony's UI model: lists of numbered values. UI thread only.
    def f_list(self, r):
        assert self.u.reg_read(TP) == UI_TP and r[0] not in self.lists and r[1] == 0
        self.lists[r[0]] = None
        return r[0]

    def f_unlist(self, r):
        del self.lists[r[0]]

    def f_model(self, r):
        assert bytes(self.u.mem_read(r[0], 6)) == b"@M00B\0" and r[2] in self.lists and r[3] == 0
        self.lists[r[2]] = r[1]
        return 1

    def f_find(self, r):
        v = self.ui.get((self.lists[r[0]], r[1]))
        if v is None:
            return 0
        self.u.mem_write(HEAP + 0x9000, struct.pack("<5I", 0, 0, 0, 0, v & 0xFFFFFFFF))
        return HEAP + 0x9000

    def shown(self):
        t = SPEEDS[self.per_ev][self.tv - 1] if self.tv else None
        n, d = (0xFFFF, 1) if not t else (1, int(t[2:])) if "/" in t else (round(float(t) * 10), 10) if "." in t else (int(t), 1)
        return {(0x0F, 0x12C): self.exp_mode, (0x35, 0x1B8): n, (0x35, 0x1B9): d, (0x33, 0x1AE): self.bias, (0x33, 0x1AB): 1,
                (0x33, 0x1B1): {2: 3, 3: 2}[self.per_ev], (0x48, 0x1F4): self.iso, (0x42, 0x1E2): self.ael}

    def ui_soon(self):
        """The UI hears of a change a little later."""
        self.at(self.ex_lag, lambda: setattr(self, "ui", self.shown()))

    def f_set_bias(self, r):
        assert self.u.reg_read(TP) == UI_TP and r[0] == 1 and r[1] == {2: 3, 3: 2}[self.per_ev]
        v = r[2] - (r[2] >> 31 << 32)
        assert -5 * self.per_ev <= v <= 5 * self.per_ev
        self.ui_calls.append(("bias", v))
        if not self.ev_dial and self.power:
            self.at(20, self.set_exp, "bias", v)

    def f_set_ael(self, r):
        assert self.u.reg_read(TP) == UI_TP and r[0] in (0, 1)
        self.ui_calls.append(("ael", r[0]))
        if self.power:
            self.at(20, self.set_exp, "ael", r[0])

    def set_exp(self, k, v):
        assert not self.exposing or not self.get("on"), "exposure changed during an exposure"
        setattr(self, k, v)
        self.ui_soon()

    def turn(self, clicks):
        """The shutter speed dial, by hand or by Sony's command. It stops at both ends; BULB comes after 30 s."""
        if self.exp_mode in (TV, MAN):
            self.set_exp("tv", max(0 if self.exp_mode == MAN else 1, min(len(SPEEDS[self.per_ev]), self.tv + clicks * self.click)))

    def ev(self):
        """How bright, in steps."""
        return -self.tv if self.exp_mode == MAN and self.iso else self.bias

    def remote(self):
        """The still view takes one picture for the remote, all by itself. Not while one is being taken."""
        if not self.ir or self.movie or self.exposing or self.waiting or self.held[S1]:
            return
        if self.now < self.full_until or self.now - self.live_at < 25:
            if self.full_code:
                self.report(FAILED)
            return
        self.held[S1] = 1
        self.contacts(S1)
        self.at(45, self.remote_go)

    def remote_go(self):
        if self.timer:
            self.at(self.timer, self.expose)
        else:
            self.contacts(S2, True)
        self.at(15, self.remote_done)

    def remote_done(self):
        self.held[S1] = 0
        self.contacts(S1)

    def f_new(self, r):
        self.heap += (r[0] + 15) & ~7
        return self.heap - ((r[0] + 15) & ~7)

    def f_ev(self, r):
        self.u.mem_write(r[0], struct.pack("<IIBB", 0, r[1], r[2] & 255, r[3] & 255))

    def f_push(self, r):
        assert r[0] == 0x12340 and r[2] == 1
        assert self.u.reg_read(TP) == WK_TP
        _, ident, typ, dest = struct.unpack("<IIBB", self.u.mem_read(r[1], 10))
        assert (typ, dest) == (4, 1)
        assert ident in (NOTE, IR), "the mod must never imitate a button"
        self.events.append((self.now, ident, True))
        if ident == IR:
            self.remotes += 1
            self.at(0, self.remote_event)
        return 1

    def remote_event(self):
        """The mod's own event passes its own hook, on its own thread. It must not take that for a remote of yours."""
        before = [self.get(k) for k in ("trig", "cancel", "show")]
        assert self.hook(IR, WK_TP) == IR and [self.get(k) for k in ("trig", "cancel", "show")] == before
        self.at(6, self.remote)

    def hook(self, ident, tp=KEY_TP):
        ev = HEAP + 0x900
        self.u.mem_write(ev, struct.pack("<IIBB", 0, ident, 4, 1))
        before = self.syscalls
        self.call("sl_on_event", ev, tp=tp)
        assert self.syscalls == before, "the event hook must not make system calls"
        return struct.unpack("<I", self.u.mem_read(ev + 4, 4))[0]

    def f_awake(self, r):
        assert self.u.reg_read(TP) == WK_TP
        self.awake.append(self.now)

    # Sony's list of what is switched off, and why
    def conditions(self, feature):
        if feature == 0x410:
            return [0x73A] if self.transition != Cam.transition.__get__(self) else []
        assert feature == 0x346
        out = [LENS_ON_MF] if self.lens_mf else []
        if not self.mf and self.fm_kind in AF_CONDITION:
            out.append(AF_CONDITION[self.fm_kind])
        return out + ([0x5EC] if self.now < self.busy_until else [])

    def f_inhibited(self, r):
        assert r[2] == 1 and self.objs[r[1]] == "reply"
        self.objs[r[1]] = self.conditions(r[0])

    def f_inh_part(self, r, want):
        assert r[1] == want and isinstance(self.objs[r[0]], list) and (want == 0x1000 or r[2] == 0x26)
        self.inh = self.objs[r[0]]
        return HEAP + 0x5000 + want

    def f_inh_any(self, r):
        assert r[0] == HEAP + 0x6000
        return bool(self.inh)

    def f_inh_words(self, r):
        assert r[0] == HEAP + 0x6001
        w = [0] * 193
        for c in self.inh:
            w[c >> 5] |= 1 << (c & 31)
        w[0] |= 1
        self.u.mem_write(HEAP + 0x7000, struct.pack("<193I", *w))
        return HEAP + 0x7000

    def f_handle(self, r):
        assert r[0] == 8
        return 0xCA3E8A

    def f_msg(self, r):
        assert r[0] not in self.objs and r[1] == 0x3100
        self.objs[r[0]] = dict(id=r[2], par={}, relay=None)
        return r[0]

    def f_msg0(self, r):
        assert r[0] not in self.objs
        self.objs[r[0]] = "reply"
        return r[0]

    def f_unmsg(self, r):
        del self.objs[r[0]]

    def f_par(self, r, t):
        assert r[0] not in self.pars
        self.pars[r[0]] = (t, r[1])
        return r[0]

    def f_unpar(self, r):
        del self.pars[r[0]]

    def f_add(self, r):
        self.objs[r[0]]["par"][r[1]] = self.pars[r[2]]

    def f_relay(self, r):
        assert r[1] == 1 and self.pars[r[2]][0] == "u"
        self.objs[r[0]]["relay"] = self.pars[r[2]][1]

    def f_thread(self, r):
        self.thread = (r[2], r[3])
        self.u.mem_write(r[0], struct.pack("<I", 77))
        return 0

    def f_scissor(self, r):
        assert r == [0, 0, 640, 480]

    def f_begin(self, r):
        self.scene += 1

    def f_end(self, r):
        self.scene -= 1

    def f_rect(self, r):
        assert self.scene == 1 and r[0] == HEAP + 0x400
        x, y, w, h = struct.unpack("<4h", self.u.mem_read(r[2], 8))
        assert x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 640 and y + h <= 480, (x, y, w, h)
        assert self.u.mem_read(r[1], 4)[3] == 255
        self.rects.append((x, y, w, h))

    def f_send(self, r, sync):
        assert r[0] == 0xCA3E8A and (not sync or self.objs[r[2]] == "reply")
        m = self.objs[r[1]]
        assert (m["relay"] is None) == (m["id"] in (0x750A, 0x750C)), "Sony sends start and stop without a running number"
        self.cmds.append((self.now, m["id"], m["par"], sync))
        p = {k: v[1] for k, v in m["par"].items()}
        if m["id"] == 0x7512:
            on = p[0x9513]
            assert not sync and m["par"] == {0x9513: ("b", on), 0x9514: ("b", on)} and on in (0, 1)
            if not self.power:
                return 0xA000
            self.at(5, self.set_wire, bool(on))
            return 0
        if m["id"] in SHUTTER:
            (key, (t, v)), = m["par"].items()
            assert key == SHUTTER[m["id"]] and t == "i" and (m["id"], v) in PRESS and sync == (m["id"] == 0x6532)
            return self.shutter((m["id"], v))
        if m["id"] == 0x6504:
            (key, (t, v)), = m["par"].items()
            assert sync and key == 0x9574 and t == "c"
            v = (v & 0xFF) - ((v & 0x80) << 1)
            assert v and (not self.exposing or not self.get("on")), "exposure changed during an exposure"
            if self.now < self.busy_until:
                return 0xA000
            self.click_cmds += 1
            if self.click_cmds not in self.lose_clicks:
                self.at(10, self.turn, v)
            return 0
        if m["id"] == 0x650A:
            assert sync and [v[0] for v in m["par"].values()] == ["i", "i"]
            if self.refuse:
                return 5
            if self.conditions(0x346):
                return 0xA000
            assert not self.exposing, "focus moved during an exposure"
            d = {0x135: -1, 0x136: 1}[p[0x95DE]]
            assert 1 <= p[0x95DD] <= 6
            self.lens = max(self.near_end, min(0x7FFF, self.lens + d * ((COEF[p[0x95DD]] * self.unit + 0x200) >> 10)))
            self.at(16, self.poke_lens)
        elif m["id"] == 0x7564:
            assert not sync and list(m["par"]) == [0x95DF]
            self.mode_cmds += 1
            if self.mode_cmds not in self.lose:
                self.at(self.mf_delay, self.set_mf, p[0x95DF] == 0x137)
            if self.mode_cmds in self.busy_modes:
                return -1
        else:
            assert not sync
            self.transition(m["id"], p, m["par"])
        return 0

    def set_mf(self, on):
        self.mf = on
        self.fm_act = self.fm_set = 1 if on else 2

    def transition(self, mid, p, raw):
        t = self.tr
        if not self.movie or self.path() not in (8, 9):
            return
        if mid == 0x7650:
            t["mode"] = p[0x988A] - 0x361
        elif mid == 0x7652 and t["mode"] == 1:
            t["ab"[p[0x98B6] - 0x3BD]] = self.lens
        elif mid == 0x7656 and t["mode"] == 3:
            assert raw[0x98B8][0] == "u"
            t["runs"].append(("ab"[p[0x98B9] - 0x3C1], p[0x98B8]))
            t["target"] = p[0x98B9] - 0x3C0
        self.poke_page(2, 0xD9B, t["mode"], "<B")
        self.poke_page(2, 0xD99, t["target"], "<B")

    # ---- the camera
    def report(self, ident):
        """The camera processor's own events reach the UI through the same queue as the buttons."""
        if not self.mute:
            assert self.hook(ident) == ident

    def down(self, k):
        return self.wire[k] or self.held[k]

    def set_wire(self, on):
        self.direct = on
        self.poke_wire()
        self.report(WIRE_NOTE)
        if not on:
            self.at(15, self.ui_wants_wire)

    def ui_wants_wire(self):
        """Sony's UI puts the wire back whenever it hears of it, unless its own rule or the mod's hook there says no."""
        self.asked = 0
        self.call("sl_rule_hook", 0x5555, 1)
        if self.asked:
            self.at(5, self.set_wire, True)

    def f_wire_ask(self, r):
        assert r[:2] == [0x5555, 1]
        self.asked = 1

    def poke_wire(self):
        """Sony's camera object: what the core has confirmed, for the half press and the full press."""
        for off in (0x98, 0xB8):
            self.u.mem_write(HEAP + 0x600 + off, bytes([self.direct]))

    def shutter(self, c):
        """Sony's commands for a picture without the button."""
        if c in (S1_ON, S1_OFF):
            self.s1_state = c == S1_ON
            return 0
        if c in (LOCK, START) and self.now < self.full_until:                       # buffer full, or busy otherwise
            return self.full_code
        if self.direct and c in (LOCK, START, UNLOCK, STOP) and not self.held[S1 if c in (LOCK, UNLOCK) else S2]:
            if c == START:                                                          # accepted, and then nothing but this
                self.at(5, self.report, FAILED)
            return 0
        if c in (LOCK, UNLOCK):
            self.held[S1] = int(c == LOCK)
            self.at(5, self.contacts, S1)
        else:
            if c == START:
                self.at(12, self.ui_wants_wire)
            assert c == STOP or (self.held[S1] and not self.exposing and not self.waiting), "start at the wrong moment"
            self.held[S2] = int(c == START)
            self.at(5, self.contacts, S2, c == START)
        return 0

    def contacts(self, k, pressed=False):
        """What a change of the button (or of what the commands say about it) does."""
        if self.movie:
            return
        if k == S1 and not self.exposing and not self.waiting:
            self.path(0x11 if self.down(S1) else self.idle if self.shots else 2)
            if self.down(S1):
                self.af_runs += not self.mf
                self.at(40, self.report, LOCKED)
            else:
                self.report(UNLOCKED)
        elif k == S1 and not self.down(S1):
            self.report(UNLOCKED)
        if k == S2 and pressed and not self.exposing and not self.waiting:
            if self.wire[S2] and self.timer:                                        # Sony's own self-timer
                self.at(self.timer, self.expose)
            else:
                self.expose()
        elif k == S2 and not self.down(S2) and self.exposure is None and self.exposing:                # BULB
            self.expose_end()

    def expose(self):
        if self.broken or (self.dead_after is not None and len(self.shots) >= self.dead_after):
            return
        self.exposing = True
        self.path(0x12)
        self.shots.append((self.now, self.lens, self.mf))
        self.how.append((self.ev(), self.ael))
        self.report(STARTED) if not self.lag else self.at(self.lag, self.report, STARTED)
        if self.exposure is not None:
            self.at(self.exposure, self.expose_end)

    def expose_end(self):
        self.exposing = False
        self.ends.append(self.now)
        self.at(self.write, self.save)
        if self.dup:
            self.at(self.write + self.dup, self.save)
        if self.burst and self.down(S2):
            self.waiting = True
            self.at(90, self.again)
        else:
            self.waiting = True
            self.at(60, self.live)

    def again(self):
        self.waiting = False
        if self.down(S2):
            self.expose()
        else:
            self.live()

    def live(self):
        """Live view comes back when nobody holds the button any more."""
        if self.down(S1):
            self.path(0x11)
            self.at(20, self.live)
            return
        self.waiting = False
        self.live_at = self.now
        self.path(self.idle)
        if not self.no_live:
            self.report(LIVE_VIEW)

    def save(self):
        self.saved += 1
        before = self.syscalls
        self.call("sl_on_saved", tp=KEY_TP)
        assert self.syscalls == before

    # ---- time and threads
    def at(self, ms, f, *a):
        self.n += 1
        heapq.heappush(self.q, (self.now + ms, self.n, f, a))

    def svc(self, u, intno, ud):
        nr = u.reg_read(R[7])
        a = [u.reg_read(x) for x in R[:6]]
        self.syscalls += 1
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
            name = bytes(u.mem_read(a[0], 40)).split(b"\0")[0]
            assert (name, a[1]) in ((b"/dev/mem", 0x80000), (b"/tmp_bt/mods/shot_lab.log", 0x441)), (name, hex(a[1]))
            v = 9
        elif nr == 4:
            self.log.append(bytes(u.mem_read(a[1], a[2])).decode().strip())
            v = a[2]
        elif nr == 192:
            if a[4] == 9:
                assert a[2] == 1 and a[3] == 1                                      # read only, shared
                v = PAGES + 0x1000 * [0x4339, 0x430E, 0x467C].index(a[5])
            else:
                v = HEAP + 0x80000                                                  # the draw hub's own page
        elif nr in (6, 91, 0x0F0002, 125, 144):
            v = 0
        else:
            raise AssertionError(f"unexpected system call {nr}")
        u.reg_write(R[0], v)

    def run(self, pc):
        self.sleep = None
        self.u.emu_start(pc | 1, HALT, count=3000000)
        return self.sleep

    def advance(self, ms):
        end = self.now + ms
        while self.q and self.q[0][0] <= end:
            t, _, f, a = heapq.heappop(self.q)
            self.now = max(self.now, t)
            f(*a)
        self.now = end

    REC = HEAP + 0xA000

    def record(self):
        """The loader's record of this mod, as it is when the loader calls sl_life (mod_common/mod_shown.h)."""
        rec = bytearray(0x120)
        rec[:9] = b"Shot Lab\0"
        rec[0x8C:0x8F] = 2, 1, 0
        struct.pack_into("<3I", rec, 0x94, len(MODF["code"]), MODF["bss"], self.base)
        self.u.mem_write(self.REC, bytes(rec))
        self.u.reg_write(R[4], self.REC)

    def shows_err(self):
        return self.u.mem_read(self.REC + 0x8E, 1)[0] == 1

    def call(self, sym, *args, tp=UI_TP, sp=UI_SP):
        """Run one function of the mod to its end on its own thread; time passes while it sleeps."""
        u, ctx = self.u, self.u.context_save()
        for i, v in enumerate(args):
            u.reg_write(R[i], v)
        u.reg_write(TP, tp)
        u.reg_write(SP, sp)
        u.reg_write(LR, HALT | 1)
        pc = self.sym(sym)
        while (ms := self.run(pc)) is not None:
            pc = u.reg_read(PC)
            if self.worker_ctx is not None and sym == "sl_off":                     # let the worker go on meanwhile
                mine = u.context_save()
                self.step_worker(ms)
                u.context_restore(mine)
            else:
                self.advance(ms)
        assert u.reg_read(PC) & ~1 == HALT
        r = u.reg_read(R[0])
        u.context_restore(ctx)
        return r

    worker_ctx = None

    def sym(self, s):
        return self.base + SYMS[s]

    def start(self):
        self.record()
        self.call("sl_life", 1)
        if not self.thread:
            return self
        u = self.u
        u.reg_write(TP, WK_TP)
        u.reg_write(SP, WK_SP)
        u.reg_write(LR, HALT | 1)
        self.wake = self.now
        self.worker_pc = self.thread[0] & ~1
        self.worker_ctx = u.context_save()
        self.go(50)
        return self

    def step_worker(self, ms):
        """Let ms pass; the worker runs whenever its sleep is over."""
        end = self.now + ms
        u = self.u
        while self.worker_ctx is not None and self.wake <= end:
            self.advance(max(0, self.wake - self.now))
            u.context_restore(self.worker_ctx)
            nap = self.run(self.worker_pc)
            if nap is None:
                assert u.reg_read(PC) & ~1 == HALT
                self.worker_ctx = None
                break
            self.worker_pc = u.reg_read(PC)
            self.worker_ctx = u.context_save()
            self.wake = self.now + nap
        self.advance(max(0, end - self.now))

    def go(self, ms):
        while ms > 0:
            d = min(ms, 100)
            self.step_worker(d)
            n, = self.u.mem_read(OBJ + PAINT_N, 1)
            if n:                                                                   # Sony repaints everything
                self.u.mem_write(OBJ + PAINT_N, bytes([n - 1]))
                self.screen = None
            if n or self.now - self.last_draw >= 1000:                              # or, now and then, a small part
                self.last_draw = self.now
                self.draw()
                if self.rects:
                    self.screen = self.text()
                    if self.seen[-1:] != [self.screen]:
                        self.seen.append(self.screen)
            ms -= d

    def draw(self):
        self.rects = []
        self.call("sl_draw")
        assert self.scene == 0

    # ---- the user
    def user(self, ident):
        """A button: the shutter contacts go straight to the camera processor, and every press is an event for the UI."""
        base = {S1: (S1, 1), S1U: (S1, 0), S2: (S2, 1), S2U: (S2, 0)}.get(ident)
        if base and self.wire[base[0]] != base[1]:
            self.wire[base[0]] = base[1]
            if self.direct or self.ui_knows:                                        # wire off: Sony's UI does it, if it knows
                self.contacts(base[0], bool(base[1]))
        if ident in (POWER_OFF, POWER_ON):
            self.power = ident == POWER_ON
        out = self.hook(ident)
        self.events.append((self.now, out, False))
        if ident in (IR, CABLE, BT):
            self.at(6, self.remote)
        return out

    def half(self):
        for i in (S1, S1B, S1C):
            self.user(i)

    def unhalf(self):
        return [self.user(i) for i in (S1U, S1BU, S1CU)]

    def shoot(self, hold=150):
        self.half()
        self.go(200)
        self.user(S2)
        self.go(hold)
        self.user(S2U)
        self.go(30)
        self.unhalf()

    def until(self, what, ms=600000):
        t = self.now
        while what not in self.text():
            assert self.now - t < ms, f"waited for {what!r}, box says {self.text()!r}, log {self.log[-12:]}"
            self.go(100)
        return self

    def off(self):
        t = self.now
        self.call("sl_off", 0)
        assert self.worker_ctx is None and not self.objs and not self.pars and not self.lists
        t = self.now - t
        self.advance(300)
        assert self.idle_hands()
        return t

    def own(self):
        """The mod's shutter commands."""
        return [(m, next(iter(p.values()))[1]) for _, m, p, _ in self.cmds if m in SHUTTER or m == 0x7512]

    def idle_hands(self):
        """Nothing is left "pressed" by the mod, and the shutter button is wired the way Sony had it."""
        return not any(self.held.values()) and not self.s1_state and self.direct != self.sony_off


def symbols():
    from elftools.elf.elffile import ELFFile
    with (MOD.parent / "shot_lab.elf").open("rb") as f:
        t = ELFFile(f).get_section_by_name(".symtab")
        return {s.name: s["st_value"] & ~1 for s in t.iter_symbols() if s["st_info"]["type"] == "STT_FUNC"}


SYMS = symbols()


def step(size, unit=40):
    return (COEF[size] * unit + 0x200) >> 10


# ---------------------------------------------------------------- tests
def test_hooks_are_sonys_bytes():
    """The bytes the loader checks before patching are the real 4.04 bytes, and nobody jumps into the patched range."""
    for va, n, _, h in MODF["hooks"]:
        orig = [h[i:i + n] for i in (8, 6)]
        real = OBJ_BYTES[va - REF["libObj.so"]:][:n]
        assert real in h, (hex(va), real.hex(), orig)
        assert va % 4 == 0 and n == 12
    assert sorted(h[0] for h in MODF["hooks"]) == [0x069D1078, 0x06B23FAC, 0x06B8B0F8]


def hooked(site, end, regs, prepare):
    """Registers and stack after Sony's own instructions, then after the patched ones."""
    out = []
    for patched in (False, True):
        c = Cam()
        u = c.u
        for a in list(c.fn):
            pass
        u.mem_write(OBJ, OBJ_BYTES)
        prepare(c)
        if patched:
            h = next(h for h in MODF["hooks"] if h[0] - REF["libObj.so"] == site)
            t = bytearray(h[3][24:24 + 16])
            tgt, = struct.unpack_from("<I", t, h[2])
            struct.pack_into("<I", t, h[2], (c.base + tgt) | 1)
            u.mem_write(OBJ + site, bytes(t[:12]))
        for r, v in regs.items():
            u.reg_write(R[r], v)
        u.reg_write(SP, UI_SP - 0x200)
        u.reg_write(LR, 0x0A0A0A0B)
        u.mem_write(UI_SP - 0x1000, b"\0" * 0x1000)
        u.emu_start((OBJ + site) | 1, OBJ + end, count=5000)
        assert u.reg_read(PC) & ~1 == OBJ + end, hex(u.reg_read(PC))
        sp = u.reg_read(SP)
        out.append(([u.reg_read(x) for x in R], sp, bytes(u.mem_read(sp, UI_SP - sp)), c))
    return out


def test_push_hook_is_invisible():
    fun, seen = HEAP + 0x2000, []

    def prepare(c):
        u = c.u
        u.mem_write(HEAP + 0x3000, struct.pack("<III", HEAP + 0x3100, 0, fun | 1))
        u.mem_write(HEAP + 0x3100, struct.pack("<IIII", 0x111, 0x222, 0x333, 0x444))
        u.mem_write(HEAP + 0x4000, struct.pack("<IIBB", 0, S2, 4, 1))
        u.mem_write(fun, bytes.fromhex("0120022103224ff0070c7047"))        # movs r0,#1 r1,#2 r2,#3; mov.w r12,#7; bx lr
        u.hook_add(UC_HOOK_CODE, lambda u, a, s, d: seen.append((u.reg_read(R[0]), u.reg_read(R[1]))), begin=fun, end=fun)

    a, b = hooked(0x863FAC, 0x863FB8, {0: 9, 4: HEAP + 0x3000, 5: HEAP + 0x4000, 6: 66, 7: 77, 8: 1, 9: 99, 10: 100, 11: 111}, prepare)
    assert a[:3] == b[:3], (a[:2], b[:2])
    assert seen == [(0x222, HEAP + 0x4000)] * 2


def test_save_hook_is_invisible():
    a, b = hooked(0x8CB0F8, 0x8CB106, {i: 0x1000 + i for i in range(13)}, lambda c: None)
    a[0][1] = a[0][1]
    assert a[:3] == b[:3], ([hex(x) for x in a[0]], [hex(x) for x in b[0]])
    assert a[0][1] == OBJ + 0xF20A94                                       # "WriteStillComp()"


def test_rule_hook():
    """Invisible while no set runs (Sony's own rule decides); "no" and nothing else while one does."""
    fun = OBJ + 0x71F308

    def prepare(c):
        c.u.mem_write(fun, bytes.fromhex("0120022103224ff0070c7047"))      # movs r0,#1 r1,#2 r2,#3; mov.w r12,#7; bx lr
    regs = {0: 0x5555, 1: 1, 4: 44, 5: 55, 6: 66, 7: 77, 8: 88, 9: 99, 10: 100, 11: 111}
    a, b = hooked(0x711078, 0x711084, regs, prepare)
    assert a[:3] == b[:3], (a[:2], b[:2])
    for on, run, off, asked in ((1, 0, 0, 1), (1, 2, 0, 1), (1, 0, 1, 1), (1, 2, 1, 0), (0, 2, 1, 1)):
        c = Cam().start()
        for k, v in (("run", run), ("wire_off", off)):
            c.u.mem_write(c.st + F[k], struct.pack("<I", v))
        seen = []
        c.fn[OBJ + 0x710E90] = lambda r: seen.append(r[:2])
        for i in range(4, 12):
            c.u.reg_write(R[i], 0x700 + i)
        c.u.reg_write(SP, UI_SP - 0x100)
        c.u.reg_write(LR, HALT | 1)
        c.u.reg_write(R[0], 0x5555)
        c.u.reg_write(R[1], on)
        c.u.emu_start(c.sym("sl_rule_hook") | 1, HALT, count=5000)
        assert seen == [[0x5555, on]] * asked, (on, run, off, seen)
        assert [c.u.reg_read(R[i]) for i in range(4, 12)] == [0x700 + i for i in range(4, 12)]
        assert c.u.reg_read(SP) == UI_SP - 0x100 and (asked or c.u.reg_read(R[0]) == 0)


def test_refuses_unknown_firmware():
    c = Cam(bad_bytes=True).start()
    assert c.thread is None and any(x.startswith("sl_refused") for x in c.log)
    assert c.shows_err() and not Cam().start().shows_err()               # the MODS page must not say ON
    c.shoot()
    assert not c.own() and not c.cmds


def test_focus_stack():
    c = Cam(cfg=(STACK, 2, 2, 2)).start()                               # 5 shots, size 3, 3 steps, farther
    c.half()
    c.go(300)
    assert c.text() == c.screen == "FOCUS STACK 5 - PRESS SHUTTER"
    c.unhalf()
    c.shoot()
    c.until("DONE")
    pos = [s[1] for s in c.shots]
    assert pos == [12000 + i * 3 * step(3) for i in range(5)], pos
    assert c.own() == [] and c.remotes == 4 and c.idle_hands()             # Sony's own code takes the pictures
    assert [h[1] for h in c.how] == [1, 0, 0, 0, 0] and c.ael == 1         # with your exposure locked meanwhile
    assert c.lens - 12000 in range(-step(1), step(1) + 1), c.lens          # back at the start
    assert not c.shots[0][2] and all(s[2] for s in c.shots[1:])            # MF for the mod's own shots
    assert not c.mf and c.cmds[-1][2] == {0x95DF: ("i", 0x138)}            # and AF-S again afterwards
    c.go(300)
    assert c.af_runs == 2 and c.text() == c.screen == "DONE 5"
    want = ["FOCUS STACK 5 - PRESS SHUTTER"] + [f"FOCUS STACK {i}/5" for i in range(1, 5)] + ["FOCUS BACK TO START", "DONE 5"]
    assert [x for x in c.seen if x != "FOCUS STACK 5/5"] == want, c.seen
    c.go(6000)
    assert c.screen is None                                                # nothing of the box stays behind
    assert c.off() < 200


def test_without_the_remotes_event():
    """A camera that does nothing on it: Sony's self-timer commands take over, and the next set knows that at once."""
    c = Cam(cfg=(STACK, 2, 2, 2), ir=False).start()
    c.shoot()
    c.until("DONE 5")
    assert [s[1] for s in c.shots] == [12000 + i * 3 * step(3) for i in range(5)]
    assert c.own() == [WIRE_OFF] + PRESS * 4 + [WIRE_ON] and c.remotes == 1 and c.idle_hands()
    t = c.now
    c.go(500)
    c.shoot()
    c.until("DONE 5")
    assert len(c.shots) == 10 and c.remotes == 1 and c.now - t < 8000 and c.idle_hands()
    c.ir = True                                                            # and the other way round: now only the event works
    c.shutter = lambda x: 0xA000
    c.go(500)
    c.shoot()
    c.until("DONE 5")
    assert len(c.shots) == 15 and c.idle_hands()
    for _ in range(2):
        c.go(500)
        n = c.remotes
        c.shoot()
        c.until("DONE 5")
        assert c.remotes == n + 4


def test_all_af_kinds_come_back():
    want = {1: 0x138, 2: 0x139, 3: 0x13A, 4: 0x13B, 5: 0x13C, 6: 0x13D, 7: 0x408, 8: 0xB47}
    for kind, val in want.items():
        c = Cam(cfg=(STACK, 1), focus=(2, 2, kind)).start()
        c.shoot()
        c.until("DONE")
        assert [x[2][0x95DF][1] for x in c.cmds if x[1] == 0x7564] == [0x137, val]


def test_mf_is_left_alone():
    c = Cam(cfg=(STACK, 1, 0, 0, 1), focus=(1, 1, 1)).start()
    c.shoot()
    c.until("DONE")
    assert not [x for x in c.cmds if x[1] == 0x7564] and [s[1] for s in c.shots] == [12000 - i * step(1) for i in range(3)]


def test_both_ways():
    c = Cam(cfg=(STACK, 3, 3, 1, 2)).start()                               # 9 shots, size 4, 2 steps, both ways
    c.shoot()
    c.until("DONE")
    s = 2 * step(4)
    assert [x[1] for x in c.shots] == [12000] + [12000 + i * s for i in (-4, -3, -2, -1, 1, 2, 3, 4)]
    assert abs(c.lens - 12000) <= step(2)


def test_even_count_both_ways():
    c = Cam(cfg=(STACK, 4, 1, 0, 2)).start()                               # 20 shots
    c.shoot()
    c.until("DONE")
    s = step(2)
    assert sorted(x[1] for x in c.shots) == [12000 + i * s for i in range(-9, 11)]


def test_stops_at_the_end_of_the_lens():
    c = Cam(cfg=(STACK, 4, 5), lens=31000).start()                   # 20 big steps, only a few fit
    c.shoot()
    c.until("END OF FOCUS")
    assert len(c.shots) < 8 and c.shots[-1][1] == 0x7FFF
    assert abs(c.lens - 31000) <= step(6), c.lens
    assert not c.mf


def test_focus_waits_for_the_exposure():
    """RAW+JPEG style double reports: the second one arrives while the next picture is being taken."""
    for dup in (60, 400, 700, 1500):
        c = Cam(cfg=(STACK, 3, 3), exposure=2000, dup=dup).start()   # f_send asserts: never while exposing
        c.shoot(hold=100)
        c.until("DONE")
        assert [s[1] for s in c.shots] == [12000 + i * step(4) for i in range(9)], dup


def test_series_and_pause():
    c = Cam(cfg=(SERIES, 2, 5, 5, 0, 0, 3)).start()                           # 5 shots, 5 s pause; focus settings ignored
    c.shoot()
    c.until("DONE")
    assert len(c.shots) == 5 and not [x for x in c.cmds if x[1] == 0x650A]
    gaps = [b[0] - a[0] for a, b in zip(c.shots, c.shots[1:])]
    assert all(5000 < g < 7500 for g in gaps), gaps
    assert [f"PHOTO 2 IN {i} S" for i in (5, 4, 3, 2, 1)] == [x for x in c.seen if x.startswith("PHOTO 2 IN")], c.seen


def test_stays_awake():
    """Power save can be as short as 10 s: Sony's sleep timer is wound up all through a set and a timed bulb, never when idle."""
    c = Cam(cfg=(SERIES, 1, 0, 0, 0, 0, 5)).start()                           # 30 s between pictures
    c.go(20000)
    assert not c.awake
    t = c.now
    c.shoot()
    c.until("DONE")
    times = [t] + c.awake + [c.now]
    assert max(b - a for a, b in zip(times, times[1:])) < 5500 and len(c.awake) >= 11
    n = len(c.awake)
    c.go(20000)
    assert len(c.awake) == n


def test_your_press_during_the_mods_own():
    """A press of yours stops a set at any moment. The picture being taken is finished, and nothing stays "pressed"."""
    for full in (0, 1, 2, 3):
        for ms in range(0, 640, 40):
            c = Cam(cfg=(SERIES, 3), exposure=200, ir=full > 1).start()
            c.shoot()
            c.until("SERIES 2/9")
            c.go(ms)
            if full & 1:
                c.shoot()
            else:
                c.half()
                c.go(120)
                c.unhalf()
            c.go(3000)
            assert c.text().startswith("STOPPED AT ") and c.get("run") == 0, (full, ms, c.text())
            assert c.idle_hands() and not c.exposing and not c.mf, (full, ms)
            n = len(c.shots)
            c.shoot()
            c.until("DONE 9")
            assert len(c.shots) == n + 9


def test_one_picture_each_in_continuous_drive():
    for ir in (True, False):
        one_each(ir)


def one_each(ir):
    c = Cam(cfg=(SERIES, 2), burst=True, ir=ir).start()
    c.shoot(hold=400)                                                      # you hold it a little too long: several
    n = c.own().count(START)
    c.until("DONE")
    assert n == 0 and c.own() == ([] if ir else [WIRE_OFF] + PRESS * 4 + [WIRE_ON]) and len(c.shots) > 5
    c.go(3000)
    first = [s for s in c.shots if not s[2]]
    assert len(first) >= 2 and len(c.shots) - len(first) == 4


def test_with_sonys_self_timer():
    """The wire is off then: your press takes its picture 2 s later, by Sony's own commands. The mod's come at once."""
    c = Cam(cfg=(SERIES, 1), timer=2000).start()
    c.shoot()
    c.until("DONE 3")
    assert len(c.shots) == 3 and c.shots[0][0] > 2000 and c.shots[2][0] - c.shots[1][0] < 1500
    assert c.own() == PRESS * 2 and c.idle_hands()                         # and the wire is none of the mod's business


def test_the_wire_always_comes_back():
    """With a UI that does or does not act on the button meanwhile, and a power switch turned off in the middle of a set."""
    for kw in (dict(ui_knows=False, ir=False), dict(ir=False)):
        c = Cam(cfg=(STACK, 2, 2), **kw).start()
        c.shoot()
        c.until("DONE 5")
        assert [s[1] for s in c.shots] == [12000 + i * step(3) for i in range(5)] and c.idle_hands(), kw
        c.shoot()
        c.until("2/5")
        c.shoot()
        c.until("STOPPED AT")
        c.go(500)
        assert c.idle_hands(), kw
    c = Cam(cfg=(STACK, 2, 2), ir=False).start()
    c.shoot()
    c.until("3/5")
    assert not c.direct
    c.user(POWER_OFF)
    c.go(5000)
    assert not c.direct                                                    # the camera takes no commands now
    c.user(POWER_ON)
    c.go(2500)
    assert c.idle_hands() and not c.mf


def test_camera_busy():
    """A full buffer: refused, or accepted and then ignored. The set goes on when there is room again."""
    for code, ir in ((0xA000, False), (0, False), (0xA000, True), (0, True)):
        c = Cam(cfg=(STACK, 2, 2), full_until=22000, full_code=code, ir=ir).start()
        c.shoot()
        c.go(15000)
        assert len(c.shots) == 1
        c.until("DONE 5", 30000)
        assert [s[1] for s in c.shots] == [12000 + i * step(3) for i in range(5)]


def test_camera_reports():
    """Reports that come late or at once, that say nothing about live view or do not come at all, and a camera whose resting
    state looks different after the first picture. RAW+JPEG style second files on top."""
    for dup in (0, 400):
        for kw in (dict(lag=0), dict(lag=300, exposure=400), dict(no_live=True), dict(mute=True), dict(odd_path=True), dict(exposure=1500, mute=True)):
            c = Cam(cfg=(STACK, 2, 2), dup=dup, **kw).start()
            c.go(1000)
            c.shoot()
            c.until("DONE 5", 60000)
            assert [s[1] for s in c.shots] == [12000 + i * step(3) for i in range(5)], (kw, dup)
            assert c.idle_hands() and not c.mf
            t = [b[0] - a[0] for a, b in zip(c.shots, c.shots[1:])]
            assert max(t) < (3500 if "mute" in kw or "no_live" in kw else 1500) + kw.get("exposure", 0), (kw, dup, t)


def test_long_exposures():
    c = Cam(cfg=(SERIES, 1), exposure=60000, write=2000).start()
    c.shoot()
    c.until("DONE")
    assert len(c.shots) == 3


def test_cancel():
    for key in (S1, S2, MENU, PLAY, FN, ENTER, C1, TRASH, UP, DOWN, LEFT, RIGHT, MOVIE, AEL, DIAL, POWER_OFF):
        c = Cam(cfg=(STACK, 4, 2, 1, 0, 0, 2), ir=False).start()
        c.shoot()
        c.until("PHOTO 5 IN")
        c.go(300)
        n = len(c.shots)
        assert c.user(key) == key                                          # Sony still gets the button
        if key in (S1, S2):
            c.go(200)
            assert not c.direct                                            # not while your finger is on the button
            c.user(key - 1)
        c.go(4000)
        assert c.text() in (("STOPPED AT 4", "STOPPED AT 5") if key != POWER_OFF else ("FOCUS STACK 20 - PRESS SHUTTER",)), (hex(key), c.text())
        assert len(c.shots) == n + (key == S2) and c.get("run") == 0 and not c.mf
        if key == POWER_OFF:                                               # the camera takes no commands until it is on again
            assert not c.direct and not any(m == 0x7512 for _, m, _, _ in c.cmds[-2:])
            c.user(POWER_ON)
            c.go(1500)
        assert c.idle_hands()
        assert abs(c.lens - 12000) <= step(2) or key == POWER_OFF
        c.draw()
        assert bool(c.rects) == (key in (S1, S2, MOVIE, AEL)), hex(key)    # nothing on top of a menu
        if key in (UP, MENU):
            c.half()
            c.go(300)
            assert c.screen == "FOCUS STACK 20 - PRESS SHUTTER"            # the next half press brings the box back


def test_box_leaves_sonys_menus_alone():
    """No set runs, the box still shows for 4 s after a half press, and you open the drive menu (left) or Fn."""
    for key in (LEFT, UP, FN, MENU, PLAY, ENTER):
        c = Cam(cfg=(SERIES, 2)).start()
        c.half()
        c.go(300)
        c.unhalf()
        c.go(300)
        assert c.screen
        assert c.user(key) == key
        c.go(400)
        assert c.screen is None, hex(key)


def test_runs_again_after_a_cancel():
    c = Cam(cfg=(STACK, 2, 1, 0, 0, 0, 1)).start()
    c.shoot()
    c.until("PHOTO 3 IN")
    c.user(S2)
    c.go(3000)
    c.user(S2U)
    c.until("STOPPED AT")
    c.go(500)
    n = len(c.shots)
    c.shoot()
    c.until("DONE 5")
    assert len(c.shots) - n == 5


def test_power_switch_in_the_middle():
    for n in (2, 0):                                                       # 5 pictures / one per press
        c = Cam(cfg=(STACK, n, 2, 0, 0, 0, 2)).start()
        for _ in range(1 if n else 2):
            c.shoot()
            c.go(3000)
        assert c.mf and c.lens != 12000 and c.ael == (0 if n else 1)
        shots, k = len(c.shots), len(c.cmds)
        c.user(POWER_OFF)
        c.go(3000)
        assert [x[1] for x in c.cmds[k:]] == [0x7564] and not c.mf, c.cmds[k:]     # the AF mode, and no lens moves
        assert len(c.shots) == shots and c.screen is None
        c.user(POWER_ON)
        c.go(20000)
        assert len(c.shots) == shots                                       # it does not go on by itself
        c.half()
        c.go(600)
        assert c.screen == ("FOCUS STACK 5 - PRESS SHUTTER" if n else "STEP EACH SHOT - PRESS SHUTTER") and not c.mf
        assert c.get("locked") == 0 and c.ael == 1
        c.unhalf()
        if n:
            c.shoot()
            c.until("DONE 5")
            assert len(c.shots) == shots + 5


def test_af_comes_back_after_the_answer_busy():
    """The camera answers "busy" (-1) to the change to MF, but makes it all the same: your AF mode must still come back."""
    for lose in ((), (1,)):                                       # (1,): it really did not take it
        c = Cam(cfg=(STACK, 1), lose=lose)
        c.busy_modes = (1,)
        c.start().shoot()
        c.go(12000) if lose else c.until("DONE 3")                # still in AF: Sony refuses the focus steps, the set ends
        assert not c.mf and c.get("run") == 0 and c.get("locked") == 0 and [x[2][0x95DF][1] for x in c.cmds if x[1] == 0x7564] == [0x137, 0x138], lose


def test_af_comes_back_even_if_a_command_is_lost():
    c = Cam(cfg=(STACK, 1), lose=(2,)).start()                    # 1 = to MF, 2 = back to AF
    c.shoot()
    c.until("DONE 3")
    assert not c.mf and c.mode_cmds == 3
    c = Cam(cfg=(STACK, 1), lose=(2, 3, 4)).start()
    c.shoot()
    c.until("CAMERA IS STILL IN MF: SET IT TO AF")
    assert c.mf and "sl_af_lost 00000138" in c.log


def test_switched_off_in_the_middle():
    c = Cam(cfg=(STACK, 4, 2, 1)).start()
    c.shoot()
    c.until("3/20")
    c.go(180)
    ms = c.off()
    assert ms < 1500 and c.u.mem_read(OBJ + PAINT_N, 1)[0] == 2, ms        # and the box is wiped off the screen
    assert not c.mf
    n = len(c.events)
    c.shoot()
    assert len(c.events) == n + 8 and c.get("magic") == 0
    for ms in range(0, 1200, 70):                                          # at any moment
        c = Cam(cfg=(STACK, 3, 2, 1), exposure=300).start()
        c.shoot()
        c.until("2/9")
        c.go(ms)
        assert c.off() < 2500 and c.idle_hands() and not c.mf, ms


def test_no_picture():
    c = Cam(cfg=(SERIES, 2), broken=True).start()                          # the user's press takes nothing
    c.shoot()
    c.go(210000)
    assert c.get("run") == 0 and not c.own()
    c = Cam(cfg=(SERIES, 3), dead_after=3).start()                         # card full after three
    c.shoot()
    c.until("NO PICTURE", 90000)
    assert c.text() == "NO PICTURE AT 3" and len(c.shots) == 3 and not c.mf and c.idle_hands()
    c = Cam(cfg=(SERIES, 3), dead_after=3).start()
    c.shoot()
    c.until("3/9")
    c.go(20000)
    c.user(MENU)                                                           # you need not wait for it to give up
    c.go(5000)
    assert c.text() == "STOPPED AT 3" and c.idle_hands()


def test_focus_refused():
    c = Cam(cfg=(STACK, 2, 1), refuse=True).start()
    c.shoot()
    c.until("FOCUS REFUSED")
    assert len(c.shots) == 1 and not c.mf


def test_waits_until_mf_is_on():
    """Sony refuses focus steps until the change to MF has gone through, or while the camera is busy."""
    c = Cam(cfg=(STACK, 2, 2), mf_delay=1400).start()
    c.shoot()
    c.until("DONE")
    assert [s[1] for s in c.shots] == [12000 + i * step(3) for i in range(5)]
    assert any(x.startswith("sl_wait_focus 000009cb") for x in c.log)
    c = Cam(cfg=(STACK, 1, 2), focus=(1, 1, 1), busy_until=4000).start()
    c.shoot()
    c.until("DONE")
    assert [s[1] for s in c.shots] == [12000 + i * step(3) for i in range(3)]


def test_lens_switch_on_mf():
    for n in (2, 0):
        c = Cam(cfg=(STACK, n, 2), focus=(1, 2, 1), lens_mf=True).start()
        c.half()
        c.go(400)
        assert c.screen == "CANNOT MOVE FOCUS: SET LENS SWITCH TO AF"                          # said before a picture is wasted
        c.unhalf()
        c.go(5000)
        c.shoot()
        c.go(8000)
        assert len(c.shots) == 1 and c.lens == 12000 and "CANNOT MOVE FOCUS: SET LENS SWITCH TO AF" in c.seen[-2:], c.seen
        assert any(x == "sl_blocked 00000913" for x in c.log), c.log


def test_sonys_table_says_so():
    """The rules the simulation uses, read from the table in Sony's own library."""
    from elftools.elf.elffile import ELFFile
    with (LIB / "libSysDef.so").open("rb") as f:
        e = ELFFile(f)
        a = next(s["st_value"] for s in e.get_section_by_name(".dynsym").iter_symbols() if s.name == "_ZN6DefInh9sm_refTblE")
        seg = next(s for s in e.iter_segments() if s["p_type"] == "PT_LOAD" and s["p_vaddr"] <= a < s["p_vaddr"] + s["p_filesz"])
        f.seek(a - seg["p_vaddr"] + seg["p_offset"] + 0x346 * 772)
        row = struct.unpack("<193I", f.read(772))
    on = {i * 32 + b for i, v in enumerate(row) for b in range(32) if v >> b & 1}
    assert LENS_ON_MF in on and set(AF_CONDITION.values()) <= on and 0x9CA not in on and 0x9D0 not in on


def test_step_each_shot():
    c = Cam(cfg=(STACK, 0, 2, 0, 1)).start()                               # one per press, closer
    for i in range(5):
        c.go(1500)
        c.shoot()
        c.go(1500)
        assert c.text() == c.screen == f"STEP EACH SHOT {i + 1} - MENU ENDS IT" and c.mf
    assert [s[1] for s in c.shots] == [12000 - i * step(3) for i in range(5)]
    c.user(MENU)
    c.go(1500)
    assert c.text() == "DONE 5 - FOCUS BACK TO START"
    assert abs(c.lens - 12000) <= step(1) and not c.mf and not c.own() and not c.remotes and not c.ui_calls
    c = Cam(cfg=(STACK, 0, 5), lens=31000).start()                         # as far as the lens goes
    while "END OF FOCUS" not in c.text():
        c.shoot()
        c.go(2500)
        assert len(c.shots) < 9
    assert c.text().endswith(" - FOCUS BACK TO START") and abs(c.lens - 31000) <= step(6) and not c.mf


def test_mode_change_mid_set():
    c = Cam(cfg=(STACK, 0, 2)).start()
    c.shoot()
    c.go(1500)
    assert c.mf
    c.u.mem_write(c.st, bytes([SERIES]))
    c.call("sl_cfg", 2)
    c.go(600)
    assert not c.mf and c.text().startswith("SERIES 3")


# ---- exposure
def evs(c):
    """The pictures' brightness in steps, seen from yours."""
    return [h[0] - c.how[0][0] for h in c.how]


HDR_CAMERAS = (dict(mode=P), dict(mode=AV, bias=-2), dict(mode=TV, per_ev=2, bias=1), dict(mode=MAN), dict(mode=MAN, iso=11),
               dict(mode=MAN, iso=20, click=1, tv="1/125"), dict(mode=MAN, iso=11, per_ev=2, tv="1/10"), dict(mode=MAN, iso=75, ex_lag=300),
               dict(mode=AV, ex_lag=300))


def test_hdr_bracket():
    """P, A, S and M with auto ISO: the exposure compensation. M with a fixed ISO: the shutter speed dial, whichever way it turns."""
    for kw in HDR_CAMERAS:
        c = Cam(cfg=(HDR, 2, 0, 0, 0, 1), **kw).start()                    # 5 pictures, 2 EV apart
        before = c.tv, c.bias, c.ael
        c.half()
        c.go(300)
        assert c.screen == "HDR 5 X 2 EV - PRESS SHUTTER"
        c.unhalf()
        c.shoot()
        c.until("DONE")
        assert evs(c) == [i * 2 * c.per_ev for i in (0, -1, 1, -2, 2)], (kw, evs(c), c.log[-12:])
        assert c.text() == "DONE 5" and (c.tv, c.bias, c.ael) == before and c.idle_hands() and not c.mf, (kw, c.log[-12:])
        assert all(s[2] and s[1] == 12000 for s in c.shots[1:]) and "HDR 2/5" in c.seen
        assert bool(c.click_cmds) == (kw["mode"] == MAN and "iso" in kw)


def test_hdr_as_far_as_the_camera_goes():
    for kw, want in ((dict(mode=MAN, iso=11, tv="1/2000"), (0, -2, 3, 6)), (dict(mode=MAN, iso=11, tv="30"), (0, -3, -6)),
                     (dict(mode=MAN, iso=11, tv="1/8000"), (0, 3, 6)), (dict(mode=AV, bias=9), (0, -3, 2, -6)), (dict(mode=AV), (0, -3, 3, -5, 5))):
        c = Cam(cfg=(HDR, 2, 0, 0, 0, 2), **kw).start()                    # 5 pictures, 3 EV apart
        before = c.tv, c.bias
        c.shoot()
        c.until("DONE")
        assert evs(c) == [3 * i for i in want] and (c.tv, c.bias) == before, (kw, evs(c), c.log[-12:])
        assert c.text() == ("DONE 5" if len(want) == 5 else f"DONE {len(want)} OF 5 - NO MORE RANGE"), c.text()


def test_hdr_not_possible():
    for kw, text, early in ((dict(mode=AUTO), "HDR NEEDS THE DIAL ON P/A/S/M", 1), (dict(mode=MAN, iso=11, tv="BULB"), "HDR DOES NOT WORK WITH BULB", 1),
                            (dict(mode=AV, ev_dial=True), "HDR: CAMERA KEEPS ITS EXPOSURE", 0)):
        c = Cam(cfg=(HDR, 2, 0, 0, 0, 1), **kw).start()
        c.half()
        c.go(400)
        assert (c.screen == text) == bool(early), (kw, c.screen, c.seen, c.log[-5:])   # said before a picture is wasted, if it can be
        c.unhalf()
        c.go(5000)
        c.shoot()
        c.go(24000)
        assert c.seen[-1] == text and len(c.shots) == 1 and c.get("run") == 0 and not c.mf and c.idle_hands()


def test_hdr_with_lost_clicks():
    for lose in ((1,), (2,), (3,), (2, 3), (4,), (5,), (6,)):
        c = Cam(cfg=(HDR, 2, 0, 0, 0, 0), mode=MAN, iso=11, lose_clicks=lose).start()
        tv = c.tv
        c.shoot()
        c.until("DONE 5", 60000)
        assert evs(c) == [0, -3, 3, -6, 6] and c.tv == tv, (lose, evs(c), c.log[-12:])


def test_hdr_slow_screen():
    """The screen shows a new exposure seconds after the command (seen in the virtual camera): late is not lost, nothing may be sent twice."""
    for kw in (dict(mode=MAN, iso=11), dict(mode=MAN, iso=11, click=1, tv="1/125"), dict(mode=MAN, iso=75, per_ev=2, tv="1/8000"), dict(mode=AV), dict(mode=TV)):
        for ex_lag in (900, 2200, 4500):
            c = Cam(cfg=(HDR, 2, 0, 0, 0, 0), ex_lag=ex_lag, **kw).start()
            before, far = (c.tv, c.bias), []
            real = c.set_exp
            c.set_exp = lambda k, v: (far.append(v), real(k, v))
            c.shoot()
            c.until("DONE", 200000)
            step = [i * c.per_ev for i in ((0, 1, 2) if kw.get("tv") == "1/8000" else (0, -1, 1, -2, 2))]
            assert evs(c) == step and (c.tv, c.bias) == before, (kw, ex_lag, evs(c), c.log[-14:])
            assert len(far) <= len(step) + 3, (kw, ex_lag, far)               # one command each, one or two to learn the dial, one back
            assert c.tv != 0 or before[0] == 0


def test_hdr_stopped_with_slow_screen():
    for kw in (dict(mode=AV), dict(mode=MAN, iso=11)):
        for ms in range(0, 9000, 700):
            c = Cam(cfg=(HDR, 3, 0, 0, 0, 0), ex_lag=2500, **kw).start()
            before = c.tv, c.bias
            c.shoot()
            c.until("HDR 3/9", 60000)
            c.go(ms)
            c.user(S1)
            c.go(100)
            c.user(S1U)
            c.go(40000)
            assert (c.tv, c.bias) == before and not c.get("run") and not c.get("ex_owed"), (kw, ms, c.tv, c.bias, before, c.log[-14:])


def test_hdr_stopped():
    """Your exposure comes back, however a bracket ends."""
    for kw in (dict(mode=AV), dict(mode=MAN, iso=11)):
        for key in (S1, MENU, DIAL, POWER_OFF, None):
            for ms in range(0, 1300, 180):
                c = Cam(cfg=(HDR, 3, 0, 0, 0, 0), exposure=200, **kw).start()
                before = c.tv, c.bias, c.ael
                c.shoot()
                c.until("HDR 3/9")
                c.go(ms)
                if key is None:
                    c.off()
                    c.advance(300)
                else:
                    c.user(key)
                    if key == DIAL:                                        # to another mode, and back again
                        c.exp_mode = TV if kw["mode"] == MAN else P
                        c.ui_soon()
                    c.go(100)
                    if key == S1:
                        c.user(S1U)
                    c.go(4000)
                    if key == POWER_OFF:
                        assert c.get("run") == 0
                        c.user(POWER_ON)
                    if key == DIAL:
                        c.user(DIAL)
                        c.exp_mode = kw["mode"]
                        c.ui_soon()
                    c.go(4000)
                    assert not c.get("ex_owed"), (kw, key, ms, c.log[-12:])
                assert (c.tv, c.bias, c.ael) == before and not c.mf, (kw, key, ms, c.tv, c.bias, c.ael, before, c.log[-14:])


def test_owed_exposure_lets_the_camera_sleep():
    """Mode dial moved in the middle of a bracket and left there: no endless tries (each one winds up the sleep timer)."""
    c = Cam(cfg=(HDR, 3), mode=MAN, iso=11).start()
    tv = c.tv
    c.shoot()
    c.until("HDR 3/9")
    c.user(DIAL)
    c.exp_mode = AV
    c.ui_soon()
    c.go(20000)
    n = len(c.events)
    c.go(60000)
    assert len(c.events) == n and c.get("ex_owed") and c.tv != tv
    c.exp_mode = MAN
    c.ui_soon()
    c.user(DIAL)
    c.go(3000)
    assert c.tv == tv and not c.get("ex_owed")


def test_hdr_stack():
    c = Cam(cfg=(BOTH, 1, 2, 1, 0, 1)).start()                             # 3 places, size 3, 2 steps, farther, 2 EV
    c.half()
    c.go(300)
    assert c.screen == "HDR STACK 3 X 3 - PRESS SHUTTER"
    c.unhalf()
    c.shoot()
    c.until("DONE")
    d = 2 * step(3)
    assert [s[1] for s in c.shots] == [12000 + i * d for i in range(3) for _ in range(3)] and evs(c) == [0, -6, 6] * 3
    assert c.text() == "DONE 9" and c.bias == 0 and abs(c.lens - 12000) <= step(1) and not c.mf and "HDR STACK 4/9" in c.seen
    c = Cam(cfg=(BOTH, 2, 2, 1, 2, 0), mode=MAN, iso=11).start()           # 5 places, both ways, 1 EV, with the dial
    tv = c.tv
    c.shoot()
    c.until("DONE")
    assert [s[1] for s in c.shots] == [12000 + i * d for i in (0, -2, -1, 1, 2) for _ in range(3)] and evs(c) == [0, -3, 3] * 5
    assert c.tv == tv and abs(c.lens - 12000) <= step(1)
    c = Cam(cfg=(BOTH, 5, 5, 0, 0, 1), lens=31000).start()                 # to the end of the lens
    c.shoot()
    c.until("END OF FOCUS")
    assert len(c.shots) % 3 == 0 and evs(c) == [0, -6, 6] * (len(c.shots) // 3) and abs(c.lens - 31000) <= step(6) and c.bias == 0
    c = Cam(cfg=(BOTH, 1, 2, 1, 0, 1), mode=AUTO).start()                  # no HDR in this mode: no stack either
    c.shoot()
    c.until("HDR NEEDS THE DIAL")
    assert len(c.shots) == 1 and c.lens == 12000


def test_no_limit():
    c = Cam(cfg=(STACK, 5, 5), lens=28000).start()
    c.shoot()
    c.until("END OF FOCUS")
    assert 5 < len(c.shots) < 14 and c.shots[-1][1] == 0x7FFF and abs(c.lens - 28000) <= step(6) and "FOCUS STACK 2" in c.seen
    c = Cam(cfg=(SERIES, 5)).start()
    c.shoot()
    c.until("SERIES 30")
    c.user(MENU)
    c.go(2000)
    assert c.text().startswith("STOPPED AT 3") and c.ael == 1


def test_exposure_is_held():
    for kw, held in ((dict(mode=AV), 1), (dict(mode=MAN), 1), (dict(mode=MAN, iso=11), 0), (dict(mode=AV, ael=0), 0), (dict(mode=AUTO), 0)):
        for how in ("end", "stop", "off", "power"):
            c = Cam(cfg=(SERIES, 3), **kw).start()
            before = c.ael
            c.shoot()
            c.until("SERIES 4/9")
            assert c.ael == (0 if held else before), (kw, how)
            if how == "end":
                c.until("DONE 9")
            elif how == "off":
                c.off()
                c.advance(200)
            else:
                c.user(MENU if how == "stop" else POWER_OFF)
                c.go(3000)
                if how == "power":
                    c.user(POWER_ON)
                    c.go(3000)
            assert c.ael == before and [x for x in c.ui_calls if x[0] == "ael"] == [("ael", 0), ("ael", 1)] * held, (kw, how, c.ui_calls)


def test_a_remote_of_yours():
    """The first picture may come from any of Sony's remotes, and so may the end of a set."""
    for key in (IR, CABLE, BT):
        c = Cam(cfg=(STACK, 2, 2)).start()
        assert c.user(key) == key
        c.until("DONE 5", 20000)
        assert [s[1] for s in c.shots] == [12000 + i * step(3) for i in range(5)]
        c.go(6000)
        c.user(key)
        c.until("2/5")
        c.user(key)
        c.until("STOPPED AT")
        assert c.idle_hands() and not c.mf
        c.go(2000)
        n = len(c.shots)
        c.user(key)
        c.until("DONE 5", 20000)
        assert len(c.shots) == n + 5


def test_bulb():
    c = Cam(cfg=(BULB,), exposure=None).start()           # 1 minute
    c.half()
    c.go(400)
    assert c.text() == c.screen == "BULB 1 MIN - HOLD HALF PRESS 2 S"
    c.go(2000)
    assert c.text() == c.screen == "LET GO: BULB 1 MIN"
    c.unhalf()
    c.go(700)
    assert not c.shots and c.screen == "BULB STARTS"                       # your finger is off the camera first
    c.go(1000)
    assert c.exposing and c.text().startswith("BULB 0:") or c.text().startswith("BULB 1:00")
    c.go(62000)
    assert not c.exposing and c.text() == "BULB DONE"
    assert abs(c.ends[0] - c.shots[0][0] - 60000) <= 120, c.ends[0] - c.shots[0][0]
    assert c.own() == [WIRE_OFF, LOCK, S1_ON, START, UNLOCK, S1_OFF, STOP, WIRE_ON] and not c.mf
    left = [x for x in c.seen if x.endswith("LEFT")]
    assert len(left) >= 59 and left[-1] == "BULB 0:01 LEFT"                # the countdown really moves on the screen
    c.go(3000)
    c.half()                                                               # and again
    c.go(2400)
    c.unhalf()
    c.go(2000)
    assert c.exposing


def bulb(c, hold=2400, then=2000):
    c.half()
    c.go(hold)
    c.unhalf()
    c.go(then)
    return c


def test_bulb_only_when_asked():
    c = bulb(Cam(cfg=(BULB,), exposure=None).start(), hold=1500, then=5000)                    # an ordinary half press
    assert not c.shots and not c.cmds
    c.half()                                                               # a long one, then a picture by hand
    c.go(2500)
    c.user(S2)
    c.go(1000)
    assert c.exposing
    c.user(S2U)
    c.unhalf()
    c.go(5000)
    assert len(c.shots) == 1 and not c.exposing and not c.cmds
    c.half()                                                               # a long one, then a menu
    c.go(2500)
    c.user(MENU)
    c.go(100)
    c.unhalf()
    c.go(5000)
    assert len(c.shots) == 1 and not c.cmds


def test_bulb_ended_by_hand():
    for key in (S2, MENU, POWER_OFF, DIAL):
        c = bulb(Cam(cfg=(BULB, 0, 0, 0, 0, 0, 0, 5), exposure=None).start())
        c.go(5000)
        assert c.exposing
        if key == S2:
            c.half()
            c.go(1000)
            assert c.exposing                                              # a touch does not end it, a full press does
            c.user(S2)
            c.go(100)
            c.user(S2U)
            c.unhalf()
        else:
            c.user(key)
        c.go(400)
        assert not c.exposing and len(c.shots) == 1, hex(key)
        if key == POWER_OFF:
            c.user(POWER_ON)
        c.go(2000)
        assert c.idle_hands(), hex(key)
        c.go(3000)
        assert not c.mf and c.get("run") == 0


def test_bulb_without_bulb():
    for burst in (False, True):
        c = bulb(Cam(cfg=(BULB, 0, 0, 0, 0, 0, 0, 2), exposure=20, burst=burst).start())
        c.until("SET SHUTTER SPEED TO BULB", 3000)
        c.go(3000)
        assert c.idle_hands() and len(c.shots) <= 2 + burst, len(c.shots)


def test_bulb_switched_off():
    c = bulb(Cam(cfg=(BULB, 0, 0, 0, 0, 0, 0, 2), exposure=None).start())
    assert c.exposing
    c.off()
    assert not c.exposing and c.idle_hands()


def test_bulb_takes_nothing():
    c = bulb(Cam(cfg=(BULB,), broken=True).start())
    c.until("THE CAMERA TOOK NO PICTURE", 90000)
    c.go(2000)
    assert c.idle_hands() and not c.mf


def tap(c, ms=120):
    assert c.user(TRASH) == NOTE
    c.go(ms)
    assert c.user(TRASHU) == NOTE
    c.go(1200)


def test_focus_pull():
    c = Cam(cfg=(PULL, 0, 0, 0, 0, 0, 0, 2), movie=True).start()           # 4 s
    c.half()
    c.go(100)
    assert c.text() == "PULL: TRASH = SET A"
    tap(c)
    c.lens = 20000
    assert c.text() == "PULL: TRASH = SET B"
    tap(c)
    assert c.text().startswith("PULL READY") and (c.tr["a"], c.tr["b"], c.tr["mode"]) == (12000, 20000, 3)
    for _ in range(3):
        tap(c)
    assert c.tr["runs"] == [("a", 4000), ("b", 4000), ("a", 4000)]
    tap(c, 1200)
    assert c.tr["mode"] == 0 and c.text() == "PULL: TRASH = SET A"
    tap(c)
    assert c.tr["mode"] == 1
    c.off()
    assert c.tr["mode"] == 0


def test_trash_still_deletes_in_photo_mode():
    c = Cam(cfg=(PULL,)).start()
    assert c.user(TRASH) == TRASH and c.user(TRASHU) == TRASHU
    c.go(2000)
    assert not c.cmds


def test_pull_not_available():
    c = Cam(cfg=(PULL,), movie=True).start()
    c.transition = lambda *a: None                                         # S&Q or a lens the engine refuses
    tap(c)
    assert "NOT AVAILABLE" in c.text() and c.get("ab_state") == 0
    assert "sl_blocked 0000073a" in c.log


def lab_page(c, who=0):
    """The page of our other overlay mods (cinema_common/lab_hub.h), as Focus Lab leaves it. Returns "who has the lens"."""
    hub, page = HEAP + 0x80000, HEAP + 0x90000
    c.u.mem_write(page, struct.pack("<10I", 0x3142414C, 0, *[0] * 8))
    c.u.mem_write(hub + 8 + 4 * 7, struct.pack("<I", page + 0x41))
    c.u.mem_write(page + 0x800, struct.pack("<I", who))
    return lambda v=None: (c.u.mem_write(page + 0x800, struct.pack("<I", v)) if v is not None else
                           struct.unpack("<I", c.u.mem_read(page + 0x800, 4))[0])


# ---- faults found in the review of 24 Dec (t/review_sl) ----

def dial(c, mode):
    """The mode dial: the event first, the new mode a little later."""
    c.user(DIAL)
    c.exp_mode = mode
    c.ui_soon()


def hdr_in_m(**kw):
    c = Cam(cfg=(HDR, 1, 0, 0, 0, 1), mode=MAN, iso=11, exposure=200, **kw).start()      # 3 pictures, 2 EV
    c.shoot()
    c.until("HDR 2/3")
    c.go(400)
    return c


def test_an_old_exposure_comes_first():
    c = hdr_in_m()
    tv = Cam(cfg=(HDR,), mode=MAN, iso=11).tv
    dial(c, AV)                                                            # in the middle: the shutter speed cannot go back now
    c.go(8000)
    c.half()
    c.go(300)
    assert c.tv != tv and c.screen == "TURN TO M ONCE: SHUTTER SPEED GOES BACK", c.screen
    c.unhalf()
    n = len(c.shots)
    c.shoot()                                                              # no new set on top of it
    c.go(8000)
    assert len(c.shots) == n + 1 and c.bias == 0 and "CHECK YOUR EXPOSURE SETTING" in c.seen
    dial(c, MAN)
    c.go(300)
    c.half()
    c.go(800)
    c.user(S2)                                                             # a quick press right after: first the old, then the new set
    c.go(150)
    c.user(S2U)
    c.go(30)
    c.unhalf()
    c.until("DONE", 60000)
    c.go(3000)
    assert c.tv == tv
    for wait in (200, 1000):                                               # the same after the power switch
        c = hdr_in_m()
        c.user(POWER_OFF)
        c.go(4000)
        c.user(POWER_ON)
        c.go(wait)
        c.shoot()
        c.until("DONE", 60000)
        c.go(3000)
        assert c.tv == tv, wait


class Slow(Cam):
    """A picture takes as long as the shutter speed says, with Sony's long exposure noise reduction twice that."""
    nr = True

    def expose(self):
        t = SPEEDS[self.per_ev][self.tv - 1]
        t = 1 / int(t[2:]) if t.startswith("1/") else float(t)
        self.exposure, self.dark = max(1, int(t * 1000)), int(t * 1000) if self.nr and t >= 1 else 0
        super().expose()

    def expose_end(self):
        if self.dark:
            d, self.dark = self.dark, 0
            self.exposing, self.waiting = False, True
            self.at(d, self.after)
        else:
            super().expose_end()

    def after(self):
        self.waiting = False
        super().expose_end()


def test_long_bracket():
    for tv, cfg, n in (("2", (HDR, 2, 0, 0, 0, 1), 5), ("1", (HDR, 3, 0, 0, 0, 0), 9), ("8", (BOTH, 1, 2, 0, 0, 1), 9)):
        c = Slow(cfg=cfg, mode=MAN, iso=11, tv=tv).start()
        before = c.tv
        c.shoot()
        c.until("DONE", 1500000)
        c.go(3000)
        assert c.tv == before and len(c.shots) >= n - 1, (tv, c.text(), len(c.shots))
        assert "NO PICTURE" not in " ".join(c.seen), tv


def test_off_while_the_exposure_is_away():
    tv = Cam(cfg=(HDR,), mode=MAN, iso=11).tv
    for lag, wait in ((1000, 600), (1000, 1000), (4500, 2000), (4500, 4000)):              # a late screen: no click twice
        c = hdr_in_m(ex_lag=40)
        c.ex_lag = lag
        c.user(MENU)
        c.go(wait)
        c.off()
        c.advance(6000)
        assert c.tv == tv, (lag, wait)
    c = hdr_in_m()                                                         # the camera refuses the dial for a second
    c.user(MENU)
    c.go(100)
    c.busy_until = c.now + 1000
    c.off()
    c.advance(3000)
    assert c.tv == tv
    c = hdr_in_m()                                                         # dial not on M: nothing goes to the wrong mode
    dial(c, AV)
    c.go(5000)
    before = c.tv, c.bias
    c.off()
    c.advance(3000)
    assert (c.tv, c.bias) == before and c.log.count("sl_expo_back 00000001") == 0


def test_focus_comes_back_from_the_end_of_the_lens():
    for shots, size, steps, d, lens, end in ((4, 5, 0, 2, 1000, "DONE"), (3, 5, 0, 2, 32000, "DONE"), (4, 3, 3, 2, 300, "DONE"),
                                             (5, 5, 5, 0, 20000, "END OF"), (3, 3, 1, 0, 12000, "DONE")):
        for flip in (False, True):
            class C(Cam):
                def poke_lens(self):                                       # some lens may count the other way
                    self.poke_page(1, 0xA18, 0x7FFF - self.lens if flip else self.lens, "<H")
            c = C(cfg=(STACK, shots, size, steps, d), lens=lens, exposure=60).start()
            c.shoot()
            c.until(end, 900000)
            c.go(9000)
            assert abs(c.lens - lens) <= step(1), (shots, size, steps, d, lens, flip, c.lens)


def test_the_way_back_has_a_limit():
    class C(Cam):                                                          # a "position" that only ever grows: not a position at all
        n = 0

        def poke_lens(self):
            self.n = min(self.n + 37, 60000)
            self.poke_page(1, 0xA18, self.n, "<H")
    c = C(cfg=(STACK, 2, 2, 2), lens=12000, exposure=60).start()
    c.shoot()
    c.until("FOCUS IS NOT BACK", 900000)                                   # and it says that it does not know
    c.go(9000)
    assert abs(c.lens - 12000) <= 5 * 3 * step(3) + 2 * step(6), c.lens    # never further than it went (and two big steps)


def test_only_one_mod_moves_the_lens():
    for cfg in ((STACK, 1, 2, 2), (HDR, 1), (BOTH, 1)):
        c = Cam(cfg=cfg).start()
        who = lab_page(c, 2)                                               # Focus Lab is moving the lens right now
        c.shoot()
        c.go(4000)
        assert len(c.shots) == 1 and c.lens == 12000 and not c.mf and who() == 2, cfg
        assert any("FOCUS LAB" in x for x in c.seen), c.seen
        who(0)                                                             # it is done: the next press works
        c.go(3000)
        c.shoot()
        c.go(1500)
        assert who() == 1, cfg                                             # ours until the set is over
        c.until("DONE")
        c.go(300)
        assert who() == 0 and len(c.shots) > 3, cfg
        c.off()
    c = Cam(cfg=(STACK, 0, 2, 0, 1)).start()                               # one per press: ours from the first to MENU
    who = lab_page(c)
    for _ in range(2):
        c.shoot()
        c.go(2500)
        assert who() == 1
    c.user(MENU)
    c.go(1500)
    assert who() == 0
    c.shoot()
    c.go(2500)
    assert who() == 1
    c.off()
    assert who() == 0                                                      # OFF gives it back too


class Quiet(Cam):
    """Sony's UI thread does not answer between two moments; with the power off the camera refuses commands."""
    quiet = (10**9, 10**9)

    def draw(self):
        if self.quiet[0] <= self.now < self.quiet[1]:
            self.rects = []
        else:
            super().draw()

    def f_send(self, r, sync):
        m = self.objs.get(r[1])
        if not self.power and m["id"] in (0x6504, 0x650A, 0x7564):
            self.cmds.append((self.now, m["id"], m["par"], sync))
            return 0xA000
        return super().f_send(r, sync)


def test_shutter_speed_comes_back_from_a_silent_screen():
    """HDR in M: right after the first click of the dial nobody can say what it did."""
    for lag, press, ms, start in ((40, POWER_OFF, 1500, 0), (300, POWER_OFF, 3000, 40), (900, POWER_OFF, 700, 0), (40, PLAY, 1500, 0), (900, PLAY, 3000, 0),
                                  (1500, None, 1500, 0), (3000, None, 3000, 120), (3000, POWER_OFF, 6000, 300)):
        c = Quiet(cfg=(HDR, 1, 0, 0, 0, 1), mode=MAN, iso=11, exposure=60, ex_lag=lag).start()
        tv = c.tv
        c.shoot()
        t = c.now
        while not c.click_cmds and c.now - t < 5000:
            c.go(5)
        c.go(start)
        c.quiet = (c.now, c.now + ms)
        if press:
            c.user(press)
        if press == POWER_OFF:
            c.go(max(ms - 300, 50))
            c.user(POWER_ON)
        c.go(ms + 100)
        t = c.now
        while c.get("run") and c.now - t < 120000:
            c.go(100)
        for _ in range(2):
            c.go(4000)
            c.half()
            c.go(900)
            c.unhalf()
            c.go(15000)
        assert c.tv == tv, (lag, press, ms, start, c.tv - tv)


def one_per_press_is_over(c, who, lens, what):
    c.go(12000)
    assert not c.mf and abs(c.lens - lens) <= step(1) and who() == 0, (what, c.mf, c.lens - lens, who())


def test_one_per_press_ends_with_menu_at_any_time():
    for ms in (420, 520, 640, 900, 2000):
        c = Cam(cfg=(STACK, 0, 3, 1, 0), exposure=60).start()
        who, lens = lab_page(c), c.lens
        c.shoot()
        c.go(ms)
        if c.mf:                                                           # before that nothing has been touched
            c.user(MENU)
            one_per_press_is_over(c, who, lens, ms)
    c = Cam(cfg=(STACK, 0, 3, 1, 0), exposure=60).start()                  # the first step is refused for a while
    who, lens = lab_page(c), c.lens
    c.shoot()
    c.busy_until = c.now + 4100
    c.go(5000)
    c.user(MENU)
    one_per_press_is_over(c, who, lens, "refused")


def test_one_per_press_ends_with_the_dial():
    for to in (5, AUTO, AV):
        c = Cam(cfg=(STACK, 0, 3, 2, 0), lens=9000, exposure=60, mode=P).start()
        who = lab_page(c)
        c.shoot()
        c.go(2500)
        assert who() == 1 and c.mf
        dial(c, to)
        if to == 5:                                                        # movie
            c.movie = True
            c.path(8)
            c.poke_page(0, 0xE28, 8)
        one_per_press_is_over(c, who, 9000, to)


def test_steps_that_were_made_count():
    for size, steps, at in ((5, 5, 3), (4, 5, 8), (3, 5, 9)):              # refused for more than 3 s in the middle of a move
        c = Cam(cfg=(STACK, 1, size, steps, 0), lens=2000, exposure=60).start()
        n, real = [0], c.f_send

        def f(r, sync, c=c, n=n, real=real, at=at):
            m = c.objs.get(r[1])
            if m and m["id"] == 0x650A:
                n[0] += 1
                if n[0] == at + 1:
                    c.busy_until = c.now + 3500
            return real(r, sync)
        c.f_send = f
        c.shoot()
        c.go(2000)
        while c.get("run"):
            c.go(100)
        c.go(6000)
        assert any("FOCUS REFUSED AT 1" in x for x in c.seen) and abs(c.lens - 2000) <= step(1), (size, steps, at, c.lens, c.seen[-4:])


def test_says_when_focus_is_not_back():
    for shots, button in ((2, PLAY), (0, MENU)):                           # Sony refuses the focus steps when the way back begins
        c = Cam(cfg=(STACK, shots, 3, 2, 0), lens=9000, exposure=60).start()
        for _ in range(1 if shots else 3):
            c.shoot()
            c.go(2500)
        if shots:
            c.until("3/5")
        c.refused, real = True, c.conditions
        c.conditions = lambda f, c=c, real=real: real(f) + ([0x673] if c.refused else [])
        c.user(button)
        c.go(9000)
        assert abs(c.lens - 9000) > step(1), (shots, c.lens)
        c.refused = False                                                  # back from playback: the box can be drawn again
        n = len(c.seen)
        c.go(5000)
        c.half()
        c.go(1500)
        c.unhalf()
        assert "FOCUS IS NOT BACK AT ITS START" in c.seen[n - 1:], (shots, c.seen[n - 1:])
        c.go(3000)
        assert not c.mf


def test_bracket_from_a_fast_speed():
    for tv in ("1/125", "1/160", "1/500"):                                 # 9 x 3 EV: up to 30 s, and as long again for the noise reduction
        c = Slow(cfg=(HDR, 3, 0, 0, 0, 2), mode=MAN, iso=11, tv=tv).start()
        before = c.tv
        c.shoot()
        c.until("DONE", 1500000)
        c.go(3000)
        assert c.tv == before and "NO PICTURE" not in " ".join(c.seen), (tv, c.seen[-3:])


def test_your_focus_mode_after_the_power_switch():
    for act, sett, kind in ((2, 2, 3), (1, 1, 1)):                         # AF-C, MF: chosen by you after the power came back
        c = Cam(cfg=(STACK, 3, 3, 0, 0), lens=9000, exposure=60, focus=(2, 2, 1)).start()
        c.shoot()
        c.until("4/9")
        c.user(POWER_OFF)
        c.go(3000)
        c.user(POWER_ON)
        c.go(3000)
        assert not c.mf
        c.fm_act, c.fm_set, c.fm_kind = act, sett, kind
        c.mf = act == 1
        n = len([1 for x in c.cmds if x[1] == 0x7564])
        c.go(2000)
        c.half()
        c.go(1500)
        c.unhalf()
        c.go(2000)
        assert len([1 for x in c.cmds if x[1] == 0x7564]) == n, act        # the mod sends no focus mode any more


def test_says_which_mod_is_busy():
    for who_, name in ((2, "FOCUS LAB"), (3, "MULTI SHOT"), (4, "PRE-CAPTURE")):
        c = Cam(cfg=(HDR, 1)).start()
        lab_page(c, who_)
        c.shoot()
        c.go(4000)
        assert f"NOT NOW: {name} IS RUNNING" in c.seen and len(c.shots) == 1, c.seen
    c = Cam(cfg=(PULL, 0, 0, 0, 0, 0, 0, 2), movie=True).start()           # focus pull while Focus Lab has the lens: no command at all
    who = lab_page(c, 2)
    c.go(200)
    n = len(c.cmds)
    c.user(TRASH)
    c.go(80)
    c.user(TRASHU)
    c.go(3000)
    assert len(c.cmds) == n and who() == 2, c.cmds[n:]


def test_trash_belongs_to_one_mod():
    c = Cam(cfg=(PULL, 0, 0, 0, 0, 0, 0, 2), movie=True).start()
    who = lab_page(c)
    c.go(200)
    assert who() == 1                                                      # focus pull in movie mode: the trash button is ours
    c.off()
    assert who() == 0
    c = Cam(cfg=(PULL, 0, 0, 0, 0, 0, 0, 2)).start()                       # not in photo mode
    who = lab_page(c)
    c.go(200)
    assert who() == 0


def test_box_fits():
    for cfg in ((STACK, 5), (STACK, 0), (STACK, 4), (HDR, 3, 0, 0, 0, 2), (BOTH, 5), (BOTH, 4), (SERIES, 5), (BULB, 0, 0, 0, 0, 0, 0, 5), (PULL,)):
        c = Cam(cfg=cfg).start()
        c.half()
        c.go(200)
        assert c.screen == c.text() != "", cfg


if __name__ == "__main__":
    tests = [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]
    if len(sys.argv) > 1:
        tests = [t for t in tests if any(a in t[0] for a in sys.argv[1:])]
    failed = 0
    for n, f in tests:
        try:
            f()
            print("ok  ", n, flush=True)
        except (AssertionError, UcError, StopIteration, KeyError) as e:
            failed += 1
            import traceback
            tb = traceback.extract_tb(e.__traceback__)
            print("FAIL", n, repr(e)[:400], "at", " < ".join(f"{t.name}:{t.lineno}" for t in reversed(tb[-4:])), flush=True)
    print(f"{len(tests) - failed} of {len(tests)} passed")
    sys.exit(bool(failed))
