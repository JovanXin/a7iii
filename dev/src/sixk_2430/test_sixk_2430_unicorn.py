#!/usr/bin/env python3
"""Unicorn verification of Sixk2430.mod ("6K 24p/30p") against real ILCE-7M3 4.04 av-cam.bin."""
import os
import pathlib
import re
import struct
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB, UC_HOOK_INTR
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "mod_common"))
from core_sim import CoreSim  # noqa: E402

MOD_PATH = pathlib.Path(os.environ.get("MOD_PATH", HERE.parents[1] / "components" / "Sixk2430.mod"))
AVCAM_PATH = pathlib.Path(os.environ.get("AVCAM", "/Users/lovewaveph/Movies/Sony-A7III-10bit-Research/emulator/a7m3_inputs/av-cam.bin"))
OG_SITES = HERE.parent / "opengate_7m3" / "og_avcam_sites.h"
DUMP_DIR = pathlib.Path(os.environ.get("DUMP_DIR", "/Users/lovewaveph/Movies/Sony-A7III-10bit-Research/experiments/a7iii-sensor-timing-tested/windows/camera_private/CAMCORE_DUMP_20261209T025816Z_dump"))

PHYS_DELTA = 0x60000000
AVCAM_PHYS = 0x035C6000
G3C_PHYS = 0x6433CCAC - PHYS_DELTA
FORBIDDEN_PA = {
    0x6433CCAC - PHYS_DELTA,
    0x635D6106 - PHYS_DELTA,
    0x63957D66 - PHYS_DELTA,
    0x63957FE2 - PHYS_DELTA,
}

MOD_BASE = 0x0C850000
STACK_TOP = 0x50400000
RET_SENTINEL = 0x50500000


def parse_expected_blocks():
    txt = (HERE / "sixk_blocks.h").read_text()
    stk_hex = re.search(r"STOCK_BYTES\[[^\]]+\]\s*=\s*\{([^}]*)\}", txt, re.S).group(1)
    tgt_hex = re.search(r"TARGET_BYTES\[[^\]]+\]\s*=\s*\{([^}]*)\}", txt, re.S).group(1)
    stk_b = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", stk_hex))
    tgt_b = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", tgt_hex))
    blk_s = re.search(r"BLK\[N_BLOCKS\]\s*=\s*\{(.*?)\n\};", txt, re.S).group(1)
    out = []
    for m in re.finditer(r"\{\s*0x([0-9a-fA-F]+)u,\s*(\d+)u,\s*(\d+)u", blk_s):
        va, off, n = int(m.group(1), 16), int(m.group(2)), int(m.group(3))
        out.append((va, stk_b[off:off+n], tgt_b[off:off+n]))
    assert len(out) == 41, len(out)
    return out


EXPECTED_BLOCKS = parse_expected_blocks()


def load_mod(path: pathlib.Path):
    raw = path.read_bytes()
    magic, ver, flags, name_b, code_sz, fnv, bss_sz, on_off, off_off, hook_cnt = struct.unpack_from(
        "<III32sIIIIII", raw, 0
    )
    assert magic == 0x444F4D53 and ver == 2 and hook_cnt == 0
    code = raw[68 : 68 + code_sz]
    return code, on_off, off_off


