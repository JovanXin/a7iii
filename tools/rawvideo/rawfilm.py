#!/usr/bin/env python3
"""rawfilm.py: a RAW film of the mod "RAW Film" from the memory card(s) -> a numbered CinemaDNG clip for DaVinci Resolve.

  rawfilm.py CARD_OR_FOLDER [the other card] --out NEW_FOLDER [--film 1] [--fps 23.976] [--from 0 --count 24] [--whole] [--jobs 3]
  rawfilm.py CARD_OR_FOLDER [the other card]                      only lists the films: size, length, lost frames

The mod writes one film into the folder RF0001 of BOTH cards, so give both cards (or copies of them). Files are only read, never changed.
A RAW file holds up to 512 MB of frames; the last 4 KB name the frames in it. Files without that list (films of the first version) are read too.
Every film gets its own folder of DNGs. Frames the camera lost are replaced by the frame before, so the film keeps its length and stays
in step with the sound of the normal clip; the list of them is printed and stands in lost_frames.txt.

Layout of the files: notes/raw4k.md, "RAW Film ... FILE LAYOUT". HD comes from one half of the chip. In 4K two halves lie side by side and
both hold a strip of the middle (stored width - joined width): it is cut out here. Without --whole only the picture chosen in the mod is kept.
Half size (kinds 1 and 4) is read by half.py; Resolve and Lightroom cannot open those files themselves, the DNGs made here they can.
"""
import argparse, pathlib, re, shutil, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "raw4k")]
import half, rawvideo as rv
from rawtest import LEFT_HALF, KINDS, join, overlap

FPS = {0x05: "59.94", 0x13: "29.97", 0x4C: "29.97", 0x1F: "23.976", 0x4D: "23.976"}   # what Sony set in each sensor mode (NTSC); 25p: --fps 25
RATES = ("23.976", "25", "29.97", "50", "59.94", "100", "119.88")
QUARTERS = {0: 8, 2: 4, 1: 2, 4: 2}                                                   # quarter bytes per pixel of the formats that can be read
NEED = "mode kind width height line_bytes offset frame_bytes joined visible_width visible_height left top".split()


TAIL = 4096                                                                           # a long file ends with this block of text: RAWFILM1, frames=12-18,26-32, frame_bytes=


def contents(path, frame_bytes):
    """The numbers of the frames in a long file, in the order in which they lie there; None = no list at its end. A piece of a frame may lie in front of the list (card full)."""
    size = path.stat().st_size
    if size < TAIL: return None
    with open(path, "rb") as f: f.seek(size - TAIL); t = f.read(TAIL)
    if not t.startswith(b"RAWFILM1\n"): return None
    m = re.fullmatch(r"RAWFILM1\nframes=([\d,-]*)\nframe_bytes=(\d+)\n *", t.decode("latin1"))
    if not m or not re.fullmatch(r"(\d+(-\d+)?(,\d+(-\d+)?)*)?", m[1]): raise SystemExit(f"{path}: the list of frames at its end is not understood")
    if int(m[2]) != frame_bytes: raise SystemExit(f"{path}: made for frames of {m[2]} bytes, INFO.TXT says {frame_bytes}")
    out = []
    for part in filter(None, m[1].split(",")):
        a, b = (int(x) for x in (part.split("-") * 2)[:2])
        if b < a or b - a > size // frame_bytes: raise SystemExit(f"{path}: the list of frames at its end is not understood ({part})")
        out += range(a, b + 1)
    fit = (size - TAIL) // frame_bytes
    if len(out) > fit: print(f"  {path.name}: too short, only {fit} of its {len(out)} frames are there")
    return out[:fit]


