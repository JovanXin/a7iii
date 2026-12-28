"""Puts an A7 III mod pack into the camera's memory over USB, then reads the camera's own receipt and says in plain
words what happened. ./load-mod.sh calls it; it takes any pack folder and enforces that pack's own checksums.

  a7m3_loader.py check [PACK ...]   Mac driver, cable, USB mode and pack files; sends nothing to the camera
  a7m3_loader.py load PACK          loads the pack: INSTALLED, NOT INSTALLED or UNKNOWN (needs sudo)
  a7m3_loader.py logs               copies the mods' logs to camera_logs/ (read-only; needs sudo)

With --json each line is a JSON object for the app A7 Mods, by "type": say (text), progress (text, share 0 to 1 or null, done)
and, once at the end, result (state, why, detail, steps, notes). load then waits for YES without asking for it.

Exit codes: 0 installed, ready or logs saved; 1 not; 2 stopped by the user or wrong use; 3 unknown.

The USB sequence comes from run_a7m3_ram_test.py, forked from ivica00 / AlphaPrism-dev/prism-research
(tools/research/run_a7m3_ram_test.py), MIT License. See LICENSES/MIT-prism-research-ivica00.txt.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from dataclasses import dataclass, field
import datetime
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import re
import signal
import struct
import subprocess
import sys
import tarfile
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
MODEL, FIRMWARE = "ILCE-7M3", "4.04"
MAX_MODS = 16  # room in the author's core.bin; the lab's says its own number in its text ("lab loader: 48 mods")
MEMORY_DISK = 4096 * 1024  # what the launcher mounts; at its peak it holds MLV2.TAR twice, and then its files
KEXTSTAT, DISKUTIL = "/usr/sbin/kextstat", "/usr/sbin/diskutil"
now, sleep = time.monotonic, time.sleep

SONY = 0x054C
MASS_STORAGE, SERVICE, AUTO = 0x0C02, 0x0336, 0x0C01

# The camera's service commands (category 0x1001). No other command is ever sent.
CATEGORY = 0x1001
MOUNT, SET_PATH, PUT_FILE, GET_FILE, DELETE_FILE = 0x4002, 0x400F, 0x4010, 0x4011, 0x4012
READ_ONLY = frozenset({MOUNT, SET_PATH, GET_FILE})
LOADING = READ_ONLY | {PUT_FILE, DELETE_FILE}
# Three selector bytes: area 0 (/tmp/jiritsu), 0xFF, transform 0. With one byte the camera answers 0x10000201.
SELECT = b"\x00\xff\x00"

LIBJIT = "/tmp/jiritsu/libJit.so"
STAGE = "/tmp_bt/mlv2"
RECEIPT = STAGE + "/receipt"
KIT = "/tmp_bt/kit/mlv2_ram_launch.sh"  # the launcher our libJit.so writes; it carries the pack's checksum
VIAS = ("../..", "/tmp/jiritsu/../..")  # the camera takes paths from its service folder, /tmp/jiritsu
CHUNK = 20480
# When the camera's own Bluetooth starts, it puts a memory disk on /tmp_bt (libBTUtils.so, CTmpDir::mountPartition).
# The mod loader needs that folder and gives up without a word, while every upload still succeeds.
BLUETOOTH = ("/tmp_bt/bsa_s_pid", "/tmp_bt/bt-daemon-socket")

NO_FILE, CANNOT_OPEN, FULL, CHANGED = 0x10000006, 0x10000008, 0x10000009, 0x1000000A
NO_BUFFER, NOT_STARTED, AREA_FULL, SCRIPT_BUSY = 0x10000015, 0x10000000, 0x1000000F, 0x10000011

START_LIMIT = 20  # s for the launcher's first line after its library was sent
ASK_LIMIT = 15  # s more for it to ask for the files; it waits for them itself, so sending after that is fine
QUIET = 12  # s without USB traffic after the last file: the install pauses the program that answers USB (E0843)
STAY = 10  # s after the last file before service mode may end: leaving during the install makes it fail (E0846)
SECOND_LOOK = 25  # s after the last file before a new connection reads the receipt
RECEIPT_LIMIT = 60  # s after the last file to wait for the receipt's last line

BLUETOOTH_OFF = "On the camera: MENU → Network → Bluetooth Settings → Bluetooth Function → Off."
MASS_STORAGE_ON = "On the camera: MENU → Setup → USB Connection → Mass Storage."
RETRY = "Plug the cable in, wait 10 seconds and run {again} again."
CLEAR = (
    "Unplug the cable.",
    "Switch the camera off and take the battery out. Switching it off is not enough: its memory stays on.",
    "With the battery out, turn the power switch ON for 5 seconds, then OFF.",
    "Wait 10 seconds, put the battery back, switch the camera on and wait for the live picture.",
)
RESET = CLEAR + (RETRY,)
RECONNECT = ("Unplug the cable, switch the camera off and on, and wait for the live picture.", RETRY)
ANOTHER_CABLE = CLEAR + ("Use another cable or USB port, straight into the Mac, not through a hub.", RETRY)
MEMORY = (BLUETOOTH_OFF,) + CLEAR + ("Do not take pictures or open menus first. " + RETRY,)
ASK = (
    "Do not load again yet; it would end the same way.",
    "Keep the folder named below. It holds what the camera said, and whoever looks into this needs it.",
)
SAME_AGAIN = "If it ends the same way again, stop and keep the folder named below for whoever helps."
BY_CHANCE = "This can happen by chance. If it ends this way three times in a row, stop and keep the folder named below."
VERSION = (
    "On the camera: MENU → Setup → Version. It has to be an ILCE-7M3 with Ver. 4.04.",
    "If it is anything else, stop: these packs do not fit it. If it is right, clear the camera's memory:",
) + RESET
LOOK = (
    "Unplug the cable, wait for the live picture, then count to 20.",
    "Press MENU, close the menu again, and press MENU once more.",
    "Go to the last tab. Tab 7 called MODS means the mods are installed. No tab 7 means they are not.",
    "To have it confirmed, plug the cable in, wait 10 seconds and {logs}.",
    "If there is no tab 7: unplug, battery out, power switch ON for 5 seconds and OFF, wait 10 seconds, battery in, "
    "then run {again} again.",
)
START_MODS = (
    "Unplug the cable.",
    "Press MENU and close the menu again. That starts the mods.",
    "Press MENU and go to tab 7, MODS, to switch them on.",
)

# What the camera's receipt can say when a load fails, most telling first: (line, what it means, what to do).
FAILURES = (
    (r"A7M3_RAM_REFUSED", "The camera has a permanently installed mod loader, and this one does not run beside it.", ASK),
    (r"A7M3_RAM_LOW_MEM|No space left|[Cc]an.?t fork|[Cc]annot (allocate|fork)|[Oo]ut of memory",
     "The camera did not have enough free memory.", MEMORY),
    (r"A7M3_RAM_NOT_READY", "The camera did not reach its normal screen within 5 minutes.", RESET),
    (r"A7M3_RAM_USB_TIMEOUT", "The camera waited for the mods, but they did not all arrive in time.", ANOTHER_CABLE),
    (r"card\.tar: FAILED|WARNING: .*checksum", "The mods arrived damaged, so the camera did not use them.", ANOTHER_CABLE),
    (r"A7M3_RAM_BAD_MEMBER", "The pack holds a file the camera's loader does not accept.", ASK),
    (r"A7M3_RAM_PERSISTENT_CHANGED|A7M3_RAM_LOCKED",
     "One of the camera's own settings files changed during the load, so the loader locked itself to be safe. "
     "Usually that is the camera saving a setting at the wrong moment.", RESET),
    (r"MLV2_RESULT=-\d+ changed=1", "The mods went in, but one of the camera's own programs may not have been let go "
     "properly afterwards. Do not take pictures; clear the camera's memory now.", RESET),
    (r"MLV2_RESULT=-92 freeze", "The loader has to pause the camera's own programs for a moment, and one of them did not "
     "pause. So the loader stopped, let them all go on and changed nothing. Nothing is broken.", RESET + (BY_CHANCE,)),
    (r"MLV2_RESULT=-3\b", "The pack's install plan is faulty.", ASK),
    (r"MLV2_RESULT=-5\b", "The camera's software is not the one the pack is made for.", VERSION),
    (r"MLV2_RESULT=-1[01]\b", "The loader could not read the camera's memory.", RESET),
    (r"MLV2_RESULT=-1[234]\b", "The camera's memory is not in its original state; something else has changed it.", RESET),
    (r"MLV2_RESULT=-15\b", "One change did not hold, so the loader put everything back.", RESET),
    (r"MLV2_RESULT=-16\b", "One change failed and could not be fully undone. Clear the camera's memory now.", RESET),
    (r"MLV2_RESULT=-17\b", "The camera was busy at exactly the wrong spot, so nothing was changed.", RESET),
    (r"MLV2_RESULT=-9[0-6]\b", "The camera's main program could not be paused safely, so nothing was changed.", RESET),
    (r"MLV2_RESULT=-\d+", "The loader on the camera stopped with an error.", RESET),
    (r"A7M3_RAM_GUARD_REFUSED", "The camera's memory is not in its original state; something else has changed it.", RESET),
    (r"A7M3_RAM_VERIFY_FAILED rc", "The mods went in, but the camera's check afterwards did not pass.", RESET),
    (r"A7M3_RAM_VERIFY_FAILED", "The loader on the camera stopped before the mods were in.", RESET),
)

# Film Sims 3D shows these as "NOT INSTALLED (ERR n)" on the camera.
FILM_SIMS_ERR = {
    25: "old data is in the memory it needs", 27: "its code was changed by something else, so it switched itself off",
    28: "something was writing in its memory just then",
    **{n: "another or older copy of its code is in the way" for n in (20, 22, 23, 26)},
}
# The loader core's own numbers for a mod that could not be switched on (tgl_err in mod_loader.log).
SWITCH_ERR = {
    2: "another change is already in its place", 3: "its file could not be opened", 4: "not enough free memory",
    5: "its file is cut short", 6: "its file is damaged", 7: "the camera did not allow the change",
    8: "it does not fit this camera",
}
# Words in a log that tell of trouble. Some mods log "busy" and "deferred" in normal use.
TROUBLE = re.compile(r"refus|reject|(?<!def)err|fail|bad|region_busy|kit_trip|unexpected|foreign|mismatch|stuck|nolib")


class PackError(Exception):
    """The pack folder is not what was released."""


class CameraStatus(Exception):
    """The camera answered a command with an error. The connection is still good."""

    def __init__(self, command: int, status: int):
        super().__init__(f"command {command:#06x} answered {status:#010x}")
        self.status = status


class LinkLost(Exception):
    """USB failed in the middle of an exchange. Nothing more may be sent on that connection."""


class Problem(Exception):
    """A reason to stop before anything reaches the camera, in the user's words, with what to do."""

    def __init__(self, why: str, steps=(), detail: str = ""):
        super().__init__(why)
        self.why, self.steps, self.detail = why, tuple(steps), detail


