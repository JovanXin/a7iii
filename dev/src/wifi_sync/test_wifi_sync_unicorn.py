#!/usr/bin/env python3
"""Runs the finished WiFiSync.mod (ARM code, as packed) against the libraries and im.elf of firmware 4.04.

Real: the mod, its hook as the loader writes it, Sony's code bytes that it checks, im.elf's sleep code and its table.
Simulated: Linux (files, sockets, driver loading, processes, time), Sony's functions that the mod calls, the memory cards, the radio
(a network that is there or not) and the other side of the network. Threads change whenever one of them waits.
FW_LIB = folder with libObj.so, libmpr.so, viewUnified2.so, libInfraFsys.so and im.elf from firmware 4.04, or several with : between them
(default: fw404/lib and fw404/lib2 of the lab).
"""
import importlib.util
import json
import os
import pathlib
import re
import struct
import sys
import tempfile
import time
import zlib

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_MEM_WRITE, UC_MODE_THUMB, Uc, UcError
from unicorn import arm_const as A

import core_ram
import test_photos as tp

HERE = pathlib.Path(__file__).resolve().parent
MOD = HERE / "build/WiFiSync.mod"
LIB = [pathlib.Path(x) for x in (os.environ.get("FW_LIB") or f"{HERE.parents[2]}/fw404/lib:{HERE.parents[2]}/fw404/lib2").split(":")]
REF = {"libObj.so": 0x062C0000, "libmpr.so": 0x075EF000, "viewUnified2.so": 0x1436C000, "libInfraFsys.so": 0x04C50000}
LIVE = {"libObj.so": 0x09000000, "libmpr.so": 0x0B000000, "viewUnified2.so": 0x18000000, "libInfraFsys.so": 0x07000000}
CODE, HEAP, STACKS, MAPS, HALT = 0x50000000, 0x51000000, 0x52000000, 0x54000000, 0x5F000000
R = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(13)]
SP, LR, PC, CPSR = A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC, A.UC_ARM_REG_CPSR
GE, CANVAS, REC, EVM, NAMES = (HEAP + x for x in (0x10000, 0x20000, 0x30000, 0x31000, 0x32000))
AT = {n: next((p / n for p in LIB if (p / n).exists()), LIB[0] / n) for n in (*REF, "im.elf")}
FILES = {n: AT[n].read_bytes() for n in AT}
GOT = {"open": 0x151E8, "close": 0x151D0}
# physical pages: variables, faces, and the pieces of code by which the camera core is recognised
CORE_MAPS = [(0x041DD, 0xE000), (0x045FF, 0x1000)] + [(p, 0x1000) for p in (0x035C6, 0x03744, 0x03762, 0x03731, 0x03748, 0x03BD8)]
AVCAM = next((p.parent / "av-cam.bin" for p in LIB if (p.parent / "av-cam.bin").exists()), None)      # the camera core of 4.04
SECRET, OWN_SECRET = "Quarz Pfeil 77", "sieben kleine Wale"
N = 0


def ok(what, cond, more=""):
    global N
    N += 1
    if not cond:
        raise SystemExit(f"FAILED: {what} {more}")


def parse_mod(raw):
    magic, ver, flags, name, csz, _, bss, on, off, nh = struct.unpack_from("<III32sIIIIII", raw)
    assert magic == 0x444F4D53 and ver == 2 and nh == 1
    va, n, fix = struct.unpack_from("<IBB", raw, 68)
    stock, new = raw[76:92], raw[92:108]
    pos = 108
    code = bytearray(raw[pos:pos + csz])
    pos += csz
    m, nlib, nrel = struct.unpack_from("<IHH", raw, pos)
    assert m == 0x31434C52
    pos += 8
    libs = []
    for _ in range(nlib):
        lo, _ = struct.unpack_from("<II", raw, pos)
        lib = raw[pos + 8:pos + 32].split(b"\0")[0].decode()
        assert lo == REF[lib]
        libs.append(LIVE[lib] - lo)
        pos += 32
    for _ in range(nrel):
        e, = struct.unpack_from("<I", raw, pos)
        pos += 4
        o = e & 0xFFFFFF
        struct.pack_into("<I", code, o, (struct.unpack_from("<I", code, o)[0] + libs[e >> 24]) & 0xFFFFFFFF)
    return dict(name=name.split(b"\0")[0].decode(), flags=flags, code=code, bss=bss, on=on, off=off, hook=(va, n, fix, stock, new), tail=raw[pos:])


M = parse_mod(MOD.read_bytes())
ok("name, settings page", M["name"] == "Wi-Fi Sync" and b"SMNU" in M["tail"])
with (HERE / "build/wifi_sync.elf").open("rb") as f:
    SYM = {s.name: s["st_value"] for s in ELFFile(f).get_section_by_name(".symtab").iter_symbols()}
API = [int(a, 16) for a in re.findall(r"\.word (0x[0-9a-f]+)\s*/\*", (HERE / "wifi_sync_trampoline.S").read_text().split("\nwm_api:")[1])]
SRC = (HERE / "wifi_sync.c").read_text()
NAMES_A = re.findall(r"A_\w+", re.search(r"enum \{ (A_EV_CTOR.*?)A_N \}", SRC, re.S)[1])


def live(ref):
    lib = next(k for k, b in REF.items() if b <= ref < b + 0x2000000 and not any(b < o <= ref for o in REF.values()))
    return ref - REF[lib] + LIVE[lib]


ADDR = {}
_seen = [n for n in dict.fromkeys(NAMES_A) if n != "A_FN"]
ADDR = {n: live(a) for n, a in zip(_seen, API)}
ok("address table", len(API) == 28 and len(_seen) == 28, f"{len(API)} {len(_seen)}")


def struct_offsets():
    """Offsets of struct wm: from the compiler itself (a tiny object file with the numbers)."""
    names = ["cfg", "on", "worker", "radio", "live", "mods", "err", "sleeping", "waiting", "ui_busy", "writes", "wpa", "dhcp", "net", "pass", "own_pass",
             "text", "text_ver", "show", "mem", "w", "pg_path", "powered", "gfxeng"]
    core = ["pin", "key", "gen", "ask_pin", "left", "total", "held", "sending", "clients"]
    with tempfile.TemporaryDirectory() as t:
        c = pathlib.Path(t) / "o.c"
        c.write_text(f'#include "{HERE}/wifi_sync.c"\nconst unsigned OFFS[] = {{' + ",".join([f"__builtin_offsetof(struct wm, {n})" for n in names] +
                     [f"__builtin_offsetof(struct wm, w.{n})" for n in core] + ["sizeof(struct wm)"]) + "};\n")
        import subprocess
        subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "thumb-linux-gnueabi", "-mcpu=cortex_a5", "-ffreestanding", "-fpie", "-Os", "-fomit-frame-pointer", "-Wno-everything",
                        "-I", HERE, "-c", c, "-o", c.with_suffix(".o")], check=True)
        with c.with_suffix(".o").open("rb") as f:
            e = ELFFile(f)
            s = next(s for s in e.get_section_by_name(".symtab").iter_symbols() if s.name == "OFFS")
            v = struct.unpack(f"<{len(names) + len(core) + 1}I", e.get_section(s["st_shndx"]).data()[s["st_value"]:s["st_value"] + 4 * (len(names) + len(core) + 1)])
    return dict(zip(names + ["w_" + n for n in core] + ["size"], v))


O = struct_offsets()


class Thread:
    n = 0

    def __init__(self, sim, pc, args=(), name=""):
        Thread.n += 1
        self.name, self.wake, self.done, self.ret = name, 0, False, None
        self.regs = dict.fromkeys(R, 0)
        self.regs.update(zip(R, args))
        self.regs.update({SP: STACKS + (Thread.n % 12 + 1) * 0x20000 - 64, LR: HALT | 1, PC: pc | 1, CPSR: 0x30})


class Sock:
    def __init__(self, kind):
        self.kind, self.at, self.listening, self.inbox, self.out, self.closed, self.ended, self.queue = kind, None, False, b"", b"", False, False, []


