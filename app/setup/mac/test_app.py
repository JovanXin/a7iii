#!/usr/bin/env python3
"""Builds A7 Mods and tests it with stand-ins: no camera, no Terminal window, nothing written into the real mods folder, no window on the screen.
The class Real does the same with the real setup.py, loader and looks tool in a copy of the mods folder; only the camera is simulated there.

  python3 test_app.py [-v] [names]        builds, then runs the tests (--as-is: without building)
  python3 test_app.py pictures [FOLDER]   draws all pages in light and dark and in two sizes (default: shots); "real" after it: with the real setup.py
  python3 test_app.py states FOLDER       draws what is seen only now and then: loading, results, problems, sheets
  python3 test_app.py terminal [end] [password] [load]
                                          three loads through the real Terminal, without a password and with the simulated camera: to the end, the window closed at the password, and closed in the middle.
                                          Each window opens behind the others and is closed again
"""
import atexit
import contextlib
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
TEST, APP = HERE / "test", HERE / "build/A7 Mods.app"
PAGES = ("load", "mods", "buttons", "looks", "test", "help")
CUBE = "TITLE \"Evening\"\nLUT_3D_SIZE 2\n" + "".join(f"{r} {g} {b}\n" for b in (0, 1) for g in (0, 1) for r in (0, 1))


class Stage:
    """A mods folder with the stand-in backend in it, and what the stand-ins have to do."""

    def __init__(self, folder: Path, **fake):
        self.folder, self.home = folder, folder / "a7iii-mods"
        for path, text in {
            "tools/setup/setup.py": (TEST / "fake_backend.py").read_text(), "tools/loader/a7m3_loader.py": "",
            "experimental/master_pack/README.md": (TEST / "guide.md").read_text(), "experimental/master_pack/guides/FocusLab.md": "# Focus Lab\n\nRacks the focus.\n",
            "camera_logs/.keep": "",
        }.items():
            (self.home / path).parent.mkdir(parents=True, exist_ok=True)
            (self.home / path).write_text(text)
        self.cube = folder / "Warm_Evening.cube"
        self.cube.write_text(CUBE)
        self.plan = {}
        self.fake(**fake)
        self.root("success")

    def fake(self, **more):
        self.plan.update(more)
        (self.home / "fake.json").write_text(json.dumps(self.plan))

    def root(self, how: str, **more):
        (self.folder / "root.json").write_text(json.dumps({"how": how, "calls": str(self.folder / "root_calls.jsonl"), "pace": 0.4, "password": 0.3, **more}))

    def mine(self, name: str, what):
        (self.home / "my").mkdir(exist_ok=True)
        (self.home / "my" / name).write_text(json.dumps(what))

    def lines(self, path: Path) -> list:
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def calls(self, command: str = "") -> list:
        return [c for c in self.lines(self.home / "calls.jsonl") if command in ("", c["command"])]

    @property
    def root_calls(self) -> list: return self.lines(self.folder / "root_calls.jsonl")


class RealStage(Stage):
    """A copy of the mods folder with the real setup.py, loader and looks tool. The loader's Python puts a simulated camera in place of USB (test_loader.py, --simulated)."""
    tools, mods = HERE.parents[2] / "dev/port/setup", Path.home() / "a7iii-mods"
    copy = None      # the backend's own tests know how to put such a folder together

    @classmethod
    def ready(cls) -> bool:
        if not (cls.tools / "test_setup.py").exists() or not (cls.mods / ".venv/bin/python").exists(): return False
        if not cls.copy:
            sys.dont_write_bytecode = True
            spec = importlib.util.spec_from_file_location("test_setup", cls.tools / "test_setup.py")
            cls.copy = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.copy)
            cls.copy.setUpModule(); atexit.register(cls.copy._folder.cleanup)
        return True

    def __init__(self, folder: Path, buttons: bool = True):
        self.folder, self.home = folder, folder / "it's a7iii-mods"
        folder.mkdir(exist_ok=True)
        shutil.copytree(self.copy.STAGE, self.home, symlinks=True)
        pack = self.home / "experimental/master_pack"
        if not buttons:      # an older one
            old = next((p for p in (self.mods / "experimental/master_pack", self.copy.PACKS["master_pack"]) if "Button" not in "".join(json.loads((p / "manifest.json").read_text())["files"])), None)
            if not old: raise unittest.SkipTest("every big pack on this Mac has the button mods")
            shutil.rmtree(pack); shutil.copytree(old, pack)
        for name in ("README.md", "guides"):      # for the guide
            source = self.mods / "experimental/master_pack" / name
            if source.is_dir(): shutil.copytree(source, pack / name, dirs_exist_ok=True)
            elif source.exists(): shutil.copy(source, pack / name)
        (self.home / "tools/looks/.venv").symlink_to(self.mods / "tools/looks/.venv")
        (self.home / ".venv").unlink(); (self.home / ".venv/bin").mkdir(parents=True)
        (self.home / ".venv/lib").symlink_to(self.mods / ".venv/lib")
        python, real = self.home / ".venv/bin/python", self.mods / ".venv/bin/python"
        python.write_text(f"""#!/bin/sh
case " $* " in
*" tools/loader/a7m3_loader.py "*) exec '{real}' -B tools/loader/test_loader.py --simulated "$@";;
*) exec '{real}' "$@";;
esac
""")
        python.chmod(0o755)
        self.cube = folder / "Warm Evening.cube"
        n = 17
        self.cube.write_text(f"LUT_3D_SIZE {n}\n" + "".join(f"{min(1, r / (n - 1) * 1.06 + .01):.5f} {g / (n - 1):.5f} {b / (n - 1) * .88:.5f}\n" for b in range(n) for g in range(n) for r in range(n)))
        (folder / "home").mkdir()
        self.env = {"HOME": str(folder / "home"), "A7MODS_ROOT_RUNNER": str(TEST / "sim_root.py")}      # the looks tool looks for .cube files in the Pictures folder
        self.sudo = folder / "sudo"
        self.sudo.write_text(self.copy.SUDO); self.sudo.chmod(0o755)
        self.root("")

    def root(self, camera: str, **more): super().root("", camera=camera, stage=str(self.home), sudo=str(self.sudo), **more)
    def file(self, name: str) -> dict: return json.loads((self.home / "my" / name).read_text())


class App:
    """The real app with its test interface: app("page", "mods") sends a command and gives back the answer."""

    def __init__(self, stage: Stage, home: str = "", program: Path = APP, **env):
        self.stage, self.log = stage, open(stage.folder / "app.log", "ab")
        keep = {k: v for k, v in os.environ.items() if not k.startswith("A7MODS_")}
        self.env = {**keep, "A7MODS_HOME": home or str(stage.home), "A7MODS_ROOT_RUNNER": str(TEST / "fake_root.py"), "A7MODS_FAKE_CAMERA": "none", "A7MODS_TMP": str(stage.folder),
                    "A7MODS_MEMORY": str(stage.folder / "memory.json"), "A7MODS_SELFTEST": "1", "FAKE_SAMPLES": str(TEST / "samples"), "FAKE_ROOT": str(stage.folder / "root.json"),
                    **getattr(stage, "env", {}), **{"A7MODS_" + k.upper(): str(v) for k, v in env.items()}}
        self.env = {k: v for k, v in self.env.items() if v.strip()}
        self.run = subprocess.Popen([str(program / "Contents/MacOS/A7 Mods")], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log)

    def __call__(self, *command, bad: bool = False, limit: float = 60) -> dict:
        self.run.stdin.write(json.dumps(command).encode() + b"\n")
        self.run.stdin.flush()
        if not select.select([self.run.stdout], [], [], limit)[0]: raise AssertionError(f"no answer to {command}")
        line = self.run.stdout.readline()
        if not line: raise AssertionError(f"the app ended at {command}: {self.run.wait()}")
        answer = json.loads(line)
        if not answer["ok"] and not bad: raise AssertionError(f"{command}: {answer.get('error')}")
        return answer

    def settle(self): self("wait", "settled", 30); return self.state
    def ready(self):
        """Ticks what the owner has to tick by hand."""
        for step, how in enumerate(self.state["steps"][:4]):
            if how != "complete": self("tick", step)
    @property
    def state(self) -> dict: return self("state")

    def leave(self, *command):
        """Closes or quits: the app has to end by itself."""
        self.run.stdin.write(json.dumps(command).encode() + b"\n")
        self.run.stdin.flush()
        self.run.wait(20)

    def stop(self):
        with contextlib.suppress(OSError, ValueError): self.run.stdin.close()
        try: self.run.wait(10)
        except subprocess.TimeoutExpired: self.run.kill(); self.run.wait()
        self.run.stdout.close(); self.log.close()


@contextlib.contextmanager
def app_on(stage: Stage, **env):
    one = App(stage, **env)
    try: yield one
    finally: one.stop()


# ---------------------------------------------------------------- a folder that has been in use

