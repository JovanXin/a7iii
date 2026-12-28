#!/usr/bin/env python3
"""Geometry test for Frame Lab, on the Mac: frame_geom.h is compiled as it is and every list of bars is checked against
sums made here. FW_LIB = folder with viewUnified2.so from firmware 4.04 (for Sony's own picture rectangles).

  test_frame_geom.py            run the checks
  test_frame_geom.py --draw DIR also write preview pictures
"""
import ctypes
import itertools
import math
import os
import pathlib
import struct
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PHI = (1 + math.sqrt(5)) / 2
FINDER, MONITOR, HDMI = 0, 1, 2
P32, P169, MOVIE = 3, 4, 6
TEXT, BOX, LINE, EDGE, DIM = 0, 1, 2, 3, 4
MOST = 120                                               # bars in one repaint
LENSES = [[], [35, 50, 85], [50, 85, 135], [35, 50, 75, 85, 135], ["APS-C"], [35, 50, 75, 85, 135, "APS-C"]]
BASES = [20, 24, 28, 35, 50, 85]
SHAPES = [1, 4 / 5, 5 / 7, 16 / 9, 2.39, 9 / 16]
OFF, GOLDEN, DIAGONALS, CROSS, FINE, SPIRAL = range(6)
SCREENS = [(o, p, 0) for o in (FINDER, MONITOR, HDMI) for p in (P32, P169, MOVIE)] + \
          [(o, MOVIE, g) for o in (FINDER, MONITOR, HDMI) for g in (1, 2)]


class In(ctypes.Structure):
    _fields_ = [("cfg", ctypes.c_uint8 * 8), ("out", ctypes.c_uint8), ("pic", ctypes.c_uint8), ("crop", ctypes.c_uint8),
                ("gate", ctypes.c_uint8), ("focal", ctypes.c_uint16), ("zoom", ctypes.c_uint16)]


class Bar(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int16), ("y", ctypes.c_int16), ("w", ctypes.c_int16), ("h", ctypes.c_int16),
                ("ink", ctypes.c_uint8), ("slanted", ctypes.c_uint8)]


def compile_header():
    tmp = tempfile.mkdtemp(prefix="frame_geom_")
    src, lib = pathlib.Path(tmp, "g.c"), pathlib.Path(tmp, "g.dylib")
    src.write_text(f'#include "{HERE}/frame_geom.h"\nint build(const fg_in *i, fg_bar *b) {{ return fg_build(i, b); }}\n'
                   "int max_bars(void) { return FG_MAX; }\n")
    subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-fno-sanitize-recover=all", "-shared", "-o", lib, src], check=True)
    return ctypes.CDLL(str(lib))


G = compile_header()
CROSSED = [0]
MAX = G.max_bars()
BUF = (Bar * (MAX + 8))()


def bars(lens=0, base=1, shape=0, show=0, turn=0, grid=0, colour=0, strength=2, out=MONITOR, pic=P32, crop=0, gate=0,
         focal=0, zoom=100):
    i = In((ctypes.c_uint8 * 8)(lens, base, shape, show, turn, grid, colour, strength), out, pic, crop, gate, focal, zoom)
    for k in range(MAX, MAX + 8):
        BUF[k].x = 0x55AA - 0x8000
    n = G.build(ctypes.byref(i), BUF)
    assert 0 <= n <= MAX and all(BUF[k].x == 0x55AA - 0x8000 for k in range(MAX, MAX + 8)), "wrote past the list"
    return [(b.x, b.y, b.w, b.h, b.ink, b.slanted) for b in BUF[:n]]


def sony_windows():
    """Sony's own table: 3 outputs x 9 shapes x (x, y, w, h) as doubles."""
    raw = pathlib.Path(os.environ["FW_LIB"], "viewUnified2.so").read_bytes()
    off = 0x74B330                                       # first segment: file offset = address
    return {(o, a): struct.unpack_from("<4d", raw, off + 0x120 * o + 32 * a) for o in range(3) for a in (P32, P169, MOVIE)}


WINDOWS = sony_windows()


