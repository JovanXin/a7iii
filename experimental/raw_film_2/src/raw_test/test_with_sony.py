#!/usr/bin/env python3
"""RawTest.mod together with Sony's own camera core code (firmware 4.04, run in Unicorn on saved memory of the virtual camera).

The mod runs in the simulated camera of test_raw_test_unicorn.py, but every picture is taken by Sony's real code: the preparation of a
frame (0x639345d8) reads the request record exactly as the mod has written it, the 4K movie frame function (0x639475f8) sets up the
hardware, "RAW finished" (0x6393c4a8) and the end of the frame (0x639354fc) write the lock. The register writes give the memory range
the hardware would fill; it must lie inside the bytes the mod saves, for both picture halves, every kind and every 4K mode.
python test_with_sony.py [mode hex ...]     needs FW_LIB and t/raw4k (saved memory t/fixes/core_base.npy)
"""
import os, sys

modes = [int(a, 16) for a in sys.argv[1:]] or [0x1F, 0x13, 0x4C]
sys.argv = sys.argv[:1]
from test_raw_test_unicorn import *
LAB = HERE.parents[2]
sys.path.insert(0, str(LAB / "t/raw4k"))
os.chdir(LAB)
import raw4k_sim as K

VA = 0x60000000


class WithSony(Cam):
    def frame(self):
        self.frames += 1
        if self.path != 8 or self.r8(self.lock + 0xA) or not self.r8(REQ + 0x1A): return
        assert self.reserved and not self.shot and not self.writing
        def record(s):
            for o in range(0x100): s.w8(VA + REQ + o, self.r8(REQ + o))
            for o in range(0x28): s.w8(VA + self.lock + o, self.r8(self.lock + o))
        s, steps = K.go(mode=self.mode, tweak=record)
        assert all(r["ok"] for r in steps) and [r["r0"] for r in steps] == [0, 5] and s.ret_code and not any(s.ret_code) and not s.prints, (steps, s.ret_code, s.prints)
        assert s.r8(VA + self.lock + 0xA) == 1, "Sony's code did not take the request"
        kind = self.r8(REQ + 0x60)
        a, b, na, nb = (K.regs(s, x[1]) for x in K.CH)
        assert a.get(0) and b.get(0) and not na.get(0) and not nb.get(0), "both halves must write RAW, and the normal picture pauses"
        self.range = [(r[0x20], r[0x20] + (r[0x24] + r[0x28]) * r[0x2C] + r[0x24]) for r in (a, b)]
        self.w8(self.lock + 0xA, 1)
        self.shot, self.s, self.kind = (self.now + self.period * 1.5,), s, kind
        self.shots.append((kind, self.mode, self.path))

    def finish(self):
        self.shot, s = None, self.s
        s.call(0x6393C4A8, K.CTX); s.call(0x639354FC, K.CTX)
        assert s.r8(VA + self.lock + 0xA) == 2
        for o in range(0x28): self.w8(self.lock + o, s.r8(VA + self.lock + o))
        _, no, pa, n = self.reserved
        lo, hi = min(x[0] for x in self.range), max(x[1] for x in self.range)
        assert pa <= lo and hi <= pa + n, "the hardware would write outside the reserved memory"
        self.inside = ("picture", self.kind, lo - pa, hi - pa)

    def f_direct(self, r):
        n = self.name(r[0], "direct")
        if n.endswith("RAW"):
            size = r[2]
            assert self.inside[2] == 0 and self.inside[3] <= size, f"the file ({size}) is shorter than the picture ({self.inside[3]})"
            print("   mode %02x %s: picture %d bytes in memory, file %d bytes" % (self.mode, n[3:], self.inside[3], size))
        return super().f_direct(r)


bad = 0
for m in modes:
    for mem in ("ok", "24"):
        c = WithSony((0, 1), mode=m, mem=mem).on()
        ok = c.until(lambda: c.tag("rt_end"), 40000); c.go(50)
        want = ALL if mem == "ok" else ALL[:4]
        t = [l for l in c.lines("E:/RT0001TB.TXT") if l[""] == "picture"] if ok else []
        good = ok and c.tag("rt_end")[0] >> 24 == 0 and [k for k, _, _ in c.shots] == want and all(l["saved"] == "0" for l in t) and len(t) == len(want)
        c.off(); c.clean(); c.gone()
        print("mode %02x, %s MB slot: %s x %s, %d pictures: %s" % (m, {"ok": 48, "24": 24}[mem], t[0]["width"] if t else "?", t[0]["height"] if t else "?", len(t), "PASS" if good else "FAIL %s" % c.log))
        bad += not good
print("failed:", bad)
sys.exit(bool(bad))
