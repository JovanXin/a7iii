#!/usr/bin/env python3
"""Writes hd24_plan.tsv (every place an HD 24p Open Gate would have to change, with stock and planned value) and hd_sites.h (the
same places with their stock value only, for the read-only probe) from Sony's av-cam.bin 4.04.

PLAN ONLY: no mod writes these values, and none of them has been on a camera. The probe reads and compares, nothing more.
Usage: gen_hd_plan.py AV-CAM.BIN      (sha256 e1b0f84e...)
"""
import hashlib
import pathlib
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
BASE, N = 0x635C6000, 204                    # load address; extra sensor lines (1340 used lines instead of 1136)
img = pathlib.Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(img).hexdigest().startswith("e1b0f84e"), "not av-cam.bin 4.04"
rd = lambda va, w: int.from_bytes(img[va - BASE:va - BASE + w], "little")
FE, REC, XFER = 0x63E0A318, 0x540, 0x646EF960
plan = []                                    # (pa, width, stock, target, group, note)


def put(va, w, target, group, note):
    plan.append((va - 0x60000000, w, rd(va, w), target, group, note))


# 1. front-end record 12: the fields in front of the scaler (they follow the 1340 used lines in Sony's record 28) + the scaler step
r12, r28, r10 = (lambda n: [rd(FE + n * REC + 2 * i, 2) for i in range(REC // 2)])(12), None, None
r28 = [rd(FE + 28 * REC + 2 * i, 2) for i in range(REC // 2)]
r10 = [rd(FE + 10 * REC + 2 * i, 2) for i in range(REC // 2)]
behind = 0
for i, v in enumerate(r12):
    if i * 2 == 0x20E or not 1136 - 16 <= v <= 1136 + 16 or not 3392 - 20 <= r10[i] <= 3392 + 40 and i * 2 not in (0x1E4, 0x1EC):
        continue
    if r28[i] - 1340 - (v - 1136) in (0, 4):
        put(FE + 12 * REC + 2 * i, 2, v + N, "front-end record 12", f"+0x{2 * i:03x} lines before the scaler; record 28 has {r28[i]}")
    else:
        assert r28[i] - 1196 - (v - 1136) in (0, 4), hex(2 * i)
        behind += 1
step = FE + 12 * REC + 0x20E
put(step, 2, (1136 + N) * 4096 // 1136, "front-end record 12", "+0x20e vertical scaler step, keeps 1136 lines behind the scaler")
# 2. transfer lists of HD (record 0x646ef960)
LIST = [("rcv0", 0x63E1E890, 0), ("rcv0", 0x63E1E8C0, 0), ("rcv0", 0x63E1E8F0, 0), ("img0", 0x63E1A2FC, 0), ("img0", 0x63E1A314, 0), ("img0", 0x63E1A324, 0),
        ("img0", 0x63E1A354, 0), ("img0", 0x63E1A3A4, 16), ("img0", 0x63E1A3D4, 16), ("img0", 0x63E1A3EC, 16), ("img0", 0x63E1A41C, 16), ("img0", 0x63E1A45C, 16),
        ("img0", 0x63E1A484, 0), ("img0", 0x63E1A494, 16), ("img0", 0x63E1A50C, 0), ("of0", 0x63E1DD34, 0), ("of0", 0x63E1DD44, 0), ("of0", 0x63E1DD54, 0),
        ("trs", 0x63E1C24C, 0), ("trs", 0x63E1C2C4, 16), ("lnk0", 0x63E1DE7C, 0), ("lnk0", 0x63E1DEB4, 0), ("lnk0", 0x63E1DF04, 0), ("lnk0", 0x63E1DF84, 16),
        ("lnkw", 0x63E1D9BC, 0), ("lnkw", 0x63E1B120, 0), ("port5", 0x63E1D190, 0), ("port9", 0x63E1E804, 0)]
for name, va, shift in LIST:
    v = rd(va, 4)
    assert 1100 < (v >> shift & 0xFFFF) < 1240, hex(va)
    put(va, 4, v + (N << shift), "transfer lists", f"{name}: line count")
assert rd(0x63E1DDB4, 4) == 1149 * 65 - 1 and rd(0x63E1D6A4, 4) == 1146 * 520 and rd(0x63E1A39C, 4) == 0x006A0101
put(0x63E1DDB4, 4, (1149 + N) * 65 - 1, "transfer lists", "of0: lines x 65 - 1")
put(0x63E1D6A4, 4, (1146 + N) * 520, "transfer lists", "mux0: lines x 520")
put(0x63E1A39C, 4, 0x00040101, "transfer lists", "img0: picture origin 106 -> 4 (R726 ends on 4 as well)")
# 3. sensor registers, column 17 (all HD rates)
for va, stock, target, note in ((0x646F04E5, 0x16, 0x1A, "0x0012 as for code 0x44"), (0x646F0665, 0x04, 0x00, "0x002c as for code 0x44"), (0x646F067D, 0x11, 0x15, "0x002e as for code 0x44"),
                                (0x646F13CD, 0x73, 0x41, "0x0728 first line 371 -> 65"), (0x646F13E5, 0x01, 0x00, "0x0729"), (0x646F13FD, 0x39, 0x9F, "0x072a count 569 -> 671"),
                                (0x646F1415, 0x02, 0x02, "0x072b (unchanged)")):
    assert rd(va, 1) == stock, hex(va)
    put(va, 1, target, "sensor column 17", "register " + note)
# 4. timing: lines read back from the store (line period 910 stays)
put(0x63E21130, 4, 1154 + N, "timing 24p", "ROM row 19, second line count")
RT = 0x04200000 + 19 * 0x78 + 0x6C
plan.append((RT, 4, 1154, 1154 + N, "timing 24p", "runtime row 19 (built at power-on), second line count"))
# 5. aspect ratio for coordinates (shared with Open Gate R726)
put(0x635D6432, 1, 0x0E, "coordinates", "CalcRC aspect branch, the byte R726 changes too")
assert plan[-1][2] == 0x14
plan.sort()

with open(HERE / "hd24_plan.tsv", "w") as f:
    f.write("# HD 24p Open Gate, planned changes for firmware 4.04. PLAN ONLY, never written by any mod, never on a camera. PA = address in av-cam - 0x60000000\n")
    f.write("PA\tbytes\tstock\tplanned\tgroup\tnote\n")
    for pa, w, s, t, g, note in plan:
        f.write(f"0x{pa:08x}\t{w}\t{s:0{2 * w}x}\t{t:0{2 * w}x}\t{g}\t{note}\n")


def fnv(va, words):
    h = 0x811C9DC5
    for i in range(words):
        h = ((h ^ rd(va + 4 * i, 4)) * 0x01000193) & 0xFFFFFFFF
    return h


RANGES = [(f"rec{n}", FE + n * REC, REC // 4) for n in (12, 28, 6, 1, 10, 26)] + [
    ("cols", 0x646F0320, 229 * 6), ("rom60", 0x63E20F58, 47 * 6), ("rom50", 0x63E213C0, 47 * 6), ("xhd", XFER, 50), ("x120", 0x646EFDD4, 50), ("x44", 0x646EED1C, 50)]
with open(HERE / "hd_sites.h", "w") as f:
    f.write("/* Made by gen_hd_plan.py from av-cam.bin 4.04: do not edit. Stock values only; the probe compares, it never writes. */\n")
    f.write("typedef struct { uint32_t pa, stock; } hp_site_t;                 /* bits 28..31 of pa: width in bytes */\n")
    f.write(f"#define HP_NSITE {len(plan)}\nstatic const hp_site_t HP_SITE[HP_NSITE] = {{\n")
    for pa, w, s, t, g, note in plan:
        f.write(f"    {{ 0x{w << 28 | pa:08x}u, 0x{s:x}u }},\n")
    f.write("};\ntypedef struct { char name[8]; uint32_t pa, words, hash; } hp_range_t;\n")
    f.write(f"#define HP_NRANGE {len(RANGES)}\nstatic const hp_range_t HP_RANGE[HP_NRANGE] = {{\n")
    for name, va, words in RANGES:
        f.write(f'    {{ "{name}", 0x{va - 0x60000000:08x}u, {words}u, 0x{fnv(va, words):08x}u }},\n')
    f.write("};\n")
groups = {}
for p in plan:
    groups[p[4]] = groups.get(p[4], 0) + 1
print(len(plan), "places:", groups, "| record 12 fields that stay (behind the scaler):", behind)
