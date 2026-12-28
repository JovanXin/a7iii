#!/usr/bin/env python3
"""Runs the finished FrameLab.mod (ARM code, as packed) against the real 4.04 libraries.

libObj.so and viewUnified2.so are loaded as they are; the mod checks their bytes itself. When it calls one of Sony's
functions the test answers in its place and notes the call, so what is drawn, asked and written can be compared with the
geometry of frame_geom.h (checked on its own by test_frame_geom.py). The mod's thread is run in steps, from one sleep to
the next. FW_LIB = folder with the two libraries.
"""
import os
import pathlib
import struct

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_MODE_THUMB, Uc
from unicorn import arm_const as A

import test_frame_geom as G

HERE = pathlib.Path(__file__).resolve().parent
RAW = pathlib.Path(os.environ.get("MOD_PATH", HERE / "build/FrameLab.mod")).read_bytes()
LIBS = {n: (ref, live, pathlib.Path(os.environ["FW_LIB"], n)) for n, ref, live in
        (("libObj.so", 0x062C0000, 0x09000000), ("viewUnified2.so", 0x1436C000, 0x18000000))}
LIB_DATA = {n: [(s["p_vaddr"], s.data()) for s in ELFFile(path.open("rb")).iter_segments() if s["p_type"] == "PT_LOAD"]
            for n, (_, _, path) in LIBS.items()}
SIZE = {"libObj.so": 0x1400000, "viewUnified2.so": 0xB00000}
CODE, HEAP, STACK, HALT = 0x50000100, 0x51000000, 0x52100000, 0x5F000000
GE, CANVAS, RECORD, VM, MODELS, CAMREC, CAMERA = (HEAP + 0x1000 * i for i in (1, 3, 6, 7, 8, 9, 0x20))
FOCAL, APS_C = CAMERA + 0x5DA8, CAMERA + 0x5E24
R = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(8)]
SP, LR, PC = A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC
FULL = (0, 0, 640, 480)
LIMIT = 20_000_000                                       # microseconds; with an instruction count Unicorn miscounts IT blocks
NAMES = ("GE_INSTANCE POST_RENDER CANVAS SCISSOR BEGIN_SCENE END_SCENE FILL_RECT SET_STATE GET_STATE SET_MODE GET_MODE PUSH POP LOAD "
         "PAINT_ASK PAINT_DONE EV_CTOR EV_PUSH MODEL_RECORD NEW THREAD DETACH LIST_CTOR LIST_DTOR MODEL_INFO FIND_INT OUTPUT_TYPE "
         "IS_RECORDING ZOOM_RATE CANVAS_CLASS CAMERA_CLASS MODELS PAINT_COUNT EV_MANAGER SCREEN_STATE").split()
FUNCTIONS = NAMES[:29]
# Read in the running 4.04 firmware (virtual camera, 24 Dec 2026; photo, movie, menu and playback): the first word of what the
# canvas function returns. A number of its own on purpose: taken from the mod, a wrong class in the mod would go unnoticed.
CANVAS_REF, CANVAS_IS = 0x07513398, 0x07513398 - 0x062C0000 + 0x09000000
CANVAS_SLOTS = dict(SET_STATE=0x24, GET_STATE=0x28, FILL_RECT=0x7C, PUSH=0xC8, POP=0xCC, SET_MODE=0xD0, GET_MODE=0xD8, LOAD=0x124)


