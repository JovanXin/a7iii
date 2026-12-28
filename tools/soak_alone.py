#!/usr/bin/env python3
"""Every mod alone: ON, every option, half press, full press, MENU, playback, movie button, DISP, OFF; screen before ON and after OFF.
  soak_alone.py RUN [MOD NAME ...]     results: t/soak/alone/<mod>/*.png, t/soak/alone.jsonl, t/soak/alone_<mod>.keys"""
import json, os, re, sys, time, traceback
sys.path.insert(0, "/Users/jovanxin/a7iii-lab/tools")
from soak import Cam, Crash, OUT
run, only = sys.argv[1], sys.argv[2:]
SIG = {"arri": (0x03E7D90C, 192), "sixk": (0x03957624, 4), "p422": (0x03E34209, 6), "og": (0x03E0D798, 4), "ogG": (0x0433CCAC, 4),
       "f120a": (0x03B2F67E, 20), "f120b": (0x03934EEC, 80), "fs3d_shm": (0x04860000, 16), "fs3d_a": (0x04725618, 48), "fs3d_ec": (0x047293A0, 16)}


def sig(c): return {k: c.phys(a, n).hex() for k, (a, n) in SIG.items()}


def poke(c, d, tag, res):
    """The things a user does while a mod is ON; pictures and health after each."""
    def step(n, keys, back=None, wait=0.6):
        c.keys(keys); c.wait(wait); c.pic(f"{d}/{tag}_{n}.png"); c.check(f"{tag} {n} ({keys})")
        if back: c.keys(back); c.wait(0.6); c.check(f"{tag} back from {n} ({back})")
    step("half", "s:500")
    step("full", "spc:300", wait=2.5)
    step("menu", "m", "m", 1.0)
    step("play", "p", "p", 1.5)
    for i in range(1, 6): step(f"disp{i}", "up", wait=0.8)
    step("movie", "r:200", wait=2.0)
    step("movie2", "r:200", wait=2.0)


def one(c, name):
    d = f"{OUT}/alone/{re.sub(r'[^A-Za-z0-9]+', '_', name)}"; os.makedirs(d, exist_ok=True)
    res = {"mod": name, "at": time.strftime("%H:%M:%S"), "steps": []}
    def note(k, v): res["steps"].append([k, v]); c.say(f"   {k}: {v}")
    c.load("alloff")
    s0 = sig(c); m = c.mods()[name]
    c.live(); c.keys("s:400"); c.wait(1); before = c.steady(); c.pic(f"{d}/00_before.png"); t0 = c.threads()
    r, log = c.switch(name, True); note("ON", [r["enabled"], r["invalid"], log]); c.check("ON"); c.pic(f"{d}/01_on.png")
    s1 = sig(c); note("memory changed by ON", [k for k in s0 if s0[k] != s1[k]]); note("threads", [t0, c.threads()])
    c.live(); c.wait(1); c.pic(f"{d}/02_on_live.png"); note("live picture after ON differs", c.differs(before, c.steady()))
    poke(c, d, "03", res); c.live()
    for i, it in enumerate(m["items"]):
        n = len(it["opts"]); start = m["vals"][i]
        for v in [(start + 1 + k) % n for k in range(n)]:                # ends on the starting value
            r, log = c.option(name, i, v); note(f"{it['label']} = {it['opts'][v]}", [r["vals"][i] == v, log]); c.check(f"option {i}={v}")
            c.live(); c.wait(0.8); c.pic(f"{d}/1{i}_{v}.png"); c.keys("s:300"); c.wait(0.5); c.pic(f"{d}/1{i}_{v}s.png"); c.check(f"half press with option {i}={v}")
    r, log = c.switch(name, False); note("OFF", [r["enabled"], r["invalid"], log]); c.check("OFF")
    s2 = sig(c); note("memory not restored by OFF", [k for k in s0 if s0[k] != s2[k]])
    c.live(); c.keys("s:400"); c.wait(1.5); c.pic(f"{d}/99_after.png"); note("screen before ON / after OFF differs", c.differs(before, c.steady())); note("threads after", c.threads())
    res["ok"] = True; return res


c = Cam(run, "alone")
if "alloff" not in c.hmp("info snapshots"):
    c.load("loaded")
    for n, r in c.mods().items():
        if r["enabled"]: c.switch(n, False)
    c.live(); c.keys("s:400"); c.wait(1); print(c.save("alloff")); c.pic(f"{OUT}/alloff.png")
c.load("alloff"); names = only or list(c.mods())
for n in names:
    c.say(f"===== {n} {time.strftime('%H:%M:%S')}")
    try: res = one(c, n)
    except (Crash, RuntimeError, SystemExit) as e:
        res = {"mod": n, "at": time.strftime("%H:%M:%S"), "ok": False, "error": str(e)[:600]}; c.say("FAILED:", e)
        try: c.pic(f"{OUT}/alone_fail_{re.sub(r'[^A-Za-z0-9]+', '_', n)}.png")
        except BaseException: pass
    open(f"{OUT}/alone.jsonl", "a").write(json.dumps(res) + "\n")
print("done", time.strftime("%H:%M:%S"))
