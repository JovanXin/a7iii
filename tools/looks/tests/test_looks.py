"""Tests of the whole tool: table, cube reader, fit, pack, commands. No camera, nothing outside a temporary folder is written.

  .venv/bin/python -B -m unittest discover -s tests          in tools/looks
  LOOKS_PACKS="folder folder ..." in front of it             also tests the Film Sims 3D in these packs
"""
import contextlib
import io
import os
import struct
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from camlooks import cube as cubes, fit, main, model, pack, table  # noqa: E402
from camlooks.colour import colour_error, gamut_matrix, slog3, slog3_inverse  # noqa: E402
from camlooks.talk import Stop  # noqa: E402

FOLDERS = [*sorted((HERE.parents[3] / "experimental").glob("*")), *map(Path, os.environ.get("LOOKS_PACKS", "").split())]


def _packs():
    """One pack for every build of Film Sims 3D found."""
    found = {}
    for folder in FOLDERS:
        if (folder / "MLV2.TAR").is_file() and not pack.ours(folder):
            try:
                base = pack.Base(folder)
            except Stop:
                continue
            if pack.known(base):
                found.setdefault(pack.sha(base.mod), base)
    return found


PACKS = _packs()


# ------------------------------------------------------------------ looks to test with

def luma(v):
    return (v @ [0.2126, 0.7152, 0.0722])[..., None]


def identity(v):
    return v


def warm(v):
    return np.clip(v * [1.06, 1.0, 0.88] + [0.01, 0.0, -0.005], 0, 1)


def bleach(v):
    grey = luma(v)
    mixed = grey + 0.45 * (v - grey)
    return np.clip(0.5 + 1.35 * (mixed - 0.5), 0, 1)


def teal_orange(v):
    grey = luma(v)
    shift = (1 - grey) * np.array([-0.05, 0.01, 0.05]) + grey * np.array([0.05, 0.0, -0.06])
    return np.clip(grey + 1.15 * (v - grey) + shift, 0, 1)


def slog3_grade(code):
    """S-Log3 / S-Gamut3.Cine to Rec.709 with a soft S-shaped contrast."""
    light = np.maximum(slog3_inverse(code) @ gamut_matrix("S-Gamut3.Cine", "Rec.709").T, -0.009)
    t = np.clip((slog3(light) - 0.0929) / (0.80 - 0.0929), 0, 1)
    return t ** 1.25 / (t ** 1.25 + 0.62 * (1 - t) ** 1.25)


def to_linear(v):
    """Ends far above a screen's white, like the files for HDR and linear light."""
    return 40 * v ** 2.4


def green_becomes_red(v):
    """Something no small table can hold: only greens in a narrow range turn red."""
    out = v.copy()
    green = (v[..., 1] - np.maximum(v[..., 0], v[..., 2])) > 0.12
    out[green] = v[green][:, [1, 0, 2]]
    return out


def make(function, size=33, name="look"):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / f"{name}.cube"
        cubes.write(path, function, size, name)
        return cubes.read(path)


