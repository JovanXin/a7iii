"""off_race.py : the same question as hook_race.py for the place every thread of the camera's program runs through, with Sony's real code:
EventManager::push() of 4.04 (libObj.so). The loader switches a mod that hooks push() ON and OFF; every different picture of the place that hook_race.py
finds possible for another processor is then given to a thread that posts an event, and that thread must get through the whole of push() (stack and
registers back, return to the caller). Anything else = im.elf dies = the camera restarts.

usage: re_venv/bin/python dev/port/looks2/tests/off_race.py CORE.bin [MOD.mod ...]     exit code 0 = no broken moment
Without mods: Recipe Lab and Film Sims 3D of the author's pack, Shot Lab and Pre Capture of ours.
"""
import itertools, pathlib, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hook_race as H                                                       # noqa: E402
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE   # noqa: E402
from unicorn.arm_const import *                                             # noqa: E402,F403

SO = (H.L / "fw404/lib/libObj.so").read_bytes()
BASE = H.LIVE_BASE["libObj.so"]; PUSH = BASE + 0x863F88
STOP, STACK, STUB, MGR, EV = 0x2D000000, 0x2E000000, 0x2B000000, 0x2A000000, 0x2A001000
LOCK, UNLOCK, INSERT, COUNT = (BASE + x for x in (0x863EDE, 0x863EEC, 0x8626D2, 0x8626C6))
KEEP = {UC_ARM_REG_R4: 0x44, UC_ARM_REG_R5: 0x55, UC_ARM_REG_R6: 0x66, UC_ARM_REG_R7: 0x77, UC_ARM_REG_R8: 0x88}


def thread(p, code, data, kind):
    """One push() by another thread. code: what its processor holds of the place (and of the bridge); data: the address words as they are now."""
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB); lo = (PUSH & ~0xFFFF) - 0x10000            # Sony's insert function is 0x18b6 in front of push()
    u.mem_map(lo, 0x20000); u.mem_write(lo, SO[lo - BASE:][:0x20000])
    div = BASE + 0xD2D000; u.mem_map(div, 0x1000); u.mem_write(div, SO[div - BASE:][:0x1000])           # __aeabi_uidivmod
    for a, n in ((STOP, 0x1000), (STACK - 0x10000, 0x10000), (STUB, 0x1000), (MGR, 0x2000)): u.mem_map(a, n)
    for a, b in code.items():
        if not lo <= a < lo + 0x20000:
            try: u.mem_map(a & ~0xFFF, 0x1000)
            except UcError: pass
        u.mem_write(a, b)
    u.mem_write(MGR, struct.pack("<4I", MGR + 0x100, STUB + 1, STUB + 1, STUB + 1)); u.mem_write(MGR + 0x100, struct.pack("<4I", 1, 2, 3, 4))
    u.mem_write(EV, struct.pack("<2I4B", 0, 0x15010092 if kind else 0x11010092, 0, 1, 0, 0)); u.mem_write(STUB, bytes.fromhex("7047"))      # bx lr
    state = {}

    def step(u, a, n, _):
        if a in (LOCK, UNLOCK, INSERT, COUNT):
            if a == COUNT: u.reg_write(UC_ARM_REG_R0, 7)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR)); return
        b = bytes(u.mem_read(a, 4))
        if n == 4 and b[:2] == b"\xdf\xf8" and b[3] >> 4 == 0xF:            # ldr.w pc, [pc, #n]: the address is data
            t = data.get(((a + 4) & ~3) + (struct.unpack("<H", b[2:])[0] & 0xFFF))
            if t is None: t = 0xDEAD0001
            if t == p["entry"]: state["mod"] = True; u.emu_stop()
            else: u.reg_write(UC_ARM_REG_PC, t)
    u.hook_add(UC_HOOK_CODE, step)
    for k, v in KEEP.items(): u.reg_write(k, v)
    sp = STACK - 0x100
    for r, v in ((UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, STOP | 1), (UC_ARM_REG_R0, MGR), (UC_ARM_REG_R1, EV), (UC_ARM_REG_R2, 1)): u.reg_write(r, v)
    try:
        u.emu_start(PUSH | 1, STOP, count=3000)
        if state.pop("mod", None):                                          # the mod lets the event through: Sony's instructions, then on behind the place
            u.mem_write(p["at"], p["full"]); u.ctl_flush_tb(); u.emu_start(p["at"] | 1, STOP, count=3000)
    except UcError as e:
        return f"dies at {u.reg_read(UC_ARM_REG_PC):08x} ({e})"
    ok = u.reg_read(UC_ARM_REG_PC) & ~1 == STOP and u.reg_read(UC_ARM_REG_SP) == sp and all(u.reg_read(k) == v for k, v in KEEP.items())
    return "" if ok else f"lost at {u.reg_read(UC_ARM_REG_PC):08x}, stack {u.reg_read(UC_ARM_REG_SP) - sp:+d}"


