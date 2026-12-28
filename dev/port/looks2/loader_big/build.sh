#!/bin/zsh
# build.sh [SRC_FOLDER OUT_FOLDER] : core.bin (and the shim, to compare it with the pack's mlv2.req) for the ILCE-7M3.
# Flags are those of ext/prism/tools/native_camera/mlv2/build_macos.sh, target ilce_7m3; the linker is ziglang's ld.lld.
set -euo pipefail
L=~/a7iii-lab; H=$L/dev/src/loader_big; S=${1:-$H}; O=${2:-$H/build}; mkdir -p $O
CC=/opt/homebrew/opt/llvm@22/bin/clang; B=/opt/homebrew/opt/llvm@22/bin; LD=($L/re_venv/bin/python -m ziglang ld.lld)
F=(--target=thumbv7-linux-gnueabi -mthumb -mcpu=cortex-a5 -mfpu=vfpv4-d16 -mfloat-abi=softfp -mno-movt -Os -ffreestanding -fno-builtin -nostdlib
   -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-stack-protector -fomit-frame-pointer -Wall -Wextra -Werror -Wno-unused-parameter
   -DMLV2_TARGET_ILCE7M3=1 -mfpu=vfpv3-d16)
$CC $F -fpie -fvisibility=hidden -c $S/core.c -o $O/core.o
$B/llvm-readelf -rW $O/core.o | grep -E "R_ARM_(ABS32|GOT|TARGET1|PLT32|JUMP_SLOT|GLOB_DAT)" && { echo "core.o is not position independent"; exit 1 }
$LD --build-id=none -T $S/core.ld $O/core.o -o $O/core.elf
$B/llvm-objdump -d $O/core.elf | grep -qE "<(memcpy|memset|__aeabi_[a-z]*div[a-z]*)>" && { echo "runtime helper in core.elf"; exit 1 }
$B/llvm-objdump -d --no-addresses --no-show-raw-insn $O/core.elf | grep -E $'\t(vld[1-4]|vst[1-4]|vdup|vmov\\.i|vorr|veor|vadd\\.i)|[[:space:],{]q[0-9]+|[[:space:],{]d(1[6-9]|2[0-9]|3[01])\\b' && { echo "NEON"; exit 1 }
$L/re_venv/bin/python - $O/core.elf $O/core.bin <<'PY'
import hashlib, struct, sys
from elftools.elf.elffile import ELFFile
e = ELFFile(open(sys.argv[1], "rb")); t = e.get_section_by_name(".text"); core = t.data(); assert t["sh_addr"] == 0
other = [s.name for s in e.iter_sections() if s["sh_flags"] & 2 and s["sh_size"] and s.name != ".text"]; assert not other, other
init = [s["st_value"] for s in e.get_section_by_name(".symtab").iter_symbols() if s.name == "core_init"][0]; assert init == 1 and len(core) <= 65536
h = 0x811C9DC5
for b in core: h = (h ^ b) * 0x01000193 & 0xFFFFFFFF
out = struct.pack("<5I", 0x52434C4D, 2, len(core), h, init) + core; open(sys.argv[2], "wb").write(out)
sha = hashlib.sha256(out).hexdigest()
import json                                                      # places of the three functions that the mods' own tests call (mod_common/core_sim.py)
sym = {s.name: s["st_value"] & ~1 for s in e.get_section_by_name(".symtab").iter_symbols()}
open(sys.argv[2].replace(".bin", ".json"), "w").write(json.dumps({"sha256": sha, **{k: sym[k] for k in ("enable_loaded", "toggle", "state_text") if k in sym}}))
print("core.bin", len(out), "B", sha[:16])
PY