@dataclass
class Verdict:
    state: str  # INSTALLED, NOT INSTALLED or UNKNOWN
    why: str
    steps: tuple = ()
    detail: str = ""  # the camera's own words


class Log:
    """What was sent and answered, for the .json file beside the receipt."""

    def __init__(self):
        self.events: list[dict] = []

    def __call__(self, event: str, **more) -> None:
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")
        self.events.append({"t": stamp, "event": event, **more})


open_line = False  # a progress line is on the screen and can be overwritten
as_json = False  # --json


def emit(kind: str, **more) -> None:
    print(json.dumps({"type": kind, **more}), flush=True)


def say(text: str = "") -> None:
    global open_line
    if as_json:
        return emit("say", text=text.strip()) if text else None
    print("\n" * open_line + text, flush=True)
    open_line = False


def progress(text: str, done: bool = False, share: float | None = None) -> None:
    """A line that the next one overwrites. In a file or a pipe only the last one is written."""
    global open_line
    if as_json:
        return emit("progress", text=text, share=share, done=done)
    if sys.stdout.isatty():
        print(f"\r  {text}\033[K", end="\n" * done, flush=True)
        open_line = not done
    elif done:
        say(f"  {text}")


def fill(step: str, again: str) -> str:
    return step.format(again=again, logs="click Get the logs on the page Help" if as_json else "run ./load-mod.sh logs")


def numbered(steps, again: str) -> str:
    return "\n".join(f"  {n}. {fill(step, again)}" for n, step in enumerate(steps, 1))


def result(state: str, why: str, steps=(), again: str = "", detail: str = "", notes=()) -> bool:
    """With --json: how it ended, in one line. Without it the caller says it in text."""
    if as_json:
        emit("result", state=state, why=why, detail=detail, steps=[fill(step, again) for step in steps], notes=list(notes))
    return as_json


# ---------------------------------------------------------------- the pack

@dataclass
class Pack:
    folder: Path
    version: str
    tar: bytes
    libjit: bytes
    sha: str
    mods: dict[str, str]  # {file in the pack: name in the MODS tab}
    logs: dict[str, str] = field(default_factory=dict)  # {log on the camera: mod that writes it}
    listed_logs: tuple = ()  # what the pack's own runner fetches

    @property
    def name(self) -> str:
        day = re.search(r"20\d{6}", self.version)
        try:
            when = datetime.datetime.strptime(day.group(), "%Y%m%d").strftime("%-d %b %Y")
        except (AttributeError, ValueError):
            when = self.version
        return f"{self.folder.name} ({when})"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def literal(source: Path, name: str):
    """The constant `name` in a pack's own runner, read from its text without running it."""
    for node in ast.parse(source.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == name for t in node.targets):
            return ast.literal_eval(node.value)
    return None


