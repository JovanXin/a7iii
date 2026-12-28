#!/usr/bin/env python3
"""Builds build/HdProbe.mod ("HD OpenGate Probe", SMOD v2 + RLC1, no hooks). Needs ziglang and pyelftools and two public source trees:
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
BIONZ, MLV2 = pathlib.Path(os.environ["BIONZ_ROOT"]), pathlib.Path(os.environ["MLV2_ROOT"])
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38, 96}
BSS = 2560


def run(cmd, cwd=None):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{' '.join(map(str, cmd))}\n{r.stdout}{r.stderr}")
    return r.stdout


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    cc = [sys.executable, "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5", "-mfloat-abi=softfp", "-mfpu=vfpv4-d16",
          "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib", "-fno-stack-protector", "-fomit-frame-pointer", "-fno-jump-tables", "-Wall", "-Wextra",
          "-Werror", "-fpie", "-fvisibility=hidden"]
    objs = []
    for src in ("hd_probe.c", "hd_probe_trampoline.S"):
        obj = OUT / (src.replace(".", "_") + ".o")
        run(cc + ["-c", HERE / src, "-o", obj])
        with obj.open("rb") as f:
            for sec in ELFFile(f).iter_sections():
                if sec["sh_type"] == "SHT_REL":
                    bad = {r["r_info_type"] for r in sec.iter_relocations()} & BAD_RELOCS
                    if bad: sys.exit(f"{obj.name}: relocation types {bad} are not position independent")
        objs.append(obj)
    elf, mod = OUT / "hd_probe.elf", OUT / "HdProbe.mod"
    run([sys.executable, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld", *objs, "-o", elf])
    meta = json.loads(run([sys.executable, "-m", "tools.research.pack_mod_v2", "--elf", elf, "--name", "HD OpenGate Probe", "--on", "hp_life", "--off", "hp_off",
                           "--bss", BSS, "--reloc-layout", MLV2 / "reference_layout_ilce7m3.txt", "--out", mod], cwd=BIONZ))
    if len(meta["reloc_words"]) != 2:
        sys.exit(f"expected 2 relocated words: {meta['reloc_words']}")
    print(mod, mod.stat().st_size, "bytes, sha256", meta["sha256"])


if __name__ == "__main__":
    main()
