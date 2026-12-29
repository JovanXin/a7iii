#!/usr/bin/env python3
"""rawfilm.py against made-up films on two "cards": every visible pixel of every DNG is compared with the scene it came from.
Super 35 4K (2:1, uneven cut at 4096 bytes), 4K 30p (unequal halves), HD (one half), uncompressed, both half sizes (a small picture); lost frames; a film cut off early; wrong uses."""
import pathlib, re, struct, subprocess, sys, tempfile
import numpy as np
H = pathlib.Path(__file__).resolve().parent; sys.path[:0] = [str(H), str(H.parent / "raw4k")]
import half, rawvideo as rv, rawfilm as rf
from test_half import pack
bad = 0
def ok(n, c, more=""):
    global bad; bad += not c; print("PASS" if c else "FAIL", n, str(more)[:230], flush=True)
def scene(w, h, i, seed=1):                                 # 11-bit codes: slow slopes, a moving edge, fine lines, noise
    yy, xx = np.mgrid[0:h, 0:w]; r = np.random.default_rng(seed + i)
    return np.clip(250 + 700 * xx / w + 180 * np.sin(yy / 41 + i) + 350 * ((xx + 2 * yy + 60 * i) % 512 < 20) + r.normal(0, 5, (h, w)), 0, 2047).astype(np.uint16)
def info(m, a, lines, every=1, end=True, period=41700):
    t = "\nRAW Film 1\nfilm=1 mode=%08x path=9\nkind=%d width=%d height=%d line_bytes=%d offset=%d frame_bytes=%d joined=%d visible_width=%d visible_height=%d left=%d top=%d\nwanted from_line=%d lines=%d every=%d\nsettings 0x1 0x2\n" % (*m, a, lines, every)
    return t + ("result=0 error=0x0 frames=9 lost=0 period_us=%d film_ms=300\ncard slot=1 files=2 kbytes=100000 ms=700 ms_max=90\ncard slot=2 files=1 kbytes=50000 ms=760 ms_max=99\nend\n" % period if end else "")
