#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Builds VideoEye.mod (needs BIONZ_ROOT and MLV2_ROOT, see ../cinema_common/lab_kit_build.py). First eye_core.S -> eye_core.h."""
import pathlib
import struct
import sys

from elftools.elf.elffile import ELFFile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cinema_common"))
from lab_kit_build import CC, build, run  # noqa: E402

CAVE, HOOK = 0x635C6500, 0x6384354C
BACK = {0xDE01: 0x63843656, 0xDE02: 0x63843550}
JUMP_OLD = struct.unpack("<I", bytes.fromhex("9af8d100"))[0]           # ldrb.w r0,[sl,#0xd1]
SETTINGS = ["Eye:0:Nearer eye|Left in picture|Right in picture", "Focus area:0:Normal|Small", "Eye box:1:Off|On"]


def bw(at, to):
    """b.w (encoding T4)"""
    d = to - (at + 4)
    assert -(1 << 24) <= d < 1 << 24 and not d & 1
    s, i1, i2 = d >> 24 & 1, d >> 23 & 1, d >> 22 & 1
    return struct.pack("<HH", 0xF000 | s << 10 | d >> 12 & 0x3FF, 0x9000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | d >> 1 & 0x7FF)


def core(out):
    out.mkdir(parents=True, exist_ok=True)
    obj = out / "eye_core.o"
    run(CC + ["-c", HERE / "eye_core.S", "-o", obj])
    with obj.open("rb") as f:
        elf = ELFFile(f)
        assert not [s for s in elf.iter_sections() if s["sh_type"] == "SHT_REL" and s.name == ".rel.text"], "eye_core.S must need no relocation"
        code = bytearray(elf.get_section_by_name(".text").data())
    for mark, to in BACK.items():
        two = struct.pack("<HH", mark, mark)
        assert code.count(two) == 1
        i = code.index(two)
        code[i:i + 4] = bw(CAVE + i, to)
    assert not len(code) & 3 and len(code) <= 0xC0                       # our two words come next
    words = struct.unpack(f"<{len(code) // 4}I", code)
    (out / "eye_core.h").write_text(
        "/* written by build_video_eye.py from eye_core.S */\n"
        f"#define JUMP_OLD {JUMP_OLD:#010x}u\n#define JUMP_NEW {struct.unpack('<I', bw(HOOK, CAVE))[0]:#010x}u\n"
        "static const uint32_t EYE_CORE[] = {\n" + "".join(f"    {w:#010x}u,\n" for w in words) + "};\n")
    (out / "eye_core.bin").write_bytes(code)
    return code


if __name__ == "__main__":
    import tempfile
    import shutil
    tmp = pathlib.Path(tempfile.mkdtemp())
    try:                                                               # build() empties build/, so the header is made beside it
        print("camera core code:", len(core(tmp)), "bytes at", hex(CAVE))
        inc = tmp / "inc/build"
        inc.mkdir(parents=True)
        shutil.copy(tmp / "eye_core.h", inc / "eye_core.h")
        mod = build("Video Eye AF", "VideoEye", HERE / "video_eye.c", SETTINGS, my=128, defines=[f"-I{tmp / 'inc'}"])
        shutil.copy(tmp / "eye_core.bin", mod.parent / "eye_core.bin")
        shutil.copy(tmp / "eye_core.h", mod.parent / "eye_core.h")
    finally:
        shutil.rmtree(tmp)
