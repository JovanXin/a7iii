#!/usr/bin/env python3
"""Build and pack FrameLab.mod (SMOD v2, settings page, RLC1) for the Sony A7 III (ILCE-7M3, firmware 4.04).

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
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38, 96}   # ABS32, GLOB_DAT, JUMP_SLOT, GOTOFF32, GOTPC, GOT32, PLT32, TARGET1, GOT_PREL
BSS = 1536
N_RELOC = 35                                   # the words of fl_api: 27 libObj, 8 viewUnified2
SETTINGS = [                                   # label:default index:options (enum CFG_* in frame_geom.h)
    "Lens lines:1:Off|35 50 85|50 85 135|35 50 75 85 135|APS-C|All + APS-C",
    "Lens without chip:1:20 mm|24 mm|28 mm|35 mm|50 mm|85 mm",
    "Picture shape:1:1:1|4:5|5:7|16:9|2.39:1|9:16",
    "Show the shape:0:Off|Line only|Outside 25%|Outside 50%|Outside 75%|Outside black",
    "Turn shape, spiral:0:No|Quarter|Half|Three quarters",
    "Grid:0:Off|Golden ratio|Diagonals|Centre cross|Fine 6 x 4|Golden spiral",
    "Line colour:0:White|Yellow|Red|Green|Cyan|Black",
    "Line strength:2:Faint|Soft|Medium|Strong|Thick",
]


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


def main(out=OUT, defines=()):
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    cc = [sys.executable, "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
          "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib",
          "-fno-stack-protector", "-fomit-frame-pointer", "-fno-jump-tables", "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden"]
    objs = []
    for src in ("frame_lab.c", "frame_lab_trampoline.S"):
        obj = out / (src.replace(".", "_") + ".o")
        run(cc + [f"-D{d}" for d in defines] + ["-c", HERE / src, "-o", obj])
        check_relocs(obj)
        objs.append(obj)
    elf, mod = out / "frame_lab.elf", out / "FrameLab.mod"
    run([sys.executable, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld", *objs, "-o", elf])
    pack = [sys.executable, "-m", "tools.research.pack_mod_v2", "--elf", elf, "--name", "Frame Lab",
            "--on", "fl_life", "--off", "fl_life", "--bss", BSS, "--submenu-bss-off", 0, "--submenu-cfg", "fl_cfg",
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
