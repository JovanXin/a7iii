#!/usr/bin/env python3
"""Does this build do to the camera exactly what the build that ran on a real A7 III did (their a10, sha 3ad4f7f1..., byte for byte the file in
experimental/final_update_v2)? Two simulated cameras side by side, both with the real loader, used by the same random person. After every step
the two must agree on: every store into camera memory (address, size, value, order), every page mapped and how, the whole memory, the hooks, the
tick, the log (without the build name and line ends), and what the MODS page says.
Then the two places where this build is meant to differ:
  a refused ON   both write nothing and end OFF after one more press; a10 says ON in between, this one ERR
  a refused OFF  both write nothing; a10 says OFF, this one ERR. The next press in Playback must write, store by store, what a10 writes for an OFF.
                 After a power switch OFF/ON before or after it a10 can no longer be taken out at all (its ON is refused as mixed); this one still can.
  same_as_camera_tested.py FIRST_SEED RUNS    Environment: as for the test; A10 = folder with their OpenGate7M3.mod and symbols.json"""
import collections, hashlib, importlib.util, json, os, pathlib, random, re, sys
from unicorn import UC_HOOK_MEM_WRITE
H = pathlib.Path(__file__).resolve().parent; args = sys.argv[1:] or ["0", "60"]; sys.argv = ["x"]
os.environ.setdefault("OG_SRC", str(H)); sys.path[:0] = [str(H), str(H.parent / "mod_common")]
A10 = pathlib.Path(os.environ.get("A10", H.parents[1] / "camera_tested_a10"))
assert hashlib.sha256((A10 / "OpenGate7M3.mod").read_bytes()).hexdigest().startswith("3ad4f7f128dc65e6"), "not the camera-tested file"
def load(tag, folder):
    s = importlib.util.spec_from_file_location("t_" + tag, H / "test_opengate_7m3_unicorn.py"); m = importlib.util.module_from_spec(s)
    sys.modules["t_" + tag] = m; s.loader.exec_module(m); m.MOD = folder / "OpenGate7M3.mod"; m.SYMS = json.loads((folder / "symbols.json").read_text()); return m
TA, TB = load("a10", A10), load("new", H / "build"); STOCK = bytes(TA.up.stock_image()); WAIT = TB.TestRefusedOff.WAIT
class Live(dict):
    """the camera pages mapped now; remembers every one"""
    def __init__(self): super().__init__(); self.maps = []
    def __setitem__(self, va, v): self.maps.append(v); super().__setitem__(va, v)
class One:
    def __init__(self, t):
        self.t = t; vm = self.vm = t.Cam(t.up.stock_image()); core = self.core = vm.loader(); vm.live = Live(); self.st = []; self.opt = (0, 0)
        for h in vm.m["hooks"]: vm.mu.mem_map(h["target"] & ~0xFFF, 0x1000); vm.mu.mem_write(h["target"], h["orig"]); core.hook(h["target"], h["orig"], h["tmpl"])
        vm.mu.hook_add(UC_HOOK_MEM_WRITE, self.store, begin=t.up.MAPS, end=0xCFFFFFFF)
    def store(self, mu, acc, addr, size, value, ud):
        at = self.vm.live.get(addr & ~0xFFF)
        if at: self.st.append((at[0] + (addr & 0xFFF), size, value & ((1 << 8 * size) - 1)))
    def do(self, ev, x=None):
        vm = self.vm; self.st = []; vm.live.maps = []; vm.log = b""; n = (vm.isrec_calls, vm.ispb_calls)
        if ev == "press":
            if not self.core.byte(0x8D): vm.mu.mem_write(vm.bss_va, bytes(4) + bytes(self.opt) + bytes(250))     # the loader reads the file again
            self.core.press()
        elif ev == "tick": vm.tick(x)
        elif ev == "opt":
            self.opt = x; vm.mu.mem_write(vm.bss_va + 4, bytes(x))
            if self.core.byte(0x8D): self.core.call_mod(vm.m["cfg"], 2)
        elif ev == "power" and bytes(vm.img) != STOCK: self.t.power_cycle(vm.img)
        elif ev == "place": vm.stills, vm.pb, vm.rec = x
        hub = vm.hub(); slot = bool(hub[1] and hub[1][TB.HUB_SLOT])
        log = re.sub(r"a7mods-a\d+L?", "BUILD", vm.log.decode()).replace("\n", "")
        return {"stores": self.st, "maps": vm.live.maps, "memory": hashlib.sha256(vm.img).hexdigest(), "tick": slot, "log": log, "page": self.core.state(),
                "hooks": sum(bytes(vm.mu.mem_read(h["target"], h["size"])) == h["tmpl"] for h in vm.m["hooks"]), "asked": (vm.isrec_calls - n[0], vm.ispb_calls - n[1])}