@unittest.skipUnless(PACKS, "no pack with a known Film Sims 3D here")
class Table(unittest.TestCase):
    def test_every_build_comes_out_bit_for_bit_the_same(self):
        for base in PACKS.values():
            with self.subTest(base.folder.name):
                mod = table.Mod(base.mod)
                self.assertEqual(mod.build(), base.mod)
                self.assertEqual(len({look.name for look in mod.looks}), 55)       # 56 looks; Eterna is there twice

    def test_a_new_look_changes_only_its_place_and_the_checksums(self):
        for base in PACKS.values():
            with self.subTest(base.folder.name):
                mod = table.Mod(base.mod)
                mod.looks[28] = fit.fit(make(warm), "rec709").look("My Look", "my-look")
                new = mod.build()
                table.verify(new)
                differ = {k for k in range(len(new)) if new[k] != base.mod[k]}
                start = list(mod.places())[28]
                end = mod.at + table.HEAD + table.COUNT * table.SIZE
                allowed = {*range(48, 52), *range(start, start + table.SIZE), *range(end, end + 4)}
                self.assertTrue(differ and differ <= allowed)
                self.assertEqual(table.Look.unpack(new[start:start + table.SIZE]).name, "My Look")

    def test_putting_the_old_look_back_gives_the_old_file(self):
        base = next(iter(PACKS.values()))
        mod = table.Mod(base.mod)
        old, mod.looks[5] = mod.looks[5], mod.looks[5].renamed("own-x", "X")
        self.assertNotEqual(mod.build(), base.mod)
        mod.looks[5] = old
        self.assertEqual(mod.build(), base.mod)

    def test_unknown_files_are_refused(self):
        raw = bytearray(next(iter(PACKS.values())).mod)
        raw[-1] ^= 1
        with self.assertRaisesRegex(Stop, "not the version the tool knows"):
            table.Mod(bytes(raw))

    def test_damage_is_noticed_on_every_level(self):
        raw = next(iter(PACKS.values())).mod
        mod = table.Mod(raw)
        for at, what in ((mod.at + 100, "look"), (mod.at + 4 + 8, "table"), (mod.at - 40, "mod")):
            broken = bytearray(raw)
            broken[at] ^= 1
            with self.subTest(what), self.assertRaisesRegex(ValueError, "wrong checksum"):
                table.verify(bytes(broken))

    def test_numbers_the_camera_cannot_take_are_refused(self):
        look = table.Mod(next(iter(PACKS.values())).mod).looks[0]
        big = look.delta.copy()
        big[0, 0, 0, 0] = 64
        falling = look.live_curve.copy()
        falling[50] = falling[49] - 1
        for parts in ({"delta": big}, {"live_curve": falling}, {"photo_colour": np.full(8, -1)}, {"live_matrix": np.full((3, 3), 40000)}):
            with self.subTest(next(iter(parts))), self.assertRaises(ValueError):
                look.renamed("x", "x", **parts).pack()

    def test_names(self):
        self.assertEqual(table.clean_name("  Sömmer   Glut  "), "Sommer Glut")
        self.assertEqual(len(table.clean_name("abcdefghij" * 4)), 25)
        self.assertEqual(table.clean_name("日本"), "")


