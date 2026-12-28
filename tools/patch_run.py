"""patch_run.py : our one change to the emulator's run.sh. With SD_SLOT / SD_IMAGE set, the A7 III gets its real slot 1
(the on-chip controller) and neither PCIe slot. Safe to run twice; keeps the original as emu/run.sh.orig."""
import os, shutil
SP=os.environ.get("LAB","/Users/jovanxin/a7iii-lab"); p=SP+"/ext/bionz_alex/emulators/qemu-a6400/run.sh"; s=open(p).read()
if "replaces both PCIe slots" in s: print("run.sh already patched"); raise SystemExit
os.makedirs(SP+"/emu",exist_ok=True); shutil.copy(p,SP+"/emu/run.sh.orig")
a=s.index("\nilce_7m3)"); b=s.index("\nilce_7rm4a)",a); blk=s[a:b]
assert blk.count("    for slot in 0 1; do\n")==1
new=blk.replace("    for slot in 0 1; do\n","""    for slot in 0 1; do
        # A7 III: slot 1 is the on-chip controller (E0805), so SD_SLOT / SD_IMAGE replaces both PCIe slots (they share its card-detect register).
        if [ -n "${SD_SLOT:-}${SD_IMAGE:-}" ]; then continue; fi
""",1)
open(p,"w").write(s[:a]+new+s[b:]); print("run.sh patched")
