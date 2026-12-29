#!/usr/bin/env python3
"""Build and pack RawTest.mod (SMOD v2, settings page, RLC1) for the Sony A7 III (ILCE-7M3, firmware 4.04).

Run it with a Python that has ziglang and pyelftools. It needs two public source trees:
  BIONZ_ROOT  github.com/AlexAzarcoya97/bionz-x-research      (tools/research/pack_mod_v2.py)
  MLV2_ROOT   github.com/AlphaPrism-dev/prism-research         (tools/native_camera/mlv2: mod_v2.ld, reference layout)
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

from elftools.elf.elffile import ELFFile

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "build"
BIONZ = pathlib.Path(os.environ["BIONZ_ROOT"])
MLV2 = pathlib.Path(os.environ["MLV2_ROOT"])
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38}   # ABS32, GLOB_DAT, JUMP_SLOT, GOTOFF32, GOTPC, GOT32, PLT32, TARGET1
BSS = 512
N_RELOC = 27                                   # 25 libObj, 1 libInfraFsys, 1 viewUnified2
SETTINGS = [                                   # label:default index:options (enum CFG_* in raw_test.c)
    "Pictures:0:All 5 kinds|Only 2 kinds|None",
    "Card speed test:0:Yes|No",
]
FW_LIB = pathlib.Path(os.environ["FW_LIB"])    # folder with libObj.so of firmware 4.04; libInfraFsys.so lies in ../lib2
STUBS = [0x1058fc, 0x10325c, 0x103f58, 0x101df8, 0x102ee8, 0x106244, 0x105068, 0x100ac8, 0x101624]    # as in rt_api from A_OPEN on
DIRECT = 0x1cd2c


def run(cmd, cwd=None):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{' '.join(map(str, cmd))}\n{r.stdout}{r.stderr}")
    return r.stdout


def check_relocs(obj):
    with obj.open("rb") as f:
        for sec in ELFFile(f).iter_sections():
            if sec["sh_type"] == "SHT_REL":
                for rel in sec.iter_relocations():
                    if rel["r_info_type"] in BAD_RELOCS:
                        sys.exit(f"{obj.name}: relocation type {rel['r_info_type']} is not position independent")


def stock_bytes():
    """The first bytes of every library function the mod calls, from the firmware's own files."""
    obj, fs = (FW_LIB / "libObj.so").read_bytes(), (FW_LIB.parent / "lib2/libInfraFsys.so").read_bytes()
    row = lambda b: "{ " + ", ".join(f"0x{x:02x}" for x in b) + " }"
    text = "/* made by build_raw_test.py */\n" + f"static const uint8_t FP_STUB[{len(STUBS)}][12] = {{\n"
    text += "".join(f"    {row(obj[a:a + 12])},\n" for a in STUBS) + "};\n"
    text += f"static const uint8_t FP_DIRECT[24] = {row(fs[DIRECT:DIRECT + 24])};\n"
    (HERE / "raw_test_stubs.h").write_text(text)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    stock_bytes()
    cc = [sys.executable, "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
          "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib",
          "-fno-stack-protector", "-fomit-frame-pointer", "-fno-jump-tables", "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden"]
    objs = []
    for src in ("raw_test.c", "raw_test_trampoline.S"):
        obj = OUT / (src.replace(".", "_") + ".o")
        run(cc + ["-c", HERE / src, "-o", obj])
        check_relocs(obj)
        objs.append(obj)
    elf, mod = OUT / "raw_test.elf", OUT / "RawTest.mod"
    run([sys.executable, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld", *objs, "-o", elf])
    pack = [sys.executable, "-m", "tools.research.pack_mod_v2", "--elf", elf, "--name", "RAW Test",
            "--on", "rt_life", "--off", "rt_off", "--bss", BSS, "--submenu-bss-off", 0,
            "--reloc-layout", MLV2 / "reference_layout_ilce7m3.txt", "--out", mod]
    for s in SETTINGS:
        pack += ["--submenu-item", s]
    meta = json.loads(run(pack, cwd=BIONZ))
    n = len(meta["reloc_words"])
    if n != N_RELOC:
        sys.exit(f"{n} relocated words, expected {N_RELOC}: {meta['reloc_words']}")
    print(f"{mod} {mod.stat().st_size} bytes, {n} relocated words")
    return meta


if __name__ == "__main__":
    main()
