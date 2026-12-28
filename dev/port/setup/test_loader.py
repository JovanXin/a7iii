"""Tests for the loader without a camera: no USB, no sudo, nothing on this Mac is touched.

  .venv/bin/python -B tools/loader/test_loader.py [-v]

Outcomes  every way a load, a log fetch or a check can end, on the simulated camera in sim_camera.py
Json      all of them again with --json, as the app A7 Mods calls the loader
Launcher  the launcher script that is inside the pack's libJit.so, run for real in a sandbox folder
Script    ./load-mod.sh from start to finish in a copy of this folder, with a stand-in for sudo
"""
import contextlib
import errno
import fcntl
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import pty
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import termios
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO)]
import sim_camera as S  # noqa: E402

S.no_real_usb()
import a7m3_loader as L  # noqa: E402

V1, V2 = REPO / "experimental/final_update", REPO / "experimental/final_update_v2"
SHA1, SHA2 = (hashlib.sha256((pack / "MLV2.TAR").read_bytes()).hexdigest() for pack in (V1, V2))
UNLOAD = "sudo kmutil unload -b com.sony.driver.dsccamDeviceInfo00; sudo kmutil clear-staging"
PUT, DELETE = L.PUT_FILE, L.DELETE_FILE
# From a load of the 22 Dec pack in the virtual camera, which runs the camera's real software.
NOT_PAUSED = ["TARGET /proc/158 view_bias=fdb1e000 testcmd_bias=fff52000", "FREEZE_STUCK tid=398 state=R",
              "RESUME_STUCK tid=398", "RESUME_PARKED tid=398 state=D (detached at exit, no stop pending)",
              "RESUME count=175 late=0 result=-92", "FREEZE_RETRY attempt=1 result=-92", "MLV2_RESULT=-92 freeze"]


