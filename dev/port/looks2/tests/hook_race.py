"""hook_race.py : can a thread ever run a half-written place while the loader switches a mod ON or OFF?

Usage: re_venv/bin/python dev/port/looks2/tests/hook_race.py CORE.bin MOD.mod [MOD.mod ...] [--cpus 2|4] [--broadcast] [-v]
Exit 0 = no broken moment. Runs the loader's own machine code (enable_loaded, toggle) with the mod's real hooks on Sony's real bytes.

What is modelled (worst case, everything the processor's rules allow):
  data            : all processors see the newest word; two stores without a dsb between them may be seen in any order
  instruction side: a processor may run any version of a 32-byte line that main memory held since its last cacheflush of that line. Main memory gets a
                    version when the processor that wrote it cleans it (cacheflush there), or earlier by chance (the line may be thrown out any time)
  cacheflush      : works on the calling processor only (what the loader's author writes); --broadcast: on all of them at once
  threads         : after every single store/flush/system call another thread (a) enters the place at its first instruction, on every processor and with
                    every possible mix of old and new lines; (b) stands at one of Sony's instructions inside the place, stopped there before the
                    switch, and goes on at any later moment. The loader can see (b) in /proc/self/task/N/stat, as on Linux 3.0; the thread leaves
                    after a few looks.
A walk is right when it runs only Sony's instructions, all of them, or when it reaches the mod's entry before any of them.
"""
import itertools, json, os, pathlib, re, struct, sys
import hashlib
from elftools.elf.elffile import ELFFile
import unicorn as uc, unicorn.arm_const as A

L = pathlib.Path.home() / "a7iii-lab"
NCPU, BROADCAST, VERBOSE = 2, False, False


def loader(path):
    """Take this core.bin for the simulations that follow."""
    global CORE, SHA, IMG, ENABLE, TOGGLE, SLOT, REC_SIZE, REC0, VERSION, SIZE, REC, CURED
    CORE = pathlib.Path(path); blob = CORE.read_bytes(); SHA = hashlib.sha256(blob).hexdigest(); IMG = blob[20:]
    if SHA.startswith("3795031f"):                            # the author's, as in the pack
        ENABLE, TOGGLE, SLOT, REC_SIZE, REC0, VERSION, SIZE = 0x1A16, 0x1ADC, None, 0x644, 0x528, 4, 0x14000
    else:
        J = json.loads(CORE.with_suffix(".json").read_text()); assert J["sha256"] == SHA, "core.json belongs to another build"
        ENABLE, TOGGLE, REC_SIZE, REC0, VERSION, SIZE = J["enable_loaded"], J["toggle"], 0x650, 0xB84, 0x4C00007, 0xEC000
        e = ELFFile(open(CORE.with_suffix(".elf"), "rb"))
        SLOT = next(s["st_value"] for s in e.get_section_by_name(".symtab").iter_symbols() if s.name == "core_slot")
    REC, CURED = CTX + REC0, b"/proc/self/task" in blob


BASE, CTX, STOP, STACK, SHIM, MODVA = 0x0D100000, 0x0D200000, 0x0D0F0000, 0x0D0E0000, 0x0D0C0000, 0x0E000000

# the address space of the running program, as the virtual camera printed it (Sony's own libraries and ld.so), and the reference bases of the packs
LIVE = [m.groups() for m in re.finditer(r"([0-9a-f]{8})-([0-9a-f]{8}) (\S{4}) ([0-9a-f]{8}) (\S+ \d+) *(\S*)", (L / "t/soak/hang_maps.txt").read_text())]
LIVE = sorted(set(LIVE), key=lambda r: int(r[0], 16))
MAPS = "".join(f"{a}-{b} {p} {o} {d:<18}{n}\n" for a, b, p, o, d, n in LIVE).encode()
LIVE_BASE = {}
for a, b, p, o, d, n in LIVE:
    if n and int(o, 16) == 0: LIVE_BASE.setdefault(n.split("/")[-1], int(a, 16))