class Film:
    def __init__(self, no):
        self.no, self.info, self.frames, self.end, self.cards, self.words, self.speed = no, None, {}, [], [], {}, {}

    def add(self, folder, info_from=None):
        t = (info_from or folder) / "INFO.TXT"
        text = t.read_text(errors="replace"); words = dict(re.findall(r"(\w+)=(\S+)", text)); lack = [k for k in NEED if k not in words]
        if lack: raise SystemExit(f"{t}: not understood, missing {', '.join(lack)}")
        info = {k: int(words[k], 16 if k == "mode" else 10) for k in NEED}
        if self.info and info != self.info: raise SystemExit(f"film {self.no}: the two cards do not belong together ({folder} differs)")
        self.info = info; n = info["frame_bytes"]; self.cards.append(folder); self.end.append(bool(re.search(r"^end\b", text, re.M))); self.words.update(words)
        for slot, kb, ms in re.findall(r"card slot=(\d) files=\d+ kbytes=(\d+) ms=(\d+)", text): self.speed[int(slot)] = int(kb) * 1.024 / max(int(ms), 1)
        for f in sorted(folder.glob("F*.RAW")):
            if not re.fullmatch(r"F\d{7}\.RAW", f.name) or f.name.startswith("._"): continue
            numbers = contents(f, n)
            if numbers is None and words.get("long_files") == "1":
                print(f"  {f.name}: its last block, the list of its frames, is missing (battery out while filming?). {f.stat().st_size // n} frames in it have no known place in the film and are left out"); continue
            if numbers is None:                                               # films of the first version: a file holds frames in a row, the first one is its name
                first, size = int(f.name[1:8]), f.stat().st_size; numbers = range(first, first + size // n)
                if size % n: print(f"  {f.name}: {size % n} bytes at the end are not a whole frame, left out")
            for k, i in enumerate(numbers):
                if i in self.frames: raise SystemExit(f"film {self.no}: frame {i} exists twice ({f} and {self.frames[i][0]})")
                self.frames[i] = (f, k * n)

    def rate(self):
        """Pictures per second: from the frame time the mod measured, else what Sony uses in this sensor mode. every=2 means every second frame was kept."""
        every = int(self.words.get("every", 1)); us = int(self.words.get("period_us", 0)) * every
        if us:
            best = min(RATES, key=lambda r: abs(float(rv.parse_fps(r)) * us / 1e6 - 1))
            if abs(float(rv.parse_fps(best)) * us / 1e6 - 1) < .03: return rv.parse_fps(best)
        return rv.parse_fps(FPS.get(self.info["mode"], "23.976")) / (every if self.info["mode"] in FPS else 1)

    def plan(self):
        """(number to write, frame to take it from) for every place of the film, and the lost numbers."""
        if not self.frames: return [], []
        a, b = min(self.frames), max(self.frames); out, lost, last = [], [], a
        for i in range(a, b + 1):
            if i in self.frames: last = i
            else: lost.append(i)
            out.append(last)
        return out, lost


def films(places, only=None):
    """The films in these folders, and what is wrong with those that cannot be read: one bad film does not hide the others. only = the number of the one film that is wanted."""
    at, out, wrong = {}, {}, {}
    for p in map(pathlib.Path, places):
        if not p.is_dir(): raise SystemExit(f"{p}: no such folder")
        for f in [p] if re.fullmatch(r"RF\d{4}", p.name) else sorted(x for x in p.glob("RF*") if x.is_dir() and re.fullmatch(r"RF\d{4}", x.name)): at.setdefault(int(f.name[2:]), []).append(f)
    for no, folders in sorted(at.items()):
        if only not in (None, no): continue
        has = [f for f in folders if (f / "INFO.TXT").is_file()]; full = [f for f in folders if any(x.name[0] != "." for x in f.glob("F*.RAW"))]
        if not has and not full: print(f"RF{no:04d}: empty, nothing was filmed"); continue
        film = Film(no)
        try:
            if not has: raise SystemExit(f"film {no}: INFO.TXT is missing, without it nobody knows the size of the pictures")
            for f in folders:
                if f not in has and f not in full: continue
                if f not in has: print(f"film {no}: INFO.TXT is missing in {f}, the other card's is used")
                film.add(f, None if f in has else has[0])
            out[no] = film
        except SystemExit as e: wrong[no] = str(e)
    return out, wrong


def picture(film, i, whole=False, over=None):
    """One frame: numbers as stored, their table, joined and cut to what was chosen; and how many blocks are damaged (only half size can tell)."""
    n = film.info; path, at = film.frames[i]; w, lb, kind, bad = n["width"], n["line_bytes"], n["kind"], 0
    if kind not in QUARTERS: raise SystemExit(f"format {kind} ({KINDS.get(kind, '?')}): this tool cannot read it")
    if lb * 4 != w * QUARTERS[kind]: raise SystemExit(f"{lb} bytes a line do not fit {w} pixels in format {kind}")
    if kind in half.KINDS and n["offset"]: raise SystemExit("this half-size film was saved without the first lines of the picture. Each line builds on the ones above it, so nothing can read it.")
    first = -(-n["offset"] // lb); lines = (n["offset"] + n["frame_bytes"]) // lb - first; first, lines = first + first % 2, lines - first % 2        # whole lines, an even first one: the colours stay in step
    lines = min(lines, n["height"] - first) // 2 * 2
    with open(path, "rb") as f: f.seek(at + first * lb - n["offset"]); b = f.read(lines * lb)
    if len(b) < lines * lb: raise SystemExit(f"{path.name}: too short")
    if kind == 2: px, table = rv.craw2_codes(b, w, lines) * 2, rv.sony_curve()                # 11-bit codes, the curve has 4096 steps
    elif kind in half.KINDS: (px, bad), table = half.decode(b, w, lines, lb), half.table(kind)
    else: px, table = np.frombuffer(b, "<u2").reshape(lines, w), None; px = (px >> 2 if px.max() > 16383 else px).astype(np.uint16)
    strip = w - n["joined"] if over is None else over
    if strip: px = join(px, LEFT_HALF.get(n["mode"], w // 2), strip)
    if not whole:
        x, y0, y1 = n["left"], max(n["top"], first), min(n["top"] + n["visible_height"], first + lines); a, k = (int(film.words.get(q, 0)) for q in ("from_line", "lines"))
        if k: y0, y1 = max(y0, a), min(y1, a + k)                                              # half size is saved from line 0, whatever was chosen
        y0 += y0 % 2; px = px[y0 - first:y1 - first, x - x % 2:x - x % 2 + n["visible_width"]]
    return px[:px.shape[0] // 2 * 2, :px.shape[1] // 2 * 2], table, bad


def seam(film, i):
    """Does the strip measured in the picture agree with the one Sony noted? (measured, sure, noted)"""
    n = film.info; strip = n["width"] - n["joined"]
    if not strip: return None
    f = Film(film.no); f.info, f.frames, f.words = dict(n, joined=n["width"]), film.frames, film.words
    px, table, _ = picture(f, i, True); got, sure = overlap(table[px] if table is not None else px, LEFT_HALF.get(n["mode"], n["width"] // 2)); return got, sure, strip


def work(job):
    film, i, src, path, fps, whole = job
    px, table, bad = picture(film, src, whole); d = rv.dng_bytes(rv.Frame(px, table), i, fps)
    with open(path, "wb") as f: f.write(d)
    return len(d), bad


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("places", nargs="+"); a.add_argument("--out"); a.add_argument("--film", type=int); a.add_argument("--fps", type=rv.parse_fps); a.add_argument("--from", dest="start", type=int, default=0)
    a.add_argument("--count", type=int); a.add_argument("--whole", action="store_true", help="everything that was saved, not only the visible picture"); a.add_argument("--jobs", type=int, default=3)
    o = a.parse_args(argv); all_, wrong = films(o.places, o.film)
    if wrong and (not all_ or o.out and o.film is None): raise SystemExit("\n".join(wrong.values()) + ("\nThe other films can be made one by one, with --film and their number" if all_ else ""))
    for no, why in wrong.items(): print(f"film {no} cannot be read: {why}")
    if not all_: raise SystemExit("no film found: a card with a film has a folder RF0001 in its top level" if o.film is None else f"film {o.film} is not here")
    for no, f in sorted(all_.items()):
        n, (plan, lost) = f.info, f.plan(); fps = o.fps or f.rate()
        print(f"film {no}: {len(f.frames)} frames on {len(f.cards)} card(s), {len(plan) / float(fps):.1f} s at {float(fps):.3f} per second, {KINDS.get(n['kind'], '?')}, visible {n['visible_width']} wide"
              + (f", {len(lost)} frame{'s' * (len(lost) > 1)} lost" if lost else ", none lost") + ("" if all(f.end) else ", cut off early (its frames still count)"))
        if f.speed: print("  card speed: " + ", ".join(f"slot {k} {v:.0f} MB/s" for k, v in sorted(f.speed.items())))
        if f.words.get("result", "0") != "0": print(f"  the mod ended it with code {f.words['result']}: see its README")
        if len(lost) > len(plan) // 3: print("  A third or more is missing: is the other card's folder left out?")
    if not o.out: return 0
    pick = [o.film] if o.film is not None else sorted(all_); out = pathlib.Path(o.out)
    if any(p not in all_ for p in pick): raise SystemExit(f"film {o.film} is not here")
    for no in pick:
        f = all_[no]; plan, lost = f.plan(); fps = o.fps or f.rate(); dst = out if len(pick) == 1 else out / f"RF{no:04d}"
        if not plan: print(f"film {no}: no frames"); continue
        if dst.exists() and any(dst.iterdir()): raise SystemExit(f"{dst} is not empty: give a new folder, one folder is one clip")
        dst.mkdir(parents=True, exist_ok=True); part = list(enumerate(plan))[o.start:o.start + o.count if o.count else None]; s = seam(f, plan[len(plan) // 2])
        if s and s[1] >= 1.5 and s[0] != s[2]: print(f"  ATTENTION: the middle strip measures {s[0]} pixels, Sony noted {s[2]}. Look at the middle of the picture.")
        px = picture(f, part[0][1], o.whole)[0]; need = px.size * 1.5 * len(part)
        if shutil.disk_usage(dst).free < need + 2e9: raise SystemExit(f"the disk is too full: {need / 1e9:.1f} GB needed, 2 GB more should stay free")
        jobs = [(f, i, src, str(dst / f"{dst.name}_{i:06d}.dng"), fps, o.whole) for i, src in part]; total, hurt = 0, []
        with ProcessPoolExecutor(max(1, min(o.jobs, 6))) as ex:
            for job, (size, bad) in zip(jobs, ex.map(work, jobs, chunksize=4)): total += size; hurt += [job[1]] if bad else []
        gone = [i for i in lost if part[0][0] <= i - min(f.frames) <= part[-1][0]]
        if gone: (dst / "lost_frames.txt").write_text("Frames the camera lost (the frame before stands in their place):\n" + "\n".join(str(i - min(f.frames)) for i in gone) + "\n")
        print(f"  {len(jobs)} DNG files, {px.shape[1]} x {px.shape[0]}, {total / 1e9:.2f} GB in {dst}" + (f"; {len(gone)} lost frame{'s' * (len(gone) > 1)} filled" if gone else ""))
        if hurt: print(f"  ATTENTION: {len(hurt)} of these frames are damaged, look at them: " + ", ".join(map(str, hurt[:30])) + (" ..." if len(hurt) > 30 else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
