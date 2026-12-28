#!/usr/bin/env python3
"""Build and pack ShotLab.mod (SMOD v2, settings page, RLC1) for the Sony A7 III (ILCE-7M3, firmware 4.04).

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
N_RELOC = 52                                   # 4 addresses for the hooks, 39 libObj, 9 viewUnified2
HOOKS = ["0x06b23fac:2268a368294652f828009847:sl_push_hook",   # EventManager::push + 0x24
         "0x06b8b0f8:2de9f04f0d46f5498fb00446:sl_save_hook",   # WriteStillComp
         "0x069d1078:b0b500af05460c460ef042f9:sl_rule_hook"]   # pvt_SetSpinalReflex
SETTINGS = [                                   # label:default index:options (enum CFG_* / T_* in shot_lab.c)
    "Mode:0:Focus stack|HDR bracket|HDR stack|Photo series|Bulb timer|Focus pull",
    "Shots:2:1 per press|3|5|9|20|No limit",
    "Focus step:1:1 finest|2|3|4|5|6 widest",
    "Steps per shot:0:1|2|3|4|6|10",
    "Direction:0:Farther|Closer|Both ways",
    "HDR step:1:1 EV|2 EV|3 EV",
    "Pause before shot:0:None|1 s|2 s|5 s|10 s|30 s",
    "Bulb min / pull sec:1:1|2|4|8|15|30",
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


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    cc = [sys.executable, "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
          "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib",
          "-fno-stack-protector", "-fomit-frame-pointer", "-fno-jump-tables", "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden"]
    objs = []
    for src in ("shot_lab.c", "shot_lab_trampoline.S"):
        obj = OUT / (src.replace(".", "_") + ".o")
        run(cc + ["-c", HERE / src, "-o", obj])
        check_relocs(obj)
        objs.append(obj)
    elf, mod = OUT / "shot_lab.elf", OUT / "ShotLab.mod"
    run([sys.executable, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld", *objs, "-o", elf])
    pack = [sys.executable, "-m", "tools.research.pack_mod_v2", "--elf", elf, "--name", "Shot Lab",
            "--on", "sl_life", "--off", "sl_off", "--bss", BSS, "--submenu-bss-off", 0, "--submenu-cfg", "sl_cfg",
            "--reloc-layout", MLV2 / "reference_layout_ilce7m3.txt", "--out", mod]
    for h in HOOKS:
        pack += ["--hook", h]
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