def make_vm(code, mem_img: bytearray, *, fail_open=False, fail_write_num=None):
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.mem_map(MOD_BASE, 0x10000)
    mu.mem_write(MOD_BASE, code)
    mu.mem_map(STACK_TOP - 0x10000, 0x10000)
    mu.mem_map(RET_SENTINEL, 0x1000)

    logs = []
    writes = []
    write_count = [0]

    def read_cstr(addr):
        out = bytearray()
        while True:
            b = mu.mem_read(addr, 1)[0]
            if b == 0:
                break
            out.append(b)
            addr += 1
        return out.decode("ascii", errors="replace")

    def hook_intr(uc, intno, user_data):
        assert intno == 2, f"Unexpected interrupt {intno}"
        nr = uc.reg_read(UC_ARM_REG_R7)
        if mu.core and mu.core.owns(uc.reg_read(UC_ARM_REG_PC)):
            mu.core.svc(uc)
            return
        r0 = uc.reg_read(UC_ARM_REG_R0)
        r1 = uc.reg_read(UC_ARM_REG_R1)
        r2 = uc.reg_read(UC_ARM_REG_R2)
        r4 = uc.reg_read(UC_ARM_REG_R4)
        r5 = uc.reg_read(UC_ARM_REG_R5)
        if nr == 5:  # open
            path = read_cstr(r0)
            if path == "/dev/mem":
                uc.reg_write(UC_ARM_REG_R0, (-13 & 0xFFFFFFFF) if fail_open else 10)
            elif path == "/tmp_bt/mods/sixk_2430.log":
                uc.reg_write(UC_ARM_REG_R0, 11)
            else:
                raise AssertionError(f"Unexpected open path: {path}")
        elif nr == 6:  # close
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 4:  # write
            if r0 == 11:
                logs.append(bytes(uc.mem_read(r1, r2)).decode("ascii"))
                uc.reg_write(UC_ARM_REG_R0, r2)
            else:
                raise AssertionError(f"Unexpected write fd={r0}")
        elif nr == 180:  # pread64
            assert r0 == 10 and r5 == 0
            pa = r4
            off = pa - AVCAM_PHYS
            assert 0 <= off and off + r2 <= len(mem_img), f"pread OOB pa={pa:#x}"
            uc.mem_write(r1, bytes(mem_img[off : off + r2]))
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 181:  # pwrite64
            assert r0 == 10 and r5 == 0
            pa = r4
            for bpa in range(pa, pa + r2):
                assert bpa not in FORBIDDEN_PA, f"FORBIDDEN WRITE at PA {bpa:#x}!"
            write_count[0] += 1
            if fail_write_num is not None and write_count[0] == fail_write_num:
                uc.reg_write(UC_ARM_REG_R0, (-5 & 0xFFFFFFFF))
                return
            off = pa - AVCAM_PHYS
            assert 0 <= off and off + r2 <= len(mem_img), f"pwrite OOB pa={pa:#x}"
            val = bytes(uc.mem_read(r1, r2))
            mem_img[off : off + r2] = val
            writes.append((pa, val))
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 144:  # msync(MS_ASYNC): is the range mapped?
            assert r0 & 0xFFF == 0 and r2 == 1
            ok = any(lo <= r0 and r0 + r1 - 1 <= hi for lo, hi, _p in uc.mem_regions())
            uc.reg_write(UC_ARM_REG_R0, 0 if ok else (-12 & 0xFFFFFFFF))
        else:
            raise AssertionError(f"Unexpected syscall {nr}")

    mu.core = None
    mu.hook_add(UC_HOOK_INTR, hook_intr)
    return mu, logs, writes


def run_life(code, entry_off, on_arg, mem_img: bytearray, *, rec=0, poke=None, **kw):
    """One call as the loader makes it: r0 = r1 = on, r4 = its record of the mod (rec; poke = what is mapped there)."""
    mu, logs, writes = make_vm(code, mem_img, **kw)
    if poke is not None:
        mu.mem_map(rec & ~0xFFF, 0x1000)
        mu.mem_write(rec, poke)
    mu.reg_write(UC_ARM_REG_R4, rec)
    mu.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    mu.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    mu.reg_write(UC_ARM_REG_R0, 0)
    mu.reg_write(UC_ARM_REG_R1, on_arg)

    mu.emu_start(MOD_BASE + entry_off, RET_SENTINEL)
    ret = mu.reg_read(UC_ARM_REG_R0)
    if ret >= 0x80000000:
        ret -= 0x100000000
    if poke is not None:
        assert bytes(mu.mem_read(rec, len(poke))) == poke, "wrote into a record it does not know"
    return ret, "".join(logs), writes


def open_gate_units(mode_bit=15):
    """(PA, stock, target, width) of one Open Gate mode, from its own table (R726 = bit 15, the public mode)."""
    rows = re.findall(r"\{(0x[0-9a-f]+)u, (0x[0-9a-f]+)u, (0x[0-9a-f]+)u, (\d), \d+, (0x[0-9a-f]+), \d\}", OG_SITES.read_text())
    return [(int(pa, 0), int(st, 0), int(tg, 0), int(w)) for pa, st, tg, w, modes in rows if int(modes, 0) >> mode_bit & 1]


def with_open_gate(img, *, power_cycled=False):
    """The image with Open Gate R726 held; power_cycled = its 7 sensor register words are back at Sony's values."""
    img = bytearray(img)
    for pa, stock, target, w in open_gate_units():
        v = stock if power_cycled and 0x046F0000 <= pa < 0x046F2000 else target
        img[pa - AVCAM_PHYS:pa - AVCAM_PHYS + w] = v.to_bytes(w, "little")
    return img



