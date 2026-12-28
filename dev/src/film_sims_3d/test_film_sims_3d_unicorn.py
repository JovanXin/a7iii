#!/usr/bin/env python3
"""Dual-side Unicorn ARMv7 end-to-end test: FilmSims3D.mod + A7 III 4.04 LIRO 3D LUT hook."""
import os
import pathlib
import re
import struct
import sys
import types
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_INTR, UC_HOOK_CODE
from unicorn import arm_const as ac
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
    UC_ARM_REG_R7, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "mod_common"))
import banner_lock  # noqa: E402
import banner_text  # noqa: E402
from core_sim import CoreSim  # noqa: E402

MOD_PATH = pathlib.Path(os.environ.get("MOD_PATH",   # MOD_PATH=.../components/experimental/FilmSims3D.mod for the experimental build
    "/Users/lovewaveph/Movies/Sony-A7III-10bit-Research/mods_menu_custom/components/FilmSims3D.mod"))

MOD_BASE  = 0x50000000
STACK_TOP = 0x50400000
OSD_A_VA  = 0x51000000
OSD_B_VA  = 0x51100000
OSD_SIZE  = 0x00096000
LR_SENT   = 0x503ff000

# A7 III 4.04 av-cam RTOS VMA = PA + 0x60000000
PA_BASE   = 0x04720000
PA_SIZE   = 0x001E0000  # covers 0x04720000..0x04900000 (VTable A/B, EC_DIR, SHM, CODE, page-map survey range)
VA_OFF    = 0x60000000
GAMMA31_PA = 0x03E7D90C  # av-cam EC record 31, the S-Log3 movie gamma (Arri Curves swaps its 96 x u16)
EFFECT_PA  = 0x045FF860  # av-cam's picture_effect word (0 = Off), written by Sony's own menu

def gamma_table(name):
    """A gamma table of the Arri Curves mod: AC_STOCK = the camera's own record 31, AC_ARRI = one of the mod's."""
    txt = (HERE.parent / "arri_curves" / "arri_curves_tables.h").read_text()
    v = [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", re.search(name + r"\[[^\]]*\]\s*=\s*\{([^}]*)\}", txt).group(1))]
    assert len(v) == 96, name
    return struct.pack("<96H", *v)

def fnv1a(data):
    h = 0x811c9dc5
    for x in data:
        h = ((h ^ x) * 0x01000193) & 0xffffffff
    return h

