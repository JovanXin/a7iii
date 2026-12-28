"""Tests for setup.py. No camera, no USB, no password, and nothing is written into the mods folder: every test gets a small copy of it.

  .venv/bin/python -B tools/setup/test_setup.py [-v]

Reading   what the app shows: packs, mods, looks, marks
Setup     the owner's setup: saving, cleaning, two jobs for one button
Build     My setup: every choice of every option, what may differ, a full disk, a folder that is not ours, the simulated camera
Looks     own looks, with a stand-in for the looks tool and once with the real one
Calls     the way the app starts it, the script for Terminal in a window with a stand-in for sudo, and errors
"""
import base64
import contextlib
import copy
import errno
import fcntl
import importlib.util
import io
import json
import os
from pathlib import Path
import pty
import re
import select
import shlex
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import termios
import time
import unittest
from unittest import mock
import zlib

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("setup_py", HERE / "setup.py")
S = sys.modules["setup_py"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(S)

# In the mods folder this file is in tools/setup; in the lab the packs are in dev/experimental and the loader is beside this file.
INSTALLED = (HERE.parents[1] / "experimental/master_pack").is_dir()
MODS = HERE.parents[1] if INSTALLED else Path(os.environ.get("A7_MODS", Path.home() / "a7iii-mods"))
PACKS = {"master_pack": MODS / "experimental/master_pack" if INSTALLED else HERE.parents[1] / "experimental/master",
         "master_pack/old_loader": MODS / "experimental/master_pack/old_loader" if INSTALLED else HERE.parents[1] / "experimental/master_old",
         "final_update_v2": MODS / "experimental/final_update_v2", "final_update": MODS / "experimental/final_update"}
LOADER = MODS / "tools/loader" if INSTALLED else HERE
REAL_LOOKS = (MODS / "tools/looks/.venv/bin/python").exists()

# Typed here on purpose, not read from mods.json: whoever lets another mod start by itself has to think twice.
MAY_START = {"CinemaHUD", "FalseColor", "FnTiles", "ModsTabLook", "FrameLab", "ExpoLab", "ButtonC1", "ButtonC2", "ButtonC3", "ButtonTrash"}
JOBS = ["Off", "Favourite looks", "Film look next", "Recipe next", "False Color", "Guides", "Film look back", "Recipe brand", "Curve (S-Log3)",
        "Grid", "Frame Lab", "Expo Lab", "Focus Lab", "Shot Lab mode", "Pre-Capture", "Multi Shot"]
FAVOURITES = [16, 21, 14, 19, 22, 23, 52, 53, 46, 26, 43, 30]

# Asks as sudo does, on the terminal and three times at most, and then becomes the command. The only password it takes is the word "right".
SUDO = f"""#!{sys.executable}
import getpass, os, sys
assert sys.argv[1] == "-p", sys.argv
for left in 2, 1, 0:
    try:
        word = getpass.getpass(sys.argv[2])
    except (EOFError, KeyboardInterrupt, OSError):
        sys.exit("sudo: a password is required")
    if word == "right":
        os.environ.update(SUDO_UID=str(os.getuid()), SUDO_GID=str(os.getgid()))
        os.execv(sys.argv[3], sys.argv[3:])
    print("Sorry, try again." if left else "sudo: 3 incorrect password attempts", file=sys.stderr)
sys.exit(1)
"""
# In place of the loader's Python: writes down how it was called, and goes on as long as the file "wait" is there.
PYTHON = f"""#!{sys.executable}
import json, os, sys, time
words = sys.stdin.read() if "load" in sys.argv else ""
print(json.dumps({{"argv": sys.argv[1:], "stdin": words, "cwd": os.getcwd(), "ids": [os.environ["SUDO_UID"], os.environ["SUDO_GID"]],
                  "parent": os.getppid()}}), flush=True)
while os.path.exists("wait"):
    time.sleep(0.02)
print("the end")
sys.exit(3)
"""


def fnv(data: bytes) -> int:
    h = 0x811C9DC5
    for byte in data:
        h = ((h ^ byte) * 0x01000193) % 2 ** 32
    return h


def button_mod(name: str) -> bytes:
    """A stand-in with the shape of the button mods (dev/src/button_keys): one long list in three pieces, favourites in the code."""
    code = bytes(range(256)) * 3 + b"BKF1" + bytes([12, 1, 0, 0, *FAVOURITES]) + bytes(8 + 64)
    table = struct.pack("<4sBBHI", b"SMNU", 3, 0, 3, 0)
    for label, part in ("This button does", JOBS[:6]), ("Needs new loader", JOBS[6:12]), ("Needs new loader", JOBS[12:]):
        table += struct.pack("<4B24s", len(part), 0, 0, 0, label.encode()) + b"".join(struct.pack("18s", job.encode()) for job in part)
        table += bytes(18 * (6 - len(part)))
    return struct.pack("<4s2I32s6I", b"SMOD", 2, 32, name.encode(), len(code), fnv(code), 512, 1, 1, 0) + code + table + struct.pack("<I", fnv(table))


def reseal(folder: Path, tar: bytes, names: dict) -> None:
    """Puts another MLV2.TAR into a pack and makes the pack agree with itself again. names: display names of new mods."""
    library = (folder / "libJit.so").read_bytes().replace(S.sha((folder / "MLV2.TAR").read_bytes()).encode(), S.sha(tar).encode())
    manifest = json.loads((folder / "manifest.json").read_text())
    files = manifest["files"] = {name: files for name, files in manifest["files"].items() if not name.endswith(".mod")}
    old = json.loads((folder / "manifest.json").read_text())["files"]
    with tarfile.open(fileobj=io.BytesIO(tar)) as archive:
        for member in archive.getmembers():
            if member.name.endswith(".mod"):
                data = archive.extractfile(member).read()
                files[member.name] = {**old.get(member.name, {"display_name": names.get(member.name)}), "bytes": len(data), "sha256": S.sha(data)}
    for name, data in ("MLV2.TAR", tar), ("libJit.so", library):
        files[name].update(bytes=len(data), sha256=S.sha(data))
        (folder / name).write_bytes(data)
    (folder / "manifest.json").write_text(json.dumps(manifest))
    pins = {name: (files[name]["bytes"], files[name]["sha256"]) for name in ("MLV2.TAR", "libJit.so")}
    runner = (folder / "run_a7m3_ram_test.py").read_text()
    pinned = "PINNED_FILES = {\n" + "".join(f'    "{name}": {pin},\n' for name, pin in pins.items()) + "}"
    (folder / "run_a7m3_ram_test.py").write_text(re.sub(r"PINNED_FILES = \{.*?\n\}", lambda _: pinned, runner, count=1, flags=re.S))
    names = [line.split(maxsplit=1)[1] for line in (folder / "SHA256SUMS").read_text().splitlines()]
    (folder / "SHA256SUMS").write_text("".join(f"{S.sha((folder / name).read_bytes())}  {name}\n" for name in names))


def change_tar(folder: Path, change) -> None:
    """change(name, data) -> data for every file in the MLV2.TAR; the names it gets last are for new files."""
    new, names = io.BytesIO(), {}
    with tarfile.open(folder / "MLV2.TAR") as old, tarfile.open(fileobj=new, mode="w", format=tarfile.USTAR_FORMAT) as out:
        members = old.getmembers()
        for member in members:
            data = change(member.name, old.extractfile(member).read())
            member.size = len(data)
            out.addfile(member, io.BytesIO(data))
        for name, (display, data) in change("", b"").items() if change("", b"") else ():
            entry = copy.copy(members[-1])
            entry.name, entry.size = name, len(data)
            out.addfile(entry, io.BytesIO(data))
            names[name] = display
    reseal(folder, new.getvalue(), names)


def tree(folder: Path) -> dict:
    return {str(path.relative_to(folder)): (path.lstat().st_mtime_ns, path.lstat().st_size) for path in sorted(folder.rglob("*"))
            if ".venv" not in path.parts and "camera_logs" not in path.parts}


def setUpModule():
    global STAGE, BEFORE, _folder
    BEFORE = {name: tree(MODS / name) for name in ("experimental", "tools", "my")}
    _folder = tempfile.TemporaryDirectory(prefix="a7 setup test ")
    STAGE = Path(_folder.name).resolve() / "a7iii-mods"
    (STAGE / "tools/setup").mkdir(parents=True)
    for name, source in PACKS.items():
        shutil.copytree(source, STAGE / "experimental" / name, ignore=shutil.ignore_patterns("old_loader"))
    for name in ("setup.py", "mods.json"):
        shutil.copy(HERE / name, STAGE / "tools/setup" / name)
    (STAGE / "tools/loader").mkdir()
    for name in ("a7m3_loader.py", "test_loader.py", "sim_camera.py"):
        shutil.copy(LOADER / name, STAGE / "tools/loader" / name)
    shutil.copytree(MODS / "tools/looks", STAGE / "tools/looks", ignore=shutil.ignore_patterns(".venv", "my_looks", "__pycache__", "tests"))
    for name in (".venv", "pmca"):
        (STAGE / name).symlink_to(MODS / name)
    master = STAGE / "experimental/master_pack"
    new = {f"Button{key}.mod": (f"Button {key}", button_mod(f"Button {key}")) for key in S.BUTTONS}
    with tarfile.open(master / "MLV2.TAR") as archive:
        new = {name: mod for name, mod in new.items() if name not in archive.getnames()}
    if new:
        change_tar(master, lambda name, data: data if name else new)


def tearDownModule():
    _folder.cleanup()
    changed = sorted({f"{part}/{name}" for part, old in BEFORE.items() for name, _ in old.items() ^ tree(MODS / part).items()})
    assert not changed, f"The mods folder changed while the tests ran, by them or by another program: {changed[:5]}"


class Stage(unittest.TestCase):
    """Every test works in its own copy of the stage, in a folder with a space and letters from two alphabets in its name."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="a7 möds 写真 ")
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.mods = self.home / "it's a7iii-mods"
        shutil.copytree(STAGE, self.mods, symlinks=True)
        self.experimental, self.my_pack = self.mods / "experimental", self.mods / "experimental/my_pack"

    def call(self, *argv, stdin="", ok=True) -> dict:
        out, self.err = io.StringIO(), io.StringIO()
        stdin = mock.Mock(buffer=io.BytesIO(stdin if isinstance(stdin, bytes) else stdin.encode()))
        with mock.patch.object(sys, "stdin", stdin), contextlib.redirect_stdout(out), contextlib.redirect_stderr(self.err):
            code = S.main(["--mods", str(self.mods), *map(str, argv)])
        self.assertEqual(out.getvalue().count("\n"), 1, "one line, one object")
        answer = json.loads(out.getvalue())
        self.assertEqual((answer["ok"], code), (ok, 0 if ok else 1), answer)
        if not ok:
            self.sentence(answer["error"])
            self.assertTrue(all(isinstance(step, str) and step for step in answer["steps"]), answer)
        return answer

    def sentence(self, text: str):
        """Something a person can read who does not know what a program is made of."""
        self.assertRegex(text, r"^.*\S[.?]$")
        self.assertNotRegex(text, r"Traceback|Errno|None|Exception|\{|\\n|--")

    def refused(self, *argv, stdin="", says="") -> dict:
        answer = self.call(*argv, stdin=stdin, ok=False)
        self.assertIn(says, " ".join([answer["error"], *answer["steps"]]))
        return answer

    def save(self, **setup) -> dict:
        """Changes parts of the setup as the app does: the whole one goes back."""
        return self.call("save-setup", stdin=json.dumps({**self.call("setup")["setup"], **setup}))

    def mod(self, one: str, pack: str = "") -> dict:
        return next(mod for mod in self.call(*["mods", pack][:1 + bool(pack)])["mods"] if mod["id"] == one)

    def leftovers(self) -> list:
        return [path.name for path in self.experimental.iterdir() if path.name.startswith(".")]


class Reading(Stage):
    def test_overview(self):
        answer = self.call("overview")
        self.assertEqual([pack["id"] for pack in answer["packs"]], ["master", "v2", "master-old", "usual"])
        self.assertEqual([pack["id"] for pack in answer["packs"] if pack["main"]], ["master", "v2"])
        self.assertEqual((answer["my"], answer["problems"]), ({"exists": False, "stale": False, "made": None}, []))
        self.assertEqual((answer["python_ok"], answer["looks_ok"]), ((MODS / ".venv").exists(), False))
        for pack in answer["packs"]:
            self.assertTrue(pack["intact"], pack)
            self.assertEqual(pack["real"] + pack["simulated"], pack["mods"])
            with tarfile.open(Path(pack["folder"]) / "MLV2.TAR") as archive:
                self.assertEqual(pack["mods"], sum(name.endswith(".mod") for name in archive.getnames()))
        self.assertEqual({pack["id"]: pack["real"] for pack in answer["packs"]}, {"master": 13, "v2": 12, "master-old": 12, "usual": 11})

    def test_what_is_missing(self):
        (self.mods / ".venv").unlink()
        shutil.rmtree(self.experimental / "final_update_v2")
        answer = self.call("overview")
        self.assertFalse(answer["python_ok"])
        self.assertEqual(answer["problems"], ['The pack "The author\'s 12" is not in the mods folder.',
                                              "The loader's own Python is missing, so nothing can be loaded yet."])

    def test_mods_in_the_order_of_the_camera(self):
        for pack in "master", "v2", "master-old", "usual":
            mods = self.call("mods", pack)["mods"]
            self.assertEqual([mod["name"] for mod in mods], sorted(mod["name"] for mod in mods))
            self.assertEqual([(mod["page"] - 1) * 6 + mod["place"] - 1 for mod in mods], list(range(len(mods))))
        self.assertEqual(len(self.call("mods")["mods"]), 32)

    def test_every_mod_has_its_words(self):
        groups = {group["id"] for group in self.call("mods")["groups"]}
        for pack in "master", "v2", "master-old", "usual":
            mods = {mod["id"]: mod for mod in self.call("mods", pack)["mods"]}
            for one, mod in mods.items():
                self.assertIn(mod["group"], groups, one)
                self.assertNotIn("no description", mod["what"], one)
                self.assertTrue(mod["how"] and mod["test_order"] <= len(mods) + 34, one)
                for words in [mod["what"], *mod["how"], *([mod["warning"]] if mod["warning"] else [])]:
                    self.sentence(words)
                    self.assertNotRegex(words, r"(?i)MODS page \d|\bpages? \d", "the pages are another number in every pack")
                for other in mod["not_with"]:
                    self.assertIn(one, mods[other]["not_with"], f"{one} and {other}")

    def test_who_tried_it(self):
        """"real" is only for the files of the repository as they are. The Cinema HUD in our pack is a repaired copy."""
        for mod in self.call("mods")["mods"]:
            want = {"us": "simulated", "AlphaPrism-dev": "real-elsewhere", "abetllacer": "real"}[mod["by"]]
            if mod["id"] in ("CinemaHUD", "SilentShutterUnlock"):
                want = "simulated"
            self.assertEqual(mod["tested"], want, mod["id"])
        self.assertIn("real cameras", self.mod("CinemaHUD")["warning"])
        self.assertEqual((self.mod("CinemaHUD", "v2")["tested"], self.mod("ArriCurves", "v2")["tested"]), ("real", "real"))
        self.assertEqual(self.mod("ArriCurves", "usual")["tested"], "simulated")  # its S-Cinetone had not been on a camera then

    def test_options(self):
        focus = {option["label"]: option for option in self.mod("FocusLab")["options"]}
        self.assertEqual(focus["Go button"], {"id": 4, "label": "Go button", "choices": ["Off", "C1", "C2", "C3", "Trash"], "default": 0})
        button = self.mod("ButtonC1")
        self.assertEqual((button["kind"], [option["id"] for option in button["options"]], button["options"][0]["choices"]), ("button", [0], JOBS))
        self.assertEqual({mod["id"] for mod in self.call("mods")["mods"] if mod["start_ok"]}, MAY_START)
        self.assertEqual({mod["id"] for mod in self.call("mods")["mods"] if mod["start"]}, {"CinemaHUD", "FalseColor", "FnTiles", "ModsTabLook"})

    def test_a_mod_that_nobody_described(self):
        change_tar(self.experimental / "master_pack", lambda name, data: data if name else {"New.mod": ("Brand New", button_mod("Brand New"))})
        answer = self.call("mods")
        new = next(mod for mod in answer["mods"] if mod["id"] == "New")
        self.assertEqual((new["group"], new["tested"], new["start_ok"], new["kind"]), ("other", "simulated", False, "switch"))
        self.assertIn("other", [group["id"] for group in answer["groups"]])
        self.assertTrue(self.call("overview")["packs"][0]["intact"])

    def test_a_pack_without_button_mods(self):
        pack = self.experimental / "master_pack"
        new = io.BytesIO()
        with tarfile.open(pack / "MLV2.TAR") as old, tarfile.open(fileobj=new, mode="w", format=tarfile.USTAR_FORMAT) as out:
            for member in old.getmembers():
                if not member.name.startswith("Button"):
                    out.addfile(member, old.extractfile(member))
        reseal(pack, new.getvalue(), {})
        self.assertEqual(self.call("setup")["setup"]["favourites"], [])
        answer = self.save(buttons={"C1": 3}, favourites=[5])
        self.assertEqual(answer["setup"]["buttons"], dict.fromkeys(S.BUTTONS, 0))
        self.assertIn("The job of the button C1 does not fit the big pack, so it was left out.", answer["warnings"])
        self.assertEqual(self.call("build")["changes"], ["Nothing yet: it is the same as the big pack"])

    def test_looks(self):
        answer = self.call("looks")
        self.assertEqual(([look["slot"] for look in answer["looks"]], answer["own"]), (list(range(1, 57)), 0))
        self.assertEqual(answer["looks"][15], {"slot": 16, "name": "ClassicChrome", "own": False, "kind": None, "preview": None, "cube": None})

    def test_marks(self):
        self.assertEqual(self.call("tests")["tests"], {})
        self.call("save-test", "CinemaHUD", "works")
        self.call("save-test", "OpenGate7M3", "partly", "- 3:2, aber\n das Bild  ist schmal ä 写")
        answer = self.call("save-test", "ButtonC1", "broken", "x" * 900)
        self.assertEqual({one: mark["state"] for one, mark in answer["tests"].items()}, {"CinemaHUD": "works", "OpenGate7M3": "partly", "ButtonC1": "broken"})
        self.assertEqual(answer["tests"]["OpenGate7M3"]["note"], "- 3:2, aber das Bild ist schmal ä 写")
        self.assertEqual(len(answer["tests"]["ButtonC1"]["note"]), 500)
        self.assertEqual(list(self.call("save-test", "CinemaHUD", "none")["tests"]), ["OpenGate7M3", "ButtonC1"])
        self.assertEqual(self.call("tests")["tests"], self.call("save-test", "FocusLab", "none")["tests"])
        self.refused("save-test", "Nope", "works", says="There is no mod called Nope.")
        self.refused("save-test", "CinemaHUD", "fine", says="works, partly, broken and none")
        self.call("save-test", "NoTvNag", "works")  # only in the pack of 20 December

    def test_the_last_load(self):
        for when, pack, sha, result in (("20261225_003547", "final-update-20261222b", self.call("overview")["packs"][1], "INSTALLED"),
                                        ("20261225_101500", "somebody's pack", None, "UNKNOWN")):
            folder = self.mods / f"camera_logs/load_{when}"
            folder.mkdir(parents=True)
            tar = S.sha((Path(sha["folder"]) / "MLV2.TAR").read_bytes()) if sha else "0" * 64
            (folder / "load.json").write_text(json.dumps({"pack": pack, "MLV2.TAR": tar, "result": result}))
            last = self.call("tests")["camera"]["last_load"]
            self.assertEqual((last["pack"], last["state"]), ("v2" if sha else pack, result))
            self.assertRegex(last["when"], r"^2026-12-25T\d\d:\d\d:\d\d[+-]\d\d:\d\d$")
        (folder / "load.json").write_text("{")  # a report that was cut off does not hide the one before
        self.assertEqual(self.call("tests")["camera"]["last_load"]["pack"], "v2")


class Setup(Stage):
    def test_default(self):
        answer = self.call("setup")
        self.assertEqual(answer["setup"], {"version": 1, "start": ["CinemaHUD", "FalseColor", "FnTiles", "ModsTabLook"], "options": {},
                                           "buttons": dict.fromkeys(S.BUTTONS, 0), "favourites": FAVOURITES})
        self.assertEqual((answer["default"], answer["warnings"]), (answer["setup"], []))

    def test_saved_and_read_back(self):
        wanted = {"version": 1, "start": ["ModsTabLook", "FrameLab"], "options": {"FalseColor": {"0": 2}, "FrameLab": {"0": 3}},
                  "buttons": {"C1": 1, "C2": 0, "C3": 15, "Trash": 0}, "favourites": [56, 1, 30]}
        self.assertEqual(self.call("save-setup", stdin=json.dumps(wanted)), {"ok": True, "setup": wanted, "warnings": []})
        self.assertEqual(self.call("setup")["setup"], wanted)
        self.assertEqual(self.save(**self.call("setup")["default"])["setup"], self.call("setup")["default"])

    def test_the_rest_follows_the_pack(self):
        """Only the owner's own changes are in the file: a pack with other favourites or more mods is not held back by an old setup."""
        self.save(options={"FalseColor": {"0": 2}})
        self.assertEqual(json.loads((self.mods / "my/setup.json").read_text()), {"version": 1, "options": {"FalseColor": {"0": 2}}})
        change_tar(self.experimental / "master_pack", lambda name, data: data.replace(b"BKF1\x0c\1\0\0\x10", b"BKF1\x0c\1\0\0\x01") if name else None)
        for mod in "C1", "C2", "C3", "Trash":
            self.reseal_mod(f"Button{mod}")
        self.assertEqual(self.call("setup")["setup"]["favourites"], [1, *FAVOURITES[1:]])

    def reseal_mod(self, one: str):
        def change(name, data):
            if name != one + ".mod":
                return data if name else None
            hooks, size = struct.unpack_from("<I", data, 64)[0], struct.unpack_from("<I", data, 44)[0]
            return data[:48] + struct.pack("<I", fnv(data[68 + 40 * hooks:68 + 40 * hooks + size])) + data[52:]
        change_tar(self.experimental / "master_pack", change)

    def test_what_does_not_fit_is_left_out(self):
        answer = self.save(start=["CinemaHUD", "Nope", "OpenGate7M3", "ShotLab", "ButtonC1", "CinemaHUD", 7],
                           options={"Nope": {"0": 1}, "FalseColor": {"0": 9, "1": -1, "77": 1, "x": 1}, "FocusLab": {"0": True, "1": 1.0, "2": "1"},
                                    "ButtonC1": {"0": 3}, "ExpoLab": 5, "FrameLab": {"0": self.mod("FrameLab")["options"][0]["default"]}},
                           buttons={"C1": 99, "C2": -1, "C3": "1", "C4": 1, "Trash": None}, favourites=[5, 5, 0, 57, "8", True, *range(10, 30)])
        self.assertEqual(answer["setup"], {"version": 1, "start": ["CinemaHUD"], "options": {}, "buttons": dict.fromkeys(S.BUTTONS, 0),
                                           "favourites": [5, *range(10, 21)]})
        for words in answer["warnings"]:
            self.sentence(words)
        said = " ".join(answer["warnings"])
        for words in ("Nope is not in the big pack", "Open Gate 3:2 is one of the mods that you switch on yourself", "Shot Lab is one of the mods",
                      "Button C1 starts when it has a job", "False Color", "Focus Lab", "Expo Lab", "the button C4", "Only the first 12 favourites"):
            self.assertIn(words, said)
        self.assertNotIn("Frame Lab", said)  # its own default is no mistake

    def test_not_a_setup(self):
        self.save(options={"FalseColor": {"0": 2}})
        before = (self.mods / "my/setup.json").read_bytes()
        for stdin in "", "{", "[]", "null", "5", b"\xff\xfe{}", '{"version": 2}', '{"start": {}}', '{"options": []}', '{"buttons": 1}', '{"favourites": "5"}':
            with self.subTest(stdin):
                self.refused("save-setup", stdin=stdin)
                self.assertEqual((self.mods / "my/setup.json").read_bytes(), before)

    def test_a_damaged_file_is_kept(self):
        for content in b"{", b"[1]", b"\xff", b'{"version": 9}':
            with self.subTest(content):
                self.save(options={"FalseColor": {"0": 2}})
                path = self.mods / "my/setup.json"
                path.write_bytes(content)
                answer = self.call("setup")
                self.assertEqual(answer["setup"], answer["default"])
                self.assertIn("setup.json", answer["warnings"][0])
                self.assertTrue(self.call("overview")["ok"])
        path.write_bytes(b"{")
        self.assertIn("setup.json", self.call("overview")["problems"][0])
        said = self.save(options={})["warnings"][0]
        aside = Path(re.search(r"kept as (.*)\.$", said)[1])
        self.assertEqual((aside.read_bytes(), self.call("setup")["warnings"]), (b"{", []))

    def test_two_jobs_for_one_button(self):
        """Focus Lab names its buttons itself; Shot Lab takes the trash button for its focus pull in movie mode."""
        focus = {option["label"]: option for option in self.mod("FocusLab")["options"]}
        pull = next((o["id"], o["choices"].index("Focus pull")) for o in self.mod("ShotLab")["options"] if o["label"] == "Mode")
        go, step = focus["Go button"], focus["Step button"]
        for button in S.BUTTONS:
            shown = "The trash button" if button == "Trash" else button
            for option in go, step:
                with self.subTest(button=button, option=option["label"]):
                    options = {"FocusLab": {str(option["id"]): option["choices"].index(button)}}
                    self.assertEqual(self.save(options=options, buttons={})["warnings"], [])
                    want = [f"{shown} has two jobs, Button {button} (Film look next) and Focus Lab ({option['label']}): "
                            f"set Button {button} to Off or choose another {option['label']} in Focus Lab."]
                    self.assertEqual(self.save(options=options, buttons={button: 2})["warnings"], want)
                    self.assertEqual(self.call("build")["warnings"], want)
                    other = S.BUTTONS[S.BUTTONS.index(button) - 1]
                    self.assertEqual(self.save(options=options, buttons={other: 2})["warnings"], [])
        shot = {"ShotLab": {str(pull[0]): pull[1]}}
        self.assertEqual(self.save(options=shot, buttons={"C1": 2, "C2": 2, "C3": 2})["warnings"], [])
        self.assertEqual(self.save(options=shot, buttons={"Trash": 4})["warnings"], [
            "The trash button has two jobs, Button Trash (False Color) and Shot Lab (Mode Focus pull, in movie mode): "
            "set Button Trash to Off or choose another Mode in Shot Lab."])
        both = {**shot, "FocusLab": {str(go["id"]): go["choices"].index("Trash"), str(step["id"]): step["choices"].index("Trash")}}
        self.assertEqual(len(self.save(options=both, buttons={"Trash": 4})["warnings"]), 6)  # four jobs: every pair of them

    def test_the_words_name_both_mods(self):
        """The hint also stands in the words of the mods themselves."""
        for one in "FocusLab", "ShotLab", "ButtonC1", "ButtonC2", "ButtonC3", "ButtonTrash":
            self.assertIn("button", self.mod(one)["warning"].lower())
            self.assertRegex(self.mod(one)["warning"], "Focus Lab|Button Trash")

    def test_favourites_but_none_chosen(self):
        self.assertEqual(self.save(buttons={"C2": 1}, favourites=[])["warnings"],
                         ["Button C2 goes through your favourite looks, but none are chosen: mark some with a star on the page Looks."])
        self.assertEqual(self.save(buttons={"C2": 1}, favourites=[4])["warnings"], [])

    def test_mods_that_do_not_go_together(self):
        info = json.loads((self.mods / "tools/setup/mods.json").read_text())
        for mod in info["mods"]:
            if mod["id"] in ("FrameLab", "ExpoLab"):
                mod["not_with"] = ["ExpoLab", "FrameLab"]
        with mock.patch.object(S.json, "loads", side_effect=[info]):
            folder = S.Folder(str(self.mods))
        pack = folder.pack("master")
        said = folder.clashes({**folder.default(pack), "start": ["FrameLab", "ExpoLab"]}, pack)
        self.assertEqual(said, ["Frame Lab and Expo Lab do not go together, but both are on right after loading: take one of them out."])


class Build(Stage):
    def files(self, folder: Path) -> tuple:
        """(the whole tar, {file: (where it starts, its bytes)}), read without setup.py's own code"""
        with tarfile.open(folder / "MLV2.TAR") as archive:
            return (folder / "MLV2.TAR").read_bytes(), {m.name: (m.offset_data, archive.extractfile(m).read()) for m in archive.getmembers()}

    def verify(self, base: Path, setup: dict):
        """The pack is the base with the setup written into it: every byte that differs is looked at, and every one that should."""
        old_tar, old = self.files(base)
        new_tar, new = self.files(self.my_pack)
        self.assertEqual((len(old_tar), {name: at for name, (at, _) in old.items()}), (len(new_tar), {name: at for name, (at, _) in new.items()}))
        same = bytearray(new_tar)
        for name, (at, data) in old.items():
            changed = new[name][1]
            if name.endswith(".mod"):
                self.verify_mod(name[:-4], data, changed, setup)
                same[at:at + len(data)] = data
            else:
                self.assertEqual(data, changed, name)
        self.assertEqual(bytes(same), old_tar, "something outside the files is different")
        manifest, was = (json.loads((folder / "manifest.json").read_text()) for folder in (self.my_pack, base))
        self.assertEqual(manifest["version"], was["version"] + " + my setup")
        self.assertEqual((manifest["target"], manifest["firmware"], list(manifest["files"])), (was["target"], was["firmware"], list(was["files"])))
        self.assertEqual((self.my_pack / "libJit.so").read_bytes(), (base / "libJit.so").read_bytes().replace(
            S.sha(old_tar).encode(), S.sha(new_tar).encode()))
        done = subprocess.run(["/usr/bin/shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=self.my_pack, capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout.count(": OK")), (0, 5), done.stdout + done.stderr)
        self.assertEqual({path.name for path in self.my_pack.iterdir()},
                         {"MLV2.TAR", "libJit.so", "manifest.json", "run_a7m3_ram_test.py", "SHA256SUMS", "BUILD_INFO.txt"})
        self.assertEqual(self.leftovers(), [])

    def verify_mod(self, one: str, old: bytes, new: bytes, setup: dict):
        want, button = bytearray(old), one[6:] if one.startswith("Button") else ""
        if one in MAY_START:
            on = setup["buttons"][button] > 0 if button else one in setup["start"]
            want[8] = old[8] & ~8 | 8 * on
        if old[8] & 32:  # the table of options is the end of the file
            table = old.rindex(b"SMNU")
            for number, choice in {**setup["options"].get(one, {}), **({"0": setup["buttons"][button]} if button else {})}.items():
                want[table + 12 + 136 * int(number) + 1] = choice
            want[-4:] = struct.pack("<I", fnv(want[table:-4]))
        if button:
            at, places = old.index(b"BKF1"), setup["favourites"]
            want[at + 4] = len(places)
            want[at + 8:at + 20] = bytes(places + [0] * (12 - len(places)))
            size, hooks = struct.unpack_from("<I", old, 44)[0], struct.unpack_from("<I", old, 64)[0]
            want[48:52] = struct.pack("<I", fnv(want[68 + 40 * hooks:68 + 40 * hooks + size]))
        self.assertEqual(new, bytes(want), one)

    def test_nothing_changed(self):
        answer = self.call("build")
        self.assertEqual((answer["changes"], answer["warnings"]), (["Nothing yet: it is the same as the big pack"], []))
        self.assertEqual((self.my_pack / "MLV2.TAR").read_bytes(), (self.experimental / "master_pack/MLV2.TAR").read_bytes())
        self.verify(self.experimental / "master_pack", self.call("setup")["setup"])
        pack = answer["pack"]
        self.assertEqual((pack["id"], pack["intact"], pack["main"], pack["mods"], pack["real"]), ("my", True, True, 32, 13))
        overview = self.call("overview")
        self.assertEqual([pack["id"] for pack in overview["packs"]], ["master", "my", "v2", "master-old", "usual"])
        self.assertEqual((overview["my"]["exists"], overview["my"]["stale"]), (True, False))
        self.assertRegex(overview["my"]["made"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$")

    def test_every_choice_of_every_option(self):
        mods = self.call("mods", "master")["mods"]
        seen, usual = set(), self.call("setup")["default"]
        for n in range(1, max(len(option["choices"]) for mod in mods for option in mod["options"])):
            options, buttons = {}, {}
            for mod in mods:
                for option in mod["options"]:
                    many = len(option["choices"])
                    choice = (option["default"] + min(n, many - 1)) % many
                    seen.add((mod["id"], option["id"], choice))
                    if mod["kind"] == "button":
                        buttons[mod["id"][6:]] = choice
                    else:
                        options.setdefault(mod["id"], {})[str(option["id"])] = choice
            start = sorted(MAY_START - {f"Button{key}" for key in S.BUTTONS}) if n % 2 else []
            setup = self.save(options=options, buttons=buttons, start=start, favourites=list(range(n, n + n % 13)))["setup"]
            self.assertEqual((setup["options"], setup["buttons"], sorted(setup["start"])), (options, buttons, start))
            changes = self.call("build")["changes"]
            self.verify(self.experimental / "master_pack", setup)
            self.assertEqual(sum(change.startswith(tuple(mod["name"] + ": " for mod in mods)) for change in changes), len(options))
            read = self.call("mods", "my")["mods"]  # the app goes on showing what the pack does by itself
            self.assertEqual([(mod["start"], mod["options"]) for mod in read], [(mod["start"], mod["options"]) for mod in mods])
        self.assertEqual(len(seen), sum(len(option["choices"]) - 1 for mod in mods for option in mod["options"]))
        self.call("save-setup", stdin=json.dumps(usual))
        self.assertTrue(self.call("overview")["my"]["stale"])
        self.call("build")
        self.assertEqual((self.my_pack / "MLV2.TAR").read_bytes(), (self.experimental / "master_pack/MLV2.TAR").read_bytes())

    def test_a_file_changed_by_hand_starts_nothing_else(self):
        """Even if setup.json asks for it: what records, presses the shutter or moves the focus never starts by itself."""
        (self.mods / "my").mkdir()
        everything = [mod["id"] for mod in self.call("mods")["mods"]]
        (self.mods / "my/setup.json").write_text(json.dumps({"version": 1, "start": everything}))
        self.call("build")
        _, files = self.files(self.my_pack)
        on = {name[:-4] for name, (_, data) in files.items() if name.endswith(".mod") and data[8] & 8}
        self.assertEqual(on, {one for one in MAY_START if not one.startswith("Button")})

    def test_in_words(self):
        self.save(start=["CinemaHUD", "ModsTabLook", "FrameLab"], options={"FalseColor": {"0": 2}, "FocusLab": {"4": 1}},
                  buttons={"Trash": 1}, favourites=[16, 19])
        answer = self.call("build")
        self.assertEqual(answer["changes"], [
            "On right after loading: Frame Lab", "No longer on right after loading: False Color, Fn Tiles", "False Color: Palette is S-Log3",
            "Focus Lab: Go button is C1", "Trash: Favourite looks", "Favourites: ClassicChrome, Eterna"])
        info = (self.my_pack / "BUILD_INFO.txt").read_text()
        for change in answer["changes"]:
            self.assertIn(change, info)

    def test_loads_in_the_simulated_camera(self):
        self.save(start=["FrameLab"], options={"FalseColor": {"0": 2}}, buttons={"C1": 1, "Trash": 10}, favourites=[3])
        self.call("build")
        self.assertEqual(self.simulated("check")["state"], "READY")
        last = self.simulated("load")
        self.assertEqual((last["type"], last["state"]), ("result", "INSTALLED"), last)
        self.assertEqual(self.call("tests")["camera"]["last_load"]["pack"], "my")

    def simulated(self, what: str) -> dict:
        """The real loader with the simulated camera of its own tests under it, in this copy of the mods folder."""
        program = ("import contextlib, os, sys\nsys.path[:0] = ['tools/loader', '.']\nimport sim_camera as S\nS.no_real_usb()\n"
                   "import a7m3_loader as L, test_loader as T\ncamera = S.SimCamera()\nwith contextlib.ExitStack() as stack:\n"
                   "    for patch in T.simulate(L, camera, True): stack.enter_context(patch)\n"
                   f"    code = L.main(['{what}', 'experimental/my_pack', '--json'])\nsys.exit(code)\n")
        done = subprocess.run([str(self.mods / ".venv/bin/python"), "-B", "-c", program], cwd=self.mods, input="YES\n", capture_output=True, text=True,
                              env={**os.environ, "SUDO_UID": str(os.getuid()), "SUDO_GID": str(os.getgid())})
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return json.loads(done.stdout.splitlines()[-1])

    def test_stale(self):
        def stale():
            return self.call("overview")["my"]["stale"]

        self.save(options={"FalseColor": {"0": 2}})
        self.call("build")
        self.assertFalse(stale())
        self.save(options={"FalseColor": {"0": 1}})
        self.assertTrue(stale())
        self.save(options={"FalseColor": {"0": 2}})
        self.assertFalse(stale())
        change_tar(self.experimental / "master_pack", lambda name, data: data + b"\0" if name == "guard" else data)
        self.assertTrue(stale())
        self.call("build")
        self.assertFalse(stale())

    def test_a_folder_that_is_not_ours(self):
        for content in None, "{", '{"version": "somebody\'s"}', "[]", '{"version": 5}':
            with self.subTest(content):
                shutil.rmtree(self.my_pack, ignore_errors=True)
                self.my_pack.mkdir()
                (self.my_pack / "holiday.jpg").write_bytes(b"x")
                if content:
                    (self.my_pack / "manifest.json").write_text(content)
                before = tree(self.my_pack)
                self.refused("build", says="was not made by this app, so it is left alone")
                self.assertEqual((tree(self.my_pack), self.leftovers()), (before, []))

    def test_damaged_big_pack(self):
        pack = self.experimental / "master_pack"
        whole = {path.name: path.read_bytes() for path in pack.iterdir() if path.is_file()}

        def flip(name, at):
            data = bytearray(whole[name])
            data[at] ^= 1
            (pack / name).write_bytes(data)

        for what, damage in {"one bit of a mod": lambda: flip("MLV2.TAR", 200000), "one bit of the library": lambda: flip("libJit.so", 9000),
                             "no manifest": lambda: (pack / "manifest.json").unlink(), "half the tar": lambda: (pack / "MLV2.TAR").write_bytes(
                                 whole["MLV2.TAR"][:300000]), "an empty tar": lambda: (pack / "MLV2.TAR").write_bytes(b""),
                             "wrong sums": lambda: flip("SHA256SUMS", 3), "no library": lambda: (pack / "libJit.so").unlink()}.items():
            with self.subTest(what):
                for name, data in whole.items():
                    (pack / name).write_bytes(data)
                damage()
                overview = self.call("overview")
                self.assertFalse(overview["packs"][0]["intact"])
                self.assertIn('The pack "Big pack" is not intact.', " ".join(overview["problems"]))
                self.refused("build")
                self.refused("load-command", "master", self.report())
                self.assertFalse(self.my_pack.exists())
                self.assertEqual(self.leftovers(), [])

    def report(self) -> str:
        folder = self.home / "report"
        folder.mkdir(mode=0o700, exist_ok=True)
        return str(folder / "out.jsonl")

    def test_full_disk(self):
        """At every single file it writes. The pack that was there stays, and nothing half-made is left behind."""
        self.save(options={"FalseColor": {"0": 2}})
        self.call("build")
        before = tree(self.my_pack)
        self.save(options={"FalseColor": {"0": 1}})
        for n in range(6):
            with self.subTest(n), mock.patch.object(S.os, "fsync", side_effect=[None] * n + [OSError(errno.ENOSPC, "No space left on device")]):
                self.assertEqual(self.refused("build")["error"], "The Mac's disk is full, so nothing was changed.")
                self.assertEqual((tree(self.my_pack), self.leftovers()), (before, []))
        with mock.patch.object(S.os, "fsync", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            self.refused("save-setup", stdin=json.dumps({"version": 1}), says="disk is full")
            self.refused("save-test", "FocusLab", "works", says="disk is full")
        self.assertEqual(self.call("setup")["setup"]["options"], {"FalseColor": {"0": 1}})
        self.assertEqual([path.name for path in (self.mods / "my").iterdir() if path.name.startswith(".") and path.name != ".lock"], [])

    def test_a_folder_that_may_not_be_written(self):
        self.save(options={"FalseColor": {"0": 2}})
        for folder in self.experimental, self.mods / "my":
            folder.chmod(0o555)
            self.addCleanup(folder.chmod, 0o755)
        self.refused("build", says="Read & Write")
        self.refused("save-setup", stdin='{"version": 1}', says="does not allow A7 Mods to use")
        self.assertTrue(self.call("overview")["ok"])

    def test_the_swap_fails(self):
        self.call("build")
        before, rename = tree(self.my_pack), os.rename

        def fail(old, new):
            if Path(new) == self.my_pack and Path(old).name.startswith(".my_pack"):
                raise OSError(errno.EIO, "Input/output error", str(new))
            rename(old, new)

        with mock.patch.object(S.os, "rename", fail):
            self.refused("build")
        self.assertEqual((tree(self.my_pack), self.leftovers()), (before, []))

    def test_stopped_in_the_middle(self):
        """The Mac went off between the two renames: the old pack is still there under another name, and comes back."""
        self.call("build")
        (self.experimental / ".my_pack.abc").mkdir()
        (self.experimental / ".my_pack.half").mkdir()
        os.rename(self.my_pack, self.experimental / ".my_pack.abc/old")
        self.save(options={"Nope": {}})
        with mock.patch.object(S.Folder, "compose", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            self.refused("build")
        self.assertTrue(self.call("overview")["my"]["exists"])
        self.assertEqual(self.leftovers(), [])

    def test_the_check_at_the_end_finds_everything(self):
        """One wrong byte anywhere in the new pack, and it is thrown away."""
        compose, master = S.Folder.compose, S.Pack(self.experimental / "master_pack")
        self.save(options={"FalseColor": {"0": 2}})
        shot, false_color = master.mods["ShotLab"], master.mods["FalseColor"]
        places = {"the guard": 600, "core.bin": 80000, "a mod's code": master.at["ShotLab"] + shot.code.start + 40,
                  "the flags of a mod that presses the shutter": master.at["ShotLab"] + 8, "a mod's name": master.at["FrameLab"] + 14,
                  "a choice nobody asked for": master.at["ShotLab"] + shot.options[1].at, "a label": master.at["ShotLab"] + shot.options[0].at + 5,
                  "the choice that was asked for": master.at["FalseColor"] + false_color.options[0].at, "the end of the tar": len(master.tar) - 1,
                  "another flag": master.at["FrameLab"] + 9, "the favourites' version": master.at["ButtonC1"] + master.mods["ButtonC1"].favourites + 1}
        for what, at in places.items():
            def broken(folder, base, setup, at=at):
                tar = bytearray(compose(folder, base, setup))
                tar[at] ^= 1 if at != places["the flags of a mod that presses the shutter"] else 8
                return bytes(tar)

            with self.subTest(what), mock.patch.object(S.Folder, "compose", broken):
                self.refused("build", says="did not pass its check")
                self.assertEqual((self.my_pack.exists(), self.leftovers()), (False, []))

        def other_library(path, data, real=S.write):
            real(path, data[:-1] + b"!" if path.name == "libJit.so" else data)
        with mock.patch.object(S, "write", other_library):
            self.refused("build", says="did not pass its check")
        self.assertFalse(self.my_pack.exists())

    def test_two_at_once(self):
        self.save(options={"FalseColor": {"0": 2}})
        jobs = [subprocess.Popen(Calls.line(self, "build"), stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(3)]
        for job in jobs:
            out, err = job.communicate(timeout=60)
            self.assertTrue(json.loads(out)["ok"], err)
        self.verify(self.experimental / "master_pack", self.call("setup")["setup"])


# Does what the looks tool does to the files, without the work: the new look only gets its name. FILE.cube decides how it ends.
LOOKS_TOOL = r'''
import argparse, base64, binascii, importlib.util, json, struct, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("setup_py", HERE.parent / "setup/setup.py")
S = sys.modules["setup_py"] = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
p = argparse.ArgumentParser(); p.add_argument("file", nargs="?"); p.add_argument("name", nargs="?"); p.add_argument("--replace", type=int)
p.add_argument("--slog3", action="store_true"); p.add_argument("--rec709", action="store_true"); p.add_argument("--base")
p.add_argument("--restore", type=int)
a = p.parse_args()
with (HERE / "calls.txt").open("a") as log: log.write(json.dumps(sys.argv[1:]) + "\n")
state = HERE / "my_looks/looks.json"
looks = json.loads(state.read_text())["looks"] if state.exists() else {}
def stop(text): sys.exit(f"\nStopped: {text}\nNothing was changed.")
kind = "slog3" if a.slog3 else "rec709"
if a.file:
    how = Path(a.file).stem
    if how == "refused": stop("refused.cube does not say what it is made for.\nIf it is for S-Log3, add --slog3 behind the file.\n"
                              "Choose one yourself with --replace (--list shows all)")
    if how == "crash": raise RuntimeError("boom")
    if how == "silent": sys.exit(0)
    place = a.replace or next(n for n in (29, 33, 34, 3) if str(n) not in looks)
    print(f"{Path(a.file).name}: 17 x 17 x 17 colours\n  Made for finished pictures (Rec.709): so it says. If that is wrong, add --slog3.\n"
          f"{a.name}: place {place} of 56, instead of X")
    looks[str(place)] = {"name": a.name, "kind": kind, "level": 1, "error": {"photo": [0.4, 1.1], "live": [1.0, 2.2]}}
    print("\nPicture with your cube and the camera side by side: /x/07.png\nNew pack: /x/looks_pack\n\nTo use it, load it:\n"
          "  sudo .venv/bin/python load\nLooks for finished pictures need Picture Profile Off.")
if a.restore: looks.pop(str(a.restore))
base = S.Pack(Path(a.base)); mod = base.mods["FilmSims3D"]; data = bytearray(mod.data); at, size = S.look_table(mod)
for place, look in looks.items():
    p = at + (int(place) - 1) * size
    if "look" not in look:
        entry = data[p:p + 32] + look["name"].encode().ljust(64, b"\0") + data[p + 96:p + size - 4]
        look["look"] = base64.b64encode(entry + struct.pack("<I", binascii.crc32(entry))).decode()
    data[p:p + size] = base64.b64decode(look["look"])
struct.pack_into("<I", data, at + 56 * size, binascii.crc32(data[at - 24:at + 56 * size]))
struct.pack_into("<I", data, 48, S.fnv(data[mod.code]))
tar = bytearray(base.tar); start = base.at["FilmSims3D"]; tar[start:start + len(data)] = data
out = HERE.parents[1] / "experimental/looks_pack"
S.shutil.rmtree(out, ignore_errors=True)
state.parent.mkdir(exist_ok=True); state.write_text(json.dumps({"base": a.base, "looks": looks}))
if looks:
    S.MARK = "own looks"; S.Folder.write_pack(None, out, base, bytes(tar), [])
for place in looks: (state.parent / f"{int(place):02d}.png").write_bytes(b"picture " + looks[place]["name"].encode())
'''


class Looks(Stage):
    def setUp(self):
        super().setUp()
        self.tool = self.mods / "tools/looks"
        (self.tool / "look.py").write_text(LOOKS_TOOL)
        (self.tool / ".venv/bin").mkdir(parents=True)
        (self.tool / ".venv/bin/python").symlink_to(sys.executable)
        for name in "numpy", "PIL":
            (self.tool / f".venv/lib/python3.12/site-packages/{name}").mkdir(parents=True)

    def cube(self, name: str = "Évening 東京.cube") -> Path:
        path = self.home / name
        path.write_text("LUT_3D_SIZE 2\n")
        return path

    def calls(self) -> list:
        return [json.loads(line) for line in (self.tool / "calls.txt").read_text().splitlines()]

    def test_add_and_take_out(self):
        self.assertTrue(self.call("overview")["looks_ok"])
        answer = self.call("add-look", self.cube(), "Wärme  Abend", "--slot", 7, "--kind", "slog3")
        copies = self.mods / "my/looks"
        self.assertEqual(answer["look"], {"slot": 7, "name": "Warme Abend", "own": True, "kind": "slog3", "preview": str(copies / "07.png"),
                                          "cube": str(copies / "07 Évening 東京.cube")})
        self.assertEqual((answer["kind"], answer["preview"]), ("slog3", answer["look"]["preview"]))
        self.assertEqual(answer["fit"], "close, with small differences in some colours: average colour error 0.4 in photos and 1.0 in movies "
                                        "(1 is the smallest difference you can see side by side)")
        self.assertEqual(self.calls(), [[str(self.home / "Évening 東京.cube"), "Warme Abend", "--replace", "7", "--slog3", "--base",
                                         str(self.experimental / "master_pack")]])
        self.assertEqual(Path(answer["look"]["cube"]).read_text(), "LUT_3D_SIZE 2\n")
        said = "\n".join(answer["said"])
        self.assertIn("If that is wrong, choose S-Log3.", said)
        self.assertIn("so the look is called Warme Abend.", said)
        self.assertNotRegex(said, r"--|sudo|/|Terminal|New pack")
        self.assertIn("Looks for finished pictures need Picture Profile Off.", said)
        self.assertEqual(self.call("add-look", self.cube(), "Second")["look"]["slot"], 29)
        listed = self.call("looks")
        self.assertEqual((listed["own"], [look["slot"] for look in listed["looks"] if look["own"]]), (2, [7, 29]))
        self.assertEqual(self.call("remove-look", 7)["look"], {"slot": 7, "name": "M2_FL2", "own": False, "kind": None, "preview": None, "cube": None})
        self.assertEqual(len(list((copies / "removed").iterdir())), 2, "the owner's file and its picture are put aside, not deleted")
        self.refused("remove-look", 7, says="Place 7 does not hold a look of your own")
        self.refused("remove-look", 99)

    def test_a_new_look_in_the_same_place(self):
        self.call("add-look", self.cube("one.cube"), "One", "--slot", 7)
        look = self.call("add-look", self.cube("two.cube"), "Two", "--slot", 7)["look"]
        self.assertEqual((look["name"], Path(look["cube"]).name), ("Two", "07 two.cube"))
        self.assertEqual([path.name.split(" ", 1)[1] for path in sorted((self.mods / "my/looks/removed").glob("*.cube"))], ["07 one.cube"])

    def test_names(self):
        for name, want in {"-- Night.cube": "Night", "--slog3": "slog3", "  a   b ": "a b", "x" * 40: "x" * 25, "Ångström": "Angstrom", "-5": "5"}.items():
            with self.subTest(name):
                self.assertEqual(self.call("add-look", self.cube(), name, "--slot", 9)["look"]["name"], want)
        self.refused("add-look", self.cube(), "東京", says="Give the look another name.")
        self.refused("add-look", self.cube(), "", says="Give the look another name.")

    def test_refused(self):
        answer = self.refused("add-look", self.cube("refused.cube"), "Name")
        self.assertEqual((answer["error"], answer["steps"]), ("refused.cube does not say what it is made for.",
                                                              ["If it is for S-Log3, choose S-Log3.", "Choose a place yourself"]))
        self.refused("add-look", self.cube("crash.cube"), "Name", says="stopped with an error of its own")
        self.assertIn("RuntimeError: boom", self.err.getvalue())
        self.refused("add-look", self.cube("silent.cube"), "Name", says="did not say where it put the look")
        self.refused("add-look", self.cube("picture.jpg"), "Name", says="picture.jpg is not a .cube file.")
        self.refused("add-look", self.home / "gone.cube", "Name", says="There is no ")
        self.refused("add-look", self.cube(), "Name", "--slot", 57, says="There is no place 57.")
        self.refused("add-look", self.cube(), "Name", "--slot", 0, says="There is no place 0.")
        with mock.patch.object(S.subprocess, "run", side_effect=subprocess.TimeoutExpired("look.py", 280)):
            self.refused("add-look", self.cube(), "Name", says="took longer than")
        shutil.rmtree(self.tool / ".venv/lib")
        self.refused("add-look", self.cube(), "Name", says="has to be set up once")
        self.assertFalse(self.call("overview")["looks_ok"])
        self.assertEqual(self.call("looks")["own"], 0)

    def test_my_setup_with_own_looks(self):
        self.save(options={"FalseColor": {"0": 2}}, buttons={"C1": 1}, favourites=[29, 16])
        self.call("build")
        self.call("add-look", self.cube(), "Evening")
        self.assertTrue(self.call("overview")["my"]["stale"])
        answer = self.call("build")
        self.assertEqual(answer["changes"][-2:], ["Favourites: Evening, ClassicChrome", "Own looks: Evening (29)"])
        self.assertEqual(answer["pack"]["version"].split(" + ", 1)[1], "own looks + my setup")
        self.assertEqual((answer["pack"]["real"], self.mod("FilmSims3D", "my")["tested"]), (12, "simulated"))
        Build.verify(self, self.experimental / "looks_pack", self.call("setup")["setup"])
        self.assertFalse(self.call("overview")["my"]["stale"])
        self.assertEqual(S.Pack(self.my_pack).looks()[28], "Evening")
        self.call("remove-look", 29)
        self.assertTrue(self.call("overview")["my"]["stale"])
        self.assertNotIn("Own looks", " ".join(self.call("build")["changes"]))
        Build.verify(self, self.experimental / "master_pack", self.call("setup")["setup"])

    files, verify_mod = Build.files, Build.verify_mod

    def test_the_looks_pack_is_made_again_when_it_has_to(self):
        self.call("add-look", self.cube(), "Evening")
        pack = self.experimental / "looks_pack"
        master = str(self.experimental / "master_pack")

        def other_look():  # as after a crash between the pack and the list
            path = self.tool / "my_looks/looks.json"
            state = json.loads(path.read_text())
            entry = bytearray(base64.b64decode(state["looks"]["29"]["look"]))[:-4]
            entry[300] ^= 1
            state["looks"]["29"]["look"] = base64.b64encode(entry + struct.pack("<I", zlib.crc32(entry))).decode()
            path.write_text(json.dumps(state))

        def damage(name, at):
            data = bytearray((pack / name).read_bytes())
            data[at] ^= 1
            (pack / name).write_bytes(data)

        for what, change in {"gone": lambda: shutil.rmtree(pack), "no tar": lambda: (pack / "MLV2.TAR").write_bytes(b"x"),
                             "one bit of the tar": lambda: damage("MLV2.TAR", 100000), "one bit of the library": lambda: damage("libJit.so", 9000),
                             "one bit of the runner": lambda: damage("run_a7m3_ram_test.py", 5000), "another look": other_look,
                             "a newer big pack": lambda: change_tar(
                                 self.experimental / "master_pack", lambda name, data: data + b"\0" if name == "guard" else data)}.items():
            with self.subTest(what):
                change()
                self.call("build")
                self.assertEqual(self.calls()[-1], ["--base", master])
                self.assertFalse(self.call("overview")["my"]["stale"])

    def test_a_looks_tool_that_does_more_than_looks(self):
        """A pack that agrees with itself, but with one byte changed in the loader."""
        tool = self.tool / "look.py"
        tool.write_text(tool.read_text().replace("out = HERE.parents[1]", "tar[600] ^= 1; out = HERE.parents[1]"))
        self.call("add-look", self.cube(), "Evening")
        self.assertEqual(self.mods_folder().refused(self.experimental / "looks_pack"), "")
        self.refused("build", says="The pack with your own looks could not be made again")
        self.assertFalse(self.my_pack.exists())

    def mods_folder(self):
        return S.Folder(str(self.mods))

    def test_damaged_list(self):
        self.call("add-look", self.cube(), "Evening")
        for content in "{", "[]", '{"looks": {"99": {"name": "x"}}}', '{"looks": {"5": {}}}':
            with self.subTest(content):
                (self.tool / "my_looks/looks.json").write_text(content)
                self.refused("looks", says="The list of your own looks cannot be read")
                self.refused("build")
                self.assertTrue(self.call("overview")["ok"])

    def test_no_room_for_the_copy(self):
        with mock.patch.object(S, "write", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            answer = self.call("add-look", self.cube(), "Evening")
        self.assertIn("The look is in, but the copy of your .cube file could not be kept", answer["said"][-1])
        self.assertEqual(answer["look"]["cube"], None)
        self.assertEqual(answer["preview"], str(self.tool / "my_looks/29.png"))


@unittest.skipUnless(REAL_LOOKS, "the looks tool has not been set up on this Mac (./add-look.sh does it)")
class RealLooks(Stage):
    def test_with_the_real_tool(self):
        tool = self.mods / "tools/looks"
        (tool / ".venv").symlink_to(MODS / "tools/looks/.venv")
        size, steps = 9, [n / 8 for n in range(9)]
        cube = self.home / "Wärme.cube"
        cube.write_text(f"LUT_3D_SIZE {size}\n" + "".join(f"{min(1, r * 1.05):.5f} {g:.5f} {b * .9:.5f}\n" for b in steps for g in steps for r in steps))
        with mock.patch.dict(os.environ, HOME=str(self.home)):  # no photo of the owner is looked for
            answer = self.call("add-look", cube, "Wärme", "--kind", "rec709")
            look = answer["look"]
            self.assertRegex(" ".join(answer["said"]), r"Warme: place \d+ of 56.*Photos: average colour error")
            self.assertNotRegex(" ".join(answer["said"]), r"--|sudo|python|/|New pack")
            self.assertEqual((look["name"], look["own"], look["kind"]), ("Warme", True, "rec709"))
            self.assertEqual(Path(look["preview"]).read_bytes()[:4], b"\x89PNG")
            self.save(buttons={"C3": 1}, favourites=[look["slot"]])
            answer = self.call("build")
            self.assertIn(f"Own looks: Warme ({look['slot']})", answer["changes"])
            self.assertTrue(answer["pack"]["intact"])
            self.assertEqual(Build.simulated(self, "load")["state"], "INSTALLED")
            half = self.home / "half.cube"
            half.write_text("\n".join(cube.read_text().splitlines()[:300]))
            self.refused("add-look", half, "Half", says="half.cube")
            self.call("remove-look", look["slot"])
            self.assertEqual(self.call("looks")["own"], 0)
            self.assertFalse((self.experimental / "looks_pack").exists())
            self.call("build")


class Calls(Stage):
    def line(self, *argv, python=None) -> list:
        return [str(python or self.mods / ".venv/bin/python"), "-B", "-I", str(self.mods / "tools/setup/setup.py"), "--mods", str(self.mods), *argv]

    def start(self, *argv, python=None, stdin=b"") -> tuple:
        done = subprocess.run(self.line(*argv, python=python), input=stdin, capture_output=True, cwd="/")
        self.assertEqual(done.stdout.count(b"\n"), 1, done.stderr.decode())
        return done.returncode, json.loads(done.stdout)

    def test_as_the_app_does(self):
        """With the mods folder's Python and with the Mac's old one: the same answers, and no files left behind."""
        self.save(options={"FalseColor": {"0": 2}}, buttons={"C1": 1})
        before = tree(self.mods)
        for argv in ["overview"], ["mods"], ["setup"], ["looks"], ["tests"], ["remove-look", "5"], ["mods", "nope"], []:
            answers = [self.start(*argv, python=python) for python in (None, "/usr/bin/python3") if python is None or Path(python).exists()]
            self.assertEqual(answers[0][0], 0 if answers[0][1]["ok"] else 1)
            if answers[0][1]["ok"]:
                self.assertEqual(answers, answers[:1] * len(answers))
        self.assertEqual(tree(self.mods).keys() - before.keys(), set())
        for python in None, "/usr/bin/python3":
            self.assertEqual(self.start("save-setup", python=python, stdin='{"version": 1, "favourites": [3]}'.encode())[0], 0)
            self.assertEqual(self.start("build", python=python)[0], 0)
            self.assertEqual(self.start("save-test", "FocusLab", "partly", "--- ä", python=python)[1]["tests"]["FocusLab"]["note"], "--- ä")
        self.assertEqual([path for path in self.mods.rglob("__pycache__") if ".venv" not in path.parts and "pmca" not in path.parts], [])

    def test_samples(self):
        """The samples the app was written against have the shape of the real answers."""
        folder = HERE / "samples"
        if not folder.is_dir():
            self.skipTest("the samples stay in the lab")

        def shape(value, depth=0):
            if isinstance(value, dict):
                return {key: shape(one, depth + 1) for key, one in value.items()} if depth < 3 else "dict"
            return [shape(value[0], depth + 1)] if isinstance(value, list) and value and isinstance(value[0], dict) else type(value).__name__

        for name, real in {"overview": self.call("overview"), "mods": self.call("mods"), "setup": self.call("setup"), "looks": self.call("looks"),
                           "build": self.call("build"), "load-command": self.call("load-command", "v2", Build.report(self))}.items():
            sample = json.loads((folder / f"{name}.json").read_text())
            self.assertEqual(sample.keys(), real.keys(), name)
            for key in "packs", "mods", "looks", "setup", "pack", "my":
                if isinstance(sample.get(key), list):
                    self.assertEqual({tuple(one) for one in sample[key]}, {tuple(one) for one in real[key]}, name)
                elif isinstance(sample.get(key), dict):
                    self.assertEqual(sample[key].keys(), real[key].keys(), name)

    def window(self, answer: dict, *typed: str, close_at: str = "") -> tuple[str, str, int]:
        """Runs the script the way Terminal does, in a window of its own (a pseudo-terminal), with stand-ins for sudo and the loader's Python.
        typed: what to type each time it asks. close_at: closes the window as soon as it shows these words.
        Back come the loader's report, what the window showed, and the number that the script wrote down as the end."""
        out, script = answer["out"], Path(answer["out"]).with_suffix(".command")
        python, sudo = self.mods / ".venv", self.home / "sudo"
        if python.is_symlink():
            python.unlink()
            (python / "bin").mkdir(parents=True)
        for file, text in (python / "bin/python", PYTHON), (sudo, SUDO), (script, answer["script"].replace("/usr/bin/sudo", shlex.quote(str(sudo)))):
            file.write_text(text, "utf-8")
            file.chmod(0o700)
        for end in "", ".pid", ".exit":
            Path(out + end).unlink(missing_ok=True)
        window, inside = pty.openpty()
        # As in Terminal a shell is the first in the window. When the window goes, that shell dies, and with it everything that listens to SIGHUP.
        shell = subprocess.Popen(["/bin/sh", "-c", f"{shlex.quote(str(script))}; exit"], stdin=inside, stdout=inside, stderr=inside, cwd="/",
                                 start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(inside)
        shown, typed, end = b"", list(typed), time.monotonic() + 30
        while time.monotonic() < end and select.select([window], [], [], 30)[0]:
            try:
                piece = os.read(window, 4096)
            except OSError:
                break
            if not piece:
                break
            shown += piece
            if close_at and close_at.encode() in shown:
                break
            if typed and shown.endswith(b"password: "):
                os.write(window, typed.pop(0).encode())
        os.close(window)
        shell.wait(timeout=30)
        (self.mods / "wait").unlink(missing_ok=True)
        self.number = int(Path(out + ".pid").read_text())
        with contextlib.suppress(ProcessLookupError):
            while time.monotonic() < end:
                os.kill(self.number, 0)
                time.sleep(0.02)
        self.assertFalse(script.exists(), "it runs once")
        text = shown.decode()
        self.assertTrue(text.startswith("\x1b]0;A7 Mods\x07\x1b[H\x1b[2J\x1b[3J"), text)
        return Path(out).read_text() if Path(out).exists() else "", text[text.index("3J") + 2:].replace("\r\n", "\n"), int(Path(out + ".exit").read_text())

    def test_load_command(self):
        self.call("build")
        out = Build.report(self)
        ask = "The USB connection needs your Mac password. Nothing shows while you type it.\n\nYour Mac password: \n"
        going = "\nGo back to A7 Mods: it shows each step. Leave this window open until the end.\n"
        over = "\nFinished. A7 Mods says how it went.\nYou can close this window.\n"
        for pack, folder in {"master": "master_pack", "my": "my_pack", "v2": "final_update_v2", "master-old": "master_pack/old_loader"}.items():
            with self.subTest(pack):
                answer = self.call("load-command", pack, out)
                self.assertEqual(answer["out"], out)
                said, shown, code = self.window(answer, "right\n")
                self.assertEqual((json.loads(said.splitlines()[0]), said.splitlines()[1:], code), ({
                    "argv": ["-B", "tools/loader/a7m3_loader.py", "load", f"experimental/{folder}", "--json"], "stdin": "YES\n",
                    "cwd": str(self.mods), "ids": [str(os.getuid()), str(os.getgid())], "parent": self.number}, ["the end"], 3))
                self.assertEqual(shown, f'A7 Mods loads "{next(name for one, _, name, *_ in S.PACKS if one == pack)}" into the camera.\n{ask}{going}{over}')
                (self.mods / ".venv/bin/python").write_text(PYTHON)
        said, shown, _ = self.window(self.call("logs-command", out), "right\n")
        self.assertEqual(json.loads(said.splitlines()[0])["argv"], ["-B", "tools/loader/a7m3_loader.py", "logs", "--json"])
        self.assertEqual(shown, f"A7 Mods reads the mods' logs from the camera. It changes nothing on it.\n{ask}{going}{over}")

    def test_no_password(self):
        """A wrong one three times, Ctrl-C, and a window that is closed before anything is typed: the loader never runs, and the app can tell which it was."""
        answer = self.call("load-command", "v2", Build.report(self))
        said, shown, code = self.window(answer, "wrong\n", "\n", "right\n")
        self.assertIn("password: \nSorry, try again.\nYour Mac password: \nSorry, try again.\nYour Mac password: \n\nGo back to A7 Mods", shown)
        self.assertEqual((len(said.splitlines()), code), (2, 3))
        nothing = "\nNothing was sent to the camera.\nYou can close this window.\n"
        for typed, close_at, code, shows in ((("wrong\n",) * 3, "", 1, "sudo: 3 incorrect password attempts\n" + nothing), (("\x03",), "", 130, nothing),
                                             (("wrong\n", "\x03"), "", 130, nothing), ((), "password: ", 130, "password: ")):
            with self.subTest(typed=typed, close_at=close_at):
                said, shown, wrote = self.window(answer, *typed, close_at=close_at)
                self.assertEqual((said, wrote), ("", code))
                self.assertTrue(shown.endswith(shows), shown)

    def test_a_window_closed_during_the_load(self):
        """The loader goes on to the end, and the app still learns how it went."""
        (self.mods / "wait").touch()
        said, _, code = self.window(self.call("load-command", "v2", Build.report(self)), "right\n", close_at="until the end.")
        self.assertEqual((said.splitlines()[1:], code), (["the end"], 3))

    def test_a_window_that_comes_too_late(self):
        """The app has given up waiting for it and has removed the file. Nothing may start any more."""
        out = Build.report(self)
        text = self.call("load-command", "v2", out)["script"].replace("/usr/bin/sudo", "/usr/bin/false")
        done = subprocess.run(["/bin/sh", "-c", text, str(self.home / "gone.command")], capture_output=True, text=True, timeout=30)
        self.assertEqual((done.stdout, done.stderr, list(Path(out).parent.iterdir())), ("", "", []))

    def test_the_mods_folder_is_gone(self):
        answer = self.call("load-command", "v2", Build.report(self))
        answer["script"] = answer["script"].replace("it'\"'\"'s a7iii-mods", "another folder")
        said, shown, code = self.window(answer)
        self.assertEqual((said, code), ("", 2))
        self.assertIn("another folder: No such file or directory\n\nNothing was sent to the camera.", shown)

    def test_where_the_report_may_go(self):
        """The loader runs as root. It never writes through a link, or into a folder that somebody else can write to."""
        out = Build.report(self)
        folder = Path(out).parent
        (folder / "link").symlink_to("/etc/hosts")
        (folder / "folder").mkdir()
        (folder / "dangling.exit").symlink_to(folder / "nothing")
        (folder / "pointing.pid").symlink_to(folder / "nothing")
        for bad in ("out.jsonl", "/tmp/out.jsonl", str(folder / "none/out"), str(folder / "link"), str(folder / "folder"), str(folder / "dangling"),
                    str(folder / "pointing"), out + "\n", ""):
            with self.subTest(bad):
                self.refused("load-command", "v2", bad)
                self.refused("logs-command", bad)
        folder.chmod(0o777)
        self.refused("load-command", "v2", out)
        folder.chmod(0o700)
        self.refused("load-command", "my", out, says="My setup has not been made yet.")
        self.refused("load-command", "nope", out)
        (self.mods / ".venv").unlink()
        self.refused("load-command", "v2", out, says="python3 -m venv .venv")

    def test_an_old_loader(self):
        loader = self.mods / "tools/loader/a7m3_loader.py"
        for content in None, "raise RuntimeError('x')", "def read_pack(): pass\nclass PackError(Exception): pass", "syntax error":
            with self.subTest(content):
                loader.unlink() if content is None else loader.write_text(content)
                overview = self.call("overview")
                self.assertFalse(any(pack["intact"] for pack in overview["packs"]))
                self.assertIn("missing, damaged or too old", overview["problems"][0])
                self.refused("load-command", "v2", Build.report(self))
                self.refused("build")

    def test_calls_that_make_no_sense(self):
        for argv in [], ["nope"], ["mods", "nope"], ["remove-look", "x"], ["add-look"], ["save-test"], ["load-command", "v2"], ["overview", "more"]:
            with self.subTest(argv):
                self.refused(*argv, says="setup.py")
        for folder in "/", str(self.home), str(self.home / "gone"), "":
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(S.main(["--mods", folder, "overview"]), 1)
            self.assertIn("is not the mods folder.", json.loads(out.getvalue())["error"])

    def test_a_fault_of_its_own(self):
        for error in RuntimeError("{secret}"), KeyError("x"), RecursionError(), KeyboardInterrupt():
            with self.subTest(error), mock.patch.object(S.Folder, "about", side_effect=error):
                self.refused("overview")
        shutil.rmtree(self.experimental / "master_pack")
        self.assertTrue(self.call("overview")["ok"])
        self.refused("setup", says='The pack "Big pack" is not in the mods folder.')
        self.assertEqual(len(self.call("looks")["looks"]), 56)  # from the author's pack


if __name__ == "__main__":
    unittest.main()
