#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""The camera part of lab_kit.h in the simulated camera, by way of ExpoProbe.mod (probe.c): reading Sony's model, compensation,
AE lock, the shutter speed dial, photos, the switch of the live histogram.
  test_kit_camera_unicorn.py [NAME ... | 1 | 2 | 3]"""
import pathlib
import sys

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parent / "cinema_common"))
from kit_sim_expo import *  # noqa: E402,F403
from kit_sim import tested  # noqa: E402
from kit_tests import *  # noqa: E402,F403

MOD = ME / "build_probe/ExpoProbe.mod"
KEY = [(C1A, C1B), C2, C3, TRASH]


def boot(**k): return camera(MOD, start=1500, **k)
def held(c, i, after=2500): return c.press(KEY[i], 800, after)
def short(c, i, after=2500): return c.press(KEY[i], 90, after)


def noted(c, tag):
    return [int(x.split()[-1], 0) if x.split()[-1].startswith("0x") else int(x.split()[-1], 16) for x in c.log("expo_probe") if tag in x.split()]


def reading():
    c = boot(mode=MODE_M, iso=0x64, tv="1/125")
    short(c, 0, 9000)
    print("     ", c.log("expo_probe")[:12])
    assert noted(c, "ep_time")[-1] == (1 << 16 | 125) and noted(c, "ep_iso")[-1] == 0x64 and noted(c, "ep_mode")[-1] >> 24 == 4
    ids = dict(zip(noted(c, "ep_id"), noted(c, "ep_is")))
    assert ids[0x67 << 16 | 0x2DE] == 0 and ids[0x35 << 16 | 0x1B9] == 125 and len(ids) == 9, ids
    assert not c.odd and not c.unknown, (c.odd, c.unknown)
    assert not c.objs and not c.pars and not c.of_list.keys() - c.of_list.keys()


def compensation():
    c = boot(mode=MODE_A)
    held(c, 1)
    assert c.bias == 1 and c.calls == [("bias", 1)], (c.bias, c.calls, c.log("expo_probe"))
    held(c, 1)
    short(c, 1), short(c, 1), short(c, 1)
    assert c.bias == -1 and noted(c, "ep_bias")[-1] == 0xFFFFFFFF, (c.bias, noted(c, "ep_bias"))
    print("      answers after ms:", [x for x in noted(c, "ep_after_ms")])
    assert not c.odd and not c.unknown, (c.odd, c.unknown)


def ae_lock():
    c = boot(mode=MODE_P)
    held(c, 0)
    assert c.ael == 0 and c.calls == [("ael", 0)], (c.ael, c.calls)
    held(c, 0)
    assert c.ael == 1 and c.calls[-1] == ("ael", 1)
    assert not c.odd and not c.unknown, (c.odd, c.unknown)


def dial():
    c = boot(mode=MODE_M, iso=0x64, tv="1/60")
    short(c, 2)
    assert c.speed() == (1, 50), c.speed()
    held(c, 2), held(c, 2)
    assert c.speed() == (1, 80) and noted(c, "ep_click_rc") == [0, 0, 0], (c.speed(), noted(c, "ep_click_rc"))
    c.busy = c.now + 5000
    held(c, 2)
    assert noted(c, "ep_click_rc")[-1] == 0xA000 and c.speed() == (1, 80)
    print("      running numbers:", [hex(r) for r in c.relays])
    assert c.relays[0] > 0x10000000, "the running numbers begin where Sony's own do"
    assert not c.odd and not c.unknown and not c.objs and not c.pars, (c.odd, c.unknown)


def one_photo():
    c = boot(mode=MODE_M, iso=0x64, tv=".5")
    c.press(KEY[3], 90, 3000)
    assert len(c.photos) == 1 and noted(c, "ep_photo") == [1], (c.photos, noted(c, "ep_photo"))
    print("      began, over (ms):", noted(c, "ep_began_ms"), noted(c, "ep_took_ms"))
    c.no_photo = True
    c.press(KEY[3], 90, 4000)
    assert noted(c, "ep_photo")[-1] == 0xFFFFFFFF
    c.no_photo = False
    c.write = 30000
    c.press(KEY[3], 90, 24000)
    assert noted(c, "ep_photo")[-1] == 0xFFFFFFFE and len(c.photos) == 2, noted(c, "ep_photo")
    quiet(c, events=(0x150701A0, REMOTE))


def histogram_switch():
    c = boot()
    held(c, 3)
    assert c.histo and c.his_sent == [True] and noted(c, "ep_histo_on") == [0]
    held(c, 3)
    assert not c.histo and c.his_sent == [True, False]
    held(c, 3)
    c.before_on = set()
    c.pick(c.mod, "Mod Status")
    assert c.state(c.mod) == "OFF" and not c.histo and c.his_sent[-1] is False
    assert not c.odd and not c.unknown and not c.objs and not c.pars, (c.odd, c.unknown)


TESTS = [reading, compensation, ae_lock, dial, one_photo, histogram_switch]
if __name__ == "__main__":
    tested(TESTS, sys.argv[1:])