KIT_YC_STOCK = {  # runtime .data rows: stock values (from the v3 kit, which checks them on camera)
    0x6433A38C: bytes([1, 0, 0, 0]), 0x6433A3AC: bytes([0x95, 2, 0, 0]), 0x6433A3B0: bytes([1, 0, 0, 0]),
    0x6433A3F4: bytes([0x95, 2, 0, 0]), 0x6433A3F8: bytes([1, 0, 0, 0]),
    0x6433A418: bytes([0x95, 2, 0, 0]), 0x6433A41C: bytes([1, 0, 0, 0]),
}


def main():
    code, on_off, off_off = load_mod(MOD_PATH)
    orig = bytearray(AVCAM_PATH.read_bytes())
    for va, b in KIT_YC_STOCK.items():
        o = (va - PHYS_DELTA) - AVCAM_PHYS
        orig[o:o + len(b)] = b
    orig = bytes(orig)
    ok = True

    def check(n, cond, msg):
        nonlocal ok
        print(f"[{'PASS' if cond else 'FAIL'}] {n}. {msg}")
        ok &= bool(cond)

    def o(va):
        return (va - PHYS_DELTA) - AVCAM_PHYS

    check(1, all(orig[o(va):o(va) + len(s)] == s for va, s, _ in EXPECTED_BLOCKS),
          "41 stock blocks match av-cam.bin 4.04 (+ kit runtime YC rows)")

    img = bytearray(orig)
    ret, log, writes = run_life(code, on_off, 1, img)
    exp = bytearray(orig)
    for va, _s, t in EXPECTED_BLOCKS:
        exp[o(va):o(va) + len(t)] = t
    check(2, ret == 0 and len(writes) == 41 and img == exp and "sixk_on 00000029" in log,
          f"ON writes exactly the 41 kit blocks (174 B), nothing else (ret {ret})")
    on_img = bytes(img)
    ret, log, writes = run_life(code, on_off, 1, img)
    check(3, ret == 0 and not writes and "sixk_pre_on 00000029" in log, "second ON is idempotent")
    ret, log, writes = run_life(code, off_off, 0, img)
    check(4, ret == 0 and bytes(img) == orig and len(writes) == 41, "OFF restores byte-identical stock")

    img = bytearray(orig); img[o(0x6433CCAC)] = 1
    b = bytes(img); ret, log, writes = run_life(code, on_off, 1, img)
    check(5, ret == -4 and not writes and bytes(img) == b, "G+0x3c != 0 refuses ON")

    # Pro 422 lockout: its 4K 24p row patched -> refuse ON and OFF
    for n, (arg, ent) in ((6, (1, on_off)), (7, (0, off_off))):
        img = bytearray(on_img if arg == 0 else orig)
        img[o(0x63E34209):o(0x63E34209) + 6] = bytes.fromhex("7a3302010406")
        b = bytes(img); ret, log, writes = run_life(code, ent, arg, img)
        check(n, ret == -8 and not writes and bytes(img) == b and "sixk_p422_on 7a330201" in log,
              f"Pro 422 ON -> {'ON' if arg else 'OFF'} refused (ret {ret}, 0 writes)")

    img = bytearray(orig); img[o(0x63937D84)] = 0x55
    b = bytes(img); ret, log, writes = run_life(code, on_off, 1, img)
    check(8, ret == -6 and not writes and bytes(img) == b, "unexpected block bytes -> refused, 0 writes")

    img = bytearray(orig)
    ret, log, writes = run_life(code, on_off, 1, img, fail_write_num=20)
    check(9, ret == -7 and bytes(img) == orig, "write failure on block 20 rolls back the 19 before it")

    for va, _s, _t in EXPECTED_BLOCKS:
        assert not any(va <= f + PHYS_DELTA < va + len(_s) for f in FORBIDDEN_PA)
    check(10, True, "no block touches 0x6433ccac / 0x635d6106 / 0x63957d66 / 0x63957fe2")

    # Open Gate lockout: ON refused with nothing written, also after a power-switch cycle; OFF stays the way out
    for n, cycled in ((11, False), (12, True)):
        img = with_open_gate(orig, power_cycled=cycled)
        b = bytes(img); ret, log, writes = run_life(code, on_off, 1, img)
        check(n, ret == -9 and not writes and bytes(img) == b and "sixk_og_on 0fd20c60" in log,
              f"Open Gate ON{' (after a power-switch cycle)' if cycled else ''} -> 6K ON refused (ret {ret}, {len(writes)} writes)")
    img = with_open_gate(on_img)
    ret, log, writes = run_life(code, off_off, 0, img)
    check(13, ret == 0 and len(writes) == 41 and img == with_open_gate(orig),
          "both ON (an older pack): 6K OFF restores its 41 blocks and leaves Open Gate's bytes alone")
    kit = {va - PHYS_DELTA + i for va, s, _ in EXPECTED_BLOCKS for i in range(len(s))}
    modes = [open_gate_units(m) for m in range(16)]
    check(14, sum(bool(u) for u in modes) == 12 and
          all(any(pa == 0x03E0D798 and tg != st for pa, st, tg, _w in u) for u in modes if u) and
          not any(pa + i in kit for u in modes for pa, _s, _t, w in u for i in range(w)),
          "all 12 Open Gate modes change the signature word 0x63e0d798; no byte is shared with the 41 blocks")

    # What the MODS page shows, with the real loader (core.bin): refused -> ERR, press -> OFF, then ON works
    img = with_open_gate(orig)
    mu, logs, writes = make_vm(code, img)
    mu.core = CoreSim(mu, RET_SENTINEL, STACK_TOP - 0x100, "6K 24p/30p", MOD_BASE, len(code), 0, on_off, off_off, 0)
    shown = [mu.core.state()]
    mu.core.enable(); shown.append(mu.core.state())
    mu.core.toggle(); shown.append(mu.core.state())
    clean = not writes
    img[:] = orig
    mu.core.enable(); shown.append(mu.core.state())
    mu.core.toggle(); shown.append(mu.core.state())
    check(15, shown == ["OFF", "ERR", "OFF", "ON", "OFF"] and clean and bytes(img) == orig and "shown_err 00000009" in "".join(logs),
          f"MODS page with the real core.bin: {' -> '.join(shown)}")
    img = with_open_gate(orig)
    good = bytearray(0xA0)
    good[:10] = b"6K 24p/30p"; good[0x8C] = 2; good[0x8D] = 1
    struct.pack_into("<3I", good, 0x94, len(code), 0, MOD_BASE)
    bad = [("other name", 0, b"Film"), ("kind 1", 0x8C, b"\1"), ("not enabled", 0x8D, b"\0"), ("already ERR", 0x8E, b"\1"),
           ("other address", 0x9C, struct.pack("<I", MOD_BASE + 0x10000)), ("no code", 0x94, bytes(4))]
    res = []
    for _what, o_, v in bad:
        r_ = bytearray(good); r_[o_:o_ + len(v)] = v
        res.append(run_life(code, on_off, 1, bytearray(img), rec=0x0E000100, poke=bytes(r_))[1])
    res += [run_life(code, on_off, 1, bytearray(img), rec=r)[1] for r in (0, 0x0E000101, 0x0E000100, 0xFFFFFFF0)]
    check(16, all("shown_unchanged 00000009" in x for x in res),
          "a record that is not exactly the loader's (6 variants), a null, odd or unmapped one: nothing written to it")

    # An OFF that 6K refuses, with the real loader: the values are still in, so the page must not say OFF
    row = 0x63E34209                                         # Pro 422's 4K 24p row, never written by this mod
    blk_va, _s, blk_t = EXPECTED_BLOCKS[5]
    for n, what, va, value, name in ((17, "Pro 422 row changed", row, b"\x7a", "6K: turn Pro 422 off first"),
                                     (18, "a foreign value in a 6K block", blk_va, bytes([blk_t[0] ^ 0x5A]), "6K: pull the battery")):
        img = bytearray(orig)
        mu, logs, writes = make_vm(code, img)
        mu.core = core = CoreSim(mu, RET_SENTINEL, STACK_TOP - 0x100, "6K 24p/30p", MOD_BASE, len(code), 0, on_off, off_off, 0)
        seen = [core.press()]
        was = bytes(img[o(va):o(va) + 1])
        img[o(va):o(va) + 1] = value
        held = bytes(img)
        writes.clear()
        for _ in range(2):                                   # the next press asks the mod again
            seen += [core.press(), core.name()]
        still = bytes(img) == held and not writes and "".join(logs).count("off_shown_err") == 2 and core.byte(0x90) == 2
        img[o(va):o(va) + 1] = was
        seen += [core.press(), core.name()]
        check(n, seen == ["ON", "ERR", name, "ERR", name, "OFF", "6K 24p/30p"] and still and bytes(img) == orig and core.byte(0x90) == 0,
              f"refused OFF, {what}: {' -> '.join(seen)}; then everything is stock")
    img = bytearray(orig)
    img[o(row)] = 0x7A                                       # ON refused, OFF refused, nothing held: OFF is the truth
    mu, logs, writes = make_vm(code, img)
    mu.core = core = CoreSim(mu, RET_SENTINEL, STACK_TOP - 0x100, "6K 24p/30p", MOD_BASE, len(code), 0, on_off, off_off, 0)
    seen = [core.press(), core.press(), core.name()]
    check(19, seen == ["ERR", "OFF", "6K 24p/30p"] and not writes, f"refused ON, then OFF with nothing held: {' -> '.join(seen)}")

    # Pro 422 Advanced with one mode set and 4K 24p on Stock: ON is refused for every mode, nothing written, page ERR
    six = {va: t for va, _s, t in EXPECTED_BLOCKS}
    modes = {"4K 30p": {0x63E34079: "7a3302010406"}, "HD 120p": {0x63E342D1: "7a3302010006"}}
    for name_, base in (("HD 24p", 0x63E345F1), ("HD 30p", 0x63E34529), ("HD 60p", 0x63E34461)):
        modes[name_] = {base: six[base].hex(), base + 0x13: six[base + 0x13].hex()}     # profile row and bitrate, as 194M
    bad = []
    for name_, rows in modes.items():
        img = bytearray(orig)
        for va, h in rows.items():
            img[o(va):o(va) + len(h) // 2] = bytes.fromhex(h)
        held = bytes(img)
        mu, logs, writes = make_vm(code, img)
        mu.core = core = CoreSim(mu, RET_SENTINEL, STACK_TOP - 0x100, "6K 24p/30p", MOD_BASE, len(code), 0, on_off, off_off, 0)
        first = core.press()
        clean = bytes(img) == held and not writes and "sixk_p422" in "".join(logs)
        img[:] = orig
        if (first, clean, core.press(), core.press(), core.press()) != ("ERR", True, "OFF", "ON", "OFF") or bytes(img) != orig:
            bad.append((name_, first, len(writes)))
    check(20, not bad, f"Pro 422 Advanced holds only 4K 30p, HD 120p, HD 24p, HD 30p or HD 60p: 6K ON refused {bad or ''}")

    # The places that Pro 422 Advanced writes too (its own table), with every value it can put there, one at a time
    head = (HERE.parent / "pro_422_advanced/p422a_table.h").read_text()
    pool = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-f]{2})\b", head[head.index("P4A_POOLB"):].split("};")[0]))
    p4a = [(int(a, 16), int(b), int(c), int(d)) for a, b, c, d in re.findall(r"\{ (0x[0-9a-f]{8})u,\s*(\d+)u,\s*(\d+)u,\s*(\d+)u \}", head)]
    bad, rows = [], []
    for va, off, ln, nvar in p4a:
        if va in six:
            rows.append(va)
            for v in range(1, nvar):
                img = bytearray(orig); img[o(va):o(va) + ln] = pool[off + v * ln:off + v * ln + ln]
                held = bytes(img)
                mu, logs, writes = make_vm(code, img)
                mu.core = core = CoreSim(mu, RET_SENTINEL, STACK_TOP - 0x100, "6K 24p/30p", MOD_BASE, len(code), 0, on_off, off_off, 0)
                seen = (core.press(), core.press(), core.name())
                if seen != ("ERR", "OFF", "6K 24p/30p") or writes or bytes(img) != held: bad.append((hex(va), v, seen, len(writes)))
    check(21, len(p4a) == 198 and len(rows) == 15 and not bad,
          f"refused ON over each value of Pro 422 in the {len(rows)} shared places, then the press that clears the ERR: OFF, nothing written {bad[:3] or ''}")
    bad = []
    for va, s, t in EXPECTED_BLOCKS[1:]:                     # a rest of 6K without its first block: OFF puts it back, but not Pro 422's rows
        img = bytearray(orig); img[o(va):o(va) + len(t)] = t
        want = bytes(img) if va in rows else orig
        ret, _log, _w = run_life(code, off_off, 0, img)
        if ret != 0 or bytes(img) != want: bad.append((hex(va), ret))
    check(22, not bad, f"OFF without 6K's first block: a rest of 6K goes back, Pro 422's 15 places stay {bad[:3] or ''}")
    print("ALL 22 PASS" if ok else "SOME FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
