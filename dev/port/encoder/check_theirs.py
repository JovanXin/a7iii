"""Reads the patch tables out of amjadnab's helper sources AS TEXT (nothing is compiled or run), checks every stock value
against our av-cam.bin 4.04 and names the row and field an address really belongs to. Usage: check_theirs.py [name...]"""
import re, struct, sys
from pathlib import Path
H = Path(__file__).resolve().parent / "theirs/helper"
IMG = Path("/Users/jovanxin/a7iii-lab/fw404/av-cam.bin").read_bytes(); B = 0x635C6000
FPS = {0: "59.94p", 1: "50p", 2: "29.97p", 3: "25p", 5: "23.98p", 6: "119.88p", 7: "120p*", 8: "100p", 9: "100p*"}
CLS = {0xB: "100M", 0xC: "60M", 0xD: "50M", 6: "25M", 4: "16M"}
rd = lambda va, n: IMG[va - B:va - B + n]
def key(tag, w, h, fps, scan, cls, rid):
    return f"id {rid:#x} {w}x{h} {FPS.get(fps, fps)}{'i' if scan else ''} {CLS.get(cls, hex(cls))} tag {tag}"
AF = {0x04: "SIZE w/h", 0x08: "wild", 0x0c: "fps key", 0x1c: "M", 0x1e: "N", 0x20: "2N", 0x25: "profile", 0x38: "target rate", 0x3c: "c1 (peak exp)",
      0x40: "peak rate", 0x44: "c2 (cpb exp)", 0x48: "cpb", 0x4e: "timebase"}
def name(va):
    if 0x63E34054 <= va < 0x63E35A1C:
        k, o = divmod(va - 0x63E34054, 0x64); r = 0x63E34054 + k * 0x64
        t, wh, wild, fps, scan, cls, rid = struct.unpack("<IIiIIII", rd(r, 28))
        return f"stream row, {AF.get(o, '+' + hex(o))} of [{key(t, wh & 0xffff, wh >> 16, fps, scan, cls, rid)}]"
    if 0x63E389D8 <= va < 0x63E389D8 + 0xA8 * 0x28:
        k, o = divmod(va - 0x63E389D8, 0x28); r = 0x63E389D8 + k * 0x28
        t, wild, fps, scan, cls, rid, wh = struct.unpack("<IiIIIII", rd(r, 28))
        return f"channel row, {'format' if o == 0x1c else '+' + hex(o)} of [{key(t, wh & 0xffff, wh >> 16, fps, scan, cls, rid)}]"
    return "other"
def arr(src, nm):
    m = re.search(r"static const u(?:8|32)\s+%s\s*(?:\[\w*\])+\s*=\s*\{(.*?)\};" % nm, src, re.S)
    return m and m.group(1)
def parse(p):
    s = re.sub(r"/\*.*?\*/", "", p.read_text(errors="replace"), flags=re.S)
    if arr(s, "VA") and arr(s, "STK"):
        va = [int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]+)", arr(s, "VA"))]
        ln = [int(x, 0) for x in re.findall(r"\d+", arr(s, "LEN"))] if arr(s, "LEN") else None
        g = lambda n: [bytes(int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\d+", r)) for r in re.findall(r"\{([^{}]*)\}", arr(s, n))]
        st, nw = g("STK"), g("NEW")
        return [(va[i], st[i][:(ln[i] if ln else 99)], nw[i][:(ln[i] if ln else 99)]) for i in range(len(va))]
    return None
if __name__ == "__main__":
    want = sys.argv[1:]
    for p in sorted(H.glob("*.c")):
        if want and p.stem not in want: continue
        try: t = parse(p)
        except Exception as e: t = None; print(p.stem, "parse error", e)
        if t is None: print(f"## {p.stem}: other layout"); continue
        bad = sum(rd(v, len(s)) != s for v, s, n in t)
        print(f"## {p.stem}: {len(t)} places, {'all stock bytes match 4.04' if not bad else str(bad) + ' DIFFER from 4.04 stock'}")
        for v, s, n in t: print(f"  {v:08x} {rd(v, len(s)).hex()}{'' if rd(v, len(s)) == s else ' (they expect ' + s.hex() + ')'} -> {n.hex()}  {name(v)}")