def window(out, pic, gate):
    if pic == MOVIE and gate and out != HDMI:
        return WINDOWS[(FINDER if gate == 1 else MONITOR, P32)], 3 / 2
    return WINDOWS[(out, pic)], (3 / 2 if pic == P32 else 16 / 9)


def expected_edges(got, frames, shape):
    """The dark neighbours of the lines, worked out here: outside of a lens frame (4 lines each) and of the shape's two lines, to the
    right of or below a grid line, a slanted line once more. All of a frame or a grid or none of it, and never more than MOST bars."""
    lines, dark = [b for b in got if b[4] == LINE], sum(b[4] == DIM for b in got)
    n, out = sum(b[4] < EDGE for b in got), []
    for i in range(frames):
        x0, y0, w, _ = lines[4 * i][:4]
        h = lines[4 * i + 1][1] + lines[4 * i + 1][3] - y0
        if n + 4 > MOST - dark:
            break
        out += [(x0 - 1, y0 - 1, w + 2, 1), (x0 - 1, y0 + h, w + 2, 1), (x0 - 1, y0, 1, h), (x0 + w, y0, 1, h)]
        n += 4
    a = lines[4 * frames:]
    if shape and n + 2 <= MOST - dark:
        (x, y, w, h), (x2, y2, w2, h2) = a[0][:4], a[1][:4]
        out += [(x - 1, y, 1, h), (x2 + w2, y2, 1, h2)] if h > w else [(x, y - 1, w, 1), (x2, y2 + h2, w2, 1)]
        n += 2
    a = a[2 if shape else 0:]
    if n + len(a) <= MOST - dark:
        out += [b[:4] if b[5] else (b[0] + b[2], b[1], 1, b[3]) if b[3] > b[2] else (b[0], b[1] + b[3], b[2], 1) for b in a]
    return out


def check_edges(got, frames=0, shape=False):
    assert [b[4] for b in got] == sorted(b[4] for b in got), "numbers, boxes, lines, edges, dark outside"
    assert [b[:4] for b in got if b[4] == EDGE] == expected_edges(got, frames, shape), "edges of the lines"
    assert len(got) <= MOST
    return [b for b in got if b[4] != EDGE]


def near(a, b, tol, what):
    assert abs(a - b) <= tol, f"{what}: {a} is not {b} +- {tol}"


def box(b):
    return b[0], b[1], b[0] + b[2], b[1] + b[3]


def meet(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


SEVEN = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "5": "afgcd", "7": "abc", "8": "abcdefg", "A": "abcefg",
         "P": "abefg", "S": "afgcd", "C": "afed", "-": "g"}


def expected_dots(word):
    """The word in seven strokes of 2 pixels, drawn here from the usual names of the strokes."""
    out, x = set(), 0
    for ch in word:
        seg = {"a": (0, 0, 8, 2), "g": (0, 6, 8, 2), "d": (0, 12, 8, 2), "f": (0, 0, 2, 8), "e": (0, 6, 2, 8), "b": (6, 0, 2, 8), "c": (6, 6, 2, 8)}
        for s in SEVEN[ch]:
            sx, sy, w, h = seg[s] if ch != "1" else (0, *seg[s][1:])
            out |= {(x + sx + i, sy + j) for i in range(w) for j in range(h)}
        x += 5 if ch == "1" else 11
    return out, x - 3