LOADED = {"when": "2026-12-25T00:35:47-08:00", "pack": "v2", "state": "INSTALLED"}
SETUP = {"version": 1, "start": ["CinemaHUD", "FalseColor", "FnTiles", "ModsTabLook", "FrameLab"], "options": {"FalseColor": {"0": 2}, "FrameLab": {"0": 3, "5": 1}},
         "buttons": {"C1": 1, "C2": 4, "C3": 0, "Trash": 0}, "favourites": [16, 19, 29, 14]}
TESTS = {"CinemaHUD": {"state": "works", "note": "", "when": "2026-12-25T13:05:00-08:00"}, "FalseColor": {"state": "works", "note": "", "when": "2026-12-25T13:05:00-08:00"},
         "MenuTouchFull": {"state": "broken", "note": "The menu did not react to a tap", "when": "2026-12-25T13:05:00-08:00"},
         "Face120p": {"state": "partly", "note": "The frame came only after changing the Record Setting", "when": "2026-12-25T13:20:00-08:00"}}


def used_stage(folder: Path) -> Stage:
    """As it looks after a few days of use."""
    s = Stage(folder, last_load=LOADED)
    s.mine("setup.json", SETUP); s.mine("tests.json", TESTS); s.mine("pack.json", [SETUP, 1])
    look = {"slot": 29, "name": "Warm Evening", "own": True, "kind": "rec709", "preview": str(TEST / "samples/preview.png"), "cube": str(s.cube)}
    s.mine("looks.json", {"29": look})
    return s


# ---------------------------------------------------------------- tests

SAMPLE = {name: json.loads((TEST / f"samples/{name}.json").read_text()) for name in ("mods", "looks", "overview", "setup")}
MODS = {m["id"]: m for m in SAMPLE["mods"]["mods"]}
USUAL = SAMPLE["setup"]["default"]
JOBS = MODS["ButtonC1"]["options"][0]["choices"]
CONTROLS = {"AXButton", "AXCheckBox", "AXRadioButton", "AXLink", "AXPopUpButton", "AXMenuButton", "AXTextField", "AXTextArea", "AXDisclosureTriangle"}
APPLES = ("_NSTheme", "NSAccessibilityScroller", "NSToolbar", "NSSearchButton")      # the parts of a window that macOS makes and names itself


