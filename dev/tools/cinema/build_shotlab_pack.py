#!/usr/bin/env python3
"""Build experimental/shot_lab/: the author's 2026-12-22 pack (experimental/final_update_v2) with Shot Lab in the slot of
Mods Tab Look (the loader takes 12 mods; that one only draws the MODS tab's icon). Every other byte is the v2 pack's own.

  python tools/cinema/build_shotlab_pack.py            needs src/shot_lab/build/ShotLab.mod (build_shot_lab.py)
"""
import hashlib
import io
import json
import re
import struct
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import build_custom_pack as bcp  # noqa: E402

BASE, OUT = ROOT / "experimental/final_update_v2", ROOT / "experimental/shot_lab"
BASE_TAR_SHA = "86d2715f3efd6ccf465101c3d7dd47c860bbeb8d3ae8a3a7dc9e8297dec99e14"
MOD = ROOT / "src/shot_lab/build/ShotLab.mod"
DROP = "ModsTabLook.mod"
CORE = 3                                       # guard, mlv2.req, core.bin
VERSION = "shot-lab-20261223a"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def hooks(raw):
    return [struct.unpack_from("<IB", raw, 68 + i * 40) for i in range(struct.unpack_from("<I", raw, 64)[0])]


def main():
    btar = (BASE / "MLV2.TAR").read_bytes()
    if sha(btar) != BASE_TAR_SHA:
        sys.exit("experimental/final_update_v2/MLV2.TAR is not the author's 2026-12-22 pack")
    with tarfile.open(fileobj=io.BytesIO(btar), mode="r:") as t:
        entries = [(m.name, t.extractfile(m).read(), m.mode) for m in t.getmembers()]
    if sha(bcp.pack_ustar(entries)) != BASE_TAR_SHA:
        sys.exit("repacking the base pack does not reproduce it")
    kept = [e for e in entries if e[0] != DROP]
    if len(kept) != len(entries) - 1:
        sys.exit(f"{DROP} is not in the base pack")
    entries = kept[:CORE] + [("ShotLab.mod", MOD.read_bytes(), 0o644)] + kept[CORE:]
    spans, infos = [], []
    OUT.mkdir(parents=True, exist_ok=True)
    for name, raw, _ in entries[CORE:]:
        p = OUT / ("." + name)
        p.write_bytes(raw)
        info = bcp.verify_smod_v2(p)
        p.unlink()
        for a, n in hooks(raw):
            for a2, n2, who in spans:
                if a < a2 + n2 and a2 < a + n:
                    sys.exit(f"hook overlap: {name} {a:#x} and {who} {a2:#x}")
            spans.append((a, n, name))
        infos.append((name, info["display_name"], len(raw), sha(raw), [hex(a) for a, _ in hooks(raw)]))
    if len(infos) != 12:
        sys.exit(f"{len(infos)} mods")
    tar = bcp.pack_ustar(entries)
    lib = (BASE / "libJit.so").read_bytes()
    if lib.count(BASE_TAR_SHA.encode()) != 1:
        sys.exit("the base libJit.so does not carry the base pack's hash")
    lib = lib.replace(BASE_TAR_SHA.encode(), sha(tar).encode())
    (OUT / "MLV2.TAR").write_bytes(tar)
    (OUT / "libJit.so").write_bytes(lib)
    files = {n: {"bytes": len(b), "sha256": sha(b)} for n, b in (("MLV2.TAR", tar), ("libJit.so", lib))}
    files.update({n: {"display_name": d, "bytes": b, "sha256": h} for n, d, b, h, _ in infos})
    (OUT / "manifest.json").write_text(json.dumps(
        {"target": "ILCE-7M3", "firmware": "4.04", "version": VERSION, "stable": False,
         "base": f"final_update_v2 MLV2.TAR {BASE_TAR_SHA}", "files": files}, indent=2) + "\n")
    pins = "PINNED_FILES = {\n" + "".join(
        f'    "{n}": (\n        {len(b)},\n        "{sha(b)}",\n    ),\n' for n, b in (("MLV2.TAR", tar), ("libJit.so", lib))) + "}"
    run, n = re.subn(r"PINNED_FILES = \{.*?\n\}", pins, (BASE / "run_a7m3_ram_test.py").read_text(), count=1, flags=re.S)
    anchor = '    "/tmp_bt/mods/sixk_2430.log",\n'
    if n != 1 or run.count(anchor) != 1:
        sys.exit("run_a7m3_ram_test.py looks different from the one this builder knows")
    (OUT / "run_a7m3_ram_test.py").write_text(run.replace(anchor, anchor + '    "/tmp_bt/mods/shot_lab.log",\n'))
    info = [f"{VERSION}: the author's 2026-12-22 pack with Shot Lab in the slot of Mods Tab Look.",
            "Shot Lab has run in the camera emulator only, not on a real camera. Everything else is the v2 pack's own bytes.",
            f"MLV2.TAR  {len(tar)} B  {sha(tar)}", f"libJit.so {len(lib)} B  {sha(lib)}"]
    info += [f"  {n:20s} {d:18s} {b:7d} B  {h[:16]}  hooks {k}" for n, d, b, h, k in infos]
    (OUT / "BUILD_INFO.txt").write_text("\n".join(info) + "\n")
    names = ("MLV2.TAR", "libJit.so", "manifest.json", "run_a7m3_ram_test.py", "BUILD_INFO.txt")
    (OUT / "SHA256SUMS").write_text("".join(f"{sha((OUT / f).read_bytes())}  {f}\n" for f in names))
    print("\n".join(info))


if __name__ == "__main__":
    main()