def parse():
    magic, ver, _, name, size, _, bss, on, off, hooks = struct.unpack_from("<III32sIIIIII", RAW)
    assert magic == 0x444F4D53 and ver == 2 and hooks == 0 and name.split(b"\0")[0] == b"Frame Lab"
    code, pos = bytearray(RAW[68:68 + size]), 68 + size
    m, nlib, nrel = struct.unpack_from("<IHH", RAW, pos)
    assert m == 0x31434C52
    pos += 8
    move, words = [], []
    for _ in range(nlib):
        ref, live, _ = LIBS[RAW[pos + 8:pos + 32].split(b"\0")[0].decode()]
        assert struct.unpack_from("<I", RAW, pos)[0] == ref
        move.append(live - ref)
        pos += 32
    for _ in range(nrel):
        e, = struct.unpack_from("<I", RAW, pos)
        pos += 4
        v = struct.unpack_from("<I", code, e & 0xFFFFFF)[0] + move[e >> 24]
        struct.pack_into("<I", code, e & 0xFFFFFF, v)
        words.append((e & 0xFFFFFF, v))
    menu = RAW[pos + 4:]                                                      # after the block's checksum
    assert menu[:4] == b"SMNU" and menu[4] == 8 and menu[5] == 0
    return bytes(code), bss, on, off, struct.unpack_from("<I", menu, 8)[0], [v for _, v in sorted(words)]


MOD, BSS, ON, OFF, CFG_FN, API = parse()
assert len(API) == len(NAMES) == 35
API = dict(zip(NAMES, API))