class Reader(unittest.TestCase):
    def read(self, text, name="t.cube"):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / name
            path.write_bytes(text if isinstance(text, bytes) else text.encode())
            return cubes.read(path)

    def test_the_usual_sizes(self):
        v = np.random.default_rng(1).random((500, 3))
        for size in (17, 33, 65):
            with self.subTest(size):
                cube = make(warm, size)
                self.assertEqual(cube.size, size)
                self.assertLess(np.abs(cube.sample(v) - warm(v)).max(), 0.02)
        lopsided = make(lambda v: np.stack([v[:, 0], v[:, 1] ** 2, v[:, 2] * 0.5], -1))       # mixed-up channels would show here
        np.testing.assert_allclose(lopsided.sample(np.array([1.0, 0.5, 0.25])), [1, 0.25, 0.125], atol=1e-3)

    def test_other_ways_to_write_the_same(self):
        rows = [f"{r} {g} {b}" for b in (0, 1) for g in (0, 1) for r in (0, 1)]
        plain = "LUT_3D_SIZE 2\n" + "\n".join(rows)
        for name, text in {"windows": plain.replace("\n", "\r\n"), "byte order mark": b"\xef\xbb\xbf" + plain.encode(),
                           "comments": "# made by hand\n\nTITLE \"A B\"\nBMD_TITLE x\n" + plain + "\n\n",
                           "range": "DOMAIN_MIN 0 0 0\nDOMAIN_MAX 1.0 1.0 1.0\n" + plain, "exponents": "LUT_3D_SIZE 2\n" + "\n".join(rows).replace("1", "1.0E+00"),
                           "resolve range": plain.replace("LUT_3D_SIZE 2", "LUT_3D_SIZE 2\nLUT_3D_INPUT_RANGE 0.0 1.0")}.items():
            with self.subTest(name):
                np.testing.assert_allclose(self.read(text).sample(np.array([0.2, 0.5, 0.9])), [0.2, 0.5, 0.9])

    def test_curve_only_and_curve_with_table(self):
        curve = "LUT_1D_SIZE 3\n0 0 0\n0.25 0.5 0.5\n1 1 1\n"
        np.testing.assert_allclose(self.read(curve).sample(np.array([0.5, 0.5, 0.25])), [0.25, 0.5, 0.25])
        both = ("LUT_1D_SIZE 3\nLUT_1D_INPUT_RANGE 0 2\nLUT_3D_SIZE 2\n0 0 0\n0.5 0.5 0.5\n1 1 1\n"
                + "\n".join(f"{1 - r} {g} {b}" for b in (0, 1) for g in (0, 1) for r in (0, 1)))
        np.testing.assert_allclose(self.read(both).sample(np.array([0.5, 1.0, 2.0])), [0.75, 0.5, 1.0])
        self.assertEqual((self.read(both).range, self.read(curve).range), ((0, 2), (0, 1)))

    def test_damaged_files_are_explained(self):
        good = "LUT_3D_SIZE 2\n" + "0 0 0\n" * 8
        for text, words in ((good + "0 0 0\n", "holds 9 colours but should hold 8"), (good[:-6], "holds 7 colours but should hold 8"),
                            (good.replace("0 0 0", "0 x 0", 1), "line 2 .* should hold 3 numbers"),
                            (good.replace("0 0 0", "0 nan 0", 1), "line 2 .* should hold 3 numbers"),
                            (good.replace("0 0 0", "0 0", 1), "line 2 .* should hold 3 numbers"),
                            ("LUT_3D_SIZE 1\n0 0 0\n", "impossible size"), ("0 0 0\n", "does not say how large"), ("", "does not say how large"),
                            ("<html>\n", "Is it really a .cube"), ("DOMAIN_MIN 1 1 1\n" + good, "ends before it starts")):
            with self.subTest(words), self.assertRaisesRegex(Stop, words):
                self.read(text)
        with self.assertRaisesRegex(Stop, "not a .cube file"):
            self.read(good, "look.3dl")
        with self.assertRaisesRegex(Stop, "there is no file"):
            cubes.read("/nowhere/x.cube")

    def test_what_a_cube_is_made_for(self):
        for name, function, expected in (("look", identity, "rec709"), ("look", warm, "rec709"), ("look", bleach, "rec709"),
                                         ("look", teal_orange, "rec709"), ("look", slog3_grade, "slog3"), ("My SLog3 look", identity, "slog3"),
                                         ("S-Log3_S-Gamut3.Cine_to_709", identity, "slog3"), ("LogC to Rec709", slog3_grade, "other"),
                                         ("Kodak 2383 D65", slog3_grade, "other"), ("Rec709_to_SLog3", identity, "other"),
                                         ("custom log 3D Log", warm, "rec709"), ("look", to_linear, "other")):
            with self.subTest(name=name, function=function.__name__):
                self.assertEqual(cubes.expects(make(function, name=name))[0], expected)
        self.assertEqual(cubes.gamut(make(identity, 9, "SLog3 SGamut3 to 709")), "S-Gamut3")
        self.assertEqual(cubes.gamut(make(identity, 9, "SLog3 SGamut3.Cine to 709")), "S-Gamut3.Cine")


