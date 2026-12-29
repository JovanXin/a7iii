#!/usr/bin/env python3
"""A whole test pack in its own loader: every mod of the list, then RAW Test ON and OFF from its place in that list.
SPDX-License-Identifier: GPL-3.0-only      test_pack.py PACK_FOLDER      FW_LIB=folder with the libraries"""
import io, os, pathlib, sys, tarfile
pack = pathlib.Path(sys.argv[1]).expanduser(); sys.argv = sys.argv[:1]; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_loader as L
with tarfile.open(pack / "MLV2.TAR") as t: e = {m.name: t.extractfile(m).read() for m in t.getmembers()}
mods = {n: b for n, b in e.items() if n.endswith(".mod")}
# Mods that switch themselves on while the list is loaded (flag 8) or hook code need more of the camera than this test has: a dummy with the same name takes their place.
import struct
hello = L.G["HELLO"]; dummy = [n for n, b in mods.items() if struct.unpack_from("<I", b, 8)[0] & 8 or struct.unpack_from("<I", b, 64)[0]]
for n in dummy: mods[n] = hello[:12] + mods[n][12:44] + hello[44:]
print(f"     {len(dummy)} of {len(mods)} mods replaced by a dummy with the same name:", ", ".join(x[:-4] for x in dummy)); c = L.Cam(e["core.bin"], {f"/tmp_bt/mods/{n}": b for n, b in mods.items()}); c.menu()
import struct as st
tab = lambda: c.u32(c.u32(c.root + 4) + 24); pages = c.u32(tab() + 8); leaf = lambda p, r: c.u32(c.u32(c.u32(c.u32(tab() + 4) + 4 * p) + 4) + 4 * r)
def draw(p, r=0): c.m.mem_write(L.PAGE, st.pack("<3I", 7, p + 1, r)); c.texts.clear(); c.call(L.VB + L.RF, L.MENU, 0); return [x for x in c.rows() if x[0]]
def enter(p, r): c.m.mem_write(L.PAGE, st.pack("<3I", 7, p + 1, r)); c.texts.clear(); c.call(L.VB + L.OI, L.MENU, leaf(p, r)); return draw(0, r)
seen = [x for p in range(pages) for x in draw(p)]; want = [b[12:44].split(b"\0")[0].decode() for b in mods.values()]; names = [a for a, _ in seen]
L.ok(f"all {len(mods)} mods are listed on {pages} pages", sorted(names) == sorted(want), sorted(set(want) ^ set(names))); L.ok("all start OFF", all(v.startswith("OFF") for _, v in seen), [x for x in seen if not x[1].startswith("OFF")]); L.ok("reading the list changes nothing", c.image() == c.stock)
where = {n: divmod(names.index(n), 6) for n in ("RAW Test", "Photo Motion", "Steady Wide")}; print("     where they are:", ", ".join(f"{n}: page {p + 1}, line {r + 1}" for n, (p, r) in where.items()))
q = enter(*where["RAW Test"]); L.ok("RAW Test: its settings page opens", [x[0] for x in q[:4]] == ["< Back", "Mod Status", "Pictures", "Card speed test"], q)
q = enter(0, 1); L.ok("RAW Test: ON from there", q[1][1] == "ON" and len(c.threads) == 1, q); q = enter(0, 1); L.ok("RAW Test: OFF, nothing left changed", q[1][1] == "OFF" and c.image() == c.stock, q)
print("failed:", L.bad); sys.exit(bool(L.bad))