class Sim:
    def __init__(self, cfg=(0, 0, 0, 0, 0), card=None, text=None, networks=("Heimnetz ü",), local=False, spoil=None, loaded=(), pattern=10, high=0):
        self.mu = mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        mu.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_A15)
        for n, raw in FILES.items():
            base = LIVE.get(n, 0)
            top = 0
            segs = [s for s in ELFFile(open(AT[n], "rb")).iter_segments() if s["p_type"] == "PT_LOAD"]
            top = max(s["p_vaddr"] + s["p_memsz"] for s in segs)
            low = min(s["p_vaddr"] for s in segs) & ~0xFFF
            mu.mem_map(base + low, (top - low + 0xFFFF) & ~0xFFF)
            for s in segs:
                mu.mem_write(base + s["p_vaddr"], raw[s["p_offset"]:s["p_offset"] + s["p_filesz"]])
        for at, n in ((HEAP, 0x100000), (STACKS, 0x200000), (HALT, 0x1000)):
            mu.mem_map(at, n)
        size = (len(M["code"]) + M["bss"] + 0xFFF) & ~0xFFF
        mu.mem_map(CODE, size)
        mu.mem_write(CODE, bytes(M["code"]))
        self.bss = CODE + SYM["__smod_bss"]
        ok("room for the variables", O["size"] <= M["bss"] and self.bss + M["bss"] <= CODE + size + 0xFFF)
        mu.mem_write(self.bss, bytes(cfg))
        va, n, fix, stock, new = M["hook"]
        self.hook_at = live(va)
        ok("Sony's bytes at the hook", mu.mem_read(self.hook_at, n) == stock[:n])
        new = bytearray(new[:n])
        if fix != 0xFF:
            struct.pack_into("<I", new, fix, struct.unpack_from("<I", new, fix)[0] + CODE)
        mu.mem_write(self.hook_at, bytes(new))
        mu.mem_write(ADDR["A_EV_MGR"], struct.pack("<I", EVM))
        rec = bytearray(0x200)
        rec[0:10] = b"Wi-Fi Sync"
        rec[0x8C], rec[0x8D] = 2, 1
        struct.pack_into("<3I", rec, 0x94, len(M["code"]), M["bss"], CODE)
        mu.mem_write(REC, bytes(rec))
        # drives: A = slot 1, B = built-in memory, C = slot 2
        for i, dev in ((0, b"/dev/mmca1"), (1, b"/dev/nflasha23"), (2, b"/dev/mmcb1")):
            at = NAMES + 0x1000 * (i + 1)
            mu.mem_write(ADDR["A_FSYS"] + 4 * i, struct.pack("<I", at))
            mu.mem_write(at + 0x954, dev + b"\0")
        self.cards = {"A": card, "C": None}
        if card is not None and text is not None:
            (pathlib.Path(card) / "WIFISYNC.TXT").write_bytes(text)
        self.files, self.dirs = {}, {"/tmp_bt", "/tmp_bt/mods"}
        if local:
            self.dirs.add("/tmp_bt/wifisync")
            self.files["/tmp_bt/wifisync/only_local"] = bytearray(b"1\n")
        self.sys = {"/usr/share/network/nvram/low/bcm4339_L_10.txt": b"# radio file", "/usr/share/network/nvram/high/bcm4339_H_03.txt": b"# radio file"}
        self.networks, self.loaded, self.pattern, self.high = networks, list(loaded), pattern, high
        self.sony_mods = set(loaded)
        self.fds, self.next_fd, self.maps = {}, 20, MAPS
        self.now, self.threads, self.cur = 5000, [], None
        self.log, self.calls, self.procs, self.pin, self.drv_log, self.rects = [], [], {}, 0x11, [], []
        self.handles, self.find, self.capture, self.path_word = {}, None, 0, 2
        self.cam_ram, self.cam_code, self.cam_maps = None, b"", []       # the camera core, for test_focus_frames
        self.ip, self.flags, self.net_up_at, self.stubborn, self.speed, self.since, self.used = 0, 0, None, set(), 0, 0, 0
        self.secret_seen, self.mem_pages, self.unmapped, self.fork = [], {}, [], None
        self.sockets, self.power_file, self.steps = [], 0, 0
        self.card_reads = 0
        self.fn = {ADDR[n]: getattr(self, "f_" + n[2:].lower(), None) for n in _seen[:24]}
        for n in _seen[:24]:
            if ADDR[n] & ~1 not in (self.hook_at,):
                mu.hook_add(UC_HOOK_CODE, self.on_call, None, ADDR[n] & ~1, ADDR[n] & ~1)
        # im.elf's own table entries for open and close, as the dynamic linker has filled them in
        self.libc = {"open": HALT + 0x100, "close": HALT + 0x200}
        for k, at in GOT.items():
            mu.mem_write(at, struct.pack("<I", self.libc[k]))
        mu.hook_add(UC_HOOK_CODE, self.on_halt, None, HALT, HALT + 0xFFF)
        mu.hook_add(UC_HOOK_CODE, self.on_write_goes_on, None, live(0x07E46080), live(0x07E46080))
        mu.hook_add(UC_HOOK_INTR, self.on_svc)
        mu.hook_add(UC_HOOK_MEM_INVALID, self.on_bad)
        self.foreign = []
        for n, b in LIVE.items():
            mu.hook_add(UC_HOOK_MEM_WRITE, self.on_foreign, None, b, b + len(FILES[n]) + 0x400000)
        mu.hook_add(UC_HOOK_MEM_WRITE, self.on_foreign, None, 0x8000, 0x8000 + 0x10000)
        self.stock_image = {n: bytes(mu.mem_read(b, 0x400000 if n != "libInfraFsys.so" else 0xA0000)) for n, b in LIVE.items()}
        if spoil:
            at, val = spoil
            b = mu.mem_read(at, 1)[0]
            mu.mem_write(at, bytes([b ^ 1 if val is None else val]))
        self.im_before = bytes(mu.mem_read(0x8000, 0xE000))
        self.core = None

    # ---------------- plumbing
    def r(self, i):
        return self.mu.reg_read(R[i])

    def u32(self, at):
        return struct.unpack("<I", self.mu.mem_read(at, 4))[0]

    def cstr(self, at):
        b = b""
        while not b.endswith(b"\0"):
            b += bytes(self.mu.mem_read(at + len(b), 1))
        return b[:-1].decode("utf-8", "replace")

    def v(self, name):
        return self.u32(self.bss + O[name])

    def line(self, i):
        return bytes(self.mu.mem_read(self.bss + O["text"] + 44 * i, 44)).split(b"\0")[0].decode()

    @property
    def box(self):
        return [x for x in map(self.line, range(3)) if x]

    def on_bad(self, mu, access, at, size, val, _):
        raise SystemExit(f"FAILED: memory {at:#x} touched at pc {mu.reg_read(PC):#x} (code +{mu.reg_read(PC) - CODE:#x}) lr +{mu.reg_read(LR) - CODE:#x}")

    def on_foreign(self, mu, access, at, size, val, _):
        self.foreign.append((at, size, val & 0xFFFFFFFF))

    def ret(self, v=0):
        lr = self.mu.reg_read(LR)
        self.mu.reg_write(R[0], v & 0xFFFFFFFF)
        self.mu.reg_write(PC, lr)
        self.mu.reg_write(CPSR, (self.mu.reg_read(CPSR) & ~0x20) | (0x20 if lr & 1 else 0))

    def on_call(self, mu, at, size, _):
        for n in _seen[:24]:
            if ADDR[n] & ~1 == at:
                f = getattr(self, "f_" + n[2:].lower(), None)
                self.calls.append(n)
                return self.ret(f() if f else 0)

    def on_halt(self, mu, at, size, _):
        if at == HALT:
            self.cur.done, self.cur.ret = True, self.r(0)
            mu.emu_stop()
        elif at in (HALT + 0x100, HALT + 0x200):                       # libc's own open and close
            self.calls.append("libc")
            self.ret(0)

    def on_write_goes_on(self, mu, at, size, _):
        self.wrote = [mu.reg_read(x) for x in (R[0], R[1], R[4], R[5], R[7], SP)]
        self.cur.done = True
        mu.emu_stop()

    # ---------------- Sony's functions
    def f_ev_ctor(self): return self.r(0)
    def f_ev_push(self): return 0
    def f_new(self): return HEAP + 0x40000
    def f_pthread_detach(self): return 0
    def f_ge_inst(self): return GE
    def f_canvas(self): return CANVAS
    def f_awake(self): return 0
    def f_capture(self): return self.capture

    def f_pthread_create(self):
        self.mu.mem_write(self.r(0), struct.pack("<I", 77))
        self.threads.append(Thread(self, self.r(2), (self.r(3),), "worker"))
        return 0

    def f_fillrect(self):
        self.rects.append(struct.unpack("<4h", self.mu.mem_read(self.r(2), 8)))
        return 0

    def f_backup(self):
        v = {0x00A50006: bytes([self.pattern]), 0x01071563: bytes([self.high]), 0x013E0022: b"\x01\x0b"}[self.r(0)]
        self.mu.mem_write(self.r(1), v)
        return 0

    def f_drives(self): return sum(1 << (ord(c) - 65) for c, p in self.cards.items() if p) | 2

    def host(self, p):
        root = self.cards.get(p[0])
        return pathlib.Path(root) / p[3:] if root and p[1:3] == ":/" else None

    def f_open(self):
        p = self.host(self.cstr(self.r(0)))
        ok("files are only opened for reading", self.r(2) == 1)
        if not p or not p.is_file():
            return -2
        h = len(self.handles) + 1
        self.handles[h] = [p.read_bytes(), 0]
        self.mu.mem_write(self.r(1), struct.pack("<I", h))
        return 0

    def f_read(self):
        f = self.handles[self.r(0)]
        b = f[0][f[1]:f[1] + self.r(2)]
        self.mu.mem_write(self.r(1), b)
        f[1] += len(b)
        self.card_reads += 1
        ok("no reading while the camera is busy", not self.v("w_held"))
        return len(b)

    def f_close(self):
        self.handles[self.r(0)] = None
        return 0

    def f_seek(self):
        sp = self.mu.reg_read(SP)
        whence, out = struct.unpack("<2I", self.mu.mem_read(sp, 8))
        ok("seek is called the way Sony wants it", whence == 0 and out == 0 and self.r(3) == 0)
        self.handles[self.r(0)][1] = self.r(2)
        return 0

    def entry(self, at):
        if not self.find:
            return 2
        p = self.find.pop(0)
        st = p.stat()
        t = time.localtime(st.st_mtime)
        self.mu.mem_write(at, bytes(0x40))
        self.mu.mem_write(NAMES + 0x800, p.name.encode() + b"\0")
        self.mu.mem_write(at, struct.pack("<I4xQ", NAMES + 0x800, 0 if p.is_dir() else st.st_size))
        self.mu.mem_write(at + 0x14, struct.pack("<2H", (t.tm_year - 1980) << 9 | t.tm_mon << 5 | t.tm_mday, t.tm_hour << 11 | t.tm_min << 5 | t.tm_sec // 2))
        self.mu.mem_write(at + 0x26, bytes([0x10 if p.is_dir() else 0x20]))
        return 0

    def f_first(self):
        p = self.cstr(self.r(0))
        d = self.host(p[:-2])
        ok("search as Sony does it", self.r(1) == 0x80 and p.endswith("/*") and self.r(2) % 8 == 0)
        self.mu.mem_write(self.r(2), bytes(2112))                      # Sony's function uses all of it
        if not d or not d.is_dir():
            return -5
        self.find = sorted(d.iterdir())
        return self.entry(self.r(2))

    def f_next(self): return self.entry(self.r(0))

    # ---------------- Linux
    def on_svc(self, mu, no, _):
        if self.core and self.core.owns(mu.reg_read(PC)):
            return self.core.svc(mu)
        n, a = mu.reg_read(R[7]), [self.r(i) for i in range(6)]
        name = {1: "exit", 3: "read", 4: "write", 5: "open", 6: "close", 10: "unlink", 11: "execve", 19: "lseek", 37: "kill", 39: "mkdir", 54: "ioctl", 63: "dup2",
                91: "munmap", 97: "setpriority", 114: "wait4", 120: "clone", 128: "init_module", 129: "delete_module", 144: "msync", 156: "sched", 162: "nanosleep",
                168: "poll", 175: "sigmask", 192: "mmap2", 221: "fcntl", 263: "clock", 281: "socket", 282: "bind", 284: "listen", 285: "accept", 286: "getsockname", 290: "sendto",
                292: "recvfrom", 293: "shutdown", 294: "setsockopt", 0xF0002: "cacheflush"}.get(n)
        if not name:
            raise SystemExit(f"FAILED: unknown call to Linux {n:#x} at +{mu.reg_read(PC) - CODE:#x}")
        v = getattr(self, "s_" + name)(*a)
        if v is not None:
            mu.reg_write(R[0], v & 0xFFFFFFFF)

    def fd(self, x):
        self.next_fd += 1
        self.fds[self.next_fd] = x
        return self.next_fd

    def s_open(self, p, flags, mode, *_):
        p = self.cstr(p)
        if self.fork:
            return 9
        if p == "/proc/modules":
            return self.fd(["r", "".join(f"{m} 1000 0 - Live 0x0\n" for m in self.loaded).encode(), 0])
        if p in ("/dev/mem", "/dev/gpio", "/dev/urandom", "/sys/power/state"):
            return self.fd([p, b"", 0])
        if p.startswith("/usr/kmod/"):
            return self.fd(["ko", p, 0])
        if p in self.sys:
            return self.fd(["r", self.sys[p], 0])
        if p in ("/usr/share/network/nvram/low/bcm4339_L_00.txt",) or p.startswith("/usr/"):
            return -2
        if flags & 0x40:
            if flags & 0x80 and p in self.files or p.rsplit("/", 1)[0] not in self.dirs:
                return -17
            self.files.setdefault(p, bytearray())
            if p.startswith("/tmp_bt/wifisync"):
                ok("own files are private", mode & 0o077 == 0, oct(mode))
        if p not in self.files:
            return -2
        return self.fd(["f", p, 0])

    def s_read(self, fd, buf, n, *_):
        f = self.fds[fd]
        if f[0] == "/dev/urandom":
            b = bytes((zlib.crc32(f"{self.now}{len(self.log)}{i}".encode()) & 0xFF) for i in range(n))
        else:
            src = f[1] if f[0] == "r" else bytes(self.files[f[1]])
            b = src[f[2]:f[2] + n]
            f[2] += len(b)
        self.mu.mem_write(buf, b)
        return len(b)

    def s_write(self, fd, buf, n, *_):
        b = bytes(self.mu.mem_read(buf, n))
        f = self.fds[fd]
        ok("writes only into its own files", f[0] == "f" and f[1].startswith(("/tmp_bt/wifisync/", "/tmp_bt/mods/wifi_sync.log")), str(f))
        self.files[f[1]] += b
        if f[1].endswith(".log"):
            self.log.append(b.decode().strip())
        return n

    def s_close(self, fd, *_):
        if self.fork:
            self.fork["closed"].add(fd)
            return 0
        f = self.fds.pop(fd, None)
        if isinstance(f, Sock):
            f.closed = True
        return 0 if f is not None else -9

    def s_unlink(self, p, *_):
        p = self.cstr(p)
        ok("deletes only its own files", p.startswith("/tmp_bt/wifisync/"), p)
        return 0 if self.files.pop(p, None) is not None else -2

    def s_mkdir(self, p, mode, *_):
        ok("private folder", mode == 0o700)
        self.dirs.add(self.cstr(p))
        return 0

    def s_lseek(self, fd, off, whence, *_): return 4096 if self.fds[fd][0] == "ko" else -29

    def s_mmap2(self, at, n, prot, flags, fd, off):
        size = (n + 0xFFF) & ~0xFFF
        a = self.maps
        self.maps += size + 0x1000                                    # a hole behind every piece: whoever runs over it is caught
        self.mu.mem_map(a, size)
        self.mem_pages[a] = size
        f = self.fds.get(fd)
        if f and f[0] == "ko":
            self.mu.mem_write(a, f[1].encode() + b"\0")
        if f and f[0] == "/dev/mem":
            if off == 0x04339:
                ok("the page with the camera path, only to read", prot == 1 and n == 0x1000)
                self.path_at = a + 0xE28
                self.mu.mem_write(self.path_at, struct.pack("<I", self.path_word))
            else:
                ok("of the camera core only what af_boxes.h names, only to read, only when a phone asks", self.cam_ram and prot == 1 and (off, n) in CORE_MAPS, f"{off:#x} {n:#x} {prot}")
                self.cam_maps.append((off, a))
                self.fill_core(off, a)
                self.mu.mem_protect(a, size, 1)                       # a write would stop the test
        return a

    def fill_core(self, off, a):
        if off == CORE_MAPS[0][0]: self.mu.mem_write(a, bytes(self.cam_ram.a))
        elif off == CORE_MAPS[1][0]: self.mu.mem_write(a, bytes(self.cam_ram.b))
        else: self.mu.mem_write(a, self.cam_code[(off << 12) - 0x035C6000:][:0x1000])

    def s_munmap(self, a, n, *_):
        ok("gives back what it took", self.mem_pages.pop(a, None) == (n + 0xFFF) & ~0xFFF, hex(a))
        self.unmapped.append((a, n))                                  # really taken away after this thread's turn
        return 0

    def s_ioctl(self, fd, req, arg, *_):
        if self.fds.get(fd, [0])[0] == "/dev/gpio" if not isinstance(self.fds.get(fd), Sock) else False:
            z, group, bit, mode = struct.unpack("<I B3x B3x I", self.mu.mem_read(arg, 16))
            ok("only the chip's own switch", (req, z, group, bit) == (0xC0104702, 0, 9, 18) and mode in (9, 0x11))
            ok("the switch only goes off without the driver", mode == 9 or not self.mods_ours())
            self.pin = mode
            self.drv_log.append("on" if mode == 9 else "off")
            return 0
        if req == 0x5411:
            self.mu.mem_write(arg, struct.pack("<I", 0))
            return 0
        ok("only wlan0", self.cstr(arg) == "wlan0")
        if "bcmdhd" not in self.loaded:
            return -19
        if req == 0x8913:
            self.mu.mem_write(arg + 16, struct.pack("<H", self.flags | (0x40 if self.link() else 0)))
        elif req == 0x8914:
            self.flags = struct.unpack("<H", self.mu.mem_read(arg + 16, 2))[0] & 1
        elif req == 0x8915:
            if not self.address():
                return -99
            self.mu.mem_write(arg + 20, self.address())
        elif req == 0x8916:
            self.own_ip = bytes(self.mu.mem_read(arg + 20, 4))
        elif req == 0x891C:
            self.own_mask = bytes(self.mu.mem_read(arg + 20, 4))
        return 0

    def mods_ours(self): return set(self.loaded) - self.sony_mods
    def proc(self, name): return next((p for p in self.procs.values() if p["argv"][0].endswith(name) and p["alive"]), None)

    def conf(self):
        p = self.proc("wpa_supplicant")
        return p["conf"] if p else ""

    def link(self):
        c = self.conf()
        if not c:
            return False
        if "mode=2" in c:
            return True
        ssid = bytes.fromhex(re.search(r"\nssid=([0-9a-f]+)", c)[1]).decode()
        return ssid in self.networks and self.now - self.proc("wpa_supplicant")["t"] > 3000 and f'psk="{SECRET}"' in c

    def address(self):
        p = self.proc("busybox")
        return bytes([192, 168, 7, 23]) if p and p["argv"][1] == "udhcpc" and self.link() and self.now - p["t"] > 4000 else None

    def s_init_module(self, img, n, opt, *_):
        m = pathlib.Path(self.cstr(img)).stem
        if m in self.loaded:
            return -17
        ok("the chip is on when its driver comes", self.pin == 9)
        self.now += 400 if m == "bcmdhd" else 30
        self.loaded.append(m)
        self.drv_log.append("+" + m)
        self.options = self.cstr(opt) if m == "bcmdhd" else getattr(self, "options", "")
        if m != "bcmdhd":
            ok("no options for the others", self.cstr(opt) == "")
        return 0

    def s_delete_module(self, name, flags, *_):
        m = self.cstr(name)
        ok("never waits for ever, never by force", flags == 0x800)
        ok("only what it loaded itself", m not in self.sony_mods, m)
        if m not in self.loaded:
            return -2
        if m in self.stubborn or self.proc("wpa_supplicant") or self.flags & 1 and m == "bcmdhd":
            return -11
        self.loaded.remove(m)
        self.drv_log.append("-" + m)
        return 0

    def s_clone(self, flags, stack, *_):
        ok("a real new process that borrows the memory", flags == 0x4111 and stack % 8 == 0)
        self.fork = dict(regs={x: self.mu.reg_read(x) for x in (*R, SP, LR, PC, CPSR)}, closed=set(), sig=None)
        self.mu.reg_write(SP, stack)
        return 0

    def s_execve(self, path, argv, envp, *_):
        out = []
        for at in (argv, envp):
            l = []
            while self.u32(at):
                l.append(self.cstr(self.u32(at)))
                at += 4
            out.append(l)
        f, self.fork = self.fork, None
        ok("Sony's files are closed for the new program", f["closed"] >= set(range(3, 1024)) - {9} and f["sig"] == b"\0" * 8)
        pid = 4000 + len(self.procs)
        c = next((bytes(self.files[a[2:]]).decode() for a in out[0] if a.startswith("-c/") and a[2:] in self.files), "")
        self.procs[pid] = dict(argv=out[0], env=out[1], alive=True, t=self.now, conf=c, term=0)
        ok("no password on a command line", not any(SECRET in a or OWN_SECRET in a for a in out[0]))
        for x, v in f["regs"].items():
            self.mu.reg_write(x, v)
        if "mode=2" in c:
            self.files["/tmp_bt/wifisync/wpa.log"] = bytearray(b"wlan0: CTRL-EVENT-CONNECTED - Connection to 02:00 completed\n")
        self.mu.reg_write(R[0], pid)

    def s_exit(self, *_): raise SystemExit("FAILED: the program could not be started")
    def s_dup2(self, a, b, *_): return b
    def s_sigmask(self, how, s, *_):
        if self.fork:
            self.fork["sig"] = bytes(self.mu.mem_read(s, 8))
        return 0

    def s_wait4(self, pid, *_):
        p = self.procs.get(pid)
        if not p:
            return -10
        if p["alive"]:
            return 0
        del self.procs[pid]
        return pid

    def s_kill(self, pid, sig, *_):
        p = self.procs.get(pid)
        ok("only its own programs", p is not None and sig in (9, 15))
        if sig == 9 or not p.get("deaf"):
            p["alive"] = False
        return 0

    def s_msync(self, *_): return 0
    def s_cacheflush(self, *_): return 0
    def s_sched(self, pid, policy, *_): self.sched = (pid, policy); return 0
    def s_setpriority(self, a, b, prio, *_): self.nice = prio; return 0
    def s_fcntl(self, *_): return 0

    def s_clock(self, which, ts, *_):
        self.now += 1
        self.mu.mem_write(ts, struct.pack("<2i", self.now // 1000, self.now % 1000 * 1000000))
        return 0

    def s_nanosleep(self, ts, *_):
        s, ns = struct.unpack("<2i", self.mu.mem_read(ts, 8))
        self.cur.wake = self.now + s * 1000 + ns // 1000000
        self.mu.reg_write(R[0], 0)
        self.mu.emu_stop()

    def s_socket(self, dom, kind, proto, *_):
        ok("only the internet family", dom == 2 and kind & 0x80000)
        s = Sock(kind & 15)
        self.sockets.append(s)
        return self.fd(s)

    def s_bind(self, fd, a, n, *_):
        fam, port, ip = struct.unpack(">HH4s", struct.pack("<H", 0)[:0] + self.mu.mem_read(a, 8))
        self.fds[fd].at = (".".join(map(str, ip)), port)
        return 0

    def s_listen(self, fd, *_): self.fds[fd].listening = True; return 0
    def s_shutdown(self, fd, *_): self.fds[fd].ended = True; return 0
    def s_setsockopt(self, *_): return 0

    def s_getsockname(self, fd, at, n, *_):                           # whoever asks here has come through the camera's own network
        ok("asks about a connection", isinstance(self.fds.get(fd), Sock) and self.u32(n) >= 16)
        self.mu.mem_write(at, struct.pack("<H", 2) + struct.pack(">H", 8765) + bytes([192, 168, 122, 1]) + bytes(8))
        return 0

    def s_accept(self, fd, *_):
        q = self.fds[fd].queue
        return self.fd(q.pop(0)) if q else -11

    def s_poll(self, p, n, ms, *_):
        hits = 0
        for i in range(n):
            fd, ev, _ = struct.unpack("<ihh", self.mu.mem_read(p + 8 * i, 8))
            s = self.fds.get(fd)
            got = 0
            if isinstance(s, Sock):
                got = (1 if s.queue or s.inbox or s.kind == 1 and not s.listening and s.gone else 0) & ev | (4 & ev if self.room() else 0) if not s.listening else (1 if s.queue else 0) & ev
            self.mu.mem_write(p + 8 * i + 6, struct.pack("<h", got))
            hits += got != 0
        if not hits and ms:
            self.cur.wake = self.now + ms
            self.mu.reg_write(R[0], 0)
            self.mu.emu_stop()
            return None
        return hits

    def s_recvfrom(self, fd, buf, n, flags, addr, alen):
        s = self.fds[fd]
        if s.kind == 2:
            if not s.queue:
                return -11
            d = s.queue.pop(0)
            self.mu.mem_write(buf, d)
            self.mu.mem_write(addr, struct.pack(">HH4s", 0x0200, 4242, bytes([192, 168, 7, 9])))
            return len(d)
        b, s.inbox = s.inbox[:n], s.inbox[n:]
        self.mu.mem_write(buf, b)
        return len(b) if b else 0 if s.gone else -11

    def s_sendto(self, fd, buf, n, flags, addr, alen):
        s = self.fds[fd]
        n = min(n, self.room())
        if not n:
            return -11
        b = bytes(self.mu.mem_read(buf, n))
        self.used += n if self.speed else 0
        s.out += b
        return len(b)

    def room(self):
        """How much the network takes right now (speed: bytes per millisecond, 0 = everything)"""
        if not self.speed:
            return 1 << 30
        self.used = max(0, self.used - (self.now - self.since) * self.speed)
        self.since = self.now
        return 20000 - self.used if self.used <= 16000 else 0

    # ---------------- running
    def turn(self, t):
        self.cur = t
        self.mu.reg_write(CPSR, t.regs[CPSR])                          # first: it chooses which stack pointer is meant
        for x, v in t.regs.items():
            self.mu.reg_write(x, v)
        t.wake = 0
        try:
            self.mu.emu_start(t.regs[PC] | (1 if t.regs[CPSR] & 0x20 else 0), 0xFFFFFFF0, count=60_000_000)
        except UcError as e:
            raise SystemExit(f"FAILED: {e} at +{self.mu.reg_read(PC) - CODE:#x}, lr +{self.mu.reg_read(LR) - CODE:#x}")
        t.regs = {x: self.mu.reg_read(x) for x in (*R, SP, LR, PC, CPSR)}
        if t.regs[PC] & ~1 == HALT and not t.done:                    # Unicorn stops there by itself after core_sim used it as an end
            t.done, t.ret = True, t.regs[R[0]]
        ok("a thread waits or ends, it does not spin", t.done or t.wake, f"{t.name} pc {t.regs[PC]:#x} (+{t.regs[PC] - CODE:#x}) lr {t.regs[LR]:#x} r7 {t.regs[R[7]]:#x}")

    def run(self, until=None, ms=60000):
        """Lets all threads run until something is true, or so many milliseconds of the camera's time."""
        end = self.now + ms
        while self.now < end:
            if until and until():
                return True
            live_ = [t for t in self.threads if not t.done]
            if not live_:
                break
            t = min(live_, key=lambda t: t.wake)
            self.now = max(self.now, t.wake)
            self.turn(t)
            self.threads = [t for t in self.threads if not t.done]
        return bool(until and until())

    def call(self, pc, *args, name="ui"):
        """One of Sony's threads calls something; the others go on whenever it waits."""
        t = Thread(self, pc, args, name)
        self.threads.append(t)
        ok(f"{name} comes back", self.run(lambda: t.done, 120000))
        self.free_pages()
        return t.ret

    def free_pages(self):
        for a, n in self.unmapped:
            self.mu.mem_unmap(a, (n + 0xFFF) & ~0xFFF)
        self.unmapped = []

    def on(self):
        t = Thread(self, CODE + M["on"], (1,), "on")
        t.regs[R[4]] = REC
        self.threads.append(t)
        ok("ON comes back", self.run(lambda: t.done))
        return self.mu.mem_read(REC + 0x8E, 1)[0]

    def loader(self, path):
        """From here on the real loader switches the mod: its own code, a record as its load() leaves it, Sony's bytes at the hook."""
        os.environ["CORE_BIN"] = str(path)
        spec = importlib.util.spec_from_file_location("core_sim_" + path.parent.name, HERE.parent / "mod_common/core_sim.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        va, n, fix, stock, _ = M["hook"]
        own = bytes(self.mu.mem_read(self.hook_at, n))
        self.mu.mem_write(self.hook_at, stock[:n])
        self.cur = Thread(self, HALT)
        self.core = m.CoreSim(self.mu, HALT, STACKS + 0x1FFF00, M["name"], CODE, len(M["code"]), M["bss"], M["on"], M["off"], M["flags"])
        self.core.hook(self.hook_at, stock[:n], own)
        self.core.on, self.core.off = m.ENABLE, m.TOGGLE

    def press(self):
        """One press on Mod Status; the loader's text behind the name afterwards"""
        on = self.core.byte(0x8D)
        self.call(self.core.BASE + (self.core.off if on else self.core.on), self.core.REC, name="press")
        return self.core.state()

    def off(self):
        t0 = self.now
        self.call(CODE + M["off"], 0, name="off")
        return self.now - t0

    def draw(self):
        self.rects = []
        self.call(CODE + SYM["wm_draw"], name="draw")
        return self.rects

    def http(self, path, method="GET", body=b"", key=None, wait=20000):
        s = Sock(1)
        s.gone = False
        head = f"{method} {path} HTTP/1.1\r\nHost: x\r\n" + (f"X-Sync-Key: {key}\r\n" if key else "") + (f"Content-Length: {len(body)}\r\n" if body else "") + "\r\n"
        s.inbox = head.encode() + body
        door = next(x for x in self.fds.values() if isinstance(x, Sock) and x.listening)
        door.queue.append(s)
        self.last = s
        if wait:
            ok(f"{path} is answered", self.run(lambda: s.closed or s.ended, wait), str(self.box))
            return self.parts(s)

    @staticmethod
    def parts(s):
        h, _, b = s.out.partition(b"\r\n\r\n")
        return int(h.split()[1]), b, h.decode()

    def up(self, state):
        ok(f"the page is open ({state})", self.run(lambda: self.v("radio") == state and any(isinstance(x, Sock) and x.listening for x in self.fds.values())), str((self.v("radio"), self.box, self.log)))

    def clean(self, what):
        """Everything as before the mod"""
        self.free_pages()
        mu = self.mu
        ok(f"{what}: worker gone", self.v("worker") == 0 and not self.threads)
        ok(f"{what}: im.elf as before", bytes(mu.mem_read(0x8000, 0xE000)) == self.im_before)
        ok(f"{what}: drivers as before", set(self.loaded) == self.sony_mods and self.pin == 0x11, str(self.loaded))
        ok(f"{what}: no program left", not any(p["alive"] for p in self.procs.values()))
        ok(f"{what}: nothing open", not self.fds and not any(h for h in self.handles.values()), str(self.fds))
        ok(f"{what}: no files left but the log", all(p == "/tmp_bt/mods/wifi_sync.log" or p.endswith("only_local") for p in self.files), str(list(self.files)))
        ok(f"{what}: memory given back", all(n == 0x1000 for n in self.mem_pages.values()) and len(self.mem_pages) <= 2, str(self.mem_pages))   # the two hub pages stay
        ok(f"{what}: passwords wiped", not any(bytes(mu.mem_read(self.bss + O[k], 64)).strip(b"\0") for k in ("pass", "own_pass")))
        paint = ADDR["A_PAINT_N"]
        ok(f"{what}: Sony's libraries only touched at the repaint counter", all(a == paint or self.core and self.hook_at <= a < self.hook_at + 12 for a, _, _ in self.foreign if a >= LIVE["libInfraFsys.so"]), str([hex(a) for a, _, _ in self.foreign][:5]))
        everything = "\n".join(self.log)
        ok(f"{what}: no password in the log", SECRET not in everything and OWN_SECRET not in everything)


def cards(tmp):
    c = tmp / "card"
    j1, j2, a1 = tp.jpeg(1)[0], tp.jpeg(2)[0], tp.arw(1, 400_000)[0]
    tp.put(c, "100MSDCF", "DSC00001.JPG", j1, "2026-12-24 10:00:00")
    tp.put(c, "100MSDCF", "DSC00001.ARW", a1, "2026-12-24 10:00:02")
    tp.put(c, "100MSDCF", "DSC00002.JPG", j2, "2026-12-24 11:00:00")
    return c, j1, j2, a1


TEXT = f"\ufeff# my camera\r\nnetwork = Heimnetz ü\r\npassword={SECRET}\r\npin=8642\r\nname=Meine-A7\r\n".encode()


def items(s, key=None):
    j = json.loads(s.http("/api/list?from=0", key=key)[1])
    return {f"{n}.{'JPG' if k == 0 else 'ARW'}": f"{i}-{w:x}-{z:x}" for i, d, n, k, z, w, v in j["items"]}


def test_refuses(tmp):
    """One changed byte in any place that the mod relies on: ERR, and nothing at all is touched."""
    places = [(n, ADDR[n] & ~1) for n in _seen[:24]] + [(hex(a), a) for a in (0x9548, 0x9548 + 91, 0xC22E, 0xC22E + 5, 0x912C, 0x90E4 + 11)]
    for n, at in places:
        s = Sim(spoil=(at + (3 if at > 0x100000 else 0), None))
        s.fn = {}
        ok(f"{n} changed: ERR", s.on() == 1, n)
        ok(f"{n} changed: nothing started", not s.threads and not s.procs and not s.fds and not s.loaded and not s.mem_pages and not s.foreign, n)
    s = Sim(card=None)                                                # Recipe Lab is ON: the loader's jump stands in front of EventManager::push
    push = ADDR["A_EV_PUSH"] & ~1
    s.mu.mem_write(push, bytes.fromhex("dff804f000bf00bf") + struct.pack("<I", HALT + 0x301))
    ok("Recipe Lab before it: ON", s.on() == 0)
    s.up(3)
    s.off()
    s.clean("Recipe Lab before it")
    for b in ("dff804f000bf00be", "dff808f000bf00bf"):
        s = Sim()
        s.mu.mem_write(push, bytes.fromhex(b) + struct.pack("<I", HALT + 0x301))
        ok("another jump: ERR", s.on() == 1 and not s.threads)
    s = Sim()
    ok("unchanged: ON", s.on() == 0)
    s.off()
    s.clean("ON and OFF at once")


def test_saved_network(tmp):
    c, j1, j2, a1 = cards(tmp / "a")
    s = Sim(card=c, text=TEXT)
    ok("ON", s.on() == 0)
    ok("im.elf's table points to the mod", s.u32(GOT["open"]) == CODE + SYM["wm_im_open"] | 1 and s.u32(GOT["close"]) == CODE + SYM["wm_im_close"] | 1)
    s.up(2)
    ok("ordinary rank, nice", s.sched == (0, 0) and s.nice == 10)
    ok("Sony's order of drivers", s.drv_log == ["off", "on", "+wlanIrq", "+compat", "+cfg80211", "+mmc_core", "+mmcioWrapper", "+bcmdhd"], str(s.drv_log))
    ok("Sony's radio file for this body", s.options == "firmware_path=/usr/wlan/bcm/bcm4339.bin nvram_path=/usr/share/network/nvram/low/bcm4339_L_10.txt op_mode=0", s.options)
    ok("no country, no channel, no power", not re.search("country|freq|power", s.conf()), s.conf())
    ok("the file with the password is gone", "/tmp_bt/wifisync/wpa.conf" not in s.files)
    ok("programs", [p["argv"][0] for p in s.procs.values()] == ["/usr/bin/wpa_supplicant", "/bin/busybox"] and "-xhostname:meine-a7" in s.proc("busybox")["argv"], str(s.procs))
    ok("environment", s.proc("busybox")["env"] == ["PATH=/bin:/sbin:/usr/bin:/usr/sbin", "LD_LIBRARY_PATH=/lib:/usr/lib"])
    ok("doors", sorted(x.at for x in s.fds.values() if isinstance(x, Sock)) == [("0.0.0.0", 5353), ("0.0.0.0", 8765), ("0.0.0.0", 8766)])
    s.run(lambda: s.box[-1:] == ["3 LEFT"])
    ok("the box", s.box == ["192.168.7.23:8765  PIN 8642", "3 LEFT"], str(s.box))
    ok("it is drawn", len(s.draw()) > 50 and all(0 <= x and x + w <= 640 and 80 <= y and y + h <= 170 for x, y, w, h in s.rects))
    was = bytes(s.mu.mem_read(s.path_at, 4))
    s.mu.mem_write(s.path_at, struct.pack("<I", 9))
    ok("not over the picture while a movie is recorded", not s.draw())
    s.mu.mem_write(s.path_at, was)
    ok("and back afterwards", len(s.draw()) > 50)
    for bit in (1, 7, 27, 23, 14):
        s.mu.mem_write(ADDR["A_VIEW"], struct.pack("<I", 1 << bit))
        ok(f"not over menu or playback ({bit})", not s.draw())
    s.mu.mem_write(ADDR["A_VIEW"], bytes(4))
    ok("page", s.http("/")[0] == 200)
    ok("PIN needed", s.http("/api/state")[0] == 401)
    ok("wrong PIN", s.http("/api/login", "POST", b"pin=0000")[0] == 403)
    key = json.loads(s.http("/api/login", "POST", b"pin=8642")[1])["key"]
    it = items(s, key)
    ok("list", sorted(it) == ["DSC00001.ARW", "DSC00001.JPG", "DSC00002.JPG"], str(it))
    st, b, h = s.http("/api/file/" + it["DSC00001.ARW"], key=key)
    ok("a photo, byte by byte", st == 200 and b == a1)
    ok("checksum", json.loads(s.http("/api/crc/" + it["DSC00001.ARW"], key=key)[1])["crc"] == f"{zlib.crc32(a1):08x}")
    s.run(lambda: s.box[-1:] == ["2 LEFT"], 5000)
    ok("2 left", s.box[-1] == "2 LEFT", str(s.box))
    ok("quiet box after 8 s", not s.run(lambda: False, 9000) and not s.draw(), str(s.box))
    # a photo is written: Sony's function goes on exactly as without the mod
    tp.put(c, "100MSDCF", "DSC00003.JPG", j1, "2026-12-24 12:00:00")
    t = Thread(s, s.hook_at, (0x11111111, 0x22222222, 0x33333333, 0x44444444), "write")
    for i, x in enumerate(R[4:9]):
        t.regs[x] = 0x40404040 + i
    sp = t.regs[SP]
    s.threads.append(t)
    s.run(lambda: t.done)
    ok("Sony's write function goes on", s.wrote == [0x11111111, s.u32(live(0x07E46180)), 0x11111111, 0x22222222, sp - 24, sp - 24], str([hex(x) for x in s.wrote]))
    ok("with the registers on the stack", struct.unpack("<6I", s.mu.mem_read(sp - 24, 24)) == (*range(0x40404040, 0x40404045), HALT | 1))
    ok("the new photo is there by itself", s.run(lambda: s.box[-1:] == ["3 LEFT"], 9000), str(s.box))
    # OFF in the middle of a transfer
    s.speed = 200
    s.http("/api/file/" + it["DSC00001.ARW"], key=key, wait=0)
    s.run(lambda: len(s.last.out) > 100_000)
    ok("a transfer is under way", 100_000 < len(s.last.out) < len(a1) and not s.last.closed, f"{len(s.last.out)} of {len(a1)} {s.last.closed} {s.box} {s.log[-3:]}")
    ms = s.off()
    ok("OFF is quick", ms < 3000, str(ms))
    ok("drivers go in the reverse order", s.drv_log[8:] == ["-bcmdhd", "-mmcioWrapper", "-mmc_core", "-cfg80211", "-compat", "-wlanIrq", "off"], str(s.drv_log))
    s.clean("OFF during a transfer")
    ok("the box is wiped", s.mu.mem_read(ADDR["A_PAINT_N"], 1)[0] >= 1)
    ok("ON again", s.on() == 0)
    s.up(2)
    s.off()
    s.clean("second OFF")


def test_own_network(tmp):
    c, *_ = cards(tmp / "b")
    for text, cfg, fell in ((None, (0, 0, 0, 0, 0), False), (TEXT, (1, 0, 0, 0, 0), False), (TEXT.replace(b"Heimnetz", b"Fernnetz"), (0, 0, 0, 0, 0), True)):
        (c / "WIFISYNC.TXT").unlink(missing_ok=True)
        s = Sim(cfg=cfg, card=c, text=text)
        ok("ON", s.on() == 0)
        s.up(3)
        ok("fell back only when the network is not there", s.v("err") == 0 and (s.drv_log.count("+bcmdhd") == 2) == fell, str(s.drv_log))
        ok("own network", "op_mode=2" in s.options and "mode=2" in s.conf() and "frequency=2462" in s.conf() and s.own_ip == bytes([192, 168, 122, 1]) and s.own_mask == b"\xff\xff\xff\0", s.conf())
        pw = re.search(r'psk="(\d{10})"', s.conf())[1]
        s.run(lambda: s.box[-1:] == ["3 LEFT"], 9000)
        ok("the box says how to get in", s.box == [f"WI-FI A7III-SYNC  PASSWORD {pw}", "192.168.122.1:8765", "3 LEFT"], str(s.box))
        ok("no second lock behind the password", s.http("/api/state")[0] == 200)
        ok("dhcp server without a way out", s.proc("dhcpd")["argv"][1:3] == ["-f", "-cf"] and b"router" not in s.files["/tmp_bt/wifisync/dhcpd.conf"])
        s.off()
        s.clean("own network")
    (c / "WIFISYNC.TXT").unlink()
    s = Sim(cfg=(1, 0, 0, 0, 1), card=c, text=f"own_network=Kamera\nown_password={OWN_SECRET}\npin=12\n".encode())
    s.on()
    s.up(3)
    s.run(lambda: len(s.box) == 3)
    ok("your own password is not shown", s.box[0] == "WI-FI Kamera  YOUR PASSWORD" and OWN_SECRET in s.conf(), str(s.box))
    s.off()
    s.clean("own password")
    name = "Kamera mit einem langen Namen 32"
    for extra in ("", f"own_password={OWN_SECRET}\n"):
        (c / "WIFISYNC.TXT").unlink()
        s = Sim(cfg=(1, 0, 0, 0, 1), card=c, text=f"own_network={name}\n{extra}".encode())
        s.on()
        s.up(3)
        s.run(lambda: s.box[-1:] == ["3 LEFT"], 9000)
        pw = re.search(r'psk="(.*)"', s.conf())[1]
        ok("a long name: nothing is cut off", s.box == ["WI-FI " + name, ("YOUR PASSWORD" if extra else "PASSWORD " + pw) + "  192.168.122.1:8765", "3 LEFT"], str(s.box))
        ok("and it fits", len(s.draw()) > 50 and all(0 <= x and x + w <= 640 for x, y, w, h in s.rects))
        s.off()
        s.clean("long name")


def test_sleep(tmp):
    """The camera goes to sleep and wakes up, at every moment of starting up."""
    c, *_ = cards(tmp / "c")

    def nap(s):
        t = Thread(s, s.u32(GOT["open"]), (0xC22E, 1, 0), "sleep")
        s.threads.append(t)
        t0 = s.now
        ok("going to sleep comes back", s.run(lambda: t.done))
        ok("the driver is gone before Linux sleeps", not s.mods_ours() and s.pin == 0x11 and not any(p["alive"] for p in s.procs.values()), f"{s.loaded} {s.log}")
        ok("in reasonable time", s.now - t0 < 3500, str(s.now - t0))
        n = len(s.drv_log)
        s.run(lambda: False, 3000)
        ok("and stays gone", len(s.drv_log) == n)
        ok("awake", s.call(s.u32(GOT["close"]), t.ret, name="wake") == 0)

    for ms in (0, 60, 150, 300, 600, 900, 1500, 4000, 9000):
        s = Sim(card=c, text=TEXT)
        s.on()
        s.run(lambda: False, ms)
        nap(s)
        s.up(2)
        nap(s)
        s.up(2)
        other = s.fd(["r", b"", 0])
        ok("other files are none of its business", s.call(s.u32(GOT["close"]), other, name="close") == 0 and s.v("sleeping") == 0 and other not in s.fds)
        s.off()
        s.clean(f"after sleep ({ms} ms)")
    s = Sim(card=c, text=TEXT)                                        # a driver that will not go
    s.on()
    s.up(2)
    s.stubborn.add("bcmdhd")
    s.off()
    ok("OFF says so and takes nothing away too early", "driver" not in s.log[-1] and s.pin == 9 and s.loaded[-1] == "bcmdhd", str(s.log))
    ok("ON is refused then", s.on() == 1 and any(x.startswith("driver_still_there") for x in s.log), str(s.log))
    s = Sim(card=c, text=TEXT)                                        # a program that does not listen
    s.on()
    s.up(2)
    for p in s.procs.values():
        p["deaf"] = True
    s.off()
    s.clean("deaf programs")


def test_sony_remote(tmp):
    """Network: Sony remote. Sony's own software runs the radio; the mod may only open its doors."""
    c, *_ = cards(tmp / "r")
    for loaded in ((), ("compat", "cfg80211", "bcmdhd")):              # before and while Sony's Wi-Fi is on
        s = Sim(cfg=(2, 0, 0, 0, 1), card=c, text=TEXT, loaded=loaded)
        s.on()
        s.up(7)
        s.run(lambda: s.box and "monitor" in s.box[0])
        ok("the box shows where the monitor is, without a PIN", s.box[0] == "192.168.122.1:8765/monitor", str(s.box))
        s.run(lambda: False, 90000)                                    # an hour later nothing has been touched either
        ok("no driver, no program, no lost network", not s.drv_log and s.v("radio") == 7 and not [p for p in s.procs if p.get("alive")] if hasattr(s, "procs") else not s.drv_log and s.v("radio") == 7, str(s.drv_log))
        s.off()
        ok("OFF leaves Sony's radio alone", not s.drv_log, str(s.drv_log))
        s.clean("Sony remote")
    s = Sim(cfg=(2, 0, 0, 0, 1), card=c, text=TEXT)
    s.on()
    s.up(7)
    s.mu.mem_write(s.bss, bytes((1, 0, 0, 0, 1)))                      # the user picks "Own network" while it is ON
    ok("another network: the mod's own radio starts", s.run(lambda: s.v("radio") == 3, 60000), str((s.v("radio"), s.log)))
    s.mu.mem_write(s.bss, bytes((2, 0, 0, 0, 1)))
    ok("and back: its radio goes, the doors open again", s.run(lambda: s.v("radio") == 7, 60000) and "-bcmdhd" in s.drv_log, str((s.v("radio"), s.drv_log)))
    s.off()
    s.clean("network changed")


def test_focus_frames(tmp):
    """The camera's own focus frames for the monitor app: read, never written, only on request, and only from the core of 4.04."""
    if not AVCAM:
        print("  no av-cam.bin beside the libraries: skipped")
        return
    c, *_ = cards(tmp / "f")
    ram, want = core_ram.portrait()
    s = Sim(cfg=(2, 0, 0, 0, 1), card=c, text=TEXT)
    s.cam_ram, s.cam_code, s.cam_maps = ram, AVCAM.read_bytes(), []
    s.on()
    s.up(7)
    s.run(lambda: False, 3000)
    ok("nothing of the core is mapped before a phone asks", not s.cam_maps)
    st, b, _ = s.http("/api/cam/state?after=0")
    ok("the frames, from the finished ARM code", st == 200 and json.loads(b) == want, str(b))
    ok("two pieces stay mapped, the code pages do not", sorted(o for o, a in s.cam_maps if a in s.mem_pages) == [0x041DD, 0x045FF], str(s.cam_maps))
    s.run(lambda: False, 1000)
    ok("no new picture: no frames", json.loads(s.http("/api/cam/state")[1])["boxes"] == [])
    ram.tick(8)
    ram.focus(movie=2)
    for off, a in s.cam_maps[:2]:
        s.fill_core(off, a)
    got, n = json.loads(s.http("/api/cam/state")[1]), len(s.cam_maps)
    ok("a new picture, movie mode", got["boxes"] == want["boxes"] and got["af_raw"] == [0, 2, 0], str(got))
    s.off()
    s.clean("focus frames")
    ok("nothing was mapped a second time", len(s.cam_maps) == n == 8, str(s.cam_maps))
    code = bytearray(AVCAM.read_bytes())                              # another firmware, or somebody has changed the drawing
    code[0x63744090 - 0x635C6000] ^= 1
    s = Sim(cfg=(2, 0, 0, 0, 1), card=c, text=TEXT)
    s.cam_ram, s.cam_code, s.cam_maps = ram, bytes(code), []
    s.on()
    s.up(7)
    ok("unknown core: the old answer", s.http("/api/cam/state")[1] == b'{"relay":1}')
    n = len(s.cam_maps)
    ok("and nothing stays mapped", not [a for _, a in s.cam_maps if a in s.mem_pages])
    ok("it is not asked again at once", s.http("/api/cam/state")[1] == b'{"relay":1}' and len(s.cam_maps) == n)
    s.off()
    s.clean("unknown core")


def test_trouble(tmp):
    c, *_ = cards(tmp / "d")
    s = Sim(card=c, text=TEXT, loaded=("compat", "cfg80211", "bcmdhd"))
    s.on()
    ok("Sony's own Wi-Fi is on: hands off", s.run(lambda: s.box == ["THE CAMERA USES WI-FI ITSELF: SWITCH IT OFF"], 5000) and not s.drv_log, str(s.box))
    s.loaded = ["compat"]
    s.sony_mods = {"compat"}
    s.up(2)
    ok("later it comes by itself, and Sony's driver file stays", "+compat" not in s.drv_log)
    s.off()
    s.clean("after Sony's Wi-Fi")
    for pattern in (0, 16, 99, 7):                                    # 7: Sony names a file that is not there
        s = Sim(card=c, text=TEXT, pattern=pattern)
        s.on()
        ok(f"no radio without Sony's radio file ({pattern})", s.run(lambda: s.box == ["WI-FI DID NOT START"], 5000) and not s.drv_log, str(s.box))
        s.off()
        s.clean("no radio file")
    s = Sim(card=c, text=TEXT, pattern=3, high=1)
    s.on()
    s.up(2)
    ok("a body with the other radio file", "/high/bcm4339_H_03.txt" in s.options)
    s.networks = ()                                                   # out of range: after a minute the own network
    ok("the network goes away: own network", s.run(lambda: s.v("radio") == 3, 200000), str((s.v("radio"), s.log)))
    s.proc("dhcpd")["alive"] = False                                  # a program dies: started again
    s.networks = ("Heimnetz ü",)
    ok("a dead program: everything starts again", s.run(lambda: s.v("radio") == 2, 60000), str(s.log))
    s.off()
    s.clean("trouble")
    s = Sim()                                                         # no card at all
    s.on()
    s.up(3)
    s.run(lambda: s.box[-1:] == ["NO CARD"], 5000)
    ok("no card", s.box[-1] == "NO CARD", str(s.box))
    s.off()
    s.clean("no card")


def test_options(tmp):
    c, *_ = cards(tmp / "e")
    for send, n in ((0, 3), (1, 2), (2, 1)):
        s = Sim(cfg=(0, send, 0, 0, 1), card=c, text=TEXT)
        s.on()
        s.up(2)
        ok(f"Send {send}", s.run(lambda: s.box[-1:] == [f"{n} LEFT"], 9000), str(s.box))
        s.off()
        s.clean("Send")
    s = Sim(cfg=(0, 0, 0, 0, 1), card=c, text=TEXT)                   # and all of them while it is ON
    s.on()
    s.up(2)
    s.run(lambda: s.box[-1:] == ["3 LEFT"], 9000)
    gens = set()
    for i, v, text in ((1, 1, "2 LEFT"), (1, 2, "1 LEFT"), (1, 0, "3 LEFT"), (2, 2, "NO PHOTOS YET"), (2, 1, "3 LEFT"), (2, 0, "3 LEFT")):
        s.mu.mem_write(s.bss + i, bytes([v]))
        ok(f"setting {i} = {v} at once", s.run(lambda: s.box[-1:] == [text], 3000), str(s.box))
        s.run(lambda: False, 300)
        gens.add(bytes(s.mu.mem_read(s.bss + O["w_gen"], 8)))
    ok("each time a new list", len(gens) == 6)
    s.mu.mem_write(s.bss + 4, b"\2")
    s.run(lambda: False, 1500)
    ok("box off at once", not s.draw())
    s.mu.mem_write(s.bss + 4, b"\1")
    s.run(lambda: False, 1500)
    ok("box on at once", len(s.draw()) > 50)
    s.mu.mem_write(s.bss, b"\1")
    s.up(3)
    s.run(lambda: s.box[0].startswith("WI-FI A"), 3000)
    ok("own network at once, the old one properly closed", s.drv_log.count("-bcmdhd") == 1 and s.box[0].startswith("WI-FI A7III-SYNC"), str(s.drv_log))
    s.mu.mem_write(s.bss, b"\0")
    s.up(2)
    s.mu.mem_write(s.bss + 3, b"\1")
    ok("rest", s.run(lambda: s.v("radio") == 4, 400000))
    s.mu.mem_write(s.bss + 3, b"\0")
    s.up(2)
    s.off()
    s.clean("settings while ON")
    s = Sim(cfg=(0, 0, 2, 0, 2), card=c, text=TEXT)                   # from now on, box never
    s.on()
    s.up(2)
    ok("From now on", s.run(lambda: s.box[-1:] == ["NO PHOTOS YET"], 9000), str(s.box))
    ok("Never: no box", not s.draw())
    s.off()
    s.clean("From now on")
    s = Sim(cfg=(0, 0, 1, 1, 1), card=c, text=TEXT)                   # last 24 hours, rests after 5 minutes, box always
    s.on()
    s.up(2)
    ok("rests after 5 minutes", s.run(lambda: s.v("radio") == 4, 400000) and not s.mods_ours() and s.pin == 0x11, str(s.log))
    s.run(lambda: s.box == ["WI-FI RESTS UNTIL THE NEXT PHOTO"], 5000)
    ok("and says so", len(s.draw()) > 20 and s.box == ["WI-FI RESTS UNTIL THE NEXT PHOTO"], str(s.box))
    s.call(CODE + SYM["wm_wrote"], name="shot")
    s.up(2)
    s.off()
    s.clean("rest")


def test_busy(tmp):
    """Recording or taking photos: the card is not touched (checked at every read), afterwards it goes on."""
    c, j1, j2, a1 = cards(tmp / "f")
    s = Sim(cfg=(0, 0, 0, 0, 1), card=c, text=TEXT.replace(b"pin=8642\r\n", b""))
    s.on()
    s.up(2)
    pin = bytes(s.mu.mem_read(s.bss + O["w_pin"], 4))
    s.run(lambda: "PIN" in s.box[0], 3000)
    ok("a PIN of its own", pin.isdigit() and s.box[0].endswith("PIN " + pin.decode()), str(s.box))
    key = json.loads(s.http("/api/login", "POST", b"pin=" + pin)[1])["key"]
    it = items(s, key)
    s.speed = 100
    for what in ("recording", "photo", "writing"):
        s.http("/api/file/" + it["DSC00001.ARW"], key=key, wait=0)
        s.run(lambda: len(s.last.out) > 60_000)
        if what == "recording":
            s.mu.mem_write(s.path_at, struct.pack("<I", 9))
        elif what == "photo":
            s.capture = 1
            s.draw()
        else:
            s.call(CODE + SYM["wm_wrote"], name="shot")
        s.run(lambda: s.v("w_held") == 1, 2000)
        r = s.card_reads
        s.run(lambda: False, 1300 if what == "writing" else 5000)
        ok(f"{what}: hands off the card", s.v("w_held") == 1 and s.card_reads == r and not s.last.closed)
        ok(f"{what}: the box says so", what == "writing" or any(x.startswith("PAUSED") for x in s.box), str(s.box))
        s.mu.mem_write(s.path_at, struct.pack("<I", 8))
        s.capture = 0
        s.draw()
        ok(f"{what}: goes on", s.run(lambda: s.last.closed or s.last.ended, 60000))
        ok(f"{what}: and arrives whole", s.parts(s.last)[1] == a1)
    s.off()
    s.clean("busy")


def test_loader(tmp):
    """The loader of the 22 Dec pack and our own one for 48 mods (if it has been built): their machine code switches the mod."""
    c, *_ = cards(tmp / "h")
    dev = HERE.parents[1]
    for path in (dev / "components/core.bin", HERE.parent / "loader_big/build/core.bin"):
        if not path.exists():
            continue
        s = Sim(card=c, text=TEXT)
        s.loader(path)
        n = len(M["hook"][3][:M["hook"][1]])
        ok("OFF at first", s.core.state() == "OFF", s.core.state())
        for _ in range(3):
            t = s.press()
            ok("ON", t == "ON" and s.core.byte(0x8E) == 0, t)
            ok("the hook is in", s.mu.mem_read(s.hook_at, n) != M["hook"][3][:n])
            s.up(2)
            t = s.press()
            ok("OFF", t == "OFF", t)
            ok("Sony's bytes are back", s.mu.mem_read(s.hook_at, n) == M["hook"][3][:n])
            s.clean("loader")
        for at in (0x9548 + 40, ADDR["A_FIRST"] & ~1):
            s = Sim(card=c, text=TEXT, spoil=(at, None))
            s.loader(path)
            t = s.press()
            ok("ERR on the MODS page", t.startswith("ERR"), t)
            ok("and nothing runs", not s.threads and not s.procs and not s.loaded and not s.fds)
            t = s.press()
            ok("a second press does no harm", not s.threads and not s.loaded, t)
        print(f"  {path.relative_to(dev)}: ON, OFF, ERR", flush=True)


def test_local(tmp):
    c, j1, *_ = cards(tmp / "g")
    s = Sim(card=c, text=TEXT, local=True)
    s.on()
    s.up(6)
    ok("test mode: only the camera itself gets in, no radio", {x.at[0] for x in s.fds.values() if isinstance(x, Sock)} == {"127.0.0.1"} and not s.drv_log and not s.loaded)
    s.off()
    s.clean("test mode")


def main():
    import tempfile
    tests = [v for k, v in globals().items() if k.startswith("test_") and callable(v)]
    with tempfile.TemporaryDirectory(prefix="wmsim") as t:
        for f in tests:
            if len(sys.argv) > 1 and f.__name__ not in sys.argv[1:]:
                continue
            t0, n0 = time.time(), N
            f(pathlib.Path(t) / f.__name__)
            print(f"{f.__name__}: {N - n0} checks, {time.time() - t0:.0f} s", flush=True)
    print(f"{N} checks passed")


if __name__ == "__main__":
    main()
