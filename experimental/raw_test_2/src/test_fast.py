#!/usr/bin/env python3
"""The fast record from end to end: the finished MotionLog.mod, Sony's sending of changed settings (as 0x6386d6fc does it), and the
stabiliser chip's OWN program for recording and sending (chip 0x6ade, 0x34d6, 0x365a, run by t/gyro_fast/h8sim.py). A made-up
movement with a 120 Hz vibration goes in; what comes out of the .gcsv maths is compared with it.   test_fast.py CASE"""
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "t/gyro_fast")]
src = (HERE / "test_motion_log_unicorn.py").read_text()
__file__ = str(HERE / "test_motion_log_unicorn.py")
exec(compile(src[:src.index("# 1. refusals")], __file__, "exec"))
import motion_gyroflow_fast as mf                         # noqa: E402
from sender import Sender, receive                        # noqa: E402
from h8sim import H8                                      # noqa: E402

SPEED = 3
VIB = 120.0


def truth(what, t):
    """Steps of the gyroscope at t seconds."""
    w = 2 * math.pi
    if what == "up":
        return -23 + 900 * math.sin(w * 0.9 * t) + 260 * math.sin(w * 5.3 * t) + 60 * math.sin(w * VIB * t)
    if what == "side":
        return 26 + 1100 * math.sin(w * 0.7 * t + 1) + 200 * math.sin(w * 7.1 * t) + 45 * math.sin(w * VIB * t + 0.8)
    return 1922 + 90 * math.sin(w * 0.8 * t) + 30 * math.sin(w * 90 * t)


