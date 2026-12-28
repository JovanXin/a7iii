#!/usr/bin/env python3
"""Unicorn tests for what v3.0 adds to FalseColor.mod: S-Log3 stops, skin only, clip only, the night screen, ERR in the MODS
page. Same simulated camera as the author's test_false_color_unicorn.py (its Cam class is used as it is), plus:
  - the shipped loader's own code (mod_common/core_sim.py) for what the MODS page says;
  - the author's v2.12 mod (reference_v212.mod, the file in his published pack), run side by side with this one.
What the expected tables are is worked out here from Sony's S-Log3 formula and the README's colours, not read from the C code.

Usage: AVCAM=.../av-cam.bin CORE_BIN=.../core.bin python test_false_color_v3.py
"""
import hashlib
import importlib.util
import itertools
import math
import pathlib
import random
import re
import struct
import sys
import unittest

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R7

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "mod_common")]
import test_false_color_unicorn as T  # noqa: E402
from core_sim import CoreSim  # noqa: E402

REF_MOD, REF_SHA = HERE / "reference_v212.mod", "00bf3ad32ca0aa9f"
REF_SYMS = {"symbols": {"fc_tick_cb": 0x1, "fc_cfg": 0xa15, "fc_tile_get": 0xd31, "fc_tile_set": 0xd5d, "fc_life": 0xecd,
                        "__smod_bss": 0x32dc}, "bss": 1280}
NAMES = ["Rec709", "S-Log3", "Atomos", "Skin", "stops", "skin only", "clip only", "night red 1", "night red 2", "night red 3",
         "night normal 1", "night normal 2", "night normal 3"]
STOPS, SKIN, CLIP, NIGHT = 4, 5, 6, 7
VIEWS, KEEP = range(13), (6, 10, 11, 12)          # KEEP: the picture keeps its colour
# view -> option bytes (Palette row, S-Log3 shows, Night color, Night brightness)
OPT = [(1, 0, 0, 0), (2, 0, 0, 0), (3, 0, 0, 0), (4, 0, 0, 0), (2, 1, 0, 0), (2, 2, 0, 0), (2, 3, 0, 0)] + \
      [(5, 0, c, d) for c in (0, 1) for d in (0, 1, 2)]

# ---- the spec ----
VIOLET, NAVY, BLUE, LIGHT_BLUE, TEAL = (755, 0, 827), (0, 25, 366), (83, 444, 1023), (386, 690, 924), (134, 531, 451)
PINK, PALE, YELLOW, ORANGE, BROWN, RED = (1023, 411, 850), (1023, 930, 640), (1000, 720, 0), (1023, 470, 0), (382, 176, 43), (1023, 0, 0)
DARK_SKIN, LIGHT_SKIN = (1023, 496, 0), (1023, 395, 727)
BAND = {-6: VIOLET, -5: VIOLET, -4: NAVY, -3: BLUE, -2: LIGHT_BLUE, -1: TEAL, 0: None, 1: PINK, 2: PALE, 3: YELLOW, 4: ORANGE,
        5: BROWN, 6: RED}                         # None = Sony's own grey
SHARE = (256, 136, 73, 136, 73, 39)               # night: brightness code left, of 256


def slog3_code(x):
    """Sony, "Technical Summary for S-Gamut3.Cine/S-Log3 and S-Gamut3/S-Log3": reflection x (0.18 = grey) -> 10-bit code."""
    if x >= 0.01125:
        return 420 + math.log10((x + 0.01) / (0.18 + 0.01)) * 261.5
    return x * (171.2102946929 - 95) / 0.01125 + 95


def ire(code):
    return (code - 64) / 876 * 100


def stop_ire(s):
    return ire(slog3_code(0.18 * 2.0 ** s))


def knot_stop(k):
    """Stops from middle grey at table knot k (k x 6.25 %)."""
    lo, hi = -20.0, 12.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if stop_ire(mid) < 6.25 * k else (lo, mid)
    return lo


def band_of(k):
    """The stop a knot stands for: the nearest one, 2.5 counts as 2, everything under -4.5 is the noise floor."""
    s = knot_stop(k)
    return max(-6, min(6, math.ceil(s - 0.505)))


def cal(c, x):
    j = min(x >> 6, 31)
    a, b = T.stock_rgb(0, c, j), T.stock_rgb(0, c, j + 1)
    return a + (((b - a) * (x - 64 * j)) >> 6)


def code_of(c, v):
    j = max((i for i in range(33) if T.stock_rgb(0, c, i) <= v), default=0)
    a = T.stock_rgb(0, c, j)
    if j == 32 or v <= a:
        return 64 * j
    return 64 * j + (v - a) * 64 // (T.stock_rgb(0, c, j + 1) - a)