seen = collections.Counter()
PHOTO, MOVIE, REC = (True, 0, 0), (False, 0, 0), (False, 0, 1)
def one(seed):
    r = random.Random(seed); a, b = One(TA), One(TB); hist = []; place = PHOTO; on = False
    def both(ev, x=None, differ=()):
        ra, rb = a.do(ev, x), b.do(ev, x); hist.append(f"{ev} {x} place={place}: a10 {ra['page']} {len(ra['stores'])} stores, new {rb['page']} {len(rb['stores'])} | {rb['log'][-150:]}")
        for k in ra:
            if k not in differ and ra[k] != rb[k]:
                i = next((i for i, (p, q) in enumerate(zip(ra[k], rb[k])) if p != q), "end") if isinstance(ra[k], (list, str)) else ""
                raise AssertionError(f"seed {seed}: {k} differ at {i}\n a10 {str(ra[k])[-400:]}\n new {str(rb[k])[-400:]}\n" + "\n".join(hist[-8:]))
        seen[ev + (" stores" if ra["stores"] else "")] += 1; return ra, rb
    def go(p):
        nonlocal place; place = p; both("place", p)
    for _ in range(r.randint(12, 40)):
        ev = r.choices(["press", "tick", "playback", "photo", "movie", "rec", "power", "opt"], [8, 7, 6, 3, 5, 2, 3, 5])[0]
        ok = place[2] == 0 and (place[0] or place[1])
        if ev == "press" and ok: both("press"); on = not on; assert a.core.state() == ("ON" if on else "OFF"), hist[-3:]
        elif ev == "press" and not on:                                   # refused ON: nothing is written, one more press, both OFF
            ra, rb = both("press", None, ("page", "log")); assert (ra["page"], rb["page"], ra["stores"], rb["stores"]) == ("ON", "ERR", [], []), hist[-1]
            assert rb["log"].replace(" shown=ERR", "") == ra["log"], (ra["log"], rb["log"]); seen["refused ON"] += 1
            both("press")
        elif ev == "press":                                              # refused OFF, then Playback
            ra, rb = both("press", None, ("page", "log", "tick", "asked")); assert (ra["page"], rb["page"], ra["stores"], rb["stores"]) == ("OFF", "ERR", [], []) and b.core.name() == WAIT, hist[-1]
            if r.random() < .4: a.do("power"); b.do("power")
            img = bytes(a.vm.img); assert img == bytes(b.vm.img)         # half = a power switch before or after it, no Playback since: 7 sensor words are Sony's again
            half = any(int.from_bytes(img[u["pa"] - TA.PA0:u["pa"] - TA.PA0 + u["width"]], "little") == u["stock"] for u in TA.REGLIST)
            for q in (a, b):
                for _i in range(3): assert not q.do("tick", 250)["stores"]
                q.do("place", (r.random() < .5, 1, 0)); assert not q.do("tick", 250)["stores"]
            x = b.do("press"); on_ = a.do("press"); y = a.do("press")        # new: OFF; a10: ON, then OFF, pressed in Playback
            assert (x["page"], b.core.name()) == ("OFF", TB.TestRefusedOff.NAME) and bytes(b.vm.img) == STOCK, f"seed {seed}: the new build is not out"
            if half:                                                     # a10 cannot take a half reset mode out again: its ON is refused, its OFF holds nothing
                assert "st=refused_mixed" in on_["log"] and (on_["page"], y["page"], on_["stores"], y["stores"]) == ("ON", "OFF", [], []) and bytes(a.vm.img) != STOCK, f"seed {seed}: {on_} {y}"
                seen["refused OFF + power switch: a10 stays in until the battery is pulled, the new build is out"] += 1; return
            assert y["page"] == "OFF" and bytes(a.vm.img) == STOCK, f"seed {seed}: a10 is not out"
            if on_["stores"]:                                            # its ON first wrote a layout picked in movie mode: then the two OFFs start from different layouts
                lay = {0x03D7B22E, 0x03A6E92A, 0x03A6E92C}; f = lambda q: [w for w in q if w[0] not in lay]
                assert {w[0] for w in on_["stores"]} <= lay and f(x["stores"]) == f(y["stores"]) and len(f(x["stores"])) == 209, f"seed {seed}: the later OFF writes something else"
                seen["refused OFF with a waiting pick: the same 209 values"] += 1; on = False; place = None; go((True, 1, 0)); continue
            assert x["stores"] == y["stores"] and x["stores"], f"seed {seed}: the later OFF writes something else"
            seen["refused OFF, then the same stores as a10's OFF"] += 1; on = False; place = None; go((True, 1, 0)); a.vm.now_ms = b.vm.now_ms
        elif ev == "tick": both("tick", r.choice([20, 150, 210, 250, 1000]))
        elif ev == "playback": go((r.random() < .8, 1, 0)); both("tick", 250)
        elif ev == "photo": go(PHOTO); both("tick", 250)
        elif ev == "movie": go(MOVIE); both("tick", 250)
        elif ev == "rec" and place == MOVIE: go(REC)
        elif ev == "power": go(r.choice([PHOTO, MOVIE])); both("power"); both("tick", 250)
        elif ev == "opt": both("opt", (r.randrange(3), r.randrange(2)))
bad = 0
for s in range(int(args[0]), int(args[0]) + int(args[1])):
    try: one(s)
    except Exception as e:
        bad += 1
        if bad < 3: print(type(e).__name__, str(e)[:2600])
print(f"seeds {args[0]}+{args[1]}: {bad} bad;", dict(seen)); sys.exit(bool(bad))
