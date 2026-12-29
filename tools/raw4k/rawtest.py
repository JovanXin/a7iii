#!/usr/bin/env python3
"""rawtest.py: what the mod "RAW Test" saved, as pictures and in plain words.

  rawtest.py FOLDER_OR_CARD [more folders, for example the second card] --out FOLDER

Reads RTnnnnTB.TXT and the RTnnnnK?.RAW files beside it (only reads them). For each test it writes a preview (PNG) and a DNG for Lightroom or
Resolve of every picture in a format that can be read (K2 = Sony's normal compressed RAW, K0 = uncompressed, K1 and K4 = half size), and prints which
RAW films the memory cards could keep up with. K3 is left out: it needs more room than K2, and its file holds only the upper half of the picture.

Each picture lies in memory as two halves side by side, one from each half of the chip, and both hold a strip of the middle. The tool finds that
strip by itself and joins the halves.
"""
import argparse, pathlib, re, sys
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "rawvideo"))
import rawvideo as rv, half

LEFT_HALF = {0x13: 2752}                      # pixels of the left half where the halves are not equal (Sony's set-up, simulated)
KINDS = {0: "uncompressed", 1: "half size, with curve", 2: "Sony's normal compressed RAW", 3: "three quarters", 4: "half size, straight"}
BYTES = {0: 2, 1: .5, 2: 1, 3: .75, 4: .5}
MODES = {0x1F: "4K 24p/25p, full frame", 0x89: "4K 24p/25p, full frame", 0x13: "4K 30p", 0x4C: "4K Super 35", 0x4D: "4K Super 35"}
SLOT_AREA = (0x81000000, 0x99000000)          # where Sony keeps its photo RAW slots of 48 MB


def report(path):
    """The text file of the mod: one dictionary per line, its first word under ''."""
    out = []
    for l in path.read_text(errors="replace").splitlines():
        if l.strip(): out.append(dict(x.split("=", 1) for x in l.split() if "=" in x) | {"": l.split()[0], "text": l})
    return out


def reserved(path):
    """Memory in Sony's slot area that somebody holds, from the list the mod saved before it asked for anything."""
    taken = []
    for l in path.read_text(errors="replace").splitlines():
        m = re.search(r"0x([0-9a-f]{8}) 0x([0-9a-f]{8})", l)
        if m:
            a, n = (int(x, 16) for x in m.groups())
            if n and a < SLOT_AREA[1] and a + n > SLOT_AREA[0]: taken.append((max(a, SLOT_AREA[0]), min(a + n, SLOT_AREA[1])))
    free, at = [], SLOT_AREA[0]
    for a, b in sorted(taken):
        if a > at: free.append((at, a))
        at = max(at, b)
    if at < SLOT_AREA[1]: free.append((at, SLOT_AREA[1]))
    return free


def load(path, kind, w, h):
    """Numbers as stored (None: a damaged half-size file), and the table that turns them into the 14-bit scale (None: they are that scale)."""
    if kind in half.KINDS:
        px, bad = half.decode(path.read_bytes(), w, h)
        return (None if bad else px), half.table(kind)
    b = np.fromfile(path, np.uint8, w * h * 2 if kind == 0 else w * h)
    if len(b) < (w * h * 2 if kind == 0 else w * h): raise SystemExit(f"{path.name} is too short: {len(b)} bytes")
    if kind == 2: return rv.craw2_codes(b.tobytes(), w, h) * 2, rv.sony_curve()       # 11-bit codes, the curve has 4096 steps
    px = b.view("<u2").reshape(h, w)
    return (px >> 2 if px.max() > 16383 else px).astype(np.uint16), None


def overlap(lin, left):
    """Pixels that both halves hold, and how sure that is (1 = a guess, 3 and more = clear)."""
    h, w = lin.shape; rows = np.linspace(8, h - 9, 240).astype(int) // 2 * 2; rows = np.concatenate([rows, rows + 1])
    a, b = lin[rows, :left].astype(np.float32), lin[rows, left:].astype(np.float32)
    tab = 48; most = min(left, w - left) // 2 // 2 * 2; score = np.full(most // 2 + 1, np.inf, np.float32)
    t = b[:, 16:16 + tab]                                     # not the very edge: its first pixels may be spoilt
    for i in range(score.size):
        x = left - 2 * i + 16
        if x + tab <= left: score[i] = np.abs(a[:, x:x + tab] - t).mean()
    i = int(score.argmin()); far = np.abs(np.arange(score.size) - i) > 4; rest = score[far & np.isfinite(score)]
    return 2 * i, float(rest.min() / max(score[i], 1e-3)) if rest.size else 1.0


def join(px, left, over):
    cut = over // 4 * 2                                       # the seam goes through the middle of the strip, on an even column
    return np.concatenate([px[:, :left - (over - cut)], px[:, left + cut:]], 1)


