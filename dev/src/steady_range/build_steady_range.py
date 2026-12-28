#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Builds build/SteadyRange.mod (SMOD v2, 0 hooks) + build/symbols.json. Environment: tools/kitenv.sh."""
import json, os, shutil, subprocess, sys
from pathlib import Path
from elftools.elf.elffile import ELFFile
HERE = Path(__file__).resolve().parent; OUT = HERE / "build"; SRC = HERE.parent
PY = os.environ.get("RE_PYTHON", sys.executable); BIONZ = Path(os.environ["BIONZ_ROOT"]); MLV2 = Path(os.environ["MLV2_ROOT"])
def run(c, cwd=None):
    r = subprocess.run([str(x) for x in c], cwd=cwd, capture_output=True, text=True)
    if r.returncode: sys.exit(r.stdout + r.stderr)
    return r.stdout
shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir()
cc = [PY, "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5", "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-ffreestanding",
      "-fno-builtin", "-nostdlib", "-fno-stack-protector", "-fomit-frame-pointer", "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden", f"-I{SRC}/mod_common"]
objs = []
for s in (HERE / "steady_range.c", SRC / "cinema_common/cinema_aeabi.S"):
    o = OUT / (s.stem + ".o"); run(cc + ["-c", s, "-o", o]); objs.append(o)
    with o.open("rb") as f:
        bad = [r["r_info_type"] for x in ELFFile(f).iter_sections() if x["sh_type"] == "SHT_REL" for r in x.iter_relocations() if r["r_info_type"] in {2, 21, 22, 24, 25, 26, 27, 38}]
    assert not bad, bad
elf, mod = OUT / "steady_range.elf", OUT / "SteadyRange.mod"
run([PY, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld", *objs, "-o", elf])
meta = json.loads(run([PY, "-m", "tools.research.pack_mod_v2", "--elf", elf, "--name", "Steady Range", "--on", "sr_life", "--off", "sr_life", "--bss", 8,
                       "--submenu-bss-off", 0, "--submenu-cfg", "sr_cfg", "--submenu-item", "Sensor travel:0:1.5x|2x|Max", "--out", mod], cwd=BIONZ))
with elf.open("rb") as f:
    e = ELFFile(f); base = e.get_section_by_name(".text")["sh_addr"]
    syms = {s.name: s["st_value"] - base for x in e.iter_sections() if x.name == ".symtab" for s in x.iter_symbols() if s.name in ("sr_life", "sr_cfg", "__smod_bss")}
(OUT / "symbols.json").write_text(json.dumps({"symbols": syms, "meta": meta}, indent=1))
print(mod.name, meta["size"], "bytes, hooks", meta["hooks"], "sha256", meta["sha256"])
