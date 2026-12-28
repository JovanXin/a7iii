#!/usr/bin/env python3
"""Tests of EncoderModes.mod: its own machine code on the real av-cam.bin 4.04 (as /dev/mem), with the real loader (CORE_BIN) and with the
real machine code of Pro 422 Advanced, 6K 24p/30p and Open Gate 3:2 on the same memory. run_tests.sh sets the environment.
Cannot show what the encoder makes of these values: that needs the camera.  
SPDX-License-Identifier: GPL-3.0-only
Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
Copyright (C) 2026 amjadnab. Changed version, terms: LICENSE and NOTICE."""
import importlib.util, json, os, random, re, struct, sys, unittest
from pathlib import Path
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_R7
HERE = Path(__file__).resolve().parent
S = next(p / s for p in HERE.parents for s in ("", "src") if (p / s / "mod_common/core_sim.py").exists())
for v in ("MOD_PATH", "SYMS_PATH"): os.environ.pop(v, None)
sys.path[:0] = [str(HERE), str(S / "mod_common"), str(S / "opengate_7m3")]
def load(n, p):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); sys.modules[n] = m; s.loader.exec_module(m); return m
P, SIX = load("t4", S / "pro_422_advanced/test_pro_422_advanced_unicorn.py"), load("t6", S / "sixk_2430/test_sixk_2430_unicorn.py")
import gen_em_table as G
from core_sim import CoreSim
THEIRS = next((p / "check_theirs.py" for p in HERE.parents if (p / "check_theirs.py").exists()), None)
MOD, SYMS = HERE / "build/EncoderModes.mod", json.loads((HERE / "build/symbols.json").read_text())
AV = 0x635C6000
STOCK = bytearray(P.STOCK_IMG)
for va, b in SIX.KIT_YC_STOCK.items(): STOCK[va - AV:va - AV + len(b)] = b
STOCK = bytes(STOCK); CODE6 = SIX.load_mod(S / "sixk_2430/build/Sixk2430.mod")
N = [len(o) for _, _, o in G.MODES]; NAMES = [m[0] for m in G.MODES]
SHARED_P422, SHARED_6K = (0, 2, 3, 5), (3, 4, 5)                 # our modes whose rows Pro 422 / 6K write too

def sites(m):
    r, c = G.AVC + G.MODES[m][1] * 0x64, G.CH + G.MODES[m][1] * 0x28
    return [(r + 0x1C, 6), (r + 0x25, 6), (r + 0x38, 4), (r + 0x3C, 1), (r + 0x40, 4), (r + 0x44, 1), (c, 6)]
def poke(img, va, b): img[va - AV:va - AV + len(b)] = b
def put(img, m, o):
    b = G.MODES[m][2][o][1]
    for va, n in sites(m): poke(img, va, b[:n]); b = b[n:]
def image(opts, base=STOCK):
    i = bytearray(base)
    for m, o in enumerate(opts):
        if o: put(i, m, o)
    return i
def only(m, o): return [o if i == m else 0 for i in range(8)]
EACH = [(m, o) for m in range(8) for o in range(1, N[m])]

class Cam(P.Cam):
    """One loaded Encoder Modes on a camera memory; img = a bytearray is shared with other mods."""
    fail_from = lost_at = None; short = False
    def __init__(self, opts=None, img=None, **kw):
        keep, P.MOD, P.SYMS = (P.MOD, P.SYMS), MOD, SYMS
        try: super().__init__(opts, img=STOCK, **kw)
        finally: P.MOD, P.SYMS = keep
        self.img = bytearray(STOCK) if img is None else img
    def cfg(self, reason=2): return self.call(SYMS["symbols"]["em_cfg"], reason)
    def loader(self):
        self.core = CoreSim(self.uc, P.LR_SENT, P.STACK_TOP - 0x100, "Encoder Modes", P.MOD_BASE, self.csz, self.bss_size, self.on_off, self.off_off, self.flags)
        return self.core
    def _svc(self, uc, n, ud):
        if uc.reg_read(UC_ARM_REG_R7) == 181 and self.fail_from and len(self.writes) + 1 >= self.fail_from and not (self.core and self.core.owns(uc.reg_read(P.UC_ARM_REG_PC))):
            self.writes.append((uc.reg_read(UC_ARM_REG_R4), 0)); uc.reg_write(UC_ARM_REG_R0, 0xFFFFFFFB); return
        nr = uc.reg_read(UC_ARM_REG_R7)
        if nr == 181 and self.lost_at == len(self.writes) + 1:      # says "written", the memory did not take it
            self.writes.append((uc.reg_read(UC_ARM_REG_R4), 0)); uc.reg_write(UC_ARM_REG_R0, uc.reg_read(P.UC_ARM_REG_R2)); return
        if nr in (180, 181) and self.short: uc.reg_write(P.UC_ARM_REG_R2, 1)      # one byte per call
        super()._svc(uc, n, ud)