def view_rgb(v, m, c, k):
    o = T.stock_rgb(m, c, k)
    if v < STOPS:
        return T.expected_rgb(v, m, c, k)
    if v == STOPS:
        col = BAND[band_of(k)] if 1 <= k <= 15 else RED if k == 16 else None
        return col[c] if col else o
    if v == SKIN:
        return DARK_SKIN[c] if k in (5, 6) else LIGHT_SKIN[c] if k in (7, 8) else o
    if v == CLIP:
        return {1: 1023, 15: 0, 16: 0}.get(k, o) if c == 1 else o
    n = v - NIGHT
    if n < 3 and c:
        return 0
    return min(0x7ff, cal(c, ((code_of(c, o) if m else 64 * k) * SHARE[n]) >> 8))


def view_yc(v, m):
    return list(bytes.fromhex(T.FIX["mat"][str(m)]["hex"])[4:20]) if v is None or v in KEEP else [0] * 16


class Cam3(T.Cam):
    """The author's simulated camera with v3.0's option bytes and, on request, the real loader."""
    core = None

    def _svc(self, uc, intno, ud):
        if self.core and self.core.owns(uc.reg_read(UC_ARM_REG_PC)):
            return self.core.svc(uc)
        if uc.reg_read(UC_ARM_REG_R7) == 144:         # msync: is the loader's record mapped?
            page, ln = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
            base = CoreSim.REC & ~0xfff
            ok = self.core and base <= page and page + ln <= base + 0x2000
            return uc.reg_write(UC_ARM_REG_R0, 0 if ok else 0xfffffff4)
        return super()._svc(uc, intno, ud)

    def options(self, view, legend=0, raw=None):
        pick, slog3, col, dim = raw or ((0, 0, 0, 0) if view is None else OPT[view])
        self.uc.mem_write(self.bss, bytes([pick, legend, slog3, col, dim]))

    def on3(self, view, legend=0, sync=True, raw=None):
        self.uc.mem_write(self.bss, bytes(self.bss_size))
        self.options(view, legend, raw)
        self._direct("fc_life", 1, sync=sync)

    def set3(self, view, legend=0, sync=True, raw=None):
        self.options(view, legend, raw)
        self._direct("fc_cfg", 2, sync=sync)

    def off3(self):
        self.sony_auto = True
        self.off()
        self.sony_auto = False

    def err(self):
        return struct.unpack("<I", self.uc.mem_read(self.bss + 8 + 12, 4))[0]

    def lcd_is(self, view, m=None):
        """The LCD registers hold exactly this view (None = Sony's own picture) for the active mode."""
        m = self.mode() if m is None else m
        b = bytes(view_yc(view, m))
        words = [int.from_bytes(b[4 * i: 4 * i + 4], "big") for i in range(4)]
        tab = [[(T.stock_rgb(m, c, k) if view is None else view_rgb(view, m, c, k)) & 0x7ff for k in range(33)] for c in range(3)]
        return self.panel_words() == words and self.panel_tables() == tab

    def frame(self, t):
        self.gfx = []
        self.tick(t)
        return self.rects()

    def with_loader(self):
        raw = T.MOD.read_bytes()
        flags, csz, bss, on, off = (struct.unpack_from("<I", raw, o)[0] for o in (8, 44, 52, 56, 60))
        self.core = CoreSim(self.uc, T.LR_SENT, T.STACK_TOP - 64, self.name, T.MOD_BASE, csz, bss, on, off, flags)
        return self.core


