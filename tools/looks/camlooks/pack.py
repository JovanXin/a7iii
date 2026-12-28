"""Builds a loadable pack: a copy of one of your packs in which only FilmSims3D.mod (and the checksums over it) differ.

Follows the pack builder of this project (tools/cinema/build_lab_pack.py), cut down to one replaced file of equal length,
so every other byte of the archive stays as it is. The pack it starts from is only read.
"""
import hashlib
import io
import json
import re
import shutil
import tarfile
from pathlib import Path

from .table import KNOWN, NAME
from .talk import Stop

FILES = ("MLV2.TAR", "libJit.so", "manifest.json", "run_a7m3_ram_test.py")
MARK = "own looks"                             # in the version text: only folders with it are ever overwritten


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Base:
    """A pack folder, read and checked against its own checksums."""

    def __init__(self, folder):
        self.folder = Path(folder)
        for name in FILES:
            if not (self.folder / name).is_file():
                raise Stop(f"{self.folder} is not a complete pack: {name} is missing.")
        self.tar, self.lib = ((self.folder / n).read_bytes() for n in FILES[:2])
        self.manifest = json.loads((self.folder / "manifest.json").read_text())
        self.runner = (self.folder / FILES[3]).read_text()
        for name, data in (("MLV2.TAR", self.tar), ("libJit.so", self.lib)):
            if self.manifest["files"][name]["sha256"] != sha(data):
                raise Stop(f"{name} in {self.folder} is not the file its manifest describes. Restore that pack first.")
        if self.lib.count(sha(self.tar).encode()) != 1:
            raise Stop(f"libJit.so in {self.folder} does not belong to the MLV2.TAR beside it.")
        with tarfile.open(fileobj=io.BytesIO(self.tar), mode="r:") as t:
            found = [m for m in t.getmembers() if m.name == NAME]
        if len(found) != 1:
            raise Stop(f"the pack {self.folder} has no Film Sims 3D in it.")
        self.at, self.size = found[0].offset_data, found[0].size

    @property
    def mod(self):
        return self.tar[self.at:self.at + self.size]


def build(base, mod, out, note):
    """Writes the pack to `out` (all or nothing) and returns its folder."""
    out = Path(out)
    if len(mod) != base.size:
        raise ValueError("the changed mod has another length")
    if out.exists() and (out.resolve() == base.folder.resolve() or not ours(out)):
        raise Stop(f"{out} exists and was not made by this tool, so it is not overwritten.")
    tar = base.tar[:base.at] + mod + base.tar[base.at + base.size:]
    lib = base.lib.replace(sha(base.tar).encode(), sha(tar).encode())
    manifest = json.loads(json.dumps(base.manifest))
    manifest["version"] = f"{base.manifest['version']} + {MARK}"
    manifest["base"] = f"{base.folder.name} MLV2.TAR {sha(base.tar)}"
    for name, data in (("MLV2.TAR", tar), ("libJit.so", lib), (NAME, mod)):
        manifest["files"][name].update(bytes=len(data), sha256=sha(data))
    pins = "PINNED_FILES = {\n" + "".join(f'    "{n}": (\n        {len(b)},\n        "{sha(b)}",\n    ),\n'
                                          for n, b in (("MLV2.TAR", tar), ("libJit.so", lib))) + "}"
    runner, count = re.subn(r"PINNED_FILES = \{.*?\n\}", lambda _: pins, base.runner, count=1, flags=re.S)
    if count != 1:
        raise Stop(f"{FILES[3]} in {base.folder} looks different from the one this tool knows.")
    new = out.with_name(out.name + ".new")
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    (new / "MLV2.TAR").write_bytes(tar)
    (new / "libJit.so").write_bytes(lib)
    (new / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (new / FILES[3]).write_text(runner)
    (new / "BUILD_INFO.txt").write_text(
        f"{base.folder.name} with your own looks in Film Sims 3D. Every other mod is unchanged.\n{note}\n"
        f"MLV2.TAR  {len(tar)} B  {sha(tar)}\nlibJit.so {len(lib)} B  {sha(lib)}\n{NAME} {len(mod)} B  {sha(mod)}\n")
    done = (*FILES, "BUILD_INFO.txt")
    (new / "SHA256SUMS").write_text("".join(f"{sha((new / f).read_bytes())}  {f}\n" for f in done))
    if out.exists():
        shutil.rmtree(out)
    new.rename(out)
    return out


def ours(folder):
    try:
        return MARK in json.loads((Path(folder) / "manifest.json").read_text())["version"]
    except (OSError, ValueError, KeyError):
        return False


def known(base):
    return sha(base.mod) in KNOWN