def pro422(img, opts=None):
    c = P.Cam(opts); c.img = img; return c
def sixk(img, on): return SIX.run_life(CODE6[0], CODE6[1 if on else 2], on, img)

class T(unittest.TestCase):
    def test_01_menu_and_file(self):
        c = Cam(); m, _, call, items = c.submenu()
        self.assertEqual((m, len(items), c.name, c.nh, len(c.relocs), c.bss_size), (0x554E4D53, 8, "Encoder Modes", 0, 1, 16))
        self.assertEqual(c.flags, P.Cam().flags, "same kind as Pro 422 Advanced: not switched on by itself")
        for (label, dv, opt), (name, _, o) in zip(items, G.MODES):
            self.assertEqual((label, dv, opt), (name, 0, [t for t, _ in o])); self.assertLessEqual(max(map(len, opt)), 17)
        self.assertEqual(call, SYMS["symbols"]["em_cfg"] | 1)

    def test_02_stock_bytes_are_the_firmware(self):
        raw = P.AVCAM.read_bytes()
        for m in range(8):
            b = b"".join(raw[va - AV:va - AV + n] for va, n in sites(m)); self.assertEqual(b, G.MODES[m][2][0][1], NAMES[m])
        rows = [struct.unpack_from("<2H", raw, G.AVC + k * 0x64 + 4 - AV) + (raw[G.AVC + k * 0x64 + 0xC - AV], raw[G.AVC + k * 0x64 + 0x14 - AV]) for _, k, _ in G.MODES]
        U, H = (3840, 2160), (1920, 1080)                          # size, frame rate code, rate class of the row itself
        self.assertEqual(rows, [U + (5, 11), U + (3, 11), U + (2, 11), H + (5, 13), H + (3, 13), H + (2, 13), H + (1, 13), H + (8, 11)])

    @unittest.skipUnless(THEIRS and (THEIRS.parent / "theirs/helper").exists(), "the author's sources are not here")
    def test_03_same_bytes_as_the_author(self):
        """His patches, read from his sources, on the same firmware: the whole rows must be equal, except for the differences we state."""
        T_ = load("ct", THEIRS)
        def his(name, opt, m):
            if name.startswith("4K"): return {"150M": ["uhd_br150"], "300M": ["uhd_br300"], "300M all-intra": ["uhd_br300", "uhd_alli"]}[opt]
            if name == "HD 100p": return {"422 10-bit 200M": ["hd100"], "422 10-bit 300M": ["hd100_300m"], "100M I every 3": ["hfr_sgop_pal"]}[opt]
            return {"194M": ["hd_br194"], "194M all-intra": ["hd_br194", "hd_alli"], "50M I every 6": ["hd_gop6"], "50M I every 2": ["hfr_sgop_pal"],
                    "422 10-bit 50M": ["hd_422_pal" if name == "HD 25p" else "hd50"], "422 10-bit 194M": ["flash_bundle"]}[opt]      # read only, never run
        for m, o in EACH:
            name, k, opts = G.MODES[m]; i = bytearray(STOCK)
            for h in his(name, opts[o][0], m):
                for va, st, nw in T_.parse(T_.H / f"{h}.c"):
                    if h == "flash_bundle" and not (G.AVC + k * 0x64 <= va < G.AVC + (k + 1) * 0x64 or va == G.CH + k * 0x28): continue
                    self.assertEqual(bytes(i[va - AV:va - AV + len(st)]), st); poke(i, va, nw)
            a, r, c = image(only(m, o)), G.AVC + k * 0x64, G.CH - 0x1C + k * 0x28
            d = [(va, i[va - AV], a[va - AV]) for s, n in ((r, 0x64), (c, 0x28)) for va in range(s, s + n) if i[va - AV] != a[va - AV]]
            ours = [(r + 0x38, (0xC1 if "50M" in opts[o][0] else 0xD1), (0xC0 if "50M" in opts[o][0] else 0xD0))] if m in SHARED_6K else []
            if name == "HD 25p" and "422" in opts[o][0]: ours += [(G.CH + k * 0x28 + x, s, t) for x, (s, t) in enumerate(zip(b"\0\1\1\3\5\7", b"\1\2\1\3\4\6")) if s != t]
            self.assertEqual(d, ours, (name, opts[o][0]))

    def test_04_rates_and_i_frames(self):
        fps = [24, 25, 30, 24, 25, 30, 50, 100]
        for m in range(8):
            for t, b in G.MODES[m][2]:
                M, n, n2 = struct.unpack_from("<3H", b); target = struct.unpack_from("<I", b, 12)[0] * 64; peak = (struct.unpack_from("<I", b, 17)[0] + 1) << (6 + b[16])
                self.assertEqual(n2, 2 * n); self.assertLessEqual(target, peak * 1.0005); self.assertLessEqual(fps[m] / n, 100 / 3 + .01)
                w = re.search(r"(\d+)M", t); want = int(w[1]) if w else (100 if m < 3 or m == 7 else 50)
                self.assertAlmostEqual(target / 1e6, want, delta=want * .031, msg=(NAMES[m], t))
                self.assertEqual(b[6] == 0x7A, "422" in t); self.assertEqual(b[22] == 1, "422" in t)   # stream and channel always agree

    def test_05_default_writes_nothing(self):
        c = Cam(); self.assertEqual((c.on(), c.off(), c.writes, bytes(c.img) == STOCK), (0, 0, [], True))

    def test_06_every_option_exact_and_back(self):
        for m, o in EACH:
            c = Cam(only(m, o)); self.assertEqual(c.on(), 0); self.assertEqual(c.img, image(only(m, o)), (m, o))
            self.assertEqual(sorted((a + P.PHYS_DELTA, n) for a, n in c.writes), sorted(sites(m)))
            k = len(c.writes); self.assertEqual((c.on(), len(c.writes)), (0, k)); self.assertEqual((c.off(), bytes(c.img) == STOCK), (0, True))
        for opts in ([n - 1 for n in N], [1] * 8, [2] * 8):
            c = Cam(opts); self.assertEqual((c.on(), c.img == image(opts), c.off(), bytes(c.img) == STOCK), (0, True, 0, True))

    def test_07_option_changes_while_on(self):
        c = Cam([1] * 8); c.on(); cur = [1] * 8
        for m in range(8):
            for a in range(N[m]):
                for b in range(N[m]):
                    for o in (a, b): cur[m] = o; c.set_opts8(cur); c.cfg(); self.assertEqual(c.img, image(cur))
        n = len(c.writes); c.cfg(1); c.cfg(0); self.assertEqual(len(c.writes), n, "only reason 2 is a change")
        c.set_opts8([9] * 8); c.cfg(); self.assertEqual(bytes(c.img), STOCK, "a number that is no option means Stock")

    def test_08_refusals_and_what_the_page_says(self):
        """Every cause: nothing written, ERR on the MODS page, a press clears it, with the cause gone ON and OFF work."""
        cause = [("not 4.04", AV, b"\x0b", "em_not_404"), ("guard byte", 0x6433CCAC, b"\1", "em_g3c"), ("6K", 0x63957624, b"\0\xbf\0\xbf", "em_6k_on"),
                 ("Open Gate", 0x63E0D798, b"\x61", "em_opengate_on")]
        for va, off, ln, nv, name in P.BLKS[:30]:
            if ln == 6: cause.append((name, va, P.variant([b[0] for b in P.BLKS].index(va), 1), "em_pro422_on"))
        self.assertEqual(len(cause), 16)
        for m in range(8): cause += [(f"{NAMES[m]} unknown byte", va + n - 1, bytes([STOCK[va + n - 1 - AV] ^ 0x40]), "em_unexpected|em_pro422_on") for va, n in sites(m)]
        for what, va, b, log in cause:
            c = Cam([1] * 8); keep = bytes(c.img[va - AV:va - AV + len(b)]); poke(c.img, va, b); before = bytes(c.img); core = c.loader()
            self.assertEqual((core.state(), core.press()), ("OFF", "ERR"), what); self.assertRegex(" ".join(c.log), log); self.assertEqual((c.writes, bytes(c.img) == before), ([], True), what)
            self.assertEqual((core.press() if "404" not in log else "OFF", core.name() if "404" not in log else "Encoder Modes"), ("OFF", "Encoder Modes"), what)
            poke(c.img, va, keep)
            if "404" in log: core.press()
            self.assertEqual((core.press(), c.img == image([1] * 8), core.press(), bytes(c.img) == STOCK), ("ON", True, "OFF", True), what)

    def test_09_recording(self):
        for kw in ({"rec": 1}, {"fingerprint": False}):
            c = Cam([1] * 8, **kw); core = c.loader(); self.assertEqual((core.press(), c.writes, core.press(), c.writes), ("ERR", [], "OFF", []))
        c = Cam([1] * 8); core = c.loader(); self.assertEqual(core.press(), "ON"); c.rec = 1; held = bytes(c.img)
        c.set_opts8([2] * 8); c.cfg(); self.assertEqual(bytes(c.img), held, "no change during a recording")
        self.assertEqual((core.press(), core.name(), bytes(c.img) == held), ("ERR", "Encoder: stop recording first", True))
        c.rec = 0; self.assertEqual((core.press(), core.name(), bytes(c.img) == STOCK), ("OFF", "Encoder Modes", True))

    def test_10_failed_writes(self):
        full = [n - 1 for n in N]; total = 7 * 8
        for n in range(1, total + 1):
            c = Cam(full); c.fail_write_at = n; self.assertEqual((c.on(), bytes(c.img) == STOCK), (-7, True), n)
            c.fail_write_at = None; self.assertEqual((c.on(), c.img == image(full)), (0, True), n)
            c.fail_write_at = len(c.writes) + n; core = c.loader(); core.press() if core.state() == "OFF" else None
            self.assertEqual((c.off(), c.img == image(full)), (-7, True), n); c.fail_write_at = None; self.assertEqual((c.off(), bytes(c.img) == STOCK), (0, True), n)
        for n in range(1, total, 5):                               # and nothing can be written any more: never "OFF" over a half-written row
            c = Cam(full); core = c.loader(); c.fail_from = n + 1; self.assertEqual(core.press(), "ERR"); c.fail_from = None
            half = [m for m in range(8) if self.half(c.img, m)]
            self.assertEqual(core.press(), "ERR" if half else "OFF", (n, half))
            if half: self.assertEqual(core.name(), "Encoder: pull the battery")
            else: self.assertEqual(bytes(c.img), STOCK, n)
    @staticmethod
    def half(img, m): return b"".join(bytes(img[va - AV:va - AV + n]) for va, n in sites(m)) not in [b for _, b in G.MODES[m][2]]

    def test_16_lost_and_short_writes(self):
        full = [n - 1 for n in N]
        for n in range(1, 57):
            c = Cam(full); c.lost_at = n; r = c.on(); same = c.img == image(full)
            self.assertTrue((r, bytes(c.img) == STOCK) == (-7, True) or (r == 0 and same), n)   # equal bytes in stock and option: nothing was lost
        c = Cam(full); c.short = True; self.assertEqual((c.on(), c.img == image(full), c.off(), bytes(c.img) == STOCK), (0, True, 0, True))

    def test_11_pro422_on_refuses_us(self):
        menu = P.Cam().submenu()[3]; seen = 0
        for m, (label, dv, opt) in enumerate(menu):
            for o in range(len(opt)):
                img = bytearray(STOCK); self.assertEqual(pro422(img, [o if i == m else 0 for i in range(6)]).on(), 0)
                if bytes(img) == STOCK: continue
                seen += 1; before = bytes(img); c = Cam([1] * 8, img); self.assertEqual((c.on(), c.writes, bytes(img) == before), (-8, [], True), (label, opt[o]))
                self.assertEqual((c.off(), c.writes, bytes(img) == before), (0, [], True))
        self.assertGreaterEqual(seen, 12)

    def test_12_us_on_then_pro422(self):
        for m, o in EACH:
            img = bytearray(STOCK); c = Cam(only(m, o), img); c.on(); before = bytes(img); p = pro422(img); r = p.on()
            if m in SHARED_P422: self.assertEqual((r < 0, p.writes, bytes(img) == before), (True, [], True), (m, o)); p.off(); self.assertEqual(bytes(img), before); c.off()
            else:
                self.assertEqual(r, 0); self.assertEqual((c.off(), p.off()), (0, 0))
            self.assertEqual(bytes(img), STOCK, (m, o))

    def test_13_6k(self):
        for m, o in EACH:
            img = bytearray(STOCK); c = Cam(only(m, o), img); c.on(); before = bytes(img); r = sixk(img, 1)[0]
            if m in SHARED_6K: self.assertEqual((r, bytes(img) == before), (-6, True), (m, o)); c.off()
            else:
                self.assertEqual(r, 0, (m, o)); n = len(c.writes); self.assertEqual(c.off(), 0); self.assertEqual(len(c.writes), n + 7); self.assertEqual(sixk(img, 0)[0], 0)
            self.assertEqual(bytes(img), STOCK, (m, o))
        img = bytearray(STOCK); sixk(img, 1); before = bytes(img); c = Cam([1] * 8, img)
        self.assertEqual((c.on(), c.off(), c.writes, bytes(img) == before), (-8, 0, [], True))

    def test_14_open_gate(self):
        og = load("tog", S / "opengate_7m3/test_opengate_7m3_unicorn.py"); d = 0x035C6000 - og.PA0
        for cyc in (False, True):
            img = bytearray(SIX.with_open_gate(STOCK, power_cycled=cyc)); before = bytes(img); c = Cam([1] * 8, img)
            self.assertEqual((c.on(), c.off(), c.writes, bytes(img) == before), (-8, 0, [], True)); self.assertIn("em_opengate_on 63e0d798", c.log)
        for opts in [only(m, o) for m, o in EACH if o in (1, N[m] - 1)] + [[0] * 8]:
            big = og.up.stock_image()
            for m, o in enumerate(opts):
                if o:
                    b = G.MODES[m][2][o][1]
                    for va, n in sites(m): big[va - AV + d:va - AV + d + n] = b[:n]; b = b[n:]
            before = bytes(big); vm = og.Cam(big); log = vm.run(vm.m["on"], og.cfg("R726")); refused = any(opts[:3])
            self.assertIn("st=refused_not_stock" if refused else " st=ok", log, opts); self.assertEqual(bytes(big) == before, refused)

    def test_15_random_person(self):
        """Presses in MODS for three mods on one memory. Always: what a mod says ON for is in, and with everything OFF every byte is Sony's."""
        for seed in range(int(os.environ.get("SEEDS", 25))):
            r = random.Random(seed); img = bytearray(STOCK); opts = [r.randrange(n) for n in N]; c = Cam(opts, img); p = pro422(img); on = {"e": 0, "p": 0, "6": 0}
            for step in range(24):
                k = r.choice("eep6o")
                if k == "o":
                    m = r.randrange(8); new = list(opts); new[m] = r.randrange(N[m]); c.set_opts8(new); before = bytes(img)
                    if on["e"]: c.cfg()
                    if not on["e"] or bytes(img) != before or not (on["p"] or on["6"]): opts = new
                    else: c.set_opts8(opts)                         # refused: another mod is on; the camera keeps the old option
                elif on[k]: on[k] = int(({"e": c.off, "p": p.off}.get(k) or (lambda: sixk(img, 0)[0]))() != 0)
                else: on[k] = int(({"e": c.on, "p": p.on}.get(k) or (lambda: sixk(img, 1)[0]))() == 0)
                if on["e"]: self.assertEqual([m for m in range(8) if opts[m] and self.half(img, m)], [], (seed, step))
                if on["e"]: self.assertTrue(all(bytes(img[va - AV:va - AV + n]) == bytes(image(opts)[va - AV:va - AV + n]) for m in range(8) if opts[m] for va, n in sites(m)), (seed, step, k))
                if not any(on.values()): self.assertEqual(bytes(img), STOCK, (seed, step))
            for _ in range(2):
                for k, f in (("6", lambda: sixk(img, 0)[0]), ("p", p.off), ("e", c.off)):
                    if on[k]: on[k] = int(f() != 0)
            self.assertEqual((on, bytes(img) == STOCK), ({"e": 0, "p": 0, "6": 0}, True), seed)

Cam.set_opts8 = lambda self, o: self.uc.mem_write(self.bss, bytes(o))      # as the loader: the 8 option bytes only, never the 8 behind them
if __name__ == "__main__": unittest.main(verbosity=2)
