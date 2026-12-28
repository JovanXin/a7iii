"""The part of the Mac app A7 Mods that knows the mods: it reads the packs, keeps the owner's setup, makes the pack "My setup" and
hands over the script that loads a pack in Terminal. It never talks to the camera and never needs a password.

  setup.py --mods MODS_FOLDER COMMAND [arguments]        prints one JSON object; README.md beside this file lists the commands

Python 3.9 or newer, standard library only. Looks are worked out by the looks tool (tools/looks), a program of its own.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import datetime
import errno
import fcntl
import hashlib
import importlib.util
import io
import itertools
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
import unicodedata
import zlib

HERE = Path(__file__).resolve().parent
PACKS = (  # id, folder, name, on the app's first page, what it is
    ("master", "master_pack", "Big pack", True, "The 12 mods of the repository and ours, with our own loader."),
    ("my", "my_pack", "My setup", True, "The big pack with your own settings, buttons and looks."),
    ("v2", "final_update_v2", "The author's 12", True, "The author's own pack of 22 December 2026 with the author's loader, unchanged."),
    ("master-old", "master_pack/old_loader", "Big pack, author's loader", False,
     "The 12 mods and four of ours with the author's loader, for a camera that refuses the big pack twice."),
    ("usual", "final_update", "The pack of 20 December", False, "The author's earlier pack."),
)
MARK = "my setup"  # in the version of a pack: only folders with it are ever replaced
BUTTONS = ("C1", "C2", "C3", "Trash")
STATES = ("works", "partly", "broken")
LOOKS, FAVOURITES, ROWS = 56, 12, 6  # places for looks, favourites at most, mods on one page of the camera's MODS tab
AGAIN = "Get the mods folder again from where it came."


class Stop(Exception):
    """A reason to stop: one plain sentence, and what to do about it."""

    def __init__(self, error: str, *steps: str):
        super().__init__(error)
        self.steps = list(steps)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fnv(data: bytes) -> int:
    h = 0x811C9DC5
    for byte in data:
        h = (h ^ byte) * 0x01000193 & 0xFFFFFFFF
    return h


# ---------------------------------------------------------------- a mod and a pack

SMOD, RLC1, SMNU, BKF1, ZPLOOK = b"SMOD", b"RLC1", b"SMNU", b"BKF1", b"ZPLOOK01"
RELOCATED, STARTS_ON, ACTION, MENU = 4, 8, 16, 32  # flags in a mod's header, at byte 8
FLAGS, CODE_SUM = 8, 48


def need(ok) -> None:
    if not ok:
        raise ValueError


def text(raw: bytes) -> str:
    return raw.split(b"\0")[0].decode("ascii", "replace").strip()


class Option:
    """A line on a mod's page on the camera. `at`: where the choice it starts with stands in the file."""

    def __init__(self, number: int, label: str, choices: list, default: int, at: int):
        self.id, self.label, self.choices, self.default, self.at = number, label, choices, default, at


class Mod:
    """A .mod file as the loader reads it (dev/src/loader_big): header of 68 bytes, hooks, code, table of addresses, table of options."""

    def __init__(self, file: str, data: bytes):
        self.file, self.id, self.data = file, file[:-len(".mod")], data
        self.menu, self.options, self.favourites = None, [], None
        try:
            self.read()
        except (struct.error, IndexError, ValueError) as exc:
            raise Stop(f"{file} is not a mod that A7 Mods can read.", AGAIN) from exc

    def read(self) -> None:
        data = self.data
        magic, version, self.flags, name, size, self.sum, _, _, _, hooks = struct.unpack_from("<4s2I32s6I", data)
        need((magic, version) == (SMOD, 2))
        self.name = text(name)
        self.code = slice(68 + 40 * hooks, 68 + 40 * hooks + size)
        at = self.code.stop
        if self.flags & RELOCATED:
            magic, libraries, words = struct.unpack_from("<4s2H", data, at)
            need(magic == RLC1)
            at += 8 + 32 * libraries + 4 * words + 4
        need(at <= len(data))
        if self.flags & MENU:
            magic, count, _, kind, _ = struct.unpack_from("<4s2BHI", data, at)
            self.menu = slice(at, at + 12 + 136 * count)  # its checksum follows
            need(magic == SMNU and struct.unpack_from("<I", data, self.menu.stop)[0] == fnv(data[self.menu]))
            self.read_options([at + 12 + 136 * n for n in range(count)], bool(kind & 1))
        if data.count(BKF1, self.code.start, self.code.stop) == 1:
            at = data.index(BKF1, self.code.start)
            if data[at + 5] == 1 and data[at + 4] <= FAVOURITES and at + 28 <= self.code.stop:
                self.favourites = at + 4  # how many there are; the places start 4 bytes on

    def read_options(self, items: list, long_list: bool) -> None:
        rows = []
        for number, at in enumerate(items):
            many, default, tag = self.data[at:at + 3]
            need(many <= 6)
            choices = [text(self.data[p:p + 18]) for p in range(at + 28, at + 28 + 18 * many, 18)]
            rows.append((tag, Option(number, text(self.data[at + 4:at + 28]), choices, default, at + 1)))
        self.options = [option for tag, option in rows if tag or not long_list]
        if long_list:  # one list in pieces of six; its number counts through all of them, and normal lines may follow
            pieces = [option for tag, option in rows if not tag]
            first = pieces[0]
            first.label, first.choices = first.label or "Does", [choice for piece in pieces for choice in piece.choices]
            self.options.insert(0, first)
        need(all(2 <= len(o.choices) and o.default < len(o.choices) for o in self.options))

    @property
    def starts_on(self) -> bool:
        return bool(self.flags & STARTS_ON)

    def look_places(self) -> list:
        """The favourites that are in the file."""
        at = self.favourites
        return list(self.data[at + 4:at + 4 + self.data[at]]) if at else []

    def changed(self, on: bool | None = None, choices: dict | None = None, favourites: list | None = None) -> bytes:
        """The same file with other starting values, and with the checksums over them made right again."""
        data = bytearray(self.data)
        if on is not None:
            data[FLAGS] = data[FLAGS] & ~STARTS_ON | STARTS_ON * on
        for option in self.options:
            data[option.at] = (choices or {}).get(option.id, option.default)
        if self.menu:
            struct.pack_into("<I", data, self.menu.stop, fnv(data[self.menu]))
        if favourites is not None and favourites != self.look_places():
            data[self.favourites] = len(favourites)
            data[self.favourites + 4:self.favourites + 4 + FAVOURITES] = bytes(favourites).ljust(FAVOURITES, b"\0")
            struct.pack_into("<I", data, CODE_SUM, fnv(data[self.code]))
        return bytes(data)

    def may_change(self) -> set:
        """Every byte that changed() may touch."""
        at = {FLAGS} | {option.at for option in self.options}
        if self.menu:
            at |= set(range(self.menu.stop, self.menu.stop + 4))
        if self.favourites:
            at |= {self.favourites, *range(self.favourites + 4, self.favourites + 4 + FAVOURITES), *range(CODE_SUM, CODE_SUM + 4)}
        return at

    @property
    def program(self) -> str:
        """The start of a checksum that stays the same whatever the mod starts with: it says whether the program itself is a tested one."""
        return sha(self.changed(False, {option.id: 0 for option in self.options}, [] if self.favourites else None))[:16]