def read_pack(folder: Path) -> Pack:
    """Reads a pack and checks it against every pin it carries: its runner's PINNED_FILES, manifest.json, SHA256SUMS,
    the checksum inside libJit.so, and the size and checksum of each mod."""

    def need(ok, why: str) -> None:
        if not ok:
            raise PackError(why)

    try:
        for name in ("MLV2.TAR", "libJit.so", "manifest.json"):
            need((folder / name).is_file(), f"{name} is missing.")
        tar, libjit = (folder / "MLV2.TAR").read_bytes(), (folder / "libJit.so").read_bytes()
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        files = manifest["files"]
        pins = {name: (files[name]["bytes"], files[name]["sha256"]) for name in ("MLV2.TAR", "libJit.so")}
        need((manifest["target"], manifest["firmware"]) == (MODEL, FIRMWARE), f"It is not made for {MODEL} {FIRMWARE}.")

        runner, listed_logs = folder / "run_a7m3_ram_test.py", ()
        if runner.is_file():
            own = {name: tuple(pin) for name, pin in (literal(runner, "PINNED_FILES") or {}).items()}
            need({name: own.get(name) for name in pins} == pins, "Its runner and manifest.json disagree.")
            pins, listed_logs = own, tuple(literal(runner, "FETCH_LOG_PATHS") or ())
        for name, pin in pins.items():
            data = {"MLV2.TAR": tar, "libJit.so": libjit}.get(name) or (folder / name).read_bytes()
            need((len(data), sha256(data)) == pin, f"{name} has the wrong checksum.")
        sums = folder / "SHA256SUMS"
        for line in sums.read_text(encoding="utf-8").splitlines() if sums.is_file() else ():
            want, name = line.split(maxsplit=1)
            need((folder / name.lstrip("*")).is_file(), f"{name} is missing.")
            need(sha256((folder / name.lstrip("*")).read_bytes()) == want, f"{name} has the wrong checksum.")
        inside = re.findall(rb"set -- ([0-9a-f]{64})", libjit)
        need(not inside or inside == [sha256(tar).encode()], "libJit.so belongs to a different MLV2.TAR.")

        mods, logs, seen, room = {}, {}, [], MAX_MODS
        with tarfile.open(fileobj=io.BytesIO(tar), mode="r:") as archive:
            for member in archive.getmembers():
                seen.append(member.name)
                if member.name in ("guard", "mlv2.req", "core.bin") and member.isreg():
                    if member.name == "core.bin":
                        own = re.search(rb"lab loader: (\d+) mods", archive.extractfile(member).read())
                        room = int(own[1]) if own else MAX_MODS
                    continue
                need(member.isreg() and re.fullmatch(r"[\w-][\w.-]*\.mod", member.name),
                     f"MLV2.TAR holds {member.name!r}, which the camera's loader refuses.")
                data, entry = archive.extractfile(member).read(), files.get(member.name)
                need(entry and (len(data), sha256(data)) == (entry["bytes"], entry["sha256"]),
                     f"{member.name} does not match manifest.json.")
                mods[member.name] = entry["display_name"]
                for path in re.findall(rb"/tmp_bt/mods/[\w.-]+\.(?:log|bin)", data):
                    logs[path.decode()] = entry["display_name"]
        need(len(seen) == len(set(seen)) and {"guard", "mlv2.req", "core.bin"} <= set(seen), "MLV2.TAR is not complete.")
        need({name for name in files if name.endswith(".mod")} == set(mods), "manifest.json lists other mods.")
        need(len(mods) <= room, f"It has {len(mods)} mods; the loader takes {room}.")
        need(3 * len(tar) <= MEMORY_DISK, "MLV2.TAR is too big for the camera's memory disk.")
        return Pack(folder, str(manifest["version"]), tar, libjit, sha256(tar), mods, logs, listed_logs)
    except (OSError, SyntaxError, ValueError, KeyError, TypeError, AttributeError, tarfile.TarError) as exc:
        raise PackError(f"It cannot be read ({type(exc).__name__}: {exc}).") from exc


def local_packs() -> list[Pack]:
    """Every intact pack on this Mac: to name what the camera holds and to know which logs exist."""
    packs = []
    for folder in [*sorted((ROOT / "experimental").glob("*/")), ROOT]:
        if (folder / "MLV2.TAR").is_file():
            try:
                packs.append(read_pack(folder))
            except PackError:
                pass
    return packs


def pack_in_camera(kit: bytes | None) -> tuple[str, Pack | None]:
    """(checksum, pack) of the launcher found in the camera's memory."""
    found = re.search(rb"set -- ([0-9a-f]{64})", kit or b"")
    sha = found.group(1).decode() if found else ""
    return sha, next((pack for pack in local_packs() if pack.sha == sha), None)


# ---------------------------------------------------------------- the Mac

def mac(*command: str) -> tuple[int, str]:
    """(exit code, output) of a macOS tool."""
    try:
        done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
        return done.returncode, done.stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        return -1, str(exc)


def unload(drivers=("com.sony.driver.dsccamDeviceInfo00",)) -> str:
    return "; ".join([f"sudo kmutil unload -b {name}" for name in drivers] + ["sudo kmutil clear-staging"])


def check_driver() -> str:
    code, output = mac(KEXTSTAT)
    drivers = sorted(set(re.findall(r"\bcom\.sony\.driver\.[\w.-]+", output)))
    if drivers:
        raise Problem("Sony's own Mac driver is loaded and holds on to the camera.", (
            "Unplug the camera. The driver cannot be unloaded while it is connected.",
            f"Run this; it asks for your Mac password:  {unload(drivers)}",
            "Plug the camera back in, wait 10 seconds and run {again} again."), ", ".join(drivers))
    return "Mac: the list of drivers could not be read." if code else "Mac: no Sony driver in the way."


def camera_disks() -> list[str]:
    """Only the camera's own disks: USB media named DSC."""
    disks = re.findall(r"^(/dev/disk\d+)", mac(DISKUTIL, "list", "external", "physical")[1], re.M)
    info = {disk: mac(DISKUTIL, "info", disk)[1] for disk in disks}
    return [disk for disk in disks if re.search(r"Media Name: +DSC *$", info[disk], re.M)
            and re.search(r"Protocol: +USB", info[disk])]


def put_disks_away() -> None:
    disks = camera_disks()
    for disk in disks:
        code, output = mac(DISKUTIL, "unmountDisk", disk)
        if code:
            raise Problem("A program on the Mac is using the camera's memory card.",
                          ("Close every program that shows its photos or videos, and its windows in Finder.",
                           "Run {again} again."), output.strip())
    if disks:
        sleep(1)


def need_root() -> None:
    if os.geteuid() != 0:
        raise Problem("Taking over the camera's USB connection needs your Mac password.",
                      ("Run {again}; it asks for the password itself.",))


# ---------------------------------------------------------------- USB

def usb_backend():
    import libusb_package
    import usb.backend.libusb1
    return usb.backend.libusb1.get_backend(find_library=libusb_package.find_library)


