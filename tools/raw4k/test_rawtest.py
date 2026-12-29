#!/usr/bin/env python3
"""rawtest.py on made-up pictures, with the text files the finished mod itself wrote in the simulated camera. Parts: test_rawtest.py [mode hex ...]"""
import os, pathlib, sys, tempfile
import numpy as np
modes = [int(a, 16) for a in sys.argv[1:]] or [0x4C, 0x13]; sys.argv = sys.argv[:1]
LAB = pathlib.Path(__file__).resolve().parents[2]; sys.path[:0] = [str(LAB / "dev/src/raw_test"), str(LAB / "tools/raw4k")]
import test_raw_test_unicorn as T, rawtest as rt
rv = rt.rv; SIZE = {0x1F: (6208, 3392, 128), 0x13: (5472, 2828, 416), 0x4C: (4352, 2176, 448), 0x46: (2496, 1136, 96)}; bad = 0


def ok(n, c, more=""):
    global bad
    bad += not c; print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {more}"))


def scene(w, h, rng, detail=1.0):
    """A Bayer picture on the 14-bit scale: soft shapes, fine texture, three colours, noise."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32); g = 2500 + 1500 * np.sin(x / 210 + np.sin(y / 170)) + detail * (900 * np.sin(x / 9.1 + y / 14.3) + rng.normal(0, 260, (h // 8 + 1, w // 8 + 1)).astype(np.float32).repeat(8, 0).repeat(8, 1)[:h, :w])
    g = np.maximum(g, 60); g[0::2, 0::2] *= .55; g[1::2, 1::2] *= .7; return np.clip(g + rng.normal(0, 12, (h, w)) + rv.BLACK, 0, 16383).astype(np.uint16)


def pack(px, kind):
    if kind == 0: return px.astype("<u2").tobytes()
    curve = rv.sony_curve()[::2]; codes = np.searchsorted(curve, px).clip(0, 2047); codes = np.where((codes > 0) & (np.abs(curve[codes - 1].astype(int) - px) < np.abs(curve[codes].astype(int) - px)), codes - 1, codes); return rv.craw2_pack(codes)


def run(mode, detail=1.0, cards=(1, 2), broken=None):
    w, h, over = SIZE[mode]; left = rt.LEFT_HALF.get(mode, w // 2); full = scene(w - over, h, np.random.default_rng(mode), detail)
    stored = np.concatenate([full[:, :left], full[:, left - over:]], 1); assert stored.shape == (h, w)
    c = T.Cam((0, 0), mode=mode, size=(w, h), cards=cards).on(); assert c.until(lambda: c.tag("rt_end"), 60000); c.go(50); files = dict(c.files); c.off()
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d); (d / "card").mkdir()
        for n, v in files.items():
            if n[1:3] != ":/" : continue
            b = v if isinstance(v, bytes) else (pack(stored, v[0][1]) if v[0][1] in (0, 2) else b"\0" * v[1]); b = b if broken != n[3:] else b[:1000]; (d / "card" / n[3:]).write_bytes(b)
        size = {p.name: p.stat().st_size for p in (d / "card").iterdir()}; r = rt.main([str(d / "card"), "--out", str(d / "out")])[0]; made = sorted(p.name for p in (d / "out").iterdir()); text = (d / "out/report.txt").read_text()
        ok("the card's files are untouched", size == {p.name: p.stat().st_size for p in (d / "card").iterdir()})
    return full, r, made, text


for m in modes:
    full, r, made, text = run(m)
    ok(f"mode {m:#x}: both good pictures are written, the empty half-size files are called damaged", made == ["RT0001K0.dng", "RT0001K0.png", "RT0001K2.dng", "RT0001K2.png", "report.txt"] and text.count("damaged, no picture") == 2, made)
    if 0 in r["pictures"]:
        ok("   uncompressed: every pixel right, the seam included", r["pictures"][0].shape == full.shape and np.array_equal(r["pictures"][0], full), r["pictures"][0].shape)
    if 2 in r["pictures"]:
        e = np.abs(r["pictures"][2].astype(int) - full) if r["pictures"][2].shape == full.shape else np.array([9999]); ok(f"   compressed: right size, off by {np.median(e):.0f} in the middle, {np.percentile(e, 99):.0f} at the 99 % mark of 16383", np.percentile(e, 99) < 80, e.max())
    ok("   card speed 148, 68 and 216", [round(v) for _, v in r["speeds"]] == [148, 68, 216], r["speeds"])
if 0x4C in modes:
    ok("films: 24p 2:1 in the normal format needs both cards, the half size fits on slot 1", all(any(a in l and b in l and c in l and l.rstrip().endswith(e) for l in text.splitlines()) for a, b, c, e in (("24p", "2:1", "normal", "both slots"), ("24p", "whole height", "half size", "slot 1 alone, both slots"))) if m == 0x4C else True, text)
    full, r, made, text = run(0x4C, detail=0.0, cards=(1,)); ok("one card, soft scene: no crash, one speed", len(r["speeds"]) == 1, r["speeds"])
    full, r, made, text = run(0x4C, broken="RT0001K2.RAW"); ok("a file cut short is named, the rest goes on", "K2: the file has 1000 bytes" in text and "RT0001K0.png" in made, text)
real = pathlib.Path("~/Desktop/rawtest").expanduser()                         # the owner's first pictures from the real camera, only read
if 0x4C in modes and (real / "RT0006TB.TXT").is_file():
    with tempfile.TemporaryDirectory() as d:
        r = rt.main([str(real), "--out", d + "/out"]); p = r[-1]["pictures"]; s = {k: v[::4, ::4].astype(float).ravel() for k, v in p.items()}
        ok("real files: kinds 0, 1, 2 and 4 show the same scene", sorted(p) == [0, 1, 2, 4] and all(v.shape == (2176, 3864) for v in p.values()) and min(np.corrcoef(s[k], s[2])[0, 1] for k in s) > 0.98 and max(abs(np.median(s[k]) - np.median(s[2])) for k in s) < 12, {k: v.shape for k, v in p.items()})
print("failed:", bad); sys.exit(bool(bad))