class Pack:
    """A pack folder, read once. Whether the loader would take it is a question for the loader: see Folder.refused()."""

    def __init__(self, folder: Path):
        self.folder = folder
        try:
            self.tar, self.lib = (folder / "MLV2.TAR").read_bytes(), (folder / "libJit.so").read_bytes()
            self.manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
            self.version, self.sha = str(self.manifest["version"]), sha(self.tar)
            with tarfile.open(fileobj=io.BytesIO(self.tar), mode="r:") as archive:
                found = [(m.name, m.offset_data, m.size) for m in archive.getmembers() if m.name.endswith(".mod")]
        except (OSError, ValueError, KeyError, TypeError, tarfile.TarError) as exc:
            raise Stop(f"The pack in {folder} cannot be read.", AGAIN) from exc
        self.at = {name[:-4]: at for name, at, _ in found}
        mods = [Mod(name, self.tar[at:at + size]) for name, at, size in found]
        # The camera sorts its MODS pages by name, byte by byte (dev/src/loader_big/core.c: "Sort by display name").
        self.mods = {mod.id: mod for mod in sorted(mods, key=lambda mod: mod.name.encode("ascii", "replace"))}

    def looks(self) -> list:
        """The names of the 56 looks in Film Sims 3D."""
        at, size = look_table(self.mods.get("FilmSims3D"))
        return [text(self.mods["FilmSims3D"].data[p + 32:p + 96]) for p in range(at, at + LOOKS * size, size)]


def look_table(mod: Mod | None) -> tuple:
    """(where the first look starts in the file, the length of one)"""
    if mod and mod.data.count(ZPLOOK) == 1:
        at = mod.data.index(ZPLOOK) + 8
        version, count, size, _ = struct.unpack_from("<4I", mod.data, at)
        if (version, count) == (1, LOOKS) and at + 16 + count * size + 4 <= len(mod.data):
            return at + 16, size
    raise Stop("This pack has no Film Sims 3D that A7 Mods knows, so there are no looks to show.")


def with_looks(pack: Pack, own: dict) -> bytes:
    """The MLV2.TAR of this pack with the owner's looks in their places: what the looks tool must have made of it."""
    mod, (at, size) = pack.mods.get("FilmSims3D"), look_table(pack.mods.get("FilmSims3D"))
    data, tar, end = bytearray(mod.data), bytearray(pack.tar), at + LOOKS * size
    for place, look in own.items():
        entry = base64.b64decode(look["look"])
        data[at + (place - 1) * size:at + (place - 1) * size + len(entry)] = entry
    struct.pack_into("<I", data, end, zlib.crc32(data[at - 24:end]))
    struct.pack_into("<I", data, CODE_SUM, fnv(data[mod.code]))
    tar[pack.at[mod.id]:pack.at[mod.id] + len(mod.data)] = data
    return bytes(tar)


def relinked(pack: Pack, tar_sha: str) -> bytes:
    """The pack's libJit.so for another MLV2.TAR: it holds the checksum of the one it starts."""
    return pack.lib.replace(pack.sha.encode(), tar_sha.encode())


# ---------------------------------------------------------------- the mods folder

def plain(exc: OSError) -> Stop:
    """What a failed file means for somebody who is no programmer."""
    where = exc.filename or "the mods folder"
    if exc.errno == errno.ENOENT:
        return Stop(f"There is no {where}.", "Look in Finder whether it was moved or renamed.")
    if exc.errno in (errno.ENOSPC, errno.EDQUOT):
        return Stop("The Mac's disk is full, so nothing was changed.", "Make some room (1 GB is plenty), then try again.")
    if exc.errno == errno.EROFS:
        return Stop(f"{where} is on a disk that can only be read, so nothing was changed.", "Copy the mods folder to the Mac's own disk.")
    if exc.errno in (errno.EACCES, errno.EPERM):
        return Stop(f"The Mac does not allow A7 Mods to use {where}, so nothing was changed.",
                    "In Finder click the mods folder, choose File → Get Info, and set your name to Read & Write under Sharing & Permissions.")
    return Stop(f"The Mac could not use {where}: {exc.strerror or exc}.", "Try again. If it happens again, restart the Mac.")


