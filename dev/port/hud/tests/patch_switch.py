"""The patched HUD with its repaint allowed (flag 1) and switched off from outside (flag 0 = the author's behaviour). Simulation only.
CORE_BIN, AVCAM, FW_LIB as for test_cinema_hud_unicorn.py."""
import sys, struct; sys.argv = ['x']; sys.path.insert(0, "/Users/jovanxin/a7iii-lab/dev/port/hud/src/cinema_hud")
import test_cinema_hud_unicorn as T
def state(**k):
    c = T.Cam(cfg=[2, 0, 1, 0], in_scene=0, **k); c.call("hud_life", 1); a = T.MOD_BASE + c.code_size & ~3
    b = bytes(c.uc.mem_read(a, c.bss_size)); i = b.index(struct.pack('<I', 0x48554433)); return c, a + i, b[i:]
c, a, x = state(); _, _, y = state(paint_fp=False)
d = [o for o in range(0, len(x) - 3, 4) if x[o:o + 4] != y[o:o + 4]]; print("words that differ with the patch's check refused:", d, [x[o:o + 4].hex() for o in d], "| word before (redraw_ok):", x[d[0] - 4:d[0]].hex())
def run(flag):
    c, a, _ = state(); c.uc.mem_write(a + d[0], struct.pack('<I', flag)); c.rec = 1; [c.render() for _ in range(20)]; c.rec = 0
    r = [bool(c.render()) for _ in range(45)]; return "red stays" if all(r) else "red gone", "full repaints %d" % c.full
print("flag 1:", run(1), "| flag 0:", run(0))