def usb_stack() -> SimpleNamespace:
    try:
        sys.path.insert(0, str(ROOT))
        import usb.core
        import usb.util
        from pmca.usb.driver.generic import GenericUsbDriver
        from pmca.usb.driver.generic.libusb import UsbBackend
        from pmca.usb.sony import SonySenserAuthDevice, SonySenserDevice
        backend = usb_backend()
        if backend is None:
            raise ImportError("libusb was not found")
    except ImportError as exc:
        raise Problem("The USB software in this folder is not complete.",
                      ("Run this in the a7iii-mods folder:  .venv/bin/python -m pip install -r requirements.txt",
                       "Run {again} again."), str(exc)) from exc
    return SimpleNamespace(core=usb.core, util=usb.util, backend=backend, Driver=GenericUsbDriver, Bulk=UsbBackend,
                           Auth=SonySenserAuthDevice, Senser=SonySenserDevice)


def sony_devices(usb) -> list:
    try:
        return list(usb.core.find(find_all=True, idVendor=SONY, backend=usb.backend))
    except usb.core.USBError:
        return []


def find_camera(usb, service_ok: bool):
    """The one camera, or a Problem that says what is wrong with the cable or the USB mode."""
    devices = sony_devices(usb)
    cameras = [d for d in devices if d.idProduct in (MASS_STORAGE, SERVICE)]
    others = ", ".join(f"054C:{d.idProduct:04X}" for d in devices)
    mode = ("Unplug the cable.", MASS_STORAGE_ON, RETRY)
    if len(cameras) > 1:
        raise Problem("Two Sony cameras are connected.", ("Unplug the one you do not want to change.", "Run {again} again."))
    if not cameras and any(d.idProduct == AUTO for d in devices):
        raise Problem("The camera's USB setting is Auto. It has to be Mass Storage.", mode, others)
    if not cameras and devices:
        raise Problem("A Sony device is connected, but not a camera in Mass Storage mode.", mode, others)
    if not cameras:
        raise Problem("The Mac does not see a camera on USB.", (
            "Switch the camera on and wait for the live picture.", MASS_STORAGE_ON,
            "Plug it straight into the Mac, not through a hub. It has to be a data cable; one that only charges will not do.",
            "Wait 10 seconds and run {again} again."))
    if cameras[0].idProduct == SERVICE and not service_ok:
        raise Problem("The camera is still in service mode from a run that was cut off.", RECONNECT, others)
    return cameras[0]


def camera_back(usb, seconds: float, modes=(MASS_STORAGE, SERVICE)) -> bool:
    """True once the camera has been on USB three looks in a row."""
    end, seen = now() + seconds, 0
    while now() < end:
        seen = seen + 1 if any(d.idProduct in modes for d in sony_devices(usb)) else 0
        if seen == 3:
            return True
        sleep(0.5)
    return False


def in_a_terminal() -> bool:
    """Whether a window of Terminal, or of another app with a command line, is behind this run."""
    try:
        os.close(os.open("/dev/tty", os.O_RDONLY))
    except OSError:
        return False
    return True


def claim(usb, device, log: Log) -> None:
    """Take the camera's USB interface over from macOS."""
    def detach():
        if device.is_kernel_driver_active(0):
            device.detach_kernel_driver(0)

    for step in (detach, device.set_configuration):
        try:
            step()
        except Exception as exc:  # noqa: BLE001 - not needed everywhere; claiming decides
            log(step.__name__, error=repr(exc))
    try:
        usb.util.claim_interface(device, 0)
    except (usb.core.USBError, NotImplementedError) as exc:
        number = getattr(exc, "errno", None)
        log("claim_interface", error=repr(exc), number=number, libusb=getattr(exc, "backend_error_code", None))
        usb.util.dispose_resources(device)
        if number in (errno.ENODEV, errno.ENOENT):
            raise Problem("The camera disappeared from USB.", RECONNECT, str(exc)) from exc
        check_driver()
        first = ()
        if getattr(exc, "backend_error_code", None) == -99:  # so macOS 27 says no, even to root: it wants to know the app behind the program
            first = ("If macOS asked about files on a removable volume and you clicked Don't Allow: open System Settings, Privacy & Security, "
                     "Files & Folders, and switch on Removable Volumes for Terminal.",) if in_a_terminal() else (
                "macOS lets a program at the camera only when it is started from Terminal. Open Terminal and run {again} there.",)
        raise Problem("Something else on this Mac is holding on to the camera.", (
            *first,
            "Quit programs that use cameras: Photos, Image Capture, Imaging Edge, Lightroom, Dropbox.",
            "Unplug the cable, plug it in again, wait 10 seconds and run {again} again.",
            "If it still happens, unplug the camera and unload Sony's driver. Run:  " + unload()), str(exc)) from exc


def leave(usb, device, auth, log: Log) -> None:
    """End service mode and let go of the camera. Never raises: the result of the run matters more."""
    for name, action in (("stop", lambda: auth and auth.stop()), ("let_go", lambda: usb.util.dispose_resources(device))):
        try:
            action()
            log(name)
        except Exception as exc:  # noqa: BLE001
            log(name, error=repr(exc))


def sign_in(usb, device, log: Log):
    claim(usb, device, log)
    auth = None
    try:
        auth = usb.Auth(usb.Driver(usb.Bulk(device)))
        auth.start()
        auth.authenticate()
    except BaseException as exc:
        log("sign_in", error=repr(exc))
        leave(usb, device, auth, log)
        if isinstance(exc, Exception):
            raise Problem("The camera did not let the Mac into its service mode.", RECONNECT, repr(exc)) from exc
        raise
    log("signed_in", mode=f"054C:{device.idProduct:04X}")
    return auth


@dataclass
class Seen:
    """One look at a file on the camera."""
    data: bytes | None = None
    status: int = 0

    @property
    def missing(self) -> bool:
        return self.data is None and self.status == NO_FILE

    @property
    def there(self) -> bool:
        return self.data is not None or self.status == CANNOT_OPEN  # a socket is there but cannot be opened

    @property
    def text(self) -> str:
        return (self.data or b"").decode("utf-8", "replace").replace("\0", "")