class Mod:
    def __init__(s, path):
        r = path.read_bytes(); m, v, fl, name, csz, fnv, bss, on, off, nh = struct.unpack_from("<III32sIIIIII", r, 0)
        assert r[:4] == b"SMOD" and v == 2, path
        s.name, s.csz, s.bss = path.stem, csz, bss
        s.hooks = []
        libs = LIBS(r)
        for i in range(nh):
            t, n, fx = struct.unpack_from("<IBB", r, 68 + 40 * i)
            lib = next(((lo, k) for lo, hi, k in libs if lo <= t < hi), None)
            assert lib, (path, hex(t), libs)
            live = t - lib[0] + LIVE_BASE[lib[1]]
            orig = r[68 + 40 * i + 8:][:n]; sony = LIBRARY(lib[1])
            if sony is None: page = bytearray(0x2000); page[t & 0xFFF:(t & 0xFFF) + n] = orig; page = bytes(page)    # a library that is not in fw404/lib: only the place itself
            else: page = sony[(t - lib[0]) & ~0xFFF:][:0x2000]
            full = page[(t - lib[0]) & 0xFFF:][:n + 4]
            assert full[:n] == orig, f"{path}: Sony's library holds other bytes at {t:#x}"
            s.hooks.append(dict(ref=t, at=live, n=n, fx=fx, orig=orig, full=full, page=page, tmpl=r[68 + 40 * i + 24:][:n], lib=lib[1]))


def LIBRARY(name, seen={}):
    if name not in seen: seen[name] = next((f.read_bytes() for f in (L / "fw404/lib" / name, L / "fw404/lib2" / name) if f.exists()), None)
    return seen[name]


def LIBS(raw):
    """The libraries of the relocation table: first and last reference address, name."""
    out, at = [], raw.find(b"RLC1")
    for m in re.finditer(rb"[A-Za-z0-9_+-]+\.so[.0-9]*\0", raw[at:] if at > 0 else b""):
        o = at + m.start() - 8; lo, hi = struct.unpack_from("<2I", raw, o)
        if lo < hi and lo % 4096 == 0: out.append((lo, hi, m[0][:-1].decode()))
    return out


def bnd(code):
    """Offsets of the instructions in a piece of Thumb code."""
    o, out = 0, []
    while o < len(code):
        out.append(o); o += 4 if code[o + 1] >= 0xE8 else 2
    return out


