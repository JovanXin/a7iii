#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Copyright (C) 2026 amjadnab. Changed version, terms: LICENSE and NOTICE.
"""Builds build/EncoderModes.mod (SMOD v2, 0 hooks, 1 relocated word) + build/symbols.json. Env as for our other mods: BIONZ_ROOT (tools/research/pack_mod_v2.py), MLV2_ROOT (mod_v2.ld, reference layout), RE_PYTHON.
Works here and, moved, as dev/src/encoder_modes (looks for src/mod_common in the folders above)."""
import json, os, shutil, subprocess, sys
from pathlib import Path
from elftools.elf.elffile import ELFFile
HERE = Path(__file__).resolve().parent; OUT = HERE / "build"
SRC = next(p / s for p in HERE.parents for s in ("", "src") if (p / s / "mod_common/mod_off_kept.h").exists())
PY = os.environ.get("RE_PYTHON", sys.executable); BIONZ = Path(os.environ["BIONZ_ROOT"]); MLV2 = Path(os.environ["MLV2_ROOT"])
BSS = 16     # 8 options + 8 bytes: what we wrote
NEED = ["em_life", "em_cfg", "em_vu_api", "__smod_bss"]
def run(c, cwd=None):
    r = subprocess.run([str(x) for x in c], cwd=cwd, capture_output=True, text=True)
    if r.returncode: sys.exit(r.stdout + r.stderr)
    return r.stdout
run([PY, HERE / "gen_em_table.py"]); shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir()
cc = [PY, "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5", "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-ffreestanding",
      "-fno-builtin", "-nostdlib", "-fno-stack-protector", "-fomit-frame-pointer", "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden", f"-I{HERE}", f"-I{SRC}/mod_common"]
objs = []
for s in (HERE / "encoder_modes.c", HERE / "em_trampoline.S", SRC / "cinema_common/cinema_aeabi.S"):
    o = OUT / (s.stem + ".o"); run(cc + ["-c", s, "-o", o]); objs.append(o)
    with o.open("rb") as f:
        bad = [r["r_info_type"] for x in ELFFile(f).iter_sections() if x["sh_type"] == "SHT_REL" for r in x.iter_relocations() if r["r_info_type"] in {2, 21, 22, 24, 25, 26, 27, 38}]
    assert not bad, f"forbidden relocation in {o.name}: {bad}"
elf, mod = OUT / "encoder_modes.elf", OUT / "EncoderModes.mod"
run([PY, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", MLV2 / "mod_v2.ld", *objs, "-o", elf])
cmd = [PY, "-m", "tools.research.pack_mod_v2", "--elf", elf, "--name", "Encoder Modes", "--on", "em_life", "--off", "em_life", "--bss", BSS, "--submenu-bss-off", 0,
       "--submenu-cfg", "em_cfg", "--reloc-layout", MLV2 / "reference_layout_ilce7m3.txt", "--out", mod]
for i in json.loads((HERE / "em_submenu.json").read_text()): cmd += ["--submenu-item", i]
meta = json.loads(run(cmd, cwd=BIONZ)); assert len(meta.get("reloc_words", [])) == 1, meta.get("reloc_words")
with elf.open("rb") as f:
    e = ELFFile(f); base = e.get_section_by_name(".text")["sh_addr"]
    syms = {s.name: s["st_value"] - base for x in e.iter_sections() if x.name == ".symtab" for s in x.iter_symbols() if s.name in NEED}
assert set(NEED) <= set(syms), syms
(OUT / "symbols.json").write_text(json.dumps({"symbols": syms, "bss": BSS, "meta": meta}, indent=1))
print("Encoder Modes, a changed version. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>, Copyright (C) 2026 amjadnab. GPL-3.0-only, no warranty.")
print(mod, meta["size"], "bytes, sha256", meta["sha256"])