class Link:
    """One stay in the camera's service mode. `allowed` keeps a read-only stay read-only."""

    def __init__(self, usb, log: Log, allowed: frozenset):
        self.usb, self.log, self.allowed, self.lost, self.mounted = usb, log, allowed, False, False
        self.device = find_camera(usb, service_ok=True)
        if self.device.idProduct == MASS_STORAGE:
            put_disks_away()
            leave(usb, self.device, sign_in(usb, self.device, log), log)
            for _ in range(60):
                sleep(0.5)
                if any(device.idProduct == SERVICE for device in sony_devices(usb)):
                    break
            sleep(2)  # it may leave USB once more while it settles, so look it up afresh
            self.device = find_camera(usb, service_ok=True)
            if self.device.idProduct != SERVICE:
                raise Problem("The camera did not switch to its service mode.", RECONNECT)
        self.auth = sign_in(usb, self.device, log)
        self.senser = usb.Senser(self.auth.driver)
        try:
            self.command(MOUNT, b"\x00\x00")
            self.mounted = True
        except (CameraStatus, LinkLost) as exc:
            self.close()
            raise Problem("The camera did not open its service folder.", RECONNECT, str(exc)) from exc

    def command(self, code: int, body: bytes, note: bool = True) -> bytes:
        if code not in self.allowed:
            raise ValueError(f"command {code:#06x} is not allowed here")
        if self.lost:
            raise LinkLost("the connection is already lost")
        self.lost = True  # until the answer is in: an exchange that was cut off cannot be continued
        try:
            result, answer = self.senser.sendSenserPacket(0x40, struct.pack("<HH", CATEGORY, code) + body)
            if result or len(answer) < 4:
                raise ValueError(f"envelope {result}, {len(answer)} bytes")
        except Exception as exc:
            self.log("usb_error", command=f"{code:#06x}", error=repr(exc))
            raise LinkLost(repr(exc)) from exc
        self.lost = False
        status = struct.unpack_from("<I", answer)[0]
        if note or status:
            self.log("command", code=f"{code:#06x}", bytes=len(body), status=f"{status:#010x}")
        if status:
            raise CameraStatus(code, status)
        return bytes(answer[4:])

    def path(self, name: str, note: bool = True) -> None:
        self.command(SET_PATH, b"\x00" + name.encode("ascii") + b"\x00", note)

    def put(self, name: str, data: bytes, note: bool = True) -> None:
        self.path(name, note)
        self.command(PUT_FILE, SELECT + data, note)

    def delete(self, name: str) -> None:
        self.path(name)
        self.command(DELETE_FILE, b"\x00")

    def look(self, name: str) -> Seen:
        """Read a file. A failed read changes nothing on the camera, so looking for one that is not there is safe."""
        answers = []
        for via in VIAS:
            for _ in range(3):
                try:
                    self.path(via + name)
                    return Seen(self.command(GET_FILE, SELECT))
                except CameraStatus as exc:
                    status = exc.status
                if status != CHANGED:  # else the camera was just writing the file; read it again
                    break
                sleep(0.3)
            answers.append(status)
        return Seen(None, next((status for status in (CANNOT_OPEN, NO_FILE) if status in answers), answers[0]))

    def close(self) -> None:
        if self.mounted and not self.lost:
            try:
                self.command(MOUNT, b"\x00\x01")
            except (CameraStatus, LinkLost):
                pass  # logged by command()
        self.mounted = False
        leave(self.usb, self.device, self.auth, self.log)


def settle(usb) -> bool:
    """The camera comes back as a disk; put it away so that the cable can simply be pulled. False: eject by hand."""
    if not camera_back(usb, 15, (MASS_STORAGE,)):
        return True
    for _ in range(8):
        if camera_disks():
            sleep(3)  # the Mac lists them a moment before it opens them
            break
        sleep(1)
    try:
        put_disks_away()
        return True
    except Problem:
        return False


# ---------------------------------------------------------------- the receipt

def judge(receipt: str) -> Verdict:
    """What a receipt proves. INSTALLED needs all the proof; a receipt that just stops is UNKNOWN."""
    lines = [line.strip() for line in receipt.splitlines() if line.strip()]
    if not any(line.startswith("A7M3_RAM_LAUNCH_START") for line in lines):
        return Verdict("UNKNOWN", "The camera's receipt could not be read.", LOOK, lines[0][:200] if lines else "(empty)")
    before, after = ([line.split(maxsplit=1)[1:] for line in lines if line.startswith(f"A7M3_RAM_{when} ")]
                     for when in ("PRE", "POST"))
    proof = ({"A7M3_RAM_INSTALLED", "A7M3_RAM_PERSISTENT_UNCHANGED"} <= set(lines) and before == after
             and any(re.match(r"MLV2_RESULT=0\b", line) for line in lines))
    for pattern, why, steps in FAILURES:
        for line in lines:
            # With all the proof there, only the loader's own words count, not a passing message of the shell.
            if re.search(pattern, line) and (not proof or line.startswith(("A7M3_RAM_", "MLV2_RESULT="))):
                return Verdict("NOT INSTALLED", why, steps, line)
    if proof:
        return Verdict("INSTALLED", "The camera's own receipt confirms it, and none of its settings files changed.", START_MODS)
    return Verdict("UNKNOWN", "The camera has not finished installing the mods.", LOOK, lines[-1])


# ---------------------------------------------------------------- load

NOTHING, LIBRARY, FILES, ALL = range(4)  # how much has been sent