def check_lenses(lens, base, focal, zoom, crop, out, pic, gate, strength):
    got = bars(lens=lens, base=base, focal=focal, zoom=zoom, crop=crop, out=out, pic=pic, gate=gate, strength=strength)
    (px, py, pw, ph), _ = window(out, pic, gate)
    t, f = 2 if strength == 4 else 1, (focal / 10 if focal else BASES[base]) * zoom / 100
    want = [(str(m), f / m) for m in LENSES[lens] if m != "APS-C" and m * 0.05 < f < m * 0.985]
    if "APS-C" in LENSES[lens] and pic != MOVIE and not crop and zoom == 100:
        want.append(("APS-C", 3936 / 6000))
    lines, boxes, text, edges = ([b for b in got if b[4] == k] for k in (LINE, BOX, TEXT, EDGE))
    check_edges(got, len(want))
    assert len(edges) == len(lines), "lens lines alone always have their edges"
    assert len(lines) == 4 * len(want) and len(boxes) == len(want) and not any(b[5] for b in got), (len(lines), want)
    frames = []
    for i, (name, s) in enumerate(want):
        part = lines[4 * i:4 * i + 4]
        x0, y0, x1, y1 = (min(b[0] for b in part), min(b[1] for b in part), max(b[0] + b[2] for b in part), max(b[1] + b[3] for b in part))
        near(x1 - x0, pw * s, 1, f"{name}: width"), near(y1 - y0, ph * s, 1, f"{name}: height")
        near((x0 + x1) / 2, px + pw / 2, 0.5, f"{name}: centre"), near((y0 + y1) / 2, py + ph / 2, 0.5, f"{name}: centre")
        dots = {(x, y) for b in part for x in range(b[0], b[0] + b[2]) for y in range(b[1], b[1] + b[3])}
        assert sum(b[2] * b[3] for b in part) == len(dots) == 2 * t * (x1 - x0 + y1 - y0 - 2 * t), "a closed frame, no pixel twice"
        frames.append((x0, y0, x1, y1))
    tags = [box(b) for b in boxes]
    for i, (name, s) in enumerate(want):
        tag, f0 = tags[i], frames[i]
        assert tag[0] >= px and tag[1] >= py and tag[2] <= px + pw and tag[3] <= py + ph, f"{name}: label outside the picture"
        assert any(meet((tag[0] - 8, tag[1] - 8, tag[2] + 8, tag[3] + 8), box(b)) for b in lines[4 * i:4 * i + 4]), f"{name}: label is not at its line"
        assert not any(meet(tag, o) for j, o in enumerate(tags) if j != i), f"{name}: labels overlap"
        crossed = any(meet(tag, box(b)) for b in lines)
        CROSSED[0] += crossed
        assert not crossed or f < 20, f"{name}: a line runs through the label"  # only where the frames are tiny
        assert crossed or not any(meet(box(b), box(e)) for b in text if meet(tag, box(b)) for e in edges), f"{name}: an edge behind the digits"
        dots, width = expected_dots(name)
        mine = [(b[0] + i2 - tag[0] - 2, b[1] + j - tag[1] - 2) for b in text if meet(tag, box(b)) for i2 in range(b[2]) for j in range(b[3])]
        assert len(mine) == len(set(mine)) and set(mine) == dots, f"{name}: wrong strokes"
        assert tag[2] - tag[0] == width + 4 and tag[3] - tag[1] == 18
    return len(got)