class FastChip(Chip):
    deaf = False                                           # True: the camera and the chip do not talk

    """Chip, with the real program for the fast record. swap: which way round the chip keeps the two axes."""

    def __init__(self, swap=0, clock=1.0, **k):
        super().__init__(**k)
        self.swap, self.clock, self.h, self.step, self.cam, self.sent, self.back = swap, clock, H8(), 0, None, 0, []
        for base, page in ((0x13100, PAGE4), (0x13200, PAGE5)):
            for i, b in enumerate(page):
                self.h.mem[base + i] = b
        self.h.mem[0x11A32] = 0
        self.now = {}

    def value(self, what, x):
        if what in ("up", "side", "tilt"):
            return self.reading(what, math.floor(x / 4 * 0 + x * self.T * 1e-6 * 2000 * self.clock))
        return super().value(what, x) if what not in ("V", "H", "turn") else 0

    def reading(self, what, k): return round(truth(what, k / 2000 / self.clock))

    def steps(self, until):
        h = self.h
        while self.step <= until:
            k = self.step
            up, side, tilt = (self.reading(w, k) for w in ("up", "side", "tilt"))
            a, b = (-side, -up) if self.swap else (up, side)
            for at, v in ((0x112A8, a), (0x112AA, b), (0xFF3F0008, 0x800 + side // 3), (0xFF3F000A, tilt), (0x111F0, 5 * up), (0x111F2, 5 * side)):
                h.wr(at, v & 0xFFFF, 2)
            h.call(0x6ADE)
            self.step += 1

    PAIRS = ((0x6467E857, 0xA857, 256), (0x6467E957, 0xA957, 256), (0x6467FF57, 0xBF57, 256), (0x6467FA57, 0xBA57, 256), (0x6475128E, 0xC28E, 4), (0x646FBA0C, 0xDA0C, 4))

    def settings(self):
        """Once per picture Sony's own sender (0x6386d6fc) runs on its real code, and the chip's own program (0x8eaa) takes what it sends."""
        mem = self.cam.u
        if not hasattr(self, "sony"):
            self.sony, self.told = Sender(), []
            self.sony.wr(0x6467ED57 + 0x48, b"\1\2\3\4")      # page 21 differs from what was sent, as in the saved camera
        if self.deaf:
            return
        for va, off, n in self.PAIRS:
            self.sony.wr(va, mem.mem_read(DEV + off, n))
        x = self.sony.once()
        for va, off, n in self.PAIRS:
            if va in (0x6467E957, 0x6467FA57, 0x6475128E):
                mem.mem_write(DEV + off, self.sony.rd(va, n))
        if x:
            self.told.append(x)
            receive(self.h, *x)
            self.sent += 1

    def packet(self, w, x):
        self.steps(math.floor(x * self.T * 1e-6 * 2000 * self.clock))
        h, H = list(struct.unpack(">64H", super().packet(w, x))), self.h
        reply = {0: 5, 1: 6, 2: 7, 3: 8}[w]
        buf, second = {5: 0x13600, 6: 0x13680, 7: 0x13700, 8: 0x13780}[reply], {5: 0x3C, 6: 0x34, 7: 0x4C, 8: 0x56}[reply]
        if w == 3 and H.mem[0x13283] != 0xFF:
            h[0x5C // 2] = 0                               # chip 0x2446: not filled in any more
        n1, n2 = H.rb(buf + 4), H.rb(buf + 5)
        h[2] = n1 << 8 | n2
        for i in range(n1):
            h[3 + i] = H.rd(buf + 6 + 2 * i, 2)
        for i in range(n2):
            h[second // 2 + i] = H.rd(buf + second + 2 * i, 2)
        if w == 3:
            for i in range(0x0C, 0x1C, 2):
                h[i // 2] = H.rd(buf + i, 2)
            self.settings()
        self.tilt_now = h[0x5C // 2]
        v = 0
        for q in h[:63]:
            v ^= q
        h[63] = v ^ 0x0F0F
        H.p("r0l", reply)                                  # this packet is on its way: the chip fills in the next one
        H.call(0x34D6)
        H.call(0x365A)
        return struct.pack(">64H", *h)

    def go(self, cam, us):
        self.cam = cam
        super().go(cam, us)


def error(log, rows, t0, lo=1.0):
    """Turning speed in the .gcsv against the truth, degrees per second (rms), for up/down, left/right, tilt; and of the vibration alone."""
    c, s = math.cos(mg.AXES), math.sin(mg.AXES)
    best = None
    for shift in [i / 16000 for i in range(-160, 161)]:
        e, m, n = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], 0
        for r in rows[len(rows) // 5: -len(rows) // 5][:: 7]:
            t = t0 + r[0] + mg.CLIP_LATE + shift
            u, v = truth("up", t) + 23, truth("side", t) - 26
            for k, w, g in ((0, (c * u - s * v) * mg.STEP, r[1]), (1, (s * u + c * v) * mg.STEP, r[2])):
                e[k] += (w - g) ** 2
                m[k] += w - g
            w = (truth("tilt", t - mg.TILT_LATE) - 1922) * mg.TILT_STEP - r[3]      # the converter allows for a tilt that comes later
            e[2] += w ** 2
            m[2] += w
            n += 1
        # the resting value of the gyroscope is found by motion_gyroflow.py, with or without the fast record: a constant, shown apart
        q = [math.degrees(math.sqrt(max(0.0, x / n - (y / n) ** 2))) for x, y in zip(e, m)]
        if best is None or q[0] + q[1] < best[0] + best[1]:
            best = (*q, shift, [math.degrees(y / n) for y in m])
    return best


def movie(mode, ms=5000, **k):
    lag, clip = k.pop("lag", 0), k.pop("fps", 59.94)
    c = Cam(cfg=(1, 0, 0, mode), chip=FastChip(fps=clip, **k), lag=lag).on()
    c.wait(600)
    c.t_on = c.us
    c.movie = 1
    c.wait(ms)
    c.seen_line, c.mid = c.line(), {a: c.u.mem_read(DEV + 0xA000 + a, 1)[0] for a in sorted(OURS)}
    c.movie = 0
    c.clips.append(("C0012.MP4", 105))
    c.wait(1900)
    return c


def stock(c): return bytes(c.u.mem_read(DEV + 0xC290, 2)) == b"\x16\0" and bytes(c.u.mem_read(DEV + 0xDA0C, 4)) == bytes.fromhex("57016864") and all(bytes(c.u.mem_read(DEV + 0xA000 + a, 256)) == b for a, b in SETTINGS_STOCK.items()) and all(c.chip.h.mem[0x13100 + i] == PAGE4[i] and c.chip.h.mem[0x13200 + i] == PAGE5[i] for i in range(256))


def check(tag, mode, limit, vib=True, pieces=1, **k):
    c = movie(mode, **k)
    log = mf.Log(bytes(c.files["D:/MOTION/C0012.MLG"]))
    rows = mf.speeds(log, sensor=False)
    c.log_ = log
    print(mf.report(log, rows))
    first = next(k for k in range(10 ** 6) if c.chip.value("side", k) == log.pics[0][mg.SIDE] and c.chip.value("up", k) == log.pics[0][mg.UP])
    e = error(log, rows, first * c.chip.T * 1e-6)
    slow = error(log, mg.speeds(log, sensor=False, parts=33), first * c.chip.T * 1e-6)
    c.err, c.slow = e, slow
    print(f"     off by (rms, degrees per second): up/down {e[0]:.3f}, left/right {e[1]:.3f}, tilt {e[2]:.3f}, late {e[3] * 1000:+.2f} ms;  with 60/s only: {slow[0]:.3f}, {slow[1]:.3f}, {slow[2]:.3f}")
    print("     constant part (resting value), fast and 60/s:", [f"{x:+.3f}" for x in e[4]], [f"{x:+.3f}" for x in slow[4]])
    ok(f"{tag}: the vibration of {VIB:.0f} Hz is in the file", max(e[:2]) < limit, e)
    ok("   the line on the screen", c.seen_line == ("MOTION 2000/S" if mode == 1 else "MOTION 667/S"), c.seen_line)
    ok("   while filming exactly our bytes are changed", c.mid == dict(zip(sorted(OURS), (0x17, 2, 0xA1, 2, 0x3E, 1) if mode == 1 else (0x17, 2, 0xA1, 8, 0x3E, 3))), c.mid)
    ok("   afterwards every byte of both pages is Sony's again, in the camera and in the chip", stock(c))
    pages = {x[:2] for x in c.chip.told}
    ok("   only our three places were sent to the chip, twice each at most", pages == {(4, 0xF8), (5, 0x80), (5, 0x84)} and len(c.chip.told) <= 8, c.chip.told)
    ok("   nothing else of Sony's memory was written", not c.stray, c.stray[:3])
    return c


def case_2000():
    c = check("2000 per second", 1, 0.35)
    n = sum(len(r[0]) for r in c.log_.runs)
    ok("   nothing is missing", len(c.log_.runs) == 1 and n > 0.93 * 2000 * c.log_.length, (len(c.log_.runs), n))


def case_swapped(): check("2000, axes the other way round, chip's clock 0.1 % fast, 23.976p clock", 1, 0.35, swap=1, clock=1.001, fps=47.952)
def case_667(tag="667 per second with tilt", **k):
    c = check(tag, 2, 1.0, **k)
    ok("   tilt has them too", all(r[3] for r in c.log_.runs) and c.err[2] < 0.6 * c.slow[2], (c.err[2], c.slow[2]))
    gravity(c)
    n = sum(len(r[0]) for r in c.log_.runs)
    ok("   nothing is missing", k.get("lag") or len(c.log_.runs) == 1 and n > 0.93 * 2000 / 3 * c.log_.length, (len(c.log_.runs), n))


def gravity(c):
    rows = c.log_.fast.get(1, [])
    first = next(k for k in range(10 ** 6) if c.chip.value("side", k) == c.log_.pics[0][mg.SIDE] and c.chip.value("up", k) == c.log_.pics[0][mg.UP])
    wrong = sum(list(v[3:6]) != [c.chip.value(q, first + x) for q in ("gx", "gy", "gz")] for x, v in rows)
    ok(f"   gravity: {len(rows)} of {len(c.log_.pics)} kept, none wrong", rows and not wrong, wrong)


def case_667pal(): case_667("667, PAL", fps=50.0)
def case_667film(): case_667("667, true 24p clock, axes the other way round", fps=47.952, swap=1)
def case_667lag(): case_667("667, packets missed", lag=0.02)


def case_lag():
    c = check("2000 with a camera so busy that packets are missed", 1, 1.5, lag=0.02)
    print("     longest pause between two looks", c.log_.gap, "us")


def case_safety():
    c = movie(0, 1500)
    ok("60/s: nothing is written at all", not getattr(c, "set_writes", 0) and stock(c) and c.chip.sent == 0)
    for off in (0x857 + 0xFB, 0x1F57 + 0x80, 0x1F57 + 0x83, 0x1A57 + 0x84, 0x957 + 0xF9):
        c = Cam(cfg=(1, 0, 0, 1), chip=Chip()).on()
        v = c.u.mem_read(DEV + 0xA000 + off, 1)[0] ^ 1
        c.u.mem_write(DEV + 0xA000 + off, bytes([v]))
        c.wait(300)
        c.record(700, "C0012.MP4")
        ok(f"byte {off:#x} is not Sony's: no writing, the usual recording", not getattr(c, "set_writes", 0) and any("ml_fast_refused" in x for x in c.log) and sum("ml_fast_refused" in x for x in c.log) == 6 and not getattr(c, "place_writes", 0) and "D:/MOTION/C0012.MLG" in c.files and c.u.mem_read(DEV + 0xA000 + off, 1)[0] == v, c.log)
    for off, b in ((0xC290, b"\5\0"), (0xDA0C, b"\0")):
        c = Cam(cfg=(1, 0, 0, 1), chip=Chip()).on()
        c.u.mem_write(DEV + off, b)
        c.wait(300)
        c.record(700, "C0012.MP4")
        ok(f"the sender is not parked or its list is not Sony's ({off:#x}): nothing is written", not getattr(c, "set_writes", 0) and not getattr(c, "place_writes", 0), c.log)
    c = Cam(cfg=(1, 1, 0, 1), chip=FastChip()).on()
    c.wait(300)
    c.movie = 1
    c.wait(120)
    c.movie = 0
    c.clips.append(("C0012.MP4", 105))
    c.wait(2500)
    ok("a recording of a tenth of a second: all Sony's again", stock(c) and not c.stray, (c.chip.told, c.log))
    c = Cam(cfg=(1, 1, 0, 2), chip=FastChip()).on()
    c.wait(300)
    c.movie = 1
    c.wait(1200)
    ok("with Show angles the rate on the screen is the fast one", c.line().endswith("667/S"), c.line())
    c.chip.deaf = True                                     # the exchange stops before the end
    c.movie = 0
    c.clips.append(("C0012.MP4", 105))
    c.wait(4000)
    ok("the chip cannot be told: it stays owed, page 21 is not sent", "ml_fast_off 00000001" in " ".join(c.log) and not c.stray and {x[0] for x in c.chip.told} == {4, 5} and c.chip.h.mem[0x13283] == 0x3E, c.log)
    c.chip.deaf = False
    c.wait(3500)
    ok("   as soon as it can be told, it is", stock(c) and not c.stray, (c.chip.told, c.log))
    c = Cam(cfg=(1, 0, 0, 2), chip=Chip()).on()
    c.u.mem_write(DEV + 0xA000 + 0x1F57 + 0x83, b"\x3e")
    c.wait(300)
    c.movie = 1
    c.wait(900)
    ok("the screen says so", "REFUSED" in c.line(), c.line())
    print("     log:", [x for x in c.log if "refused" in x])
    c = Cam(cfg=(1, 0, 0, 1), chip=FastChip()).on()
    c.wait(300)
    c.movie = 1
    c.wait(900)
    was = c.chip.h.mem[0x13283]
    c.off()
    c.wait(200)
    c.chip.go(c, c.us - c.us0)                             # nobody looks any more, but the camera and the chip go on
    ok("OFF while filming: Sony's values again, in the chip too", was == 0x3E and stock(c) and not c.stray, (was, c.stray))
    quiet(c, "OFF while filming")


globals()["case_" + sys.argv[1]]()
print("failed:", bad)
sys.exit(bool(bad))