def main():
    raw = MOD_PATH.read_bytes()
    magic, ver, flags, name, csz, fnv, bss, on_off, off_off, nh = struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444f4d53 and ver == 2
    assert (flags & 4) and (flags & 16)
    assert name.split(b"\x00")[0] == b"Film Sims 3D"
    code = bytearray(raw[68 + nh * 40 : 68 + nh * 40 + csz])

    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mu.mem_map(MOD_BASE, 0x100000)
    mu.mem_map(STACK_TOP - 0x10000, 0x10000)
    mu.mem_map(OSD_A_VA, 0x100000)
    mu.mem_map(OSD_B_VA, 0x100000)
    MOVIE_VA = 0x53000000
    mu.mem_map(MOVIE_VA, 0x100000)
    # Own /dev/mem OSD maps (stability pack 2026-12-09): mmap2(/dev/mem, PA of a plane) -> that plane's VA here
    DEVMEM_OSD = {0x22a80000: OSD_A_VA, 0x22b16000: OSD_B_VA, 0xfe33a000: MOVIE_VA}
    # Map A7 III physical RAM window directly at PA (for /dev/mem mmap) AND at VA (for LIRO execution)
    mu.mem_map(PA_BASE, PA_SIZE)
    mu.mem_map(PA_BASE + VA_OFF, PA_SIZE)
    # Mock libObj.so GPU / GraphicsEngine pages (ref VAs, since this harness runs code unrelocated)
    GFXENG_VA, CANVAS_VA = 0x54000000, 0x54010000
    mu.mem_map(GFXENG_VA, 0x1000)
    mu.mem_map(CANVAS_VA, 0x1000)
    for pg in (0x068a1000, 0x068cd000, 0x068d1000, 0x068d2000, 0x06ad2000):
        mu.mem_map(pg, 0x1000)
    gpu_events = []
    def gpu_hook(uc, addr, sz, ud):
        r0, r1, r2, r3 = (uc.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        if addr == 0x068a1078:
            uc.reg_write(UC_ARM_REG_R0, GFXENG_VA)
        elif addr == 0x068cdfb0:
            uc.reg_write(UC_ARM_REG_R0, CANVAS_VA)
        elif addr == 0x068d1fb4:
            gpu_events.append(("scissor", r0, r1, r2, r3))
        elif addr == 0x068d20e8:
            gpu_events.append(("begin", r0))
        elif addr == 0x068d211e:
            gpu_events.append(("end",))
        elif addr == 0x06ad2344:
            col = tuple(uc.mem_read(r1, 4))
            rect = struct.unpack("<hhhh", uc.mem_read(r2, 8))
            gpu_events.append(("rect", col, rect))
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    for fn_a in (0x068a1078, 0x068cdfb0, 0x068d1fb4, 0x068d20e8, 0x068d211e, 0x06ad2344):
        mu.hook_add(UC_HOOK_CODE, gpu_hook, begin=fn_a, end=fn_a + 1)
    # Mock stock av-cam functions & coord_out/param2
    mu.mem_map(0x63b00000, 0x300000)
    mu.mem_map(0x65000000, 0x10000)
    mu.mem_map(0x05000000, 0x10000)   # PA view of the mock coord (read by the OFF diagnostics)

    mu.mem_write(MOD_BASE, bytes(code))

    # What the checks before a look read (2026-12-23): the S-Log3 movie gamma, EventManager::push, Sony's Picture Effect
    mu.mem_map(GAMMA31_PA & ~0xfff, 0x1000)
    mu.mem_write(GAMMA31_PA, gamma_table("AC_STOCK"))
    PUSH = 0x06b23f88
    PUSH_HEAD = bytes.fromhex("2de9f04184b0044602af08460d461646fff76cff0128804601d0032836d12046")
    mu.mem_map(0x06b20000, 0x10000)
    mu.mem_write(PUSH, PUSH_HEAD)
    mu.mem_map(EFFECT_PA & ~0xfff, 0x1000)
    mu.mem_map((EFFECT_PA & ~0xfff) + VA_OFF, 0x1000)

    def set_effect(v):
        for a in (EFFECT_PA, EFFECT_PA + VA_OFF):
            mu.mem_write(a, struct.pack("<I", v))

    # Populate stock A7 III 4.04 VTable A, VTable B, EC_DIR in PA
    mu.mem_write(0x04725618, struct.pack("<8I",
        0x63b0d455, 0x63d99b3d, 0x63d99b07, 0x63d99ae9,
        0x63d99bbb, 0x63d99a97, 0x63d99a1f, 0x63d999fd))
    mu.mem_write(0x04725638, struct.pack("<24I",
        0x63d9a40f, 0x63d9a3a3, 0x63d9a34f, 0x63d9a2fb,
        0x63d9a293, 0x63d9a293, 0x63b0d9dd, 0x63d9a293,
        0x63d9a26d, 0x63d9a26d, 0x63b0da15, 0x63d9a1ad,
        0x63ae1065, 0x63d91c29, 0x63d91c39, 0x63d91c3b,
        0x63d9a22d, 0x63d9a211, 0x63b0da15, 0x63d9a2fb,
        0x63d9a175, 0x63d9a293, 0x63d9a177, 0x00000000))
    mu.mem_write(0x047293a0, struct.pack("<2I", 0x63e7f708, 0x63e84dfc))
    # Put Thumb `bx lr` at stock live_0 (0x63d9a34e)
    mu.mem_write(0x63d9a34e, b"\x70\x47")

    maps_bytes = (
        f"{OSD_A_VA:08x}-{OSD_A_VA+OSD_SIZE:08x} rw-s 22a80000 00:05 9 /dev/stream\n"
        f"{OSD_B_VA:08x}-{OSD_B_VA+OSD_SIZE:08x} rw-s 22b16000 00:05 9 /dev/stream\n"
    ).encode()
    maps_pos = [0]
    LOGW = []      # bytes written to /tmp_bt/mods/film_sims_3d.log
    MMAPS = []     # (pa, prot) of every /dev/mem mmap2
    LIVE = {}      # (address, length) -> how many maps of it are open right now
    OPENED = []    # /dev/stream opens (path, flags)
    RL_PE = [None] # content of /tmp_bt/mods/rl_pe (None = no file)

    def on_svc(uc, intno, user_data):
        nr = uc.reg_read(UC_ARM_REG_R7)
        if nr == 5:  # open
            p = uc.mem_read(uc.reg_read(UC_ARM_REG_R0), 64).split(b"\x00")[0].decode()
            if p == "/proc/self/maps":
                maps_pos[0] = 0
                uc.reg_write(UC_ARM_REG_R0, 10)
            elif p == "/dev/mem":
                uc.reg_write(UC_ARM_REG_R0, 20)
            elif p == "/tmp_bt/mods/rl_pe":
                uc.reg_write(UC_ARM_REG_R0, 32 if RL_PE[0] is not None else (-2) & 0xffffffff)
            elif p == "/dev/stream":
                OPENED.append((p, uc.reg_read(UC_ARM_REG_R1)))
                uc.reg_write(UC_ARM_REG_R0, 21)
            else:
                uc.reg_write(UC_ARM_REG_R0, 30)
        elif nr == 3:  # read
            fd = uc.reg_read(UC_ARM_REG_R0)
            buf = uc.reg_read(UC_ARM_REG_R1)
            cnt = uc.reg_read(UC_ARM_REG_R2)
            if fd == 32:
                uc.mem_write(buf, RL_PE[0][:1])
                uc.reg_write(UC_ARM_REG_R0, 1)
            elif fd == 10:
                chunk = maps_bytes[maps_pos[0] : maps_pos[0] + cnt]
                maps_pos[0] += len(chunk)
                uc.mem_write(buf, chunk)
                uc.reg_write(UC_ARM_REG_R0, len(chunk))
            else:
                uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 192:  # mmap2
            pgoff = uc.reg_read(UC_ARM_REG_R5)
            pa = pgoff << 12
            MMAPS.append((pa, uc.reg_read(UC_ARM_REG_R2)))
            fd = uc.reg_read(UC_ARM_REG_R4)
            if pa in (0x22a80000, 0x22b16000):
                assert fd == 21, f"photo plane {pa:#x} must be mapped from /dev/stream (fd {fd})"
            elif pa >= 0xfe000000:
                assert fd == 20, "movie plane from /dev/mem"
            uc.reg_write(UC_ARM_REG_R0, DEVMEM_OSD.get(pa, pa))
            if pa < 0x20000000:          # the camera's memory; the mod keeps its views of the screen planes on purpose
                k = (pa, uc.reg_read(UC_ARM_REG_R1)); LIVE[k] = LIVE.get(k, 0) + 1
        elif nr in (4, 6, 91):  # write, close, munmap
            if nr == 4 and uc.reg_read(UC_ARM_REG_R0) == 30:
                LOGW.append(bytes(uc.mem_read(uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R2))))
            if nr == 91:
                k = (uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1))
                assert LIVE.get(k, 0) > 0, f"munmap of something that is not mapped: {k[0]:#x} + {k[1]:#x}"
                LIVE[k] -= 1
            uc.reg_write(UC_ARM_REG_R0, uc.reg_read(UC_ARM_REG_R2) if nr == 4 else 0)
        else:
            uc.reg_write(UC_ARM_REG_R0, 0)


    # Syscalls of the banner keeper: clone (120), anonymous mmap2 (192, fd=-1), sigprocmask (175),
    # nanosleep (162). clone() returns a fake tid; the test runs the keeper body itself (step K).
    KSTACK = 0x66000000
    mu.mem_map(KSTACK, 0x10000)
    kev = {"clone": [], "sleep": 0, "sigmask": [], "on_sleep": None}

    OSD_GONE = set()          # OSD VAs the "camera" has unmapped (movie round trip)
    OSD_EXTRA = []            # OSD VAs it mapped instead
    LOADER = []               # the real core.bin with a record of this mod (step AL)
    CLOCK = [0]               # CLOCK_MONOTONIC in ms (step L)

    def keeper_svc(uc):
        nr = uc.reg_read(UC_ARM_REG_R7)
        if nr == 144:  # msync: 0 if the whole range is a live OSD map, else -ENOMEM
            lo, ln = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
            ok = any(b not in OSD_GONE and b <= lo and lo + ln <= b + 0x100000
                     for b in [OSD_A_VA, OSD_B_VA] + OSD_EXTRA)
            ok = ok or any(c.REC & ~0xfff <= lo and lo + ln <= c.REC + 0x1000 for c in LOADER)
            uc.reg_write(UC_ARM_REG_R0, 0 if ok else (-12) & 0xffffffff)
            return True
        if nr == 263:  # clock_gettime
            ms = CLOCK[0] & 0xffffffffffff
            uc.mem_write(uc.reg_read(UC_ARM_REG_R1), struct.pack("<2I", ms // 1000, ms % 1000 * 1000000))
            uc.reg_write(UC_ARM_REG_R0, 0)
            return True
        if nr == 120:
            kev["clone"].append((uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R4)))
            uc.reg_write(UC_ARM_REG_R0, 4242)
            return True
        if nr == 192 and uc.reg_read(UC_ARM_REG_R4) == 0xFFFFFFFF:
            uc.reg_write(UC_ARM_REG_R0, KSTACK)
            return True
        if nr == 175:
            kev["sigmask"].append((uc.reg_read(UC_ARM_REG_R0), bytes(uc.mem_read(uc.reg_read(UC_ARM_REG_R1), 8)),
                                   uc.reg_read(UC_ARM_REG_R3)))
            uc.reg_write(UC_ARM_REG_R0, 0)
            return True
        if nr == 162:
            kev["sleep"] += 1
            if kev["on_sleep"]:
                kev["on_sleep"]()
            uc.reg_write(UC_ARM_REG_R0, 0)
            return True
        return False

    def loader_svc(uc):
        if not (LOADER and LOADER[0].owns(uc.reg_read(UC_ARM_REG_PC))):
            return False
        LOADER[0].svc(uc)
        return True

    mu.hook_add(UC_HOOK_INTR, lambda uc, i, u: loader_svc(uc) or keeper_svc(uc) or on_svc(uc, i, u))

    def sync_pa_to_va():
        mu.mem_write(PA_BASE + VA_OFF, bytes(mu.mem_read(PA_BASE, PA_SIZE)))

    def sync_va_to_pa():
        mu.mem_write(PA_BASE, bytes(mu.mem_read(PA_BASE + VA_OFF, PA_SIZE)))

    def call_thumb(entry, r0=0, r1=0, r2=0):
        mu.reg_write(UC_ARM_REG_SP, STACK_TOP)
        mu.reg_write(UC_ARM_REG_LR, LR_SENT | 1)
        mu.reg_write(UC_ARM_REG_R0, r0)
        mu.reg_write(UC_ARM_REG_R1, r1)
        mu.reg_write(UC_ARM_REG_R2, r2)
        mu.reg_write(UC_ARM_REG_R4, 0)      # on(): no loader record
        mu.emu_start(entry | 1, LR_SENT)

    screen = banner_lock.SonyScreen(mu, 0x062c0000, call_thumb)

    STOCK_PA = {a: bytes(mu.mem_read(a, n)) for a, n in ((0x04725618, 32), (0x04725638, 96), (0x047293a0, 288))}
    # The kit window must be checked, never assumed free: it starts all zero here.
    assert bytes(mu.mem_read(0x04860000, 0x8000)) == bytes(0x8000)

    # 1. Launch FilmSims3D (fs3d_life(1)) -> installs LIRO hook & activates ClassicChrome (idx=16)
    call_thumb(MOD_BASE + on_off, 1)
    sync_pa_to_va()

    shm_magic, proto, mode, active_bank, gen = struct.unpack("<5I", mu.mem_read(0x64860000, 20))
    print(f"SHM after fs3d_life(1): magic={shm_magic:#x} mode={mode} bank={active_bank} gen={gen}")
    assert shm_magic == 0x5A50434C and mode == 1 and active_bank == 1 and gen == 1

    # Verify VTable A[0] and VTable B[2] were patched into 0x64864xxx
    vt_a0 = struct.unpack("<I", mu.mem_read(0x64725618, 4))[0]
    vt_b2 = struct.unpack("<I", mu.mem_read(0x64725638 + 8, 4))[0]
    print(f"Patched VTable A[0]={vt_a0:#x}, VTable B[2]={vt_b2:#x}")
    assert 0x64864000 <= vt_a0 < 0x64865000 and 0x64864000 <= vt_b2 < 0x64865000

    # Verify OSD banner drawn
    osd_a_nz = sum(1 for x in struct.unpack(f"<{OSD_SIZE//2}H", mu.mem_read(OSD_A_VA, OSD_SIZE)) if x != 0)
    print(f"OSD_A non-zero px={osd_a_nz}")
    assert osd_a_nz == 580 * 28
    assert OPENED == [] and not any(pa in (0x22a80000, 0x22b16000) for pa, _ in MMAPS), "photo: camera's own views"

    # 2. Execute the actual A7 III LIRO thunk (vt_b2) in RTOS VA space!
    PARAM2    = 0x65000000
    P58       = 0x65001000
    AUX       = 0x65002000
    COORD_OUT = 0x65003000
    mu.mem_write(PARAM2 + 0x58, struct.pack("<I", P58))
    mu.mem_write(P58, struct.pack("<I", AUX))
    mu.mem_write(PARAM2 + 0x64, struct.pack("<I", COORD_OUT))
    # Stock identity 3x3 Q10 matrix at coord_out + 0x50
    mu.mem_write(COORD_OUT + 0x50, struct.pack("<9h", 1024, 0, 0, 0, 1024, 0, 0, 0, 1024))
    # Firmware ("stock") LUT state and coef8 in the coord, as the camera leaves them
    STOCK_COEF = (10, -20, 30, -40, 50, 60, 70, 80)
    mu.mem_write(COORD_OUT + 0x0C, bytes([0, 0x11, 0x12, 2, 0]))          # lut_en, blend y/c, mode, bypass_hi
    mu.mem_write(COORD_OUT + 0x14, struct.pack("<I", 0x63c00000))           # stock LUT table
    mu.mem_write(COORD_OUT + 0x18, b"\x00")
    mu.mem_write(COORD_OUT + 0x36, struct.pack("<8h", *STOCK_COEF))

    def coord_state():
        return (bytes(mu.mem_read(COORD_OUT + 0x0C, 5)), struct.unpack("<I", mu.mem_read(COORD_OUT + 0x14, 4))[0],
                struct.unpack("<8h", mu.mem_read(COORD_OUT + 0x36, 16)), struct.unpack("<9h", mu.mem_read(COORD_OUT + 0x50, 18)))

    call_thumb(vt_b2, 0, PARAM2)
    lut_en = mu.mem_read(COORD_OUT + 0x0C, 1)[0]
    lut_ptr = struct.unpack("<I", mu.mem_read(COORD_OUT + 0x14, 4))[0]
    mat_out = struct.unpack("<9h", mu.mem_read(COORD_OUT + 0x50, 18))
    aux_out = struct.unpack("<9h", mu.mem_read(AUX + 0xAE, 18))
    ec0_new = struct.unpack("<I", mu.mem_read(0x647293a0, 4))[0]
    ec0_bit_depth = struct.unpack("<H", mu.mem_read(ec0_new + 105 * 2, 2))[0]
    print(f"After LIRO thunk_live_0 (ACTIVE):")
    print(f"  lut_en={lut_en}, lut_ptr={lut_ptr:#x}, ec_dir[0]={ec0_new:#x} (bit_depth={ec0_bit_depth})")
    print(f"  mat_out[0..2]={mat_out[:3]}, aux_out[0..2]={aux_out[:3]}")
    assert lut_en == 1 and 0x64860000 <= lut_ptr < 0x64864000
    assert 0x64860000 <= ec0_new < 0x64864000 and ec0_bit_depth == 7
    assert mat_out == aux_out and mat_out[0] != 1024

    # 3. Switch OFF (fs3d_life(0)) -> BYPASS, run thunk_live_0 -> verify stock EC_DIR restored!
    mu.mem_write(COORD_OUT + 0x18, b"\x00")   # the LUT driver consumed the look's reload request
    sync_va_to_pa()
    left_open = lambda: {f"{a:#x}+{n:#x}": c for (a, n), c in LIVE.items() if c}
    assert len(left_open()) == 2, f"while ON: the kit window and the page with the colour tables: {left_open()}"
    call_thumb(MOD_BASE + off_off, 0)
    assert not left_open(), f"OFF gives every map of the camera's memory back: {left_open()}"
    sync_pa_to_va()
    call_thumb(vt_b2, 0, PARAM2)
    ec0_restored = struct.unpack("<I", mu.mem_read(0x647293a0, 4))[0]
    print(f"After fs3d_life(0) + thunk_live_0 (BYPASS): ec_dir[0]={ec0_restored:#x}")
    assert ec0_restored == 0x63e7f708, f"Expected stock EC_DIR[0] 0x63e7f708, got {ec0_restored:#x}"
    IDENT = (1024, 0, 0, 0, 1024, 0, 0, 0, 1024)
    st_ = coord_state()
    assert st_ == (bytes([0, 0x11, 0x12, 2, 0]), 0x63c00000, STOCK_COEF, IDENT), f"OFF restores stock colour: {st_}"
    assert mu.mem_read(COORD_OUT + 0x18, 1)[0] == 0, "no LUT reload when the stock LUT is disabled"
    assert struct.unpack("<9h", mu.mem_read(AUX + 0xAE, 18)) == IDENT, "aux matrix restored too"
    for _ in range(2):
        call_thumb(vt_b2, 0, PARAM2)
    mu.mem_write(COORD_OUT + 0x36, struct.pack("<8h", *([7] * 8)))           # firmware writes later
    call_thumb(vt_b2, 0, PARAM2)
    assert struct.unpack("<8h", mu.mem_read(COORD_OUT + 0x36, 16)) == (7,) * 8, "restore stops after 3 calls"
    print("OFF writes the saved stock LUT/coef/matrix back for 3 calls, then leaves the coord alone: OK")

    # 3b. Firmware rewrites the coord while a look is on (setting change): that becomes the new stock
    mu.mem_write(COORD_OUT + 0x36, struct.pack("<8h", *STOCK_COEF))
    sync_va_to_pa()
    call_thumb(MOD_BASE + on_off, 1)
    sync_pa_to_va()
    call_thumb(vt_b2, 0, PARAM2)                                              # look applied
    assert coord_state()[0][0] == 1, "look active again"
    FW2 = (1, 2, 3, 4, 5, 6, 7, 8)
    mu.mem_write(COORD_OUT + 0x36, struct.pack("<8h", *FW2))                 # firmware rewrites coef8
    mu.mem_write(COORD_OUT + 0x0C, bytes([1, 0x21, 0x22, 3, 0]))
    mu.mem_write(COORD_OUT + 0x14, struct.pack("<I", 0x63c10000))            # and its own LUT
    call_thumb(vt_b2, 0, PARAM2)
    sync_va_to_pa()
    call_thumb(MOD_BASE + off_off, 0)
    sync_pa_to_va()
    mu.mem_write(COORD_OUT + 0x18, b"\x00")
    call_thumb(vt_b2, 0, PARAM2)
    st_ = coord_state()
    assert st_ == (bytes([1, 0x21, 0x22, 3, 0]), 0x63c10000, FW2, IDENT), f"refreshed stock restored: {st_}"
    assert mu.mem_read(COORD_OUT + 0x18, 1)[0] == 1, "enabled stock LUT is reloaded"
    for _ in range(2):
        call_thumb(vt_b2, 0, PARAM2)
    print("Stock refreshed when the firmware rewrites the coord under a look: OK")

    # 4. Key handling with the A7 III 4.04 event IDs (d-pad 0x62..0xa2, MENU 0x112; core post 0x102).
    assert nh == 1
    # The hook sits at EventManager::push+0x14 (ref VA 0x06b23f9c) so it chains behind RecipeLab's
    # push+0 hook. Run the real ILCE-7M3 4.04 libObj.so bytes of push up to 0x06b23fa8 (32 B) and
    # its callee 0x06b23e74 (`return ev->u8[9]`), patched exactly as the loader patches them.
    TYPE_FN = bytes.fromhex("80b500af407a80bd")
    BODY, EXIT = 0x06b23fa8, 0x06b24014           # resume points: queue (type 1/3), other types
    h_target, h_size, fixup_off, h_orig, h_tmpl = struct.unpack_from("<IBB2x16s16s", raw, 68)
    assert h_target == 0x06b23f9c and h_size == 12 and h_orig[:12] == PUSH_HEAD[0x14:0x20], "hook site"
    handler_off = struct.unpack_from("<I", h_tmpl, fixup_off)[0]
    hook_patch = bytearray(h_tmpl[:h_size])
    hook_patch[fixup_off:fixup_off + 4] = struct.pack("<I", (MOD_BASE + handler_off) | 1)
    mu.mem_write(0x06b23e74, TYPE_FN)
    mu.mem_write(h_target, bytes(hook_patch))
    # A RecipeLab-style push+0 hook: its trampoline replays the 12-byte prologue and resumes at +0xc.
    RL_STUB = 0x06b2c000
    rl_stub = PUSH_HEAD[:12] + b"\xdf\xf8\x00\xf0" + struct.pack("<I", 0x06b23f95)
    rl_patch = b"\xdf\xf8\x04\xf0\x00\xbf\x00\xbf" + struct.pack("<I", RL_STUB | 1)
    mu.mem_write(RL_STUB, rl_stub)
    stopped = {}

    def stop_at(uc, addr, size, user):
        stopped["at"] = addr
        stopped["regs"] = {r: uc.reg_read(getattr(ac, f"UC_ARM_REG_{r.upper()}"))
                           for r in ("r0", "r4", "r5", "r6", "r8", "sp")}
        uc.emu_stop()
    mu.hook_add(UC_HOOK_CODE, stop_at, begin=BODY, end=BODY + 1)
    mu.hook_add(UC_HOOK_CODE, stop_at, begin=EXIT, end=EXIT + 1)
    EV = 0x65008000
    MGR = 0x65009000
    SENT = {"r4": 0x44440004, "r5": 0x55550005, "r6": 0x66660006, "r7": 0x77770007, "r8": 0x88880008}
    STATE_LOG = []

    def push(ev_id, ev_type=1):
        """Run push(MGR, EV, 1). Returns True when the event went on to the camera's queue code."""
        mu.mem_write(EV, struct.pack("<II", 0, ev_id) + bytes([0, ev_type, 0, 0]))
        for r, v in SENT.items():
            mu.reg_write(getattr(ac, f"UC_ARM_REG_{r.upper()}"), v)
        mu.reg_write(UC_ARM_REG_SP, STACK_TOP)
        mu.reg_write(UC_ARM_REG_LR, LR_SENT | 1)
        mu.reg_write(UC_ARM_REG_R0, MGR)
        mu.reg_write(UC_ARM_REG_R1, EV)
        mu.reg_write(UC_ARM_REG_R2, 1)
        stopped.clear()
        mu.emu_start(PUSH | 1, LR_SENT)
        if "at" in stopped:
            g = stopped["regs"]
            want_at = BODY if ev_type in (1, 3) else EXIT
            assert stopped["at"] == want_at, f"type {ev_type}: resumed at {stopped['at']:#x}, want {want_at:#x}"
            assert g["r4"] == MGR and g["r5"] == EV and g["r6"] == 1 and g["r8"] == ev_type, g
            assert g["r0"] == (MGR if ev_type in (1, 3) else ev_type), g
            assert g["sp"] == STACK_TOP - 40, "push frame intact"
            return True
        # swallowed: push's own epilogue returned 0 with the caller's registers and stack restored
        assert mu.reg_read(ac.UC_ARM_REG_PC) == LR_SENT and mu.reg_read(UC_ARM_REG_R0) == 0
        assert mu.reg_read(UC_ARM_REG_SP) == STACK_TOP
        for r, v in SENT.items():
            assert mu.reg_read(getattr(ac, f"UC_ARM_REG_{r.upper()}")) == v, f"{r} not restored on swallow"
        return False

    key = push

    def banner_px():
        return sum(1 for x in struct.unpack(f"<{OSD_SIZE//2}H", mu.mem_read(OSD_A_VA, OSD_SIZE)) if x != 0)

    def shm_gen():
        sync_pa_to_va()
        return struct.unpack("<I", mu.mem_read(0x64860000 + 16, 4))[0]

    call_thumb(MOD_BASE + on_off, 1)
    assert banner_px() == 580 * 28
    assert key(0x15010102), "core MENU post passes through and does not disarm"
    assert struct.unpack("<I", mu.mem_read(EV + 4, 4))[0] == 0x15010112, "core post retagged to A7 III MENU"
    assert key(0x15010102) and struct.unpack("<I", mu.mem_read(EV + 4, 4))[0] == 0x15010102, "later 0x15010102 untouched"
    assert banner_px() == 580 * 28
    g0 = shm_gen()
    for ev_id, what in ((0x15010092, "Right"), (0x150100a2, "Left"), (0x15010082, "Down"), (0x15010072, "Up")):
        assert not key(ev_id), f"{what} must be captured while armed"
    assert shm_gen() > g0, "look changes must reach the SHM"
    assert key(0x15010051), "unknown key release passes through"
    assert banner_px() == 580 * 28, "and does not lock"
    g1 = shm_gen()
    assert key(0x15010052), "any other key press (old Enter ID here) passes through"
    assert banner_px() == 0, "and auto-locks: banner cleared"
    assert shm_gen() == g1, "auto-lock keeps the look"
    assert key(0x15010092), "after auto-lock, Right reaches the camera"
    call_thumb(MOD_BASE + on_off, 1)
    assert banner_px() == 580 * 28
    assert key(0x11012002) and key(0x11012002), "dial position event at arm passes"
    assert banner_px() == 580 * 28, "same dial position does not lock"
    assert key(0x11012001), "changed dial position passes through"
    assert banner_px() == 0, "and auto-locks"
    call_thumb(MOD_BASE + on_off, 1)
    assert key(0x11012001) and banner_px() == 580 * 28, "on() resets the dial baseline"
    g2 = shm_gen()
    assert key(0x15070050), "dial-turn event 0x15070050 passes through"
    assert banner_px() == 0, "and auto-locks"
    assert shm_gen() == g2, "dial auto-lock keeps the look"
    call_thumb(MOD_BASE + on_off, 1)
    assert banner_px() == 580 * 28
    assert not key(0x15010062), "Enter (0x15010062) locks and is swallowed"
    assert banner_px() == 0, "lock clears the banner"
    assert not key(0x15010061), "Enter release after lock is swallowed"
    assert key(0x15010092), "after lock, Right reaches the camera"
    call_thumb(MOD_BASE + on_off, 1)
    assert banner_px() == 580 * 28
    assert key(0x15010112), "MENU (0x15010112) passes through"
    assert banner_px() == 0, "MENU disarms"
    assert key(0x15010082), "after MENU disarm, Down reaches the camera"
    print("Key handling (A7 III 4.04 IDs): OK")

    # C. Chaining behind a RecipeLab-style push+0 hook, and every push branch through the trampoline.
    for ev_type in (1, 3, 0, 5):
        assert push(0x15070300, ev_type), f"unarmed: type {ev_type} must pass"
    mu.mem_write(PUSH, rl_patch)
    for ev_type in (1, 3, 5):
        assert push(0x15010092, ev_type), f"chained, unarmed: type {ev_type} must pass"
    mu.mem_write(PUSH, PUSH_HEAD[:12])
    call_thumb(MOD_BASE + on_off, 1)
    mu.mem_write(PUSH, rl_patch)
    assert push(0x15010102), "chained: core MENU post passes"
    assert push(0x15010051), "chained: a key release passes"
    assert not push(0x15010062), "chained: Enter reaches FilmSims3D and locks"
    assert not push(0x15010061), "chained: Enter release swallowed"
    assert push(0x15010092, 3), "chained: after lock, Right passes"
    mu.mem_write(PUSH, PUSH_HEAD[:12])
    print("Chained hook at push+0x14 (behind a push+0 hook), all push branches: OK")


    # K. Banner keeper thread: started by on(), redraws only when the camera painted over the banner.
    assert kev["clone"], "earlier on() calls spawned keepers"
    blob = bytes(mu.mem_read(MOD_BASE + csz, 0x1000))
    st = MOD_BASE + csz + blob.find(struct.pack("<I", 0x46533344))
    mu.mem_write(st + 32, struct.pack("<I", 0))   # the previous keeper exited (it never ran here)
    n0 = len(kev["clone"])
    call_thumb(MOD_BASE + on_off, 1)
    assert len(kev["clone"]) == n0 + 1, "on() must spawn the keeper thread"
    kflags, kstk, kentry = kev["clone"][-1]
    assert kflags == 0x50F00 and KSTACK < kstk <= KSTACK + 0x10000 and kstk % 8 == 0, kev["clone"][-1]
    n1 = len(kev["clone"])
    call_thumb(MOD_BASE + on_off, 1)
    assert len(kev["clone"]) == n1, "no second keeper while one is running"
    assert st >= MOD_BASE + csz and struct.unpack("<I", mu.mem_read(st + 32, 4))[0] == 1, "keeper flag set"
    BX, BY, BW, BH, BORDER = 30, 38, 580, 28, 0x2CFC

    def px(base, x, y):
        return struct.unpack("<H", mu.mem_read(base + (y * 640 + x) * 2, 2))[0]

    def run_keeper(disarm_after):
        mu.mem_write(st + 4, struct.pack("<I", 1))      # armed
        mu.mem_write(st + 32, struct.pack("<I", 1))     # keeper running (as after spawn)
        kev["sleep"] = 0
        seen = []

        def on_sleep():
            seen.append((px(OSD_A_VA, BX, BY), px(OSD_B_VA, BX + BW - 1, BY + BH - 1), px(OSD_A_VA, 300, 50)))
            if kev["sleep"] >= disarm_after:
                mu.mem_write(st + 4, struct.pack("<I", 0))
        kev["on_sleep"] = on_sleep
        call_thumb(kentry)
        kev["on_sleep"] = None
        assert struct.unpack("<I", mu.mem_read(st + 32, 4))[0] == 0, "keeper clears its flag on exit"
        assert kev["sigmask"][-1] == (0, b"\xff" * 8, 8), "keeper blocks all signals"
        return seen

    # K1: banner intact -> no redraw (a marker inside the banner survives)
    mu.mem_write(OSD_A_VA + (50 * 640 + 300) * 2, struct.pack("<H", 0x1234))
    seen = run_keeper(1)
    assert seen == [(BORDER, BORDER, 0x1234)], f"intact banner must not be redrawn ({seen})"
    # K2: camera repaints the top band of both planes -> redrawn before the next sleep
    for base in (OSD_A_VA, OSD_B_VA):
        for y in range(BY, BY + BH):
            mu.mem_write(base + (y * 640 + BX) * 2, b"\x00" * (BW * 2))
    seen = run_keeper(2)
    assert len(seen) == 2 and all(s[0] == BORDER and s[1] == BORDER and s[2] != 0x1234 for s in seen), seen
    # K4: idle auto-lock: ~10 s (200 keeper ticks) without a d-pad press locks; a d-pad press resets the count
    mu.mem_write(st + 48, struct.pack("<I", 150))
    mu.mem_write(st + 4, struct.pack("<I", 1))
    assert not key(0x150100a2), "Left captured while armed"
    assert struct.unpack("<I", mu.mem_read(st + 48, 4))[0] == 0, "Left press resets the idle count"
    mu.mem_write(st + 48, struct.pack("<I", 197))
    seen = run_keeper(10)
    assert len(seen) == 3, f"keeper locks on the 200th tick ({len(seen)} sleeps)"
    assert struct.unpack("<I", mu.mem_read(st + 4, 4))[0] == 0, "idle auto-lock disarms"
    assert banner_px() == 0, "idle auto-lock clears the banner"
    print("Auto-lock (other key press, 10 s idle): OK")
    # K3: off() with the keeper gone returns at once and clears the banner
    call_thumb(MOD_BASE + off_off, 0)
    assert px(OSD_A_VA, BX, BY) == 0 and px(OSD_B_VA, BX, BY) == 0, "off() clears the banner"
    print("Banner keeper: spawn, no-op when intact, redraw after repaint, exit on disarm: OK")

    # M. Photo planes go through the camera's own views (camera 2026-12-09: no own map of them is shown): a moved
    #    view is followed, a view that went away is never written, no view = no banner, a locked off() writes nothing.
    NEW_A = 0x52000000
    mu.mem_map(NEW_A, 0x100000)
    maps_bytes = (f"{NEW_A:08x}-{NEW_A+OSD_SIZE:08x} rw-s 22a80000 00:05 9 /dev/stream\n").encode()
    OSD_EXTRA.append(NEW_A)
    a_before = bytes(mu.mem_read(OSD_A_VA, OSD_SIZE))
    call_thumb(MOD_BASE + on_off, 1)
    assert px(NEW_A, BX, BY) == BORDER and bytes(mu.mem_read(OSD_A_VA, OSD_SIZE)) == a_before, "drawn in the moved view"
    OSD_GONE.add(NEW_A)
    mu.mem_write(NEW_A + (BY * 640 + BX) * 2, struct.pack("<H", 0x5555))
    assert not key(0x15010092), "armed Right with a vanished view: captured, no crash"
    call_thumb(MOD_BASE + off_off, 0)
    assert px(NEW_A, BX, BY) == 0x5555, "a vanished view is never written"
    OSD_GONE.discard(NEW_A); OSD_EXTRA.remove(NEW_A)
    maps_bytes = b""
    call_thumb(MOD_BASE + on_off, 1)
    assert bytes(mu.mem_read(OSD_A_VA, OSD_SIZE)) == a_before, "no camera plane mapped: no banner"
    assert key(0x15010052), "auto-lock"
    maps_bytes = (
        f"{OSD_A_VA:08x}-{OSD_A_VA+OSD_SIZE:08x} rw-s 22a80000 00:05 9 /dev/stream\n"
        f"{OSD_B_VA:08x}-{OSD_B_VA+OSD_SIZE:08x} rw-s 22b16000 00:05 9 /dev/stream\n"
    ).encode()
    mu.mem_write(OSD_A_VA, b"\x00" * OSD_SIZE)
    call_thumb(MOD_BASE + on_off, 1)
    assert px(OSD_A_VA, BX, BY) == BORDER, "next on() finds the views again"
    assert key(0x15010052) and px(OSD_A_VA, BX, BY) == 0, "auto-lock clears the banner"
    mu.mem_write(OSD_A_VA + (BY * 640 + BX) * 2, struct.pack("<H", 0x7777))   # camera's own pixels
    call_thumb(MOD_BASE + off_off, 0)
    assert px(OSD_A_VA, BX, BY) == 0x7777, "off() of a locked mod writes nothing to the OSD"
    print("Photo views: moved view followed, vanished view never written, no view = no banner: OK")

    # PE. Picture Effect guard: while Recipe Lab's rl_pe flag is '1', no look is applied (BYPASS, banner says why);
    #     once it is '0' the next look is applied again.
    def shm_mode():
        sync_pa_to_va()
        return struct.unpack("<I", mu.mem_read(0x64860000 + 8, 4))[0]
    LOGW.clear()
    RL_PE[0] = b"1"
    call_thumb(MOD_BASE + on_off, 1)
    assert shm_mode() == 0, "look held in BYPASS under a Picture Effect"
    assert "pe_block" in b"".join(LOGW).decode()
    txt_px = banner_px()
    assert txt_px > 0, "banner drawn (explains why)"
    g_pe = shm_gen()
    assert not key(0x15010092) and shm_mode() == 0 and shm_gen() == g_pe, "Right under PE: still no look, no bank flip"
    RL_PE[0] = b"0"
    assert not key(0x15010092) and shm_mode() == 1 and shm_gen() > g_pe, "flag '0': the look is applied"
    RL_PE[0] = None
    assert not key(0x15010092) and shm_mode() == 1, "no flag file (RL never ran): looks apply"
    assert not key(0x15010062) and not key(0x15010061)
    call_thumb(MOD_BASE + off_off, 0)
    print("Picture Effect guard: no look while Recipe Lab has a Picture Effect recipe set: OK")

    # PE2. A Picture Effect from Sony's own menu under a live look (2026-12-23). av-cam keeps it in one word, written before
    #      it changes the pipeline; the kit reads it first in every call. The stand-in for the stock function notes the gamma
    #      directory it is run with and writes the coord as the firmware does.
    GLYPHS = banner_text.glyphs(HERE / "film_sims_3d.c")

    def banner():
        return banner_text.read(lambda x, y: px(OSD_A_VA, x, y) in (0xffff, BORDER), GLYPHS)

    COORD_B, PARAM2_B = 0x65005000, 0x65006000                 # the second of the firmware's two coord buffers
    mu.mem_write(PARAM2_B + 0x58, struct.pack("<I", P58))
    mu.mem_write(PARAM2_B + 0x64, struct.pack("<I", COORD_B))
    FW_LIVE0 = 0x63d9a34e
    fw = {"coord": None, "ec0": 0}

    def fw_code(uc, addr, size, user):
        fw["ec0"] = struct.unpack("<I", uc.mem_read(0x647293a0, 4))[0]
        if fw["coord"]:
            head, ptr, flag, coef, mat = fw["coord"]
            c = struct.unpack("<I", uc.mem_read(uc.reg_read(UC_ARM_REG_R1) + 0x64, 4))[0]
            uc.mem_write(c + 0x0C, head)
            if ptr is not None:
                uc.mem_write(c + 0x14, struct.pack("<IB", ptr, flag))
            uc.mem_write(c + 0x36, struct.pack("<8h", *coef))
            uc.mem_write(c + 0x50, struct.pack("<9h", *mat))
    mu.hook_add(UC_HOOK_CODE, fw_code, begin=FW_LIVE0, end=FW_LIVE0 + 1)
    mu.ctl_flush_tb()                                           # this code ran before: without this the hook stays silent

    def coord_all(c):
        return (bytes(mu.mem_read(c + 0x0C, 5)), *struct.unpack("<IB", mu.mem_read(c + 0x14, 5)),
                struct.unpack("<8h", mu.mem_read(c + 0x36, 16)), struct.unpack("<9h", mu.mem_read(c + 0x50, 18)))

    def our_lut(c):
        return 0x64860000 <= struct.unpack("<I", mu.mem_read(c + 0x14, 4))[0] < 0x64864000
    PLAIN = (bytes([1, 0x21, 0x22, 3, 0]), 0, 0, FW2, IDENT)              # camera log 2026-12-10: enabled, no table to load
    EFFECT = (bytes([1, 0x31, 0x32, 1, 0]), 0x63c20000, 1, (9, 8, 7, 6, 5, 4, 3, 2), (1100, -76, 0, 0, 1024, 0, 0, 0, 1024))
    mu.mem_write(st + 16, struct.pack("<I", 16))
    call_thumb(MOD_BASE + on_off, 1)
    assert banner() == "< [3D LUT] CLASSICCHROME (16/56) >", banner()
    assert not key(0x15010062) and not key(0x15010061)                  # locked, the look stays
    sync_pa_to_va()
    fw["coord"] = PLAIN
    call_thumb(vt_b2, 0, PARAM2)
    assert our_lut(COORD_OUT) and coord_all(COORD_OUT)[4] != IDENT, "look on"
    look = coord_all(COORD_OUT)
    mu.mem_write(COORD_B, bytes(mu.mem_read(COORD_OUT, 0x100)))           # the firmware copies one buffer to the other
    fw["coord"] = (PLAIN[0], None, None, *PLAIN[3:])                      # and sets all but the table's pointer again
    call_thumb(vt_b2, 0, PARAM2_B)
    assert coord_all(COORD_B) == look
    assert our_lut(COORD_B) and 0x64860000 <= fw["ec0"] < 0x64864000, "look on in the second buffer, gamma redirected"
    set_effect(4)
    fw["coord"] = EFFECT
    call_thumb(vt_b2, 0, PARAM2)
    assert fw["ec0"] == 0x63e7f708, f"the firmware's own gamma directory is back before its code runs ({fw['ec0']:#x})"
    assert coord_all(COORD_OUT) == EFFECT, f"the effect's own values stay: {coord_all(COORD_OUT)}"
    assert struct.unpack("<I", mu.mem_read(0x647293a0, 4))[0] == 0x63e7f708
    fw["coord"] = None
    call_thumb(vt_b2, 0, PARAM2_B)
    assert not our_lut(COORD_B) and coord_all(COORD_B)[3:] == PLAIN[3:], "our own table is never handed back as the camera's"
    for _ in range(5):
        call_thumb(vt_b2, 0, PARAM2)
    assert coord_all(COORD_OUT) == EFFECT, "and the kit keeps out of it"
    # OFF/ON of the mod while the effect is set: the banner has the reason, the look waits
    sync_va_to_pa()
    call_thumb(MOD_BASE + off_off, 0)
    call_thumb(MOD_BASE + on_off, 1)
    assert banner() == "[3D LUT] OFF - PICTURE EFFECT ON", banner()
    assert not key(0x15010092) and banner() == "[3D LUT] OFF - PICTURE EFFECT ON", "a look change too"
    assert not key(0x15010062) and not key(0x15010061)
    sync_pa_to_va()
    call_thumb(vt_b2, 0, PARAM2)
    assert coord_all(COORD_OUT) == EFFECT and fw["ec0"] == 0x63e7f708, "still the effect"
    # Effect off: frames in flight still carry it, so the look comes back after 30 calls, without a key
    set_effect(0)
    fw["coord"] = PLAIN
    for n in range(1, 31):
        call_thumb(vt_b2, 0, PARAM2)
        assert our_lut(COORD_OUT) == (n == 30), f"call {n} after the effect"
    assert 0x64860000 <= struct.unpack("<I", mu.mem_read(0x647293a0, 4))[0] < 0x64864000, "gamma redirected again"
    fw["coord"] = None
    sync_va_to_pa()
    call_thumb(MOD_BASE + off_off, 0)
    sync_pa_to_va()
    call_thumb(vt_b2, 0, PARAM2)
    assert coord_all(COORD_OUT)[0] == PLAIN[0] and coord_all(COORD_OUT)[1:2] == (0,) and coord_all(COORD_OUT)[3:] == PLAIN[3:], \
        f"OFF: stock again {coord_all(COORD_OUT)}"
    sync_va_to_pa()
    print("Picture Effect from Sony's menu under a live look: the look steps aside before the firmware runs, "
          "nothing of the effect overwritten, back 30 calls after it: OK")

    # M2. Movie mode on the camera (2026-12-08): the photo planes are gone and im.elf maps one 640x480x2 plane from
    #     /dev/mem at PA 0xfe33a000. ON draws the banner there only; a read-only map of it is never used.
    OSD_EXTRA.append(MOVIE_VA)
    photo_before = (bytes(mu.mem_read(OSD_A_VA, OSD_SIZE)), bytes(mu.mem_read(OSD_B_VA, OSD_SIZE)))
    saved_maps = maps_bytes
    maps_bytes = f"{MOVIE_VA:08x}-{MOVIE_VA+OSD_SIZE:08x} r--s fe33a000 00:0f 0 /dev/mem\n".encode()
    call_thumb(MOD_BASE + on_off, 1)
    assert px(MOVIE_VA, BX, BY) == 0, "read-only movie map not used"
    mu.mem_write(st + 4, struct.pack("<I", 0))
    call_thumb(MOD_BASE + off_off, 0)
    mu.mem_write(OSD_A_VA, photo_before[0]); mu.mem_write(OSD_B_VA, photo_before[1])
    own_line = f"{MOVIE_VA:08x}-{MOVIE_VA+OSD_SIZE:08x} rw-s fe33a000 00:0f 0 /dev/mem\n".encode()
    # camera's own map at its own VA + our own map (fake mmap returns MOVIE_VA), as in /proc/self/maps
    maps_bytes = own_line + b"5a000000-5a096000 rw-s fe33a000 00:0f 0 /dev/mem\n"
    call_thumb(MOD_BASE + on_off, 1)
    assert px(MOVIE_VA, BX, BY) == BORDER and px(MOVIE_VA, BX + BW - 1, BY + BH - 1) == BORDER, "banner in the movie plane"
    assert (bytes(mu.mem_read(OSD_A_VA, OSD_SIZE)), bytes(mu.mem_read(OSD_B_VA, OSD_SIZE))) == photo_before, \
        "photo planes untouched in movie mode"
    mu.mem_write(st + 4, struct.pack("<I", 1))
    call_thumb(MOD_BASE + off_off, 0)
    assert px(MOVIE_VA, BX, BY) == 0, "off() clears the movie-plane banner"
    # M3 (camera 2026-12-16/17): ON in photo after a movie session (our own movie map still listed) draws into the
    #     photo views only; the keeper never re-scans (a re-scan during a dial turn restarted the camera).
    mu.mem_write(OSD_A_VA, b"\x00" * OSD_SIZE); mu.mem_write(OSD_B_VA, b"\x00" * OSD_SIZE)
    movie_only = maps_bytes
    maps_bytes = saved_maps + own_line
    mu.mem_write(st + 32, struct.pack("<I", 0))
    call_thumb(MOD_BASE + on_off, 1)
    assert px(OSD_A_VA, BX, BY) == BORDER and px(OSD_B_VA, BX, BY) == BORDER, "ON in photo: banner in the photo views"
    assert px(MOVIE_VA, BX, BY) == 0 and px(MOVIE_VA, BX + BW - 1, BY + BH - 1) == 0, "nothing in the movie plane"
    maps_bytes = movie_only
    run_keeper(25)
    assert px(MOVIE_VA, BX, BY) == 0, "keeper never re-targets on its own"
    mu.mem_write(st + 4, struct.pack("<I", 1))
    maps_bytes = saved_maps
    call_thumb(MOD_BASE + off_off, 0)
    print("ON in photo after a movie session: photo views, own movie map ignored, no keeper re-scan: OK")
    OSD_EXTRA.remove(MOVIE_VA)
    maps_bytes = saved_maps
    print("Movie mode: banner in the camera's /dev/mem plane (PA 0xfe33a000), not in a read-only map: OK")

    # I. Install safety: the 32 KiB kit window (PA 0x04860000..0x04868000) and warm-boot re-hook.
    INSTALL_ERR = st + 40
    KIT, KIT_LEN = 0x04860000, 0x8000

    def u32(a):
        return struct.unpack("<I", mu.mem_read(a, 4))[0]

    def stock_tables():
        for a, b in STOCK_PA.items():
            mu.mem_write(a, b)

    def hooked():
        return 0x64864000 <= u32(0x04725618) < 0x64868000 and 0x64864000 <= u32(0x04725638 + 8) < 0x64868000

    def arm():
        mu.mem_write(st + 32, struct.pack("<I", 0))      # no keeper running
        call_thumb(MOD_BASE + on_off, 1)

    # I1: foreign data anywhere in the window -> refused, nothing written, error shown on the banner
    stock_tables()
    mu.mem_write(KIT, bytes(KIT_LEN))
    mu.mem_write(KIT + 0x6124, struct.pack("<I", 0x63b0d455))   # one word in the CODE half, 21 bits off the fill
    before = bytes(mu.mem_read(KIT, KIT_LEN))
    arm()
    assert u32(INSTALL_ERR) == 25, f"region busy must refuse with ERR 25, got {u32(INSTALL_ERR)}"
    assert bytes(mu.mem_read(KIT, KIT_LEN)) == before, "refused install must not write the window"
    assert not hooked() and all(bytes(mu.mem_read(a, len(b))) == b for a, b in STOCK_PA.items()), "vtables untouched"
    assert banner() == "[3D LUT] NOT INSTALLED (ERR 25)", banner()

    # P. A refused install only reads (every /dev/mem map PROT_READ) and logs no page map (survey removed)
    def log_text():
        return b"".join(LOGW).decode()
    stock_tables()
    mu.mem_write(KIT, bytes(KIT_LEN))
    mu.mem_write(KIT, struct.pack("<I", 0x63b0d455))              # kit window busy -> refused
    mu.mem_write(st + 4, struct.pack("<I", 0))
    LOGW.clear(); MMAPS.clear()
    before = bytes(mu.mem_read(0x04800000, 0x100000))
    arm()
    assert u32(INSTALL_ERR) == 25
    assert all(prot == 1 for pa, prot in MMAPS), "every /dev/mem mapping during a refused install is PROT_READ"
    assert bytes(mu.mem_read(0x04800000, 0x100000)) == before, "a refused install writes nothing"
    assert not any(l.startswith(("pmap ", "liro_tail", "evt ", "sec ", "osd_chk")) for l in log_text().splitlines())
    mu.mem_write(KIT, bytes(KIT_LEN))
    print("Install refused on foreign data in the kit window (read-only, no survey): OK")

    # I2: fresh install into an all-zero window (QEMU-like RAM)
    mu.mem_write(KIT, bytes(KIT_LEN))
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked() and u32(KIT) == 0x5A50434C, "fresh install"

    # I3: camera OFF/ON warm boot restores .data (stock vtables + EC dir) but keeps RAM -> re-hooked
    stock_tables()
    assert not hooked() and u32(KIT) == 0x5A50434C
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked(), "must re-hook after a warm boot"
    print("Re-hook after warm boot (magic kept, vtables stock): OK")

    # I4: magic present but the CODE window is not this blob -> refused (ERR 22), vtables stay stock
    stock_tables()
    code0 = bytes(mu.mem_read(0x04864000, 4))
    mu.mem_write(0x04864000, bytes(b ^ 0xFF for b in code0))
    arm()
    assert u32(INSTALL_ERR) == 22 and not hooked(), f"foreign code must be refused (err {u32(INSTALL_ERR)})"
    print("Install refused when magic is present but code differs: OK")

    # I5: a kit of an earlier pack after a power cycle -> upgraded in place. 2634 B = pack 2207c9f6 (no stock restore, file
    #     not in the public tree), 3226 B = the packs up to 2026-12-22 (no Picture Effect guard, taken from a shipped mod).
    prev_file, shipped = HERE / "build_liro" / "prev_kit_2207c9f6.bin", HERE.parents[1] / "components"
    kits = {2634: prev_file.read_bytes() if prev_file.exists() else b""}
    for f in (shipped / "experimental" / "FilmSims3D.mod", shipped / "FilmSims3D.mod"):
        b_ = f.read_bytes() if f.exists() else b""
        at = b_.find(struct.pack("<I", 0x5A504348))                   # header magic of the kit's code
        if at >= 0 and fnv1a(b_[at:at + 3226]) == 0xddd5f2b9:
            kits[3226] = b_[at:at + 3226]
    ours = raw[raw.find(struct.pack("<I", 0x5A504348)):]
    for n, prev in sorted(kits.items()):
        if len(prev) != n or ours.startswith(prev):
            print(f"  (skipped: the {n}-byte kit " + ("is this build's own)" if prev else "is not in this tree)"))
            continue
        stock_tables()
        mu.mem_write(0x04864000, bytes(0x4000))
        mu.mem_write(0x04864000, prev)
        LOGW.clear()
        arm()
        assert u32(INSTALL_ERR) == 0 and hooked(), f"{n}-byte kit must be upgraded (err {u32(INSTALL_ERR)})"
        assert f"kit_upgrade {n:08x}" in b"".join(LOGW).decode()
    # I6: vtables still pointing at a kit whose code is not this one -> not treated as installed
    stock_tables()
    mu.mem_write(KIT, bytes(KIT_LEN))
    arm()
    assert hooked()
    code0 = bytes(mu.mem_read(0x04864000 + 0x400, 4))
    mu.mem_write(0x04864000 + 0x400, bytes(b ^ 0xFF for b in code0))
    arm()
    assert u32(INSTALL_ERR) == 26, f"hooked but foreign code -> ERR 26 (got {u32(INSTALL_ERR)})"
    mu.mem_write(0x04864000 + 0x400, code0)
    stock_tables()
    print("Previous kit upgraded after a power cycle; hooked-but-different code refused: OK")

    # W. No watch thread since 2026-12-18 (a raw clone() in im.elf). What it brought and what is left: the checks before a
    #    re-hook after a power cycle, OFF = BYPASS with the kit still hooked, the stock tables rebuilt from the SHM.
    assert len({e for _, _, e in kev["clone"]}) == 1, "the banner keeper is the only thread"
    IS_ON, STOCK_VALID, SHM_MODE = st + 60, st + 84, KIT + 8

    def tables_stock():
        return all(bytes(mu.mem_read(a, len(b))) == b for a, b in STOCK_PA.items())

    stock_tables()
    mu.mem_write(KIT, bytes(KIT_LEN))
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked()
    for a, w in ((KIT + 0x7000, 0x63b0d455), (0x04858000, 0x63b0d455), (KIT + 0x3ff0, 0x22222222)):   # code tail, guard, SHM tail
        stock_tables()
        was = bytes(mu.mem_read(a, 4))
        mu.mem_write(a, struct.pack("<I", w))
        window = bytes(mu.mem_read(KIT - 0x10000, KIT_LEN + 0x20000))
        arm()
        assert not hooked() and tables_stock() and u32(INSTALL_ERR) == 28, f"foreign word at {a:#x} refuses a re-hook"
        assert bytes(mu.mem_read(KIT - 0x10000, KIT_LEN + 0x20000)) == window, "not quiet: nothing written"
        mu.mem_write(a, was)
    arm()
    assert hooked() and u32(INSTALL_ERR) == 0, "quiet again: re-hooked"
    call_thumb(MOD_BASE + off_off, 0)
    assert u32(IS_ON) == 0 and u32(SHM_MODE) == 0 and hooked(), "OFF = BYPASS, the kit stays"
    # kit hooked by an earlier load (no stock copy in this load): rebuilt from the SHM originals, exact stock
    mu.mem_write(STOCK_VALID, struct.pack("<I", 0))
    mu.mem_write(st + 128, bytes(4 * (8 + 24 + 72)))
    arm()
    assert hooked() and u32(STOCK_VALID) == 1, "stock tables rebuilt from the SHM"
    assert bytes(mu.mem_read(st + 128, 416)) == b"".join(STOCK_PA[a] for a in sorted(STOCK_PA)), "and they are the stock ones"
    print("Re-hook only when quiet (ERR 28, nothing written); OFF = BYPASS; stock tables rebuilt from the SHM: OK")

    # AL. One colour mod at a time (issue #4: the camera restarted with Arri Curves and Recipe Lab on as well). Arri Curves =
    #     its table in the S-Log3 movie gamma, Recipe Lab = its hook at push+0. Refused: only reads, the banner names the
    #     other mod, no key is taken away from the camera, the first key clears the banner.
    ARRI, RECIPE, BOTH = "[3D LUT] OFF - ARRI / S-LOG3 EXT ON", "[3D LUT] OFF - RECIPE LAB ON", "[3D LUT] OFF - ARRI CURVES + RECIPE LAB ON"

    def others(gamma, rl):
        mu.mem_write(GAMMA31_PA, gamma_table(gamma))
        mu.mem_write(PUSH, rl_patch if rl else PUSH_HEAD[:12])

    for gamma, rl, err, text in (("AC_ARRI", 0, 31, ARRI), ("AC_ARRI_LEG", 0, 31, ARRI), ("AC_SCINE", 0, 31, ARRI),
                                 ("AC_STOCK", 1, 32, RECIPE), ("AC_ARRI", 1, 33, BOTH)):
        stock_tables()
        mu.mem_write(KIT, bytes(KIT_LEN))
        others(gamma, rl)
        before = bytes(mu.mem_read(PA_BASE, PA_SIZE))
        MMAPS.clear()
        arm()
        assert u32(INSTALL_ERR) == err and banner() == text, f"{gamma} rl={rl}: ERR {u32(INSTALL_ERR)}, banner {banner()}"
        assert all(prot == 1 for _, prot in MMAPS), "a refused ON maps /dev/mem read-only"
        assert push(0x15010102) and struct.unpack("<I", mu.mem_read(EV + 4, 4))[0] == 0x15010112 and banner() == text, "menu closes"
        assert push(0x15010092) and banner_px() == 0, "refused: the first key goes to the camera and clears the banner"
        assert all(push(k) for k in (0x15010062, 0x15010061, 0x15010072, 0x15010082, 0x150100a2)), "no key captured"
        assert bytes(mu.mem_read(PA_BASE, PA_SIZE)) == before, "nothing written"
        others("AC_STOCK", 0)
        call_thumb(MOD_BASE + off_off, 0)
        assert bytes(mu.mem_read(PA_BASE, PA_SIZE)) == before, "OFF after a refusal writes nothing either"
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked() and u32(SHM_MODE) == 1, "alone again: the look is applied"
    # An older Arri Curves goes on under a live look: the next look change puts the kit in BYPASS
    others("AC_ARRI", 0)
    assert not push(0x15010092) and u32(SHM_MODE) == 0 and u32(INSTALL_ERR) == 31 and banner() == ARRI, "live look: back to stock"
    # Recipe Lab was pressed under a live look and refused ('r'): its idle hook does not end the look, a recipe would
    others("AC_STOCK", 0)
    arm()
    others("AC_STOCK", 1)
    for flag, mode, err in (("r", 1, 0), ("0", 0, 32)):
        RL_PE[0] = flag.encode()
        assert not push(0x15010092) and (u32(SHM_MODE), u32(INSTALL_ERR)) == (mode, err), f"rl_pe {flag}: mode {u32(SHM_MODE)}, ERR {u32(INSTALL_ERR)}"
    RL_PE[0] = None
    others("AC_STOCK", 0)
    print("Arri Curves / Recipe Lab on: no look, nothing written, banner names the mod, keys stay with the camera: OK")

    # AL2. What the MODS page says, with the real loader: a refusal is ERR (it said Active), the next press ends it.
    LOADER.append(CoreSim(mu, LR_SENT, STACK_TOP - 0x100, "Film Sims 3D", MOD_BASE, csz, bss, on_off, off_off, flags))
    core = LOADER[0]

    def press():
        if mu.mem_read(core.REC + 0x8d, 1)[0]:
            core.toggle()
        else:
            mu.mem_write(MOD_BASE + csz, bytes(bss))         # the loader reloads the mod before on()
            core.enable()
        return core.state()

    stock_tables()
    mu.mem_write(KIT, bytes(KIT_LEN))
    shown = [core.state()]
    others("AC_ARRI", 0); LOGW.clear(); shown.append(press())
    assert "install_refused 0000001f" in log_text() and "shown_err 0000001f" in log_text(), log_text()
    shown.append(press())
    others("AC_STOCK", 1); shown += [press(), press()]
    others("AC_STOCK", 0); mu.mem_write(KIT, struct.pack("<I", 0x63b0d455)); shown += [press(), press()]   # ERR 25
    mu.mem_write(KIT, bytes(4)); shown += [press(), press()]
    assert shown == ["", "ERR", "", "ERR", "", "ERR", "", "Active", ""], shown
    print("MODS page with the real core.bin (Arri Curves on, Recipe Lab on, ERR 25, alone): " + " | ".join(x or "-" for x in shown))
    if mu.mem_read(core.REC + 0x8d, 1)[0]: press()
    for busy in (1, 0, 1, 0, 0):                             # window not empty = ERR 25, then a good start
        stock_tables(); mu.mem_write(KIT, bytes(KIT_LEN)); LIVE.clear()
        if busy: mu.mem_write(KIT, struct.pack("<I", 0x63b0d455))
        a = press(); opened = left_open(); b = press()
        assert not left_open(), f"{a} then {b}: still open {left_open()} (while ON {opened})"
    stock_tables(); mu.mem_write(KIT, bytes(KIT_LEN))
    print("Every ON gives its views of the camera's memory back at OFF, also a refused one: OK")
    mu.mem_write(KIT, bytes(KIT_LEN))
    stock_tables()

    # F. Real-camera RAM: unused RTOS memory holds the boot fill 0xAAAAAAAA (camera page maps, HANDOFF 4.13).
    # 256 words sampled on the camera (camera_logs/20261207_231409): fill 0xAAAAAAAA with 0-4 bits decayed.
    CAMERA_WORDS = " ".join((
        "aaaaaaaa aaaaaaaa aaaaaeaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaabaa aaaaafaa",
        "aaaaaaea aaaaaaaa aaaaeeaa aaaaaaaa 2aeaa8aa a2aaeeaa aaaaaaaa aaaaaaaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa aaaaaeae aaaaaaee aaaaaaaa aaaaaaaa aaeaeeaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaea aaeaaaaa aaaaaaaa aaaaaaaa a8aaaaaa",
        "aaaaaaaa aaeaaaaa aaaaaaaa eaaaaaaa 8aaaaa2a aaaaaaaa aaaaeaaa aaaaaaaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa baaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa",
        "aaaaaeaa aaaaaaaa aaaaaaee aaaaaaaa aaaaaaaa aaaaaaae aaeaaaaa aaaaaaaa",
        "aaaaa8aa aaaaaaaa aaaaaaae aaaaaaaa aaaaaaaa aaaaaaaa aa8aaaaa aaaaaaea",
        "aaaaaaaa aaaaaaaa aaaaaeaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaafaa",
        "aaaaaaea aaaaaaaa aaaaeeaa aaaaaaaa 2aeaa8aa a2aaaeaa aaaaaaea aaaaaaaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa aaaaaeaa aaaaaaee aaaaaaaa aaaaaaaa aaeaeeaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaea aaeaaaaa aaaaaaaa aaaaaaaa a8aaaaaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa eaaaaaaa 8aeaba2a aaaaaaaa aaaaeaaa aaaaaaaa",
        "a8aaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa",
        "aaaaaeaa aaaaaaaa aaaaaaee aaaaaaaa aaaaaaaa aaaaaaaa aaeaaaaa aaaaaaaa",
        "aaaaa8aa aaaaaaaa aaaaaaae aaaaaaaa aaaaaaaa aaaaeaaa aa8aaaaa aaaaaaea",
        "aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaabaa aaaaafaa",
        "aaaaaaea aaaaaaaa aaaaeeaa aaaaaaaa 2aeaa8aa a2aaeeaa aaaaaaea aaaaaaaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa aeaaaeaa aaaaaaee aaaaaaaa aaaaaaaa aaeaeeaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaea aaeaaaaa aaaaaaaa aaaaaaaa a8aaaaaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa eaaaaaaa 8aaaaa2a aaaaaaaa aaaaeaaa aaaaaaaa",
        "a8aaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa",
        "aaaaaeaa aaaaaaaa aaaaaaee aaaaaaaa aaaaaaaa aaaaaaae aaeaaaaa aaaaaaaa",
        "aaaaa8aa aaaaaaaa eaaaaaae aaaaaaea aaaaaaaa aaaaeaaa aa8aaaaa aaaaaaea",
        "eaaaaeaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aeaaaaaa eeaaaaae",
        "aaaaaaaa aaaaeaaa 8aeaeaaa aeaaaaaa aaaaaaaa aeaaaaaa aaaaaaaa aaaaeaaa",
        "aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaaa aaaaaaea aaaafaaa aaaaaaaa aaaa8aa8",
        "eaaaaaaa aaaaaaaa aaaaaa88 aaaaaaaa aaaaaaaa 8aaaaaaa aaaaaaaa aaaaeaaa",
        "aaaaaaaa aaaaaaaa aaaeaaaa aaaaaaea aaeaaaaa aaaaaaaa aaaaa8aa aaaaaafa",
        "aaaaaaaa aaeaaaaa aaaaeaaa eaaeaaaa aaaeaaaa aaaaaaaa aaaaaaaa aaaaaaaa",
        "aaaaaaae aaaaaaae aaaaaaaa aaaa8aaa aaaaaaaa aafaaaaa aaaaaaaa aaaaaaaa",
        "aaaeeaaa aaeaaaae aaaaaaaa aaaaaaa8 aaaeeaaa 8aaaaaaa aaaaaaaa aaaaaaa8",
    )).split()
    assert len(CAMERA_WORDS) == 256
    FILL = b"".join(struct.pack("<I", int(w, 16)) for w in CAMERA_WORDS)
    G_LO, G_HI = KIT - 0x10000, KIT + KIT_LEN + 0x10000

    def fill_span():
        mu.mem_write(G_LO, FILL * ((G_HI - G_LO) // len(FILL)))

    # F1: window + both 64 KiB guards = fill only -> fresh install, map shows 'a' pages
    stock_tables()
    fill_span()
    LOGW.clear(); MMAPS.clear()
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked() and u32(KIT) == 0x5A50434C, ("install over the fill pattern", u32(INSTALL_ERR), [l for l in b"".join(LOGW).decode().splitlines() if l.startswith(("region_busy","dump 0485","dump 0486"))][:4])
    assert bytes(mu.mem_read(G_LO, len(FILL))) == FILL and bytes(mu.mem_read(G_HI - len(FILL), len(FILL))) == FILL, "guards untouched"
    assert "fill_maxbits 00000004" in b"".join(LOGW).decode(), "max decay of the camera words is logged"
    print("Install over the camera's decayed 0xAAAAAAAA fill (window + 64 KiB guards): OK")

    # F2: one data word inside the lower guard -> refused (ERR 25), nothing written
    stock_tables()
    fill_span()
    mu.mem_write(G_LO + 0x10, struct.pack("<I", 0x63b0d455))
    before = bytes(mu.mem_read(G_LO, G_HI - G_LO))
    arm()
    assert u32(INSTALL_ERR) == 25 and not hooked(), "data in the guard must refuse"
    assert bytes(mu.mem_read(G_LO, G_HI - G_LO)) == before, "refused install writes nothing"
    txt = b"".join(LOGW).decode()
    assert "region_busy 04850010" in txt, "first data word is logged"
    dumps = [l.split() for l in txt.splitlines() if l.startswith("dump ")]
    assert len(dumps) == 32 and all(len(d) == 10 for d in dumps), "4 samples x 8 lines x (pa + 8 words)"
    assert [d[1] for d in dumps[::8]] == ["04850000", "04860000", "048a0000", "0481c000"], [d[1] for d in dumps[::8]]
    assert dumps[0][2:6] == CAMERA_WORDS[:4] and dumps[0][6] == "63b0d455", dumps[0]
    assert bytes(mu.mem_read(G_LO, G_HI - G_LO)) == before, "sampling writes nothing"
    # F3: data just outside the guard does not block
    stock_tables()
    fill_span()
    mu.mem_write(G_LO - 4, struct.pack("<I", 0x12345678))
    mu.mem_write(G_HI, struct.pack("<I", 0x12345678))
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked(), "data outside the guards is not our business"
    print("Guard margins: data inside refuses (ERR 25, nothing written), data outside does not: OK")

    # F4: decay limits: a word on its own up to 20 bits off the fill is decay, 21 bits refuse; two neighbours of more than
    #     15 bits refuse; a 64-word chunk averaging more than 9 bits/word refuses.
    for bits, want in ((10, 0), (11, 0), (13, 0), (15, 0), (16, 0), (20, 0), (21, 25)):
        stock_tables()
        fill_span()
        mu.mem_write(G_HI - 0x100, struct.pack("<I", 0xAAAAAAAA ^ ((1 << bits) - 1)))
        LOGW.clear()
        arm()
        assert u32(INSTALL_ERR) == want, f"{bits} bits from fill -> ERR {u32(INSTALL_ERR)}, want {want}"
    assert f"region_busy {G_HI - 0x100:08x}" in b"".join(LOGW).decode()
    # F4a: the word that refused a camera (issue #3, 2026-12-18: 0x9811c9ce at 0x04864a84, 16 bits off, both neighbours 5
    #      bits off) installs; the same place with one word that is 21 bits off does not.
    for w, want in ((0x9811c9ce, 0), (0x63b0d455, 25)):
        stock_tables()
        fill_span()
        mu.mem_write(0x04864a84 - 4, struct.pack("<III", 0xAAAAAAAA ^ 0x1f, w, 0xAAAAAAAA ^ 0x1f0000))
        arm()
        assert u32(INSTALL_ERR) == want and hooked() == (want == 0), f"{w:#010x} -> ERR {u32(INSTALL_ERR)}, want {want}"
    # F4b: two neighbouring 13-bit words of a warm camera (0xb1abc8f7/0xfaefd82d) pass; two of 16 bits or a dense chunk
    #      (> 9 bits/word on average) refuse with ERR 25.
    stock_tables()
    fill_span()
    w11 = struct.pack("<I", 0xacee4acc)  # real user camera 11-bit decayed word at 0x048501f0
    mu.mem_write(G_LO + 0x1f0, w11)
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked(), "isolated user 11-bit word 0xacee4acc must pass"
    stock_tables()
    fill_span()
    mu.mem_write(G_LO + 0x228, struct.pack("<II", 0xb1abc8f7, 0xfaefd82d))  # real warm A7 III 2x 13-bit words
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked(), "real camera 2x 13-bit decay words must pass"
    stock_tables()
    fill_span()
    w16 = struct.pack("<I", 0xAAAAAAAA ^ 0xffff)  # 16 bits off, twice in a row -> refused
    mu.mem_write(G_LO + 0x1f0, w16 * 2)
    arm()
    assert u32(INSTALL_ERR) == 25 and not hooked(), "two neighbouring 16-bit words must refuse"
    # 64-word chunk averaging 7 bits/word (covers real A7 III cold-boot DRAM decay e.g. 6.47 bits/word) -> passes
    stock_tables()
    fill_span()
    w7 = struct.pack("<I", 0xAAAAAAAA ^ 0x7f)  # 7 bits off
    mu.mem_write(G_LO + 0x200, w7 * 64)
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked(), "64-word chunk <= 9 bits/word avg must pass"
    # 64-word chunk averaging 10 bits/word (> 9 bits/word cap) -> refused
    stock_tables()
    fill_span()
    w10 = struct.pack("<I", 0xAAAAAAAA ^ 0x3ff)  # 10 bits off
    mu.mem_write(G_LO + 0x200, w10 * 64)
    arm()
    assert u32(INSTALL_ERR) == 25 and not hooked(), "64-word chunk > 9 bits/word avg must refuse"
    stock_tables()
    # F5: the camera's 7-bit word (0x2e2298aa at 0x04860f4c, 2026-12-07 23:56) is fill
    stock_tables()
    fill_span()
    mu.mem_write(KIT + 0xf4c, struct.pack("<I", 0x2e2298aa))
    LOGW.clear()
    arm()
    assert u32(INSTALL_ERR) == 0 and hooked(), "camera 7-bit decayed word must not refuse"
    stock_tables()
    print("Decay limits: one word <= 20 bits ok (incl. issue #3's 0x9811c9ce); 21 bits / 2 x 16 bits / dense chunk refuse: OK")

    # G. GPU postRender movie-mode banner (zero blink, zero /dev/mem writes, chained with existing callback)
    mu.mem_write(0x068a1426, bytes.fromhex("90f83132b0b5054600af9bb1d0f82c32"))
    prev_cb = 0x068cd100
    mu.mem_write(prev_cb, b"\x70\x47")  # bx lr
    prev_hits = []
    mu.hook_add(UC_HOOK_CODE, lambda uc, a, s, u: prev_hits.append(a), begin=prev_cb, end=prev_cb + 1)
    mu.mem_write(GFXENG_VA + 0x22c, struct.pack("<I", prev_cb | 1))
    mu.mem_write(GFXENG_VA + 0x231, b"\x01")
    mu.mem_write(CANVAS_VA + 0x404, b"\x00")
    mu.mem_write(MOVIE_VA, bytes(OSD_SIZE))
    saved_maps_g = maps_bytes
    maps_bytes = b"4a000000-4a096000 rw-s fe33a000 00:05 3 /dev/mem\n"
    stock_tables()
    mu.mem_write(KIT, bytes(KIT_LEN))
    arm()
    assert bytes(mu.mem_read(MOVIE_VA, OSD_SIZE)) == bytes(OSD_SIZE), "movie GPU mode must NOT write /dev/mem"
    cb_reg = struct.unpack("<I", mu.mem_read(GFXENG_VA + 0x22c, 4))[0]
    # Since 2026-12-18 the shared hub page (cinema_pr_hub.h, "PRH1") is registered, this mod is its slot 2
    hub = cb_reg & ~0xfff
    assert cb_reg == hub + 0x41 and u32(hub) == 0x31485250 and u32(hub + 4) == prev_cb | 1, f"hub not registered: {cb_reg:#x}"
    assert MOD_BASE <= (u32(hub + 8 + 2 * 4) & ~1) < MOD_BASE + csz and mu.mem_read(GFXENG_VA + 0x231, 1)[0] == 1
    gpu_events.clear(); prev_hits.clear()
    call_thumb(cb_reg)
    assert len(prev_hits) == 1, "must chain to previous postRender callback"
    assert gpu_events[0] == ("scissor", 0, 0, 640, 480) and gpu_events[1] == ("begin", 0) and gpu_events[-1] == ("end",)
    rects = [e for e in gpu_events if e[0] == "rect"]
    assert rects[0] == ("rect", (0x11, 0x11, 0x22, 0xcc), (30, 38, 580, 28))
    assert rects[1] == ("rect", (0x22, 0xcc, 0xff, 0xcc), (30, 38, 580, 1))
    assert len(rects) > 50, f"expected banner bg + border + 2x text spans, got {len(rects)}"
    call_thumb(MOD_BASE + off_off, 0)
    assert struct.unpack("<I", mu.mem_read(GFXENG_VA + 0x22c, 4))[0] == cb_reg, "OFF keeps callback linked (no blx 0 race)"
    assert u32(hub + 8 + 2 * 4) == 0, "OFF clears this mod's hub slot"
    gpu_events.clear(); prev_hits.clear()
    call_thumb(cb_reg)
    assert len(prev_hits) == 1 and gpu_events == [], "OFF pass-through forwards to prev_cb and draws nothing"
    # A refusal is readable in GPU mode too, and stays until the first key
    others("AC_ARRI", 0)
    arm()
    gpu_events.clear()
    call_thumb(cb_reg)
    dots = {(x + a, y + b) for _, c, (x, y, w, h) in [e for e in gpu_events if e[0] == "rect"][5:] for a in range(w) for b in range(h)}
    assert banner_text.read(lambda x, y: (x, y) in dots, GLYPHS) == ARRI, "GPU banner names the other mod"
    assert push(0x15010102) and push(0x15010092)
    gpu_events.clear()
    call_thumb(cb_reg)
    assert gpu_events == [] and bytes(mu.mem_read(MOVIE_VA, OSD_SIZE)) == bytes(OSD_SIZE), "gone with the first key"
    others("AC_STOCK", 0)
    call_thumb(MOD_BASE + off_off, 0)
    maps_bytes = saved_maps_g
    print("Movie-mode GPU postRender banner: zero /dev/mem writes, chained callback, bg+border+text: OK")

    # L. The lock with the GPU banner, where no keeper thread runs (2026-12-24): the 10 s, and nothing left on the screen
    def draw():
        gpu_events.clear()
        call_thumb(cb_reg)
        return [e for e in gpu_events if e[0] == "rect"]
    stock_tables()
    mu.mem_write(KIT, bytes(KIT_LEN))
    cam = types.SimpleNamespace(on=arm, off=lambda: call_thumb(MOD_BASE + off_off, 0), key=push, draw=draw, screen=screen,
                                look=lambda: u32(KIT + 16), log=lambda: b"".join(LOGW).decode(), clock=CLOCK)
    refuse, mend = lambda: others("AC_ARRI", 0), lambda: others("AC_STOCK", 0)
    LOGW.clear(); kev["clone"].clear()
    banner_lock.check_idle_lock(cam, refuse, mend)
    assert kev["clone"] == [], "without a thread"
    print("GPU banner: locks after 10 s without a d-pad press, at a frame or at the next event: OK")
    banner_lock.check_clean_screen(cam, refuse, mend)
    assert "paint_fp" not in cam.log(), cam.log()
    screen.known(False)                                   # not the 4.04 bytes: logged, the count is never written
    mu.mem_write(MOD_BASE + csz, bytes(bss)); arm()
    assert "paint_fp" in cam.log() and len(draw()) > 50 and not push(0x15010062) and draw() == [] and screen.count() == 0
    cam.off()
    assert screen.count() == 0
    print("GPU banner: one full repaint by Sony after the lock, no piece of it left: OK")

    print("\nALL DUAL-SIDE UNICORN TESTS PASSED! FilmSims3D.mod + A7 III LIRO 3D LUT hook verified!")

if __name__ == "__main__":
    main()