def check_shape(shape, show, turn, grid, out, pic, gate, strength):
    got = bars(shape=shape, show=show, turn=turn, grid=grid, out=out, pic=pic, gate=gate, strength=strength)
    (px, py, pw, ph), aspect = window(out, pic, gate)
    t, want = 2 if strength == 4 else 1, SHAPES[shape] if not turn & 1 else 1 / SHAPES[shape]
    on = show and pic != MOVIE
    fw, fh = (pw * min(1, want / aspect), ph * min(1, aspect / want)) if on else (pw, ph)
    fx, fy = px + (pw - fw) / 2, py + (ph - fh) / 2
    pixels = (fw / pw * aspect) / (fh / ph)
    left = check_edges(got, 0, bool(on) and not (fw > pw - 0.5 and fh > ph - 0.5))
    assert sum(b[4] == EDGE for b in got) == sum(b[4] == LINE for b in got), "room for all edges here"
    if on:
        near(pixels, want, 1e-9, "shape")                                     # the test's own sum
    if on:
        side = fw < pw - 0.5
        same = fw > pw - 0.5 and fh > ph - 0.5                                # 16:9 in a 16:9 picture: nothing to mark
        lines, left = ([], left) if same else (left[:2], left[2:])
        for k, b in enumerate(lines):
            assert b[4] == LINE and not b[5]
            edge = (b[0] + b[2] if k == 0 else b[0]) if side else (b[1] + b[3] if k == 0 else b[1])
            near(edge, ((fx, fx + fw) if side else (fy, fy + fh))[k], 0.51, "line of the shape")
            assert (b[2], b[3]) == ((t, round(fh)) if side else (round(fw), t)), b
        if show >= 2 and not same:
            dark, left = left[-2:], left[:-2]
            x0, y0, x1, y1 = (dark[0][0] + dark[0][2], py, dark[1][0], py + ph) if side else (px, dark[0][1] + dark[0][3], px + pw, dark[1][1])
            for v, w in zip((x0, y0, x1, y1), (fx, fy, fx + fw, fy + fh)):
                near(v, w, 0.51, "edge of the dark part")
            assert all(b[4] == DIM and not b[5] for b in dark)
            assert sum(b[2] * b[3] for b in dark) + (x1 - x0) * (y1 - y0) == pw * ph, "dark parts and picture fill the window"
            assert min(b[0] for b in dark) == px and min(b[1] for b in dark) == py
    assert all(b[4] == LINE for b in left), left
    tall = on and want < 1
    if grid in (GOLDEN, CROSS, FINE):
        nx, ny = (4, 6) if tall else (6, 4)
        xs, ys = {GOLDEN: ([1 - 1 / PHI, 1 / PHI],) * 2, CROSS: ([0.5], [0.5]),
                  FINE: ([i / nx for i in range(1, nx)], [i / ny for i in range(1, ny)])}[grid]
        assert len(left) == len(xs) + len(ys)
        for b, v in zip(left, xs):
            near(b[0] + b[2] / 2, fx + fw * v, 0.51, "upright line"), near(b[1], fy, 0.51, "top"), near(b[3], fh, 1, "height")
            assert b[2] == t and not b[5]
        for b, v in zip(left[len(xs):], ys):
            near(b[1] + b[3] / 2, fy + fh * v, 0.51, "level line"), near(b[0], fx, 0.51, "left"), near(b[2], fw, 1, "width")
            assert b[3] == t and not b[5]
    elif grid == DIAGONALS:
        ends = {tuple(round(v / 16, 1) for v in b[:4]) for b in left}
        for want_end in ((fx, fy, fx + fw, fy + fh), (fx, fy + fh, fx + fw, fy)):
            assert any(max(abs(a - b) for a, b in zip(e, want_end)) <= 0.15 for e in ends), (ends, want_end)
        assert len(left) == 2 and all(b[5] for b in left)
    elif grid == SPIRAL:
        check_spiral(left, (fx, fy, fw, fh), turn, tall)
    else:
        assert not left
    return len(got)


def check_spiral(arcs, frame, turn, tall):
    fx, fy, fw, fh = frame
    pts = [(b[0] / 16, b[1] / 16) for b in arcs] + [(arcs[-1][2] / 16, arcs[-1][3] / 16)]
    for a, b in zip(arcs, arcs[1:]):
        assert max(abs(a[2] - b[0]), abs(a[3] - b[1])) <= 1 and a[5] and b[5], "the spiral has a gap"  # 1/16 pixel
    r = 1 / math.sqrt(5) / PHI                                                # the end lies near (0.7236, 0.7236)
    pole = 0.5 + r / 2 * PHI
    u, v = pole, pole
    if turn in (1, 2):
        u = 1 - u
    if turn >= 2:
        v = 1 - v
    end = ((pts[-1][0] - fx) / fw, (pts[-1][1] - fy) / fh)
    near(end[0], u, 0.12, "end of the spiral"), near(end[1], v, 0.12, "end of the spiral")
    assert len(arcs) in (40, 24)
    # It starts in a corner, touches the opposite long side at the golden section, and never leaves the frame.
    start = ((pts[0][0] - fx) / fw, (pts[0][1] - fy) / fh)
    assert all(min(abs(c), abs(1 - c)) < 0.003 for c in start), start
    assert all(fx - 0.6 <= x <= fx + fw + 0.6 and fy - 0.6 <= y <= fy + fh + 0.6 for x, y in pts)
    along = [((x - fx) / fw, (y - fy) / fh) if not tall else ((y - fy) / fh, (x - fx) / fw) for x, y in pts]
    first = 12 if len(arcs) == 40 else 8
    a, b = along[first]                                                          # end of the first quarter circle
    near(min(a, 1 - a), 1 - 1 / PHI, 0.003, "golden section"), near(min(b, 1 - b), 0, 0.003, "touches the side")
    # Every point of a quarter circle is one radius from its centre (measured in the golden rectangle).
    size = 1.0
    k = 0
    for steps in ((12, 9, 7, 5, 4, 3) if len(arcs) == 40 else (8, 6, 5, 3, 2)):
        arc = along[k:k + steps + 1]
        k += steps
        x = [p[0] * PHI for p in arc]
        y = [p[1] for p in arc]
        near(abs(x[0] - x[-1]), size, 0.012, "quarter circle"), near(abs(y[0] - y[-1]), size, 0.012, "quarter circle")
        ok = False
        for cx, cy in ((x[0], y[-1]), (x[-1], y[0])):
            ok |= all(abs(math.hypot(px - cx, py - cy) - size) < 0.012 for px, py in zip(x, y))
        assert ok, "not a circle"
        size /= PHI