class V3Test(unittest.TestCase):
    def assert_view(self, cam, v):
        for m in range(5):
            self.assertEqual(cam.yc(m), view_yc(v, m), f"{NAMES[v]}: chroma, mode {m}")
            self.assertEqual(cam.mat1(m), T.IDENT, f"{NAMES[v]}: matrix 1, mode {m}")
            for c in range(3):
                self.assertEqual(cam.table(m, c), [view_rgb(v, m, c, k) for k in range(33)], f"{NAMES[v]}: table {m}/{c}")

    def assert_gone(self, cam):
        self.assertEqual({pa for pa in cam.changed() if pa & ~0xfff != T.MODE_PG}, set(), "Sony's bytes everywhere")
        self.assertTrue(cam.lcd_is(None), "Sony's own picture is on the LCD")
        cam.assert_closed(self)

    # ---- shape and spec ----
    def test_01_settings_page(self):
        raw = T.MOD.read_bytes()
        at = raw.index(struct.pack("<I", 0x554E4D53))                # SMNU
        text = [t.decode() for t in re.findall(rb"[ -~]{2,}", raw[at + 4:])]
        for want in ("Palette", "Legend", "S-Log3 shows", "Night color", "Night brightness", "Night screen", "Stops", "Skin only",
                     "Clip only"):
            self.assertIn(want, text)
        items = [i.split(":") for i in __import__("build_false_color").SUBMENU]
        self.assertLessEqual(len(items), 8)
        for label, default, opts in items:
            opts = opts.split("|")
            self.assertLessEqual(len(label), 23)
            self.assertLessEqual(len(opts), 6)
            self.assertTrue(all(len(o) <= 17 for o in opts))
            self.assertEqual(int(default), 1 if label == "Legend" else 0, "defaults are the author's")
        self.assertEqual(items[0][2].split("|")[:5], ["Off", "Rec709", "S-Log3", "Atomos", "Skin"], "the author's order")
        self.assertEqual(struct.unpack_from("<I", raw, 8), struct.unpack_from("<I", REF_MOD.read_bytes(), 8), "same flags")
        self.assertEqual(len(Cam3().relocs), 8)
        self.assertEqual(Cam3().nhooks, 0)

    def test_02_slog3_formula(self):
        """Sony's published 10-bit points: 0 % = 95, 18 % = 420, 90 % = 598; and what the README's table says."""
        self.assertEqual([round(slog3_code(x)) for x in (0, .18, .9)], [95, 420, 598])
        rows = {int(a): (int(b), float(c)) for a, b, c in
                re.findall(r"^\| *([+-]?\d) *\| *(\d+) *\| *([\d.]+) *%? *\|", (HERE / "README.md").read_text(), re.M)}
        self.assertEqual(sorted(rows), list(range(-6, 7)), "README table: one row per stop")
        for s, (code, pct) in rows.items():
            self.assertEqual(code, round(slog3_code(.18 * 2.0 ** s)), s)
            self.assertAlmostEqual(pct, stop_ire(s), delta=0.051, msg=str(s))

    def test_03_each_stop_has_its_own_colour(self):
        """At every full stop at least 70 % of what the LCD blends is that stop's own colour; the user's clip level is red."""
        for s in range(-4, 7):
            k = stop_ire(s) / 6.25
            lo, f = int(k), k - int(k)
            weight = sum(w for kk, w in ((lo, 1 - f), (lo + 1, f)) if band_of(kk) == s or (s == 6 and kk == 16))
            self.assertGreaterEqual(weight, 0.70, (s, k))
        for code8 in (223, 224):                                      # Expo Lab: where the user's S-Log3 clips end
            self.assertTrue(15 <= ire(code8 * 4) / 6.25 <= 16, code8)
        self.assertLess(ire(slog3_code(0)) / 6.25, 1)
        self.assertEqual([band_of(k) for k in range(1, 16)], [-6, -4, -3, -2, -1, 0, 0, 1, 2, 2, 3, 4, 5, 5, 6])

    def test_04_values(self):
        """All values fit the panel; the S-Log3 views leave black bars black and menu white white; red is red only; every
        night step is darker than the one before; dimmed greys stay as neutral as Sony's own."""
        for v, m, c in itertools.product(VIEWS, range(5), range(3)):
            t = [view_rgb(v, m, c, k) for k in range(33)]
            stock = [T.stock_rgb(m, c, k) for k in range(33)]
            self.assertTrue(all(0 <= x <= 0x7ff or x == o for x, o in zip(t, stock)), "11 bits (Sony's own top value is 2048)")
            if STOPS <= v < NIGHT:
                self.assertEqual((t[0], t[17:]), (stock[0], stock[17:]))
            if v >= NIGHT:
                self.assertEqual(t, sorted(t), "no band, no fold")
                self.assertTrue(all(a <= b + 1 for a, b in zip(t, stock)), "never brighter than Sony's")
                if v < NIGHT + 3 and c:
                    self.assertEqual(t, [0] * 33)
                elif v not in (NIGHT, NIGHT + 3):
                    was = [view_rgb(v - 1, m, c, k) for k in range(33)]
                    self.assertTrue(all(a < b for a, b in zip(t[2:], was[2:])), "darker than the step before")
        greys = [[cal(c, x) for x in range(2048)] for c in range(3)]

        def tint(rgb):
            """Distance to the nearest neutral grey of the panel, in panel steps (of 1023)."""
            return min(max(abs(greys[c][x] - rgb[c]) for c in range(3)) for x in range(2048))
        for v, m in itertools.product(KEEP[1:], range(5)):            # Sony's own greys: up to 10; plain scaling of the values: 68
            worst = max(tint([view_rgb(v, m, c, k) for c in range(3)]) for k in range(33))
            self.assertLessEqual(worst, 16 if m else 0, (NAMES[v], m))

    # ---- ON, OFF, changes ----
    def test_10_every_view_on_and_off(self):
        for v, mode in itertools.product(VIEWS, range(5)):
            with self.subTest(view=NAMES[v], mode=mode):
                cam = Cam3()
                cam.set_mode(mode)
                cam.panel_program(mode)
                cam.on3(v)
                self.assertEqual((cam.err(), cam.slept), (0, 0))
                self.assert_view(cam, v)
                self.assertTrue(cam.lcd_is(v))
                cam.ticks(100, 400)
                self.assertEqual(cam.shown()[-1][1:], (1, OPT[v][0]), "one request, seen on the LCD")
                n, w = cam.requests(), len(cam.writes)
                cam.ticks(500, 3000, step=500)
                self.assertEqual((cam.requests(), len(cam.writes)), (n, w), "quiet once it shows")
                cam.off3()
                self.assert_gone(cam)

    def test_11_every_change_between_views(self):
        """From every view (and Off) to every other one; the LCD follows, OFF leaves Sony's tables."""
        mode = 2                                                      # Gamma Display Assist S-Log3
        for a in [None, *VIEWS]:
            cam = Cam3()
            cam.set_mode(mode)
            cam.panel_program(mode)
            cam.on3(None)
            t = 0
            for b in [None, *VIEWS]:
                if b == a:
                    continue
                cam.set3(a)
                cam.set3(b, sync=False)                               # Sony passes this request over once
                if b is None:
                    self.assertLessEqual({pa & ~0xfff for pa in cam.changed()}, {T.MODE_PG})
                else:
                    self.assert_view(cam, b)
                cam.ticks(t + 100, t + 250, step=50)
                t += 400
                self.assertTrue(cam.lcd_is(b), f"mode {mode}: {a} -> {b}")
                self.assertEqual(cam.shown()[-1][1:], (2, 0 if b is None else OPT[b][0]), f"{a} -> {b}")
            self.assertFalse(cam.logv("fc_set_bad"))
            cam.off3()
            self.assert_gone(cam)

    def test_12_colour_view_is_judged_by_its_tables(self):
        """Clip only and normal-colour night leave Sony's chroma on the LCD: the mod must not take Sony's picture for its own."""
        for v in KEEP:
            cam = Cam3()
            cam.on3(v, legend=1, sync=False)
            self.assertEqual(cam.panel_class(), "stock")
            self.assertTrue(cam.lcd_is(None))
            cam.noeffect = True                                       # Sony takes requests, the LCD stays as it was
            for t in range(100, 501, 50):
                self.assertEqual(cam.frame(t), [], "no legend before the picture shows")
            self.assertEqual(cam.shown(), [])
            self.assertGreater(cam.requests(), 3, "keeps asking")
            cam.noeffect = False
            cam.ticks(550, 800, step=50)
            self.assertTrue(cam.lcd_is(v))
            self.assertEqual(len(cam.shown()), 1)

    def test_13_off_in_the_menu_after_a_colour_view(self):
        """Palette Off: the LCD's chroma was Sony's all along, so only the tables say when Sony's picture is back."""
        for v in KEEP:
            cam = Cam3()
            cam.on3(v)
            cam.ticks(100, 300)
            cam.set3(None, sync=False)
            self.assertTrue(cam.is_stock())
            self.assertTrue(cam.lcd_is(v), "the LCD still shows ours")
            cam.ticks(320, 800, step=20)
            self.assertTrue(cam.lcd_is(None))
            self.assertEqual(cam.shown()[-1][1:], (2, 0))
            n = cam.requests()
            cam.ticks(900, 3000)
            self.assertEqual(cam.requests(), n, "idle afterwards")

    def test_14_mods_off_after_a_colour_view_asks_again(self):
        for v in VIEWS:
            cam = Cam3()
            cam.on3(v)
            cam.ticks(100, 300)
            cam.noeffect_left = 2                                     # two requests without a redraw
            cam.off3()
            self.assert_gone(cam)
            self.assertEqual([x >> 28 for x in cam.logv("fc_off_kick")], [1, 2, 3])
            self.assertFalse(cam.logv("fc_off_stuck"))
        cam = Cam3()
        cam.on3(CLIP)
        cam.ticks(100, 300)
        cam.noeffect = True                                           # never: say so, tables are Sony's anyway
        cam.off3()
        self.assertEqual(len(cam.logv("fc_off_stuck")), 1)
        self.assertTrue(cam.is_stock())
        cam.assert_closed(self)

    def test_15_mods_off_right_after_a_change(self):
        """OFF while Sony has not redrawn yet, from colour taken out to colour kept and back."""
        for a, b in ((STOPS, CLIP), (CLIP, STOPS), (12, 7), (9, 10), (CLIP, 12), (0, CLIP), (12, None), (CLIP, None)):
            cam = Cam3()
            cam.on3(a)
            cam.ticks(100, 300)
            cam.set3(b, sync=False)
            cam.off3()
            self.assert_gone(cam)

    def test_16_options_while_on(self):
        cam = Cam3()
        cam.on3(1, legend=1)
        cam.ticks(100, 300)
        for v in (STOPS, SKIN, CLIP, 1, CLIP, STOPS):                 # S-Log3 shows: at once
            cam.set3(v, legend=1)
            self.assert_view(cam, v)
            self.assertTrue(cam.lcd_is(v))
        w, n = len(cam.writes), cam.requests()
        cam.set3(None, raw=(2, 1, 1, 2), legend=1)                    # night rows while stops show: wait for night
        cam.set3(None, raw=(2, 1, 0, 0), legend=0)                    # legend
        self.assertEqual((len(cam.writes), cam.requests()), (w, n), "nothing written, nothing asked")
        cam.set3(None, raw=(4, 1, 1, 2))
        self.assert_view(cam, 3)
        w = len(cam.writes)
        cam.set3(None, raw=(4, 3, 0, 1))                              # S-Log3 row while Skin shows
        self.assertEqual(len(cam.writes), w)
        for col, dim in itertools.product((0, 1), (0, 1, 2)):         # night rows: at once
            cam.set3(None, raw=(5, 3, col, dim))
            self.assert_view(cam, NIGHT + 3 * col + dim)
        cam.set3(None, raw=(2, 3, 1, 2))
        self.assert_view(cam, CLIP)
        cam.off3()
        self.assert_gone(cam)

    def test_17_bad_option_bytes(self):
        """A byte outside its options counts as the first option (Palette: Off)."""
        for raw, v in (((6, 0, 0, 0), None), ((255, 1, 1, 1), None), ((2, 4, 0, 0), 1), ((2, 255, 0, 0), 1), ((5, 0, 2, 0), 7),
                       ((5, 0, 255, 255), 7), ((5, 9, 1, 3), 10), ((1, 200, 200, 200), 0)):
            cam = Cam3()
            cam.on3(None, raw=raw)
            self.assert_view(cam, v) if v is not None else self.assertEqual(cam.writes, [])
            cam.set3(None)
            cam.set3(None, raw=raw)
            self.assert_view(cam, v) if v is not None else self.assertTrue(cam.is_stock())
            cam.off3()
            self.assert_gone(cam)

    # ---- Fn tile and night ----
    def test_20_tile_uses_the_chosen_slog3_view(self):
        for slog3, v in ((0, 1), (1, STOPS), (2, SKIN), (3, CLIP)):
            cam = Cam3()
            cam.on3(None, raw=(0, slog3, 0, 0))
            self.assertEqual(cam.tile(2), 1)
            self.assert_view(cam, v)
            self.assertEqual(cam.call("fc_tile_get"), 2)
            cam.ticks(100, 300)
            w = len(cam.writes)
            self.assertEqual(cam.tile(2), 1)
            self.assertEqual(len(cam.writes), w, "same pick: nothing to do")
            other = (slog3 + 1) % 4                                   # the row in MODS changes what the tile's pick shows
            cam.set3(None, raw=(0, other, 0, 0))
            self.assert_view(cam, [1, STOPS, SKIN, CLIP][other])
            self.assertEqual(cam.call("fc_tile_get"), 2)
            for pick, p in ((1, 0), (3, 2), (4, 3)):
                cam.tile(pick)
                self.assert_view(cam, p)
            cam.tile(0)
            self.assertTrue(cam.lcd_is(None))
            cam.off3()
            self.assert_gone(cam)

    def test_21_night_refuses_the_tile(self):
        for v in range(NIGHT, 13):
            cam = Cam3()
            cam.on3(v)
            cam.ticks(100, 300)
            w, n, r = len(cam.writes), cam.requests(), cam.redraws
            for pick in (1, 2, 3, 4, 0):
                self.assertEqual(cam.tile(pick), 0, "refused")
                self.assertEqual(cam.call("fc_tile_get"), 0, "the tile says Off")
            self.assertEqual((len(cam.writes), cam.requests(), cam.redraws), (w, n, r), "nothing touched")
            self.assertEqual(len(cam.logv("fc_tile_night")), 5)
            self.assertTrue(cam.lcd_is(v))
            cam.set3(None)                                            # Palette Off in MODS ends night, the tile works again
            self.assertTrue(cam.is_stock())
            self.assertEqual(cam.tile(1), 1)
            self.assert_view(cam, 0)
            cam.off3()
            self.assert_gone(cam)

    def test_22_night_and_false_colour_replace_each_other_in_mods(self):
        cam = Cam3()
        cam.on3(None)
        cam.tile(3)                                                   # Atomos from the tile
        cam.set3(8)                                                   # Night screen in MODS: false colour is gone, tile Off
        self.assert_view(cam, 8)
        self.assertEqual(cam.call("fc_tile_get"), 0)
        cam.set3(STOPS)                                               # a palette in MODS: night is gone
        self.assert_view(cam, STOPS)
        self.assertEqual(cam.call("fc_tile_get"), 2)
        cam.set3(12)
        cam.off3()
        self.assert_gone(cam)
        cam.on3(None)
        self.assertEqual(cam.call("fc_tile_get"), 0)
        self.assertTrue(cam.lcd_is(None), "ON again starts at Off")

    # ---- what else happens on the camera ----
    def test_30_viewfinder_and_power_switch(self):
        """Sony re-reads every table when the display switches or wakes: the view comes back by itself, nothing is asked while
        the viewfinder shows, and OFF still leaves Sony's own bytes."""
        for v in VIEWS:
            with self.subTest(view=NAMES[v]):
                cam = Cam3()
                cam.on3(v)
                cam.ticks(100, 400)
                cam.sony_reread(evf=True)
                n = cam.requests()
                cam.ticks(500, 3000)
                self.assertEqual(cam.requests(), n, "the viewfinder is left alone")
                self.assertEqual(cam.panel_words(), T.EVF_YC)
                self.assert_view(cam, v)
                t = 3000
                for _ in range(3):                                    # back on the LCD / camera switched off and on
                    cam.sony_reread()
                    self.assertTrue(cam.lcd_is(None))
                    back = None
                    for step in range(t + 20, t + 900, 20):
                        cam.tick(step)
                        if back is None and cam.lcd_is(v):
                            back = step - t
                    self.assertTrue(cam.lcd_is(v))
                    self.assertLessEqual(back, 420, "ms until the view is back")
                    t += 1000
                cam.sony_reread()                                     # OFF right after waking
                cam.off3()
                self.assert_gone(cam)

    def test_31_gamma_display_assist_changed_while_on(self):
        for v in VIEWS:
            cam = Cam3()
            cam.on3(v)
            cam.ticks(100, 400)
            n = cam.requests()
            for i, m in enumerate((2, 1, 4, 3, 0)):
                cam.set_mode(m)
                cam.panel_program(m)                                  # Sony programs the LCD from the RAM tables
                self.assertTrue(cam.lcd_is(v), "right in the new mode at once")
                cam.ticks(500 + 300 * i, 700 + 300 * i)
            self.assertEqual(cam.requests(), n)
            cam.off3()
            self.assert_gone(cam)

    def test_32_long_run_is_quiet(self):
        for v in (STOPS, CLIP, 9, 12):
            cam = Cam3()
            cam.on3(v, legend=1)
            cam.ticks(100, 400)
            w, logs = len(cam.writes), len(cam.log())
            cam.ticks(2000, 300_000, step=2000)                       # 5 minutes
            self.assertEqual((len(cam.writes), len(cam.log())), (w, logs))
            cam.off3()
            self.assert_gone(cam)

    def test_33_watcher_cost(self):
        """Instructions of one quiet watcher tick (Sony's render thread, at most ten a second)."""
        for v, most in [(p, 30_000) for p in range(7)] + [(p, 60_000) for p in (7, 8, 9)] + [(p, 140_000) for p in (10, 11, 12)]:
            cam, n = Cam3(), [0]
            cam.on3(v)
            cam.ticks(100, 400)
            cam.uc.hook_add(UC_HOOK_CODE, lambda *a: n.__setitem__(0, n[0] + 1), begin=T.MOD_BASE, end=T.MOD_BASE + 0xffff)
            cam.tick(600)
            self.assertTrue(0 < n[0] < most, (NAMES[v], n[0]))

    # ---- refusals and what the MODS page says ----
    def spoil(self, how, cam):
        if how == "code":
            cam.phys[T.FP_BYTES[3] & ~0xfff][T.FP_BYTES[3] & 0xfff] ^= 1
        elif how == "flags":
            cam.phys[T.FLAG_PG][0x586] = 0
        elif how == "chroma":
            cam.poke(T.MAT[2] + 4, bytes(8))
        elif how == "matrix":
            cam.poke(T.MAT[1] + 0x2a, b"\x01\x02")
        elif how == "table":
            cam.poke(T.RGB[4] + 20, b"\xff\x0f")
        elif how == "libObj":
            cam.uc.mem_write(T.OBJ_POSTRENDER, b"\0")
        elif how == "engine":
            cam.get_inst_ret = 0

    def test_40_refusal_writes_nothing_and_shows_err(self):
        """Each reason to refuse, with the real loader: ERR, a press gives OFF, and ON works again once the reason is gone."""
        for how in ("code", "flags", "chroma", "matrix", "table", "libObj", "engine"):
            with self.subTest(how=how):
                cam = Cam3()
                core = cam.with_loader()
                good = {pg: bytes(b) for pg, b in cam.phys.items()}
                self.spoil(how, cam)
                before = {pg: bytes(b) for pg, b in cam.phys.items()}
                self.assertEqual(core.state(), "OFF")
                self.assertEqual(core.press(), "ERR")
                self.assertNotEqual(cam.err(), 0)
                self.assertEqual({pg: bytes(b) for pg, b in cam.phys.items()}, before)
                cam.assert_closed(self)
                self.assertEqual(core.press(), "OFF")
                for pg, b in good.items():
                    T.ctypes.memmove(cam.phys[pg], b, 0x1000)
                cam.uc.mem_write(T.OBJ_POSTRENDER, T.POSTRENDER_FP)
                cam.get_inst_ret = T.GFXENG_VA
                self.assertEqual(core.press(), "ON")
                self.assertEqual(cam.err(), 0)
                for v in (STOPS, CLIP, 9, 11):
                    cam.options(v)
                    core.call_mod(T.SYMS["symbols"]["fc_cfg"] & ~1, 2)
                    cam.sony_commit()
                    self.assert_view(cam, v)
                    self.assertTrue(cam.lcd_is(v))
                    self.assertEqual(core.state(), "ON")
                cam.sony_auto = True
                self.assertEqual(core.press(), "OFF")
                self.assert_gone(cam)
                self.assertFalse(cam.bad)

    def test_41_failed_write_rolls_back(self):
        """One table entry that does not take our value: everything back to Sony's, refused."""
        for v in VIEWS:
            c = 1 if v == CLIP else 0
            m, k = next((m, k) for m in (3,) for k in range(33) if view_rgb(v, m, c, k) != T.stock_rgb(m, c, k))
            cam = Cam3()
            cam.sticky = {T.RGB[m] + 0x50 * c + 2 * k}
            cam.on3(v)
            self.assertNotEqual(cam.err(), 0, NAMES[v])
            self.assertTrue(cam.is_stock(), NAMES[v])
            self.assertEqual(cam.requests(), 0)
            cam.assert_closed(self)
            self.assertEqual(cam.tile(1), 0, "and the tile does nothing")

    def test_42_left_over_tables_are_refused(self):
        """Tables that already hold one of our views (no OFF before) are never taken for Sony's originals."""
        for v in VIEWS:
            cam = Cam3()
            cam.on3(v)
            held = {pg: bytes(cam.phys[pg]) for pg in cam.stock}
            cam.uc.mem_write(T.GFXENG_VA, bytes(0x1000))              # a new start: hub and backup are gone
            w = len(cam.writes)
            for again in (None, v, 0, 12):
                cam.on3(again)
                self.assertNotEqual(cam.err(), 0, NAMES[v])
            self.assertEqual(len(cam.writes), w, NAMES[v])
            self.assertEqual({pg: bytes(cam.phys[pg]) for pg in cam.stock}, held)

    def test_43_foreign_values_are_left_alone(self):
        for v in VIEWS:
            cam = Cam3()
            cam.on3(v)
            pa = T.RGB[1] + 0x50 * 1 + 2 * 15
            cam.poke(pa, struct.pack("<H", 777))
            cam.set3((v + 5) % 13)
            cam.off3()
            self.assertEqual(cam.u16(pa), 777, "somebody else's value stays")
            self.assertEqual(cam.changed(), {pa, pa + 1} if T.stock_rgb(1, 1, 15) >> 8 != 777 >> 8 else {pa})

    # ---- legend ----
    def test_50_stops_legend(self):
        for v in (STOPS, SKIN, CLIP):
            cam = Cam3()
            cam.on3(v, legend=1)
            r = cam.frame(100)
            self.assertEqual(len(r), T.LEG_RECTS, "no more rectangles than the author's legend")
            bx, by, bw, bh = T.LEG_BOX
            self.assertTrue(all(bx <= x and x + w <= bx + bw and by <= y and y + h <= by + bh for _, _, (x, y, w, h) in r))
            self.assertEqual(r[0], ("rect", (0, 0, 0, 255), T.LEG_BOX))
            self.assertEqual([(b[1][0], b[2][0], b[2][2]) for b in r[1:14]],
                             [(17 * i, 120 + T.LEG_STEP_X[i], T.LEG_STEP_X[i + 1] - T.LEG_STEP_X[i]) for i in range(1, 14)])
            ticks = [b[2][0] + 1 - 120 for b in r[14:] if b[2][2:] == (2, 6)]
            self.assertEqual(ticks, [round(4 * stop_ire(s)) for s in range(-5, 7)], "one tick per stop, by the formula")
            minus, plus = r[-3][2], [b[2] for b in r[-2:]]            # - left of the first number, + right of the last
            text = [b[2] for b in r[14:-3] if b[2][2:] != (2, 6)]
            self.assertLess(minus[0] + minus[2], min(x for x, _, _, _ in text))
            self.assertGreater(min(x for x, _, _, _ in plus), max(x + w for x, _, w, _ in text))
            self.assertEqual(cam.frame(150), r)
            cam.off3()
            self.assert_gone(cam)

    def test_51_legend_is_a_true_scale(self):
        """An on-screen grey of level g passes the tables at about knot 1.17 g (the author's camera fit). Each step sits where
        the picture has that very knot, so it shows the picture's colour there; the numbers sit at Sony's formula (test_50).
        On-screen greys come in 16 levels only: a step is 7.5 IRE wide at most, so a colour can lie 0.42 stop beside its number."""
        for g in range(1, 13):
            middle = (T.LEG_STEP_X[g] + T.LEG_STEP_X[g + 1]) / 2 / 4 / 6.25
            self.assertAlmostEqual(middle, 1.17 * g, delta=0.03)
        self.assertLess(max(b - a for a, b in zip(T.LEG_STEP_X[1:14], T.LEG_STEP_X[2:14])) / 4 / 2 / 8.9, 0.43)
        k = 1.17 * 13                                                 # the last step: red = clipped
        self.assertEqual([view_rgb(STOPS, 0, c, int(k)) for c in range(3)], list(RED))
        self.assertTrue(T.LEG_STEP_X[13] <= round(4 * stop_ire(6)) < T.LEG_STEP_X[14])

    def test_52_no_legend_at_night_or_too_early(self):
        for v in range(NIGHT, 13):
            cam = Cam3()
            cam.on3(v, legend=1)
            self.assertEqual([cam.frame(t) for t in (100, 200, 700)], [[]] * 3)
        cam = Cam3()
        cam.on3(CLIP, legend=1)
        self.assertEqual(len(cam.frame(100)), T.LEG_RECTS)
        cam.set_busy(True)
        self.assertEqual(cam.frame(700), [], "hidden behind Sony's menus")
        cam.set_busy(False)
        self.assertEqual(len(cam.frame(1300)), T.LEG_RECTS)
        cam.sony_reread(evf=True)
        self.assertEqual(cam.frame(1500), [])
        cam.set3(0, legend=1)
        cam.sony_reread()
        cam.ticks(1600, 2400)
        self.assertEqual(len(cam.frame(2500)), T.LEG_RECTS, "the author's IRE legend for his palettes")

    # ---- the author's part, side by side with his own build ----
    def test_60_same_as_v212(self):
        """Random events on both builds with the new rows at their defaults: every write (address, size, value, order), every
        register, legend rectangle, redraw, wait, tile answer and log line must be the same."""
        self.assertTrue(hashlib.sha256(REF_MOD.read_bytes()).hexdigest().startswith(REF_SHA))
        spec = importlib.util.spec_from_file_location("fc_v212", HERE / "test_false_color_unicorn.py")
        old_t = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old_t)
        old_t.MOD, old_t.SYMS = REF_MOD, REF_SYMS
        kinds = {}
        for seed in range(40):
            rnd = random.Random(seed)
            cams = [old_t.Cam(), T.Cam()]
            t, on = 0, False

            def both(what, fn):
                kinds[what] = kinds.get(what, 0) + 1
                out = [fn(cam) for cam in cams]
                a, b = cams
                self.assertEqual(out[0], out[1], (seed, what))
                self.assertEqual(a.writes, b.writes, (seed, what))
                self.assertEqual({p: bytes(x) for p, x in a.phys.items()}, {p: bytes(x) for p, x in b.phys.items()}, (seed, what))
                self.assertEqual((a.gfx, a.redraws, a.slept, a.now_ms), (b.gfx, b.redraws, b.slept, b.now_ms), (seed, what))
                self.assertEqual(a.log(), b.log(), (seed, what))
                self.assertEqual([x[:2] for x in a.maps.values()], [x[:2] for x in b.maps.values()], (seed, what))

            for _ in range(60):
                pal, leg, sync = rnd.choice([None, 0, 1, 2, 3]), rnd.randrange(2), rnd.random() < .6
                what = rnd.choice(["on", "off", "cfg", "tile", "tile", "tick", "tick", "tick", "evf", "lcd", "assist", "menu", "slow"])
                if what == "on" and not on:
                    both(what, lambda c: c.on(pal, sync=sync, legend=leg))
                    on = True
                elif what == "off" and on and rnd.random() < .5:
                    auto = rnd.random() < .8

                    def off(c):
                        c.sony_auto = auto
                        c.off()
                        c.sony_auto = False
                    both(what, off)
                    t, on = max(c.now_ms for c in cams), not cams[1].is_stock()
                elif what == "cfg" and on:
                    both(what, lambda c: c.cfg(pal, sync=sync, legend=leg))
                elif what == "tile":
                    pick = rnd.randrange(5)
                    both(what, lambda c: (c.tile(pick, sync=sync), c.call("fc_tile_get")))
                elif what == "tick":
                    step, n = rnd.choice([16, 33, 100, 400]), rnd.randrange(1, 12)
                    both(what, lambda c: c.ticks(t + step, t + step * n, step=step))
                    t += step * n
                elif what in ("evf", "lcd"):
                    both(what, lambda c: c.sony_reread(evf=what == "evf"))
                elif what == "assist":
                    m = rnd.randrange(5)

                    def assist(c):
                        c.set_mode(m)
                        if not c.evf:
                            c.panel_program(m)
                    both(what, assist)
                elif what == "menu":
                    busy = rnd.random() < .5
                    both(what, lambda c: c.set_busy(busy))
                elif what == "slow":
                    n = rnd.randrange(4)
                    both(what, lambda c: setattr(c, "noeffect_left", n))
        self.assertTrue(all(kinds.get(k, 0) > 20 for k in ("on", "off", "cfg", "tile", "tick", "evf", "lcd", "assist", "menu")), kinds)


if __name__ == "__main__":
    unittest.main(verbosity=1)