class Load:
    """One load, from the first look at the camera to the verdict."""

    def __init__(self, usb, pack: Pack, log: Log):
        self.usb, self.pack, self.log = usb, pack, log
        self.sent, self.all_sent_at, self.library_left = NOTHING, 0.0, False
        self.receipt, self.kit = "", ""  # the receipt, and the checksum in the launcher that writes it

    def run(self) -> Verdict:
        try:
            say("Connecting to the camera ...")
            link = Link(self.usb, self.log, LOADING)
        except Problem as exc:
            return Verdict("NOT INSTALLED", exc.why + " Nothing was sent.", exc.steps, exc.detail)
        except KeyboardInterrupt:
            return self.stopped()
        verdict = None
        try:
            verdict = self.session(link)
        except CameraStatus as exc:
            verdict = self.refused(exc.status)
        except LinkLost as exc:
            verdict = self.cut_off(str(exc))
        except KeyboardInterrupt:
            verdict = self.stopped()
        finally:
            self.finish(link)
        try:
            return verdict or self.second_look()
        except KeyboardInterrupt:
            return self.stopped()

    def session(self, link: Link) -> Verdict | None:
        """The whole load in one connection. None: everything was sent, but the receipt has to be read again later."""
        in_the_way = self.already_there(link)
        if in_the_way:
            return in_the_way

        say("Starting the loader on the camera ...")
        self.sent, self.library_left = LIBRARY, True
        link.put(LIBJIT, self.pack.libjit)
        self.remove_library(link)
        verdict = self.launcher_waits(link)
        if verdict:
            return verdict

        self.sent = FILES
        chunks = [self.pack.tar[at:at + CHUNK] for at in range(0, len(self.pack.tar), CHUNK)]
        for n, chunk in enumerate(chunks):
            link.put(f"{VIAS[1]}{STAGE}/p{n:03d}", chunk, note=False)
            progress(f"Sending the mods: {n + 1} of {len(chunks)}", n + 1 == len(chunks), round((n + 1) / len(chunks), 3))
        self.log("files_sent", chunks=len(chunks), bytes=len(self.pack.tar))
        self.sent, self.all_sent_at = ALL, now()
        try:
            link.put(f"{VIAS[1]}{STAGE}/usb_ready", b"ok\n")
        except CameraStatus:
            pass  # logged; the launcher may have seen it all the same, so the receipt decides
        finally:
            self.all_sent_at = now()

        self.wait(self.all_sent_at + QUIET, "The camera is installing them")
        say("Reading the camera's receipt ...")
        while True:
            verdict = self.read(link)
            if verdict.state != "UNKNOWN":
                return verdict
            if now() > self.all_sent_at + RECEIPT_LIMIT:
                return None
            progress(f"Not finished yet after {now() - self.all_sent_at:.0f} s, asking again")
            sleep(4)

    def already_there(self, link: Link) -> Verdict | None:
        """A pack only goes into clean memory. An old receipt must never pass for the proof of a new load."""
        receipt, kit = link.look(RECEIPT), link.look(KIT)
        if receipt.data is None and kit.data is None:
            if receipt.missing and any(link.look(name).there for name in BLUETOOTH):
                return Verdict("NOT INSTALLED", "The camera's Bluetooth is on, or was on since the battery was last out. It "
                               "occupies the memory the mod loader needs. Nothing was sent.", (BLUETOOTH_OFF,) + RESET)
            if link.look(STAGE + "/usb_ready").data is not None:
                return Verdict("NOT INSTALLED", "An earlier load never started on the camera, and its files are in the way. "
                               "Nothing was sent.", (BLUETOOTH_OFF,) + RESET)
            return None
        self.receipt = receipt.text
        (sha, pack), old = pack_in_camera(kit.data), judge(receipt.text)
        name = pack.name if pack else "a pack that is not on this Mac"
        self.log("found_in_camera", pack=name, sha256=sha, state=old.state)
        if old.state != "INSTALLED":
            return Verdict("NOT INSTALLED", "An earlier load did not finish, and what is left of it blocks a new one. "
                           "Nothing was sent.", RESET, old.detail if receipt.text else "")
        if sha == self.pack.sha:
            return Verdict("INSTALLED", "This pack was already in the camera from an earlier load, so nothing was sent.",
                           START_MODS)
        return Verdict("NOT INSTALLED", f"The camera still has {name} in its memory. Another pack only goes in after "
                       "that is cleared. Nothing was sent.", RESET)

    def remove_library(self, link: Link) -> None:
        try:
            link.delete(LIBJIT)
            self.library_left = False
        except CameraStatus:
            self.library_left = not link.look(LIBJIT).missing  # finish() tries again

    def launcher_waits(self, link: Link) -> Verdict | None:
        """Wait until the launcher on the camera has made its folder and asks for the files. A file sent before that
        would create the folder itself; the launcher then gives up silently and the load only looks like a success."""
        begin, started = now(), 0.0
        while True:
            sleep(0.5)
            seen = link.look(RECEIPT)
            if "A7M3_RAM_LAUNCH_START" in seen.text:
                started = started or now()
                verdict = self.other_pack(link) or judge(seen.text)
                if verdict.state == "NOT INSTALLED":
                    self.receipt = seen.text
                    return verdict
                if "A7M3_RAM_USB_WAIT" in seen.text or now() - started > ASK_LIMIT:
                    self.log("launcher_waits", seconds=round(now() - begin, 1))
                    return None
            elif now() - begin > START_LIMIT:
                if not seen.missing:  # receipts cannot be read on this camera: go on as before, the end will be UNKNOWN
                    self.log("receipt_unreadable", status=f"{seen.status:#010x}")
                    return None
                began = link.look(KIT).data is not None
                self.log("no_launcher", kit_written=began)
                return Verdict("NOT INSTALLED", "The mod loader " + ("stopped right after it started" if began else
                               "did not start") + " on the camera, so the mods were not sent.",
                               (BLUETOOTH_OFF,) + RESET + (SAME_AGAIN,))

    def read(self, link: Link) -> Verdict:
        seen = link.look(RECEIPT)
        if seen.missing:
            return Verdict("NOT INSTALLED", "The camera's memory was cleared during the load. It probably restarted.", RESET)
        if seen.data is None:
            return Verdict("UNKNOWN", "The mods were sent, but the camera did not let the Mac read its receipt.", LOOK,
                           f"status {seen.status:#010x}")
        self.receipt = seen.text
        verdict = judge(seen.text)
        return verdict if verdict.state != "INSTALLED" else self.other_pack(link) or verdict

    def other_pack(self, link: Link) -> Verdict | None:
        """A receipt only proves something about the pack whose launcher wrote it."""
        if not self.kit:
            self.kit, _ = pack_in_camera(link.look(KIT).data)
        if self.kit in ("", self.pack.sha):
            return None
        return Verdict("NOT INSTALLED", "The receipt in the camera belongs to another pack.", RESET)

    def refused(self, status: int) -> Verdict:
        """The camera turned one of the files down."""
        detail = f"status {status:#010x}"
        if status in (FULL, NO_BUFFER):
            return Verdict("NOT INSTALLED", "The camera did not have enough free memory.", MEMORY, detail)
        if status == SCRIPT_BUSY:
            return Verdict("NOT INSTALLED", "The camera says one of its own service scripts is running or was cut off.",
                           RESET + (SAME_AGAIN,), detail)
        if status == NOT_STARTED:
            return Verdict("NOT INSTALLED", "The camera could not start the loader.", VERSION, detail)
        if status == AREA_FULL:
            return Verdict("NOT INSTALLED", "The camera's service folder is full.", ASK, detail)
        return Verdict("NOT INSTALLED", "The camera turned one of the files down.", RESET, detail)

    def cut_off(self, detail: str) -> Verdict | None:
        """USB failed."""
        if self.sent == NOTHING:
            return Verdict("NOT INSTALLED", "The USB connection broke before anything was sent.", RECONNECT, detail)
        if self.sent == ALL:
            return None  # the camera may well be installing them; the receipt decides
        return Verdict("NOT INSTALLED", "The USB connection broke before all the mods were on the camera.", ANOTHER_CABLE,
                       detail)

    def stopped(self) -> Verdict:
        """Ctrl-C."""
        self.log("stopped_by_user", sent=self.sent)
        if self.sent == NOTHING:
            return Verdict("NOT INSTALLED", "You stopped it before anything was sent.", RECONNECT)
        if self.sent == ALL:
            return Verdict("UNKNOWN", "You stopped it before the camera's receipt was read.", LOOK)
        return Verdict("NOT INSTALLED", "You stopped it before all the mods were on the camera.", RESET)

    def wait(self, until: float, text: str) -> None:
        if until <= now():
            return
        while (left := until - now()) > 0:
            progress(f"{text}: {left:.0f} s")
            sleep(min(1, left))
        progress(text + ".", True)

    def finish(self, link: Link) -> None:
        """Leave the camera tidy: no early exit while it installs, and no library in its service folder."""
        ctrl_c = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            if self.sent == ALL:
                self.wait(self.all_sent_at + STAY, "Giving the camera time to finish")
            for last in (False, True):
                cut_off = link.lost
                if self.library_left and not cut_off:
                    try:
                        self.remove_library(link)
                    except LinkLost:
                        pass
                link.close()
                if last or not (self.library_left and cut_off):
                    break
                say("Connecting once more to remove a temporary file from the camera ...")
                if not camera_back(self.usb, 30):
                    break
                sleep(5)
                link = Link(self.usb, self.log, READ_ONLY | {DELETE_FILE})
        except Problem as exc:
            self.log("library_left", error=exc.detail or exc.why)
        finally:
            signal.signal(signal.SIGINT, ctrl_c)

    def second_look(self) -> Verdict:
        """Everything was sent, but the first connection broke or the camera was slow. Read the receipt in a new,
        read-only connection once the install must be over."""
        lost = "The mods were sent, but the camera did not come back on USB, so its receipt could not be read."
        verdict = Verdict("UNKNOWN", lost, LOOK)
        say("Connecting again to read the camera's receipt ...")
        for _ in range(2):
            if not camera_back(self.usb, 45):
                return verdict
            self.wait(max(self.all_sent_at + SECOND_LOOK, now() + 10), "Giving the camera time to finish")
            try:
                link = Link(self.usb, self.log, READ_ONLY)
            except Problem as exc:
                verdict = Verdict("UNKNOWN", "The mods were sent, but reading the receipt did not work. " + exc.why, LOOK,
                                  exc.detail)
                continue
            try:
                verdict = self.read(link)
            except LinkLost as exc:
                verdict = Verdict("UNKNOWN", "The mods were sent, but the USB connection broke before the receipt could be "
                                  "read.", LOOK, str(exc))
            finally:
                link.close()
            if verdict.state != "UNKNOWN":
                break
        return verdict


