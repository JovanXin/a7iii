#!/usr/bin/env python3
"""Build a RAM pack from the author's 2026-12-22 pack (experimental/final_update_v2) plus our own mods.
The author's loader takes 16 mods; --core src/loader_big/build/core.bin takes the 48 of ours.

  python tools/cinema/build_lab_pack.py OUT_FOLDER [--add FILE.mod]... [--replace NAME.mod=FILE.mod]... [--drop NAME.mod]...
                                        [--log NAME.log]... [--version TEXT]
Every other byte is the v2 pack's own. Refuses overlapping hooks, two mods with one name, and more mods than the loader takes.
--log adds /tmp_bt/mods/NAME.log to the list of logs that `run_a7m3_ram_test.py logs` fetches.
"""
import argparse, hashlib, io, json, re, struct, sys, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import build_custom_pack as bcp  # noqa: E402

BASE = ROOT / "experimental/final_update_v2"
BASE_TAR_SHA = "86d2715f3efd6ccf465101c3d7dd47c860bbeb8d3ae8a3a7dc9e8297dec99e14"
CORE = 3                                       # guard, mlv2.req, core.bin


def room(core):
    """How many mods this core.bin takes: ours says so in its text, the author's takes 16."""
    m = re.search(rb"lab loader: (\d+) mods", core)
    return int(m[1]) if m else 16


def sha(b):
    return hashlib.sha256(b).hexdigest()