def write(path: Path, data: bytes) -> None:
    """All or nothing: the old file stays until the new one is complete."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, new = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with open(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(new, 0o644)
        os.replace(new, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(new)
        raise


def iso(seconds: float) -> str:
    return datetime.datetime.fromtimestamp(seconds).astimezone().isoformat(timespec="seconds")


class Folder:
    """The mods folder with everything this file knows about it."""

    def __init__(self, path: str):
        self.path = Path(os.path.abspath(os.path.expanduser(path or "/")))      # no name at all is no folder, not the one this happens to run in
        if not (self.path / "experimental").is_dir() or not (self.path / "tools").is_dir():
            raise Stop(f"{self.path} is not the mods folder.", "Choose the folder a7iii-mods.")
        self.my, self.experimental = self.path / "my", self.path / "experimental"
        self.tool, self.python = self.path / "tools/looks", self.path / ".venv/bin/python"
        data = json.loads((HERE / "mods.json").read_text("utf-8"))
        self.groups, self.info = data["groups"], {entry["id"]: entry for entry in data["mods"]}
        self.read, self.code = {}, None

    # ------------------------------------------------------------ packs

    def folder(self, pack: str) -> Path:
        for name, folder, *_ in PACKS:
            if name == pack:
                return self.experimental / folder
        raise Stop(f"There is no pack called {pack}.")

    def pack(self, pack: str) -> Pack:
        folder = self.folder(pack)
        if not folder.is_dir():
            name = next(name for one, _, name, *_ in PACKS if one == pack)
            raise Stop("My setup has not been made yet." if pack == "my" else f"The pack \"{name}\" is not in the mods folder.",
                       "Press Make the pack first." if pack == "my" else AGAIN)
        return self.pack_in(folder)

    def pack_in(self, folder: Path) -> Pack:
        if folder not in self.read:
            self.read[folder] = Pack(folder)
        return self.read[folder]

    def loader(self):
        """The loader's own code (tools/loader/a7m3_loader.py): its rules decide whether a pack is intact."""
        if not self.code:
            path = self.path / "tools/loader/a7m3_loader.py"
            spec = importlib.util.spec_from_file_location("a7m3_loader", path)
            module, sys.dont_write_bytecode = importlib.util.module_from_spec(spec), True
            sys.modules["a7m3_loader"] = module
            try:
                spec.loader.exec_module(module)
                module.read_pack, module.PackError, module.as_json
            except Exception as exc:
                raise Stop(f"The loader in {path} is missing, damaged or too old for this app.", AGAIN) from exc
            self.code = module
        return self.code

    def refused(self, folder: Path) -> str:
        """Why the loader would not take this pack; empty when it is intact."""
        try:
            loader = self.loader()
        except Stop as exc:
            return str(exc)
        try:
            loader.read_pack(folder)
        except loader.PackError as exc:
            return str(exc)
        return ""

    def tested(self, mod: Mod) -> str:
        """"real" and "real-elsewhere" only for a program that ran on a camera exactly as it is; how it starts does not matter."""
        return self.info.get(mod.id, {}).get("ran", {}).get(mod.program, "simulated")

    def about(self, pack: str) -> dict:
        """PACK"""
        _, folder, name, main, what = next(row for row in PACKS if row[0] == pack)
        path, mods, version, intact = self.experimental / folder, [], "", False
        with contextlib.suppress(Stop):
            one = self.pack_in(path)
            mods, version = list(one.mods.values()), one.version
            intact = not self.refused(path)
        real = sum(self.tested(mod) != "simulated" for mod in mods)
        return {"id": pack, "name": name, "what": what, "folder": str(path), "version": version, "mods": len(mods), "real": real,
                "simulated": len(mods) - real, "intact": intact, "main": main}

    # ------------------------------------------------------------ the owner's files

    @contextlib.contextmanager
    def alone(self):
        """Two windows of the app never write at the same time."""
        self.my.mkdir(parents=True, exist_ok=True)
        with open(self.my / ".lock", "w") as file:
            for attempt in itertools.count():
                try:
                    fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if attempt > 600:
                        raise Stop("Something else is still changing the mods folder.", "Wait until it is done, then try again.") from None
                    time.sleep(0.1)
            yield

    def own_file(self, name: str) -> tuple:
        """(content of a file in my/, why it cannot be used). Neither, when it is not there."""
        path = self.my / name
        try:
            data = json.loads(path.read_text("utf-8"))
            return (data, "") if isinstance(data, dict) else (None, f"{path} does not hold what it should.")
        except FileNotFoundError:
            return None, ""
        except (OSError, ValueError) as exc:
            return None, f"{path} cannot be read ({exc.strerror if isinstance(exc, OSError) else 'it is damaged'})."

    def keep(self, name: str, data: dict) -> list:
        """Writes a file in my/. One that was damaged is put aside first, and that is said."""
        said = []
        if self.own_file(name)[1]:
            aside = self.my / f"{Path(name).stem}_damaged_{datetime.datetime.now():%Y%m%d_%H%M%S}.json"
            os.replace(self.my / name, aside)
            said.append(f"The old {name} was damaged. It is kept as {aside}.")
        write(self.my / name, (json.dumps(data, indent=1, ensure_ascii=False) + "\n").encode())
        return said

    # ------------------------------------------------------------ the setup

    def kind(self, mod: Mod) -> str:
        return self.info.get(mod.id, {}).get("kind") or ("action" if mod.flags & ACTION else "switch")

    def button(self, mod: Mod) -> str:
        """Which button a mod belongs to: C1, C2, C3 or Trash; empty for all the others."""
        return self.info.get(mod.id, {}).get("button", "") if self.kind(mod) == "button" and mod.options else ""

    def may_start(self, mod: Mod) -> bool:
        return self.info.get(mod.id, {}).get("start_ok", False)

    def in_order(self, mods) -> list:
        """The order of mods.json, which is the order for testing; mods it does not know come last."""
        order = list(self.info)
        return sorted(mods, key=lambda mod: order.index(mod.id) if mod.id in order else len(order))

    def default(self, pack: Pack) -> dict:
        """What the pack does by itself."""
        buttons = {self.button(mod): mod for mod in pack.mods.values()}
        favourites = next((mod.look_places() for mod in pack.mods.values() if mod.favourites), [])
        return {"version": 1, "start": [mod.id for mod in self.in_order(pack.mods.values()) if mod.starts_on and not self.button(mod)],
                "options": {}, "buttons": {name: buttons[name].options[0].default if name in buttons else 0 for name in BUTTONS},
                "favourites": favourites}

    def setup(self, pack: Pack) -> tuple:
        """(the owner's setup, or the pack's own; what is wrong with it)"""
        saved, trouble = self.own_file("setup.json")
        if saved is None:
            return self.default(pack), [trouble + " The app shows the setup of the big pack instead."] if trouble else []
        try:
            return self.clean(saved, pack)
        except Stop as exc:
            return self.default(pack), [f"{self.my / 'setup.json'}: {exc} The app shows the setup of the big pack instead."]

    def clean(self, wanted, pack: Pack) -> tuple:
        """(a setup that fits this pack, what was left out and what does not go together)"""
        if not isinstance(wanted, dict):
            raise Stop("This is not a setup.")
        if wanted.get("version", 1) != 1:
            raise Stop("This setup was saved by a newer version of the app.", "Use the newer app, or start with a new setup.")
        setup, said = self.default(pack), []

        def part(name, kind):
            value = wanted.get(name)
            if value is not None and not isinstance(value, kind):
                raise Stop(f"The part \"{name}\" of this setup cannot be read.")
            return value

        start = part("start", list)
        if start is not None:
            for one in dict.fromkeys(str(one) for one in start):
                mod = pack.mods.get(one)
                if not mod:
                    said.append(f"{one} is not in the big pack, so it was left out.")
                elif self.button(mod):
                    said.append(f"{mod.name} starts when it has a job, so it was left out of the mods that are on after loading.")
                elif not self.may_start(mod) and not mod.starts_on:
                    said.append(f"{mod.name} is one of the mods that you switch on yourself, so it does not start by itself.")
            setup["start"] = [mod.id for mod in self.in_order(pack.mods.values())
                              if not self.button(mod) and (mod.id in start if self.may_start(mod) else mod.starts_on)]

        for one, choices in (part("options", dict) or {}).items():
            mod = pack.mods.get(one)
            if not mod or not isinstance(choices, dict):
                said.append(f"The options of {mod.name if mod else one} do not fit the big pack, so they were left out.")
                continue
            options = {str(option.id): option for option in mod.options if not (self.button(mod) and option is mod.options[0])}
            own = {}
            for number, choice in choices.items():
                option = options.get(number)
                if not option or type(choice) is not int or not 0 <= choice < len(option.choices):
                    said.append(f"One option of {mod.name} does not fit the big pack, so it was left out.")
                elif choice != option.default:
                    own[number] = choice
            if own:
                setup["options"][one] = dict(sorted(own.items()))

        mods = {self.button(mod): mod for mod in pack.mods.values()}
        for name, choice in (part("buttons", dict) or {}).items():
            many = len(mods[name].options[0].choices) if name in BUTTONS and name in mods else 1
            if type(choice) is int and 0 <= choice < many:
                if name in BUTTONS:
                    setup["buttons"][name] = choice
            else:
                said.append(f"The job of the button {name} does not fit the big pack, so it was left out.")

        favourites = part("favourites", list)
        if favourites is not None:
            good = [place for place in dict.fromkeys(place for place in favourites if type(place) is int) if 1 <= place <= LOOKS]
            if len(good) > FAVOURITES:
                said.append(f"Only the first {FAVOURITES} favourites fit.")
            setup["favourites"] = good[:FAVOURITES]
        return setup, said + self.clashes(setup, pack)

    def chosen(self, mod: Mod, setup: dict) -> dict:
        """What each option of a mod starts with in this setup."""
        own = setup["options"].get(mod.id, {})
        choices = {option.id: own.get(str(option.id), option.default) for option in mod.options}
        if self.button(mod):
            choices[mod.options[0].id] = setup["buttons"][self.button(mod)]
        return choices

    def clashes(self, setup: dict, pack: Pack) -> list:
        """What does not go together, one sentence each: a button with two jobs, and mods that must not be on at the same time."""
        jobs, said = {name: [] for name in BUTTONS}, []  # button: [(whose job it is, how to take it away)]
        for mod in pack.mods.values():
            info, chosen = self.info.get(mod.id, {}), self.chosen(mod, setup)
            words = {option.label: option.choices[chosen[option.id]] for option in mod.options}
            if self.button(mod):
                job = words[mod.options[0].label]
                if setup["buttons"][self.button(mod)]:
                    jobs[self.button(mod)].append((f"{mod.name} ({job})", f"set {mod.name} to Off"))
                    if "favourite" in job.lower() and not setup["favourites"]:
                        said.append(f"{mod.name} goes through your favourite looks, but none are chosen: mark some with a star on the page Looks.")
                continue
            for option in mod.options:  # an option that lets you choose a button names them itself
                if len(set(BUTTONS) & set(option.choices)) > 1 and words[option.label] in BUTTONS:
                    jobs[words[option.label]].append((f"{mod.name} ({option.label})", f"choose another {option.label} in {mod.name}"))
            for use in info.get("uses", ()):
                if words.get(use["option"]) == use["choice"]:
                    jobs[use["button"]].append((f"{mod.name} ({use['option']} {use['choice']}, {use['when']})",
                                                f"choose another {use['option']} in {mod.name}"))
        said += [f"{'The trash button' if name == 'Trash' else name} has two jobs, {a} and {b}: {drop_a} or {drop_b}."
                 for name in BUTTONS for (a, drop_a), (b, drop_b) in itertools.combinations(jobs[name], 2)]
        return said + [f"{pack.mods[a].name} and {pack.mods[b].name} do not go together, but both are on right after loading: take one of them out."
                       for a, b in itertools.combinations(setup["start"], 2) if b in self.info.get(a, {}).get("not_with", ())]

    def changes(self, setup: dict, pack: Pack) -> list:
        """What My setup does differently from the big pack."""
        said, usual = [], self.default(pack)
        for words, ids in ("On right after loading", [one for one in setup["start"] if one not in usual["start"]]), (
                "No longer on right after loading", [one for one in usual["start"] if one not in setup["start"]]):
            if ids:
                said.append(f"{words}: {', '.join(pack.mods[one].name for one in ids)}")
        for one in pack.mods.values():
            own = setup["options"].get(one.id, {})
            if own:
                said.append(f"{one.name}: " + ", ".join(f"{o.label} is {o.choices[own[str(o.id)]]}" for o in one.options if str(o.id) in own))
        for mod in pack.mods.values():
            name = self.button(mod)
            if name and setup["buttons"][name] != usual["buttons"][name]:
                said.append(f"{name}: {mod.options[0].choices[setup['buttons'][name]]}")
        looks = self.looks(pack)
        if setup["favourites"] != usual["favourites"] and any(mod.favourites for mod in pack.mods.values()):
            said.append("Favourites: " + (", ".join(looks[place - 1]["name"] for place in setup["favourites"]) or "none"))
        own = [f"{look['name']} ({look['slot']})" for look in looks if look["own"]]
        if own:
            said.append(f"Own looks: {', '.join(own)}")
        return said or ["Nothing yet: it is the same as the big pack"]

    # ------------------------------------------------------------ My setup

    def base(self) -> tuple:
        """(the pack My setup is made from, whether the looks tool has to make it first). With own looks that is the looks pack, but only
        when it is the big pack with exactly these looks in it, byte for byte."""
        master, own, folder = self.pack("master"), self.own_looks(), self.experimental / "looks_pack"
        if not own:
            return master, False
        try:
            pack = self.pack_in(folder)
        except Stop:
            return master, True
        good = pack.tar == with_looks(master, own) and pack.lib == relinked(master, pack.sha) and not self.refused(folder)
        return (pack, False) if good else (master, True)

    def compose(self, base: Pack, setup: dict) -> bytes:
        """The MLV2.TAR of My setup: the one it is made from, with other starting values written over the old ones."""
        tar = bytearray(base.tar)
        for mod in base.mods.values():
            on = None
            if self.may_start(mod):
                on = setup["buttons"][self.button(mod)] != 0 if self.button(mod) else mod.id in setup["start"]
            favourites = setup["favourites"] if self.button(mod) and mod.favourites else None
            at = base.at[mod.id]
            tar[at:at + len(mod.data)] = mod.changed(on, self.chosen(mod, setup), favourites)
        return bytes(tar)

    def prove(self, folder: Path, base: Pack, setup: dict) -> None:
        """Reads the finished pack again from the disk. Any byte that is not a starting value or a checksum over one is a reason to throw it away."""
        def check(ok, what: str) -> None:
            if not ok:
                raise Stop(f"The finished pack did not pass its check ({what}), so it was thrown away. Nothing was changed.",
                           "Try again. If it happens again, load the big pack instead and keep this message.")

        try:
            made = Pack(folder)
        except Stop as exc:
            check(False, str(exc))
        check(len(made.tar) == len(base.tar) and made.at == base.at, "MLV2.TAR")
        places = sorted((at, at + len(base.mods[one].data), one) for one, at in base.at.items())
        for at in (n for n, (a, b) in enumerate(zip(base.tar, made.tar)) if a != b):
            one, start = next(((one, start) for start, end, one in places if start <= at < end), ("", 0))
            check(one and at - start in base.mods[one].may_change(), one or "MLV2.TAR")
            check(at - start != FLAGS or self.may_start(base.mods[one]), one)
        check(made.lib == relinked(base, made.sha), "libJit.so")
        check(MARK in made.version, "manifest.json")
        for mod in made.mods.values():
            old, chosen, button = base.mods[mod.id], self.chosen(base.mods[mod.id], setup), self.button(mod)
            on = old.starts_on if not self.may_start(mod) else bool(setup["buttons"][button]) if button else mod.id in setup["start"]
            check(mod.starts_on == on and mod.flags | STARTS_ON == old.flags | STARTS_ON, mod.id)
            check({option.id: option.default for option in mod.options} == chosen, mod.id)
            check(not (button and mod.favourites) or mod.look_places() == setup["favourites"], mod.id)
            check(fnv(mod.data[mod.code]) == mod.sum, mod.id)
        why = self.refused(folder)
        check(not why, why)

    def build(self) -> tuple:
        """Makes experimental/my_pack. The old one stays until the new one has passed its check."""
        out = self.folder("my")
        if out.exists() and not self.ours(out):
            raise Stop(f"{out} was not made by this app, so it is left alone.", "Move or rename that folder in Finder, then try again.")
        with self.alone():
            for left in self.experimental.glob(".my_pack.*"):  # from a time when the Mac or the app stopped in the middle
                if (left / "old").is_dir() and not out.exists():
                    os.rename(left / "old", out)
                shutil.rmtree(left, ignore_errors=True)
            master = self.pack("master")
            why = self.refused(master.folder)
            if why:
                raise Stop(f"The big pack is not intact, so nothing can be made from it. {why}", AGAIN)
            setup, warnings = self.setup(master)
            base, old = self.base()
            if old:  # it is missing, damaged, or from an older big pack or other looks: the looks tool makes it again
                self.run_looks("--base", str(master.folder))
                self.read.clear()
                base, old = self.base()
                if old:
                    raise Stop("The pack with your own looks could not be made again, so My setup was not made.",
                               "Take the look out that you added last, then try again.")
            tar = self.compose(base, setup)
            changes = self.changes(setup, master)
            new = Path(tempfile.mkdtemp(prefix=".my_pack.", dir=self.experimental))
            try:
                self.write_pack(new, base, tar, changes)
                self.prove(new, base, setup)
                aside = Path(tempfile.mkdtemp(prefix=".my_pack.", dir=self.experimental)) / "old"
                try:
                    if out.exists():
                        os.rename(out, aside)
                    try:
                        os.rename(new, out)
                    except OSError:
                        if aside.exists():
                            os.rename(aside, out)
                        raise
                finally:
                    shutil.rmtree(aside.parent, ignore_errors=True)
            finally:
                shutil.rmtree(new, ignore_errors=True)
            self.read.clear()
        return self.about("my"), changes, warnings

    def ours(self, folder: Path) -> bool:
        try:
            return MARK in json.loads((folder / "manifest.json").read_text("utf-8"))["version"]
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def write_pack(self, new: Path, base: Pack, tar: bytes, changes: list) -> None:
        """The files of a pack around a new MLV2.TAR, as tools/looks/camlooks/pack.py makes them."""
        lib = relinked(base, sha(tar))
        manifest = {**base.manifest, "version": f"{base.version} + {MARK}", "base": f"{base.folder.name} MLV2.TAR {base.sha}"}
        manifest["files"] = files = {name: dict(entry) for name, entry in base.manifest["files"].items()}
        for name, data in (("MLV2.TAR", tar), ("libJit.so", lib)):
            files[name].update(bytes=len(data), sha256=sha(data))
        for one, at in base.at.items():
            files[one + ".mod"]["sha256"] = sha(tar[at:at + len(base.mods[one].data)])
        pins = "PINNED_FILES = {\n" + "".join(f'    "{name}": (\n        {len(data)},\n        "{sha(data)}",\n    ),\n'
                                              for name, data in (("MLV2.TAR", tar), ("libJit.so", lib))) + "}"
        runner = (base.folder / "run_a7m3_ram_test.py").read_text("utf-8")
        runner, count = re.subn(r"PINNED_FILES = \{.*?\n\}", lambda _: pins, runner, count=1, flags=re.S)
        if count != 1:
            raise Stop("The big pack looks different from the ones this app knows.", AGAIN)
        done = {"MLV2.TAR": tar, "libJit.so": lib, "manifest.json": (json.dumps(manifest, indent=2) + "\n").encode(),
                "run_a7m3_ram_test.py": runner.encode(), "BUILD_INFO.txt": "\n".join([
                    "My setup, made by the app A7 Mods out of " + base.folder.name + ". Only starting values of the mods are different:",
                    *(f"  {change}" for change in changes),
                    f"MLV2.TAR  {len(tar)} B  {sha(tar)}", f"libJit.so {len(lib)} B  {sha(lib)}", ""]).encode()}
        done["SHA256SUMS"] = "".join(f"{sha(data)}  {name}\n" for name, data in done.items()).encode()
        for name, data in done.items():
            write(new / name, data)
        os.chmod(new, 0o755)

    # ------------------------------------------------------------ looks

    def own_looks(self) -> dict:
        """{place: what the looks tool knows about it}. Its own list decides, so ./add-look.sh and this app never disagree."""
        path = self.tool / "my_looks/looks.json"
        try:
            looks = {int(place): look for place, look in json.loads(path.read_text("utf-8"))["looks"].items()}
            need(all(1 <= place <= LOOKS and isinstance(look["name"], str) and base64.b64decode(look["look"]) for place, look in looks.items()))
            return looks
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise Stop(f"The list of your own looks cannot be read: {path}.",
                       "Rename that file in Finder and add your looks again. Your .cube files are in the folder my/looks.") from exc

    def looks(self, pack: Pack) -> list:
        """All 56 LOOK"""
        own, copies = self.own_looks(), self.my / "looks"
        looks = []
        for place, name in enumerate(pack.looks(), 1):
            look = own.get(place, {})
            pictures = [copies / f"{place:02d}.png", self.tool / f"my_looks/{place:02d}.png"] if look else []
            cubes = sorted(copies.glob(f"{place:02d} *.cube")) if look else []
            looks.append({"slot": place, "name": look.get("name", name), "own": bool(look), "kind": look.get("kind"),
                          "preview": next((str(path) for path in pictures if path.is_file()), None), "cube": str(cubes[0]) if cubes else None})
        return looks

    def looks_ready(self) -> bool:
        return (os.access(self.tool / ".venv/bin/python", os.X_OK) and (self.tool / "look.py").is_file()
                and all(any((self.tool / ".venv/lib").glob(f"python3*/site-packages/{name}")) for name in ("numpy", "PIL")))

    def run_looks(self, *arguments: str) -> list:
        """Starts the looks tool and gives back what it said, line by line."""
        if not self.looks_ready():
            raise Stop("The looks tool has to be set up once.", "Open Terminal, drag the file add-look.sh from the mods folder into it and press Return.",
                       "It downloads about 25 MB. When it is done, try again here.")
        command = [str(self.tool / ".venv/bin/python"), "-B", str(self.tool / "look.py"), *arguments]
        try:
            done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.path, timeout=280)
        except subprocess.TimeoutExpired as exc:
            raise Stop("The looks tool took longer than 5 minutes and was stopped. Nothing was changed.", "Close other programs, then try again.") from exc
        said, trouble = done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")
        if done.returncode:
            sys.stderr.write(trouble)
            words = re.search(r"Stopped: (.*?)(?:\nNothing was changed\.)?\s*$", trouble, re.S)
            if not words:
                raise Stop("The looks tool stopped with an error of its own. Nothing was changed.", "Try again. If it happens again, try another .cube file.")
            first, *more = [line.strip() for line in for_the_app(words[1]).splitlines() if line.strip()]
            named = any(first.startswith(Path(one).name) for one in arguments if one)  # a file's name stays as it is
            raise Stop(first if named else first[0].upper() + first[1:], *more)
        return [line.strip() for line in for_the_app(said).splitlines() if line.strip()]

    def put_away(self, place: int) -> None:
        """The copies of a look that is not used any more go to my/looks/removed."""
        copies = self.my / "looks"
        for path in [copies / f"{place:02d}.png", *copies.glob(f"{place:02d} *.cube")]:
            if path.is_file():
                (copies / "removed").mkdir(exist_ok=True)
                os.replace(path, copies / "removed" / f"{datetime.datetime.now():%Y%m%d_%H%M%S} {path.name}")

    def add_look(self, file: str, name: str, slot: int | None, kind: str | None) -> dict:
        cube = Path(os.path.abspath(os.path.expanduser(file)))
        if cube.suffix.lower() != ".cube":
            raise Stop(f"{cube.name} is not a .cube file.",
                       "In DaVinci Resolve, on the Color page: right-click the clip's thumbnail, Generate LUT, 33 Point Cube.")
        data = cube.read_bytes()
        # What the looks tool would do with the name, done here first: a name may not look like one of its options or files.
        clean = re.sub(r"\.cube$", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().strip(), flags=re.I)
        clean = re.sub(r"\s+", " ", re.sub(r"^[^A-Za-z0-9]+", "", clean)).strip()[:25].strip()
        if not clean:
            raise Stop("The camera can only show plain letters and digits, and this name has none.", "Give the look another name.")
        if slot is not None and not 1 <= slot <= LOOKS:
            raise Stop(f"There is no place {slot}. The places go from 1 to {LOOKS}.")
        master = self.pack("master")
        with self.alone():
            said = self.run_looks(str(cube), clean, *(["--replace", str(slot)] if slot else []), *([f"--{kind}"] if kind else []),
                                  "--base", str(master.folder))
            found = next((re.search(r": place (\d+) of 56", line) for line in said if ": place " in line), None)
            place, own = int(found[1]) if found else slot, self.own_looks()
            if place not in own:
                raise Stop("The looks tool did not say where it put the look.", "Look at the list of looks: if it is there, all is well.")
            try:
                self.put_away(place)
                write(self.my / f"looks/{place:02d} {cube.stem[:80]}.cube", data)
                picture = self.tool / f"my_looks/{place:02d}.png"
                if picture.is_file():
                    write(self.my / f"looks/{place:02d}.png", picture.read_bytes())
            except OSError as exc:
                said.append(f"The look is in, but the copy of your .cube file could not be kept in my/looks ({exc.strerror}).")
        # What it found out about the look stays; its paths and its commands for the Terminal are of no use in the app.
        end = next((n for n, line in enumerate(said) if re.match(r"Pictures? with your cube|New pack", line)), len(said))
        said = [line for n, line in enumerate(said) if n < end and not line.startswith("Colour error:") or line.startswith(("Looks for ", "The look is in"))]
        look = self.looks(master)[place - 1]
        if look["name"] != " ".join(name.split()):
            said.append(f"The camera shows plain letters only, 25 at most, so the look is called {look['name']}.")
        return {"look": look, "kind": look["kind"], "fit": fit(own[place]), "preview": look["preview"], "said": said}

    def remove_look(self, slot: int) -> dict:
        master = self.pack("master")
        with self.alone():
            if slot not in self.own_looks():
                raise Stop(f"Place {slot} does not hold a look of your own, so there is nothing to take out.")
            self.run_looks("--base", str(master.folder), "--restore", str(slot))
            self.put_away(slot)
        self.read.clear()
        return {"look": self.looks(self.pack("master"))[slot - 1]}