class Case(unittest.TestCase):
    """Every test has a mods folder of its own."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)      # a call that is still running may write one more line
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.stage = Stage(self.folder)

    def app(self, stage: Stage = None, **env) -> App:
        one = App(stage or self.stage, **env)
        self.addCleanup(one.stop)
        return one

    def ready(self, **env) -> App:
        """The app with a camera on the cable and the checklist done."""
        app = self.app(**{"fake_camera": "mass_storage", **env})
        app.settle()
        app.ready()
        self.assertTrue(app.state["can_load"], app.state["not_ready"])
        return app

    def load(self, app: App, how: str = "", **more) -> dict:
        if how: self.stage.root(how, **{"pace": 0.1, "password": 0.1, **more})
        app("load")
        app("wait", "over", 60)
        return app.settle()

    def alive(self, pid: int) -> bool:
        try: os.kill(pid, 0)
        except ProcessLookupError: return False
        return True

    def until(self, what, seconds: float = 10):
        end = time.time() + seconds
        while not what():
            if time.time() > end: self.fail("waited in vain")
            time.sleep(0.05)


def tree(app: App) -> list: return app("tree")["tree"]
def said(x: dict) -> str: return x["label"] or x["title"] or x["value"]
def words(app: App) -> str: return "\n".join(t for x in tree(app) for t in (x["label"], x["title"], x["value"]) if t).replace("\u2011", "-")


class Pages(Case):
    def test_every_page_draws_and_every_control_has_a_name(self):
        for stage in (self.stage, used_stage(self.folder / "used")):
            app = self.app(stage, fake_camera="mass_storage")
            app.settle()
            expected = {"load": ["What to load", "Get the camera ready", "Load into the camera"], "mods": [m["name"] for m in MODS.values()], "buttons": ["What C1 does", "What Trash does"],
                        "looks": [f"Favourite: {l['name']}" for l in SAMPLE["looks"]["looks"] if not l["own"]], "test": [f"{m['name']}: Partly" for m in MODS.values()], "help": ["Get the logs", "Three rules"]}
            for size in ((980, 680), (1280, 3000)):      # the second one is high enough for the whole list
                app("size", *size)
                for page in PAGES:
                    with self.subTest(page=page, size=size):
                        app("page", page); app("wait", "seconds", 0.5)
                        nodes = tree(app)
                        text = "\n".join(map(said, nodes))
                        if size[1] == 3000:
                            for one in expected[page]: self.assertIn(one, text)
                        nameless = [x for x in nodes if x["role"] in CONTROLS and not (x["label"] or x["title"]) and not x["type"].startswith(APPLES)]
                        self.assertEqual(nameless, [])
                        state = app.state
                        self.assertEqual((state["mods"], state["groups"], len(state["looks"])), (32, 9, 56))
                        self.assertFalse(state["onscreen"]); self.assertFalse(state["active"])
                        self.assertLess(state["stall"], 1)
            app.stop()

    def test_each_mod_says_what_the_data_says(self):
        app = self.app()
        app.settle(); app("size", 1280, 2600); app("page", "mods")
        for m in MODS.values():
            with self.subTest(mod=m["id"]):
                app("mod", m["id"]); app("wait", "seconds", 0.15)
                text = words(app)
                for one in (m["what"], *m["how"], *m["needs"], *filter(None, [m["warning"]]), *(MODS[o]["name"] for o in m["not_with"])): self.assertIn(one, text)
                if m["kind"] != "button":
                    for o in m["options"]: self.assertIn(o["label"], text)
                real = m["tested"] in ("real", "real-elsewhere")
                rows = [said(x) for x in tree(app) if said(x).startswith(m["name"] + ", ")]
                self.assertEqual([r.split(", ")[1] for r in rows], ["Ran on real cameras" if real else "Only simulated so far"])

    def test_search(self):
        app = self.app()
        app.settle(); app("page", "mods"); app("wait", "seconds", 0.4)
        def shown(): return [m["name"] for m in MODS.values() if any(said(x).startswith(m["name"] + ", ") for x in tree(app))]
        app("search", "palette"); app("wait", "seconds", 0.4)
        self.assertEqual(shown(), ["False Color"])
        app("search", "pre-cap"); app("wait", "seconds", 0.4)
        self.assertIn("Pre-Capture", shown())
        app("search", "zzz"); app("wait", "seconds", 0.4)
        self.assertEqual(shown(), []); self.assertIn("No mod fits", words(app))

    def test_the_guide(self):
        app = self.app()
        app.settle(); app("page", "help"); app("press", "Open the guide"); app("wait", "seconds", 0.8)
        text = words(app)
        for one in ("Before the first load", "goes to the next of the 56 looks", "./load-mod.sh master", "Focus Lab"): self.assertIn(one, text)
        self.assertFalse(app.state["onscreen"])

    def test_one_picture_and_quit(self):
        for dark in (0, 1):
            out = self.folder / f"{dark}.png"
            app = self.app(selftest="", snapshot=out, size="1100x700", dark=dark, page="help", fake_camera="mass_storage")
            self.assertEqual(app.run.wait(30), 0)
            data = out.read_bytes()
            wide, high = (int.from_bytes(data[n:n + 4], "big") for n in (16, 20))
            self.assertEqual(data[:4], b"\x89PNG"); self.assertGreaterEqual(wide, 1100); self.assertAlmostEqual(wide / 1100, high / 700, 2)
            self.assertGreater(len(data), 30_000)

    def test_a_pack_without_button_mods(self):
        self.stage.fake(no_buttons=True)
        app = self.app()
        app.settle(); app("page", "buttons"); app("wait", "seconds", 0.4); text = words(app)
        self.assertIn("has no button mods yet", text); self.assertNotIn("Give a button a job", text)
        app("page", "looks"); app("wait", "seconds", 0.4); self.assertIn("has no button mods yet", words(app))

    def test_menus_and_keys(self):
        app = self.app()
        app.settle()
        menu = app("menu")["menu"]
        for one in ("File > Add a Look… [o]", "Edit > Search the Mods [f]", "View > Load [1]", "View > Help [6]", "A7 Mods > Quit A7 Mods [q]", "Help > A7 Mods Help [?]"): self.assertIn(one, menu)


class MySetup(Case):
    def test_a_new_setup_is_not_a_changed_one(self):
        state = self.app().settle()
        self.assertEqual(state["setup"], USUAL)
        self.assertFalse(state["needs_build"] or state["has_setup"])
        self.assertEqual(state["pack"], "v2")      # nothing was ever loaded: the pack that ran on real cameras as a whole

    def test_changes_reach_save_setup_and_build(self):
        app = self.app()
        app.settle()
        app("option", "FalseColor", 0, 2); app("option", "FrameLab", 5, 1)
        app("button", "C1", 1); app("button", "Trash", 5)
        app("start", "FrameLab", True); app("start", "FnTiles", False)
        app("favourite", 21); app("favourite", 29); app("dragfavourite", 0, 3); app("movefavourite", 29, -1)
        state = app.settle()
        favourites = [f for f in USUAL["favourites"] if f != 21] + [29]
        favourites.insert(2, favourites.pop(0))
        favourites[-1], favourites[-2] = favourites[-2], favourites[-1]
        want = {"version": 1, "start": ["CinemaHUD", "FalseColor", "FrameLab", "ModsTabLook"], "options": {"FalseColor": {"0": 2}, "FrameLab": {"5": 1}},
                "buttons": {"C1": 1, "C2": 0, "C3": 0, "Trash": 5}, "favourites": favourites}
        sent = self.stage.calls("save-setup")[-1]["input"]
        self.assertEqual({**sent, "start": sorted(sent["start"])}, want)
        self.assertEqual(state["setup"]["options"], want["options"])
        self.assertTrue(state["needs_build"] and state["has_setup"])
        app("page", "mods"); app("wait", "seconds", 0.4)
        app("press", "Make the pack"); state = app.settle()
        self.assertTrue(state["just_built"]); self.assertFalse(state["needs_build"])
        self.assertIn(f"C1: {JOBS[1]}", state["changes"])
        order = [c["command"] for c in self.stage.calls()]
        self.assertLess(len(order) - order[::-1].index("save-setup"), order.index("build") + 1)
        self.assertEqual(json.loads((self.stage.home / "my/setup.json").read_text())["buttons"]["Trash"], 5)
        app("page", "buttons"); app("wait", "seconds", 0.4); text = words(app)
        self.assertIn("Custom Button 1 for C1, Custom Button 4 for Trash", text)
        self.assertIn("My setup is ready to load.", text)

    def test_back_to_the_big_pack(self):
        app = self.app()
        app.settle()
        app("option", "FalseColor", 0, 3); app("start", "FalseColor", False); self.assertTrue(app.settle()["needs_build"])
        app("page", "mods"); app("mod", "FalseColor"); app("wait", "seconds", 0.4)
        app("press", "Back to the big pack's settings"); state = app.settle()
        self.assertEqual(sorted(state["setup"]["start"]), sorted(USUAL["start"])); self.assertEqual(state["setup"]["options"], {})
        self.assertFalse(state["needs_build"])

    def test_at_most_twelve_favourites(self):
        app = self.app()
        app.settle()
        free = next(n for n in range(1, 57) if n not in USUAL["favourites"])
        app("favourite", free)
        self.assertEqual(app.settle()["setup"]["favourites"], USUAL["favourites"])
        app("favourite", USUAL["favourites"][0]); app("favourite", free)
        self.assertEqual(app.settle()["setup"]["favourites"], USUAL["favourites"][1:] + [free])
        app("page", "looks"); app("wait", "seconds", 0.4)
        self.assertIn("take one out first", words(app))

    def test_quick_changes_make_one_write_and_the_last_one_wins(self):
        app = self.app()
        app.settle()
        for n in (1, 2, 3, 4): app("option", "FalseColor", 0, n)
        app.settle()
        self.assertEqual([c["input"]["options"] for c in self.stage.calls("save-setup")], [{"FalseColor": {"0": 4}}])

    def test_a_change_during_a_slow_save_is_not_lost_and_writes_never_overlap(self):
        self.stage.fake(slow={"save-setup": 0.8, "save-test": 0.5, "build": 0.5})
        app = self.app()
        app.settle()
        app("option", "FalseColor", 0, 1); app("wait", "seconds", 0.6)      # the first save is on its way
        app("option", "FalseColor", 0, 2); app("test", "CinemaHUD", "works"); app("makepack")
        state = app.settle()
        self.assertEqual(state["setup"]["options"], {"FalseColor": {"0": 2}})
        self.assertFalse(state["needs_build"])
        self.assertLess(state["stall"], 1)
        writes = sorted((t["begin"], t["end"]) for t in self.stage.lines(self.stage.home / "times.jsonl") if t["command"] in ("save-setup", "save-test", "build", "add-look"))
        self.assertGreaterEqual(len(writes), 4)
        for (_, end), (begin, _) in zip(writes, writes[1:]): self.assertLessEqual(end, begin + 0.01)

    def test_warnings_are_shown_in_full(self):
        said = "C2 has two jobs, Button C2 (False Color) and Frame Lab (Grid key C2): set Button C2 to Off or choose another Grid key in Frame Lab."
        self.stage.fake(warnings=[said])
        app = self.app()
        app.settle(); app("page", "buttons"); app("button", "C2", 4); app.settle(); app("wait", "seconds", 0.4)
        self.assertIn(said, words(app))

    def test_a_save_that_fails_can_be_tried_again(self):
        self.stage.fake(refuse={"save-setup": "The disk is full."})
        app = self.app()
        app.settle(); app("page", "mods"); app("option", "FalseColor", 0, 2)
        self.until(lambda: "save-setup" in app.state["troubles"])
        app("wait", "seconds", 0.4); self.assertIn("Your last change could not be saved.", words(app))
        self.stage.fake(refuse={}); app("press", "Try again"); state = app.settle()
        self.assertEqual((state["troubles"], state["setup"]["options"]), ({}, {"FalseColor": {"0": 2}}))

    def test_a_pack_that_cannot_be_made(self):
        self.stage.fake(refuse={"build": "The big pack is not intact, so nothing can be made from it."})
        app = self.ready()
        app("button", "C1", 1); app.settle(); app("choose", "my"); state = self.load(app)
        self.assertEqual(state["outcome"]["state"], "STOPPED")
        self.assertIn("The big pack is not intact", state["outcome"]["why"])
        self.assertEqual(self.stage.root_calls, [])

    def test_the_last_change_is_saved_when_the_app_is_quit(self):
        for n, how in enumerate(("quit", "close"), 1):
            with self.subTest(how=how):
                app = self.app()
                app.settle(); app("option", "FalseColor", 0, n); app("test", "CinemaHUD", "partly"); app("note", "CinemaHUD", f"too small {n}")
                app.leave(how, True)
                self.assertEqual(json.loads((self.stage.home / "my/setup.json").read_text())["options"], {"FalseColor": {"0": n}})
                self.assertEqual(json.loads((self.stage.home / "my/tests.json").read_text())["CinemaHUD"]["note"], f"too small {n}")

    def test_a_backend_that_hangs_does_not_keep_the_app_from_quitting(self):
        self.stage.fake(hang=["save-setup"])
        app = self.app()
        app.settle(); app("option", "FalseColor", 0, 2); begun = time.time()
        app.leave("quit", True)
        self.assertLess(time.time() - begun, 9)


class LooksAndTests(Case):
    def test_add_and_take_out_a_look(self):
        app = self.app()
        app.settle()
        a = app("addlook", str(self.stage.cube), "Warm Evening", None, None)
        self.assertEqual((a["slot"], a["name"]), (29, "Warm Evening")); self.assertIn("very close", a["fit"])
        a = app("addlook", str(self.stage.cube), "Night", "slog3", 7)
        self.assertEqual(a["slot"], 7)
        first, second = (c["args"] for c in self.stage.calls("add-look"))
        self.assertEqual((first[1:], second[1:]), (["Warm Evening"], ["Night", "--slot", "7", "--kind", "slog3"]))
        self.assertEqual(Path(first[0]).name, self.stage.cube.name)
        self.assertFalse(Path(first[0]).exists())      # the tool worked on a copy, and the copy is gone
        self.assertTrue(self.stage.cube.exists())
        state = app.settle()
        self.assertEqual([l["slot"] for l in state["looks"] if l["own"]], [7, 29]); self.assertTrue(state["needs_build"])
        app("removelook", 7)
        self.assertEqual([l["slot"] for l in app.settle()["looks"] if l["own"]], [29])

    def test_a_file_that_is_no_look(self):
        bad = self.folder / "holiday.cube"; bad.write_text("no table in here")
        app = self.app()
        app.settle()
        self.assertIn("is not a .cube file", app("addlook", str(bad), "Holiday", None, None)["trouble"])
        self.assertIn("could not be read", app("addlook", str(self.folder / "gone.cube"), "Gone", None, None)["trouble"])

    def test_the_sheet_adds_the_look(self):
        app = self.app()
        app.settle(); app("page", "looks"); app("drop", str(self.stage.cube)); app("wait", "seconds", 0.8)
        self.assertIn("Warm Evening", words(app)); self.assertFalse(app.state["onscreen"])
        app("press", "Add the look"); app.settle(); app("wait", "seconds", 0.6)
        self.assertIn("“Warm Evening” is in place 29", words(app))
        app("press", "Done"); app("wait", "seconds", 0.6); self.assertFalse(app.state["onscreen"])

    def test_without_the_looks_tool(self):
        self.stage.fake(looks_ok=False)
        app = self.app()
        app.settle(); app("page", "looks"); app("wait", "seconds", 0.4)
        self.assertFalse(app.state["can_add_look"]); self.assertIn("add-look.sh", words(app))

    def test_marks_and_notes(self):
        app = self.app()
        state = app.settle()
        self.assertEqual(state["order"], sorted(MODS, key=lambda m: MODS[m]["test_order"]))
        app("test", "CinemaHUD", "broken"); app("note", "CinemaHUD", "n"); app("note", "CinemaHUD", "no picture"); app("test", "FalseColor", "works"); app.settle()
        self.assertEqual(self.stage.calls("save-test")[-1]["args"][:1], ["CinemaHUD"] if len(self.stage.calls("save-test")) == 3 else ["FalseColor"])
        saved = json.loads((self.stage.home / "my/tests.json").read_text())
        self.assertEqual((saved["CinemaHUD"]["state"], saved["CinemaHUD"]["note"], saved["FalseColor"]["state"]), ("broken", "no picture", "works"))
        self.assertEqual(app.state["tested"], 2)
        app("test", "CinemaHUD", "none"); app.settle()
        self.assertNotIn("CinemaHUD", json.loads((self.stage.home / "my/tests.json").read_text()))


class Camera(Case):
    def test_states(self):
        app = self.app()
        app.settle(); app.ready()
        for plan, usb, cable, load, says in (("none", "complete", "active", False, "Straight into the Mac"), ("pc_remote", "active", "complete", False, "The camera is on PC Remote; change it to Mass Storage"),
                                             ("auto", "active", "complete", False, "The camera is on Auto"), ("other", "active", "complete", False, "another mode"), ("service", None, None, False, "busy with an earlier try"),
                                             ("model:ILCE-7RM4", None, None, False, "ILCE-7RM4"), ("mass_storage", "complete", "complete", True, "Your A7 III is connected.")):
            with self.subTest(plan=plan):
                app("camera", plan); app("wait", "camera", 5, plan); state = app.state
                if plan == "none" and state["steps"][4] != "complete": app("tick", 4); state = app.state
                self.assertEqual(state["can_load"], load, state["not_ready"])
                if usb: self.assertEqual((state["steps"][4], state["steps"][5]), (usb, cable))
                self.assertIn(says, " ".join(state["says"]))

    def test_it_follows_the_cable_live(self):
        app = self.app(fake_camera="none:1,pc_remote:1,mass_storage")
        for key in ("none", "pc_remote", "mass_storage"): app("wait", "camera", 5, key)

    def test_a_card_is_put_away_first(self):
        app = self.app(fake_camera="mass_storage+card")
        app.settle(); app("tick", 0); app("tick", 1); state = app.state
        self.assertEqual(state["steps"][2], "active"); self.assertIn("still a card", state["says"][2])
        app("press", "Eject the card"); app("wait", "seconds", 0.3)
        self.assertEqual(app.state["unmounted"], ["disk99"]); self.assertIn("You can take the card out", app.state["says"][2])

    def test_the_macs_own_lists(self):
        """The real notifications of macOS, which every other test leaves out. There may be no USB device on this Mac, so a small RAM disk that is not mounted is plugged in and out.
        The owner's camera may be connected: it is only seen in macOS's list, as always, and has to be there in the end as well."""
        app = self.app(fake_camera="real"); app.settle(); app("wait", "seconds", 0.5); connected = app.state["camera"]
        self.assertRegex(connected, "^(none|mass_storage|pc_remote|auto|service|other|model:.*)$"); app.stop()
        app = self.app(fake_camera="real:image"); app.settle()
        log = lambda: (self.folder / "app.log").read_text()
        made = subprocess.run(["/usr/bin/hdiutil", "attach", "-nomount", "ram://2048"], capture_output=True, text=True)
        if made.returncode: self.skipTest(made.stderr)
        disk = made.stdout.strip()
        try: self.until(lambda: f"disk: {disk.removeprefix('/dev/')} " in log() and "usb: something was plugged in or out" in log())
        finally: subprocess.run(["/usr/bin/hdiutil", "detach", disk], capture_output=True, check=True)
        seen = log().count("usb: something"); self.until(lambda: log().count("usb: something") > seen or seen > 1)
        self.assertEqual((app.state["camera"], app.state["disks"]), (connected, [])); self.assertNotIn("no notification", log())

    def test_usb_numbers(self):
        a = self.app()("usb", {"product": 0x0C02, "name": "ILCE-7M3"}, {"product": 0x0C34, "name": "ILCE-7M3"}, {"product": 0x0C01, "name": None}, {"product": 0x0336, "name": None},
                       {"product": 0x0BBB, "name": "ILCE-7M3"}, {"product": 0x0C02, "name": "ILCE-7RM3"}, {"product": 0x0CE6, "name": "DualSense Wireless Controller"})
        self.assertEqual(a["states"], ["mass_storage", "pc_remote", "auto", "service", "other", "model:ILCE-7RM3", ""])


class Loading(Case):
    def test_success(self):
        app = self.ready()
        self.assertIn("Ready. A Terminal window will ask for your Mac password.", words(app))
        self.stage.root("success", pace=0.3, password=1); app("load"); app("wait", "password", 10)
        self.assertTrue(app.state["awake"]); self.assertFalse(app.state["can_load"])
        app("load"); app("logs")      # a second press does nothing
        app("wait", "running", 10); app("wait", "line", 20, "Starting the loader"); state = app.state
        self.assertTrue(state["awake"])
        text = words(app)
        self.assertIn("Loading “The author's 12” into the camera", text); self.assertIn("leave the Terminal window open until this is done", text)
        held = lambda: any(f"pid {app.run.pid}(" in l and "PreventUserIdleSystemSleep" in l for l in subprocess.run(["/usr/bin/pmset", "-g", "assertions"], capture_output=True, text=True).stdout.splitlines())
        self.assertTrue(held())      # macOS itself says that this app keeps the Mac awake
        app("wait", "over", 40); state = app.settle()
        self.assertFalse(held())
        self.assertEqual((state["outcome"]["state"], state["outcome"]["sentence"], state["outcome"]["kind"]), ("INSTALLED", "The mods are in the camera.", "good"))
        self.assertGreaterEqual(len(state["outcome"]["steps"]), 3); self.assertFalse(state["awake"])
        self.assertEqual(state["steps"][:4], ["active", "upcoming", "upcoming", "upcoming"])      # the next load starts with an empty checklist
        text = words(app)
        for one in state["outcome"]["steps"]: self.assertIn(one, text)
        self.assertEqual(len(self.stage.root_calls), 1); call = self.stage.root_calls[0]
        command = self.stage.calls("load-command")
        self.assertEqual([c["args"][0] for c in command], ["v2"])
        out = Path(command[0]["args"][1])
        self.assertEqual(call["script"], f"#!/bin/sh\n# The stand-in for Terminal never runs this: load v2 > {out}\n")      # as the backend wrote it
        self.assertEqual((Path(call["file"]), call["mode"], Path(call["file"]).exists()), (out.with_suffix(".command"), 0o700, False))
        self.assertEqual(out.parent.stat().st_mode & 0o777, 0o700)
        self.assertNotEqual(call["group"], os.getpgid(app.run.pid))
        app("press", "Go to the test list"); self.assertEqual((app.state["page"], app.state["phase"]), ("test", "idle"))

    def test_the_other_ends(self):
        app = self.ready()
        for how, end, kind, says in (("success2", "INSTALLED", "good", ""), ("noexit", "INSTALLED", "good", ""), ("refused", "NOT INSTALLED", "bad", "did not pause"), ("cable", "NOT INSTALLED", "bad", "USB connection broke"),
                                     ("bluetooth", "NOT INSTALLED", "bad", "Bluetooth"), ("auto", "NOT INSTALLED", "bad", ""), ("unknown", "UNKNOWN", "unsure", "could not be read"), ("killed", "UNKNOWN", "unsure", "stopped before"),
                                     ("crash", "UNKNOWN", "unsure", "stopped before"), ("wrong", "STOPPED", "bad", "password was not accepted"), ("strange", "STOPPED", "bad", "loader did not start"),
                                     ("silent", "UNKNOWN", "unsure", "stopped before"), ("noterminal", "STOPPED", "bad", "Terminal window for your password did not open")):
            with self.subTest(how=how):
                app("dismiss"); app.ready(); more = {"lines": "success"} if how in ("noexit", "killed", "crash") else {}
                o = self.load(app, how, **more)["outcome"]
                self.assertEqual((o["state"], o["kind"]), (end, kind)); self.assertIn(says, o["why"]); self.assertTrue(o["steps"])
                self.assertNotRegex(" ".join(o["steps"] + o["notes"]), r"load-mod\.sh|sudo|run the load")
                if how == "crash": self.assertIn("MemoryError", "\n".join(app.state["lines"]))
                if how == "noterminal": self.assertIn("Unable to find application", o["detail"])
                if end == "STOPPED": self.assertEqual(o["sentence"], "Nothing was sent to the camera.")

    def test_while_terminal_waits_for_the_password(self):
        app = self.ready()
        self.stage.root("cancel", opens=1.5, password=3); app("load"); app("wait", "opening", 5); app("wait", "seconds", 0.4)
        self.assertIn("Opening Terminal", words(app)); self.assertNotIn("A Terminal window has opened", words(app))
        app("wait", "password", 5); app("wait", "seconds", 0.4); text = words(app)
        for one in ("Type your Mac password in Terminal", "A Terminal window has opened. Type your Mac password there and press Return. Nothing shows while you type.",
                    "If macOS asks whether “Terminal” may access files on a removable volume, click Allow.", "To stop here, close that window and click Terminate."): self.assertIn(one, text)
        app("press", "Show the Terminal window"); self.assertEqual(app.state["terminal_shown"], 1)
        app("wait", "idle", 10)
        app("page", "help"); self.stage.root("logs", password=1.5); app("logs"); app("wait", "password", 5); app("wait", "seconds", 0.4)
        self.assertIn("A Terminal window has opened.", words(app)); app("press", "Show the Terminal window"); self.assertEqual(app.state["terminal_shown"], 2)
        app("wait", "over", 40)

    def test_macos_asks_about_the_camera_when_the_loader_starts(self):
        app = self.ready()
        self.stage.root("success", quiet_at=3, quiet=1.5, pace=0.1, password=0.1); app("load"); app("wait", "line", 10, "Connecting to the camera"); app("wait", "seconds", 0.4)
        self.assertIn("click Allow. That is the camera.", words(app))
        app("wait", "line", 20, "Sending the mods"); app("wait", "seconds", 0.3); self.assertNotIn("click Allow", words(app))      # nothing left to ask
        app("wait", "over", 40)

    def test_terminal_never_opens_or_opens_too_late(self):
        app = self.ready(patience=0.05)      # it waits one and a half seconds, and not half a minute
        for how, more in (("neveropens", {}), ("success", {"opens": 3})):
            with self.subTest(how=how):
                app("dismiss"); app.ready(); o = self.load(app, how, **more)["outcome"]
                self.assertEqual((o["state"], o["why"]), ("STOPPED", "The Terminal window for your password did not open.")); self.assertTrue(o["steps"])
                self.assertEqual(list((self.folder / "A7 Mods").glob("*.command")), [])
        app("wait", "seconds", 2.5)
        self.assertEqual(self.stage.root_calls, []); self.assertEqual(list((self.folder / "A7 Mods").glob("*.pid")), [])      # nothing starts behind the owner's back
        self.assertEqual(app.state["outcome"]["state"], "STOPPED")

    def test_the_terminal_window_was_closed(self):
        app = self.ready()
        for how in ("cancel", "ctrl-c"):
            state = self.load(app, how)
            self.assertEqual((state["phase"], state["cancelled"], state["awake"]), ("idle", True, False)); self.assertNotIn("outcome", state)
            self.assertTrue(state["can_load"])      # the checklist stays as it was
            self.assertIn("No password was typed. Nothing was sent to the camera.", words(app))

    def test_my_setup_is_made_before_it_is_loaded(self):
        app = self.ready(fake_camera="mass_storage")
        app("button", "C1", 1); app.settle(); app("choose", "my"); self.stage.fake(slow={"build": 0.5}); state = self.load(app, "success")
        self.assertEqual(state["outcome"]["state"], "INSTALLED")
        order = [c["command"] for c in self.stage.calls() if c["command"] in ("save-setup", "build", "load-command")]
        self.assertEqual(order, ["save-setup", "build", "load-command"])
        self.assertEqual(self.stage.calls("load-command")[0]["args"][0], "my")
        app("dismiss"); app.ready(); self.load(app)
        self.assertEqual(len(self.stage.calls("build")), 1)      # nothing changed since: not made again

    def test_nothing_starts_before_the_checklist_is_done(self):
        app = self.app(fake_camera="mass_storage")
        app.settle(); app("load"); app("wait", "seconds", 0.5)
        self.assertEqual((app.state["phase"], self.stage.root_calls), ("idle", []))
        self.assertEqual(app.state["not_ready"], "Next: check the battery.")

    def test_a_damaged_pack_and_a_missing_loader(self):
        self.stage.fake(damaged=["v2"], problems=["The pack \"The author's 12\" is not intact. MLV2.TAR has the wrong checksum. Do not load it."])
        app = self.app(fake_camera="mass_storage")
        app.settle(); app.ready()
        self.assertIn("damaged", app.state["not_ready"]); self.assertIn("wrong checksum", words(app))
        self.stage.fake(damaged=[], python_ok=False, problems=["The loader's own Python is missing, so nothing can be loaded yet."])
        app("press", "Look again"); app.settle(); app("wait", "seconds", 0.4)
        self.assertFalse(app.state["can_load"]); self.assertIn("Open Terminal and paste this line:", words(app))
        app("press", "Copy the line")
        self.assertEqual(app.state["copied"], f"cd {self.stage.home} && python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt")

    def test_logs(self):
        app = self.app(fake_camera="mass_storage")
        app.settle(); app("page", "help"); self.stage.root("logs", pace=0.1, password=0.1); app("wait", "seconds", 0.3); app("press", "Get the logs"); app("wait", "over", 40)
        self.assertEqual(app.state["outcome"]["state"], "LOGS"); app("wait", "seconds", 0.4)
        self.assertIn("The logs are on your Mac.", words(app)); self.assertEqual(self.stage.calls("logs-command")[0]["args"], [str(next((self.folder / "A7 Mods").glob("logs-*.jsonl")))])
        app("press", "Done"); self.stage.root("nologs", pace=0.1, password=0.1); app("logs"); app("wait", "over", 40)
        self.assertEqual(app.state["outcome"]["state"], "NO LOGS")

    def test_last_choice_is_remembered(self):
        stage = used_stage(self.folder / "used")
        app = self.app(stage)
        self.assertEqual(app.settle()["pack"], "master")
        app("choose", "my"); app.stop()
        self.assertEqual(self.app(stage).settle()["pack"], "my")


class Closing(Case):
    def test_it_asks_while_it_loads_and_picks_the_load_up_again(self):
        app = self.ready()
        self.stage.root("success", pace=1.2, password=0.2); app("load"); app("wait", "running", 10)
        asked = app("close", False)["questions"]
        self.assertEqual(len(asked), 1); self.assertIn("keep the cable in", asked[0])
        self.assertEqual(app("quit", False)["questions"][1:], asked)
        self.assertEqual(app.state["phase"], "running")
        app.leave("close", True)
        pid = self.stage.root_calls[0]["pid"]
        self.assertTrue(self.alive(pid))      # the loader is never stopped by the app
        again = self.app(fake_camera="mass_storage")
        again("wait", "running", 10); again("wait", "over", 60)
        self.assertEqual(again.state["outcome"]["state"], "INSTALLED"); self.assertEqual(len(self.stage.root_calls), 1)

    def test_a_number_that_belongs_to_another_program_now(self):
        """The Mac was restarted in the middle of a load: its process is gone, and something else may have its number."""
        other = subprocess.Popen(["/bin/sleep", "60"]); self.addCleanup(other.wait); self.addCleanup(other.kill)
        folder = self.folder / "A7 Mods"; folder.mkdir()
        out = folder / "load-1.jsonl"; out.write_text((TEST / "loader/success.jsonl").read_text().splitlines(True)[0])
        number = folder / "load-1.jsonl.pid"; number.write_text(f"{other.pid}\n"); os.utime(number, (time.time() - 3600,) * 2)
        (self.folder / "memory.json").write_text(json.dumps({"running": json.dumps({"out": str(out), "since": time.time() - 3600, "pack": "gone", "name": "Some pack"})}))
        app = self.app(fake_camera="mass_storage"); app("wait", "done", 15); state = app.settle()
        self.assertEqual((state["outcome"]["state"], state["outcome"]["sentence"]), ("UNKNOWN", "It is not certain that the mods are in the camera."))

    def test_the_terminal_window_is_still_waiting(self):
        app = self.ready()
        self.stage.root("cancel", opens=1, password=3); app("load"); app("wait", "opening", 10)
        asked = app("close", False)["questions"]; app("wait", "password", 10); app("close", False)
        for one in app("close", False)["questions"]: self.assertIn("The Terminal window is still waiting for your password.", one); self.assertIn("close that window too", one)
        self.assertEqual(len(asked), 1); app("wait", "idle", 10)

    def test_the_terminal_window_outlives_the_app(self):
        for how, opens, end in (("success", 0, "over"), ("success", 3, "over"), ("cancel", 0, "idle"), ("ctrl-c", 0, "idle")):
            with self.subTest(how=how, opens=opens):
                app = self.ready(); app("dismiss")
                self.stage.root(how, opens=opens, password=5, pace=0.1); calls = len(self.stage.root_calls); app("load"); app("wait", "opening" if opens else "password", 10); app.leave("close", True)
                again = self.app(fake_camera="mass_storage"); again("wait", "opening" if opens else "password", 4)
                self.assertTrue(again.state["awake"])
                again("load"); again("wait", end, 30); state = again.state      # nobody starts a second one
                self.assertEqual(len(self.stage.root_calls), calls + 1)
                if how == "success": self.assertEqual(state["outcome"]["state"], "INSTALLED")
                else: self.assertTrue(state["cancelled"]); self.assertIn("No password was typed. Nothing was sent to the camera.", words(again))
                again.stop()

    def test_nothing_is_left_of_a_window_that_was_closed_in_the_meantime(self):
        """The app was closed while Terminal waited, and then the window as well. The next start says nothing about it, and nothing can start any more."""
        app = self.ready()
        self.stage.root("cancel", password=1); app("load"); app("wait", "password", 10); app.leave("close", True)
        pid = self.stage.root_calls[0]["pid"]; self.until(lambda: not self.alive(pid))
        state = self.app(fake_camera="mass_storage").settle()
        self.assertEqual((state["phase"], state["cancelled"], json.loads((self.folder / "memory.json").read_text()).get("running")), ("idle", False, None))
        script = self.folder / "A7 Mods/load-1.command"; script.write_text("#!/bin/sh\n")      # one that Terminal never ran
        (self.folder / "memory.json").write_text(json.dumps({"running": json.dumps({"out": str(script.with_suffix(".jsonl")), "since": time.time() - 3600, "pack": "v2"})}))
        self.assertEqual(self.app(fake_camera="mass_storage").settle()["phase"], "idle"); self.assertFalse(script.exists())

    def test_the_real_question(self):
        app = self.ready()
        self.stage.root("success", pace=4, password=0.2); app("load"); app("wait", "running", 10)
        pid = self.stage.root_calls[0]["pid"]
        self.addCleanup(lambda: self.alive(pid) and os.kill(pid, signal.SIGTERM))
        for how in ("close", "quit"):
            app(how); app("wait", "seconds", 0.7); text = words(app)
            self.assertIn("The mods are still going into the camera.", text); self.assertIn("keep the cable in", text); self.assertFalse(app.state["onscreen"])
            app("press", "Keep It Open"); app("wait", "seconds", 0.7)
            self.assertNotIn("The mods are still going into the camera.", words(app)); self.assertEqual(app.state["phase"], "running")
        app("close"); app("wait", "seconds", 0.7); app.leave("press", "Close Anyway")
        time.sleep(0.5); self.assertTrue(self.alive(pid))

    def test_it_shows_how_a_load_ended_in_the_meantime(self):
        app = self.ready()
        self.stage.root("refused", pace=0.4, password=0.2); app("load"); app("wait", "running", 10); app.leave("quit", True)
        pid = self.stage.root_calls[0]["pid"]
        self.until(lambda: not self.alive(pid), 30)
        again = self.app(fake_camera="mass_storage"); again.settle(); again("wait", "over", 10)
        self.assertEqual(again.state["outcome"]["state"], "NOT INSTALLED")
        again.stop(); self.assertNotIn("outcome", self.app().settle())      # shown once

    def test_it_closes_without_a_word_when_nothing_is_going_on(self):
        for how in ("close", "quit"):
            app = self.app(); app.settle(); app.leave(how, False)


class ModsFolder(Case):
    def test_none(self):
        app = self.app(home=str(self.folder / "nowhere"))
        app("wait", "seconds", 0.5); state = app.state
        self.assertEqual(state["home"], ""); self.assertIn("Where is the folder with the mods?", words(app))
        self.assertFalse(app("pick", str(self.folder))["picked"] and app.state["home"] != str(self.stage.home))
        (self.folder / "empty").mkdir(); self.assertFalse(app("pick", str(self.folder / "empty"))["picked"])
        self.assertTrue(app("pick", str(self.stage.home))["picked"]); self.assertEqual(app.settle()["mods"], 32)

    def test_two_folders_above_the_app(self):
        inside = self.stage.home / "app/A7 Mods.app"
        shutil.copytree(APP, inside, symlinks=True)
        app = self.app(home=" ", program=inside)
        self.assertEqual(Path(app.settle()["home"]).resolve(), self.stage.home.resolve())

    def test_without_the_setup_tool(self):
        (self.stage.home / "tools/setup/setup.py").unlink()
        app = self.app()
        app.settle(); app("wait", "seconds", 0.3)
        self.assertIn("The mods folder has no setup tool in it.", words(app))


class BadBackend(Case):
    def test_it_hangs(self):
        self.stage.fake(hang=["mods", "looks"])
        app = self.app(patience=0.06)
        app("wait", "seconds", 0.5); self.assertLess(app.state["stall"], 0.5)      # the window answers in the meantime
        state = app.settle()
        self.assertEqual(sorted(state["troubles"]), ["looks", "mods"]); self.assertIn("did not answer within", state["troubles"]["mods"]["text"])
        self.assertLess(state["stall"], 0.5); self.assertTrue(state["packs"])      # the other pages work
        self.until(lambda: not any(self.alive(c["pid"]) for c in self.stage.calls("mods")), 5)
        app("page", "mods"); app("wait", "seconds", 0.6); self.assertIn("did not answer", words(app))
        self.stage.fake(hang=[]); app("press", "Try again"); self.assertEqual(app.settle()["mods"], 32)

    def test_nonsense(self):
        for what in ("rubbish", "empty", "crash", "flood"):
            with self.subTest(what=what):
                stage = Stage(self.folder / what, **{what: ["overview", "mods", "setup", "looks", "tests"]})
                app = self.app(stage, page="test"); state = app.settle()
                self.assertEqual(len(state["troubles"]), 5); self.assertTrue(all("cannot read" in t["text"] for t in state["troubles"].values()), state["troubles"])
                self.assertLess(state["stall"], 0.7)
                for page in PAGES: app("page", page); app("wait", "seconds", 0.2)
                app.stop()

    def test_a_refusal_in_its_own_words(self):
        self.stage.fake(refuse={"overview": "The mods folder cannot be read."})
        app = self.app(); app.settle(); app("wait", "seconds", 0.4); text = words(app)
        for one in ("The mods folder cannot be read.", "Close other programs."): self.assertIn(one, text)


class Real(Case):
    """With the real setup.py, loader and looks tool in a copy of the mods folder."""

    @classmethod
    def setUpClass(cls):
        if not RealStage.ready(): raise unittest.SkipTest("the real setup.py is not on this Mac")
        cls.before = cls.owners()

    @classmethod
    def tearDownClass(cls):
        assert cls.owners() == cls.before, "something of the owner's in the mods folder changed"

    @staticmethod
    def owners() -> list:
        """What the app would write to if it ever used the real folder."""
        return sorted((str(p), p.lstat().st_mtime_ns) for name in ("my", "camera_logs", "experimental/my_pack") for p in (RealStage.mods / name).rglob("*"))

    def real(self, buttons: bool = True, **env) -> App:
        self.stage = RealStage(self.folder / "real", buttons)
        app = self.app(self.stage, **{"fake_camera": "mass_storage", **env})
        state = app.settle()
        self.assertEqual(state["troubles"], {}); self.assertEqual(state["problems"], [])
        return app

    def finish(self, app: App, load: str = "load") -> dict:
        app(load); app("wait", "over", 60)
        return app.settle()

    def test_from_the_first_change_to_the_loaded_camera(self):
        app = self.real(); state = app.state
        self.assertEqual((state["mods"], len(state["looks"]), state["can_add_look"], state["needs_build"], state["pack"]), (32, 56, True, False, "v2"))
        self.assertEqual([(p["id"], p["intact"]) for p in state["packs"]], [("master", True), ("my", True), ("v2", True), ("master-old", True), ("usual", True)])      # "my" is only a card until it is made
        for page in PAGES:
            app("page", page); app("wait", "seconds", 0.3); self.assertNotIn("cannot read", words(app))
        app.ready(); state = self.finish(app)      # the author's 12, as it is
        self.assertEqual((state["outcome"]["state"], state["outcome"]["sentence"]), ("INSTALLED", "The mods are in the camera."))
        self.assertTrue(state["ever_loaded"])
        app("option", "FalseColor", 0, 2); app("start", "FrameLab", True); app("start", "FnTiles", False); app("button", "C1", 1); app("button", "C2", 4); app("favourite", 21); app("test", "CinemaHUD", "partly"); app("note", "CinemaHUD", "-too small")
        state = app.settle()
        saved = self.stage.file("setup.json")
        self.assertEqual((saved["options"]["FalseColor"], saved["buttons"]["C1"], saved["buttons"]["C2"], 21 in saved.get("favourites", [])), ({"0": 2}, 1, 4, False))
        self.assertIn("-too small", json.dumps(self.stage.file("tests.json")))
        self.assertTrue(state["needs_build"]); self.assertEqual(state["troubles"], {})
        app("dismiss"); app.ready(); app("choose", "my"); state = self.finish(app)      # makes the pack first
        self.assertEqual(state["outcome"]["state"], "INSTALLED", state["outcome"]); self.assertFalse(state["needs_build"]); self.assertTrue(state["changes"])
        self.until(lambda: len(self.stage.root_calls) == 2); first, second = self.stage.root_calls      # the window shows its last line a moment after the app knows the end
        again = subprocess.run([sys.executable, "-B", str(self.stage.home / "tools/setup/setup.py"), "--mods", str(self.stage.home), "load-command", "my", str(Path(second["file"]).with_suffix(".jsonl"))], capture_output=True, text=True, check=True)
        self.assertEqual(second["script"], json.loads(again.stdout)["script"])      # word for word what the setup tool says
        self.assertIn("load experimental/final_update_v2 --json", first["script"]); self.assertIn("load experimental/my_pack --json", second["script"])
        for one in ('A7 Mods loads "My setup" into the camera.', "Your Mac password: ", "Go back to A7 Mods", "Finished. A7 Mods says how it went.", "You can close this window."): self.assertIn(one, second["shown"])
        app.stop(); again = self.app(self.stage, fake_camera="mass_storage"); state = again.settle()      # everything is still there after a new start
        self.assertEqual((state["setup"]["buttons"]["C2"], state["needs_build"], state["pack"]), (4, False, "my"))
        self.assertEqual(state["tests"], {"CinemaHUD": {"state": "partly", "note": "-too small"}}); self.assertTrue(state["ever_loaded"])

    def test_loads_that_go_wrong(self):
        app = self.real()
        for camera, end in (('cam.unplug_at = S.STAGE + "/p007"', "NOT INSTALLED"), ("cam.bluetooth_on()", "NOT INSTALLED"), ("cam.drop = (3, 10**6, S.MASS_STORAGE)", "UNKNOWN")):
            with self.subTest(camera=camera):
                app("dismiss"); app.ready(); self.stage.root(camera); o = self.finish(app)["outcome"]
                self.assertEqual(o["state"], end); self.assertTrue(o["why"] and o["steps"])
                self.assertNotRegex(" ".join([o["why"], *o["steps"], *o["notes"]]), r"load-mod\.sh|sudo|run the load|click Get")
        app("dismiss"); self.stage.root(""); self.assertIn(self.finish(app, "logs")["outcome"]["state"], ("LOGS", "NO LOGS"))

    def test_own_look(self):
        app = self.real()
        a = app("addlook", str(self.stage.cube), "Warm Evening", "rec709", None, limit=300)
        self.assertEqual((a.get("trouble"), a["name"]), (None, "Warm Evening")); self.assertRegex(a["fit"], "^(very close|close|only roughly|not the same)")
        own = next(l for l in app.settle()["looks"] if l["own"])
        self.assertTrue(Path(a["preview"]).read_bytes().startswith(b"\x89PNG")); self.assertEqual(Path(a["preview"]).parent, self.stage.home / "my/looks")
        app("favourite", own["slot"]); app("makepack"); state = app("state") if app("wait", "settled", 120) else {}
        self.assertTrue(state["just_built"], state["troubles"]); self.assertIn("Warm Evening", " ".join(state["changes"]))
        app("page", "mods"); app("wait", "seconds", 0.5); self.assertIn("Film Sims 3D, Only simulated so far", words(app))      # its file is no longer the author's
        app("removelook", own["slot"]); state = app.settle()
        self.assertFalse(any(l["own"] for l in state["looks"])); self.assertTrue(state["needs_build"])
        bad = self.folder / "holiday.cube"; bad.write_text("no table in here")
        self.assertRegex(app("addlook", str(bad), "Holiday", None, None, limit=120)["trouble"], r"^[A-Z][^{}]*[.?]$")

    def test_a_pack_without_button_mods(self):
        app = self.real(buttons=False)
        self.assertEqual(app.state["mods"], 28)
        app("page", "buttons"); app("wait", "seconds", 0.4); text = words(app)
        self.assertIn("has no button mods yet", text); self.assertNotIn("Give a button a job", text)
        app("option", "FalseColor", 0, 2); app("makepack"); state = app.settle()
        self.assertTrue(state["just_built"], state["troubles"])

    def test_a_damaged_pack(self):
        self.stage = RealStage(self.folder / "real")
        tar = self.stage.home / "experimental/final_update_v2/MLV2.TAR"; data = bytearray(tar.read_bytes()); data[5000] ^= 1; tar.write_bytes(data)
        app = self.app(self.stage, fake_camera="mass_storage"); state = app.settle(); app.ready()
        self.assertIn("not intact", " ".join(state["problems"])); self.assertIn("damaged", app.state["not_ready"]); self.assertFalse(app.state["can_load"])


class Promises(Case):
    """What must stay true whatever is changed later."""
    source = {f.name: f.read_text() for f in sorted((HERE / "Sources").glob("*.swift"))}

    def test_terminal_gets_the_file_and_nothing_else(self):
        call = self.app()("terminalcall", "/a folder/THE FILE.command")      # only the words: nothing is started
        self.assertEqual((call["program"], call["arguments"]), ("/usr/bin/open", ["-b", "com.apple.Terminal", "/a folder/THE FILE.command"]))

    def test_programs_that_may_be_started(self):
        code = {name: re.sub(r"//.*", "", text) for name, text in self.source.items()}
        started = {p for text in code.values() for p in re.findall(r'"(/(?:usr/)?s?bin/[^"]+)"', text)}
        self.assertEqual(started, {"/usr/bin/open", "/usr/sbin/diskutil", "/usr/bin/python3"})
        for word in ("sudo", "osascript", "administrator privileges", "SecureField", "URLSession", "import Network", "http:", "https:", "AuthorizationCreate", "NSAppleScript", "LinearGradient", "RadialGradient", "killpg(runner", "SIGKILL)  // loader"):
            self.assertEqual([n for n, text in code.items() if word in text], [], word)

    def test_plain_words(self):
        app = self.app()
        for said, shown in (("Plug the cable in, wait 10 seconds and run the load again.", "Plug the cable in, wait 10 seconds and press Load into the camera again."),
                            ("Unplug the cable and run Get the logs again.", "Unplug the cable and press Get the logs again."), ("Then run ./load-mod.sh master again.", "Then press Load into the camera again."),
                            ("run ./load-mod.sh logs", "press Get the logs on the Help page"), ("Unplug the cable.", "Unplug the cable.")):
            self.assertEqual(app("plain", said)["text"], shown)
        self.assertNotRegex("\n".join(self.source.values()), r"(?i)continuous[^\n]*pre-capture|pre-capture[^\n]*continuous")

    def test_contrast(self):
        def light(hex):
            c = [int(hex[n:n + 2], 16) / 255 for n in (0, 2, 4)]
            r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c)
            return 0.2126 * r + 0.7152 * g + 0.0722 * b
        def contrast(a, b):
            a, b = sorted((light(a), light(b)), reverse=True)
            return (a + 0.05) / (b + 0.05)
        pairs = {name: (a, b) for name, a, b in re.findall(r"static let (\w+)Hex: .*? = \(0x(\w{6}), 0x(\w{6})\)", self.source["Style.swift"])}
        self.assertEqual(set(pairs), {"accent", "fill", "bad", "badFill"})
        grounds = (("FFFFFF", "F4F4F4", "ECECEC"), ("1E1E1E", "282828", "2C2C2C"))      # window, card, sidebar
        for name, both in pairs.items():
            for colour, ground in zip(both, grounds):
                if name.lower().endswith("fill"):
                    self.assertGreaterEqual(contrast(colour, "FFFFFF"), 4.5, name)
                    for g in ground[:2]: self.assertGreaterEqual(contrast(colour, g), 3, (name, colour, g))
                else:
                    for g in ground: self.assertGreaterEqual(contrast(colour, g), 4.5, (name, colour, g))
        self.assertEqual(tuple(re.findall(r'colour\("(\w{6})"\)', (HERE / "build.sh").read_text())), pairs["fill"])      # the accent colour that macOS itself uses for the app

    def test_the_bundle(self):
        info = plistlib.loads((APP / "Contents/Info.plist").read_bytes())
        self.assertEqual((info["CFBundleName"], info["CFBundleIdentifier"], info["LSMinimumSystemVersion"], info["CFBundleExecutable"]), ("A7 Mods", "local.a7mods", "15.0", "A7 Mods"))
        self.assertTrue((APP / "Contents/Resources/AppIcon.icns").stat().st_size > 20_000)
        self.assertEqual(subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(APP)], capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run(["/usr/bin/lipo", "-archs", str(APP / "Contents/MacOS/A7 Mods")], capture_output=True, text=True).stdout.strip(), "arm64")

    def test_no_terminal_window_in_a_test(self):
        app = self.ready(root_runner="")      # a pretend camera and no stand-in for Terminal
        state = self.load(app)
        self.assertEqual(state["outcome"]["state"], "STOPPED"); self.assertEqual(state["outcome"]["why"], "A test may not open Terminal.")


# ---------------------------------------------------------------- pictures


def really_used(app: App):
    """The same few days of use, done in the app with the real setup.py."""
    app("addlook", str(app.stage.cube), "Warm Evening", "rec709", 29, limit=300)
    for mod, marked in TESTS.items(): app("test", mod, marked["state"]); app("note", mod, marked["note"]) if marked["note"] else None
    app("option", "FalseColor", 0, 2); app("option", "FrameLab", 0, 3); app("start", "FrameLab", True); app("button", "C1", 1); app("button", "C2", 4)
    for slot in app.settle()["setup"]["favourites"]:
        if slot not in SETUP["favourites"]: app("favourite", slot)
    app("favourite", 29); app("movefavourite", 29, -2); app("makepack"); app("wait", "settled", 120)
    app.ready(); app("choose", "master"); app("load"); app("wait", "over", 60); app("dismiss"); app.settle()


def pictures(out: Path, real: bool = False):
    out.mkdir(parents=True, exist_ok=True)
    if real and not RealStage.ready(): sys.exit("the real setup.py is not on this Mac")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t, app_on(RealStage(Path(t) / "real") if real else used_stage(Path(t)), fake_camera="mass_storage") as app:
        app.settle()
        if real: really_used(app)
        app.ready(); app("mod", "FalseColor"); app("lookslot", 29)
        for dark in (False, True):
            app("dark", dark)
            for w, h in ((980, 680), (1280, 800)):
                app("size", w, h)
                for page in PAGES:
                    app("page", page); app.settle(); app("wait", "seconds", 0.7)
                    app("snapshot", str(out / f"{page}_{w}x{h}_{'dark' if dark else 'light'}.png"))
    print(f"pictures: {out}")


def states(out: Path, dark: bool = False):
    """What the pages look like on the way: first start, wrong USB mode, loading, results, sheets, warnings."""
    def shot(app, name, pause=0.7):
        app("wait", "seconds", pause); app("snapshot", str(out / f"state_{name}.png"))
        assert not app.state["onscreen"], name

    def at_the_end(stage, app, how, name, **more):
        stage.root(how, **more); app("page", "load"); app.settle(); app.ready(); app("load"); app("wait", "over", 60); app.settle(); shot(app, name); app("dismiss")

    with tempfile.TemporaryDirectory() as t:
        stage = Stage(Path(t))
        with app_on(stage, dark=int(dark)) as app:
            app.settle(); shot(app, "first_start")
            app("page", "test"); shot(app, "first_test"); app("page", "looks"); shot(app, "first_looks"); app("page", "load")
            app("tick", 0); app("tick", 1); app("camera", "pc_remote"); shot(app, "pc_remote")
            app("camera", "mass_storage+card"); app("tick", 2); shot(app, "card")
            app("press", "How to take old mods out of the camera"); shot(app, "how"); app("press", "How to take old mods out of the camera")
            app("camera", "model:ILCE-7RM3"); shot(app, "other_model")
            app("camera", "mass_storage"); app.ready()
            stage.root("success", opens=1.5, password=2.5, pace=1, quiet_at=3, quiet=1.5); app("load"); app("wait", "opening"); shot(app, "opening", 0.4); app("wait", "password"); shot(app, "password", 0.4)
            app("wait", "line", 20, "Connecting to the camera"); shot(app, "connecting", 0.4); app("wait", "line", 20, "Starting the loader"); shot(app, "sending", 0.6); app("wait", "line", 40, "installing them."); shot(app, "installing", 0.3)
            app("wait", "over", 60); app.settle(); shot(app, "loaded"); app("dismiss")
            for how in "refused", "unknown", "cable", "bluetooth", "wrong", "crash", "noterminal": at_the_end(stage, app, how, how)
            app.ready(); stage.root("cancel"); app("load"); app("wait", "idle"); shot(app, "cancelled")
    with tempfile.TemporaryDirectory() as t:
        stage = used_stage(Path(t))
        stage.fake(warnings=["C2 has two jobs, Button C2 (False Color) and Frame Lab (Grid key C2): set Button C2 to Off or choose another Grid key in Frame Lab."])
        with app_on(stage, dark=int(dark), fake_camera="mass_storage") as app:
            app.settle(); app("page", "mods")
            for mod in "OpenGate7M3", "ShotLab", "ButtonC1": app("mod", mod); shot(app, f"mod_{mod}")
            app("page", "buttons"); app("button", "C3", 5); app("button", "Trash", 2); app.settle(); shot(app, "warning")
            stage.fake(warnings=[]); app("button", "Trash", 6); app.settle(); shot(app, "changed")
            app("makepack"); app.settle(); shot(app, "made"); app("press", "What is in it"); shot(app, "changes"); app("press", "What is in it")
            app("page", "looks"); app("drop", str(stage.cube)); shot(app, "add_look", 1.2); app("press", "Add the look"); app("wait", "seconds", 1); app.settle(); shot(app, "look_added", 1); app("press", "Done")
            app("page", "test"); app("press", "Face Track 120p, Ran on real cameras"); shot(app, "test_open", 1)
            app.ready(); stage.root("success", pace=1); app("page", "load"); app("choose", "v2"); app("load"); app("wait", "running"); app("close"); shot(app, "close_question", 1); app("press", "Keep It Open"); app("wait", "over", 60); app("dismiss")
            app("page", "help"); stage.root("logs", pace=2, password=1.5); app("logs"); app("wait", "password"); shot(app, "logs_password", 0.5); app("wait", "running"); shot(app, "logs_running", 2); app("wait", "over", 60); shot(app, "logs"); app("press", "Done")
            app("press", "Open the guide"); shot(app, "guide", 1.2); app("press", "Close")
    with tempfile.TemporaryDirectory() as t:
        stage = Stage(Path(t), damaged=["master"], python_ok=False, looks_ok=False, problems=["The pack \"Big pack\" is not intact. MLV2.TAR has the wrong checksum. Do not load it.", "The loader's own Python is missing, so nothing can be loaded yet."],
                      refuse={"build": "The big pack is not intact, so nothing can be made from it."}, rubbish=["tests"])
        with app_on(stage, dark=int(dark)) as app:
            app.settle(); shot(app, "problems"); app("page", "test"); shot(app, "rubbish"); app("page", "looks"); shot(app, "no_looks_tool")
            app("page", "buttons"); app("button", "C1", 1); app("makepack"); app.settle(); shot(app, "not_made")
        with app_on(stage, home="/nowhere", dark=int(dark)) as app: shot(app, "no_folder", 1)


def terminal(*cases):
    if not RealStage.ready(): sys.exit("the real setup.py is not on this Mac")
    slow = "import time; put = cam.put; cam.put = lambda *a: (time.sleep(PACE), put(*a))[1]"      # as fast as it is, the simulated camera would be ready before anyone looks
    bar, bad = "No password was typed. Nothing was sent to the camera.", 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        stage = RealStage(Path(t) / "real")
        stage.env["A7MODS_ROOT_RUNNER"] = str(TEST / "real_terminal.py")
        with app_on(stage, fake_camera="mass_storage") as app:
            app.settle()
            for case in cases or ("end", "password", "load"):
                what, pace, phases, wanted, closed = {"end": ("one load to the end", "0.1", ("opening", "password", "running", "over"), "INSTALLED", "after the end, gone"),
                                                      "password": ("its window is closed at the password", "0.1", ("opening", "password", "idle"), bar, "before the end, gone"),
                                                      "load": ("its window is closed in the middle of the load", "0.4", ("opening", "password", "running", "over"), "INSTALLED", "before the end, gone")}[case]
                app("dismiss"); app.ready(); stage.root(slow.replace("PACE", pace), close=case)
                files = [stage.folder / n for n in ("window.txt", "signals.txt")]
                for f in files: f.unlink(missing_ok=True)
                begun = time.time(); print(f"--- {what}"); app("load")
                try:
                    for phase in phases: app("wait", phase, 40); print(f"{time.time() - begun:5.1f} s  {phase}")
                except AssertionError as e: print(e)
                o = app.settle().get("outcome"); said = o["state"] if o else bar if bar in words(app) else "NOTHING"
                print("the app says:", said, f"| {o['sentence']} {o['why']} {o['detail']}" if o else "")
                while not files[0].exists() and time.time() < begun + 150: time.sleep(0.2)
                shown, signals = (f.read_text() if f.exists() else "" for f in files); print(shown); print("signals at the password:", signals or "none")
                good = said == wanted and closed in shown; bad += not good; print("GOOD" if good else "NOT AS IT SHOULD BE")
    sys.exit(bad != 0)


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--as-is" in args: args.remove("--as-is")
    else: subprocess.run([str(HERE / "build.sh")], check=True)
    if args[:1] == ["terminal"]: terminal(*args[1:])
    elif args[:1] == ["states"]: Path(args[1]).mkdir(parents=True, exist_ok=True); states(Path(args[1]), "dark" in args)
    elif args[:1] == ["pictures"]:
        real = "real" in args
        if real: args.remove("real")
        pictures(Path(args[1]) if len(args) > 1 else HERE / "shots", real)
    else: unittest.main(argv=[sys.argv[0], *args])