class Fit(unittest.TestCase):
    LIMITS = {  # look: (average, 95 %) for photos, then for movies
        identity: ("rec709", (0.3, 0.8), (1.0, 2.5)), warm: ("rec709", (0.6, 1.5), (1.2, 3.0)), bleach: ("rec709", (0.7, 1.7), (1.3, 3.5)),
        teal_orange: ("rec709", (0.7, 1.5), (1.4, 3.8)), slog3_grade: ("slog3", (0.5, 1.5), (0.5, 1.5))}

    def test_typical_looks_come_close(self):
        for function, (kind, *limits) in self.LIMITS.items():
            result = fit.fit(make(function), kind)
            for (side, e), (mean, p95) in zip(result.error.items(), limits):
                with self.subTest(look=function.__name__, side=side):
                    self.assertLess(e.mean(), mean)
                    self.assertLess(np.percentile(e, 95), p95)
            self.assertLess(fit.verdict(result)[0], 2)

    def test_the_error_counts_for_the_bytes_that_go_to_the_camera(self):
        """The same error again, worked out from the finished 2604 bytes only."""
        result = fit.fit(make(teal_orange), "rec709")
        look = table.Look.unpack(result.look("T", "t").pack())
        values, target, *_ = result.scene.samples(np.random.default_rng(1), 6000)
        v = model.curve(result.scene.light(values, "photo"), look.photo_curve, look.photo_spacing)
        e = colour_error(model.finish(v, look.photo_colour, look.delta, model.JPEG), target)
        np.testing.assert_allclose(e, result.error["photo"])

    def test_a_look_that_does_not_fit_is_called_so(self):
        level, words = fit.verdict(fit.fit(make(green_becomes_red), "rec709"))
        self.assertGreaterEqual(level, 2)
        self.assertRegex(words, "NOT the same|only roughly")

    def test_an_identity_leaves_the_greys_alone(self):
        result = fit.fit(make(identity), "rec709")
        grey = np.repeat(np.linspace(0, 1, 50)[:, None], 3, 1)
        self.assertLess(np.abs(result.camera(model.standard_undo(grey), "photo") - grey).max(), 0.01)

    def test_slog3_middle_grey_is_where_the_cube_puts_it(self):
        cube = make(slog3_grade)
        result = fit.fit(cube, "slog3")
        grey = np.full((1, 3), 0.18)
        for side in ("profile", "live"):
            np.testing.assert_allclose(result.camera(grey, side), cube.sample(slog3(grey)), atol=0.01)