def main():
    # 1. Sony's table is the one the header was made from, in the form the text describes
    assert WINDOWS[(MONITOR, P32)] == (0, 0, 640, 428) and WINDOWS[(HDMI, P32)] == (50, 0, 540, 480)
    # 2. lens lines: every option, lens and screen
    n = most_lens = 0
    focal = [0, 80, 140, 160, 200, 240, 280, 300, 340, 344, 345, 350, 400, 490, 495, 500, 550, 600, 700, 735, 740, 840, 850, 1000, 1050, 1329, 1330, 1350, 2000, 6000]
    for (out, pic, gate), f, z, crop, lens in itertools.product(SCREENS, focal, (100, 150, 200, 400), (0, 1), range(6)):
        for base in range(6) if not f else (1,):
            for strength in (2, 4):
                c = check_lenses(lens, base, f, z, crop, out, pic, gate, strength)
                most_lens, n = max(most_lens, c), n + 1
    print(f"lens lines: {n} cases, up to {most_lens} bars; {CROSSED[0]} labels with a line behind them, all with lenses below 20 mm")
    # 3. shapes, dark outside, grids: every option on every screen
    n = most = 0
    for (out, pic, gate), shape, show, turn, grid, strength in itertools.product(SCREENS, range(6), range(6), range(4), range(6), (2, 4)):
        most, n = max(most, check_shape(shape, show, turn, grid, out, pic, gate, strength)), n + 1
    print(f"shapes and grids: {n} cases, up to {most} bars")
    # 4. everything at once
    total = max(len(bars(lens=w, focal=f, shape=s, show=5, turn=t, grid=5, out=o, pic=p)) for f in focal for s in range(6) for t in range(2) for o, p in ((0, 3), (1, 3), (2, 3), (1, 4), (1, 6)) for w in (2, 3, 5))
    tight = 0
    for f, s, t, g, w, thick in itertools.product(focal, range(6), range(4), range(6), (1, 3, 5), (2, 4)):
        for show in (0, 1, 5):
            got = bars(lens=w, focal=f, shape=s, show=show, turn=t, grid=g, strength=thick)
            check_edges(got, len({b[:4] for b in got if b[4] == BOX}), bool(show))
            tight += sum(b[4] == EDGE for b in got) < sum(b[4] == LINE for b in got)
    print(f"edges: each line has its own, all of a frame or a grid or none; {tight} mixes are too full for all of them")
    usual = max(len(bars(lens=1, focal=f)) for f in focal)
    print(f"most bars at once: {total}; lens lines as set at first: up to {usual}")
    assert total <= 120
    crowded = bars(lens=5, focal=240, show=5, shape=1, grid=5)
    (px, py, pw, ph), _ = window(MONITOR, P32, 0)
    fw = pw * (4 / 5) / 1.5
    check_spiral([b for b in crowded if b[5]], (px + (pw - fw) / 2, py, fw, ph), 0, True)
    assert sum(b[5] for b in crowded) == 24
    # 5. unknown modes draw nothing
    for o, p in ((3, P32), (5, P32), (1, 0), (1, 1), (1, 2), (1, 5), (1, 7), (255, 255)):
        assert bars(lens=5, show=5, grid=5, out=o, pic=p) == [], (o, p)
    print("unknown screens: nothing drawn")
    if "--draw" in sys.argv:
        draw(pathlib.Path(sys.argv[sys.argv.index("--draw") + 1]))
    print("all geometry checks passed")


