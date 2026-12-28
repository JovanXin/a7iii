"""Their real a10 after a refused OFF: what do 'ON, then OFF' in Playback do? With and without a power switch OFF/ON before, with and without the loader clearing the mod's memory."""
import importlib.util, os, re, sys
sys.path.insert(0, os.environ["OG_SRC"]); sys.argv = ["x", "0", "0"]
s = importlib.util.spec_from_file_location("same", os.environ["OG_SRC"] + "/same_as_camera_tested.py"); m = importlib.util.module_from_spec(s)
try: s.loader.exec_module(m)
except SystemExit: pass
def left(q):
    img = bytes(q.vm.img); un = q.t.up.units_of("R726", q.t.NTSC); g = lambda u: int.from_bytes(img[u["pa"] - q.t.PA0:u["pa"] - q.t.PA0 + u["width"]], "little")
    return f"{sum(g(u) == u['target'] for u in un)} of 209 still in, layout {'in' if img != m.STOCK and any(g(u) == u['stock'] for u in un) or img != m.STOCK else 'stock'}, memory {'STOCK' if img == m.STOCK else 'NOT stock'}"
for wipe in (True, False):
    for power in (False, True):
        q = m.One(m.TA); q.do("place", (False, 1, 0)); q.do("press"); q.do("tick", 250); q.do("place", (False, 0, 0)); q.do("tick", 250)
        r = q.do("press"); out = [f"OFF in movie mode: page {r['page']}"]
        if power: q.do("power")
        q.do("place", (False, 1, 0)); q.do("tick", 250)
        for k in range(4):
            if not wipe and not q.core.byte(0x8D): keep = bytes(q.vm.mu.mem_read(q.vm.bss_va, 256)); w = q.vm.mu.mem_write; q.core.press.__self__; q.vm.log = b""; q.st = []; q.core.press(); r = {"page": q.core.state(), "stores": q.st, "log": q.vm.log.decode().replace("\n", "")}
            else: r = q.do("press")
            st = re.findall(r"st=[a-z_0-9]+|units restored=[0-9]+ stock=[0-9]+ skipped=[0-9]+", r["log"]); out.append(f"press {k+1}: page {r['page']}, {len(r['stores'])} stores, {' '.join(st)}")
        print(f"--- loader clears the mod's memory at ON: {wipe}; power switch OFF/ON in between: {power}"); print("   " + "\n   ".join(out)); print("   end:", left(q))