def make_pack(folder: Path, mods: int, size: int = 0, core: bytes = b"") -> Path:
    """A pack that agrees with itself: the 22 Dec one with more mods in it, and with another core.bin if one is given."""
    shutil.copytree(V2, folder)
    for name in ("SHA256SUMS", "run_a7m3_ram_test.py"):
        (folder / name).unlink()
    manifest, library = json.loads((folder / "manifest.json").read_text()), (folder / "libJit.so").read_bytes()
    files = manifest["files"]
    if core:
        with tarfile.open(V2 / "MLV2.TAR") as old, tarfile.open(folder / "MLV2.TAR", "w", format=tarfile.USTAR_FORMAT) as new:
            for member in old.getmembers():
                data = core if member.name == "core.bin" else old.extractfile(member).read()
                member.size = len(data)
                new.addfile(member, io.BytesIO(data))
    with tarfile.open(folder / "MLV2.TAR", "a") as archive:
        for n in range(mods - sum(name.endswith(".mod") for name in files)):
            data = b"%d" % n + bytes(size)
            entry = tarfile.TarInfo(f"Extra{n}.mod")
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
            files[entry.name] = {"display_name": f"Extra {n}", "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    tar = (folder / "MLV2.TAR").read_bytes()
    library = library.replace(SHA2.encode(), hashlib.sha256(tar).hexdigest().encode())
    (folder / "libJit.so").write_bytes(library)
    for name, data in ("MLV2.TAR", tar), ("libJit.so", library):
        files[name].update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    (folder / "manifest.json").write_text(json.dumps(manifest))
    return folder


def simulate(loader, camera, root: bool) -> list:
    """The patches that put the simulated camera and Mac under a loader module."""
    return [mock.patch.object(loader, "usb_backend", lambda: camera), mock.patch.object(loader, "mac", camera.mac),
            mock.patch.object(loader, "now", camera.clock.now), mock.patch.object(loader, "sleep", camera.clock.sleep),
            mock.patch.object(os, "geteuid", lambda: 0 if root else 501)]


class Outcomes(unittest.TestCase):
    LOGS, DAMAGED = "run ./load-mod.sh logs", "NOT INSTALLED: the pack pack is not intact."

    def setUp(self):
        self.new_camera()

    def new_camera(self, mode=S.MASS_STORAGE) -> S.SimCamera:
        self.doCleanups()
        self.cam = S.SimCamera(mode)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        for name in ("experimental", "pmca"):
            (self.root / name).symlink_to(REPO / name)
        self.as_root, self.screen = True, io.StringIO
        return self.cam

    def loader(self, *argv, answer="YES") -> int:
        """Run the loader, then check the rules that hold however a run ends."""
        out = self.screen()
        patches = simulate(L, self.cam, self.as_root) + [mock.patch.object(L, "ROOT", self.root), mock.patch(
            "builtins.input", lambda prompt: self.ask(out, prompt, answer))]
        with contextlib.ExitStack() as stack, contextlib.redirect_stdout(out):
            for patch in patches:
                stack.enter_context(patch)
            self.running = True
            code = L.main([str(arg) for arg in argv])
        self.running = False
        self.said = self.read(out.getvalue())
        self.rules()
        return code

    def ask(self, out, prompt: str, answer: str) -> str:
        out.write(prompt + answer + "\n")
        return answer

    def read(self, out: str) -> str:
        self.assertNotIn("{", out)
        return out

    def rules(self):
        cam = self.cam
        for when, code, path in cam.commands:
            if code in (PUT, DELETE):
                self.assertRegex(path, r"^(/tmp/jiritsu/libJit\.so|/tmp_bt/mlv2/(p\d{3}|usb_ready))$")
                self.assertLessEqual(when, cam.ready_at or when, "something was written after the last file")
        self.assertEqual(cam.used_after_error, [], "a file command was sent on a connection that had failed")
        if cam.ready_at:  # 10 s without a word while it installs, and service mode does not end under it
            early = [t for t in cam.usb_times + cam.stops if cam.ready_at + 0.01 < t < cam.ready_at + 10]
            self.assertEqual(early, [])
        if cam.mode and cam.claims:
            self.assertNotIn(S.LIBJIT, cam.files, "the library was left on the camera")
            cam.clock.sleep(10)
            self.assertEqual(cam.mounted_disks(), [], "the camera's disks were left mounted")

    def load(self, pack=V2, **options) -> int:
        return self.loader("load", pack, "--again", "./load-mod.sh v2", **options)

    def sent(self, code=None) -> list[str]:
        """What was written to the camera."""
        return [path for _, one, path in self.cam.commands if one == PUT]

    def saved(self, kind: str) -> Path:
        return max((self.root / "camera_logs").glob(kind + "_*"))

    def assertSaid(self, *words):
        for word in words:
            self.assertIn(word, self.said)

    # ------------------------------------------------------------ a good load

    def test_good_load(self):
        self.assertEqual(self.load(), 0)
        self.assertSaid("INSTALLED: final_update_v2 (22 Dec 2026)\n", "The camera's own receipt confirms it",
                        "tab 7, MODS", "1. Unplug the cable.")
        self.assertNotIn("NOT INSTALLED", self.said)
        changes = [(code, path) for _, code, path in self.cam.commands if code in (PUT, DELETE)]
        self.assertEqual(changes, [(PUT, S.LIBJIT), (DELETE, S.LIBJIT)] + [
            (PUT, f"{S.STAGE}/{name}") for name in [*(f"p{n:03d}" for n in range(19)), "usb_ready"]])
        self.assertEqual((self.saved("load") / "receipt.txt").read_text(), S.GOOD_RECEIPT)
        report = (self.saved("load") / "load.json").read_text()
        self.assertEqual(json.loads(report)["result"], "INSTALLED")
        self.assertNotIn(str(Path.home()), report)

    def test_the_answer_comes_even_if_it_cannot_be_saved(self):
        (self.root / "camera_logs").write_text("a file is in the way")
        self.assertEqual(self.load(), 0)
        self.assertSaid("INSTALLED: final_update_v2", "could not be saved")

    def test_in_a_terminal(self):
        """Lines that overwrite each other never swallow or touch a real one."""
        self.cam.extra_seconds = 20
        self.screen = type("Terminal", (io.StringIO,), {"isatty": lambda _: True})
        self.assertEqual(self.load(), 0)
        self.assertSaid("Not finished yet after ")
        shown = [line.rsplit("\r", 1)[-1] for line in self.said.splitlines()]
        self.assertIn("  Sending the mods: 19 of 19\033[K", shown)
        self.assertIn("Closing the connection ...", shown)
        self.assertIn("INSTALLED: final_update_v2 (22 Dec 2026)", shown)

    def test_every_pack_loads(self):
        for folder in sorted((REPO / "experimental").glob("*/")):
            with self.subTest(pack=folder.name):
                self.new_camera()
                self.assertEqual(self.load(folder), 0, folder.name)

    def test_slow_camera(self):
        """The receipt fills up slowly: the loader keeps asking, and in the end asks once more in a new connection."""
        for seconds in (20, 45, 75):
            with self.subTest(seconds=seconds):
                self.new_camera().extra_seconds = seconds
                self.assertEqual(self.load(), 0)

    def test_file_changes_while_it_is_read(self):
        self.cam.jitter = {S.RECEIPT: [0x10000006, 0x10000006, 0x1000000A, 0x1000000A]}
        self.assertEqual(self.load(), 0)

    # ------------------------------------------------------------ refused by the camera

    def test_failures_on_the_camera(self):
        """Each way the launcher can end, with the words the user must see and whether the mods were sent."""
        stock = S.STEPS["check"][:2]
        for step, prints, words, sent in (
            ("pre", ["A7M3_RAM_REFUSED persistent preload hook present"], "permanently installed", False),
            ("pre", ["A7M3_RAM_REFUSED persistent file /setting/mlv2_sd_boot.sh"], "permanently installed", False),
            ("pre", ["/tmp_bt/kit/mlv2_ram_launch.sh: line 53: can't fork"], "enough free memory", False),
            ("ready", ["A7M3_RAM_NOT_READY"], "normal screen", False),
            ("unpack", ["A7M3_RAM_LOW_MEM free=1224 buffers=80 cached=5560 avail=6864"], "enough free memory", True),
            ("unpack", ["cat: write error: No space left on device"], "enough free memory", True),
            ("unpack", ["card.tar: FAILED", "sha256sum: WARNING: 1 of 1 computed checksums did NOT match"], "damaged", True),
            ("unpack", ["card.tar: OK", "A7M3_RAM_BAD_MEMBER sub/x.mod"], "does not accept", True),
            ("check", ["MLV2_RESULT=-5 identity", "A7M3_RAM_GUARD_REFUSED rc=1"], "not the one the pack is made for", True),
            ("check", [*stock, "MLV2_RESULT=-12", "A7M3_RAM_GUARD_REFUSED rc=1"], "not in its original state", True),
            ("check", ["STATE hooks=v1 v1_build=2 shim=other", "MLV2_RESULT=0 changed=0", "A7M3_RAM_GUARD_REFUSED rc=0"],
             "not in its original state", True),
            ("install", ["MLV2_RESULT=-3 request"], "install plan", True),
            ("install", ["MLV2_RESULT=-11 read"], "could not read", True),
            ("install", ["ROLLBACK step=3 failed=0", "MLV2_RESULT=-15"], "put everything back", True),
            ("install", ["ROLLBACK step=3 failed=1", "MLV2_RESULT=-16"], "Clear the camera's memory now", True),
            ("install", ["MLV2_RESULT=-17 busy"], "exactly the wrong spot", True),
            ("install", ["MLV2_RESULT=-95 freeze"], "could not be paused", True),
            ("install", [*NOT_PAUSED[:-1], "MLV2_RESULT=-92 changed=1"], "The mods went in, but", True),
            ("install", ["MLV2_RESULT=-99"], "stopped with an error", True),
            ("verify", ["STATE hooks=stock v1_build=-1 shim=zero", "MLV2_RESULT=0 changed=0", "A7M3_RAM_VERIFY_FAILED rc=0"],
             "check afterwards did not pass", True),
            ("post", ["A7M3_RAM_INSTALLED", "A7M3_RAM_POST preload=absent setting_manifest=ffff",
                      "A7M3_RAM_PERSISTENT_CHANGED", "A7M3_RAM_LOCKED"], "settings files changed", True),
        ):
            with self.subTest(line=prints[-1]):
                self.new_camera().fails = (step, prints)
                self.assertEqual(self.load(), 1)
                self.assertSaid("NOT INSTALLED: final_update_v2", words, "Technical detail: ", "What to do now:\n  1. ")
                self.assertEqual(len(self.sent()) > 1, sent)
                self.assertIn(prints[-1], (self.saved("load") / "receipt.txt").read_text())

    def test_a_program_of_the_camera_does_not_pause(self):
        """The real receipt of this failure. Its last line comes 24 s after the one that shows it, and until then the
        loader has to go on asking. A second try without clearing the memory cannot work, so nothing is sent then."""
        self.cam.fails, self.cam.then = ("install", NOT_PAUSED[:2]), (24, NOT_PAUSED[2:])
        self.assertEqual(self.load(), 1)
        self.assertSaid("NOT INSTALLED", "one of them did not pause", "changed nothing", "Nothing is broken",
                        "take the battery out. Switching it off is not enough", "three times in a row",
                        "Technical detail: MLV2_RESULT=-92 freeze")
        self.assertEqual((self.saved("load") / "receipt.txt").read_text().splitlines()[-7:], NOT_PAUSED)
        sent = len(self.sent())
        self.assertEqual(self.load(), 1)
        self.assertSaid("An earlier load did not finish", "Nothing was sent", "Technical detail: MLV2_RESULT=-92 freeze")
        self.assertEqual(len(self.sent()), sent)

    def test_files_turned_down(self):
        """The camera answers a write with an error number."""
        for path, status, words in (
            (S.STAGE + "/p005", 0x10000009, "enough free memory"), (S.STAGE + "/p000", 0x10000015, "enough free memory"),
            (S.LIBJIT, 0x10000000, "could not start the loader"), (S.LIBJIT, 0x1000000F, "service folder is full"),
            (S.STAGE + "/p003", 0x10000008, "turned one of the files down"),
        ):
            with self.subTest(status=f"{status:#x}"):
                self.new_camera().put_error[path] = status
                self.assertEqual(self.load(), 1)
                self.assertSaid("NOT INSTALLED", words, f"{status:#010x}")
                self.assertEqual(self.sent()[-1], path)  # nothing after the refusal

    def test_service_script_lock(self):
        self.cam.files["/tmp/jbusy"] = b""
        self.assertEqual(self.load(), 1)
        self.assertSaid("service scripts", "stop and keep the folder")
        self.assertNotIn("libJit.so, is still", self.said)

    # ------------------------------------------------------------ the loader never starts

    def test_bluetooth_on(self):
        self.cam.bluetooth_on()
        self.assertEqual(self.load(), 1)
        self.assertSaid("NOT INSTALLED", "Bluetooth is on", "Bluetooth Function → Off", "Nothing was sent.")
        self.assertEqual(self.sent(), [])

    def test_loader_gives_up_silently(self):
        """The same without a trace of Bluetooth: the mods are not sent into the void."""
        self.cam.mounts["/tmp_bt"] = S.MiB
        self.assertEqual(self.load(), 1)
        self.assertSaid("did not start on the camera, so the mods were not sent")
        self.assertEqual(self.sent(), [S.LIBJIT])

    def test_slow_start(self):
        """The launcher needs longer than the author's loader waits before it sends the files."""
        self.cam.start_seconds = 6
        self.assertEqual(self.load(), 0)

    # ------------------------------------------------------------ cable, USB mode, driver

    def test_camera_not_ready(self):
        """Whatever is wrong before the load, nothing is sent, and check says the same without a password."""
        def two(cam): cam.others = [S.MASS_STORAGE]
        def lens(cam): cam.others = [0x0994]
        def sony_driver(cam): cam.sony_driver = True
        for mode, change, words in (
            (None, None, "does not see a camera"), (S.AUTO, None, "USB setting is Auto"),
            (S.MTP, None, "not a camera in Mass Storage mode"), (None, lens, "not a camera in Mass Storage mode"),
            (S.SERVICE, None, "still in service mode"), (S.MASS_STORAGE, two, "Two Sony cameras"),
            (S.MASS_STORAGE, sony_driver, UNLOAD),
        ):
            for what, done in ("load", "NOT INSTALLED"), ("check", "NOT READY"):
                with self.subTest(words=words, what=what):
                    cam = self.new_camera(mode)
                    if change:
                        change(cam)
                    self.as_root = what == "load"
                    self.assertEqual(self.loader(what, V2), 1)
                    self.assertSaid(done, words, "  1. ")
                    self.assertEqual((cam.commands, cam.claims, cam.unmounted), ([], [], []))

    def test_check_is_fine(self):
        self.as_root = False
        self.assertEqual(self.loader("check", V1, V2), 0)
        self.assertSaid("ok  Pack final_update (20 Dec 2026)", "ok  Pack final_update_v2 (22 Dec 2026)", "ok  Mac: no Sony",
                        "ok  Camera: connected in Mass Storage mode.", "READY.")
        self.assertEqual((self.cam.commands, self.cam.claims, self.cam.usb_times, self.cam.unmounted), ([], [], [], []))

    def test_something_holds_the_camera(self):
        """Issue #6: "[Errno None] Other error" while claiming the camera."""
        for driver_appears in (False, True):
            with self.subTest(driver_appears=driver_appears), self.in_a_terminal(True):
                cam = self.new_camera()
                cam.claim_error = ("Other error", -99, None)
                if driver_appears:
                    cam.claim_interface = lambda *a: (setattr(cam, "sony_driver", True), S.SimCamera.claim_interface(cam, *a))
                self.assertEqual(self.load(), 1)
                self.assertSaid("NOT INSTALLED", UNLOAD, "Nothing was sent.",
                                "Sony's own Mac driver is loaded" if driver_appears else "[Errno None] Other error")
                self.assertEqual(cam.commands, [])

    def in_a_terminal(self, yes: bool):
        return mock.patch.object(L, "in_a_terminal", lambda: yes)

    def test_macos_keeps_the_camera_for_itself(self):
        """macOS 27.3 answers with the same error when it knows no app behind the loader (macOS's password window) or the owner clicked Don't Allow."""
        for terminal, words in (False, "  1. macOS lets a program at the camera only when it is started from Terminal. Open Terminal and run ./load-mod.sh"), \
                               (True, "  1. If macOS asked about files on a removable volume and you clicked Don't Allow: open System Settings"):
            with self.subTest(terminal=terminal), self.in_a_terminal(terminal):
                cam = self.new_camera()
                cam.claim_error = ("Other error", -99, None)
                self.assertEqual(self.load(), 1)
                self.assertSaid("NOT INSTALLED", words, "  2. Quit programs that use cameras")
        with self.in_a_terminal(False):      # another program really has it
            self.new_camera().claim_error = ("Access denied (insufficient permissions)", -3, errno.EACCES)
            self.assertEqual(self.load(), 1)
            self.assertSaid("holding on to the camera", "  1. Quit programs that use cameras")

    def test_in_a_terminal(self):
        """In a window of its own, and without any."""
        ask = [sys.executable, "-B", "-c", "import sys; sys.path[:0] = [%r]; import a7m3_loader; print(a7m3_loader.in_a_terminal())" % str(HERE)]
        self.assertEqual(subprocess.run(ask, capture_output=True, text=True, start_new_session=True, timeout=30).stdout, "False\n")
        window, inside = pty.openpty()
        done = subprocess.run(ask, stdin=inside, stdout=subprocess.PIPE, text=True, start_new_session=True, timeout=30,
                              preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(inside)
        os.close(window)
        self.assertEqual(done.stdout, "True\n")

    def test_mac_holds_the_card(self):
        self.cam.disk_busy = True
        self.assertEqual(self.load(), 1)
        self.assertSaid("using the camera's memory card", "Nothing was sent.")
        self.assertEqual(self.cam.claims, [])

    def test_camera_comes_back_twice(self):
        """In service mode it may leave USB once more while it settles, so an old handle is no use."""
        self.cam.clock.after(2.6, lambda: self.cam.replug(0.4, S.SERVICE))
        self.assertEqual(self.load(), 0)

    def test_no_service_mode(self):
        self.cam.service_refused = True
        self.assertEqual(self.load(), 1)
        self.assertSaid("did not switch to its service mode", "Nothing was sent.")

    # ------------------------------------------------------------ USB drops

    def test_usb_drops_after_the_files(self):
        """E0843: USB goes away about 3 s after the last file, while the mods are going in."""
        for back_in, mode in (5, S.MASS_STORAGE), (5, S.SERVICE), (30, S.MASS_STORAGE):
            with self.subTest(back_in=back_in, mode=hex(mode)):
                self.new_camera().drop = (3, back_in, mode)
                self.assertEqual(self.load(), 0)
                self.assertSaid("Connecting again", "INSTALLED")

    def test_connection_rules(self):
        """A read-only connection cannot write, and one that failed is not used again."""
        with contextlib.ExitStack() as stack:
            for patch in simulate(L, self.cam, True):
                stack.enter_context(patch)
            link = L.Link(L.usb_stack(), L.Log(), L.READ_ONLY)
            for change in (lambda: link.put(S.LIBJIT, b"x"), lambda: link.command(DELETE, b"\0")):
                with self.assertRaises(ValueError):
                    change()
            self.assertEqual({code for _, code, _ in self.cam.commands}, {L.MOUNT, L.SET_PATH})
            self.cam.replug(0)
            with self.assertRaises(L.LinkLost):
                link.look(S.RECEIPT)
            before = len(self.cam.usb_times)
            with self.assertRaises(L.LinkLost):
                link.look(S.RECEIPT)
            self.assertEqual(len(self.cam.usb_times), before)

    def test_usb_stalls_during_the_install(self):
        self.cam.freeze_seconds = 25
        self.assertEqual(self.load(), 0)
        self.assertSaid("Connecting again")

    def test_usb_does_not_come_back(self):
        self.cam.drop = (3, None, S.MASS_STORAGE)
        self.assertEqual(self.load(), 3)
        self.assertSaid("UNKNOWN: final_update_v2", "did not come back on USB", "Tab 7 called MODS means", self.LOGS)

    def test_camera_restarts_during_the_install(self):
        self.cam.drop = (3, 8, S.MASS_STORAGE)
        self.cam.fails = ("install", [])
        self.cam.clock.after(30, self.cam.battery_out)
        self.assertEqual(self.load(), 1)
        self.assertSaid("NOT INSTALLED", "memory was cleared")

    def test_cable_pulled_during_the_transfer(self):
        self.cam.unplug_at = S.STAGE + "/p007"
        self.assertEqual(self.load(), 1)
        self.assertSaid("NOT INSTALLED", "before all the mods were on the camera", "another cable")

    def test_cable_pulled_with_the_library_on_the_camera(self):
        self.cam.unplug_at = S.LIBJIT
        self.assertEqual(self.load(), 1)
        self.assertSaid("NOT INSTALLED", "libJit.so, is still in the camera's service folder")
        cam = self.new_camera()  # the same, but the cable goes straight back in: the loader removes the file
        cam.unplug_at, cam.back_in = S.LIBJIT, 5
        self.assertEqual(self.load(), 1)
        self.assertNotIn("is still in", self.said)

    # ------------------------------------------------------------ the receipt cannot tell

    def test_receipt_unreadable(self):
        """What the author's loader gets with its one selector byte: 0x10000201 on every read."""
        self.cam.get = lambda path: (0x10000201, b"")
        self.assertEqual(self.load(), 3)
        self.assertSaid("UNKNOWN", "did not let the Mac read its receipt", "0x10000201", "Tab 7 called MODS means")

    def test_receipt_stops_short(self):
        self.cam.fails = ("install", S.STEPS["install"][:3])
        self.assertEqual(self.load(), 3)
        self.assertSaid("UNKNOWN", "has not finished", "FREEZE threads=176")

    def test_receipt_is_garbage(self):
        read = self.cam.get
        self.cam.get = lambda path: (0, b"\xff\0??") if path == S.RECEIPT and self.cam.ready_at else read(path)
        self.assertEqual(self.load(), 3)
        self.assertSaid("UNKNOWN", "could not be read")

    def test_judge(self):
        self.assertEqual(L.judge(S.GOOD_RECEIPT).state, "INSTALLED")
        lines = S.GOOD_RECEIPT.splitlines()
        for missing in ("A7M3_RAM_INSTALLED", "A7M3_RAM_PERSISTENT_UNCHANGED", "A7M3_RAM_LAUNCH_START", "A7M3_RAM_POST"):
            some = "\n".join(line for line in lines if not line.startswith(missing))
            self.assertEqual(L.judge(some).state, "UNKNOWN", missing)
        self.assertEqual(L.judge(S.GOOD_RECEIPT.replace("MLV2_RESULT=0", "x")).state, "UNKNOWN")
        for end in range(len(lines) - 1):  # cut off anywhere, it is never taken for a success
            state = L.judge("\n".join(lines[:end])).state
            self.assertEqual(state, "UNKNOWN", end)
        self.assertEqual(L.judge("sh: can't fork\n" + S.GOOD_RECEIPT).state, "INSTALLED")  # a passing message
        self.assertEqual(L.judge(S.GOOD_RECEIPT + "A7M3_RAM_WATCH_READY gzip=1\n").state, "INSTALLED")  # newer launchers
        self.assertEqual(L.judge(S.GOOD_RECEIPT + "A7M3_RAM_LOCKED\n").state, "NOT INSTALLED")

    # ------------------------------------------------------------ something is in the camera already

    def test_same_pack_is_already_loaded(self):
        self.cam.loaded(SHA2)
        self.assertEqual(self.load(), 0)
        self.assertSaid("INSTALLED", "already in the camera", "nothing was sent")
        self.assertEqual(self.sent(), [])

    def test_leftovers(self):
        """Old files are never taken for the proof of a new load, and nothing is piled on top of them."""
        cut = "\n".join(S.GOOD_RECEIPT.splitlines()[:9])
        for pack, receipt, words in (
            (SHA1, S.GOOD_RECEIPT, "still has final_update (20 Dec 2026)"),
            ("0" * 64, S.GOOD_RECEIPT, "a pack that is not on this Mac"),
            (SHA2, cut, "An earlier load did not finish"), (SHA1, "", "An earlier load did not finish"),
        ):
            with self.subTest(words=words):
                self.new_camera().loaded(pack, receipt)
                self.assertEqual(self.load(), 1)
                self.assertSaid("NOT INSTALLED", words, "Nothing was sent.")
                self.assertEqual(self.sent(), [])

    def test_files_of_a_load_that_never_started(self):
        self.cam.files[S.STAGE + "/usb_ready"] = b"ok\n"
        self.assertEqual(self.load(), 1)
        self.assertSaid("never started on the camera", "Nothing was sent.")
        self.assertEqual(self.sent(), [])

    def test_stale_receipt_seen_late(self):
        """The first look fails, and the launcher in the camera turns out to be another pack's."""
        self.cam.loaded(SHA1)
        self.cam.jitter = {path: [0x10000015] * 2 for path in (S.RECEIPT, S.KIT)}
        self.assertEqual(self.load(), 1)
        self.assertSaid("belongs to another pack")
        self.assertEqual(self.sent(), [S.LIBJIT])

    # ------------------------------------------------------------ the pack

    def test_damaged_pack(self):
        """Every pin is enforced before the camera is touched."""
        def flip(name):
            def change(pack):
                data = bytearray((pack / name).read_bytes())
                data[5000] ^= 1
                (pack / name).write_bytes(data)
            return change

        def swap(name): return lambda pack: shutil.copy(V1 / name, pack / name)

        def rewrite(name, old, new):
            def change(pack):
                text = (pack / name).read_text()
                assert old in text
                (pack / name).write_text(text.replace(old, new))
            return change

        def everything_but_the_library(pack):
            """TAR and all lists belong together, only the checksum inside libJit.so is of another pack."""
            for name in ("MLV2.TAR", "manifest.json"):
                shutil.copy(V1 / name, pack / name)
            manifest = json.loads((pack / "manifest.json").read_text())
            library = (pack / "libJit.so").read_bytes()
            manifest["files"]["libJit.so"].update(bytes=len(library), sha256=hashlib.sha256(library).hexdigest())
            (pack / "manifest.json").write_text(json.dumps(manifest))
            for name in ("SHA256SUMS", "run_a7m3_ram_test.py"):
                (pack / name).unlink()

        def without_list(change):
            """Not every pack has SHA256SUMS; the runner's own pins have to do."""
            return lambda pack: ((pack / "SHA256SUMS").unlink(), change(pack))

        for change, words in (
            (without_list(flip("MLV2.TAR")), "MLV2.TAR has the wrong checksum"),
            (without_list(flip("libJit.so")), "libJit.so has the wrong checksum"),
            (swap("MLV2.TAR"), "MLV2.TAR has the wrong checksum"), (swap("manifest.json"), "disagree"),
            (swap("run_a7m3_ram_test.py"), "disagree"), (swap("SHA256SUMS"), "wrong checksum"),
            (rewrite("BUILD_INFO.txt", "a", "b"), "BUILD_INFO.txt has the wrong checksum"),
            (rewrite("manifest.json", '"4.04"', '"4.03"'), "not made for ILCE-7M3 4.04"),
            (rewrite("manifest.json", "Fn Tiles", "Fn Tiles\n"), "cannot be read"),
            (everything_but_the_library, "belongs to a different MLV2.TAR"),
            (lambda pack: (pack / "libJit.so").unlink(), "libJit.so is missing"),
            (lambda pack: shutil.rmtree(pack), "MLV2.TAR is missing"),
        ):
            with self.subTest(words=words):
                self.new_camera()
                pack = self.root / "pack"
                shutil.copytree(V2, pack)
                change(pack)
                self.assertEqual(self.load(pack), 1)
                self.assertSaid(self.DAMAGED, words, "Nothing was sent.")
                self.assertEqual((self.cam.commands, self.cam.claims, self.cam.unmounted), ([], [], []))
                self.assertEqual(self.loader("check", pack), 1)
                self.assertSaid("NOT READY", words, "Do not load it.")

    def test_bigger_packs(self):
        """More mods than today's packs have: up to what the loader core and the camera's memory disk hold."""
        self.assertEqual(self.load(make_pack(self.root / "sixteen", 16, 9000)), 0)
        self.assertSaid("16 mods", "INSTALLED: sixteen")
        lab = b"MLCR" + bytes(16) + b"lab loader: 48 mods\0" + bytes(100)
        self.new_camera()
        self.assertEqual(self.load(make_pack(self.root / "many", 48, 0, lab)), 0)
        self.assertSaid("48 mods", "INSTALLED: many")
        for folder, mods, size, core, words in (("seventeen", 17, 0, b"", "has 17 mods; the loader takes 16"),
                                                ("forty-nine", 49, 0, lab, "has 49 mods; the loader takes 48"), ("big", 16, 260_000, b"", "too big")):
            self.new_camera()
            self.assertEqual(self.load(make_pack(self.root / folder, mods, size, core)), 1)
            self.assertSaid(words, "Nothing was sent.")
            self.assertEqual(self.cam.claims, [])

    # ------------------------------------------------------------ the user

    def test_not_confirmed(self):
        for answer in ("", "yes", "no"):
            with self.subTest(answer=answer):
                self.assertEqual(self.load(answer=answer), 2)
                self.assertSaid("battery at least half full", "Stopped. Nothing was sent.")
                self.assertEqual((self.cam.claims, self.cam.unmounted), ([], []))

    def test_without_the_password(self):
        self.as_root = False
        self.assertEqual(self.load(), 1)
        self.assertSaid("needs your Mac password", "Run ./load-mod.sh v2")
        self.assertEqual(self.cam.claims, [])

    def test_ctrl_c(self):
        """Stopped at any moment, the answer is true and the camera is left tidy."""
        self.assertEqual(self.load(), 0)
        length = self.cam.clock.now() - 1000
        seen = set()
        for tenth in range(0, int(length * 10), 3):
            with self.subTest(second=tenth / 10):
                cam = self.new_camera()
                for more in (0, 1, 2.5) if tenth % 2 else (0,):  # once, or by someone impatient
                    cam.clock.after(tenth / 10 + more, lambda: self.running and signal.raise_signal(signal.SIGINT))
                with mock.patch.object(cam, "mounted_disks", list):  # stopped while it ejects: Finder has to do that
                    code = self.load()
                state = re.search(r"^(INSTALLED|NOT INSTALLED|UNKNOWN): ", self.said, re.M).group(1)
                seen.add(state)
                self.assertEqual(code, {"INSTALLED": 0, "NOT INSTALLED": 1, "UNKNOWN": 3}[state])
                self.assertEqual(state == "NOT INSTALLED", cam.ready_at is None)
        self.assertEqual(seen, {"INSTALLED", "NOT INSTALLED", "UNKNOWN"})

    # ------------------------------------------------------------ logs

    def test_logs(self):
        self.cam.loaded(
            SHA2, mod_loader="core_load 00000001\nmod_on 0afe0000\nmod_on 0afe4000\nmod_off 0afe0000\ntgl_err 00000004\n",
            film_sims_3d="install_begin 00000000\ninstall_refused 00000019\n", fn_tiles="fnt_init 00000001\n",
            false_color="fc_on 00000001\nfc_err 00000002\nfc_err 00000002\n", cinema_hud="hud_busy 00000001\n",
            opengate_7m3="og_ready 00000001\n")
        with mock.patch.object(L, "Link", wraps=L.Link) as link:
            self.assertEqual(self.loader("logs"), 0)
        self.assertEqual(link.call_args.args[2], L.READ_ONLY)
        self.assertSaid("INSTALLED: final_update_v2 (22 Dec 2026), 12 mods", "6 mod logs:", "fn_tiles.log: 1 line\n",
                        "cinema_hud.log: 1 line\n", "false_color.log: 3 lines; worth a look: fc_err (2)\n",
                        "mod_loader.log: 5 lines; mods switched on: 2, off: 1; "
                        "a mod could not be switched on, tgl_err 4: not enough free memory\n",
                        "film_sims_3d.log: 2 lines; it refused to start, ERR 25: old data", "battery-out reset",
                        "No log from: ", "You can unplug the cable.")
        folder = self.saved("logs")
        self.assertEqual({path.name for path in folder.iterdir()}, {
            "receipt.txt", "mlv2_ram_launch.sh", "summary.txt", "fetch.json", "mod_loader.log", "film_sims_3d.log",
            "fn_tiles.log", "false_color.log", "cinema_hud.log", "opengate_7m3.log"})
        self.assertEqual((folder / "fn_tiles.log").read_text(), "fnt_init 00000001\n")
        self.assertEqual({code for _, code, _ in self.cam.commands}, set(L.READ_ONLY))

    def test_logs_of_every_mod_on_this_mac(self):
        """Each log any local pack's mods or runner names is asked for."""
        names = {path.rsplit("/", 1)[1] for pack in L.local_packs() for path in [*pack.logs, *pack.listed_logs]}
        self.assertLessEqual({"fn_tiles.log", "false_color.log", "opengate_7m3.log", "film_sims_3d.log", "lvt00.bin"}, names)
        self.cam.loaded(SHA2, **{name[:-4]: "x 00000001\n" for name in names if name.endswith(".log")})
        self.cam.files.update({f"{S.MODS}/{name}": bytes(8) for name in names if name.endswith(".bin")})
        self.assertEqual(self.loader("logs"), 0)
        self.assertLessEqual(names - {"receipt"}, {path.name for path in self.saved("logs").iterdir()})

    def test_logs_without_mods(self):
        self.assertEqual(self.loader("logs"), 0)
        self.assertSaid("NOT INSTALLED", "no mod loader in the camera's memory", "No mod has written a log yet.")
        self.new_camera().bluetooth_on()
        self.assertEqual(self.loader("logs"), 0)
        self.assertSaid("NOT INSTALLED", "Bluetooth is on")

    def test_logs_before_the_menu_was_opened(self):
        self.cam.loaded(SHA2)
        self.assertEqual(self.loader("logs"), 0)
        self.assertSaid("INSTALLED", "The mods have not started yet: press MENU")

    def test_logs_in_service_mode_and_with_a_drop(self):
        self.new_camera(S.SERVICE).loaded(SHA2, mod_loader="core_load 00000001\n")
        self.assertEqual(self.loader("logs"), 0)
        cam = self.new_camera()
        cam.loaded(SHA2, mod_loader="core_load 00000001\n")
        cam.unplug_at, cam.back_in = S.MODS + "/fn_tiles.log", 4
        self.assertEqual(self.loader("logs"), 0)
        self.assertEqual(len(cam.claims), 4)
        cam = self.new_camera()
        cam.loaded(SHA2, mod_loader="core_load 00000001\n")
        cam.unplug_at = S.MODS + "/fn_tiles.log"  # for good
        self.assertEqual(self.loader("logs"), 1)
        self.assertSaid("broke before all logs were read")


class Json(Outcomes):
    """The tests above run once more here. What --json says is checked and then put together like the normal text."""
    LOGS, DAMAGED = "click Get the logs on the page Help", "The pack pack is not intact."
    ENDS = {"INSTALLED": {0}, "NOT INSTALLED": {1}, "UNKNOWN": {3}, "STOPPED": {2}, "READY": {0}, "NOT READY": {1},
            "LOGS": {0, 1}, "NO LOGS": {0, 1}}
    test_in_a_terminal = None  # an app reads it, there are no lines that overwrite each other

    def loader(self, *argv, answer="YES") -> int:
        code = super().loader(*argv, "--json", answer=answer)
        self.assertIn(code, self.ENDS[self.end["state"]])
        return code

    def ask(self, out, prompt: str, answer: str) -> str:
        self.assertEqual(prompt, "")  # else it would stand in front of the next line
        return answer

    def read(self, out: str) -> str:
        self.assertTrue(out.isascii() and out.endswith("\n"))
        *self.lines, self.end = [json.loads(line) for line in out.splitlines()]
        said, name = [], ""
        for line in self.lines:
            if line["type"] == "say":
                self.assertEqual(set(line), {"type", "text"})
                said.append(line["text"])
                name = name or line["text"].startswith("Pack: ") and re.match(r"Pack: (.*?), \d+ mods", line["text"]).group(1)
            else:
                self.assertEqual((line["type"], set(line)), ("progress", {"type", "text", "share", "done"}))
                self.assertIsInstance(line["done"], bool)
                self.assertTrue(line["share"] is None or 0 < line["share"] <= 1)
                said += ["  " + line["text"]] * line["done"]
            self.assertEqual(line["text"], line["text"].strip())
            self.assertTrue(line["text"])
        end = self.end
        self.assertEqual((end["type"], set(end)), ("result", {"type", "state", "why", "detail", "steps", "notes"}))
        for part in (end["why"], *end["steps"], *end["notes"]):
            self.assertRegex(part, r"^[^\s{}][^{}]*$")
        said += [f"{end['state']}{': ' * bool(name)}{name or '.'}", end["why"], "Technical detail: " * bool(end["detail"]) + end["detail"],
                 "What to do now:", L.numbered(end["steps"], ""), *end["notes"], ""]
        return "\n".join(said)

    def test_not_confirmed(self):
        for answer in ("", "yes", "no", "YES please"):
            with self.subTest(answer=answer):
                self.assertEqual(self.loader("load", V2, answer=answer), 2)
                self.assertEqual(self.end, {"type": "result", "state": "STOPPED", "why": "Nothing was sent.", "detail": "", "steps": [],
                                            "notes": []})
                self.assertNotIn("YES", self.said)
                self.assertEqual((self.cam.claims, self.cam.unmounted, self.cam.commands), ([], [], []))

    def test_a_good_load_line_by_line(self):
        self.assertEqual(self.loader("load", V2), 0)
        sent = [line for line in self.lines if line["text"].startswith("Sending the mods: ")]
        self.assertEqual([line["text"] for line in sent], [f"Sending the mods: {n} of 19" for n in range(1, 20)])
        self.assertEqual([line["share"] for line in sent], [round(n / 19, 3) for n in range(1, 20)])
        self.assertEqual([line["done"] for line in sent], [False] * 18 + [True])
        self.assertIn({"type": "progress", "text": "The camera is installing them: 12 s", "share": None, "done": False}, self.lines)
        self.assertNotIn("YES", self.said)
        self.assertEqual((self.end["state"], self.end["detail"], self.end["steps"][0]), ("INSTALLED", "", "Unplug the cable."))
        self.assertRegex(self.end["notes"][-1], r"^Saved in camera_logs/load_\d{8}_\d{6}/$")
        self.assertEqual(json.loads((self.saved("load") / "load.json").read_text())["result"], "INSTALLED")

    def test_cable_pulled_and_refused(self):
        """The two that matter most to somebody who only sees the app: true words, and what to press next."""
        self.cam.unplug_at = S.STAGE + "/p007"
        self.assertEqual(self.loader("load", V2), 1)
        shares = [line["share"] for line in self.lines if line.get("share")]
        self.assertEqual(shares, [round(n / 19, 3) for n in range(1, 8)])
        self.assertEqual(self.end["why"], "The USB connection broke before all the mods were on the camera.")
        self.assertEqual(self.end["steps"][-1], "Plug the cable in, wait 10 seconds and run the load again.")
        self.new_camera().fails = ("install", ["MLV2_RESULT=-95 freeze"])
        self.assertEqual(self.loader("load", V2), 1)
        self.assertEqual(self.end["detail"], "MLV2_RESULT=-95 freeze")
        self.assertIn("could not be paused", self.end["why"])
        self.assertNotIn("load-mod.sh", self.said)

    def test_logs_that_end_early(self):
        self.cam.unplug_at = S.RECEIPT
        self.assertEqual(self.loader("logs"), 1)
        self.assertEqual((self.end["state"], self.end["why"]), ("NO LOGS", "The USB connection broke before all logs were read."))
        self.assertEqual(self.end["steps"][-1], "Plug the cable in, wait 10 seconds and run Get the logs again.")
        self.new_camera(S.AUTO)
        self.assertEqual(self.loader("logs"), 1)
        self.assertEqual(self.end["state"], "NO LOGS")

    def test_the_camera_sees_no_difference(self):
        """Every command, its time and what is on the camera afterwards are the same with and without --json."""
        def slow(cam): cam.extra_seconds = 75
        def pulled(cam): cam.unplug_at, cam.back_in = S.LIBJIT, 5
        def drops(cam): cam.drop = (3, 30, S.MASS_STORAGE)
        def fails(cam): cam.fails = ("install", ["MLV2_RESULT=-95 freeze"])
        def loaded(cam): cam.loaded(SHA2, mod_loader="core_load 00000001\n")
        for what, change in ("load", None), ("load", slow), ("load", pulled), ("load", drops), ("load", fails), ("logs", loaded):
            with self.subTest(what=what, change=change and change.__name__):
                seen = []
                for case in Outcomes("test_good_load"), Json("test_good_load"):
                    self.addCleanup(case.doCleanups)
                    case.setUp()
                    cam = case.cam
                    if change:
                        change(cam)
                    code = case.loader(what, *[V2] * (what == "load"))
                    seen.append((code, cam.commands, cam.usb_times, cam.stops, cam.claims, cam.unmounted, cam.files))
                self.assertGreater(len(seen[0][1]), 10)
                self.assertEqual(*seen)


class Launcher(unittest.TestCase):
    """The launcher the camera runs, taken out of libJit.so, with its fixed paths moved into a sandbox folder and
    macOS tools in the place of the camera's busybox."""

    def script(self) -> str:
        library = (V2 / "libJit.so").read_bytes()
        return library[library.index(b"#!/bin/sh"):].split(b"\0")[0].decode()

    def run_launcher(self, *, upload=True, guard="good", members=("guard", "mlv2.req", "core.bin", "a.mod"), stage_exists=False,
                     damaged=False, ready=True, before=None, on_install="") -> str | None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        for name in ("tmp_bt/kit", "setting", "etc", "proc/158", "upload", "make"):
            (root / name).mkdir(parents=True)
        (root / "setting/settings.dat").write_text("sony")
        (root / "proc/mounts").write_text(f"none {root}/tmp_bt tmpfs rw,relatime,size=4096k 0 0\n")
        (root / "proc/158/comm").write_text("im.elf\n")
        (root / "proc/158/maps").write_text("x /usr/lib/libtestcmd.so\nx /usr/lib/viewUnified2.so\n" if ready else "\n")
        check = "\n".join(S.STEPS["check"])
        (root / "make/guard").write_text(f"""#!/bin/dash
if [ "$1" = install ]; then {on_install or 'touch ../installed; echo MLV2_RESULT=0 changed=1'}; exit; fi
if [ -e ../installed ]; then echo "STATE hooks=v2 v1_build=-1 shim=shim"; echo "MLV2_RESULT=0 changed=0"; exit; fi
{'echo "' + check + '"' if guard == "good" else guard}
""")
        for name in ("mlv2.req", "core.bin", "a.mod", "readme.txt"):
            (root / "make" / name).write_text(name)
        with tarfile.open(root / "card.tar", "w") as archive:
            for name in members:
                archive.add(root / "make" / name, name)
        archive = (root / "card.tar").read_bytes()
        for at in range(0, len(archive), L.CHUNK):
            (root / f"upload/p{at // L.CHUNK:03d}").write_bytes(archive[at:at + L.CHUNK] if not damaged else b"x" * 512)
        (root / "upload/usb_ready").write_text("ok\n")
        (root / "busybox").write_text(f"""#!/bin/dash
applet=$1; shift
case $applet in
  sleep) {f'cp {root}/upload/* {root}/tmp_bt/mlv2/' if upload else ':'} ;;
  sha256sum) exec /sbin/sha256sum "$@" ;;
  *) exec $applet "$@" ;;
esac
""")
        script = re.sub(r"set -- [0-9a-f]{64}", "set -- " + hashlib.sha256(archive).hexdigest(), self.script())
        script = re.sub(r"(?<![\w}])/(tmp_bt|setting|etc/ld|proc)\b", rf"{root}/\1", script).replace("/bin/busybox", f"{root}/busybox")
        (root / "tmp_bt/kit/mlv2_ram_launch.sh").write_text(script)
        os.chmod(root / "busybox", 0o755)
        if stage_exists:
            (root / "tmp_bt/mlv2").mkdir()
        if before:
            before(root)
        subprocess.run(["/bin/dash", str(root / "tmp_bt/kit/mlv2_ram_launch.sh")], timeout=60, cwd="/",
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        receipt = root / "tmp_bt/mlv2/receipt"
        return receipt.read_text() if receipt.exists() else None

    def test_good(self):
        receipt = self.run_launcher()
        self.assertEqual(L.judge(receipt).state, "INSTALLED", receipt)
        self.assertIn("card.tar: OK", receipt)

    def test_failures(self):
        def hook(root): (root / "etc/ld.so.preload").write_text("/setting/mlv2.so\n")
        def boot_file(root): (root / "setting/mlv2_sd_boot.sh").write_text("x")
        for options, words in (
            ({"before": hook}, "permanently installed"), ({"before": boot_file}, "permanently installed"),
            ({"ready": False}, "normal screen"), ({"upload": False}, "did not all arrive"), ({"damaged": True}, "damaged"),
            ({"members": ("guard", "mlv2.req", "core.bin", "readme.txt")}, "does not accept"),
            ({"guard": "echo MLV2_RESULT=-5 identity; exit 1"}, "not the one the pack is made for"),
            ({"guard": "echo STATE hooks=unknown; echo MLV2_RESULT=0 changed=0"}, "not in its original state"),
            ({"on_install": "echo MLV2_RESULT=-95 freeze; exit 1"}, "could not be paused"),
            ({"on_install": "echo MLV2_RESULT=0 changed=1"}, "check afterwards did not pass"),
            ({"on_install": "touch ../installed; echo new >> ../../setting/settings.dat; echo MLV2_RESULT=0 changed=1"},
             "settings files changed"),
        ):
            with self.subTest(words=words):
                receipt = self.run_launcher(**options)
                verdict = L.judge(receipt)
                self.assertEqual(verdict.state, "NOT INSTALLED", receipt)
                self.assertIn(words, verdict.why)

    def test_gives_up_silently_when_a_file_was_there_first(self):
        """Why the loader waits for the launcher: a file sent too early makes the folder, and that ends the launcher."""
        self.assertIsNone(self.run_launcher(stage_exists=True))


class Script(unittest.TestCase):
    """./load-mod.sh in a copy of this folder. `sudo` is a stand-in that only notes that it was asked."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = root = Path(folder.name).resolve() / "a7iii mods"  # a space, as in many folder names
        for name in ("tools/loader", "experimental", ".venv/bin", "bin"):
            (root / name).mkdir(parents=True)
        shutil.copy(REPO / "load-mod.sh", root)
        shutil.copy(HERE / "a7m3_loader.py", root / "tools/loader")
        (root / "pmca").symlink_to(REPO / "pmca")
        for pack in (V1, V2):
            shutil.copytree(pack, root / "experimental" / pack.name)
        for path, text in ((".venv/bin/python", f'exec "{sys.executable}" -B "{Path(__file__).resolve()}" --simulated "$@"'),
                           ("bin/sudo", f'echo "$*" >> "{root}/sudo.txt"\nshift 2\nexport SIM_ROOT=1 SUDO_UID=$(id -u) SUDO_GID=$(id -g)\nexec "$@"')):
            (root / path).write_text(f"#!/bin/sh\n{text}\n")
            os.chmod(root / path, 0o755)

    def script(self, *args, camera="", answer="YES\n") -> int:
        done = subprocess.run([str(self.root / "load-mod.sh"), *args], input=answer, stdout=subprocess.PIPE, cwd="/",
                              stderr=subprocess.STDOUT, text=True, timeout=120, env={
                                  "PATH": f"{self.root}/bin:/usr/bin:/bin", "SIM_CAMERA": camera, "HOME": str(self.root)})
        self.said = done.stdout
        self.assertNotIn("Traceback", self.said)
        return done.returncode

    def asked_for_password(self) -> bool:
        return (self.root / "sudo.txt").exists()

    def test_load(self):
        for args, name in ((), "final_update (20 Dec 2026)"), (("v2",), "final_update_v2 (22 Dec 2026)"):
            with self.subTest(args=args):
                self.assertEqual(self.script(*args), 0, self.said)
                self.assertIn(f"\nINSTALLED: {name}", self.said)
                saved = self.root / re.search(r"Saved in (camera_logs/load_\d{8}_\d{6}/)", self.said).group(1)
                self.assertEqual(json.loads((saved / "load.json").read_text())["pack"], name)
                self.assertEqual((saved / "receipt.txt").read_text(), S.GOOD_RECEIPT)

    def test_not_installed_and_unknown(self):
        self.assertEqual(self.script("v2", camera="cam.fails = ('install', ['MLV2_RESULT=-95 freeze'])"), 1, self.said)
        self.assertIn("run ./load-mod.sh v2 again", self.said)
        self.assertEqual(self.script(camera="cam.drop = (3, None, 0)"), 3, self.said)
        self.assertIn("run ./load-mod.sh again", self.said)

    def test_no_password_when_something_is_wrong(self):
        flip = self.root / "experimental/final_update/MLV2.TAR"
        for camera in ("cam.mode = None", "cam.mode = S.AUTO", "cam.sony_driver = True", ""):
            if not camera:
                flip.write_bytes(flip.read_bytes()[:-1] + b"x")
            self.assertEqual(self.script(camera=camera), 1, self.said)
            self.assertIn("NOT READY", self.said)
        self.assertFalse(self.asked_for_password())

    def test_check(self):
        self.assertEqual(self.script("check"), 0, self.said)
        self.assertIn("ok  Camera: connected in Mass Storage mode.", self.said)
        self.assertEqual(self.script("check", camera="cam.sony_driver = True"), 1)
        self.assertIn(UNLOAD, self.said)
        self.assertFalse(self.asked_for_password())

    def test_logs(self):
        self.assertEqual(self.script("logs", camera=f"cam.loaded('{SHA2}', fn_tiles='fnt_init 00000001')"), 0, self.said)
        self.assertIn("fn_tiles.log: 1 line", self.said)
        self.assertEqual(len(list((self.root / "camera_logs").glob("logs_*/fn_tiles.log"))), 1)

    def test_for_the_app(self):
        """The way the script of A7 Mods starts it: a pipe for YES, sudo, --json, and a file for the lines and one for the exit code."""
        for camera, state, code in ("", "INSTALLED", 0), ("cam.unplug_at = S.STAGE + '/p003'", "NOT INSTALLED", 1):
            subprocess.run("echo YES | bin/sudo -p 'Your Mac password: ' /bin/sh -c 'trap \"\" HUP; exec .venv/bin/python -B tools/loader/a7m3_loader.py "
                           "load experimental/final_update_v2 --json > \"$1\" 2>&1' A7Mods out; echo $? > out.exit", shell=True, cwd=self.root, timeout=120,
                           env={"PATH": "/usr/bin:/bin", "SIM_CAMERA": camera})
            lines = [json.loads(line) for line in (self.root / "out").read_text().splitlines()]
            self.assertEqual((lines[-1]["type"], lines[-1]["state"]), ("result", state))
            self.assertEqual((self.root / "out.exit").read_text(), f"{code}\n")

    def test_our_own_pack(self):
        """Offered only once its folder is there."""
        self.assertEqual(self.script("master"), 1)
        self.assertEqual(self.said, "Usage: ./load-mod.sh [v2|check|logs]\n")
        shutil.copytree(V1, self.root / "experimental/master_pack")
        shutil.copytree(V2, self.root / "experimental/master_pack/old_loader")
        shutil.copytree(V2, self.root / "experimental/my_pack")
        for name, folder in (("master", "master_pack"), ("master-old", "old_loader"), ("my", "my_pack")):
            self.assertEqual(self.script(name), 0, self.said)
            self.assertIn(f"\nINSTALLED: {folder}", self.said)
        self.assertEqual(self.script("check"), 0)
        self.assertIn("ok  Pack master_pack", self.said)
        for wrong in (("help",), ("v2", "check")):
            self.assertEqual(self.script(*wrong), 1)
            self.assertEqual(self.said, "Usage: ./load-mod.sh [v2|master|master-old|my|check|logs]\n")

    def test_python_is_missing(self):
        shutil.rmtree(self.root / ".venv")
        self.assertEqual(self.script(), 1)
        self.assertIn("python3 -m venv .venv", self.said)


def simulated(argv: list[str]) -> int:
    """What the sandbox's Python runs: its copy of the loader, on a simulated camera set up by $SIM_CAMERA."""
    argv.remove("-B")
    spec = importlib.util.spec_from_file_location("a7m3_loader", argv[0])
    sys.modules["a7m3_loader"] = loader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loader)
    camera = S.SimCamera()
    exec(os.environ["SIM_CAMERA"], {"cam": camera, "S": S})
    with contextlib.ExitStack() as stack:
        for patch in simulate(loader, camera, "SIM_ROOT" in os.environ):
            stack.enter_context(patch)
        return loader.main(argv[1:])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--simulated"]:
        sys.exit(simulated(sys.argv[2:]))
    unittest.main()
