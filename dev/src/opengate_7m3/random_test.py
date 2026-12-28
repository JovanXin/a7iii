#!/usr/bin/env python3
"""Open Gate used by a random person: presses in MODS, dial, Playback, recording, power switch, options, order of the list, a value that
is not ours. After every step the line in MODS must be true: OFF = every byte is stock and nothing of the mod is left, ON = it is in, ERR = the
words fit what happens next. A refused OFF is finished by the mod itself only in Playback, and only when the photo views are back or a second
after the entry; Sony is asked for a full repaint only while it waits there. At the end one Playback, or presses, must bring everything back to stock.
  random_test.py FIRST_SEED RUNS      Environment: OG_UPSTREAM_BIONZ, AVCAM, FW_LIB as in the test; OG_SRC = another build's folder"""
import collections, importlib.util, os, pathlib, random, sys
S = os.environ.setdefault("OG_SRC", str(pathlib.Path(__file__).resolve().parent)); sys.path[:0] = [S, str(pathlib.Path(__file__).resolve().parents[1] / "mod_common")]; sys.argv, args = ["x"], sys.argv[1:] or ["0", "100"]
sp = importlib.util.spec_from_file_location("t", S + "/test_opengate_7m3_unicorn.py"); t = importlib.util.module_from_spec(sp); sys.modules["t"] = t; sp.loader.exec_module(t)
T = t.TestRefusedOff(); STOCK = T.STOCK; NAME, WAIT, PULL = T.NAME, T.WAIT, T.PULL
seen = collections.Counter()
def one(seed):
    r = random.Random(seed); vm = t.Cam(t.up.stock_image()); core = vm.loader(); hist = []
    for h in vm.m["hooks"]:
        vm.mu.mem_map(h["target"] & ~0xFFF, 0x1000); vm.mu.mem_write(h["target"], h["orig"]); core.hook(h["target"], h["orig"], h["tmpl"])
    applied = None; foreign = None; busy_ref = 0
    def check(ev):
        st, nm = core.state(), core.name(); img = bytes(vm.img); hub = vm.hub(); slot = hub[1][t.HUB_SLOT] if len(hub) > 1 and len(hub[1]) > t.HUB_SLOT else 0; hk = T.hooks_in(vm); nh = core.byte(0x90)
        why = None
        if st == "OFF":
            if img != STOCK: why = "OFF but bytes are in"
            elif slot: why = "OFF but the tick is in"
            elif hk or nh != 2: why = f"OFF, hooks {hk}, list {nh}"
            elif nm != NAME: why = "OFF, name " + nm
        elif st == "ON":
            if hk != 2 or nh != 2: why = f"ON, hooks {hk}, list {nh}"
            elif nm != NAME: why = "ON, name " + nm
            elif img == STOCK: why = "ON but nothing is in"
        elif st == "ERR":
            if nm == WAIT and not slot: why = "waits, but no tick"
            elif nm == PULL and slot: why = "pull the battery, but a tick"
            elif nm == NAME and img != STOCK and nh == 2: why = "ERR of a refused ON, but bytes are in"
            elif nm in (WAIT, PULL) and (nh != 4 or hk): why = f"ERR, hooks {hk}, list {nh}"
        else: why = "state " + st
        seen[(st, nm)] += 1
        if why: raise AssertionError(f"seed {seed}: {why}\n" + "\n".join(hist[-12:]))
    n = r.randint(10, 45)
    for k in range(n):
        ev = r.choices(["press", "tick", "pb", "stills", "rec", "move", "power", "cfg", "foreign", "wipe"], [9, 9, 6, 7, 2, 2, 2, 3, 1, 1])[0]
        vm.log = b""; was = bytes(vm.img); waits = core.name() == WAIT
        if ev == "press":
            if not core.byte(0x8D) and r.random() < .5: vm.mu.mem_write(vm.bss_va, bytes(256))      # the loader reads the file again
            core.press()
        elif ev == "tick": vm.tick(r.choice([20, 250, 250, 3000]))
        elif ev == "pb": vm.pb ^= 1; vm.stills = vm.stills or (vm.pb == 1 and r.random() < .7); vm.tick() if r.random() < .7 else None
        elif ev == "stills": vm.stills = not vm.stills
        elif ev == "rec": vm.rec ^= 1
        elif ev == "move": c = r.randint(1, 16); core.move(r.randrange(c), c)
        elif ev == "power":
            if core.state() != "OFF": t.power_cycle(vm.img) if bytes(vm.img) != STOCK else None
        elif ev == "cfg":
            if core.byte(0x8D): vm.mu.mem_write(vm.bss_va + 4, bytes([r.randrange(3)])); core.call_mod(vm.m["cfg"], 2)
        elif ev == "foreign":
            u = t.REGLIST[0]
            if foreign is None and bytes(vm.img) != STOCK: foreign = u; t.put(vm.img, u, u["target"] ^ 0x100)
        elif ev == "wipe" and foreign: t.put(vm.img, foreign, foreign["target"]); foreign = None
        hist.append(f"{k} {ev} pb={vm.pb} stills={int(vm.stills)} rec={vm.rec}: {core.state()} {core.name()!r} " + vm.log.decode().replace("\n", " / ")[-260:])
        if waits and ev in ("tick", "pb") and bytes(vm.img) != was:
            since = (int.from_bytes(vm.mu.mem_read(vm.bss_va + 204, 4), "little") - int.from_bytes(vm.mu.mem_read(vm.bss_va + 228, 4), "little")) & 0xFFFFFFFF
            if not (vm.pb and not vm.rec and (vm.stills or 1000 <= since < 1 << 31)): raise AssertionError(f"seed {seed}: taken out too early\n" + "\n".join(hist[-8:]))
        if vm.todo() and not (waits and core.name() == WAIT and ev in ("tick", "pb")): raise AssertionError(f"seed {seed}: asks for a repaint for nothing\n" + "\n".join(hist[-8:]))
        vm.mu.mem_write(t.TODO, b"\0")
        if bytes(vm.img) == STOCK: foreign = None
        if foreign is None or core.state() != "ON": check(ev)
    if foreign: t.put(vm.img, foreign, foreign["target"])
    if core.name() == WAIT and r.random() < .7:
        vm.pb, vm.rec, vm.stills = 0, 0, False; vm.tick(); vm.pb = 1; late = r.randint(0, 1800); entry = look = None; ways = []; was_back = False
        while core.name() == WAIT and len(ways) < 200:              # Sony's loop: passes at any distance, drawn only if something asks for it
            vm.pass_(r.choice([7, 16, 40, 150, 400, 1300]), entry is None); entry = vm.now_ms if entry is None else entry; at = vm.now_ms - entry
            vm.stills = at >= late; ways.append(at); looks = look is None or vm.now_ms - look >= 200
            if looks: look = vm.now_ms
            if core.state() == "OFF" and not (looks and (at >= 1000 or was_back)): raise AssertionError(f"seed {seed}: finished {at} ms after the entry, photo views back at {late}\n" + "\n".join(hist[-8:]))
            if core.state() != "OFF" and looks and at >= 1000: raise AssertionError(f"seed {seed}: not finished {at} ms after the entry, passes {ways[-8:]}\n" + "\n".join(hist[-8:]))
            was_back = vm.stills
        hist.append(f"end Playback: {core.state()} {core.name()!r}"); check("end")
    vm.pb, vm.rec, vm.stills = 1, 0, True
    for k in range(4):
        if core.state() == "OFF": break
        vm.log = b""; core.press(); hist.append(f"end press: {core.state()} {core.name()!r} " + vm.log.decode().replace("\n", " / ")[-260:])
    if core.state() != "OFF" or bytes(vm.img) != STOCK: raise AssertionError(f"seed {seed}: does not end OFF and stock\n" + "\n".join(hist[-8:]))
    check("end")
bad = 0
for s in range(int(args[0]), int(args[0]) + int(args[1])):
    try: one(s)
    except Exception as e:
        bad += 1
        if bad < 4: print(type(e).__name__, str(e)[:3500])
print(f"seeds {args[0]}+{args[1]}: {bad} bad;", dict(seen))
sys.exit(bool(bad))