def pictures(mod, k):
    """Every different picture of hook k while the loader switches the mod ON, then OFF: (ON/OFF, code, data)."""
    out, now = {}, ["ON"]

    def seen(s, i, p, what):
        if i != k: return
        lines = [ln for ln in s.lines if ln + 32 > p["at"] and ln < p["at"] + p["n"] + 2] + [ln for ln in s.lines if ln in s.extra]
        for cpu in range(H.NCPU):
            for view, _ in s.views(cpu, lines):
                for d in s.data():
                    b = b"".join(view[ln] for ln in lines); at = lines[0]; first = [ln for ln in lines if ln not in s.extra]
                    site = b"".join(view[ln] for ln in first)[p["at"] - first[0]:][:p["n"] + 2]
                    code = {p["at"]: site}; words = {(p["at"] & ~3) + 4 * j: s.word((p["at"] & ~3) + 4 * j, d) for j in range(5)}
                    for ln in lines:
                        if ln in s.extra: code[ln] = view[ln]; words.update({ln + 4 * j: s.word(ln + 4 * j, d) for j in range(8)})
                    out.setdefault((now[0], tuple(sorted(code.items())), tuple(sorted(words.items()))), what)
    s = H.Sim(mod); s.seen = seen
    s.look("before"); s.call(H.ENABLE); now[0] = "OFF"; s.look("on"); s.call(H.TOGGLE); now[0] = "after OFF"; s.look("after")
    return out


def main(argv):
    H.loader(argv[0]); lab = H.L
    mods = argv[1:] or [lab / "ext/upstream_main/components" / f"{n}.mod" for n in ("RecipeLab", "FilmSims3D")] + \
        [next(lab.glob(f"dev/src/*/build/{n}.mod")) for n in ("ShotLab", "PreCapture")]
    bad = 0; print(f"{argv[0]} ({H.SHA[:8]})")
    for path in mods:
        mod = H.Mod(pathlib.Path(path))
        for k, h in enumerate(mod.hooks):
            if not PUSH <= h["at"] < PUSH + 0x100: continue
            pics = pictures(mod, k); p = dict(h, entry=struct.unpack_from("<I", h["tmpl"], h["fx"])[0] + H.MODVA); n = {}
            for (when, code, words), what in pics.items():
                r = [thread(p, dict(code), dict(words), kind) for kind in (0, 1)]; w = next((x for x in r if x), "")
                a, b, first = n.get(when, (0, 0, "")); n[when] = (a + 1, b + bool(w), first or w)
            bad += sum(v[1] for v in n.values())
            print(f"  {mod.name:12} push+{h['at'] - PUSH:#x}: " + "; ".join(f"{w} {b} of {a} pictures break push()" + (f" (first: {f})" if f else "") for w, (a, b, f) in n.items()))
    print("RESULT", "push() always gets through" if not bad else f"{bad} pictures kill the camera's program"); return bad != 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