class Sim:
    def __init__(s, mod, stand=None, stays=False):
        s.mod, s.stand, s.looks, s.stood, s.stays = mod, stand, 0, stand is not None, stays
        s.bad, s.moments, s.left_short, s.slept = [], 0, 0, 0
        m = s.m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB); m.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A9)
        m.mem_map(BASE, (len(IMG) + 0xFFF) & ~0xFFF); m.mem_write(BASE, IMG)
        m.mem_map(CTX, SIZE); m.mem_map(STOP, 0x1000); m.mem_map(STACK - 0x10000, 0x10000); m.mem_map(SHIM, 0x1000)
        m.mem_map(MODVA, (mod.csz + mod.bss + 0xFFF) & ~0xFFF)
        m.mem_write(CTX, struct.pack("<3I", 0x58544332, VERSION, 1))
        if SLOT is not None:                                  # the loader's own block, found through the shim's page
            m.mem_write(SHIM, struct.pack("<I", SHIM + 0x100)); m.mem_write(SHIM + 0x100, struct.pack("<5I", 0x4853324D, 0, BASE, 1, CTX))
            m.mem_write(BASE + SLOT, struct.pack("<I", SHIM))
        rec = bytearray(REC_SIZE); rec[0:4] = b"Test"; rec[0x8C], rec[0x90], rec[0x91] = 2, len(mod.hooks), 1
        struct.pack_into("<3I", rec, 0x94, mod.csz, mod.bss, MODVA)            # no on()/off(): only the hooks are of interest here
        s.places = []
        for i, h in enumerate(mod.hooks):
            entry = struct.unpack_from("<I", h["tmpl"], h["fx"])[0] + MODVA
            struct.pack_into("<IBB2x16s16s", rec, 0xB4 + 0x28 * i, h["at"], h["n"], h["fx"], h["orig"], h["tmpl"])
            s.places.append(dict(h, entry=entry, inner=bnd(h["orig"])))
            pg = h["at"] & ~0xFFF
            for k in (0, 0x1000):
                try: m.mem_map(pg + k, 0x1000)
                except uc.UcError: continue
                m.mem_write(pg + k, h["page"][k:k + 0x1000])
        m.mem_write(REC, bytes(rec))
        # caches: per line a list of versions; mem = oldest version main memory may hold; ic[cpu] = oldest version that cpu may still run
        s.lines, s.mem, s.ic, s.dirty, s.pend = {}, {}, [dict() for _ in range(NCPU)], {}, []
        for p in s.places:
            for ln in range(p["at"] & ~31, p["at"] + p["n"] + 2, 32): s.watch(ln)
        s.cpu, s.fds, s.nfd, s.log = None, {}, 0x60, b""
        m.hook_add(uc.UC_HOOK_INTR, s.svc); m.hook_add(uc.UC_HOOK_CODE, s.code)
        m.hook_add(uc.UC_HOOK_MEM_WRITE, s.write)

    # ---- caches
    def watch(s, ln):
        if ln in s.lines: return
        s.lines[ln] = [bytes(s.m.mem_read(ln, 32))]; s.mem[ln] = 0; s.dirty[ln] = set()
        for c in s.ic: c[ln] = 0

    def write(s, m, acc, addr, size, val, _):
        m.reg_write(A.UC_ARM_REG_CPSR, m.reg_read(A.UC_ARM_REG_CPSR) & ~0x0600FC00)      # Unicorn 2.1.4: a store in an IT block with this hook leaves the condition on for the next block too
        ln = addr & ~31
        if ln not in s.lines: return
        b = bytearray(s.lines[ln][-1]); o = addr & 31; b[o:o + size] = (val & (1 << 8 * size) - 1).to_bytes(size, "little")
        s.lines[ln].append(bytes(b)); s.dirty[ln] = set(range(NCPU)) if s.cpu is None else {s.cpu}
        s.pend.append((addr, size, bytes(s.lines[ln][-2][o:o + size])))
        s.later = True                                        # look after the store has happened

    def flush(s, beg, end):
        for ln in s.lines:
            if not (beg & ~0xFFF) <= ln < ((end + 0xFFF) & ~0xFFF): continue
            who = range(NCPU) if BROADCAST else [s.cpu] if s.cpu is not None else []
            s.dirty[ln] -= set(who)
            if not s.dirty[ln] or BROADCAST: s.mem[ln] = len(s.lines[ln]) - 1
            for c in who: s.ic[c][ln] = max(s.ic[c][ln], s.mem[ln])

    # ---- the walks
    def views(s, cpu, lines):
        for pick in itertools.product(*[range(s.ic[cpu][ln], len(s.lines[ln])) for ln in lines]):
            seen, key = {}, dict(zip(lines, pick))
            yield {ln: s.lines[ln][v] for ln, v in key.items()}, key

    def data(s):
        """Every way the last stores without a dsb between them may look to another processor."""
        for keep in itertools.product((0, 1), repeat=max(0, len(s.pend) - 1)):
            d = {}
            for (a, n, old), k in zip(s.pend[:-1], keep):
                if not k:
                    for i in range(n): d.setdefault(a + i, old[i])
            yield d

    def word(s, a, d): return int.from_bytes(bytes(d.get(a + i, s.m.mem_read(a + i, 1)[0]) for i in range(4)), "little")

    def walk(s, p, start, view, d):
        """None = right, else what goes wrong. start = offset of the thread in the place."""
        f16 = lambda a: int.from_bytes(view[a & ~31][a & 31:(a & 31) + 2], "little")
        pc, stock, began = p["at"] + start, start > 0 and start in p["inner"], start
        for _ in range(12):
            o = pc - p["at"]
            if 0 <= o < p["n"]:
                h1 = f16(pc); size = 4 if h1 >> 11 >= 0x1D else 2
                if o + size > p["n"] + 2: return f"runs out at +{o}"
                h2 = f16(pc + 2) if size == 4 and ((pc + 2) & ~31) in view else 0
                raw = struct.pack("<2H", h1, h2)[:size]
                if o in p["inner"] and raw == p["full"][o:o + size] and (stock or o == 0): stock = True; pc += size; continue
                if size == 2 and h1 == 0xBF00 and not stock: pc += 2; continue
                if h1 == 0xF8DF and h2 >> 12 == 0xF and not stock:
                    t = s.word(((pc + 4) & ~3) + (h2 & 0xFFF), d); return None if t == p["entry"] else f"jumps to {t:#010x}"
                if h1 >> 11 == 0x1E and h2 & 0xD000 == 0x9000 and not stock:
                    S = h1 >> 10 & 1; I1 = 1 ^ (h2 >> 13 & 1) ^ S; I2 = 1 ^ (h2 >> 11 & 1) ^ S
                    off = (S << 24 | I1 << 23 | I2 << 22 | (h1 & 0x3FF) << 12 | (h2 & 0x7FF) << 1) - (S << 25); t = pc + 4 + off
                    if t & ~31 not in view: return f"short jump to {t:#x}"
                    w = struct.unpack("<I", view[t & ~31][t & 31:(t & 31) + 4])[0]
                    if w != 0xF000F8DF: return f"bridge holds {w:#x}"
                    t = s.word(t + 4, d); return None if t == p["entry"] else f"bridge to {t:#010x}"
                return f"runs {raw.hex()} at +{o}" + (" after Sony's first instructions" if stock else "")
            return None if stock or began == p["n"] else "falls through"
        return "loops"

    def look(s, what):
        s.moments += 1
        for i, p in enumerate(s.places):
            if s.seen: s.seen(s, i, p, what)
            lines = [ln for ln in s.lines if ln + 32 > p["at"] and ln < p["at"] + p["n"] + 2] + [ln for ln in s.lines if ln in s.extra]
            starts = [("arrives", 0)]
            if s.stand and s.stand[0] == i and s.stood: starts.append(("stood", s.stand[1]))
            for who, st in starts:
                hit = None
                for cpu in range(NCPU):
                    for view, key in s.views(cpu, lines):
                        for d in s.data():
                            r = s.walk(p, st, view, d)
                            if r and not hit: hit = f"cpu {cpu}: {r}"
                    if hit: break
                if hit: s.bad.append((s.moments, what, i, who, st, hit))

    # ---- the loader runs
    extra, later, seen = frozenset(), False, None

    def code(s, m, pc, size, _):
        if s.later: s.later = False; s.look("store")
        if size == 4 and bytes(m.mem_read(pc, 4)) == b"\xbf\xf3\x4f\x8f" and s.pend: s.pend = []; s.look("dsb")

    def svc(s, m, no, _):
        if s.later: s.later = False; s.look("store")
        r = [m.reg_read(getattr(A, f"UC_ARM_REG_R{i}")) for i in range(8)]; n, out = r[7], 0
        cstr = lambda a: bytes(m.mem_read(a, 64)).split(b"\0")[0].decode()
        if n == 0xF0002: s.pend = []; s.flush(r[0], r[1]); s.look("flush")
        elif n == 241:
            mask = struct.unpack("<I", m.mem_read(r[2], 4))[0]; ok = [c for c in range(NCPU) if mask >> c & 1]
            if not ok: out = -22
            else: s.cpu = ok[0] if len(ok) == 1 else None; s.look("moved")
        elif n == 242: m.mem_write(r[2], struct.pack("<I", (1 << NCPU) - 1)); out = 4
        elif n == 5:
            p = cstr(r[0]); f = None
            if p == "/proc/self/maps": f = MAPS
            elif p == "/proc/self/task": f = "dir"
            elif p.startswith("/proc/self/task/"): f = s.stat(int(p.split("/")[4]))
            elif "mod_loader.log" in p: f = b""
            if f is None: out = -2
            else: s.fds[s.nfd] = [f, 0]; out = s.nfd; s.nfd += 1
        elif n == 3:
            f = s.fds[r[0]]; d = f[0][f[1]:f[1] + r[2]]; m.mem_write(r[1], d); f[1] += len(d); out = len(d)
        elif n == 217:
            f = s.fds[r[0]]; b = b""
            if not f[1]:
                for k, nm in enumerate((".", "..", "1201", "1202", "1207")):
                    e = nm.encode() + b"\0"; rl = (19 + len(e) + 7) & ~7; b += struct.pack("<QqHB", k + 1, k + 1, rl, 4) + e + bytes(rl - 19 - len(e))
                f[1] = 1; m.mem_write(r[1], b)
            out = len(b)
        elif n == 4: s.log += bytes(m.mem_read(r[1], r[2])); out = r[2]
        elif n == 192:
            assert r[3] & 0x10 and r[0], "only the bridge page is expected"
            row = next(x for x in LIVE if int(x[0], 16) <= r[0] < int(x[1], 16)); assert row[2] == "---p" and "/" in row[5], row
            try: m.mem_unmap(r[0], 0x1000)                    # a small library: the page behind the place, mapped above, is the hole itself
            except uc.UcError: pass
            m.mem_map(r[0], 0x1000); s.new_page(r[0]); out = r[0]
        elif n == 162: s.slept += struct.unpack("<2I", m.mem_read(r[0], 8))[1] // 1000000
        elif n not in (6, 19, 125, 91): raise AssertionError(f"system call {n}")
        m.reg_write(A.UC_ARM_REG_R0, out & 0xFFFFFFFF)

    def new_page(s, pg):
        s.extra = s.extra | frozenset(range(pg, pg + 32 * 5, 32))       # the lines that the bridges of one mod can use; a mod may need a page near each of its libraries
        for ln in s.extra: s.watch(ln)

    def stat(s, tid):
        pc = 0x40001234
        if tid == 1201: pc = s.m.reg_read(A.UC_ARM_REG_PC)
        if tid == 1207 and s.stand:
            s.looks += 1
            if s.looks > 3 and not s.stays: s.stood = False                   # it was given the processor again and is out
            if s.stood: pc = s.places[s.stand[0]]["at"] + s.stand[1]
        if tid not in (1201, 1202, 1207): return None
        return (f"{tid} (Ev) disp) S 1 1 1 0 -1 4194368 10 0 0 0 5 6 0 0 20 0 3 0 1234 99999744 5000 4294967295 32768 40000 3200000000 3100000000 {pc} "
                f"0 0 4096 1 0 0 0 17 0 0 0 0 0 0\n").encode()

    def call(s, fn):
        m = s.m; m.reg_write(A.UC_ARM_REG_R0, REC); m.reg_write(A.UC_ARM_REG_SP, STACK - 0x100); m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        m.emu_start(BASE + fn | 1, STOP); 
        if s.later: s.later = False; s.look("store")

    def bytes_at(s, p): return bytes(s.m.mem_read(p["at"], p["n"]))


