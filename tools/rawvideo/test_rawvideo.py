#!/usr/bin/env python3
"""Tests of rawvideo.py. Every DNG is decoded again by LibRaw (rawpy in .decoder/), which knows nothing of our code.

  re_venv/bin/python tools/rawvideo/test_rawvideo.py [A_REAL_FILE.ARW]     with an ARW: our decoder against LibRaw's, pixel by pixel
"""
import io, os, shutil, struct, sys, tempfile, unittest
from fractions import Fraction
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, ".decoder")]
import rawvideo as rv

try:
    import rawpy
except ImportError:
    rawpy = None
ARW = next((a for a in sys.argv[1:] if a.lower().endswith(".arw")), None)


def picture(w, h, top, seed=1):
    """A scene with everything that breaks a decoder: flat areas, slopes, hard edges, noise, single bright points."""
    r = np.random.default_rng(seed)
    y, x = np.mgrid[0:h, 0:w]
    p = 512 + (top - 512) * (x / w) * (0.4 + 0.6 * y / h)
    p[:, w // 3:w // 3 + 9] = 512
    p[h // 2:h // 2 + 6, :] = top
    p += r.normal(0, 6, p.shape) * (y > h // 4)
    p[r.integers(0, h, 60), r.integers(0, w, 60)] = top
    p[(y % 2 == 0) & (x % 2 == 0)] *= 0.7                      # red darker, blue brighter: a wrong pattern shows at once
    p[(y % 2 == 1) & (x % 2 == 1)] *= 0.9
    return np.clip(np.rint(p), 0, top).astype(np.uint16)


def libraw(data):
    with rawpy.imread(io.BytesIO(data)) as r:
        return dict(px=r.raw_image.copy(), pattern=r.raw_pattern.tolist(), desc=r.color_desc.decode(), black=list(r.black_level_per_channel), white=r.white_level,
                    wb=list(r.camera_whitebalance), matrix=np.array(r.rgb_xyz_matrix)[:3], size=(r.sizes.raw_width, r.sizes.raw_height),
                    rgb=r.postprocess(half_size=True, use_camera_wb=True, no_auto_bright=True, output_bps=16))


def slow_craw2(block):
    """The format written out bit by bit from its description, one block at a time: a second opinion on the fast code."""
    v = int.from_bytes(block, "little")
    big, small, ib, is_ = v & 0x7FF, v >> 11 & 0x7FF, v >> 22 & 15, v >> 26 & 15
    sh = 0
    while sh < 4 and (0x80 << sh) <= big - small: sh += 1
    out, bit = [], 30
    for i in range(16):
        if i == ib: out.append(big)
        elif i == is_: out.append(small)
        else: out.append(min((v >> bit & 0x7F) * (1 << sh) + small, 0x7FF)); bit += 7
    return out


class Formats(unittest.TestCase):
    def test_craw2_same_as_the_slow_reading(self):
        r = np.random.default_rng(3)
        blocks = r.integers(0, 256, (400, 16), np.uint8)
        blocks = blocks[(blocks[:, 2] >> 6 | (blocks[:, 3] & 3) << 2) != (blocks[:, 3] >> 2 & 15)]       # largest and smallest at the same place never happens
        blocks = blocks[:len(blocks) // 4 * 4]
        got = rv.craw2_codes(blocks.tobytes(), 32, len(blocks) // 2)
        for i, b in enumerate(blocks):
            self.assertEqual(got[i // 2, i % 2::2].tolist(), slow_craw2(b.tobytes()))

    def test_craw2_there_and_back(self):
        p = picture(320, 200, 2047)
        back = rv.craw2_codes(rv.craw2_pack(p), 320, 200)
        g = p.reshape(200, 10, 16, 2).astype(int)
        span = g.max(2) - g.min(2)
        step = np.ones_like(span)
        for s in range(4): step = np.where(span >= (0x80 << s), 2 << s, step)
        err = np.abs(back.reshape(200, 10, 16, 2).astype(int) - g).max(2)
        self.assertTrue((err < step).all())
        self.assertTrue((err[span < 0x80] == 0).all())
        flat = np.full((4, 64), 700, np.uint16)
        self.assertTrue((rv.craw2_codes(rv.craw2_pack(flat), 64, 4) == 700).all())

    def test_curve(self):
        c = rv.sony_curve()
        self.assertEqual((c[0], c[2000], c[2600], c[3225], c[3525], c[4095]), (0, 2000, 3200, 5700, 8100, 16383 if 8100 + 570 * 16 > 16383 else 8100 + 570 * 16))
        self.assertTrue((np.diff(c.astype(int)) >= 0).all())

    def test_bits(self):
        for bits in (12, 14):
            p = picture(202, 40, (1 << bits) - 1)
            for pad in (0, 10):
                rows = []
                for line in p:
                    v = 0
                    for i, q in enumerate(line): v |= int(q) << (bits * i)
                    rows.append(v.to_bytes((202 * bits + 7) // 8 + pad, "little"))
                self.assertTrue((rv.unpack_bits(b"".join(rows), 202, 40, bits, len(rows[0])) == p).all(), (bits, pad))


@unittest.skipIf(rawpy is None, "rawpy is not installed in .decoder/")
class Dng(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="rawvideo_test_")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def path(self, *a): return os.path.join(self.dir, *a)

    def clip(self, name):
        d = self.path(name)
        out = []
        for f in sorted(os.listdir(d)):
            with open(os.path.join(d, f), "rb") as h: out.append((f, h.read()))
        return out

    def check(self, dng, want, black, white):
        r = libraw(dng)
        self.assertEqual(r["size"], want.shape[::-1])
        self.assertTrue((r["px"] == want).all(), "pixels")
        self.assertEqual("".join(r["desc"][c] for row in r["pattern"] for c in row).replace("G", "G"), "RGGB")
        self.assertEqual((r["black"], r["white"]), ([black] * 4, white))
        self.assertTrue(np.allclose(r["matrix"], np.array(rv.COLOR).reshape(3, 3) / 1e4, atol=2e-4), r["matrix"])
        return r

    def test_compressed(self):
        w, h, p = 352, 240, [picture(352, 240, 2047, s) for s in range(3)]
        with open(self.path("a.bin"), "wb") as f:
            for q in p: f.write(rv.craw2_pack(q))
        rv.main(["frames", self.path("clip"), self.path("a.bin"), "--width", str(w), "--height", str(h), "--packing", "craw2", "--fps", "23.976", "--min-free-mb", "0"])
        c = self.clip("clip")
        self.assertEqual([n for n, _ in c], ["clip_%06d.dng" % i for i in range(3)])
        table = rv.sony_curve()[np.arange(2048) << 1]
        for (_, d), q in zip(c, p):
            self.check(d, table[rv.craw2_codes(rv.craw2_pack(q), w, h)], 512, rv.WHITE)

    def test_plain_bits(self):
        for bits, packing in ((16, "16"), (14, "14"), (12, "12")):
            top = 16383 if bits == 16 else (1 << bits) - 1
            q = picture(200, 120, top)
            if bits == 16: raw = q.astype("<u2").tobytes()
            else:
                raw = b"".join(sum(int(v) << (bits * i) for i, v in enumerate(line)).to_bytes(200 * bits // 8, "little") for line in q)
            with open(self.path("b.bin"), "wb") as f: f.write(raw + b"rest")
            rv.main(["frames", self.path("c" + packing), self.path("b.bin"), "--width", "200", "--height", "120", "--packing", packing, "--fps", "25", "--black", "256", "--min-free-mb", "0"])
            (_, d), = self.clip("c" + packing)
            self.check(d, q, 256, rv.WHITE if bits == 16 else top)

    def test_tags_and_time(self):
        q = picture(64, 48, 16000)
        d = rv.dng_bytes(rv.Frame(q, None), 24 * 61 + 5, Fraction(24000, 1001))
        t, _ = rv.read_ifd(d, 8, "<")
        g = lambda n: rv.values(d, t, n, "<")
        self.assertEqual(sorted(t), list(t))                                                              # a TIFF wants its tags in order
        self.assertEqual((g(256), g(257), g(258), g(262), g(259)), ([64], [48], [16], [32803], [1]))
        self.assertEqual((g(33422), g(50706), g(51043)), (bytes([0, 1, 1, 2]), bytes([1, 4, 0, 0]), bytes([5, 1, 1, 0, 0, 0, 0, 0])))
        self.assertEqual(g(51044), [Fraction(24000, 1001)])
        self.assertEqual(g(273)[0] % 512, 0)
        self.assertEqual(len(d), g(273)[0] + g(279)[0])

    def test_crop_keeps_the_pattern(self):
        q = picture(240, 200, 16000)
        with open(self.path("c.bin"), "wb") as f: f.write(q.astype("<u2").tobytes())
        rv.main(["frames", self.path("crop"), self.path("c.bin"), "--width", "240", "--height", "200", "--packing", "16", "--crop", "200x112", "--min-free-mb", "0"])
        (_, d), = self.clip("crop")
        self.check(d, q[44:156, 20:220], 512, rv.WHITE)

    def test_probe_file(self):
        w, h, p = 96, 52, [picture(96, 52, 9000, s) for s in range(4)]
        b = struct.pack(rv.RPB_HEAD, rv.RPB_MAGIC, 32, w, h, w * h * 2, 0, 512, 0x9B)
        for i, q in enumerate(p):
            b += struct.pack(rv.RPB_FRAME, b"FRM1", i, 1000 + 40 * i, i & 1, 0xFE413E80, 0, 1, 1 if i != 2 else 0) + q.astype("<u2").tobytes()
        with open(self.path("x.rpb"), "wb") as f: f.write(b + b"half a frame")
        rv.main(["probe", self.path("pc"), self.path("x.rpb"), "--min-free-mb", "0"])
        c = self.clip("pc")
        d0 = c[0][1]; self.assertEqual(rv.values(d0, rv.read_ifd(d0, 8, '<')[0], 51044, '<'), [Fraction(25)])
        self.assertEqual(len(c), 3)                                                                       # frame 2 changed while it was read: left out
        for (_, d), i in zip(c, (0, 1, 3)): self.check(d, p[i], 512, rv.WHITE)
        with open(self.path("y.rpb"), "wb") as f: f.write(b"RPB1" + b"\xff" * 40)
        with self.assertRaises(ValueError): rv.read_rpb(self.path("y.rpb"))

    def test_pattern_and_size_of_a_probe_file(self):
        """What the first real clip may need: another colour order, another width."""
        q = picture(96, 60, 9000, 3); b = struct.pack(rv.RPB_HEAD, rv.RPB_MAGIC, 32, 120, 48, 96 * 60 * 2, 0, 512, 5)      # says 120 x 48, is 96 x 60
        with open(self.path("z.rpb"), "wb") as f: f.write(b + struct.pack(rv.RPB_FRAME, b"FRM1", 0, 0, 0, 0xFE413E80, 0, 1, 1) + q.astype("<u2").tobytes())
        for pattern in ("RGGB", "GRBG", "GBRG", "BGGR"):
            rv.main(["probe", self.path("o" + pattern), self.path("z.rpb"), "--pattern", pattern, "--width", "96", "--black", "600", "--min-free-mb", "0"])
            (_, d), = self.clip("o" + pattern)
            with rawpy.imread(io.BytesIO(d)) as r:
                self.assertEqual("".join(chr(r.color_desc[i]) for i in r.raw_pattern.flatten()), pattern)
                self.assertTrue(np.array_equal(r.raw_image, q)); self.assertEqual(r.black_level_per_channel, [600] * 4)
        with self.assertRaises(SystemExit): rv.main(["probe", self.path("big"), self.path("z.rpb"), "--width", "96", "--height", "61"])

    def test_options_between_folder_and_files(self):
        """The order the help and the README show."""
        q = [picture(64, 48, 9000, s) for s in range(2)]
        for i in (0, 1):
            with open(self.path(f"m{i}.bin"), "wb") as f: f.write(q[i].astype("<u2").tobytes())
        rv.main(["frames", self.path("mixed"), "--fps", "10", "--width", "64", "--height", "48", "--packing", "16", "--min-free-mb", "0", self.path("m0.bin"), self.path("m1.bin")])
        c = self.clip("mixed"); self.assertEqual(len(c), 2)
        for (_, d), p in zip(c, q): self.check(d, p, 512, rv.WHITE)

    def test_never_writes_into_a_full_folder(self):
        os.makedirs(self.path("old")); open(self.path("old", "keep.txt"), "w").close()
        with open(self.path("d.bin"), "wb") as f: f.write(bytes(64 * 48 * 2))
        with self.assertRaises(SystemExit):
            rv.main(["frames", self.path("old"), self.path("d.bin"), "--width", "64", "--height", "48", "--packing", "16"])
        self.assertEqual(os.listdir(self.path("old")), ["keep.txt"])

    @unittest.skipIf(not ARW, "no ARW given")
    def test_real_arw(self):
        fr = rv.read_arw(ARW)
        with rawpy.imread(ARW) as r:
            theirs = r.raw_image.copy()
            self.assertTrue((fr.linear() == theirs).all(), "our decoder and LibRaw's differ in %d pixels" % (fr.linear() != theirs).sum())
            self.assertEqual(list(r.black_level_per_channel), list(fr.black))
            self.assertEqual(set(r.camera_white_level_per_channel), {fr.white})
            m, wb = np.array(r.rgb_xyz_matrix)[:3], r.camera_whitebalance
        self.assertTrue(np.allclose(m, np.array(rv.COLOR).reshape(3, 3) / 1e4, atol=2e-4), "colour matrix: LibRaw has %s" % (m * 1e4).round().tolist())
        self.assertTrue(np.allclose([wb[0] / wb[1], wb[2] / wb[1]], [1 / fr.neutral[0], 1 / fr.neutral[2]], rtol=2e-3), (wb, fr.neutral))
        d = rv.dng_bytes(fr, 0, Fraction(10), fr.crop)
        x, y, w, h = fr.crop
        r = libraw(d)
        self.assertEqual(r["size"], (w, h))
        self.assertTrue((r["px"] == theirs[y:y + h, x:x + w]).all())
        with rawpy.imread(ARW) as a:
            want = a.postprocess(half_size=True, use_camera_wb=True, no_auto_bright=True, output_bps=16)
        print("\nARW %d bytes -> DNG %d bytes; developed picture ARW %s, DNG %s; mean ARW %s, DNG %s" % (
            os.path.getsize(ARW), len(d), want.shape, r["rgb"].shape, want.reshape(-1, 3).mean(0).round(1), r["rgb"].reshape(-1, 3).mean(0).round(1)))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]] + [a for a in sys.argv[1:] if a != ARW], verbosity=1)
