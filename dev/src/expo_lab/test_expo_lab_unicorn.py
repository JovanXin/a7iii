#!/usr/bin/env python3
"""Runs the finished ExpoLab.mod (ARM code, as packed) against the real 4.04 libraries and a simulated camera.

Two threads (Sony's UI thread and the mod's own) take turns on one simulated clock. Sony's functions are Python stand-ins at
their real addresses; the mod's stock check reads the real bytes there. Sony's screen keeps old pixels until Sony repaints
all of it, so leftovers of the strip would show. FW_LIB = folder with libObj.so and viewUnified2.so from firmware 4.04.
Pictures of what is drawn go to the folder given as the first argument.
"""
import hashlib
import os
import pathlib
import random
import re
import struct
import sys

import capstone
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE, UC_MODE_THUMB, Uc, UcError
from unicorn import arm_const as A

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "mod_common"), str(HERE.parents[1] / "tools/cinema")]
import gen_curves                                         # noqa: E402
import shutter_angle                                      # noqa: E402

MOD = pathlib.Path(os.environ.get("MOD_PATH", HERE / "build/ExpoLab.mod"))
LIB = pathlib.Path(os.environ["FW_LIB"])
REF = {"libObj.so": 0x062C0000, "viewUnified2.so": 0x1436C000}
LIVE = {"libObj.so": 0x09000000, "viewUnified2.so": 0x18000000}
RAW = {k: (LIB / k).read_bytes() for k in REF}
CODE, HEAP, UI_SP, WK_SP, PAGES, HALT = 0x50000000, 0x51000000, 0x52100000, 0x52200000, 0x53000000, 0x5F000000
UI_TP, WK_TP = 0x40001000, 0x40002000
R = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(13)]
SP, LR, PC, TP = A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC, A.UC_ARM_REG_C13_C0_3
SRC = (HERE / "expo_lab.c").read_text()
GAMMA = {k: int(v) for k, v in re.findall(r"#define (G_\w+)\s+(\d+)u", (HERE / "expo_gamma.h").read_text())}
TV_PAL = int(re.search(r"#define TV_PAL\s+(\d+)u", (HERE / "expo_gamma.h").read_text()).group(1))
API = [n for n in re.findall(r"\b([AD]_\w+)\b", re.search(r"enum \{ (A_GE_INST.*?)A_N \};", SRC, re.S).group(1)) if n != "A_CODE"]
REFS = [int(x, 16) for x in re.findall(r"\.word (0x[0-9a-f]+)", (HERE / "expo_lab_trampoline.S").read_text())]
API = list(dict.fromkeys(API))
assert len(API) == len(REFS) == 36


def live(ref):
    k = "viewUnified2.so" if ref >= REF["viewUnified2.so"] else "libObj.so"
    return ref - REF[k] + LIVE[k]


ADDR = {n: live(r) for n, r in zip(API, REFS)}
CELLS = ["EV", "HI", "LO", "ROOM", "MID", "ANGLE"]
# Read in the running 4.04 firmware (virtual camera, 24 Dec 2026): 39 layers; six that are always there; and where each screen stands.
N_LAYERS, ALWAYS = 39, (52, 151, 154, 152, 153, 155)
MENU, STLREC, MOVIE, PLAY, FN = 175, 190, 118, 180, 68
PLACE = {STLREC: 6, MOVIE: 8, FN: 10, PLAY: 13, MENU: 19}
VIEW_ID = {"view/STLREC": STLREC, "view/MOVIE_REC_PATCH": MOVIE, "view/MOV_REC_PATCH": -1, "@M00B": 11, "@M05B": 91}
UI_ONLY = {"A_MODEL_FIND", "A_ID_GET", "A_BK_READ", "A_BK_READ_MR", "A_IS_MOVIE", "A_IS_SQ", "A_LIST_CTOR", "A_LIST_DTOR", "A_GET_INFO",
           "A_FIND_INT", "A_CANVAS", "A_SCISSOR", "A_BEGIN", "A_END", "A_FILLRECT", "A_GE_INST"}
PP_GAMMA = [0x01070299, 0x0107029A, 0x0107029B, 0x0107029C, 0x0107029D, 0x0107029E, 0x0107029F, 0x010702A0, 0x010702A1, 0x010719F0]
PP_GAMMA_MR = [0x01070E96, 0x01070E97, 0x01070E98, 0x01070E99, 0x01070E9A, 0x01070E9B, 0x0107117B, 0x0107117C, 0x0107117D, 0x01071A7C]


def parse_mod(raw):
    magic, ver, flags, name, csz, _, bss, on, off, nh = struct.unpack_from("<III32sIIIIII", raw)
    assert magic == 0x444F4D53 and ver == 2 and flags & 4 and flags & 32 and not flags & (8 | 16), hex(flags)
    assert nh == 0, "this mod has no hooks"
    pos = 68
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
    return dict(name=name.split(b"\0")[0].decode(), code=code, bss=bss, on=on, off=off, tail=raw[pos:], nrel=nrel)


def fields():
    """Offsets of struct el_state, from the C source."""
    body = re.sub(r"/\*.*?\*/", "", re.search(r"struct el_state \{(.*?)\n\};", SRC, re.S).group(1), flags=re.S)
    out, off = {}, 0
    for typ, names in re.findall(r"(uint8_t|uint32_t|int32_t)\s+([^;]+);", body):
        for n in names.split(","):
            name, _, dim = n.strip().partition("[")
            size = 1 if typ == "uint8_t" else 4
            off = (off + size - 1) // size * size
            out[name] = off
            off += size * (int({"SHOWN]": 6 * 8 + 32 + 4}.get(dim, dim.rstrip("]"))) if dim else 1)
    return out, off