def run(mod, stand=None, stays=False):
    s = Sim(mod, stand, stays); rep = {}
    s.look("before"); assert not s.bad, s.bad[:2]
    s.call(ENABLE); rep["ON"] = (s.moments, s.bad); on = s.m.mem_read(REC + 0x8D, 1)[0]
    s.final = "jump" if all(s.bytes_at(p) == bytes(jump(p)) for p in s.places) else "Sony's" if all(s.bytes_at(p) == p["orig"] for p in s.places) else "short"
    assert s.final == "jump" or stays, f"after ON: {s.final}"
    s.moments, s.bad = 0, []; s.look("after ON"); rep["while ON"] = (1, s.bad)
    s.moments, s.bad = 0, []
    if on: s.call(TOGGLE)
    else: assert s.final == "Sony's" and not s.m.mem_read(REC + 0x8E, 1)[0], "refused, but not clean"
    rep["OFF"] = (s.moments, s.bad)
    assert all(s.bytes_at(p) == p["orig"] for p in s.places) and s.m.mem_read(REC + 0x8D, 1)[0] == 0, "after OFF Sony's bytes are not back"
    s.moments, s.bad = 0, []; s.look("after OFF"); rep["after OFF"] = (1, s.bad); return rep, s


def jump(p):
    b = bytearray(p["tmpl"]); struct.pack_into("<I", b, p["fx"], p["entry"]); return b