def draw(folder):
    from PIL import Image, ImageDraw
    folder.mkdir(parents=True, exist_ok=True)

    def shot(**o):
        im = Image.new("RGB", (640, 480), (0, 0, 0))
        (px, py, pw, ph), _ = window(o.get("out", MONITOR), o.get("pic", P32), o.get("gate", 0))
        d = ImageDraw.Draw(im)
        for y in range(int(ph)):
            d.line((px, py + y, px + pw - 1, py + y), fill=(70 + y // 5, 100 + y // 6, 130 - y // 8))
        base = im.copy()
        done = Image.new("L", im.size, 0)                                     # "underneath": a pixel keeps its first bar
        a = {TEXT: 0.8, BOX: 0.4, EDGE: [5, 8, 11, 15, 15][o.get("strength", 2)] / 15, LINE: [5, 8, 11, 15, 15][o.get("strength", 2)] / 15, DIM: [0, 0, 4, 8, 11, 15][o.get("show", 0)] / 15}
        px_out, px_in, keep = im.load(), base.load(), done.load()
        for x, y, w, h, ink, slanted in bars(**o):
            if slanted:
                m = Image.new("L", im.size, 0)
                ImageDraw.Draw(m).line((x / 16, y / 16, w / 16, h / 16), fill=255, width=(2 if o.get("strength") == 4 else 1) + 2 * (ink == EDGE))
                dots = [(i % 640, i // 640) for i, v in enumerate(m.tobytes()) if v]
            else:
                dots = [(i, j) for j in range(y, y + h) for i in range(x, x + w)]
            for p in dots:
                if 0 <= p[0] < 640 and 0 <= p[1] < 480 and not keep[p]:
                    c = 255 if ink in (TEXT, LINE) else 0
                    px_out[p] = tuple(int(v * (1 - a[ink]) + c * a[ink]) for v in px_in[p])
                    keep[p] = 1
        return im

    def sheet(name, shots, across=3):
        rows = (len(shots) + across - 1) // across
        im = Image.new("RGB", (across * 650, rows * 490), (40, 0, 40))
        for i, o in enumerate(shots):
            im.paste(shot(**o), (i % across * 650, i // across * 490))
        im.save(folder / f"{name}.png")

    sheet("lens", [dict(lens=5, focal=f) for f in (160, 200, 240, 280, 350, 400, 500, 700, 850)])
    sheet("lens_default", [dict(lens=1, focal=f) for f in (200, 240, 280, 350, 500, 700)])
    sheet("lens_screens", [dict(lens=5, focal=240, out=o, pic=p) for o in (0, 1, 2) for p in (3, 4, 6)])
    sheet("shapes", [dict(shape=s, show=3) for s in range(6)] + [dict(shape=s, show=3, turn=1) for s in range(6)])
    sheet("grids", [dict(grid=g) for g in range(1, 6)] + [dict(grid=5, turn=t) for t in (1, 2, 3)] + [dict(grid=g, shape=1, show=3) for g in range(1, 6)] + [dict(grid=5, shape=1, show=3, turn=2)] + [dict(grid=5, shape=1, show=3, turn=1)])
    sheet("all", [dict(lens=5, focal=240, shape=1, show=3, grid=5), dict(lens=1, focal=240, shape=3, show=4, grid=1, strength=4)], 2)
    print("previews in", folder)


if __name__ == "__main__":
    main()