def for_the_app(said: str) -> str:
    """The looks tool speaks to somebody at a keyboard. The same words for somebody who looks at the app."""
    for old, new in ((r"add --slog3 or --rec709 behind the file", "choose yourself what it is for"),
                     (r"add --slog3 behind the file", "choose S-Log3"), (r"add --rec709 behind the file", "choose Normal picture"),
                     (r"add --slog3", "choose S-Log3"), (r"add --rec709", "choose Normal picture"),
                     (r"Choose one yourself with --replace \(--list shows all\)", "Choose a place yourself")):
        said = re.sub(old, new, said)
    return said


def fit(look: dict) -> str:
    """How close the camera comes to the .cube file, in words and in the looks tool's own numbers."""
    words = ("very close", "close, with small differences in some colours", "only roughly the same, some colours are clearly different",
             "not the same look, the camera cannot hold what this file does")
    where = {"photo": "photos", "profile": "photos", "live": "movies"}
    numbers = " and ".join(f"{error[0]:.1f} in {where.get(side, side)}" for side, error in look.get("error", {}).items())
    level = words[min(max(int(look.get("level", 3)), 0), 3)]
    return f"{level}: average colour error {numbers} (1 is the smallest difference you can see side by side)" if numbers else level


# ---------------------------------------------------------------- the commands