def make(t, mode, kind, w, h, joined, vw, vh, left, top, lines, groups, every=1, end=True, period=41700, long=False):
    """groups: (card, first number, how many). Writes both cards, returns the scenes in joined coordinates. long: one file per card with a list at its end, card one with a piece of a frame before it."""
    lb = w * {0: 4, 2: 2}.get(kind, 1) // 2; a = 0 if lines == h else (top + (vh - lines) // 2) & ~1; off = 0 if kind in half.KINDS else a * lb & ~4095; fb = (((a + lines) * lb + 4095) & ~4095) - off; L = rf.LEFT_HALF.get(mode, w // 2) if w != joined else w; S = {}
    for card in ("one", "two"): (t / card / "RF0001").mkdir(parents=True); (t / card / "RF0001" / "INFO.TXT").write_text(info((mode, kind, w, h, lb, off, fb, joined, vw, vh, left, top), a, lines, every, end, period).replace(f" every={every}\n", f" every={every}{' long_files=1' * long}\n"))
    files = {}
    for card, first, n in groups:
        b = b""
        for i in range(first, first + n):
            s = S[i] = scene(joined, h, i); st = np.concatenate([s[:, :L], s[:, joined - (w - L):]], 1) if w != joined else s
            whole = rv.craw2_pack(st) if kind == 2 else pack(st >> 1, lambda y, c: (y // 5 + c) % 9)[0] if kind else rv.sony_curve()[st * 2].astype("<u2").tobytes(); whole += bytes(fb + off - len(whole)) if fb + off > len(whole) else b""; b += whole[off:off + fb]
        if long: files.setdefault(card, []).append((first, n, b))
        else: (t / card / "RF0001" / f"F{first:07d}.RAW").write_bytes(b)
    for card, x in files.items():
        end = b"RAWFILM1\nframes=" + ",".join(f"{f}-{f + n - 1}" if n > 1 else str(f) for f, n, _ in x).encode() + b"\nframe_bytes=%d\n" % fb
        (t / card / "RF0001" / f"F{x[0][0]:07d}.RAW").write_bytes(b"".join(b for *_, b in x) + (b"\x55" * 70000 if card == "one" else b"") + end.ljust(4096))
    return S, (a, a + lines)
def dng(p):
    d = p.read_bytes(); T = {}
    for k in range(struct.unpack_from("<H", d, 8)[0]): a, ty, c, v = struct.unpack_from("<HHII", d, 10 + 12 * k); T[a] = (ty, c, v)
    w, h, at = T[256][2], T[257][2], T[273][2]; bits = T[258][2] & 0xFFFF
    if bits == 16: px = np.frombuffer(d, "<u2", w * h, at).reshape(h, w).astype(int)
    else:
        b = np.frombuffer(d, np.uint8, w * h * 3 // 2, at).reshape(h, -1).astype(np.uint16); px = np.empty((h, w), np.uint16); px[:, 0::2] = b[:, 0::3] << 4 | b[:, 1::3] >> 4; px[:, 1::2] = (b[:, 1::3] & 15) << 8 | b[:, 2::3]
        px = np.frombuffer(d, "<u2", T[50712][1], T[50712][2])[px].astype(int)
    return px, struct.unpack_from("<ii", d, T[51044][2])
def run(*a):
    r = subprocess.run([sys.executable, str(H / "rawfilm.py"), *map(str, a)], capture_output=True, text=True); return r.returncode, r.stdout + r.stderr
def case(name, want, S, lines, mode, kind, w, h, joined, vw, vh, left, top, t, lost=(), rate=(24000, 1001), most=64):
    value = (lambda s: half.table(kind)[s >> 1].astype(int)) if kind in half.KINDS else (lambda s: rv.sony_curve()[s * 2].astype(int))
    rc, o = run(t / "one", t / "two", "--out", t / "clip", "--jobs", 2); files = sorted((t / "clip").glob("*.dng")); ok(name + ": runs, one DNG per place", rc == 0 and len(files) == want, o.strip().replace("\n", " | "))
    y0, y1 = max(top, lines[0]), min(top + vh, lines[1]); y0 += y0 % 2; y1 = y0 + (y1 - y0) // 2 * 2; worst, good, size, fps = 0, True, set(), set(); first = min(S)
    for i, f in enumerate(files):
        px, fr = dng(f); src = max(k for k in S if k <= first + i); true = value(S[src][y0:y1, left:left + vw]); size.add(px.shape); fps.add(fr)
        if px.shape != true.shape: good = False; continue
        e = np.abs(px - true); worst = max(worst, int(np.percentile(e, 99)))
        others = [k for k in S if k != src]; good &= all(e.mean() < np.abs(px - value(S[k][y0:y1, left:left + vw])).mean() for k in others)
    ok(name + ": size, rate", size == {(y1 - y0, vw)} and fps == {rate}, (size, fps)); ok(name + ": every place shows the right frame, no seam", good and worst <= most, f"99 % of the pixels within {worst} of 16383")
    x = t / "clip" / "lost_frames.txt"; ok(name + ": lost frames named", (sorted(map(int, re.findall(r"^\d+$", x.read_text(), re.M))) if x.exists() else []) == list(lost))
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d); which = sys.argv[1:] or ["s35", "4k30", "hd", "raw16", "half", "long", "use"]
    if "s35" in which: g = (0x4D, 2, 4352, 2176, 3864, 3840, 2160, 12, 8); S, L = make(d / "a", *g, 1920, [("one", 0, 2), ("two", 2, 1), ("one", 4, 1)]); case("Super 35 2:1 with one lost frame", 5, S, L, *g, d / "a", [3])
    if "4k30" in which: g = (0x13, 2, 5472, 2828, 5024, 5012, 2820, 6, 4); S, L = make(d / "b", *g, 2828, [("one", 0, 1), ("two", 1, 1)], end=False); case("4K 30p whole, cut off early", 2, S, L, *g, d / "b", rate=(30000, 1001))
    if "hd" in which: g = (0x05, 2, 2016, 1136, 2016, 2000, 1124, 6, 6); S, L = make(d / "c", *g, 1136, [("two", 3, 2), ("one", 0, 3)], every=2, period=16700); case("HD, every second frame", 5, S, L, *g, d / "c", rate=(30000, 1001))
    if "raw16" in which: g = (0x1F, 0, 6208, 3392, 6024, 6000, 3376, 12, 8); S, L = make(d / "e", *g, 2500, [("one", 0, 1), ("two", 1, 1)], period=40000); case("full frame uncompressed 2.4:1, 25p", 2, S, L, *g, d / "e", rate=(25, 1))
    if "half" in which:
        for kind, lines, most in ((4, 80, 128), (1, 128, 128)):                       # hard edges cost a few steps; that every number is exact is test_half.py's part
            g = (0x4D, kind, 512, 128, 416, 400, 120, 8, 4); S, L = make(d / f"h{kind}", *g, lines, [("one", 0, 2), ("two", 2, 1), ("one", 4, 1)]); case(f"half size, format {kind}, {lines} lines", 5, S, L, *g, d / f"h{kind}", [3], most=most)
        p = d / "h4"; f = p / "two/RF0001/F0000002.RAW"; b = bytearray(f.read_bytes()); b[40 * 256 + 100] = 0; b[40 * 256 + 103] = 0; f.write_bytes(b); b = bytearray((p / "one/RF0001/F0000000.RAW").read_bytes()); n = len(b) // 2; b[n + 4096:n + 6144] = bytes(2048); (p / "one/RF0001/F0000000.RAW").write_bytes(b)
        rc, o = run(p / "one", p / "two", "--out", p / "hurt"); ok("half size: names the frame with an empty stretch", rc == 0 and re.search(r"ATTENTION: \d of these frames are damaged.*\b1\b", o), o.strip()[-90:])
        for c in ("one", "two"): t = p / c / "RF0001/INFO.TXT"; t.write_text(t.read_text().replace("offset=0 ", "offset=4096 "))
        rc, o = run(p / "one", p / "two", "--out", p / "cut"); ok("half size without its first lines: says why it cannot be read", rc and "without the first lines" in o, o.strip()[-120:])
    if "long" in which:
        g = (0x4D, 4, 512, 128, 416, 400, 120, 8, 4); p = d / "l"; S, L = make(p, *g, 128, [("one", 0, 2), ("two", 2, 1), ("one", 4, 2), ("two", 6, 3), ("one", 9, 1)], long=True); case("long files, a torn frame before the list", 10, S, L, *g, p, [3], most=128)
        f = p / "one/RF0001/F0000000.RAW"; b = f.read_bytes(); n = 512 * 128 // 2
        f.write_bytes(b[:-4096]); rc, o = run(p / "one", p / "two"); ok("long file without its list: says so, numbers nothing wrongly", rc == 0 and "no known place" in o and "4 frames on 2 card(s)" in o, o.strip().replace("\n", " | "))
        f.write_bytes(b.replace(b"frames=0-1,4-5,9", b"frames=0-1,4-x,9")); rc, o = run(p / "one", p / "two"); ok("a list it cannot read: says so", rc and "not understood" in o, o.strip()[-90:])
        f.write_bytes(b.replace(b"frame_bytes=%d" % n, b"frame_bytes=%d" % (n - 4096))); rc, o = run(p / "one", p / "two"); ok("a list for another frame size: says so", rc and "INFO.TXT says" in o, o.strip()[-90:])
        f.write_bytes(b[:3 * n] + b[-4096:]); rc, o = run(p / "one", p / "two"); ok("frames missing before the list: takes only what is there", rc == 0 and "only 3 of its 5 frames" in o and "7 frames on 2 card(s)" in o, o.strip().replace("\n", " | "))
        f.write_bytes((b"RAWFILM1\nframes=\nframe_bytes=%d\n" % n).ljust(4096)); rc, o = run(p / "one", p / "two"); ok("a file without a frame, only its list", rc == 0 and "4 frames on 2 card(s)" in o, o.strip().replace("\n", " | "))
    if "use" in which:
        g = (0x05, 2, 2016, 1136, 2016, 2000, 1124, 6, 6); make(d / "f", *g, 1136, [("one", 0, 1), ("two", 1, 1)]); p = d / "f"
        rc, o = run(p / "one", p / "two"); ok("list only: length, speeds, no files", rc == 0 and "2 frames on 2 card(s)" in o and "slot 1 146 MB/s" in o and not (p / "clip").exists(), o.strip().replace("\n", " | "))
        for c, n in (("one", 2), ("two", 2), ("two", 3)): (p / c / f"RF{n:04d}").mkdir()
        rc, o = run(p / "one", p / "two"); ok("empty folders: said and left out", rc == 0 and "RF0002: empty" in o and "RF0003: empty" in o and "2 frames on 2 card(s)" in o, o.strip().replace("\n", " | "))
        (p / "two/RF0003/F0000000.RAW").write_bytes(b"x" * 9000); rc, o = run(p / "one", p / "two"); ok("a film without INFO.TXT: the others are still listed", rc == 0 and "film 3 cannot be read" in o and "2 frames on 2 card(s)" in o, o.strip().replace("\n", " | "))
        rc, o = run(p / "one", p / "two", "--out", p / "all"); ok("a film that cannot be read: says so before anything is made, names the way out", rc and "INFO.TXT is missing" in o and "--film" in o and not (p / "all").exists(), o.strip().replace("\n", " | "))
        rc, o = run(p / "one", p / "two", "--film", 1, "--out", p / "only1"); ok("--film 1 does not look at the others", rc == 0 and "RF0003" not in o and "film 3" not in o and len(list((p / "only1").glob("*.dng"))) == 2, o.strip().replace("\n", " | "))
        rc, o = run(p / "one", p / "two", "--film", 7); ok("--film with a number that is not there", rc and "film 7 is not here" in o, o.strip())
        i2 = p / "two/RF0001/INFO.TXT"; keep = i2.read_text(); i2.unlink(); rc, o = run(p / "one", p / "two", "--film", 1); ok("INFO.TXT missing on one card: the other card's is used", rc == 0 and "the other card's is used" in o and "2 frames on 2 card(s)" in o, o.strip().replace("\n", " | ")); i2.write_text(keep)
        (p / "two/RF0003/F0000000.RAW").unlink()
        (p / "full").mkdir(); (p / "full" / "x").write_text("x"); rc, o = run(p / "one", "--out", p / "full"); ok("refuses a folder that is not empty", rc and "not empty" in o)
        (p / "two/RF0001/F0000000.RAW").write_bytes((p / "one/RF0001/F0000000.RAW").read_bytes()); rc, o = run(p / "one", p / "two"); ok("refuses a frame that exists twice", rc and "twice" in o, o.strip()[-120:])
        t = (p / "two/RF0001/INFO.TXT"); t.write_text(t.read_text().replace("mode=00000005", "mode=00000007")); rc, o = run(p / "one", p / "two"); ok("refuses cards of two films", rc and "belong together" in o)
        (p / "one/RF0001/INFO.TXT").write_text((p / "one/RF0001/INFO.TXT").read_text().replace("kind=2", "kind=3")); rc, o = run(p / "one", "--out", p / "k3"); ok("a format it does not know: says so", rc and "cannot read it" in o); rc, o = run(p / "nothing"); ok("wrong folder: plain message", rc and "no such folder" in o)
print("failed:", bad); sys.exit(bad)
