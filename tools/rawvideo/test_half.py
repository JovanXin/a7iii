#!/usr/bin/env python3
"""half.c against a made-up camera: pack() below writes the format in plain Python, straight from the rules in notes/raw10/half_size_format.md and
without a line of half.c. Every mode, levels 0 to 7, plain blocks, odd sizes, damaged data. With real pictures of the mod RAW Test (folder as an argument, or
~/Desktop/rawtest; only read): the middle strip, which the camera stores twice in differently cut blocks, must come out the same both times."""
import pathlib, sys
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); import half

NEXT = (0, 15, 1, 14, 2, 13, 3, 12, 4, 11, 5, 10, 6, 9, 7, 8)                                       # who gets the next spare bit
GREEN = {0: (-1, 1), 2: (1,), 3: (1,), 4: (-1, 1), 5: (-1,), 6: (-1,)}                              # columns to look at, one line up
COLOUR = {2: (2,), 3: (0, 2), 4: (0,), 5: (-2, 0), 6: (-2,), 7: (-4,)}                              # the same for red and blue, two lines up


def guess(m, y, i, line):
    """The number a block expects at pixel i, from finished lines (line(n) = n lines up). None: it expects the coarse step of its left neighbour."""
    green = (y + i) % 2; up = line(1 if green else 2); first = (i + 1) % 2 if green else i % 2; last = first + 14
    look = lambda d: up[first if i + d < first else 2 * last - i - d if i + d > last else i + d]
    if m == 8 or (m == 0 and not green):
        if i > 1: return None
        return up[1 - i] if green else line(2)[i]
    if m == 1:
        if green and i == 15: return (up[12] + up[14] + up[12] + up[14] + 2) >> 2
        a = i - (3 if green else 4); a += max(0, (1 - a) // 2 * 2); return sum(up[j if j <= last else 2 * last - j] for j in range(a, a + 8, 2)) + 2 >> 2
    d = ((-3, -1) if i % 4 > 1 else (-1,)) if green and m == 7 else (GREEN if green else COLOUR)[m]
    return sum(map(look, d)) // len(d)


def pack(x, mode=lambda y, c: 0, seen=None, plain=lambda y, c: False):
    """x: ten-bit numbers, lines x width. Returns the bytes, what a reader has to get back, and how many low bits each pixel lost.
    A block that fits in 64 bits neither with the wanted mode nor with mode 8 becomes a plain block; plain(y, c) asks for one where it is not needed."""
    H, W = x.shape; back, lost, words = np.zeros((H, W), int), np.zeros((H, W), int), np.zeros((H, W // 16), "<u8"); empty = [512] * 16
    for c in range(W // 16):
        Q = M = 0; px = x[:, c * 16:c * 16 + 16].astype(int).tolist(); done = []
        for y in range(H):
            line = lambda n: done[y - n] if y >= n else empty; p = px[y]; r = []; fits = False
            for m in () if plain(y, c) and max(p) > 63 else (mode(y, c), 8):
                g = [guess(m, y, i, line) for i in range(16)]
                for q in range(9):
                    b = "1" + ("1" if q == Q else "0" + format(q if q < Q else q - 1, "03b")) + ("1" if m == M else "0" + format(m if m < M else m - 1, "03b")); s = []
                    for i in range(16):
                        s.append((p[i] >> q) - (p[i - 2] >> q if g[i] is None else g[i] >> q)); k = format((2 * s[i] if s[i] >= 0 else -2 * s[i] - 1) + 1, "b"); b += "0" * (len(k) - 1) + k
                    fits = len(b) <= 64
                    if fits: break
                if fits: break
            if not fits:                                                                            # the plain block: a 0, then the highest bits of every pixel. Nothing is guessed, Q and M stay as they are
                n = [3 if i == 8 else 4 for i in range(16)]; b = "0" + "".join(format(p[i] >> 10 - n[i], f"0{n[i]}b") for i in range(16)); assert len(b) == 64 and "1" in b
                for i in range(16): u = 10 - n[i]; r.append((p[i] >> u << u) + (1 << u - 1) - (1 if b[-1] == "1" else 0)); lost[y, c * 16 + i] = u
                words[y, c] = int(b, 2); done.append(r); back[y, c * 16:c * 16 + 16] = r
                if seen is not None: seen.add("plain")
                continue
            free = spare = 64 - len(b); n = [0] * 16
            for bit in range(q - 1, -1, -1):
                for i in NEXT:
                    if free: b += str(p[i] >> bit & 1); n[i] += 1; free -= 1
            for i in range(16):
                u = q - n[i]; v = p[i] >> u << u
                if u: v += (1 << u - 1) - 1 + (s[i] < 0 or (s[i] == 0 and not spare >> 1 & 1))
                r.append(v); lost[y, c * 16 + i] = u
            words[y, c] = int(b.ljust(64, "0"), 2); done.append(r); back[y, c * 16:c * 16 + 16] = r; Q, M = q, m
            if seen is not None: seen.add((m, q))
    return words.tobytes(), back, lost


def scene(w, h, noise, seed=0, size=1.0):
    y, x = np.mgrid[0:h, 0:w]; r = np.random.default_rng(seed)
    return np.clip(300 + 200 * size * np.sin(x / 37 + y / 90) + 250 * size * ((x + 2 * y) % 97 < 9) + r.normal(0, noise, (h, w)), 0, 1023).astype(int)


def strip(folder, say):
    """Pixels of the doubled strip whose two copies contradict each other, over all half-size pictures found."""
    for f in sorted(folder.glob("RT*K[14].RAW")):
        w, h, over = 4352, 2176, 488
        if f.stat().st_size != w * h // 2: continue
        miss = np.zeros((h, w), np.uint8); px, bad = half.decode(f.read_bytes(), w, h, w // 2, miss); L = slice(w // 2 - over + 8, w // 2 - 8); R = slice(w // 2 + 8, w // 2 + over - 8)
        a, b, u, v = px[:, L].astype(int), px[:, R].astype(int), miss[:, L].astype(int), miss[:, R].astype(int); lo1, lo2 = a >> u << u, b >> v << v
        clash = int(((lo1 > lo2 + (1 << v) - 1) | (lo2 > lo1 + (1 << u) - 1)).sum()); both = (u == 0) & (v == 0)
        say(f"camera picture {f.name}: doubled strip", bad == 0 and clash == 0 and (a == b)[both].all(), f"{a.size} pixels, {clash} contradictions, {int(both.sum())} complete in both copies and all equal; {bad} broken words")


def main():
    fails = 0
    def ok(name, good, more=""):
        nonlocal fails; fails += not good; print("PASS" if good else "FAIL", name, more, flush=True)
    seen = set(); r = np.random.default_rng(5); same = True; near = True; n = 0
    for k, (w, h, noise, size) in enumerate(((256, 60, .6, .3), (256, 60, 3, 1), (256, 60, 9, 1), (256, 60, 30, .8), (128, 40, 90, .5), (16, 90, 4, 1), (48, 1, 4, 1), (32, 2, 4, 1), (32, 3, 4, 1), (128, 40, 0, 0))):
        x = scene(w, h, noise, k, size); m = r.integers(0, 9, (h, w // 16)); hold = r.random((h, w // 16)) < .4
        for y in range(2, h): m[y][hold[y]] = m[y - 1][hold[y]]                                      # sometimes the mode of the block above again
        rare = r.random((h, w // 16)) < (.06 if k % 2 else 0); b, back, lost = pack(x, lambda y, c: int(m[y, c]), seen, lambda y, c: rare[y, c]); miss = np.zeros((h, w), np.uint8); px, bad = half.decode(b, w, h, None, miss)
        same &= bad == 0 and (px == back).all() and (miss == lost).all(); near &= (np.abs(px - x) < (1 << lost)).all(); n += px.size
    ok("made-up pictures: every number as the packer meant it", same and "plain" in seen, f"{n} pixels, {len(seen) - 1} pairs of mode and level, and plain blocks"); ok("never further off than the bits that were left out", near)
    seen.discard("plain"); ok("all nine modes, levels 0 to 6 came up", {a for a, _ in seen} == set(range(9)) and {q for _, q in seen} >= set(range(7)), sorted({q for _, q in seen}))
    w, h = 64, 50; x = scene(w, h, 6, 3); b, back, _ = pack(x, lambda y, c: (y + c) % 9); wide = b"".join(b[y * 32:y * 32 + 32] + b"\xAA" * 24 for y in range(h)); px, bad = half.decode(wide, w, h, 56); ok("longer lines than needed", bad == 0 and (px == back).all())
    k = bytearray(b); k[20 * 32 + 8 + 3] ^= 0x40; px, _ = half.decode(bytes(k), w, h); ok("a flipped bit stays in its own column, from its line down", (px[:20] == back[:20]).all() and (px[:, :16] == back[:, :16]).all() and (px[:, 32:] == back[:, 32:]).all() and (px[20:, 16:32] != back[20:, 16:32]).any())
    half.decode(r.bytes(64 * 200 * 8), 1024, 200); _, bad = half.decode(r.bytes(1024 * 100), 2048, 100); _, zero = half.decode(bytes(1024 * 100), 2048, 100); ok("noise and empty memory: no crash, and it says so", bad > 1000 and zero > 1000, (bad, zero))
    def refuses(*a):
        try: half.decode(*a)
        except ValueError: return True
    ok("refuses wrong sizes", refuses(b"", 64, 1) and refuses(bytes(1000), 40, 2) and refuses(bytes(10000), 64, 10, 16) and refuses(bytes(319), 64, 10))
    t1, t4 = half.table(1).astype(int), half.table(4).astype(int); ok("tables rise, black is 512", (np.diff(t1) > 0).all() and (np.diff(t4) > 0).all() and t1[128] == 512 and abs(t4[32] - 512) <= 2 and t1[-1] < 16384 and t4[-1] < 16384)
    real = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "~/Desktop/rawtest").expanduser()
    if real.is_dir(): strip(real, ok)
    print("failed:", fails); return fails


if __name__ == "__main__":
    sys.exit(main())