def overview(mods: Folder, _) -> dict:
    packs, problems = [], []
    try:
        mods.loader()
    except Stop as exc:
        problems.append(str(exc))
    for pack, _, name, main, _ in PACKS:
        if mods.folder(pack).is_dir():
            packs.append(mods.about(pack))
            if not packs[-1]["intact"] and mods.code:
                problems.append(f"The pack \"{name}\" is not intact. {mods.refused(mods.folder(pack))} Do not load it.")
        elif main and pack != "my":
            problems.append(f"The pack \"{name}\" is not in the mods folder.")
    ready = os.access(mods.python, os.X_OK) and all(
        any((mods.path / ".venv/lib").glob(f"python3*/site-packages/{name}")) for name in ("usb", "Crypto", "libusb_package"))
    if not ready:
        problems.append("The loader's own Python is missing, so nothing can be loaded yet.")
    problems += [trouble for trouble in (mods.own_file(name)[1] for name in ("setup.json", "tests.json")) if trouble]
    exists, stale = mods.folder("my").is_dir(), False
    if exists:
        try:
            base, old = mods.base()
            stale = old or sha(mods.compose(base, mods.setup(mods.pack("master"))[0])) != mods.pack("my").sha
        except Stop as exc:
            stale = True
            problems.append(str(exc))
    made = iso((mods.folder("my") / "manifest.json").stat().st_mtime) if exists and (mods.folder("my") / "manifest.json").is_file() else None
    return {"packs": packs, "my": {"exists": exists, "stale": stale, "made": made}, "python_ok": bool(ready), "looks_ok": mods.looks_ready(),
            "problems": list(dict.fromkeys(problems))}


