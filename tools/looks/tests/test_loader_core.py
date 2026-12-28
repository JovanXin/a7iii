"""Runs the check of the loader itself (core.bin from your own pack, real ARM code) on a mod with replaced looks.

Needs the package `unicorn` (not part of this tool's own Python); without it these tests are skipped.
"""
import io
import os
import sys
import tarfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from camlooks import pack, table  # noqa: E402
from camlooks.talk import Stop  # noqa: E402

try:
    import unicorn
    from unicorn import arm_const as arm
except ImportError:
    unicorn = None

FOLDERS = [*sorted((HERE.parents[3] / "experimental").glob("*")), *map(Path, os.environ.get("LOOKS_PACKS", "").split())]
PARSE, LOAD = 0x11BC, 0x1882                   # core.bin: read a mod's header; load it, check it, relocate it
OK, WRONG_CHECKSUM = 0, 6


def core_says(core, mod):
    """What the loader's own functions return for this mod file: (header accepted, result of loading)."""
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB)
    for at, size in ((0x10000, 0x10000), (0x100000, 0x20000), (0x200000, 0x10000), (0x400000, 0x200000)):
        uc.mem_map(at, size)
    uc.mem_write(0x10000, core)
    uc.mem_write(0x200000, b"/m/FilmSims3D.mod\0")
    # Two files exist for the loader: the mod, and the list of libraries in memory, which it needs to place the mod.
    maps = b"062c0000-075ef000 r-xp 00000000 1f:05 100 /usr/lib/libObj.so\n"
    files, free = {}, [0x400000]                # {number: [content, position]}, next free memory

    def call(uc, number, _):
        r = [uc.reg_read(x) for x in (arm.UC_ARM_REG_R0, arm.UC_ARM_REG_R1, arm.UC_ARM_REG_R2, arm.UC_ARM_REG_R7)]
        out = 0
        if r[3] == 5:                          # open
            name = bytes(uc.mem_read(r[0], 80)).split(b"\0")[0]
            out = 7 + len(files)
            files[out] = [maps if name == b"/proc/self/maps" else mod, 0]
        elif r[3] == 3:                        # read
            content, at = files[r[0]]
            data = content[at:at + r[2]]
            uc.mem_write(r[1], data)
            files[r[0]][1] += len(data)
            out = len(data)
        elif r[3] == 19:                       # lseek
            files[r[0]][1] = out = r[1]
        elif r[3] == 192:                      # mmap2
            out = free[0]
            free[0] += r[1] + 0xFFF & ~0xFFF
        elif r[3] not in (4, 6, 91, 125, 241, 242, 0xF0002):   # write, close, memory rights, processor choice, cache flush
            raise AssertionError(f"unexpected system call {r[3]:#x}")
        uc.reg_write(arm.UC_ARM_REG_R0, out)

    uc.hook_add(unicorn.UC_HOOK_INTR, call)

    def run(at, r0, r1=0):
        uc.reg_write(arm.UC_ARM_REG_SP, 0x11F000)
        uc.reg_write(arm.UC_ARM_REG_LR, 0x1FFF1)
        uc.reg_write(arm.UC_ARM_REG_R0, r0)
        uc.reg_write(arm.UC_ARM_REG_R1, r1)
        uc.emu_start(0x10000 + at | 1, 0x1FFF0, count=50_000_000)
        return uc.reg_read(arm.UC_ARM_REG_R0)

    return run(PARSE, 0x200000, 0x201000), run(LOAD, 0x201000)


def packs():
    """One pack for every build of Film Sims 3D found."""
    found = {}
    for folder in FOLDERS:
        try:
            base = pack.Base(folder)
        except Stop:
            continue
        if pack.known(base) and not pack.ours(folder):
            found.setdefault(pack.sha(base.mod), base)
    return found.values()


@unittest.skipUnless(unicorn, "the package unicorn is not installed here")
class LoaderCore(unittest.TestCase):
    def setUp(self):
        self.cases = []
        for base in packs():
            with tarfile.open(fileobj=io.BytesIO(base.tar)) as t:
                core = t.extractfile("core.bin").read()
            mod = table.Mod(base.mod)
            d = mod.looks[15].delta.copy()
            d[2, 4, 4] = 5, -7, 9
            mod.looks[15] = mod.looks[15].renamed("own-16", "My Look", delta=d,
                                                  live_matrix=np.array([[1000, 20, 4], [3, 1010, 11], [-5, -6, 1035]]))
            self.cases.append((base, core, mod.build()))
        if not self.cases:
            self.skipTest("no pack with a known Film Sims 3D here")

    def test_original_and_changed_mod_are_accepted(self):
        for base, core, changed in self.cases:
            with self.subTest(base.folder.name):
                self.assertEqual(core_says(core, base.mod), (1, OK))
                self.assertEqual(core_says(core, changed), (1, OK))

    def test_a_wrong_byte_or_a_stale_checksum_is_refused(self):
        for base, core, changed in self.cases:
            with self.subTest(base.folder.name):
                broken = bytearray(changed)
                broken[changed.index(b"My Look") + 400] ^= 1
                self.assertEqual(core_says(core, bytes(broken)), (1, WRONG_CHECKSUM))
                stale = bytearray(changed)
                stale[48:52] = base.mod[48:52]
                self.assertEqual(core_says(core, bytes(stale)), (1, WRONG_CHECKSUM))


if __name__ == "__main__":
    unittest.main()
