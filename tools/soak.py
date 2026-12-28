#!/usr/bin/env python3
"""Driver for testing the mod pack in the virtual A7 III (tester's tool).

  soak.py RUN state                         mods with their flags, menu position, faults so far
  soak.py RUN on|off "Mod Name"             switch by menu keys, check in the loader's own records and the logs
  soak.py RUN set "Mod Name" ITEM VALUE     choose an option by menu keys (numbers from 0)
  soak.py RUN live                          leave menus, back to the shooting screen

As a module:  from soak import Cam ; c = Cam("mods13")
Everything is done with keys. The state is read from the loader's records in RAM (page map + QMP memory reads), from the logs
in /tmp_bt/mods and from the picture. All waiting is done in the CAMERA's time (its tick counter, 100 per second): the virtual camera
runs at a fifth to a half of real time, and QEMU queues keys in the camera's time, so real-time waits let keys pile up. A crash = another process id of im.elf, a fault text on the console, a dead console,
a black picture, or a watchdog line in qemu.log. Every key goes with its time into t/soak/<session>.keys.
"""
import os, re, struct, sys, time
import numpy as np

SP = "/Users/jovanxin/a7iii-lab"
sys.path.insert(0, f"{SP}/tools")
OUT = f"{SP}/t/soak"
JIFFIES = 0x004C6260                    # PA of the kernel's tick counter, 100 per second (found 23 Dec by comparing with /proc/uptime)
SHIM = 0x055B4800                       # word there -> ShimState, +0x10 -> Ctx (loader 3795031f, view of `loaded`)
REC, NREC, MODS = 0x644, 16, 0x528       # record size, records, offset of mods[] in Ctx: the pack's own loader (version 4)
LAYOUT = {4: (0x644, 0x528), 0x4C00007: (0x650, 0xB84)}      # version of the block -> record size, offset; 0x4C00007 = src/loader_big (48 mods)
MENU_TAB, MENU_PAGE, MENU_ROW = 0x1D4, 0x1D8, 0x1DC
FAULT = re.compile(r"PC is at|Internal error|Unable to handle|Kernel panic|undefined instruction|segfault|SIGSEGV|Assertion|watchdog: BUG|Backtrace:|xception [Mm]onitor|register dump")

# words in the camera core (physical addresses) that the mods write, with their length
SIG = {'6K': (0x03957624, 4), 'P422': (0x03e34209, 6), 'OpenGate': (0x03e0d798, 4), 'G+3c': (0x0433ccac, 4), 'Face1': (0x03b2f67e, 4), 'Face2': (0x03b2f690, 4), 'Face3': (0x03934eec, 4),
       'Face4': (0x03934f0a, 4), 'Face5': (0x03934f38, 4), 'Arri': (0x03E7D90C, 192), 'FS3D_vt': (0x04725618, 64), 'FS3D_ec': (0x047293A0, 64)}


class Crash(Exception):
    pass