def mods_command(mods: Folder, args) -> dict:
    wanted = args.pack
    if not wanted:  # My setup, unless the big pack has got other mods since it was made
        wanted = "master"
        with contextlib.suppress(Stop):
            if {one: mod.name for one, mod in mods.pack("my").mods.items()} == {one: mod.name for one, mod in mods.pack("master").mods.items()}:
                wanted = "my"
    pack, order = mods.pack(wanted), list(mods.info)
    usual = mods.pack("master") if wanted == "my" and mods.folder("master").is_dir() else pack  # before My setup changed anything
    groups, listed = list(mods.groups), []
    for number, mod in enumerate(pack.mods.values()):
        info, first = mods.info.get(mod.id, {}), usual.mods.get(mod.id, mod)
        tested = mods.tested(mod)
        listed.append({
            "id": mod.id, "name": mod.name, "group": info.get("group", "other"), "page": number // ROWS + 1, "place": number % ROWS + 1,
            "by": info.get("by", "us"), "tested": tested, "what": info.get("what", "There is no description of this mod yet."),
            "how": info.get("how", []), "needs": info.get("needs", []), "not_with": [one for one in info.get("not_with", []) if one in pack.mods],
            "warning": info.get("original_warning" if tested == "real" and "original_warning" in info else "warning"),
            "kind": mods.kind(mod), "start_ok": mods.may_start(mod), "start": first.starts_on,
            "options": [{"id": o.id, "label": o.label, "choices": o.choices, "default": o.default} for o in first.options],
            "test_order": order.index(mod.id) + 1 if mod.id in order else len(order) + 1})
    if any(mod["group"] == "other" for mod in listed):
        groups.append({"id": "other", "name": "Others"})
    return {"pack": wanted, "groups": groups, "mods": listed}