def hooks(raw):
    return [struct.unpack_from("<IB", raw, 68 + i * 40) for i in range(struct.unpack_from("<I", raw, 64)[0])]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    for o in ("--add", "--replace", "--drop", "--log"):
        ap.add_argument(o, action="append", default=[])
    ap.add_argument("--version", default="lab-pack")
    ap.add_argument("--guard", type=Path, help="another guard, e.g. src/guard/guard_ilce7m3_screen")
    ap.add_argument("--core", type=Path, help="another core.bin, e.g. src/loader_big/build/core.bin")
    ap.add_argument("--behind", action="store_true", help="our own mods behind the author's in the menu, not before them")
    a = ap.parse_args()
    btar = (BASE / "MLV2.TAR").read_bytes()
    if sha(btar) != BASE_TAR_SHA:
        sys.exit("experimental/final_update_v2/MLV2.TAR is not the author's 2026-12-22 pack")
    with tarfile.open(fileobj=io.BytesIO(btar), mode="r:") as t:
        entries = [(m.name, t.extractfile(m).read(), m.mode) for m in t.getmembers()]
    if sha(bcp.pack_ustar(entries)) != BASE_TAR_SHA:
        sys.exit("repacking the base pack does not reproduce it")
    names, ours = [e[0] for e in entries], []
    if a.guard:
        entries[0] = ("guard", a.guard.read_bytes(), entries[0][2])
    if a.core:
        assert entries[2][0] == "core.bin"
        entries[2] = ("core.bin", a.core.read_bytes(), entries[2][2])
    limit = room(entries[2][1])
    for n in a.drop:
        if n not in names[CORE:]:
            sys.exit(f"{n} is not in the base pack")
        entries = [e for e in entries if e[0] != n]
    for r in a.replace:
        n, f = r.split("=", 1)
        if n not in names[CORE:]:
            sys.exit(f"{n} is not in the base pack")
        entries = [(n, Path(f).read_bytes(), m) if e == n else (e, b, m) for e, b, m in entries]
        ours.append(n)
    new = [(Path(f).name, Path(f).read_bytes(), 0o644) for f in a.add]
    ours += [n for n, _, _ in new]
    entries = entries[:CORE] + (entries[CORE:] + new if a.behind else new + entries[CORE:])
    spans, infos = [], []
    a.out.mkdir(parents=True, exist_ok=True)
    for name, raw, _ in entries[CORE:]:
        p = a.out / ("." + name)
        p.write_bytes(raw)
        info = bcp.verify_smod_v2(p)
        p.unlink()
        for at, n in hooks(raw):
            for a2, n2, who in spans:
                if at < a2 + n2 and a2 < at + n:
                    sys.exit(f"hook overlap: {name} {at:#x} and {who} {a2:#x}")
            spans.append((at, n, name))
        infos.append((name, info["display_name"], len(raw), sha(raw), [hex(x) for x, _ in hooks(raw)]))
    if len(infos) > limit:
        sys.exit(f"{len(infos)} mods; the loader takes {limit}")
    for col, what in ((0, "file"), (1, "menu")):
        seen = [i[col] for i in infos]
        if len(set(seen)) != len(seen):
            sys.exit(f"two mods with the same {what} name: {sorted(x for x in seen if seen.count(x) > 1)}")
    tar = bcp.pack_ustar(entries)
    lib = (BASE / "libJit.so").read_bytes()
    if lib.count(BASE_TAR_SHA.encode()) != 1:
        sys.exit("the base libJit.so does not carry the base pack's hash")
    lib = lib.replace(BASE_TAR_SHA.encode(), sha(tar).encode())
    (a.out / "MLV2.TAR").write_bytes(tar)
    (a.out / "libJit.so").write_bytes(lib)
    files = {n: {"bytes": len(b), "sha256": sha(b)} for n, b in (("MLV2.TAR", tar), ("libJit.so", lib))}
    files.update({n: {"display_name": d, "bytes": b, "sha256": h} for n, d, b, h, _ in infos})
    (a.out / "manifest.json").write_text(json.dumps(
        {"target": "ILCE-7M3", "firmware": "4.04", "version": a.version, "stable": False,
         "base": f"final_update_v2 MLV2.TAR {BASE_TAR_SHA}", "files": files}, indent=2) + "\n")
    pins = "PINNED_FILES = {\n" + "".join(
        f'    "{n}": (\n        {len(b)},\n        "{sha(b)}",\n    ),\n' for n, b in (("MLV2.TAR", tar), ("libJit.so", lib))) + "}"
    run, n = re.subn(r"PINNED_FILES = \{.*?\n\}", pins, (BASE / "run_a7m3_ram_test.py").read_text(), count=1, flags=re.S)
    anchor = '    "/tmp_bt/mods/sixk_2430.log",\n'
    if n != 1 or run.count(anchor) != 1:
        sys.exit("run_a7m3_ram_test.py looks different from the one this builder knows")
    (a.out / "run_a7m3_ram_test.py").write_text(run.replace(
        anchor, anchor + "".join(f'    "/tmp_bt/mods/{x}",\n' for x in a.log if f"/{x}" not in run)))
    info = [f"{a.version}: the author's 2026-12-22 pack with our own mods ({', '.join(ours) or 'none'}).",
            "Our mods have run in the camera emulator only, not on a real camera. Everything else is the v2 pack's own bytes"
            + (", except the loader's guard (src/guard/mlv2_guard_screen.c)" if a.guard else "") + (" and the loader's core (src/loader_big)" if a.core else "") + ".",
            f"guard     {len(entries[0][1])} B  {sha(entries[0][1])}" + (f"  ({a.guard.name})" if a.guard else "  (the author's)"),
            f"core.bin  {len(entries[2][1])} B  {sha(entries[2][1])}  (room for {limit} mods{'' if a.core else ', the author' + chr(39) + 's'})",
            f"MLV2.TAR  {len(tar)} B  {sha(tar)}", f"libJit.so {len(lib)} B  {sha(lib)}"]
    info += [f"  {n:20s} {d:18s} {b:7d} B  {h[:16]}  hooks {k}" for n, d, b, h, k in infos]
    (a.out / "BUILD_INFO.txt").write_text("\n".join(info) + "\n")
    done = ("MLV2.TAR", "libJit.so", "manifest.json", "run_a7m3_ram_test.py", "BUILD_INFO.txt")
    (a.out / "SHA256SUMS").write_text("".join(f"{sha((a.out / f).read_bytes())}  {f}\n" for f in done))
    print("\n".join(info))


if __name__ == "__main__":
    main()