@unittest.skipUnless(PACKS, "no pack with a known Film Sims 3D here")
class Commands(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        for name, function in (("One", warm), ("Two", bleach), ("Three SLog3", slog3_grade)):
            cubes.write(self.dir / f"{name}.cube", function, 17, name)
        self.base = next(iter(PACKS.values()))
        self.out, self.state = self.dir / "pack", self.dir / "state"

    def tearDown(self):
        self.temp.cleanup()

    def run_tool(self, *words, base=None):
        argv = [str(self.dir / w) if w.endswith(".cube") else w for w in words]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main.main([*argv, "--out", str(self.out), "--state", str(self.state), "--base", str((base or self.base).folder)])
        return code, out.getvalue() + err.getvalue()

    def looks(self):
        """The names in the finished pack, read with nothing but the layout of the file."""
        base = pack.Base(self.out)
        at = base.mod.index(b"ZPLOOK01") + 24
        return [base.mod[p + 32:p + 96].split(b"\0")[0].decode() for p in range(at, at + 56 * 2604, 2604)]

    def everything(self):
        return {p.relative_to(self.dir): p.read_bytes() for p in sorted(self.dir.rglob("*")) if p.is_file()}

    def test_several_looks_then_replace_then_restore(self):
        original = [look.name for look in table.Mod(self.base.mod).looks]
        code, text = self.run_tool("One.cube", "Two.cube", "My Bleach", "--replace", "gr vivid", "Three SLog3.cube", "Grade")
        self.assertEqual(code, 0, text)
        names = self.looks()
        self.assertEqual((names[28], names[24], names[32]), ("One", "My Bleach", "Grade"))
        self.assertEqual([a for k, a in enumerate(names) if k not in (24, 28, 32)], [a for k, a in enumerate(original) if k not in (24, 28, 32)])
        self.assertIn("One is 29/56", text)
        self.assertIn("PP8", text)
        self.assertEqual(sorted(p.name for p in self.state.glob("*.png")), ["25.png", "29.png", "33.png"])

        code, text = self.run_tool("Two.cube", "One")                               # the same name again: same place, new look
        self.assertEqual(code, 0, text)
        self.assertEqual(self.looks()[28], "One")
        self.assertEqual(self.looks()[33], original[33])

        code, text = self.run_tool("--restore", "my bleach")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.looks()[24], original[24])
        self.assertEqual(self.looks()[28], "One")

        code, text = self.run_tool("--restore")
        self.assertEqual(code, 0, text)
        self.assertFalse(self.out.exists())
        self.assertEqual(list(self.state.glob("*.png")), [])
        self.assertIn("All 56 are the author's looks", self.run_tool("--list")[1])

    def test_only_film_sims_3d_differs_in_the_pack(self):
        for base in PACKS.values():
            with self.subTest(base.folder.name):
                code, text = self.run_tool("One.cube", base=base)
                self.assertEqual(code, 0, text)
                new = pack.Base(self.out)
                self.assertEqual(self.members(new), self.members(base))
                self.assertNotEqual(new.mod, base.mod)
                self.assertEqual(new.lib.replace(pack.sha(new.tar).encode(), pack.sha(base.tar).encode()), base.lib)
                for line in (self.out / "SHA256SUMS").read_text().splitlines():
                    digest, name = line.split("  ")
                    self.assertEqual(pack.sha((self.out / name).read_bytes()), digest)

    def members(self, base):
        with tarfile.open(fileobj=io.BytesIO(base.tar)) as t:
            return [(m.name, m.mode, m.mtime, m.size, t.extractfile(m).read() if m.isfile() and m.name != table.NAME else None)
                    for m in t.getmembers()]

    def test_mistakes_change_nothing(self):
        self.run_tool("One.cube")
        before = self.everything()
        for words, said in ((("Four.cube",), "there is no file"), (("One.cube", "A", "B"), "one word too many"),
                            (("One.cube", "--replace"), "needs something after it"), (("One.cube", "--replace", "Eterna"), "19 or 48"),
                            (("One.cube", "--replace", "Velva"), "Did you mean 14 Velvia"), (("One.cube", "--replace", "57"), "from 1 to 56"),
                            (("One.cube", "Two.cube", "One"), "both be called"), (("--replace", "3"), "belongs behind"),
                            (("One.cube", "--replace", "3", "Two.cube", "--replace", "3"), "cannot both go"),
                            (("One.cube", "--colour"), "not something this tool knows"), (("One.cube", "日本"), "plain letters"),
                            (("One.cube", "--list"), "one at a time"), (("--restore", "Provia"), "already holds the author"),
                            (("One.cube", "--photo", "/nowhere.jpg"), "there is no photo")):
            with self.subTest(said):
                code, text = self.run_tool(*words)
                self.assertEqual(code, 1, text)
                self.assertIn(said, text)
                self.assertIn("Nothing was changed", text)
                self.assertEqual(self.everything(), before)

    def test_a_folder_of_somebody_else_is_never_overwritten(self):
        self.out.mkdir()
        (self.out / "holiday.txt").write_text("photos")
        code, text = self.run_tool("One.cube")
        self.assertEqual(code, 1)
        self.assertIn("was not made by this tool", text)
        self.assertEqual((self.out / "holiday.txt").read_text(), "photos")
        self.assertEqual([p.name for p in self.state.rglob("*")], [])          # not even a half-finished comparison picture

    def test_looks_move_to_another_pack(self):
        self.run_tool("One.cube", "Two.cube", "My Bleach")
        for base in PACKS.values():
            with self.subTest(base.folder.name):
                code, text = self.run_tool(base=base)
                self.assertEqual(code, 0, text)
                self.assertEqual((self.looks()[28], self.looks()[32]), ("One", "My Bleach"))

    def test_a_pack_with_an_unknown_mod_is_refused(self):
        raw = bytearray(self.base.mod)
        raw[-1] ^= 1
        odd = pack.build(self.base, bytes(raw), self.dir / "odd", "")
        manifest = (odd / "manifest.json").read_text()
        (odd / "manifest.json").write_text(manifest.replace(f" + {pack.MARK}", ""))
        code, text = self.run_tool("One.cube", base=pack.Base(odd))
        self.assertEqual(code, 1)
        self.assertIn("not the version the tool knows", text)


if __name__ == "__main__":
    unittest.main()