MODF = parse_mod(MOD.read_bytes())
F, F_END = fields()
CFG_FN = None
assert MODF["name"] == "Expo Lab" and b"SMNU" in MODF["tail"] and MODF["bss"] == 320 and F_END <= 320
SYM = __import__("json").loads((MOD.parent / "symbols.json").read_text())


class Dead(Exception):
    pass


class Cam:
    """The mod, Sony's UI thread, two of Sony's models and a screen."""

    def __init__(self, cfg=(1, 1, 1, 0, 0, 0, 1), view=STLREC, sony_hist=0, bad=None, no_model=False, cmd_ms=5, differ=None, movie=None, sq=0,
                 mr=0, pp=0, gamma=0, rate=3, tv=None, no_thread=False, no_pipe=False, step=1, err=7, invalid=0, shutter=(1, 50), layers=N_LAYERS):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for base, size in ((CODE, 0x100000), (HEAP, 0x100000), (UI_SP - 0x100000, 0x100000), (WK_SP - 0x100000, 0x100000), (PAGES, 0x10000), (HALT, 0x1000)):
            u.mem_map(base, size)
        for k, b in RAW.items():
            u.mem_map(LIVE[k], (len(b) + 0x400000) & ~0xFFFFF)
            u.mem_write(LIVE[k], b)
        if bad:
            a = ADDR[bad] & ~1
            u.mem_write(a + 5, bytes([u.mem_read(a + 5, 1)[0] ^ 1]))
        self.base = CODE + 0x100
        u.mem_write(self.base, bytes(MODF["code"]))
        self.st = self.base + ((len(MODF["code"]) + 3) & ~3)
        self.us, self.log, self.cmds, self.reads, self.paints, self.rects, self.ui_calls, self.hub_pages = 1_000_000, [], [], [], [], [], [], PAGES
        self.fds, self.next_fd, self.cmd_ms, self.no_thread, self.no_pipe = {}, 40, cmd_ms, no_thread, no_pipe
        self.wants_paint, self.thread, self.objs, self.in_scene, self.msync_ok = None, None, {}, 0, True
        self.movie, self.sq, self.pal, self.max_rects, self.differ, self.frames = view == MOVIE if movie is None else movie, sq, tv, 0, differ, 0
        self.sets = {0x0107031C: pp, 0x01070EE2: pp, 0x01070C9A: rate, 0x01070D12: rate, 0x010704FD: (1 - TV_PAL) if tv is None else tv}
        for ids in (PP_GAMMA, PP_GAMMA_MR):
            self.sets.update({i: 0x11 for i in ids})
            if 1 <= pp <= 10:
                self.sets[ids[pp - 1]] = gamma
        # Sony's objects
        self.ge, self.canvas, self.vm, self.layers, self.h_cam, self.h_his, self.cam, self.his = (HEAP + x for x in (0x100, 0x1000, 0x2000, 0x2100, 0x2400, 0x2440, 0x4000, 0xC000))
        self.w32(self.vm, layers); self.w32(self.vm + 0x18, HEAP + 0x3000); self.w32(self.vm + 0x20, self.layers)
        self.front(view)
        self.w32(ADDR["D_VIEWMGR"], self.vm); self.w32(ADDR["D_UI_PIPE"], 33); u.mem_write(ADDR["D_PAINT_N"], b"\0"); u.mem_write(ADDR["D_MR_FLAG"], bytes([mr]))
        self.w32(self.h_cam + 0x1C, 0 if no_model else self.cam); self.w32(self.h_his + 0x1C, 0 if no_model else self.his)
        self.w32(self.cam, ADDR["D_VT_CAMERA"]); self.w32(self.his, ADDR["D_VT_HISTO"])
        self.meter(err, step, invalid); self.shutter(*shutter)
        u.mem_write(self.his + 0x490, bytes([sony_hist]))
        u.mem_write(self.st, bytes(MODF["bss"])); u.mem_write(self.st, bytes(cfg) + bytes(8 - len(cfg)))
        self.fb = [[(90, 90, 90)] * 640 for _ in range(480)]
        self.ctx = {}
        u.hook_add(UC_HOOK_CODE, self.sony, begin=LIVE["libObj.so"], end=LIVE["libObj.so"] + 0x1800000)
        u.hook_add(UC_HOOK_CODE, self.sony, begin=LIVE["viewUnified2.so"], end=LIVE["viewUnified2.so"] + 0x1000000)
        u.hook_add(UC_HOOK_INTR, self.svc)
        u.hook_add(UC_HOOK_MEM_INVALID, self.oops)
        u.hook_add(UC_HOOK_MEM_WRITE, self.wrote, begin=HEAP, end=HEAP + 0xFFFFF)
        for k in LIVE:
            u.hook_add(UC_HOOK_MEM_WRITE, self.wrote, begin=LIVE[k], end=LIVE[k] + 0x1FFFFFF)
        self.stray = []

    # -- memory
    def r32(self, a): return struct.unpack("<I", self.u.mem_read(a, 4))[0]
    def w32(self, a, v): self.u.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))
    def get(self, n): return self.r32(self.st + F[n])
    def cfg(self, i, v): self.u.mem_write(self.st + i, bytes([v]))

    def front(self, view, under=STLREC):
        """The layers as in the camera: the shooting screen stays there under a menu, playback or Fn."""
        there = dict(enumerate(ALWAYS)) | {PLACE[v]: v for v in ({view} if view in (STLREC, MOVIE) else {view, under})}
        for i in range(N_LAYERS):
            self.u.mem_write(self.layers + 16 * i, struct.pack("<4I", 0, HEAP + 0x3100 if i in there else 0, there.get(i, -1) & 0xFFFFFFFF, 0))
        self.view = view

    def meter(self, err, step=1, invalid=0, outside=0):
        self.w32(self.cam + 0x16C, invalid); self.u.mem_write(self.cam + 0x170, struct.pack("<bbxx", err, err)); self.w32(self.cam + 0x174, step)
        self.w32(self.cam + 0x5D5C, outside)

    def shutter(self, num, den): self.w32(self.cam + 0x210, num); self.w32(self.cam + 0x214, den)
    def bins(self, b): self.u.mem_write(self.his + 0x90, struct.pack("<128H", *b))

    # -- checks
    def oops(self, u, acc, a, size, val, _):
        raise Dead(f"{self.who}: access to {a:#x} at pc {u.reg_read(PC):#x}")

    def wrote(self, u, acc, a, size, val, _):
        ok = {self.ge + 0x22C, self.ge + 0x231, ADDR["D_PAINT_N"]}
        if a not in ok:
            self.stray.append((a, size, val))

    # -- Sony's functions
    def sony(self, u, pc, size, _):
        name = NAMES.get(pc)
        if not name:
            raise Dead(f"{self.who}: ran into Sony code at {pc:#x}")
        a = [u.reg_read(R[i]) for i in range(4)]
        if self.who == "worker":
            assert name not in UI_ONLY, f"{name} from the thread"
        else:
            self.ui_calls.append(name)
        r = getattr(self, "f" + name[1:].lower(), self.f_none)(*a)
        u.reg_write(R[0], (r or 0) & 0xFFFFFFFF)
        u.reg_write(R[1], 0xDEAD0001); u.reg_write(R[2], 0xDEAD0002); u.reg_write(R[3], 0xDEAD0003); u.reg_write(R[12], 0xDEAD000C)
        lr = u.reg_read(LR)
        u.reg_write(PC, lr)

    def cstr(self, a): return bytes(self.u.mem_read(a, 40)).split(b"\0")[0].decode()
    def f_none(self, *a): return 0
    def f_ge_inst(self, *a): return self.ge
    def f_canvas(self, *a): return self.canvas
    def f_id_get(self, s, *_): return VIEW_ID.get(self.cstr(s), 0)

    def f_model_find(self, mm, i, *_):
        assert mm == HEAP + 0x3000
        return {11: self.h_cam, 91: self.h_his}.get(i, 0)

    def f_scissor(self, x, y, w, h): assert (x, y, w, h) == (0, 0, 640, 480)
    def f_begin(self, *a): self.in_scene += 1
    def f_end(self, *a): self.in_scene -= 1

    def f_fillrect(self, cv, c, r, _):
        assert cv == self.canvas and (self.in_scene == 1 or self.u.mem_read(self.canvas + 0x404, 1)[0] & 1)
        col = tuple(self.u.mem_read(c, 4)); x, y, w, h = struct.unpack("<4h", self.u.mem_read(r, 8))
        assert col[3] == 255 and w > 0 and h > 0 and x >= 0 and y >= 0 and x + w <= 640 and y + h <= 480, (x, y, w, h)
        self.rects.append((x, y, w, h, col[:3]))
        for yy in range(y, y + h):
            self.fb[yy][x:x + w] = [col[:3]] * w

    # messages to camera objects
    def f_obj_handle(self, n, *_): assert n == 5; return 0x51DD0005
    def f_msg_ctor(self, m, a, b, _): self.objs[m] = [a, b, {}]
    def f_msg_ctor0(self, m, *_): self.objs[m] = [0, 0, {}]
    def f_msg_dtor(self, m, *_): del self.objs[m]
    def f_puint_ctor(self, p, v, *_): self.objs[p] = ("u", v)
    def f_pbool_ctor(self, p, v, *_): self.objs[p] = ("b", v & 0xFF)
    def f_puint_dtor(self, p, *_): assert self.objs.pop(p)[0] == "u"
    def f_pbool_dtor(self, p, *_): assert self.objs.pop(p)[0] == "b"
    def f_msg_add(self, m, i, p, _): self.objs[m][2][i] = self.objs[p]

    def f_send_sync(self, obj, cmd, reply, _):
        assert self.who == "worker" and obj == 0x51DD0005
        a, b, p = self.objs[cmd]
        assert (a, b) == (0x3200, 0x201C) and p[0x1051] == ("u", 200) and p[0x1050][0] == "b" and len(p) == 2
        self.cmds.append((self.us // 1000, p[0x1050][1]))
        self.objs[reply][2][0x1001] = ("u", 0)
        self.sleep_after = self.cmd_ms * 1000
        return 0

    def f_msg_get(self, m, i, *_): return 0x51EE0000 + i if i in self.objs[m][2] else 0
    def f_uint_get(self, p, *_): assert p == 0x51EE1001; return 0

    def f_pthread_create(self, th, attr, fn, arg):
        if self.no_thread:
            return 11
        self.w32(th, 0x7777); self.thread = dict(fn=fn, wake=self.us, regs=None, done=False)
        return 0

    # settings
    def f_bk_read(self, i, buf, *_):
        self.reads.append(i); self.u.mem_write(buf, bytes([self.sets[i]]))

    def f_bk_read_mr(self, z, i, buf, _):
        assert z == 0; self.reads.append(i); self.u.mem_write(buf, bytes([self.sets[i]]))

    def f_is_movie(self, a, b, *_): assert a == b == 0; return int(self.movie)
    def f_is_sq(self, a, b, *_): assert a == b == 0; return int(self.sq)

    # Sony's own read function
    def f_list_ctor(self, p, z, *_): assert z == 0; self.objs[p] = {}
    def f_list_dtor(self, p, *_): del self.objs[p]

    def f_get_info(self, model, info, out, z):
        assert self.cstr(model) == "@M00B" and z == 0
        c = self.cam
        v = {0x2F: {0x19D: self.r32(c + 0x16C), 0x19E: struct.unpack("<b", self.u.mem_read(c + 0x170, 1))[0], 0x1A0: self.r32(c + 0x174)},
             0x35: {0x1B8: self.r32(c + 0x210), 0x1B9: self.r32(c + 0x214)}}[info]
        if self.differ in v:
            v[self.differ] += 1
        self.objs[out] = v
        return 1

    def f_find_int(self, out, i, *_):
        v = self.objs[out].get(i)
        if v is None:
            return 0
        self.w32(HEAP + 0x3400 + 0x10, v)
        return HEAP + 0x3400

    # -- Linux
    def svc(self, u, no, _):
        nr = u.reg_read(R[7]); a = [u.reg_read(R[i]) for i in range(6)]; r = 0
        if nr == 5:
            assert self.cstr(a[0]) == "/tmp_bt/mods/expo_lab.log" and a[1] == 0x441
            r = 7
        elif nr == 4:
            if a[0] == 7:
                self.log.append(bytes(u.mem_read(a[1], a[2])).decode().strip())
                r = a[2]
            elif a[0] == 33:
                assert bytes(u.mem_read(a[1], a[2])) == b"x"
                self.wants_paint = self.wants_paint or self.us + 8000
                r = 1
            else:
                f = self.fds[a[0]]
                try:
                    f["buf"] += bytes(u.mem_read(a[1], a[2])); r = a[2]
                except UcError:
                    r = -14
        elif nr == 3:
            f = self.fds[a[0]]; b = f["buf"][:a[2]]; del f["buf"][:a[2]]
            u.mem_write(a[1], bytes(b)); r = len(b) or -11
        elif nr == 6:
            if a[0] != 7:
                del self.fds[a[0]]
        elif nr == 359:
            assert a[1] == 0x80800
            if self.no_pipe:
                r = -24
            else:
                f = dict(buf=bytearray()); self.fds[self.next_fd] = self.fds[self.next_fd + 1] = f
                u.mem_write(a[0], struct.pack("<2i", self.next_fd, self.next_fd + 1)); self.next_fd += 2
        elif nr == 263:
            self.us += 3; u.mem_write(a[1], struct.pack("<2i", self.us // 1000000, self.us % 1000000 * 1000))
        elif nr == 162:
            s, ns = struct.unpack("<2i", u.mem_read(a[0], 8)); self.sleep = s * 1000000 + ns // 1000; u.reg_write(R[0], 0); u.emu_stop(); return
        elif nr == 192:
            r = self.hub_pages; self.hub_pages += 0x1000
        elif nr == 144:
            r = 0 if self.msync_ok else -12
        elif nr != 0xF0002:
            raise Dead(f"system call {nr}")
        u.reg_write(R[0], r & 0xFFFFFFFF)

    # -- the two threads
    def run(self, who, pc, regs, sp):
        """Until the function returns (True) or sleeps (False, self.sleep = us)."""
        u = self.u; self.who, self.sleep, self.sleep_after = who, None, 0
        if regs is None:
            u.reg_write(SP, sp); u.reg_write(LR, HALT | 1)
        else:
            for k, v in regs.items(): u.reg_write(k, v)
            pc = regs[PC] | 1
        u.reg_write(TP, UI_TP if who == "ui" else WK_TP)
        u.emu_start(pc | 1, HALT, count=3_000_000)
        if self.sleep is None:
            assert u.reg_read(PC) & ~1 == HALT, f"{who} does not end: {u.reg_read(PC):#x}"
            return True
        self.sleep += self.sleep_after
        return False

    def save(self): return {k: self.u.reg_read(k) for k in R + [SP, LR, PC, A.UC_ARM_REG_CPSR]}

    def worker(self):
        """One stretch of the mod's thread, if it is due."""
        t = self.thread
        if not t or t["done"] or t["wake"] > self.us:
            return
        keep = self.ctx_ui
        if self.run("worker", t["fn"], t["regs"], WK_SP - 0x100):
            t["done"] = True
        else:
            t["regs"] = self.save(); t["wake"] = self.us + self.sleep
        self.ctx_ui = keep

    def until(self, us, paint=True):
        while True:
            due = [x for x in ((self.thread or {}).get("wake") if self.thread and not self.thread["done"] else None, self.wants_paint if paint else None) if x is not None]
            nxt = min(due, default=us + 1)
            if nxt > us:
                self.us = max(self.us, us); return
            self.us = max(self.us, nxt)
            if paint and self.wants_paint is not None and self.wants_paint <= self.us:
                self.wants_paint = None
                self.ui_loop()
            self.worker()

    ctx_ui = None

    def ui(self, fn, *args):
        """Sony's UI thread calls fn; while it sleeps the other thread goes on (no repaints: this is the UI thread)."""
        for i, a in enumerate(args): self.u.reg_write(R[i], a)
        done = self.run("ui", fn, None, UI_SP - 0x100)
        while not done:
            regs, t = self.save(), self.us + self.sleep
            self.until(t, paint=False)
            done = self.run("ui", 0, regs, 0)

    def ui_loop(self):
        n = self.u.mem_read(ADDR["D_PAINT_N"], 1)[0]
        if n:
            self.u.mem_write(ADDR["D_PAINT_N"], bytes([n - 1])); self.paint(True)

    def paint(self, full=False):
        """Sony repaints: everything, or only its own small region. Then the overlay callback, real dispatcher code."""
        if full:
            self.fb = [[(90, 90, 90)] * 640 for _ in range(480)] if self.view in (STLREC, MOVIE) else [[(20, 20, 60)] * 640 for _ in range(480)]
        self.paints.append((self.us // 1000, full)); self.rects = []
        cb = self.r32(self.ge + 0x22C)
        if cb and self.u.mem_read(self.ge + 0x231, 1)[0]:
            self.ui(cb, self.ge)
        self.max_rects = max(self.max_rects, len(self.rects)); self.frames += bool(self.rects)
        assert self.in_scene == 0

    # -- the user
    def on(self, rec=0):
        self.u.reg_write(R[4], rec); self.u.reg_write(R[0], 1); self.u.reg_write(R[1], 1)
        self.ui(self.base + MODF["on"])
        return self

    def off(self): self.ui(self.base + MODF["off"])
    def set(self, i, v): self.cfg(i, v); self.ui(self.base + SYM["el_cfg"], 2)
    def wait(self, ms): self.until(self.us + ms * 1000); return self

    def cells(self):
        s = bytes(self.u.mem_read(self.st + F["shown"], 84))
        return {n: (s[8 * i], s[8 * i + 1:8 * i + 8].split(b"\0")[0].decode()) for i, n in enumerate(CELLS) if s[8 * i]}

    def text(self, n): return self.cells().get(n, (0, None))[1]
    def style(self, n): return self.cells().get(n, (0, None))[0]

    def png(self, path):
        import zlib
        raw = b"".join(b"\0" + bytes(v for px in row for v in px) for row in self.fb)
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        pathlib.Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", 640, 480, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


NAMES = {ADDR[n] & ~1: n for n in API if n.startswith("A_")}
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
PLAIN, HOT, COLD, ALARM = 1, 2, 3, 4


def shot(c, name):
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True); c.png(OUT / f"{name}.png")


def hist(**k):
    """A picture: share per level, given as l<level>=weight, on top of a soft hump."""
    b = [0] * 128
    for i in range(k.pop("lo", 20), k.pop("up", 90)): b[i] = 200 + 13 * (i % 7)
    for n, v in k.items(): b[int(n[1:])] += v
    return b


def clean(c):
    """No strip on the screen, no Sony memory changed that is not on the list."""
    assert all(px in ((90, 90, 90), (20, 20, 60)) for row in c.fb for px in row), "leftovers on the screen"


# ---------------- what the numbers should be, worked out a second time ----------------
def one(v): return f"{v // 10 % 10}.{v % 10}" if v < 100 else str(v // 10)


def expected(b, movie, gamma, want):
    t = sum(b); g = {v: k for k, v in GAMMA.items()}.get(gamma if want == 1 else 0 if want == 2 else GAMMA["G_SLOG3"], "") if want else ""
    if g == "G_SLOG3": hi, lo, cur = (102, 4, 3) if movie else (110, 12, 2)
    elif not movie: hi, lo, cur = 127, 0, 0
    else: hi, lo, cur = {"G_SLOG2": (114, 3, 4), "G_CINE2": (107, 0, 4), "G_HLG1": (93, 0, 4), "G_HLG2": (102, 0, 4), "G_HLG": (107, 0, 4), "G_HLG3": (107, 0, 4)}.get(g, (118, 0, 1))
    ps, pl = ((1000 * sum(x) + t // 2) // t for x in (b[hi:], b[:lo + 1]))
    top = max((i for i in range(128) if 500 * sum(b[i:]) >= t), default=0)
    room = "--" if cur == 4 else one(0 if top >= hi else min(99, gen_curves.table(cur)[hi] - gen_curves.table(cur)[top]))
    med = next(i for i in range(128) if 2 * sum(b[:i + 1]) >= t)
    mid = int((2 * med + 1) / (2.19 if movie else 2.55) + 0.5)
    return dict(HI=one(ps) + "%", LO=one(pl) + "%", ROOM=room, MID=f"{mid}%")


def test_header_files():
    want = [int(x, 16) for x in re.findall(r"0x([0-9a-f]{8})u", (HERE / "expo_stock.h").read_text())]
    for n, r, w in zip(API, REFS, want, strict=False):
        k = "viewUnified2.so" if r >= REF["viewUnified2.so"] else "libObj.so"
        h = 0x811C9DC5
        for x in RAW[k][(r & ~1) - REF[k]:][:12]: h = ((h ^ x) * 0x01000193) & 0xFFFFFFFF
        assert h == w, n
    assert all(re_table(k) == gen_curves.table(k) for k in range(4)), "expo_curves.h is not what gen_curves.py makes"
    # Sony's own switch: stored gamma number -> VALUEID_PP_GAMMA_*
    lib, names = RAW["libObj.so"], {"G_CINE2": 0x39F, "G_SLOG2": 0x480, "G_SLOG3": 0x585, "G_HLG1": 0xB5A, "G_HLG2": 0xB5B, "G_HLG3": 0xB5C, "G_HLG": 0xB7C}
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB); assert next(md.disasm(lib[0x496832:0x496836], 0)).mnemonic == "tbb"
    for n, v in GAMMA.items():
        at = 0x496836 + 2 * lib[0x496836 + v]; ins = next(md.disasm(lib[at:at + 4], at))
        assert ins.mnemonic in ("movw", "mov.w") and int(ins.op_str.split("#")[1], 0) == names[n], (n, v, ins.op_str)
    assert sorted(GAMMA) == sorted(names)


def re_table(k):
    part = (HERE / "expo_curves.h").read_text().split("    {   /*")[k + 1].split("*/", 1)[1].split("},")[0]
    return [int(v) for v in re.findall(r"-?\d+", part)]


def test_refuses_other_firmware():
    for n in API[:30]:
        c = Cam(bad=n).on().wait(500)
        assert c.log == [f"el_refused {0x100 + API.index(n):08x}"] and not c.thread and not c.r32(c.ge + 0x22C) and not c.cmds and not c.paints, (n, c.log)
        c.off(); assert len(c.log) == 1
    c = Cam(differ=0x19E).on().wait(500)
    assert c.log[-1] == "el_refused 00000500" and c.log[0].startswith("el_differs 01") and not c.thread and not c.fds
    assert Cam(differ=0x1B9).on().log[-1] == "el_refused 00000500"
    assert Cam(no_pipe=True).on().log[-1] == "el_refused 00000400"
    c = Cam(no_thread=True).on(); assert c.log[-1] == "el_refused 00000700" and not c.fds
    c.paint(True); clean(c)
    for n in (0, 65, -1, 0x7FFFFFFF):                       # it could not tell which screen is in front: say so instead of drawing nothing
        c = Cam(layers=n).on().wait(500); assert c.log[-1] == "el_refused 00000800" and not c.thread and not c.fds and not c.rects, (n, c.log)


def test_place_taken():
    """The shared overlay place already belongs to somebody else: refuse and leave it alone."""
    c = Cam().on().wait(600); hub = c.r32(c.ge + 0x22C) & ~0xFFF; assert c.r32(hub + 0x24) & ~0xFFF; c.off()
    c.u.mem_write(HEAP + 0x30000, b"\x70\x47"); c.w32(hub + 0x24, HEAP + 0x30001); n = len(c.log); c.on().wait(500)
    assert c.log[-1] == "el_refused 00000600" and len(c.log) == n + 2 and c.r32(hub + 0x24) == HEAP + 0x30001 and not c.fds, c.log


def test_photo():
    c = Cam(); c.bins(hist(l127=500, l0=100)); c.on()
    assert c.log == ["el_compare 00000000", "el_on 00000000", f"el_state {c.st:08x}"]
    c.wait(1500)
    t = sum(hist(l127=500, l0=100))
    assert c.cells() == {"EV": (PLAIN, "+2.3"), "HI": (HOT, one((500000 + t // 2) // t) + "%"), "LO": (COLD, one((100000 + t // 2) // t) + "%"), "ROOM": (PLAIN, "0.0")}, c.cells()
    assert c.cmds == [(c.cmds[0][0], 1)] and not c.stray and c.max_rects <= 80 and c.get("drawn") == c.get("ver")
    n = len(c.paints); c.wait(3000)
    assert len(c.paints) == n, "nothing changes: no repaint"
    shot(c, "photo"); return c


def test_meter():
    c = Cam(cfg=(1, 0, 1, 0, 0, 0, 1)).on().wait(600)
    for step, per in ((0, 4), (1, 3), (2, 2)):
        for e in range(-5 * per, 5 * per + 1):
            c.meter(e, step); c.wait(400)
            a = abs(e) / per; w = ("" if not e else "+" if e > 0 else "-") + one(int(a * 10 + 0.5) if per != 4 else int(a * 10 + 0.5))
            assert c.cells() == {"EV": (PLAIN, w)}, (e, per, c.cells(), w)
    c.meter(9, 1, outside=1); c.wait(400); assert c.cells() == {"EV": (HOT, "+3.0")}
    c.meter(9, 1, invalid=1); c.wait(400); assert c.cells() == {"EV": (PLAIN, "--")}
    c.meter(9, 7); c.wait(400); assert c.cells() == {"EV": (PLAIN, "--")}
    assert not c.cmds, "no histogram without need"
    for gone in (0, 0x33330000, c.his):                    # the model went away, or something else is there now
        c.w32(c.h_cam + 0x1C, gone); c.wait(400); assert c.text("EV") == "--"
    c.w32(c.h_cam + 0x1C, c.cam); c.meter(-1); c.wait(400); assert c.text("EV") == "-0.3"


def test_angle():
    c = Cam(cfg=(0, 0, 1, 0, 0, 0, 1), view=MOVIE).on().wait(600)
    for tv in (0, 1):
        for rate, fps in enumerate((59940, 0, 29970, 23976, 119880) if tv != TV_PAL else (50000, 0, 25000, 0, 100000)):
            c.sets[0x010704FD], c.sets[0x01070C9A] = tv, rate
            c.wait(1100); c.paint()
            for den in shutter_angle.DENS:
                c.shutter(1, den); c.wait(700)
                want = (2 * 360 * fps + 1000 * den) // (2 * 1000 * den)              # rounded once, from the exact value
                assert abs(shutter_angle.angle_x10(fps, den) / 10 - want) <= 0.55, "the pack's own angle tool"
                deg = "--" if not want or want > 999 else f"{want}o"
                assert c.text("ANGLE") == deg and (deg == "--" or (c.style("ANGLE") == ALARM) == (not 143 <= want <= 227)), (tv, fps, den, c.cells(), want)
    c.sets[0x010704FD], c.sets[0x01070C9A] = 1 - TV_PAL, 3; c.wait(1100); c.paint(); c.shutter(1, 50); c.wait(700)
    assert c.cells() == {"ANGLE": (PLAIN, "173o")}
    shot(c, "movie_angle_ok"); c.shutter(1, 1000); c.wait(700); assert c.cells() == {"ANGLE": (ALARM, "9o")}; shot(c, "movie_angle_far")
    c.shutter(1, 50); c.wait(700)
    c.w32(c.cam + 0x210, 10); c.wait(190); assert c.text("ANGLE") == "173o", "half written value"
    c.w32(c.cam + 0x214, 500); c.wait(600); assert c.text("ANGLE") == "173o"
    c.shutter(0xFFFF, 1); c.wait(600); assert c.text("ANGLE") == "--"
    c.sq = 1; c.wait(1100); c.paint(); c.wait(400); assert c.cells() == {}, "S&Q: frame rate not known"
    c = Cam(cfg=(0, 0, 1, 0, 0, 0, 1)).on().wait(900); assert c.cells() == {}, "photo mode"


def test_numbers():
    rnd = random.Random(7)
    for movie in (0, 1):
        for want, pp, gamma in [(1, 0, 0)] + [(w, 8, g) for w in (1, 2, 3) for g in list(GAMMA.values()) + [1, 5]]:
            c = Cam(cfg=(0, want, 0, 0, 1, 0, 1), view=MOVIE if movie else STLREC, pp=pp, gamma=gamma, mr=rnd.randrange(2)); c.bins([1] * 128); c.on().wait(600)
            for kind in range(6):
                top = 120 if movie else 128
                b = [[rnd.randrange(3000) for _ in range(top)], [rnd.randrange(60000) if rnd.random() < .1 else 0 for _ in range(top)], [0] * 40 + [9] * 8,
                     [65535] * top, [0] * (top - 1) + [7], [7]][kind]
                b += [0] * (128 - len(b))
                if not any(b): b[3] = 1
                c.bins(b); c.wait(900)
                g = gamma if pp else 0
                assert {k: v[1] for k, v in c.cells().items()} == expected(b, movie, g, want), (movie, want, hex(gamma), kind, c.cells(), expected(b, movie, g, want))
            assert not c.stray
    # the user's own clips: S-Log3 whites at code 223-224, normal whites at 255, both must count as blown out
    for gamma, code in ((GAMMA["G_SLOG3"], 224), (0, 255)):
        c = Cam(cfg=(0, 1, 0, 0, 0, 0, 1), view=MOVIE, pp=8 if gamma else 0, gamma=gamma); b = hist(lo=10, up=60); b[(code - 16) // 2] += 3000
        c.bins(b); c.on().wait(900); assert c.style("HI") == HOT and c.text("ROOM") == "0.0", c.cells()


def test_no_data():
    c = Cam(cfg=(0, 1, 0, 1, 1, 0, 1)); c.bins([0] * 128); c.on().wait(900)
    assert c.cells() == {k: (PLAIN, "--") for k in ("HI", "LO", "ROOM", "MID")}
    for gone in (0, 0x33330000):
        c.w32(c.h_his + 0x1C, gone); c.wait(900); assert c.text("HI") == "--"
    c = Cam(no_model=True).on(); assert c.log[:2] == ["el_compare 00000002", "el_on 00000000"]
    c.wait(900); assert c.text("EV") == "--" and not c.cmds
    c.w32(c.h_cam + 0x1C, c.cam); c.w32(c.h_his + 0x1C, c.his); c.wait(900); assert c.text("EV") == "+2.3" and c.cmds
    c.off(); assert c.thread["done"]


def test_histogram_switch():
    on = lambda c: [x[1] for x in c.cmds]
    c = Cam(sony_hist=1); c.bins(hist()); c.on().wait(8000); c.front(MENU); c.wait(500); c.off()
    assert not c.cmds, "Sony has it on: hands off"
    c = Cam(); c.bins(hist()); c.on().wait(400); assert on(c) == [1]
    for i in range(30): c.bins(hist(l50=i)); c.wait(400)
    assert on(c) == [1], "numbers move: no second command"
    c.wait(11000); assert on(c) == [1, 1, 1], "standing still: once every 5 s"
    c.front(MENU); c.wait(500); assert on(c) == [1, 1, 1, 0]
    c.wait(9000); assert on(c)[4:] == [], "a menu is open: nothing"
    c.front(STLREC); c.wait(500); assert on(c)[4:] == [1]
    c.set(1, 0); c.wait(500); assert on(c)[4:] == [1, 0], "clipping off"
    c.set(4, 1); c.wait(500); assert on(c)[4:] == [1, 0, 1], "middle brightness needs it too"
    c.u.mem_write(c.his + 0x490, b"\1"); c.wait(500); c.front(PLAY); c.wait(500); assert on(c)[4:] == [1, 0, 1], "Sony took over"
    c.u.mem_write(c.his + 0x490, b"\0"); c.front(STLREC); c.wait(500); assert on(c)[4:] == [1, 0, 1, 1], "Sony gave it up"
    c.off(); assert on(c)[4:] == [1, 0, 1, 1, 0] and c.thread["done"], "as the user had it"
    c = Cam(); c.bins(hist()); c.on().wait(500); c.u.mem_write(c.his + 0x490, b"\1"); c.off(); assert on(c) == [1], "Sony wants it on: stays on"
    c = Cam(cmd_ms=900); c.on().wait(100); assert not c.thread["done"]; t = c.us; c.off()      # OFF while the command runs
    assert c.thread["done"] and on(c) == [1, 0] and c.log[-1] == "el_off 00000000" and c.us - t < 2_500_000, (c.log, c.us - t)


def test_screens():
    for first, v2 in ((STLREC, PLAY), (MOVIE, MENU), (STLREC, FN)):
        c = Cam(view=first, cfg=(1, 1, 1, 1, 1, 0, 1)); c.bins(hist()); c.on().wait(900); assert c.rects
        c.front(v2, under=first); c.paint(); assert not c.rects, "drew over another screen"
        c.wait(900); clean(c); n = len(c.paints); c.meter(3); c.wait(3000); assert len(c.paints) == n and not c.rects
        c.front(first); c.paint(True); c.wait(600); assert c.rects and c.text("EV") == "+1.0"
        c.front(MOVIE if first == STLREC else STLREC); c.movie = not c.movie; c.wait(900); assert ("ANGLE" in c.cells()) == bool(c.movie)
        c.off(); c.wait(100); c.paint(True); clean(c); assert not c.stray and not c.fds
    c.w32(ADDR["D_VIEWMGR"], 0); c.paint()                  # no view manager
    c = Cam().on().wait(500); c.u.mem_write(c.layers, bytes(16 * N_LAYERS)); c.paint(); c.wait(500); assert not c.rects


def sony_free(movie, top):
    """The part of the screen without Sony's own icons (from the camera's screens)."""
    return (150 if movie else 80, 84, 566, 428)


def test_look():
    """Every size, place and mix of read-outs: inside the free area, never more rectangles than allowed, nothing left behind."""
    worst = 0
    for movie in (0, 1):
        for size in range(3):
            for pos in range(2):
                c = Cam(cfg=(1, 1, 1, 1, 1, pos, size), view=MOVIE if movie else STLREC, err=-14, shutter=(1, 40)); b = [0] * 128
                for i in range(120): b[i] = int(3000 * (1.02 + __import__("math").sin(i / 5.0)))
                c.bins(b); c.on().wait(900)
                assert set(c.cells()) == set(CELLS) - (set() if movie else {"ANGLE"})
                x0, y0, x1, y1 = sony_free(movie, pos)
                assert all(x >= x0 and y >= y0 - 1 and x + w <= x1 + 4 and y + h <= y1 for x, y, w, h, _ in c.rects), (movie, size, pos, min(r[0] for r in c.rects), max(r[0] + r[2] for r in c.rects), min(r[1] for r in c.rects), max(r[1] + r[3] for r in c.rects))
                worst = max(worst, c.max_rects); shot(c, f"all_{'movie' if movie else 'photo'}_{'bt'[pos]}{size}")
                for i, v in ((3, 0), (4, 0), (1, 0), (2, 0), (0, 0), (0, 1), (5, 1 - pos), (6, (size + 1) % 3), (1, 1)):
                    c.set(i, v); c.wait(700); seen = [row[:] for row in c.fb]; c.paint(True); assert seen == c.fb, "leftovers after a change"
                c.off(); c.wait(50); c.paint(True); clean(c); assert not c.stray
    print(f"  most rectangles in one frame: {worst}"); assert worst <= 122


def test_rate():
    c = Cam(cfg=(1, 1, 1, 1, 1, 0, 1), view=MOVIE).on().wait(1000); n, t = len(c.paints), c.us
    for i in range(100): c.bins(hist(l40=100 * i)); c.meter(i % 9); c.wait(100)
    per_s = (len(c.paints) - n) / ((c.us - t) / 1e6); assert 2 < per_s <= 5.2, per_s
    n = len(c.paints); c.bins(hist()); c.wait(1000); n = len(c.paints)
    for i in range(40): c.bins(hist(l41=3 * i)); c.wait(250)
    assert (len(c.paints) - n) / 10 <= 2.6
    c.front(PLAY); c.wait(1000); n = len(c.paints); c.wait(5000); assert len(c.paints) == n
    lost = Cam().on(); lost.wait(600); lost.u.mem_write(ADDR["D_PAINT_N"], b"\0"); lost.meter(2)       # Sony's counter lost our request
    lost.until(lost.us + 200000, paint=False); lost.u.mem_write(ADDR["D_PAINT_N"], b"\0"); lost.wait(900); assert lost.get("drawn") == lost.get("ver")


def test_on_off_again():
    c = Cam(); c.bins(hist()); c.on().wait(600); c.off(); assert c.thread["done"] and not c.fds and c.log[-1] == "el_off 00000000"
    hub = c.r32(c.ge + 0x22C); assert hub & 0xFFF == 0x41
    lab = c.r32((hub & ~0xFFF) + 8 + 4 * 7); assert c.r32((lab & ~0xFFF) + 8 + 4 * 4) == 0, "our place is free again"
    c.off(); pages = c.hub_pages
    for _ in range(3):                                      # the loader clears the state before every ON
        c.u.mem_write(c.st, bytes(320)); c.u.mem_write(c.st, bytes((1, 1, 1, 0, 0, 0, 1))); c.on().wait(600)
        assert c.text("EV") == "+2.3" and c.rects; c.off(); c.wait(50); c.paint(True); clean(c)
    assert c.hub_pages == pages and not c.stray and not c.objs, "no memory is lost"


def test_garbage():
    """Random numbers and dead pointers in Sony's objects and in the option bytes: no crash, nothing outside the screen."""
    rnd = random.Random(3)
    wild = lambda: rnd.choice((0, 1, 0xFFFFFFFF, 0x33330000, 0x7FFFFFFF, HEAP + rnd.randrange(0x10000), rnd.getrandbits(32)))
    for n in range(60):
        c = Cam(cfg=[rnd.randrange(256) if n % 3 == 0 else rnd.randrange(4) for _ in range(7)], view=rnd.choice((STLREC, MOVIE)), pp=rnd.randrange(16), rate=rnd.randrange(12), tv=rnd.randrange(3))
        c.sets = {k: v if rnd.random() < .7 else rnd.randrange(256) for k, v in c.sets.items()}; c.on().wait(400)
        for _ in range(12):
            for a in rnd.sample([c.h_cam + 0x1C, c.h_his + 0x1C, c.vm, c.vm + 0x20, c.layers + 16 * 6 + 4, c.layers + 16 * 19 + 4, c.cam, c.his, c.cam + 0x174, c.cam + 0x210, c.cam + 0x214], 3):
                keep = c.r32(a); c.w32(a, wild()); c.until(c.us + 1000 * rnd.randrange(100, 500), paint=False); c.w32(a, keep)   # what another thread may see while Sony rebuilds
            c.meter(rnd.randrange(-128, 128), rnd.randrange(5), rnd.randrange(3), rnd.randrange(3)); c.shutter(rnd.getrandbits(rnd.randrange(1, 32)), rnd.getrandbits(rnd.randrange(1, 32)))
            c.bins([rnd.getrandbits(rnd.randrange(1, 17)) for _ in range(128)]); c.wait(300); c.paint()
        c.off(); assert c.thread["done"] and not c.fds and not c.objs and not c.stray and c.max_rects <= 122, (n, c.max_rects)


def test_error_flag():
    """The MODS page says ERR after a refusal (byte 0x8E of the loader's record) and nothing after a normal ON."""
    for bad in (None, "A_FILLRECT"):
        c = Cam(bad=bad); rec = bytearray(0x644); rec[0:8] = b"Expo Lab"; rec[0x8C], rec[0x8D], rec[0x8F], rec[0x91] = 2, 1, 4 | 32, 1
        struct.pack_into("<3I", rec, 0x94, len(MODF["code"]), MODF["bss"], c.base); a = HEAP + 0x20000; c.u.mem_write(a, bytes(rec))
        c.on(rec=a); assert c.u.mem_read(a + 0x8E, 1)[0] == (1 if bad else 0), "ERR on the MODS page"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
    print("all tests passed", hashlib.sha256(MOD.read_bytes()).hexdigest()[:12])
