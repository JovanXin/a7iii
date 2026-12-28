#!/usr/bin/env python3
"""Build and pack Hdmi4kInfo.mod (SMOD v2, settings page, RLC1, two hooks) for the Sony A7 III (ILCE-7M3, firmware 4.04).
SPDX-License-Identifier: GPL-3.0-only

Run it with a Python that has ziglang and pyelftools. It needs two public source trees:
  BIONZ_ROOT  github.com/AlexAzarcoya97/bionz-x-research      (tools/research/pack_mod_v2.py)
  MLV2_ROOT   github.com/AlphaPrism-dev/prism-research         (tools/native_camera/mlv2: mod_v2.ld, reference layout)
and our own src/cinema_common (LAB_SRC; found by itself in dev/src and in dev/port).
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

from elftools.elf.elffile import ELFFile

HERE = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path(os.environ.get("LAB_SRC") or next(p for p in (HERE.parent, HERE.parent.parent / "src") if (p / "cinema_common").is_dir()))
OUT = HERE / "build"
BIONZ = pathlib.Path(os.environ["BIONZ_ROOT"])
MLV2 = pathlib.Path(os.environ["MLV2_ROOT"])
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38, 96}   # ABS32, GLOB_DAT, JUMP_SLOT, GOTOFF32, GOTPC, GOT32, PLT32, TARGET1, GOT_PREL
BSS = 48
N_RELOC = 10                                   # 7 in viewUnified2.so, 3 in libObj.so
HOOKS = ["0x1463eb7c:b8f1000f02d12046fef742ff:h4_view", "0x06e09448:8a4273f0f7a84cf2a1029342:h4_rule"]
SETTINGS = [                                   # label:default index:options (cfg[0], cfg[1] in hdmi_4k_info.c)
    "Frame rates:0:24p only|24p, 25p, 30p",
    "Face tracking:0:Off|On",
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
          "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib", "-I", SRC,
          "-fno-stack-protector", "-fomit-frame-pointer", "-fno-jump-tables", "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden"]
    objs = []
    for src in (HERE / "hdmi_4k_info.c", HERE / "hdmi_4k_info_trampoline.S", SRC / "cinema_common/cinema_aeabi.S"):
        obj = OUT / (src.name.replace(".", "_") + ".o")
        run(cc + ["-c", src, "-o", obj])
        check_relocs(obj)
        objs.append(obj)
    elf, mod = OUT / "hdmi_4k_info.elf", OUT / "Hdmi4kInfo.mod"
    run([sys.executable, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld", *objs, "-o", elf])
    with elf.open("rb") as f:
        syms = {s.name: s["st_value"] for s in ELFFile(f).get_section_by_name(".symtab").iter_symbols() if s.name and s["st_shndx"] != "SHN_UNDEF"}
    (OUT / "symbols.json").write_text(json.dumps({k: v for k, v in sorted(syms.items()) if not k.startswith("$")}, indent=1))
    pack = [sys.executable, "-m", "tools.research.pack_mod_v2", "--elf", elf, "--name", "HDMI 4K Info", "--on", "h4_on", "--off", "h4_off",
            "--bss", BSS, "--submenu-bss-off", 0, "--reloc-layout", MLV2 / "reference_layout_ilce7m3.txt", "--out", mod]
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
