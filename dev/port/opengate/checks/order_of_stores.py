"""Order of the stores of one ON, one power-on repair and one OFF, their binary against the patched build."""
import os, pathlib, sys
sys.path.insert(0, os.environ["OG_SRC"]); sys.argv = ["x", "0", "0"]
import importlib.util
s = importlib.util.spec_from_file_location("same", os.environ["OG_SRC"] + "/same_as_camera_tested.py"); m = importlib.util.module_from_spec(s)
try: s.loader.exec_module(m)
except SystemExit: pass
def name(pa): return {0x03D7B22E: "window branch", 0x03A6E92A: "top site 1", 0x03A6E92C: "top site 2"}.get(pa, "sensor list" if 0x046F0000 <= pa < 0x046F2000 else "mode table")
def runs(st):
    out = []
    for pa, size, v in st:
        n = name(pa); out[-1][1] += 1 if out and out[-1][0] == n else 0
        if not out or out[-1][0] != n: out.append([n, 1])
    return ", ".join(f"{n} x{k}" for n, k in out)
def runs(st):
    out = []
    for pa, size, v in st:
        n = name(pa)
        if out and out[-1][0] == n: out[-1][1] += 1
        else: out.append([n, 1])
    return ", ".join(f"{n} x{k}" for n, k in out)
both = [m.One(m.TA), m.One(m.TB)]
def step(what, *a):
    r = [q.do(*a) for q in both]; assert r[0]["stores"] == r[1]["stores"], what
    if r[0]["stores"]: print(f"{what}: {len(r[0]['stores'])} stores, {len(r[0]['maps'])} page maps: {runs(r[0]['stores'])}")
step("", "place", (False, 1, 0)); step("ON in Playback", "press"); step("", "tick", 250); step("", "place", (False, 0, 0)); step("", "tick", 250); step("", "power"); step("", "tick", 250)
step("", "place", (False, 1, 0)); step("first drawing of Playback after power OFF/ON", "tick", 250); step("pick Centred in Playback", "opt", (1, 0)); step("pick Off", "opt", (2, 0)); step("pick Top", "opt", (0, 0)); step("OFF in Playback", "press")