# ---------------------------------------------------------------- the three commands

def save(kind: str, files: dict[str, bytes], report_name: str, report: dict) -> str:
    """Write everything into a new dated folder under camera_logs/, which git ignores. Says where, in a sentence."""
    folder = ROOT / "camera_logs" / f"{kind}_{datetime.datetime.now():%Y%m%d_%H%M%S}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in {**files, report_name: (json.dumps(report, indent=2) + "\n").encode()}.items():
            (folder / name).write_bytes(data)
        if os.geteuid() == 0 and os.environ.get("SUDO_UID") and os.environ.get("SUDO_GID"):
            for path in (folder.parent, folder, *folder.iterdir()):  # to the person who typed the password
                os.chown(path, int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"]), follow_symlinks=False)
        return f"Saved in {folder.relative_to(ROOT)}/"
    except OSError as exc:
        return f"The files could not be saved in {folder.relative_to(ROOT)}/: {exc.strerror}"


def check(packs: list[Path], again: str, service_ok: bool) -> int:
    problems = []

    def test(what) -> None:
        try:
            say("  ok  " + what())
        except Problem as exc:
            problems.append(exc)
            say(f"  NO  {exc.why}" + (f" ({exc.detail})" if exc.detail else ""))

    def intact(folder: Path) -> str:
        try:
            pack = read_pack(folder)
        except PackError as exc:
            raise Problem(f"The pack {folder.name} is not intact. {exc}", (
                "Do not load it. Get the folder again from where it came, then run {again} again.",)) from exc
        return f"Pack {pack.name}: {len(pack.mods)} mods, files intact."

    def camera() -> str:
        found = find_camera(usb_stack(), service_ok)
        return f"Camera: connected in {'Mass Storage' if found.idProduct == MASS_STORAGE else 'service'} mode."

    for folder in packs:
        test(lambda: intact(folder.resolve()))
    test(check_driver)
    test(camera)
    if result("NOT READY" if problems else "READY", " ".join(p.why for p in problems) or "Nothing was sent to the camera.",
              dict.fromkeys(step for p in problems for step in p.steps), again, "; ".join(p.detail for p in problems if p.detail)):
        return 1 if problems else 0
    for problem in problems:
        say(f"\nNOT READY: {problem.why}")
        say(numbered(problem.steps, again))
    if not problems:
        say("READY. Nothing was sent to the camera.")
    return 1 if problems else 0


def load(folder: Path, again: str) -> int:
    try:
        pack = read_pack(folder)
    except PackError as exc:
        if not result("NOT INSTALLED", f"The pack {folder.name} is not intact. {exc} Nothing was sent."):
            say(f"NOT INSTALLED: the pack {folder.name} is not intact. {exc} Nothing was sent.")
        return 1
    try:
        need_root()
        check_driver()
        usb = usb_stack()
        find_camera(usb, service_ok=False)
    except Problem as exc:
        if not result("NOT INSTALLED", exc.why + " Nothing was sent.", exc.steps, again, exc.detail):
            say(f"NOT INSTALLED: {exc.why} Nothing was sent.")
            say(numbered(exc.steps, again))
        return 1
    say(f"Pack: {pack.name}, {len(pack.mods)} mods: {', '.join(pack.mods.values())}.")
    if not as_json:
        say("Before you type YES: battery at least half full, nothing recording. Safest is without memory cards; put them back afterwards.")
    try:
        answer = input("" if as_json else f"Type YES to load it into the camera's memory ({MODEL}, version {FIRMWARE}): ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip() != "YES":
        if not result("STOPPED", "Nothing was sent."):
            say("Stopped. Nothing was sent.")
        return 2

    say("Keep the cable in until this is done. It can take a minute.")
    log = Log()
    work = Load(usb, pack, log)
    verdict = work.run()
    say("Closing the connection ...")
    try:
        ejected = settle(usb)
    except KeyboardInterrupt:
        ejected = False

    steps, notes = list(verdict.steps), []
    if not ejected and steps and steps[0].startswith("Unplug the cable"):
        steps.insert(0, "Eject the camera's disks in Finder first.")
    if verdict.state == "INSTALLED":
        notes.append("The mods stay until the battery comes out. Switching the camera off and on keeps them.")
    if work.library_left:
        notes.append("One temporary file, libJit.so, is still in the camera's service folder. The next load removes it.")
    report = {"pack": pack.name, "version": pack.version, "MLV2.TAR": pack.sha, "libJit.so": sha256(pack.libjit),
              "result": verdict.state, "why": verdict.why, "detail": verdict.detail, "events": log.events}
    kept = ("load", {"receipt.txt": work.receipt.encode()} if work.receipt else {}, "load.json", report)
    if as_json:
        result(verdict.state, verdict.why, steps, again, verdict.detail, [*notes, save(*kept)])
    else:
        say()
        say(f"{verdict.state}: {pack.name}")
        say(verdict.why)
        if verdict.detail:
            say(f"Technical detail: {verdict.detail}")
        say()
        say("What to do now:")
        say(numbered(steps, again))
        for note in notes:
            say(note)
        say(save(*kept))
    return {"INSTALLED": 0, "NOT INSTALLED": 1}.get(verdict.state, 3)


def describe(path: str, data: bytes) -> str:
    """One log in one plain line."""
    if path.endswith(".bin"):
        return f"{len(data)} bytes of measurements"
    lines = [line.strip() for line in data.decode("utf-8", "replace").splitlines() if line.strip()]
    text = f"{len(lines)} line" + ("" if len(lines) == 1 else "s")
    words = Counter(line.split()[0] for line in lines)
    if path.endswith("/mod_loader.log"):
        text += f"; mods switched on: {words['mod_on']}, off: {words['mod_off']}"
    for word, what, meaning in (("install_refused", "it refused to start, ERR", FILM_SIMS_ERR),
                                ("tgl_err", "a mod could not be switched on, tgl_err", SWITCH_ERR)):
        numbers = [int(line.split()[1], 16) for line in lines if re.fullmatch(word + " [0-9a-f]+", line)]
        if numbers:
            text += f"; {what} {numbers[-1]}: {meaning.get(numbers[-1], 'see the log')}"
            del words[word]
    trouble = {word: count for word, count in words.items() if TROUBLE.search(word)}
    if trouble:
        text += "; worth a look: " + ", ".join(f"{word} ({count})" for word, count in list(trouble.items())[:4])
    return text


def logs(again: str) -> int:
    try:
        need_root()
        check_driver()
        usb = usb_stack()
        find_camera(usb, service_ok=True)
    except Problem as exc:
        if not result("NO LOGS", exc.why, exc.steps, again, exc.detail):
            say(f"NO LOGS: {exc.why}")
            say(numbered(exc.steps, again))
        return 1
    log = Log()
    known = {path for pack in local_packs() for path in (*pack.logs, *pack.listed_logs) if path.startswith("/tmp_bt/mods/")}
    wanted = [RECEIPT, KIT, *sorted(known | {"/tmp_bt/mods/mod_loader.log"})]
    seen: dict[str, Seen] = {}
    broken, bluetooth = None, False
    say("Reading the logs. Nothing on the camera is changed ...")
    for attempt in range(2):
        try:
            link = Link(usb, log, READ_ONLY)
        except Problem as exc:
            broken = exc
            break
        try:
            for path in wanted:
                if path not in seen:
                    seen[path] = link.look(path)
                    progress(f"{len(seen)} of {len(wanted)}", len(seen) == len(wanted), round(len(seen) / len(wanted), 3))
            bluetooth = seen[RECEIPT].missing and any(link.look(name).there for name in BLUETOOTH)
            broken = None
        except LinkLost as exc:
            broken = Problem("The USB connection broke before all logs were read.", RECONNECT, str(exc))
        finally:
            link.close()
        if not broken or attempt or not camera_back(usb, 45):
            break
        sleep(10)
    ejected = settle(usb)

    found = {path: one.data for path, one in seen.items() if one.data is not None}
    receipt = seen.get(RECEIPT, Seen(None, CANNOT_OPEN))
    sha, pack = pack_in_camera(found.get(KIT))
    if receipt.missing:
        why = "There is no mod loader in the camera's memory."
        if bluetooth:
            why += " Its Bluetooth is on, or was on since the battery was last out; that keeps the loader from starting."
        verdict = Verdict("NOT INSTALLED", why, (BLUETOOTH_OFF,) + CLEAR + ("Load the pack again.",) if bluetooth else ())
    else:
        verdict = judge(receipt.text)
    lines = [f"{verdict.state}" + (f": {pack.name}, {len(pack.mods)} mods" if pack else ""), verdict.why]
    if verdict.state != "INSTALLED" and verdict.detail:
        lines.append(f"Technical detail: {verdict.detail}")
    head = len(lines)
    mod_logs = {path: data for path, data in found.items() if path.startswith("/tmp_bt/mods/")}
    lines += ["", f"{len(mod_logs)} mod logs:" if mod_logs else "No mod has written a log yet."]
    lines += [f"  {path.rsplit('/', 1)[1]}: {describe(path, data)}" for path, data in sorted(mod_logs.items())]
    if any(re.search(rb"^install_refused ", data, re.M) for data in mod_logs.values()):
        lines.append("  A mod that refused to start works again after the battery-out reset and a new load.")
    if verdict.state == "INSTALLED" and "/tmp_bt/mods/mod_loader.log" not in found:
        lines.append("The mods have not started yet: press MENU on the camera and close the menu again.")
    if pack and mod_logs:
        heard = {mod for path, mod in pack.logs.items() if path in found}
        silent = [mod for mod in dict.fromkeys(pack.logs.values()) if mod not in heard]
        if silent:
            lines.append(f"No log from: {', '.join(silent)}. That is normal for a mod that was never switched on.")
    if broken:
        lines += ["", broken.why + (f" ({broken.detail})" if broken.detail else "")]
    steps = () if verdict.state == "INSTALLED" else verdict.steps
    unplug = (("You can unplug the cable. " if ejected else "Eject the camera's disks in Finder, then unplug the cable. ")
              + "The mods keep running." * (verdict.state == "INSTALLED"))
    files = {path.rsplit("/", 1)[1]: data for path, data in found.items()}
    if "receipt" in files:
        files["receipt.txt"] = files.pop("receipt")
    kept = ("logs", {**files, "summary.txt": ("\n".join(lines) + "\n").encode()}, "fetch.json", {
        "files": {path: f"{len(one.data)} bytes" if one.data is not None else f"{one.status:#010x}"
                  for path, one in seen.items()}, "events": log.events})
    if as_json:
        if RECEIPT not in seen:  # then nothing is known about the mods
            verdict, steps, lines[0] = Verdict("UNKNOWN", ""), (), ""
        result("LOGS" if found else "NO LOGS", " ".join(filter(None, (broken and broken.why, verdict.why))),
               [*(fill(step, "the load") for step in steps), *(broken.steps if broken else ())], again,
               broken.detail if broken else "" if verdict.state == "INSTALLED" else verdict.detail,
               [line.strip() for line in (lines[0], *lines[head:], unplug, save(*kept)) if line])
    else:
        say()
        say("\n".join(lines))
        if steps:
            say()
            say("What to do now:")
            say(numbered(steps, "your ./load-mod.sh command"))
        say()
        say(unplug)
        say(save(*kept))
    return 1 if broken else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("what", choices=("check", "load", "logs"))
    parser.add_argument("pack", nargs="*", type=Path, help="pack folder")
    parser.add_argument("--again", help="the command to name when something has to be repeated (./load-mod.sh)")
    parser.add_argument("--service-ok", action="store_true", help="check: a camera in service mode is fine too")
    parser.add_argument("--json", action="store_true", help="one JSON object per line, for the app A7 Mods")
    args = parser.parse_args(argv)
    global as_json
    as_json = args.json
    again = args.again or ({"logs": "Get the logs"}.get(args.what, f"the {args.what}") if as_json else "./load-mod.sh")
    if args.what == "load" and len(args.pack) != 1:
        parser.error("load takes one pack folder")
    try:
        if args.what == "check":
            return check(args.pack, again, args.service_ok)
        return logs(again) if args.what == "logs" else load(args.pack[0].resolve(), again)
    except KeyboardInterrupt:
        if not result("STOPPED", "It was stopped before the end.", ("Unplug the cable, then switch the camera off and on.",)):
            say("\nStopped. Unplug the cable, then switch the camera off and on.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