def setup_command(mods: Folder, _) -> dict:
    pack = mods.pack("master")
    setup, warnings = mods.setup(pack)
    return {"setup": setup, "default": mods.default(pack), "warnings": warnings}


def save_setup(mods: Folder, _) -> dict:
    try:
        wanted = json.loads(sys.stdin.buffer.read(1 << 20).decode("utf-8"))
    except ValueError as exc:
        raise Stop("The setup did not arrive in one piece, so it was not saved.", "Change something and try again.") from exc
    pack = mods.pack("master")
    setup, warnings = mods.clean(wanted, pack)
    # Only what is different from the pack goes into the file. The rest then follows the pack, also a newer one with more mods.
    usual = mods.default(pack)
    own = {part: value for part, value in setup.items() if part == "version" or value != usual[part]}
    with mods.alone():
        return {"setup": setup, "warnings": mods.keep("setup.json", own) + warnings}


def build(mods: Folder, _) -> dict:
    pack, changes, warnings = mods.build()
    return {"pack": pack, "changes": changes, "warnings": warnings}


def looks(mods: Folder, _) -> dict:
    pack = next((mods.pack(pack) for pack in ("master", "v2", "usual") if mods.folder(pack).is_dir()), None)
    if not pack:
        raise Stop("There is no pack in the mods folder.", AGAIN)
    listed = mods.looks(pack)
    return {"looks": listed, "own": sum(look["own"] for look in listed)}


def tests(mods: Folder, _=None) -> dict:
    saved, _ = mods.own_file("tests.json")
    marks = {one: {"state": mark["state"], "note": str(mark.get("note") or ""), "when": str(mark.get("when") or "")}
             for one, mark in ((saved or {}).get("tests") or {}).items() if isinstance(mark, dict) and mark.get("state") in STATES}
    last = None
    for path in sorted((mods.path / "camera_logs").glob("load_*/load.json"), reverse=True):
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            report = json.loads(path.read_text("utf-8"))
            when = datetime.datetime.strptime(path.parent.name, "load_%Y%m%d_%H%M%S").astimezone().isoformat()
            last = {"when": when, "pack": report["pack"], "state": report["result"]}
            for pack, *_ in PACKS:
                with contextlib.suppress(Stop):
                    if mods.folder(pack).is_dir() and mods.pack(pack).sha == report.get("MLV2.TAR"):
                        last["pack"] = pack
                        break
            break
    return {"tests": marks, "camera": {"last_load": last}}


def save_test(mods: Folder, args) -> dict:
    known = args.id in mods.info or any(args.id in mods.pack(pack).mods for pack, *_ in PACKS if mods.folder(pack).is_dir())
    if not known:
        raise Stop(f"There is no mod called {args.id}.")
    if args.state not in (*STATES, "none"):
        raise Stop(f"{args.state} is not one of the marks for a test. They are works, partly, broken and none.")
    with mods.alone():
        marks = tests(mods)["tests"]
        marks.pop(args.id, None)
        if args.state != "none":
            note = " ".join("".join(c if c.isprintable() else " " for c in args.note or "").split())[:500]
            marks[args.id] = {"state": args.state, "note": note, "when": iso(time.time())}
        warnings = mods.keep("tests.json", {"version": 1, "tests": marks})
    return {**tests(mods), "warnings": warnings}