def main(argv):
    global NCPU, BROADCAST, VERBOSE
    if "--cpus" in argv: k = argv.index("--cpus"); NCPU = int(argv[k + 1]); del argv[k:k + 2]
    BROADCAST, VERBOSE = "--broadcast" in argv, "-v" in argv
    files = [a for a in argv if not a.startswith("-")]; loader(files[0]); mods = [pathlib.Path(a) for a in files[1:]]
    tot = 0
    print(f"{CORE} ({SHA[:8]}), {NCPU} processors, cacheflush on {'all at once' if BROADCAST else 'the calling one only'}")
    for path in mods:
        mod = Mod(path)
        if not mod.hooks: print(f"  {mod.name:14} no hook written by the loader"); continue
        rep, s = run(mod); line = []
        for k in ("ON", "while ON", "OFF", "after OFF"):
            n, bad = rep[k]; m = len({b[0] for b in bad}); tot += m; line.append(f"{k} {m}/{n}" if n > 1 else f"{k} {'BROKEN' if m else 'fine'}")
            for b in (bad[:3] if VERBOSE else []): print(f"        {k}: moment {b[0]} ({b[1]}), place {b[2] + 1}: {b[5]}")
        where = " ".join(f"{h['ref']:08x}{'' if h['ref'] % 4 == 0 else '(2)'}" for h in mod.hooks)
        # threads that stand inside when ON begins
        inside = broken = 0; asleep = []; stays_too = CURED
        for i, h in enumerate(mod.hooks):
            for o in bnd(h["orig"])[1:]:
                r2, s2 = run(mod, (i, o)); inside += 1; st = [b for k in ("ON", "OFF") for b in r2[k][1] if b[3] == "stood"]; broken += bool(st)
                if st and VERBOSE: print(f"        stood at +{o} of place {i + 1}: {st[0][5]}")
                if stays_too:                                      # the thread sleeps there for good
                    r3, s3 = run(mod, (i, o), True); st = [b for k in r3 for b in r3[k][1] if b[3] == "stood"]; asleep.append((i + 1, o, s3.final, len(st))); broken += bool(st)
        tot += broken
        print(f"  {mod.name:14} broken moments: {', '.join(line)}; threads standing inside at ON: {broken} of {inside} go wrong; {where}; log {s.log.decode().split()[::2]}")
        if asleep: print(f"  {'':14} asleep there for good (place, +offset, what the place holds after ON, wrong moments): {asleep}")
    print("RESULT", "no broken moment" if not tot else f"{tot} broken moments")
    return tot != 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