class Cam:
    def __init__(self, cfg=(1, 1, 1, 0, 0, 0, 0, 2), bad=None, thread_fails=False):
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A7)                           # VFPv4 like the camera's A5, switched on
        u.reg_write(A.UC_ARM_REG_C1_C0_2, u.reg_read(A.UC_ARM_REG_C1_C0_2) | 0xF << 20)
        u.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
        for base, size in ((CODE & ~0xFFF, 0x10000), (HEAP, 0x80000), (STACK - 0x20000, 0x20000), (HALT, 0x1000)):
            u.mem_map(base, size)
        for name, (_, live, _) in LIBS.items():
            u.mem_map(live, SIZE[name])
            for at, data in LIB_DATA[name]:
                u.mem_write(live + at, data)
        if bad:
            a = API[bad] & ~1
            u.mem_write(a + 5, bytes([u.mem_read(a + 5, 1)[0] ^ 1]))
        u.mem_write(CODE, MOD)
        self.bss = CODE + ((len(MOD) + 3) & ~3)
        self.set(*cfg)
        self.calls, self.fills, self.log, self.events, self.heap = [], [], [], [], HEAP + 0x30000
        self.scissor, self.scene, self.state, self.mode, self.stack, self.now = None, 0, {0: 0, 1: 0x170067}, 5, [None], 5000
        self.model = {(0x8F, 0x3CE): 240, (0x94, 0x3EE): 0}
        self.out, self.pic, self.rec, self.zoom, self.gate, self.maps, self.fds, self.lists = 1, 3, 0, 0, 0, [], {}, 0
        self.napping, self.thread, self.thread_fails, self.stop, self.woken = None, None, thread_fails, None, 0
        self.sleep_says, self.in_thread, self.thread_naps = -110, False, 0
        w = self.word
        w(CANVAS, CANVAS_IS), w(API["EV_MANAGER"], 0xABC0)
        w(API["MODELS"], VM), w(VM + 0x18, MODELS), w(CAMREC + 0x1C, CAMERA), w(CAMERA, API["CAMERA_CLASS"]), w(FOCAL, 240), w(APS_C, 0)
        w(API["SCREEN_STATE"], 0), w(API["SCREEN_STATE"] + 0x20, 0), u.mem_write(API["PAINT_COUNT"], b"\0")
        self.clip(FULL)
        self.start = self.libraries()
        self.entry = {v & ~1: n for n, v in API.items() if n in FUNCTIONS}
        for _, live, _ in LIBS.values():
            u.hook_add(UC_HOOK_CODE, self.sony, begin=live, end=live + 0x13FFFFF)
        u.hook_add(UC_HOOK_INTR, self.svc)
        u.hook_add(UC_HOOK_MEM_INVALID, self.wild)

    # ---- memory
    def word(self, a, v=None):
        if v is not None:
            self.u.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))
        return struct.unpack("<I", self.u.mem_read(a, 4))[0]

    def set(self, *cfg):
        self.u.mem_write(self.bss, bytes(cfg))
        self.cfg = list(cfg)

    def lens(self, focal, crop=0, zoom=0):
        """The camera tells the model, and the model has it in its memory."""
        self.model[(0x8F, 0x3CE)], self.model[(0x94, 0x3EE)], self.zoom = focal, crop, zoom
        self.word(FOCAL, focal), self.word(APS_C, crop)

    def clip(self, c):
        self.u.mem_write(GE + 0x210, struct.pack("<4h", *c))

    def wild(self, u, _a, addr, _n, _v, _d):
        raise AssertionError(f"bad memory access at {addr:#x}, pc {u.reg_read(PC):#x}")

    # ---- Sony's side
    def sony(self, u, pc, _n, _d):
        name = self.entry.get(pc)
        assert name, f"the mod ran into a library at {pc:#x}"
        self.calls.append(name)
        v = getattr(self, "f_" + name.lower())(*(u.reg_read(x) for x in R[:4]))
        u.reg_write(R[0], int(v or 0) & 0xFFFFFFFF)
        u.reg_write(PC, u.reg_read(LR))

    def f_ge_instance(self, *_): return GE
    def f_canvas(self, *_): return CANVAS
    def f_get_state(self, c, k, *_): return self.state[k]
    def f_set_state(self, c, k, v, _): self.state[k] = v
    def f_get_mode(self, *_): return self.mode
    def f_set_mode(self, c, m, *_): self.mode = m
    def f_push(self, *_): self.stack.append(self.stack[-1])
    def f_pop(self, *_): self.stack.pop()
    def f_new(self, n, *_): self.heap += 64; return self.heap
    def f_list_ctor(self, p, *_): self.lists += 1
    def f_list_dtor(self, p, *_): self.lists -= 1
    def f_is_recording(self, *_): return self.rec
    def f_zoom_rate(self, *_): return self.zoom
    def f_scissor(self, *box): self.scissor = box
    def f_detach(self, *_): return 0

    def f_thread(self, tid, attr, fn, arg):
        assert self.thread is None and not attr and CODE <= fn < CODE + len(MOD)
        if self.thread_fails:
            return 11
        self.word(tid, 77)
        self.thread = fn
        return 0

    def f_model_record(self, models, n, *_):
        assert (models, n) == (MODELS, 11)
        return CAMREC

    def f_begin_scene(self, colour, *_):
        assert colour == 0 and not self.scene, "a scene must not clear the screen"
        self.scene = 1
        self.u.mem_write(CANVAS + 0x404, b"\1")

    def f_end_scene(self, *_):
        self.scene = 0
        self.u.mem_write(CANVAS + 0x404, b"\0")

    def f_load(self, c, m, *_):
        assert self.mode == 0 and len(self.stack) > 1
        self.stack[-1] = struct.unpack("<16f", self.u.mem_read(m, 64))

    def f_fill_rect(self, c, colour, rect, _):
        assert c == CANVAS and self.scene and self.state == {0: 1, 1: 0x00910091} and self.mode == 0
        self.fills.append((tuple(self.u.mem_read(colour, 4)), struct.unpack("<4h", self.u.mem_read(rect, 8)), self.stack[-1], self.scissor))

    def f_model_info(self, name, info, out, given):
        assert bytes(self.u.mem_read(name, 6)) == b"@M00B\0" and given == 0
        self.info = info
        return any(k[0] == info for k in self.model)

    def f_find_int(self, lst, what, *_):
        v = self.model.get((self.info, what))
        if v is None:
            return 0
        self.word(HEAP + 0xA010, v)
        return HEAP + 0xA000

    def f_output_type(self, this, pic, *_):
        assert self.word(this + 8) == 4
        self.word(pic, self.pic)
        return self.out

    def f_ev_ctor(self, ev, ident, kind, dest):
        assert (ident, kind, dest) == (0x150701A0, 4, 1)

    def f_ev_push(self, mgr, ev, flag, _):
        assert mgr == 0xABC0 and flag == 1
        self.events.append(self.u.mem_read(API["PAINT_COUNT"], 1)[0])

    # ---- the kernel
    def svc(self, u, _i, _d):
        nr, a = u.reg_read(R[7]), [u.reg_read(x) for x in R[:6]]
        ret = 0
        if nr == 5:
            path = bytes(u.mem_read(a[0], 32)).split(b"\0")[0].decode()
            assert path == "/tmp_bt/mods/frame_lab.log" or (path in ("/dev/mem", "/proc/self/mem") and a[1] & 3 == 0), (path, a[1])
            ret = 40 + len(self.fds)
            self.fds[ret] = path
        elif nr == 4:
            assert self.fds[a[0]].endswith("frame_lab.log")
            self.log.append(bytes(u.mem_read(a[1], a[2])).decode())
            ret = a[2]
        elif nr == 192 and a[4] == 0xFFFFFFFF:                                # the overlay hubs' own pages
            self.heap = (self.heap + 0x1FFF) & ~0xFFF
            ret = self.heap
            self.heap += 0x1000
        elif nr == 192:
            assert self.fds[a[4]] == "/dev/mem" and a[2] == 1, "only reading"
            self.maps.append((a[5] << 12, self.now))
            ret = HEAP + 0x70000
            marks = {0x03E0D000: [(0x798, "600cd20f"), (0x7A0, "600cb00f")], 0x03D7B000: [(0x22A, "4368012b05d006d3022b0ed1")],
                     0x03A6E000: [(0x928, "012b12d03ae0122171f706f3")]}[a[5] << 12]
            u.mem_write(ret, bytes(0x1000))
            if self.gate and (a[5] << 12 != 0x03A6E000 or self.gate == 2):
                for o, h in marks:
                    u.mem_write(ret + o, bytes.fromhex(h))
        elif nr == 263:
            self.word(a[1], self.now // 1000), self.word(a[1] + 4, self.now % 1000 * 1000000)
        elif nr == 180:
            assert self.fds[a[0]] == "/proc/self/mem" and a[5] == 0
            try:
                u.mem_write(a[1], bytes(u.mem_read(a[4], a[2])))
                ret = a[2]
            except Exception:
                ret = -5
        elif nr == 240 and a[1] == 0:                                         # the thread sleeps
            assert self.word(a[3]) == 0 and 100e6 <= self.word(a[3] + 4) < 1e9 and self.word(a[0]) == a[2] == 1
            self.stop, ret = "thread", self.sleep_says
            u.emu_stop()
        elif nr == 240:
            assert a[1] == 1 and self.word(a[0]) == 0
            self.woken += 1
        elif nr == 162:
            if self.in_thread:
                self.thread_naps += 1
            else:
                self.napping = (self.slot(), self.thread is not None)
            self.stop = "nap"
            u.emu_stop()
        elif nr not in (6, 91, 0xF0002, 144):
            raise AssertionError(f"unexpected system call {nr}")
        u.reg_write(R[0], ret & 0xFFFFFFFF)

    # ---- running the mod
    def run(self, addr, r0=0, r4=0):
        """On Sony's UI thread. While it sleeps, the mod's own thread runs."""
        u = self.u
        for reg, v in ((R[0], r0), (R[1], r0), (R[4], r4), (R[5], 0x5555), (SP, STACK - 0x100), (LR, HALT | 1)):
            u.reg_write(reg, v)
        pc = addr | 1
        for _ in range(500):
            self.stop = None
            u.emu_start(pc, HALT, timeout=LIMIT)
            if not self.stop:
                break
            mine = u.context_save()
            self.step()
            u.context_restore(mine)
            pc = u.reg_read(PC) | 1
        assert u.reg_read(PC) == HALT and u.reg_read(SP) == STACK - 0x100 and u.reg_read(R[5]) == 0x5555 and u.reg_read(R[4]) == r4, "did not come back cleanly"

    def step(self):
        """The mod's thread, until it sleeps again or ends."""
        u = self.u
        if self.thread is None:
            return
        if isinstance(self.thread, int):
            u.reg_write(SP, STACK - 0x10000), u.reg_write(LR, HALT | 1), u.reg_write(R[0], 0)
            pc = self.thread | 1
        else:
            u.context_restore(self.thread)
            pc = u.reg_read(PC) | 1
        self.stop, self.in_thread = None, True
        u.emu_start(pc, HALT, timeout=LIMIT)
        self.in_thread = False
        if self.stop:
            self.thread = u.context_save()
        else:
            assert u.reg_read(PC) == HALT and u.reg_read(SP) == STACK - 0x10000
            self.thread = None

    def slot(self):
        """Frame Lab's place in the shared overlay hub (place 0 of the hub in slot 7)."""
        cb = self.word(GE + 0x22C)
        if not cb:
            return 0
        lab = self.word((cb & ~0xFFF) + 8 + 4 * 7)
        return self.word((lab & ~0xFFF) + 8) if lab else 0

    def on(self):
        rec = bytearray(0xA0)
        rec[:9], rec[0x8C], rec[0x8D] = b"Frame Lab", 2, 1
        struct.pack_into("<3I", rec, 0x94, len(MOD), BSS, CODE)
        self.u.mem_write(RECORD, bytes(rec))
        self.run(CODE + ON, 1, RECORD)

    def off(self):
        self.events = []
        self.run(CODE + OFF, 0)

    def draw(self):
        """One repaint, as Sony's postRender does it."""
        self.fills, self.events, self.calls = [], [], []
        before = (dict(self.state), self.mode, len(self.stack))
        cb = self.word(GE + 0x22C)
        if cb:
            self.run(cb & ~1)
        assert (self.state, self.mode, len(self.stack)) == before and not self.scene and self.lists == 0, "Sony's drawing state was not put back"
        return self.fills

    def watch(self):
        """What the thread asks for in its next look."""
        self.events = []
        self.step()
        return self.events

    def libraries(self):
        """All memory of both libraries, without what this test itself changes."""
        out = []
        for name, (_, live, _) in LIBS.items():
            mem = bytearray(self.u.mem_read(live, SIZE[name]))
            for at, n in ((API["SCREEN_STATE"], 0x24), (API["EV_MANAGER"], 4), (API["MODELS"], 4)):
                if live <= at < live + len(mem):
                    mem[at - live:at - live + n] = bytes(n)
            out.append((live, mem))
        return out

    def untouched(self, asked=True):
        """The mod wrote nothing into the libraries (code, data, .bss) but the repaint counter."""
        for (live, was), (_, now) in zip(self.start, self.libraries()):
            if asked and live <= API["PAINT_COUNT"] < live + len(now):
                now[API["PAINT_COUNT"] - live] = 0
            assert now == was, "library memory changed"


COLOUR = [(255, 255, 255), (255, 221, 0), (255, 51, 34), (51, 255, 51), (0, 221, 255), (0, 0, 0)]


def expected(c, clip=FULL):
    """The bars of frame_geom.h as fills: colour, rectangle or the line's two ends."""
    b = G.bars(*c.cfg, out=c.out, pic=c.pic, crop=c.model[(0x94, 0x3EE)] == 1, gate=c.gate, focal=c.model.get((0x8F, 0x3CE), 0), zoom=c.zoom or 100)
    line, rgb = [5, 8, 11, 15, 15, 15][c.cfg[7]], COLOUR[c.cfg[6]]
    box = 102 if rgb == (0, 0, 0) else 0
    ink = {G.LINE: tuple(v * line // 15 for v in rgb) + (line * 17,), G.BOX: (box, box, box, 102),
           G.EDGE: ((255 * line // 15 if box else 0,) * 3) + (line * 17,),
           G.TEXT: tuple(v * max(line, 12) // 15 for v in rgb) + (max(line, 12) * 17,), G.DIM: (0, 0, 0, [0, 0, 4, 8, 11, 15][c.cfg[3]] * 17)}
    out = []
    for x, y, w, h, k, slanted in b:
        if slanted:
            out.append((ink[k], (x / 16, y / 16, w / 16, h / 16), (2 if c.cfg[7] == 4 else 1) + 2 * (k == G.EDGE)))
        elif x < clip[2] and x + w > clip[0] and y < clip[3] and y + h > clip[1]:
            out.append((ink[k], (x, y, w, h), 0))
    return out


def alike(a, b):
    """Equal; the ends of a slanted line may differ by 1/16 pixel (the Mac and the camera round differently)."""
    return a[0] == b[0] and abs(a[2] - b[2]) < 1e-3 and max(abs(p - q) for p, q in zip(a[1], b[1])) <= (0 if isinstance(b[1][0], int) else 0.07)


def same(c, clip=FULL):
    got, want = [], expected(c, clip)
    for colour, rect, m, scissor in c.fills:
        t = 0
        assert scissor == (clip[0], clip[1], clip[2] - clip[0], clip[3] - clip[1])
        if m:                                                                 # the unit square through the matrix
            dx, dy, nx, ny, ox, oy = m[0], m[1], m[4], m[5], m[12], m[13]
            t = (nx * nx + ny * ny) ** .5
            assert rect == (0, 0, 1, 1) and abs(dx * nx + dy * ny) < 0.02
            x, y = ox + nx / 2, oy + ny / 2
            rect = tuple(round(v * 16) / 16 for v in (x, y, x + dx, y + dy))
        got.append((colour, rect, t))
    if clip != FULL:                                                          # slanted lines beside the clip may be left out
        near = lambda r: min(r[0], r[2]) < clip[2] and max(r[0], r[2]) > clip[0] and min(r[1], r[3]) < clip[3] and max(r[1], r[3]) > clip[1]
        want = [w for w in want if any(alike(g, w) for g in got) or isinstance(w[1][0], int) or near(w[1])]
    assert len(got) == len(want) and all(map(alike, got, want)), (len(got), len(want), [p for p in zip(got, want) if not alike(*p)][:2])
    return len(got)


def main():
    done = []

    def ok(text):
        done.append(text)
        print(f"{len(done):2} {text}", flush=True)

    for name in FUNCTIONS:
        c = Cam(bad=name)
        c.on()
        assert c.slot() == 0 and c.thread is None and c.draw() == [] and "fl_refused" in c.log[-1] and c.u.mem_read(RECORD + 0x8E, 1) == b"\1", name
        c.off()
        assert c.events == []
        c.untouched(asked=False)
    ok(f"one wrong byte in any of the {len(FUNCTIONS)} functions: not ON, nothing written, the MODS page shows ERR")

    c = Cam()
    assert c.word(c.word(CANVAS_IS - 4) + 0x09000000 + 4) and API["CANVAS_CLASS"] == CANVAS_IS
    name = bytes(c.u.mem_read(c.word(c.word(CANVAS_IS - 4) + 0x09000000 + 4) + 0x09000000, 40)).split(b"\0")[0]
    assert name == b"N6gemini24GraphicsContext3DMusashiE", name
    for n, slot in CANVAS_SLOTS.items():
        assert c.word(CANVAS_IS + slot) + 0x09000000 == API[n], f"{n} is not the canvas's own"
    ok("the canvas of the running camera is a GraphicsContext3DMusashi; all 8 drawing functions the mod calls are its own")

    c = Cam()
    c.word(CANVAS, CANVAS_IS + 8)
    c.on()
    assert c.slot() == 0 and c.thread is None and c.draw() == [] and "fl_refused 0000001e" in c.log[-1] and c.u.mem_read(RECORD + 0x8E, 1) == b"\1"
    c.off()
    c = Cam()
    c.on()
    c.word(CANVAS, CANVAS_IS + 8)
    assert c.draw() == []
    c.word(CANVAS, CANVAS_IS)
    c.draw()
    assert same(c) > 20
    ok("another kind of canvas: not ON, the MODS page shows ERR; if it comes later, nothing is drawn until the known one is back")

    c = Cam()
    c.u.mem_write(API["EV_PUSH"] & ~1, bytes.fromhex("dff804f000bf00bf") + struct.pack("<I", 0x50008001))      # as in RecipeLab.mod
    c.on()
    assert c.slot() and c.draw() and c.events == [2]
    c.off()
    ok("Recipe Lab ON first (the loader's jump at the start of the event function): ON all the same")

    c = Cam()
    assert c.draw() == []
    c.on()
    assert c.slot() and "fl_on " in c.log[-1] and c.u.mem_read(RECORD + 0x8E, 1) == b"\0"
    c.draw()
    n = same(c)
    assert n == len(G.bars(1, focal=240)) > 20 and c.events == [2] and c.scissor == (0, 0, 640, 480)
    for _ in range(3):
        c.draw()
        assert same(c) == n and c.events == []
    ok(f"ON with a 24 mm lens: {n} bars for 35 50 85; one repaint asked for, then none while nothing changes")

    assert c.watch() == [] == c.watch()
    for focal, crop in ((280, 0), (700, 0), (700, 1)):
        c.lens(focal, crop)
        assert c.watch() == [2] == c.watch() and c.events == [2]              # until Sony has repainted
        c.draw()
        same(c)
        assert c.watch() == []
    c.word(CAMERA, 0x1234)                                                    # not the camera model we know
    c.draw()
    c.lens(350)
    assert c.watch() == []
    c.word(CAMERA, API["CAMERA_CLASS"]), c.draw()
    c.word(CAMREC + 0x1C, 0), c.draw()
    c.lens(240)
    assert c.watch() == []
    c.word(CAMREC + 0x1C, CAMERA), c.draw()
    for hide in ("off", "menu"):
        c.set(0 if hide == "off" else 1, 1, 1, 3, 0, 0, 0, 2), c.word(API["SCREEN_STATE"], 2 if hide == "menu" else 0)
        c.draw()
        c.lens(500)
        assert c.watch() == []
        c.lens(240)
    c.word(API["SCREEN_STATE"], 0), c.set(1, 1, 1, 0, 0, 0, 0, 2), c.draw()
    ok("zooming: the thread asks for a repaint only when the lens or APS-C changed, and only while lens lines are on the screen")

    count = most = edges = 0
    for base in [2, 1, 1, 3, 0, 1, 0, 2], [5, 1, 1, 3, 0, 5, 0, 2]:           # with everything on there is no room for the edges
        for i in range(8):
            for v in range(6):
                cfg = list(base)
                cfg[i] = v
                c.lens(0 if i == 1 else 240)
                c.set(*cfg)
                c.run(CODE + CFG_FN, 2)
                c.draw()
                most, count = max(most, same(c)), count + 1
                edges += i == 6 and sum(colour == ((187 if v == 5 else 0,) * 3 + (187,)) for colour, *_ in c.fills)
                assert c.events in ([2], [])
    c.set(*base)
    ok(f"every option of all 8 settings, with little and with everything else on ({count}): drawn as the geometry says, up to {most} bars")
    assert most <= 120 and edges >= 6 * 8, edges                              # dark edges, light ones for black lines

    for f in (0, 160, 350, 500, 850, 1350, 6000):
        for zoom, crop in ((0, 0), (150, 0), (0, 1)):
            c.lens(f, crop, zoom)
            c.draw()
            same(c)
    c.lens(240)
    del c.model[(0x8F, 0x3CE)]
    c.draw()
    same(c)
    c.lens(240)
    for out in range(3):
        for pic in (3, 4, 6):
            c.out, c.pic = out, pic
            c.draw()
            assert same(c)
    c.out, c.pic = 1, 1
    assert c.draw() == []
    c.pic = 3
    ok("7 lenses, digital zoom, APS-C, a lens that says nothing; finder, monitor, HDMI in 3:2, 16:9 and movie; 1:1 draws nothing")

    state = API["SCREEN_STATE"]
    for bit in (1, 4, 5, 6, 7, 28, 29):
        c.draw()
        assert c.fills
        c.word(state, 1 << bit)
        assert c.draw() == [] and c.events == [2] and c.draw() == [] and c.events == [], bit
        c.word(state, 0)
    for flag in (0x20, 0x23):
        c.draw()
        c.u.mem_write(state + flag, b"\1")
        assert c.draw() == [] and c.events == [2]
        c.u.mem_write(state + flag, b"\0")
    c.word(state, 1 << 27)
    assert c.draw()
    c.word(state, 1 << 11)
    c.pic = 6
    assert c.draw()
    c.rec = 1
    assert c.draw() == []
    c.rec = 0
    assert c.draw()
    c.word(state, 0)
    c.pic = 3
    ok("hidden in the menu, playback, focus magnifier, video playback, picture review and while recording; back afterwards")

    c.draw()
    for clip in ((0, 430, 640, 480), (300, 200, 340, 240), (0, 0, 60, 40), (100, 100, 100, 200)):
        c.clip(clip)
        c.draw()
        if clip[0] == clip[2]:
            assert c.fills == []
        else:
            assert same(c, clip) < 120 and c.scissor == (0, 0, 640, 480)
    c.clip(FULL)
    ok("a part of the screen: only bars that touch it, cut off exactly at its edge")

    c.word(state, 1 << 11)
    c.pic = 6
    for gate in (1, 2, 0):
        c.gate, c.now = gate, c.now + 1500
        c.draw()
        same(c)
    c.clip((0, 0, 640, 40))
    c.maps, c.now = [], c.now + 1500
    for _ in range(20):
        c.now += 50
        c.draw()
    assert 1 <= len(c.maps) <= 3
    c.clip(FULL)
    c.word(state, 0)
    c.pic = 3
    ok("movie mode: Open Gate's 3:2 window found by its marks (read only, once a second)")

    c.untouched()
    c.off()
    assert c.slot() == 0 and c.thread is None and c.napping == (0, False) and c.woken == 1 and c.events == [2] and "fl_off " in c.log[-1]
    assert c.draw() == []
    c.off()
    assert c.events == []
    c.on()
    assert c.draw() and c.slot()
    c.lens(500)                                                               # OFF in the middle of a zoom, before any repaint
    c.watch()
    c.off()
    assert c.thread is None and c.slot() == 0
    c.untouched()
    ok("OFF: the thread is woken and gone and the overlay place is free before OFF returns, one full repaint; ON again works")

    c = Cam()
    c.on()
    c.draw()
    c.watch()
    c.sleep_says = -38                                                        # the kernel refuses to let it sleep
    for _ in range(8):
        c.watch()
    assert c.thread_naps >= 4
    c.off()
    assert c.thread is None
    c = Cam(thread_fails=True)
    c.on()
    assert "fl_on_nothread" in c.log[-1] and c.draw() and same(c)
    c.off()
    assert c.slot() == 0 and "fl_off " in c.log[-1]
    c = Cam()
    c.on()
    c.word(CANVAS, 0x1234)
    assert c.draw() == [] and "FILL_RECT" not in c.calls
    c.off()
    ok("no thread to be had: lines without the zoom watch; an unknown canvas class: nothing is drawn")

    print(f"all {len(done)} simulated checks passed; the only byte written in Sony's libraries is the repaint counter")


if __name__ == "__main__":
    main()