def preview(lin, path, wide=1600):
    s = lin.astype(np.float32); h, w = (v // 2 * 2 for v in s.shape); s = np.maximum(s[:h, :w] - rv.BLACK, 0)
    rgb = np.stack([s[0::2, 0::2], (s[0::2, 1::2] + s[1::2, 0::2]) / 2, s[1::2, 1::2]], 2)
    k = max(1, round(rgb.shape[1] / wide)); hh, ww = rgb.shape[0] // k * k, rgb.shape[1] // k * k
    rgb = rgb[:hh, :ww].reshape(hh // k, k, ww // k, k, 3).mean((1, 3)); m = rgb.reshape(-1, 3).mean(0); rgb *= m[1] / np.maximum(m, 1)
    from PIL import Image
    Image.fromarray((np.clip(rgb / max(np.percentile(rgb, 99.5), 1), 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)).save(path)


def films(w, h, speeds):
    """Which films the measured cards could keep up with. speeds: MB/s of slot 1, slot 2, both at once."""
    rows = []
    for fps in (23.976, 29.97):
        for what, lines in (("whole height", h), ("2:1", min(h, w * 1920 // 4352 // 2 * 2)), ("2.39:1", min(h, w * 1606 // 4352 // 2 * 2))):
            for kind in (2, 1):
                need = w * lines * BYTES[kind] * fps / 1e6
                rows.append((fps, what, kind, need, [n for n, v in speeds if v and v >= need * 1.05]))
    return rows


def one(tb, places, out, say=print):
    r = report(tb); no = tb.name[2:6]; head = next(x for x in r if x[""].startswith("mode=")); mode = int(head["mode"], 16); end = [x for x in r if x[""] == "end"]
    say(f"\nTest {no}: camera mode {mode:#x}" + (f" ({MODES[mode]})" if mode in MODES else "")); done = {}
    if end and end[-1]["result"] != "0": say(f"  The test stopped early: error {end[-1]['result']}, code {end[-1]['error']}.")
    find = lambda n: next((p / n for p in places if (p / n).is_file()), None)
    ta = find(f"RT{no}TA.TXT")
    if ta and "0x" in ta.read_text(errors="replace"):
        free = reserved(ta); mb = sum((b - a) // 0x3000000 * 48 for a, b in free); say(f"  Memory free for a film at that moment: {mb} MB in pieces of 48 MB.")
    size = None
    for p in (x for x in r if x[""] == "picture"):
        kind = int(p["kind"])
        if p["result"] != "0": say(f"  K{kind} ({KINDS[kind]}): no picture, error {p['result']}."); continue
        w, h = int(p["width"]), int(p["height"]); size = (w, h); f = find(p["file"])
        if p["saved"] != "0" or not f: say(f"  K{kind} ({KINDS[kind]}): taken in {p['done_ms']} ms, " + ("the file is missing here." if p["saved"] == "0" else f"not saved, error {p['saved']}.")); continue
        if f.stat().st_size != int(p["bytes"]): say(f"  K{kind}: the file has {f.stat().st_size} bytes instead of {p['bytes']}."); continue
        if kind not in (0, 1, 2, 4): say(f"  K{kind} ({KINDS[kind]}): {f.stat().st_size / 1e6:.1f} MB, not read (this kind needs more room than K2, and the file holds only the upper half)."); continue
        px, table = load(f, kind, w, h)
        if px is None: say(f"  K{kind} ({KINDS[kind]}): the file is damaged, no picture made."); continue
        lin = table[px] if table is not None else px; left = LEFT_HALF.get(mode, w // 2)
        over, sure = overlap(lin, left)
        if sure < 1.5: say("  The middle strip could not be found for sure (too little detail in the scene?): halves simply put side by side."); over = 0
        px, lin = join(px, left, over), join(lin, left, over); name = out / f"RT{no}K{kind}"
        preview(lin, name.with_suffix(".png")); name.with_suffix(".dng").write_bytes(rv.dng_bytes(rv.Frame(px, table), 0, rv.parse_fps("23.976")))
        done[kind] = lin; say(f"  K{kind} ({KINDS[kind]}): {px.shape[1]} x {px.shape[0]} after joining (the halves share {over} pixels), darkest {np.percentile(lin, .1):.0f}, brightest {np.percentile(lin, 99.9):.0f} of 16383 -> {name.name}.png, .dng")
    for k in sorted(done):
        if 2 in done and k != 2 and done[k].shape == done[2].shape:
            a, b = (done[x][::4, ::4].astype(np.float32).ravel() for x in (k, 2)); say(f"  K{k} and K2 show the same scene: agreement {np.corrcoef(a, b)[0, 1]:.3f} (1 = the same, the camera stood still).")
    sp = [x for x in r if x[""] == "speed"]; mbs = lambda n, ms: int(n) / max(int(ms), 1) / 1000; speeds = []; single = {}
    for x in sp:
        if "slot" in x and x["result"] == "0": single[x["slot"]] = int(x["bytes"]); speeds.append((f"slot {x['slot']} alone", mbs(x["bytes"], x["ms"])))
        if "slot1_ms" in x and x["text"].count("result=0") == 2 and len(single) == 2: speeds.append(("both slots", mbs(single["1"], x["slot1_ms"]) + mbs(single["2"], x["slot2_ms"])))
    if speeds:
        say("  Card speed: " + ", ".join(f"{n} {v:.0f} MB/s" for n, v in speeds) + ".")
        if size:
            say("  RAW films these cards could keep up with (5 % in reserve):")
            for fps, what, kind, need, ok in films(*size, speeds): say(f"    {fps:.0f}p {what:12s} {KINDS[kind]:30s} {need:4.0f} MB/s: " + (", ".join(ok) if ok else "too much"))
    return dict(mode=mode, pictures=done, speeds=speeds)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("folder", nargs="+"); ap.add_argument("--out", required=True)
    a = ap.parse_args(argv); places = [pathlib.Path(f).expanduser() for f in a.folder]; out = pathlib.Path(a.out).expanduser()
    tests = sorted({p for f in places for p in f.glob("RT[0-9][0-9][0-9][0-9]TB.TXT")})
    if not tests: raise SystemExit("No RT....TB.TXT file there. The mod writes the files into the top folder of the card in slot 1.")
    if out.exists() and any(out.iterdir()): raise SystemExit(f"{out} is not empty: give a new folder")
    out.mkdir(parents=True, exist_ok=True); text = []
    def say(s): print(s); text.append(s)
    res = [one(t, places, out, say) for t in tests]; (out / "report.txt").write_text("\n".join(text) + "\n"); print(f"\nPictures and report: {out}"); return res


if __name__ == "__main__":
    main()