def script(mods: Folder, words: list, out: str, what: str, before: str = "") -> dict:
    """What the app opens in Terminal: sudo asks for the password there and starts the loader. The app cannot start it itself: macOS 27 lets a program at
    the camera's USB connection only when an app that it knows, such as Terminal, is behind it. The loader's report is written by root, so it may only
    go to a folder that nobody else can write to. Beside it: .pid, the number of this script, and .exit, how it ended (130: stopped before the password;
    1 without a word in the report: sudo said no)."""
    path = Path(out)
    parent = path.parent
    if not path.is_absolute() or not path.name or not out.isprintable():
        raise Stop("The place for the loader's report is not a usable path.")
    if not parent.is_dir() or parent.stat().st_uid != os.getuid() or parent.stat().st_mode & 0o022:
        raise Stop(f"The loader's report cannot go to {parent}: that folder has to be there and be yours alone.")
    for one in (path, Path(out + ".pid"), Path(out + ".exit")):
        if one.is_symlink() or one.exists() and not stat.S_ISREG(one.stat().st_mode):
            raise Stop(f"The loader's report cannot go to {one}: something else is there already.")
    if not os.access(mods.python, os.X_OK):
        raise Stop("The loader's own Python is missing, so nothing can be loaded yet.", "Open Terminal and paste this line:",
                   f"cd {shlex.quote(str(mods.path))} && python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt")
    mods.loader()
    loader = " ".join(shlex.quote(word) for word in (".venv/bin/python", "-B", "tools/loader/a7m3_loader.py", *words, "--json"))
    # A closed window must not cut a load in half: the loader does not listen to SIGHUP, and this script lives on to write down how it ended.
    as_root = f"""trap "" HUP; echo; echo "Go back to A7 Mods: it shows each step. Leave this window open until the end."; exec {loader} > "$1" 2>&1"""
    return {"out": out, "script": f"""#!/bin/sh
# Made by the app A7 Mods for one run in Terminal. Whoever removes this file first decides: this script, or the app when it no longer waits.
/bin/rm "$0" 2> /dev/null || exit
out={shlex.quote(out)} stopped= code=2
umask 022
echo $$ > "$out.pid"
trap 'stopped=yes' HUP INT TERM
printf '\\033]0;A7 Mods\\007\\033[H\\033[2J\\033[3J'
printf '%s\\n' {shlex.quote(what)} 'The USB connection needs your Mac password. Nothing shows while you type it.' ''
if cd {shlex.quote(str(mods.path))}; then
  {before}/usr/bin/sudo -p 'Your Mac password: ' /bin/sh -c {shlex.quote(as_root)} A7Mods "$out"
  code=$?
fi
[ -s "$out" ] || [ -z "$stopped" ] || code=130
echo "$code" > "$out.exit"
echo
if [ -s "$out" ]; then echo 'Finished. A7 Mods says how it went.'; else echo 'Nothing was sent to the camera.'; fi
echo 'You can close this window.'
"""}


def load_command(mods: Folder, args) -> dict:
    mods.pack(args.pack)
    pack = mods.about(args.pack)
    if not pack["intact"]:
        raise Stop(f"The pack \"{pack['name']}\" is not intact, so it is not loaded. {mods.refused(mods.folder(args.pack))}",
                   "Press Make the pack again." if args.pack == "my" else AGAIN)
    folder = str(mods.folder(args.pack).relative_to(mods.path))
    return script(mods, ["load", folder], args.out, f"A7 Mods loads \"{pack['name']}\" into the camera.", "echo YES | ")


def logs_command(mods: Folder, args) -> dict:
    return script(mods, ["logs"], args.out, "A7 Mods reads the mods' logs from the camera. It changes nothing on it.")


class Arguments(argparse.ArgumentParser):
    def error(self, message):
        raise Stop(f"This call is not one that setup.py knows: {message}.")


def arguments(argv: list) -> argparse.Namespace:
    parser = Arguments(prog="setup.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--mods", required=True, help="the mods folder")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Arguments)
    packs = [pack for pack, *_ in PACKS]

    def add(name, run, *what):
        one = sub.add_parser(name)
        one.set_defaults(run=run)
        for flags, more in what:
            one.add_argument(*flags, **more)

    add("overview", overview)
    add("mods", mods_command, (["pack"], {"nargs": "?", "choices": packs}))
    add("setup", setup_command)
    add("save-setup", save_setup)
    add("build", build)
    add("looks", looks)
    add("add-look", lambda mods, a: mods.add_look(a.file, a.name, a.slot, a.kind), (["file"], {}), (["name"], {}), (["--slot"], {"type": int}),
        (["--kind"], {"choices": ["rec709", "slog3"]}))
    add("remove-look", lambda mods, a: mods.remove_look(a.slot), (["slot"], {"type": int}))
    add("tests", tests)
    add("save-test", save_test, (["id"], {}), (["state"], {}), (["note"], {"nargs": "?", "default": ""}))
    add("load-command", load_command, (["pack"], {"choices": packs}), (["out"], {}))
    add("logs-command", logs_command, (["out"], {}))
    for name, words in ("add-look", 2), ("save-test", 3):  # a look or a note may begin with a dash: what is no option goes behind "--"
        if name in argv:
            at = argv.index(name) + 1
            argv = [*argv[:at], *argv[at + words:], "--", *argv[at:at + words]]
    return parser.parse_args(argv)


def main(argv: list | None = None) -> int:
    try:
        with contextlib.redirect_stdout(sys.stderr):  # nothing but the answer ever goes to stdout
            args = arguments(sys.argv[1:] if argv is None else argv)
            answer = {"ok": True, **args.run(Folder(args.mods), args)}
    except Stop as exc:
        answer = {"ok": False, "error": str(exc), "steps": exc.steps}
    except OSError as exc:
        traceback.print_exc()
        said = plain(exc)
        answer = {"ok": False, "error": str(said), "steps": said.steps}
    except KeyboardInterrupt:
        answer = {"ok": False, "error": "It was stopped before the end.", "steps": []}
    except Exception as exc:
        traceback.print_exc()
        answer = {"ok": False, "error": f"Something went wrong inside the app's setup tool ({type(exc).__name__}). Nothing was sent to the camera.",
                  "steps": ["Try again. If it happens again, restart the Mac.", AGAIN]}
    print(json.dumps(answer))
    return 0 if answer["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
