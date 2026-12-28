#!/usr/bin/env python3
"""Build and pack WiFiSync.mod (SMOD v2, settings page, RLC1) for the Sony A7 III (ILCE-7M3, firmware 4.04).

Run it with a Python that has ziglang and pyelftools. It needs two public source trees:
  BIONZ_ROOT  github.com/AlexAzarcoya97/bionz-x-research      (tools/research/pack_mod_v2.py)
  MLV2_ROOT   github.com/AlphaPrism-dev/prism-research         (tools/native_camera/mlv2: mod_v2.ld, reference layout)

  build_wifi_sync.py --prints    writes wifi_sync_prints.h anew: needs FW_LIB = folder with libObj.so, viewUnified2.so and
                                 libInfraFsys.so from firmware 4.04 (only for a change of the address table)
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

from elftools.elf.elffile import ELFFile

import page_header

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "build"
BIONZ = pathlib.Path(os.environ["BIONZ_ROOT"])
MLV2 = pathlib.Path(os.environ["MLV2_ROOT"])
BAD_RELOCS = {2, 21, 22, 24, 25, 26, 27, 38, 96}   # ABS32, GLOB_DAT, JUMP_SLOT, GOTOFF32, GOTPC, GOT32, PLT32, TARGET1, GOT_PREL
BSS = 20480
N_RELOC = 30                                   # 2 addresses for the hook, 28 in wm_api
HOOKS = ["0x07e46074:2de9f0410d4600af04464049:wm_hook_write"]     # ConPutWriteStill
SETTINGS = [                                   # label:default index:options (enum CFG_* / T_REST in wifi_sync.c)
    "Network:0:Saved network|Own network|Sony remote",
    "Send:0:JPEG and RAW|JPEG only|RAW only",
    "Photos:0:All on the card|Last 24 hours|From now on",
    "Wi-Fi rests:0:Never|After 5 min idle|After 15 min idle",
    "Box on the screen:0:When it changes|Always|Never",
]
LIBS = {"libObj.so": (0x062C0000, 0x07F00000), "viewUnified2.so": (0x1436C000, 0x15000000), "libInfraFsys.so": (0x04C50000, 0x04D10000)}


def run(cmd, cwd=None):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{' '.join(map(str, cmd))}\n{r.stdout}{r.stderr}")
    return r.stdout


def table():
    """[(address, what it is)] of wm_api"""
    src = (HERE / "wifi_sync_trampoline.S").read_text()
    src = src[src.index("\nwm_api:"):src.index("wm_tramp_end\n")]
    return [(int(a, 16), c.strip()) for a, c in re.findall(r"\.word (0x[0-9a-f]+)\s*/\* (.*?) \*/", src)]


def prints():
    lib = pathlib.Path(os.environ["FW_LIB"])
    n = len(re.findall(r"A_\w+", re.search(r"enum \{ (A_EV_CTOR.*?)A_FN,", (HERE / "wifi_sync.c").read_text(), re.S)[1]))
    out = []
    for at, what in table()[:n]:
        name, (base, _) = next((k, v) for k, v in LIBS.items() if v[0] <= at < v[1])
        with (lib / name).open("rb") as f:
            for seg in ELFFile(f).iter_segments():
                o = (at & ~1) - base - seg["p_vaddr"]
                if seg["p_type"] == "PT_LOAD" and 0 <= o < seg["p_filesz"] - 16:
                    h = 0x811C9DC5
                    for b in seg.data()[o:o + 16]:
                        h = (h ^ b) * 0x01000193 & 0xFFFFFFFF
                    out.append(f"    0x{h:08x}u,   /* {what} */")
                    break
            else:
                sys.exit(f"{at:#x} is in no segment of {name}")
    (HERE / "wifi_sync_prints.h").write_text("\n".join(out) + "\n")
    print(f"{len(out)} fingerprints")


def check_relocs(obj):
    with obj.open("rb") as f:
        for sec in ELFFile(f).iter_sections():
            if sec["sh_type"] == "SHT_REL" and not sec.name.startswith(".rel.debug"):
                for rel in sec.iter_relocations():
                    if rel["r_info_type"] in BAD_RELOCS:
                        sys.exit(f"{obj.name}: {sec.name}: relocation type {rel['r_info_type']} is not position independent")


def main():
    if "--prints" in sys.argv:
        return prints()
    shutil.rmtree(OUT, ignore_errors=True)
    page_header.main()
    cc = [sys.executable, "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
          "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib",
          "-fno-stack-protector", "-fomit-frame-pointer", "-fno-jump-tables", "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden"]
    objs = []
    for src in (HERE / "wifi_sync.c", HERE / "ws_core.c", HERE / "af_boxes.c", OUT / "ws_page.c", HERE / "wifi_sync_trampoline.S", HERE.parent / "cinema_common/cinema_aeabi.S"):
        obj = OUT / (src.name.replace(".", "_") + ".o")
        run(cc + ["-c", src, "-o", obj])
        check_relocs(obj)
        objs.append(obj)
    elf, mod = OUT / "wifi_sync.elf", OUT / "WiFiSync.mod"
    run([sys.executable, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld", *objs, "-o", elf])
    pack = [sys.executable, "-m", "tools.research.pack_mod_v2", "--elf", elf, "--name", "Wi-Fi Sync",
            "--on", "wm_life", "--off", "wm_off", "--bss", BSS, "--submenu-bss-off", 0,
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