class Cam:
    def __init__(self, run, session=None, quiet=False):
        self.run = run
        mine, sys.argv = sys.argv, ["emu.py", "-r", run]        # emu.py reads its camera's name from there
        import emu
        sys.argv = mine
        self.e = emu
        self.R = emu.R
        self.q = emu.Qmp()
        self.q.k.settimeout(120)
        self.session = session or time.strftime("s%H%M%S")
        os.makedirs(OUT, exist_ok=True)
        self.keylog = open(f"{OUT}/{self.session}.keys", "a", buffering=1)
        self.quiet = quiet
        self.t0 = time.time()
        self.reset_marks()

    # ---------------------------------------------------------------- low level
    def say(self, *a):
        s = " ".join(str(x) for x in a)
        self.keylog.write(f"# {time.time()-self.t0:.1f} {s}\n")
        if not self.quiet:
            print(s, flush=True)

    def reset_marks(self):
        """Forget cached addresses and remember where the logs stand (after loadvm or at the start)."""
        self.pfn = {}
        self.shimva = None
        self.ctx = None
        self.serial_pos = os.path.getsize(f"{self.R}/serial.log")
        self.wdt0 = self.wdt()
        self.pid = None

    def wdt(self):
        with open(f"{self.R}/qemu.log", "rb") as f:
            return f.read().count(b"wdt: ch0 expired")

    def hmp(self, c):
        """QEMU 11.1.3 throws the translated program code away before loadvm only when the machine is running (do_vm_stop() tells nobody when it
        is paused already). After stop + loadvm the camera then runs code of the OLD state now and then: crashes at instructions that cannot crash."""
        if c.startswith("loadvm") and "paused" in self.q.hmp("info status"):
            self.q.hmp("cont"); r = self.q.hmp(c); self.q.hmp("stop"); return r
        return self.q.hmp(c)

    def load(self, tag="loaded"):
        """Snapshots whose name starts with "card" hold a memory card too (file t/soak/card_RUN.qcow2), all others need an empty slot."""
        if not getattr(self, "_loaded", 0): self.hmp("cont"); time.sleep(1.6); self._loaded = 1      # a key that a stopped script still holds down must be let go first
        want = "cardnp" if tag.startswith("cardnp") else "card" if tag.startswith(("card", "stuck")) else None      # cardnp_*: the camera without a pack, own card file
        have = ([d for d in self.q("query-block") if d["device"] == "a6400-sd"][0].get("inserted") or {}).get("node-name")
        if have and have != want: self.card_out()
        if want: self.card_attach(want)
        r = self.hmp(f"loadvm {tag}")
        if "rror" in r: raise RuntimeError(r.strip())
        self.hmp("cont")
        self.keylog.write(f"# {time.time()-self.t0:.1f} loadvm {tag}\n")
        time.sleep(0.2)
        self.reset_marks()
        self.pid = self.pids()
        return r

    def card_dev(self):
        return [d for d in self.q("query-block") if d["device"] == "a6400-sd"][0]["qdev"]

    def card_attach(self, name="card"):
        """The card file as it is, with its snapshots."""
        if [d for d in self.q("query-block") if d["device"] == "a6400-sd"][0].get("inserted"): return
        self.q("blockdev-add", **{"driver": "qcow2", "node-name": name, "file": {"driver": "file", "filename": f"{OUT}/{name}_{self.run}.qcow2"}})
        self.q("blockdev-insert-medium", id=self.card_dev(), **{"node-name": name})

    def card_in(self, name="card"):
        """Blank 4 GB card into slot 1, as qcow2 so that snapshots keep working."""
        import subprocess
        dst = f"{OUT}/{name}_{self.run}.qcow2"
        if os.path.exists(dst): os.unlink(dst)
        subprocess.run([f"{SP}/t/soak/qemu/build/qemu-img", "create", "-q", "-f", "qcow2", "-F", "raw", "-b", f"{SP}/emu/card0.img", dst], check=True)
        self.q("blockdev-add", **{"driver": "qcow2", "node-name": name, "file": {"driver": "file", "filename": dst}})
        self.q("blockdev-insert-medium", id=self.card_dev(), **{"node-name": name})

    def card_out(self):
        d = [d for d in self.q("query-block") if d["device"] == "a6400-sd"][0]
        if not d.get("inserted"): return
        n = d["inserted"]["node-name"]
        self.q("blockdev-open-tray", id=d["qdev"], force=True); self.q("blockdev-remove-medium", id=d["qdev"])
        self.q("blockdev-close-tray", id=d["qdev"]); self.q("blockdev-del", **{"node-name": n})

    def save(self, tag):
        return self.hmp(f"savevm {tag}")

    def sh(self, cmd, t=25, must=True):
        if len(cmd) > 980: raise ValueError(f"line too long for the camera's shell: {len(cmd)} characters")
        o, rc = self.e.sh(cmd, t)
        if rc == -1:
            if must:
                raise Crash(f"console dead: {cmd[:60]}")
            return None
        return o

    def pids(self):
        for t in range(4):                      # a message of the kernel can land in the middle of the answer: ask again
            m = re.search(r"^\d+(?: \d+)*\s*$", self.sh("/bin/busybox pidof im.elf"), re.M)
            if m: return m[0].split()
            self.wait(0.5)
        return []

    # ---- time of the camera
    def gt(self):
        """Seconds of the camera's own clock (tick counter at PA 0x4c6260, 100 Hz)."""
        return struct.unpack("<i", self.phys(JIFFIES, 4))[0] / 100.0

    def wait(self, sec, cap=None):
        """Let `sec` seconds pass on the camera."""
        t = self.gt(); h = time.time(); cap = cap or 20 + sec * 25
        while self.gt() - t < sec:
            if time.time() - h > cap: raise Crash(f"the camera's clock stands still ({self.gt()-t:.2f} of {sec} s in {cap:.0f} s)")
            time.sleep(0.02)

    def until(self, f, sec):
        """Wait at most `sec` camera seconds for f() to be true."""
        t = self.gt(); h = time.time()
        while True:
            if f(): return True
            if self.gt() - t > sec or time.time() - h > 20 + sec * 25: return False
            time.sleep(0.03)

    def key(self, k, hold=120, gap=0.25):
        """One key, held `hold` ms, then `gap` s of the camera's time."""
        self.keylog.write(f"{time.time()-self.t0:.2f} {self.gt():.2f} {k}:{hold}:{gap}\n")
        self.q("send-key", keys=[{"type": "qcode", "data": y} for y in k.split("+")], **{"hold-time": hold})
        self.wait(hold / 1000 + 0.02 + gap)

    def keys(self, s, gap=0.25):
        """"down down ret:400 wait:2 m" (times of the camera)"""
        for x in s.split():
            n, _, ms = x.partition(":")
            if n == "wait": self.wait(float(ms))
            else: self.key(n, int(ms or 120), gap)

    # ---------------------------------------------------------------- picture
    def pic(self, save=None):
        import numpy as np
        t = f"{self.R}/soak.ppm"
        self.q("screendump", filename=t)
        b = open(t, "rb").read()
        m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", b)
        w, h = int(m[1]), int(m[2])
        a = np.frombuffer(b[m.end():m.end() + w * h * 3], np.uint8).reshape(h, w, 3)
        if save:
            self.png(a, save)
        return a

    @staticmethod
    def png(a, dst):
        import struct as S, zlib
        h, w = a.shape[:2]
        raw = b"".join(b"\0" + a[y].tobytes() for y in range(h))
        ch = lambda n, x: S.pack(">I", len(x)) + n + x + S.pack(">I", zlib.crc32(n + x))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", S.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 6)) + ch(b"IEND", b""))

    def settle(self, tmax=3.0, need=3, dt=0.12):
        """Wait (camera time) until `need` pictures in a row are the same."""
        import numpy as np
        t = self.gt(); last = self.pic(); n = 0
        while self.gt() - t < tmax:
            self.wait(dt); a = self.pic()
            n = n + 1 if np.array_equal(a, last) else 0
            last = a
            if n >= need: break
        return last

    def steady(self, secs=3.0, dt=0.2):
        """(lowest, highest) value of every pixel during `secs` of camera time, so that blinking things don't count."""
        import numpy as np
        a = self.pic(); lo = a.copy(); hi = a.copy(); t = self.gt()
        while self.gt() - t < secs:
            self.wait(dt); b = self.pic(); np.minimum(lo, b, out=lo); np.maximum(hi, b, out=hi)
        return lo, hi

    @staticmethod
    def differs(p, q, tol=8):
        """Pixels whose value ranges don't touch: (count, bounding box x0 y0 x1 y1)."""
        import numpy as np
        (al, ah), (bl, bh) = p, q
        d = ((al.astype(int) > bh.astype(int) + tol) | (bl.astype(int) > ah.astype(int) + tol)).any(axis=2)
        n = int(d.sum())
        if not n: return 0, None
        y, x = np.nonzero(d)
        return n, (int(x.min()), int(y.min()), int(x.max()), int(y.max()))

    TABS = {60: (51, 0, 17), 150: (51, 17, 51), 235: (0, 17, 0), 320: (0, 51, 68), 405: (85, 51, 0), 490: (68, 85, 85)}

    @classmethod
    def is_menu(cls, a):
        """Sony's menu: the colours under the tab icons (the open tab's own colour differs)."""
        return sum(tuple(int(v) for v in a[58, x]) == c for x, c in cls.TABS.items()) >= 4

    @classmethod
    def kind(cls, a):
        """black / menu / dialog (OK at the bottom right) / dark (viewfinder display, playback) / live, from the picture alone."""
        m = float(a.mean())
        if a.max() < 48: return "black"
        if cls.is_menu(a): return "menu"
        if a[440:470, 565:600].max() > 200 and a[440:470, 480:555].max() < 60 and a[58].max() < 200 and m < 60: return "dialog"
        return "live" if m >= 60 else "dark"

    # ---------------------------------------------------------------- memory of im.elf
    def pa(self, va):
        p = va >> 12
        if p not in self.pfn:
            self.map([p])
        return (self.pfn[p] << 12) | (va & 0xFFF)

    def shim(self):
        """Address of the loader's own page: 0x2800 behind the start of libtestcmd.so, which lies somewhere else after every cold start."""
        if not getattr(self, "shimva", None):
            if self.pid is None: self.pid = self.pids()
            o = self.sh(f"/bin/busybox grep libtestcmd /proc/{self.pid[0]}/maps | /bin/busybox cut -c1-8")
            self.shimva = int(re.findall(r"^[0-9a-f]{8}$", o, re.M)[0], 16) + 0x2800
        return self.shimva

    def map(self, pages):
        if self.pid is None:
            self.pid = self.pids()
            if not self.pid: raise Crash("im.elf is gone")
        pages = [p for p in dict.fromkeys(pages) if p not in self.pfn]
        for i in range(0, len(pages), 8):      # the camera's shell takes lines of at most 1,023 characters: 8 entries are about 800
            part = pages[i:i + 8]
            for t in range(4):                  # a message of the kernel (memory card) can land in the middle of the answer: ask again
                o = self.sh("; ".join(f"/bin/busybox dd if=/proc/{self.pid[0]}/pagemap bs=8 skip={p} count=1 2>/dev/null | /bin/busybox xxd -p" for p in part))
                got = re.findall(r"^[0-9a-f]{16}$", o, re.M)
                if len(got) == len(part): break
                self.wait(0.5)
            else: raise RuntimeError(f"page map: {len(got)} of {len(part)}: {o[:200]}")
            for p, x in zip(part, got):
                v = struct.unpack("<Q", bytes.fromhex(x))[0]
                if not v >> 63: raise RuntimeError(f"page {p:05x} is not in memory")
                self.pfn[p] = v & ((1 << 55) - 1)

    def phys(self, pa, n):
        t = f"{self.R}/soak.bin"
        self.q("pmemsave", val=pa, size=n, filename=t)
        return open(t, "rb").read()

    def rd(self, va, n):
        self.map(range(va >> 12, (va + n - 1 >> 12) + 1))
        out = b""
        while n:
            k = min(n, 0x1000 - (va & 0xFFF)); out += self.phys(self.pa(va), k); va += k; n -= k
        return out

    def u32(self, va): return struct.unpack("<I", self.rd(va, 4))[0]

    def find_ctx(self):
        if self.ctx is None:
            st = self.u32(self.shim()); s = struct.unpack("<5I", self.rd(st, 20))
            if s[0] != 0x4853324D: raise RuntimeError(f"no shim state at {st:08x}")
            self.ctx = s[4]
            if self.u32(self.ctx) != 0x58544332: raise RuntimeError("no loader context")
        return self.ctx

    def rec(self, i):
        """Address of record number i."""
        c = self.find_ctx(); size, first = LAYOUT[self.u32(c + 4)]; return c + first + size * i

    def mods(self):
        """name -> dict from the loader's records, in the order of the MODS pages."""
        c = self.find_ctx(); n = self.u32(c + 8); out = {}
        size, first = LAYOUT[self.u32(c + 4)]; raw = self.rd(c + first, size * n)
        for i in range(n):
            r = raw[i * size:(i + 1) * size]; name = r[:32].split(b"\0")[0].decode("latin1")
            sub = r[0x1F4]
            items = []
            for k in range(sub):
                it = r[0x204 + 136 * k:0x204 + 136 * (k + 1)]; no = it[0]
                items.append({"label": it[4:28].split(b"\0")[0].decode("latin1"), "opts": [it[28 + 18 * j:46 + 18 * j].split(b"\0")[0].decode("latin1") for j in range(no)], "default": it[1]})
            out[name] = dict(i=i, file=r[0x20:0x70].split(b"\0")[0].decode("latin1").rsplit("/", 1)[-1], enabled=r[0x8D], invalid=r[0x8E], flags=r[0x8F],
                             present=r[0x91], stale=r[0x92], addr=struct.unpack_from("<I", r, 0x9C)[0], size=struct.unpack_from("<I", r, 0x94)[0], bss=struct.unpack_from("<I", r, 0x98)[0],
                             vals=list(r[0x1F8:0x1F8 + sub]), items=items)
        return out

    def menu(self):
        """(tab, page, row, sub_mod) of the menu object the loader saw last."""
        for again in (False, True):
            c = self.find_ctx(); sub = struct.unpack("<i", self.rd(c + 20, 4))[0]; m = self.u32(c + 32)
            if not m: return None
            t = struct.unpack("<3i", self.rd(m + MENU_TAB, 12))
            if 0 <= t[0] <= 9 and 0 <= t[1] < 60 and -1 <= t[2] < 60 or again: break
            self.say(f"menu object {m:08x} reads {t}: page map read again"); self.pfn.clear()      # Sony's program gave the page back and got another one for the same address
        return t + (sub,)

    # ---------------------------------------------------------------- stock bytes
    CORE = (0x03000000, 0x01900000)      # av-cam (code, tables, the vtables the colour mods use) in the camera's memory
    CORE_FILE = OUT + "/core_static.npz"

    def core(self):
        import numpy as np
        return np.frombuffer(self.phys(*self.CORE), np.uint8).reshape(-1, 4096)

    def core_learn(self, tag, steps):
        """Pages of the camera core that stay the same through `steps` with every mod OFF. Kept in a file: same firmware, same bytes."""
        import numpy as np
        self.load(tag); base = self.core().copy(); same = np.ones(len(base), bool)
        for ks in steps:
            self.keys(ks); same &= (self.core() == base).all(axis=1)
        np.savez_compressed(self.CORE_FILE, base=base, same=same); return int(same.sum()), len(same)

    def core_diff(self, forget=False):
        """Pages of the core that are not stock: [(address of the first different byte, how many bytes in that page)]"""
        import numpy as np
        if not hasattr(self, "_core"):
            z = np.load(self.CORE_FILE); self._core = [z["base"], z["same"].copy()]
        base, same = self._core; c = self.core(); out = []
        for p in np.nonzero((c != base).any(axis=1) & same)[0]:
            o = np.nonzero(c[p] != base[p])[0]; out.append((self.CORE[0] + int(p) * 4096 + int(o[0]), len(o)))
            if forget: same[p] = False
        if forget and out: np.savez_compressed(self.CORE_FILE, base=base, same=same)
        return out

    LIBS = "libObj|viewUnified2|libmpr|libtestcmd|libbackup"

    def lib_sums(self):
        """{"libObj+0": md5} for every code segment of Sony's libraries in im.elf. They are relocated in memory, so the reference is the
        same camera with every mod OFF, not the files."""
        P = self.pid[0]
        if not hasattr(self, "_segs"):
            o = self.sh(f"/bin/busybox grep -E 'r.xp.*({self.LIBS})[.]so' /proc/{P}/maps", 20)
            self._segs = [(f.rsplit("/", 1)[-1][:-3], int(a, 16), int(b, 16), int(o_, 16)) for a, b, o_, f in re.findall(r"^([0-9a-f]+)-([0-9a-f]+) r.xp ([0-9a-f]+) \S+ \d+\s+(\S+)", o, re.M)]
        if not self._segs: raise RuntimeError("no library segments found")
        return {f"{n}+{off:x}": self.md5(a, b - a >> 12) for n, a, b, off in self._segs}

    def md5(self, va, pages):
        for i in range(4):                      # a message of the kernel (memory card) can land in the middle of the answer: ask again
            o = self.sh(f"B=/bin/busybox; $B dd if=/proc/{self.pid[0]}/mem bs=4096 skip={va>>12} count={pages} 2>/tmp_bt/lx | $B md5sum; $B grep in /tmp_bt/lx; $B rm -f /tmp_bt/lx", 90)
            m = re.search(r"^([0-9a-f]{32})\s", o, re.M)
            if m and f"{pages}+0 records in" in o: return m[1]
            self.wait(0.5)
        raise RuntimeError(f"checksum of {va:08x} did not run: {o[-160:]}")

    # ---- everything that has to be stock again: code, core, pointer tables
    def pagemap(self, va, n):
        out = []
        for i in range(0, n, 1024):
            k = min(1024, n - i)
            for t in range(4):                  # as in map()
                o = self.sh(f"/bin/busybox dd if=/proc/{self.pid[0]}/pagemap bs=8 skip={(va>>12)+i} count={k} 2>/dev/null | /bin/busybox xxd -p -c 64", 60)
                h = ''.join(re.findall(r'^[0-9a-f]+$', o, re.M))
                if len(h) == k * 16: break
                self.wait(0.5)
            else: raise RuntimeError(f'page map of {va:08x}: {len(h)} of {k*16} digits')
            out += [int(x) & ((1 << 55) - 1) if int(x) >> 63 else None for x in np.frombuffer(bytes.fromhex(h), '<u8')]
        return out

    def vread(self, va, n):
        """n pages of im.elf; pages that are not in memory: None in the second list"""
        pm = self.pagemap(va, n); b = bytearray(n * 4096); i = 0
        while i < n:
            if pm[i] is None: i += 1; continue
            k = 1
            while i + k < n and pm[i + k] == pm[i] + k: k += 1
            b[i * 4096:(i + k) * 4096] = self.phys(pm[i] << 12, k * 4096); i += k
        return np.frombuffer(bytes(b), np.uint32).reshape(n, 1024), np.array([p is not None for p in pm])

    def rwsegs(self):
        if not hasattr(self, '_rw'):
            o = self.sh(f"/bin/busybox grep -E ' rw-p .*(libObj|viewUnified2|libmpr)[.]so' /proc/{self.pid[0]}/maps", 20)
            self._rw = [(n, int(a, 16), int(b, 16) - int(a, 16) >> 12, int(f, 16)) for a, b, f, n in re.findall(r'^([0-9a-f]+)-([0-9a-f]+) rw-p (\S+) \S+ \d+\s+\S*/(\w+)\.so', o, re.M)]
            if len(self._rw) < 3: raise RuntimeError(f'data segments: {o[:300]}')
        return self._rw

    def data(self): return [self.vread(a, n) for _, a, n, _f in self.rwsegs()]

    def codebytes(self): return {f'{n}+{off:x}': self.vread(a, b - a >> 12) for n, a, b, off in self._segs}

    def sig(self): return {k: self.phys(*v).hex() for k, v in SIG.items()}

    def ref_learn(self):
        """Reference = BASE with every mod OFF."""
        libs = self.lib_sums(); self.REF = dict(libs=libs, code=self.codebytes(), core=self.core().copy(), data=self.data(), sig=self.sig(), threads=self.threads())
        self.REF['core_same'] = np.ones(len(self.REF['core']), bool); self.REF['data_same'] = [np.ones_like(d, bool) & p[:, None] for d, p in self.REF['data']]

    def use_ref(self, ref):
        """Work with a saved reference of the same camera start. The code areas are cut as they were then: a mod that is or was ON can leave a
        page of a library writable, and /proc/maps then shows one area as three."""
        self.REF = ref; P = self.pid[0]; o = self.sh(f"/bin/busybox grep -E ' 00000000 .*({self.LIBS})[.]so' /proc/{P}/maps", 20)
        base = {f.rsplit("/", 1)[-1][:-3]: int(a, 16) for a, f in re.findall(r"^([0-9a-f]+)-[0-9a-f]+ r.xp 00000000 \S+ \d+\s+(\S+)", o, re.M)}; self._segs = []
        for k, (pages, _) in ref["code"].items():
            n, _, off = k.rpartition("+"); a = base[n] + int(off, 16); self._segs.append((n, a, a + len(pages) * 4096, int(off, 16)))

    def ref_unlearn(self):
        R = self.REF; R['core_same'] &= (self.core() == R['core']).all(axis=1)
        for i, (d, p) in enumerate(self.data()): R['data_same'][i] &= (d == R['data'][i][0]) | ~p[:, None]

    STUBS = (0x063ecc24, 0x1325b824, 0x077a6dfc)        # an import that Sony's linker has not filled in yet: it does so at the first call
    NATURAL = ((0x035ad000, 0x035bc000), (0x030e4000, 0x030e5000), (0x0321c000, 0x0321d000), (0x048e1000, 0x048e2000), (0x048e7000, 0x048e8000), (0x048f6000, 0x048f7000))   # change with no mod ON: kernel log ring, counters, memory beyond av-cam
    STAYS = {"Film Sims 3D": ((0x04725000, 0x04726000), (0x04729000, 0x0472a000), (0x0485f000, 0x048c6000))}   # stays in bypass after OFF on purpose, only the battery removes it

    def stock(self, code=True, loose=False, used=()):
        """What is not as in the reference: {} = everything Sony's again. used = mods that were ON (what those leave there on purpose is
        not reported). loose (after random keys, which change settings too): of the libraries' data only words that point into a mod's memory."""
        R = self.REF; out = {}; own = [(r["addr"], r["addr"] + r["size"] + r["bss"]) for r in self.mods().values() if r["addr"]]
        fine = list(self.NATURAL) + [x for m in used for x in self.STAYS.get(m, ())]
        if code:
            s = self.lib_sums()
            for k in s:
                if s[k] != R['libs'][k]:
                    n, a, b, off = [x for x in self._segs if f'{x[0]}+{x[3]:x}' == k][0]; now, _ = self.vread(a, b - a >> 12); ref = R['code'][k][0]
                    q, w = np.nonzero(now != ref); out.setdefault('code', {})[k] = [f'{n}+{off + int(p)*4096 + int(i)*4:x} {int(ref[p,i]):08x}>{int(now[p,i]):08x}' for p, i in list(zip(q, w))[:14]] + [f'{len(q)} words']
        c = self.core(); q = [p for p in np.nonzero((c != R['core']).any(axis=1) & R['core_same'])[0] if not any(lo <= self.CORE[0] + int(p) * 4096 < hi for lo, hi in fine)]
        if len(q): out['core'] = [f'{self.CORE[0] + int(p)*4096 + int(np.nonzero(c[p] != R["core"][p])[0][0]):08x} ({int((c[p] != R["core"][p]).sum())} B)' for p in q[:90]] + [f'{len(q)} pages']
        for i, (d, p) in enumerate(self.data()):
            old = R['data'][i][0]; x = (d != old) & p[:, None]; y = np.zeros_like(x); n, a, _, off = self.rwsegs()[i]
            for lo, hi in own: y |= (d >= lo) & (d < hi)
            x &= y if loose else R['data_same'][i] & (y | ~np.isin(old, self.STUBS))
            q, w = np.nonzero(x)
            if len(q): out.setdefault('data', {})[n] = [f'{n}+{off + int(p_)*4096 + int(j)*4:x} (va {a + int(p_)*4096 + int(j)*4:08x}) {int(old[p_,j]):08x}>{int(d[p_,j]):08x}' for p_, j in list(zip(q, w))[:40]] + [f'{len(q)} words']
        s = self.sig(); x = {k: R['sig'][k][:24] + '>' + s[k][:24] for k in s if s[k] != R['sig'][k] and not any(lo <= SIG[k][0] < hi for lo, hi in fine)}
        if x: out['sig'] = x
        return out

    # ---------------------------------------------------------------- faults
    def health(self, deep=True):
        """List of fault signs since the last loadvm; [] = fine."""
        bad = []
        with open(f"{self.R}/serial.log", "rb") as f:
            f.seek(self.serial_pos); t = f.read().decode("latin1")
        for l in t.splitlines():
            if FAULT.search(l): bad.append(re.sub(r"\s+", " ", l.strip())[:140])
        w = self.wdt() - self.wdt0
        if w: bad.append(f"watchdog lines: {w}")
        if deep:
            o = self.sh("/bin/busybox pidof im.elf", 20, must=False)
            if o is None: bad.append("console dead")
            else:
                p = o.split()
                if self.pid is None: self.pid = p
                elif p != self.pid: bad.append(f"im.elf pid {self.pid} -> {p}")
        return bad

    def check(self, what=""):
        b = self.health()
        if b:
            self.dump(what); raise Crash(f"{what}: {b[:6]}")

    def dump(self, what=""):
        """Keep the console text of a crash (Sony's exception monitor prints registers, stack, maps, tasks)."""
        for _ in range(40):                              # let it finish printing
            n = os.path.getsize(f"{self.R}/serial.log"); time.sleep(1)
            if os.path.getsize(f"{self.R}/serial.log") == n: break
        with open(f"{self.R}/serial.log", "rb") as f:
            f.seek(self.serial_pos); t = f.read().decode("latin1")
        dst = f"{OUT}/crash_{self.session}_{int(time.time()-self.t0)}.txt"
        open(dst, "w").write(f"{what}\n" + "\n".join(l for l in t.replace("\r", "").splitlines() if "AL_EMMC_SEQ" not in l))
        self.say("CRASH", what, "->", dst); return dst

    def threads(self):
        return int(self.sh(f"ls /proc/{self.pid[0]}/task | /bin/busybox wc -l").split()[0])

    def logs(self):
        """file -> text of the mods' logs."""
        o = self.sh("cd /tmp_bt/mods; for f in *.log; do echo \"@@$f\"; cat $f; echo; done", 30)
        d = {}
        for part in o.split("@@")[1:]:
            n, _, t = part.partition("\n"); d[n.strip()] = t.strip()
        return d

    @staticmethod
    def newlog(a, b):
        """What came to the logs from a to b."""
        out = {}
        for n, t in b.items():
            o = a.get(n, "")
            if t != o: out[n] = (t[len(o):] if t.startswith(o) else "(rewritten) " + t).strip()
        return out

    # ---------------------------------------------------------------- menu driving
    def open_menu(self):
        for _ in range(8):
            k = self.kind(self.settle())
            if k == "menu": return
            self.key("ret" if k == "dialog" else "m", 120, 0.9)
        raise Crash("the menu does not open")

    def step_key(self, k, hold=110, tmax=1.5):
        """One menu key, then wait until the menu object shows an effect. False = no effect."""
        m = self.menu(); self.key(k, hold, 0)
        ok = self.until(lambda: self.menu() != m, tmax)
        if not ok: self.pfn.clear(); ok = self.menu() != m      # the menu object can lie on another page now: a stale page reads (0, 0, 0) for ever
        self.wait(0.12); return ok

    def mods_tab(self):
        """MODS tab open, any page, top level."""
        self.open_menu()
        for _ in range(60):
            m = self.menu()
            if m and m[3] >= 0:                          # inside a mod's page: the first line is "< Back"
                self.back(); continue
            if m and m[0] == 7: return m
            self.step_key("f" if m and 0 < m[0] < 7 else "right")      # Fn = next tab
        raise RuntimeError(f"MODS tab not reached: {self.menu()}")

    def back(self):
        self.goto_row(0); self.step_key("ret"); self.wait(0.2)

    def page(self, tab, page=1, line=0):
        """Any page of Sony's menu (tab 1 to 6, 7 = MODS): Fn = next tab, Right = next page, Down = next line."""
        self.open_menu()
        for _ in range(12):
            t = self.menu()[0]
            if t == tab: break
            self.key("f", 110, 0.5); self.settle()
        for _ in range(20):
            t, p, l, _s = self.menu()
            if t != tab: raise Crash(f"left tab {tab} while paging: {self.menu()}")
            if p == page: break
            self.key("right" if p < page else "left", 110, 0.4); self.settle()
        for _ in range(12):
            l = self.menu()[2]
            if l == line: return
            self.key("down" if l < line else "up", 110, 0.3); self.settle()
        raise Crash(f"menu page {tab}/{page} line {line} not reached: {self.menu()}")

    def goto_row(self, idx):
        """Line idx (0-based over all pages, 6 a page) of the open list."""
        pg, row = idx // 6 + 1, idx % 6; miss = 0
        for _ in range(40):
            t, p, r, s = self.menu()
            if (p, r) == (pg, row): return
            ok = self.step_key(("right" if p < pg else "left") if p != pg else ("down" if r < row else "up"))
            miss = 0 if ok else miss + 1
            if miss == 4: raise Crash(f"the menu does not react to keys any more: {self.menu()}")
        raise RuntimeError(f"line {idx} not reached: {self.menu()}")

    def to_mod(self, name):
        self.mods_tab(); d = self.mods()
        if name not in d: raise KeyError(f"{name}: {list(d)}")
        self.goto_row(d[name]["i"]); return d[name]

    def press_status(self, name):
        """The key presses a user makes to switch a mod: directly, or in the mod's page on "Mod Status"."""
        d = self.to_mod(name)
        if d["items"] and not d["invalid"]:                     # while a mod reads ERR its page does not open: Enter on its line is the next press
            self.enter(name); self.goto_row(1)
        self.key("ret", 120, 0.1)
        return d

    def enter(self, name):
        """The mod's own page; the cursor stands on it already."""
        self.key("ret", 120, 0)
        if not self.until(lambda: self.menu()[3] >= 0, 3): raise RuntimeError(f"page of {name} did not open: {self.menu()}")
        self.wait(0.25)

    def switch(self, name, want, wait=0.6):
        """Mod ON/OFF by keys. Returns (record after, new log lines)."""
        a = self.logs(); r = self.mods()[name]
        if bool(r["enabled"]) == bool(want): return r, {}
        self.press_status(name); self.until(lambda: self.mods()[name]["enabled"] != r["enabled"], 3); self.wait(wait)
        r = self.mods()[name]; b = self.logs()
        self.say(f"{name} -> {'ON' if want else 'OFF'}: enabled={r['enabled']} invalid={r['invalid']} stale={r['stale']} log={self.newlog(a, b)}")
        return r, self.newlog(a, b)

    def option(self, name, item, val, wait=0.3):
        """Choose value number val of option number item by keys."""
        a = self.logs(); d = self.to_mod(name); n = len(d["items"][item]["opts"])
        self.enter(name); self.goto_row(2 + item)
        for _ in range(n + 1):
            v = self.mods()[name]["vals"][item]
            if v == val: break
            self.key("ret", 120, 0); self.until(lambda: self.mods()[name]["vals"][item] != v, 3); self.wait(wait)
        r = self.mods()[name]; b = self.logs(); self.back()
        ok = r["vals"][item] == val
        self.say(f"{name} / {d['items'][item]['label']} = {d['items'][item]['opts'][val]}: {'ok' if ok else 'NOT SET ' + str(r['vals'])} log={self.newlog(a, b)}")
        return r, self.newlog(a, b)

    def live(self):
        """Close menus and messages, leave the "for viewfinder" display."""
        for i in range(12):
            a = self.settle(); k = self.kind(a)
            if k == "live": return a
            if k == "menu": self.key("m", 120, 0.9)
            elif k == "dialog": self.key("ret", 120, 0.9)
            else: self.key(("s", "up", "p", "m")[i % 4], 200, 1.0)       # half press leaves playback; up = DISP
        raise Crash("no live picture")


if __name__ == "__main__":
    if len(sys.argv) < 3: print(__doc__); sys.exit(1)
    run, cmd, a = sys.argv[1], sys.argv[2], sys.argv[3:]
    c = Cam(run)
    if cmd == "state":
        for n, r in c.mods().items():
            print(f"{r['i']:2} {n:20} {'ON ' if r['enabled'] else 'off'} inv={r['invalid']} stale={r['stale']} fl={r['flags']:3} at {r['addr']:08x}+{r['size']:x}+{r['bss']:x} " +
                  "; ".join(f"{i['label']}={i['opts'][v]}" for i, v in zip(r["items"], r["vals"])))
        print("menu (tab, page, line, open mod):", c.menu(), "| picture:", c.kind(c.pic()), "| faults:", c.health())
    elif cmd in ("on", "off"): c.switch(a[0], cmd == "on")
    elif cmd == "set": c.option(a[0], int(a[1]), int(a[2]))
    elif cmd == "live": c.live()
    print("faults:", c.health())
