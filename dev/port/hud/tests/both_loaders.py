"""ON / OFF / ON of the patched HUD through a REAL core.bin (CORE_BIN), then the red frame. Simulation only."""
import os, sys, hashlib, pathlib
sys.path.insert(0, "/Users/jovanxin/a7iii-lab/dev/port/hud/src/cinema_hud"); sys.argv = ["x"]
import test_cinema_hud_unicorn as T
print("core.bin", hashlib.sha256(pathlib.Path(os.environ["CORE_BIN"]).read_bytes()).hexdigest()[:16], "HUD", hashlib.sha256(T.MOD.read_bytes()).hexdigest()[:16])
c = T.Cam(cfg=[2, 0, 1, 0], in_scene=0); core = c.loader()
s = [core.state(), core.press()]
for _ in range(20): c.render()
c.rec = 1; on = bool([c.render() for _ in range(20)][-1]); c.rec = 0
left = [bool(c.render()) for _ in range(45)]
s += [core.press(), core.press(), core.press()]
print("  switch:", s, "| red while recording:", on, "| gone after", left.index(False) if False in left else "NEVER", "renders, stays gone:", not any(left[left.index(False):]) if False in left else False, "| full repaints:", c.full)
