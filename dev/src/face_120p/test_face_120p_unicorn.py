#!/usr/bin/env python3
"""Unicorn tests for Face120p.mod against real FW 4.04 libObj.so + libSysDef.so bytes.

MOD_PATH = the .mod to test (default build/Face120p.mod), FW_LIB = folder of the 4.04 libraries, AVCAM = av-cam.bin."""
import os
import pathlib
import struct
import sys
import unittest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_INTR
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4, UC_ARM_REG_R7, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "mod_common"))
from core_sim import CoreSim  # noqa: E402

MOD = pathlib.Path(os.environ.get("MOD_PATH", HERE / "build" / "Face120p.mod"))
FW_LIB = pathlib.Path(os.environ.get("FW_LIB", "/Users/lovewaveph/Movies/Sony-A7III-10bit-Research/emulator/a7m3_extracted_404/usr/lib"))
LIBOBJ, LIBSYS = FW_LIB / "libObj.so", FW_LIB / "libSysDef.so"
AVCAM = pathlib.Path(os.environ.get("AVCAM", "/Users/lovewaveph/Movies/Sony-A7III-10bit-Research/emulator/a7m3_inputs/av-cam.bin"))

MOD_BASE, STACK_TOP, LR_SENT = 0x50000000, 0x50200000, 0x501ff000
OBJ_BASE, SYS_BASE = 0x10000000, 0x20000000
AVCAM_PA = 0x035c6000
SITE3_PA = 0x03934eec                   # the third of the mod's five av-cam sites
OG_SIG_PA = 0x03e0d798                  # first word Open Gate 3:2 writes
OG_SIG_ON = bytes.fromhex("600cd20f")   # its value while Open Gate is ON (0x0fd20c60, stock 0x0d620c60)


class TestFace120p(unittest.TestCase):
    def _run_case(self, corrupt_obj=False, corrupt_sys=False, script=None, no_lib=False):
        raw = MOD.read_bytes()
        magic, ver, flags, name, csz, fnv, bss, on_off, off_off, nh = struct.unpack_from("<III32sIIIIII", raw, 0)
        self.assertEqual((magic, ver, nh), (0x444f4d53, 2, 0))
        self.assertEqual(name.split(b"\0")[0], b"Face Track 120p")
        code = raw[68 : 68 + csz]

        obj_bytes = LIBOBJ.read_bytes()
        sys_bytes = LIBSYS.read_bytes()
        av_orig = bytearray(AVCAM.read_bytes())
        av_mem = bytearray(av_orig)
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.mem_map(MOD_BASE, 0x100000)
        uc.mem_map(STACK_TOP - 0x10000, 0x10000)
        uc.mem_write(MOD_BASE, code)
        uc.mem_write(LR_SENT & ~0xfff, b"\0")

        # Map exact real FW 4.04 libObj.so pages (0xb4f000..0xb51000)
        uc.mem_map(OBJ_BASE + 0xb4f000, 0x2000)
        orig_obj = bytearray(obj_bytes[0xb4f000 : 0xb51000])
        if corrupt_obj:
            orig_obj[0x744] ^= 0xff
        uc.mem_write(OBJ_BASE + 0xb4f000, bytes(orig_obj))

        # Map real FW 4.04 libSysDef.so .data segment (VA 0x20000..0x289000, file offset 0x18000..)
        sys_len = 0x270000
        uc.mem_map(SYS_BASE + 0x20000, sys_len)
        orig_sys = bytearray(sys_bytes[0x18000 : 0x18000 + sys_len]).ljust(sys_len, b"\0")
        if corrupt_sys:
            orig_sys[0x06e634 - 0x20000] ^= 0xff
        uc.mem_write(SYS_BASE + 0x20000, bytes(orig_sys))

        maps = (
            f"{OBJ_BASE:08x}-{OBJ_BASE+0x1200000:08x} r-xp 00000000 1f:00 1 /usr/lib/libObj.so\n"
            f"{SYS_BASE:08x}-{SYS_BASE+0x0019000:08x} r-xp 00000000 1f:00 2 /usr/lib/libSysDef.so\n"
        ).encode()
        if no_lib:
            maps = maps.replace(b"libSysDef.so", b"libOther.so")
        files, log, mprots, flushes = {}, [], [], []
        nfd = [10]
        st = {"core": None, "mprotect": 0, "devmem": True}    # core: the real loader; the rest: what the kernel answers

        def svc(u, intno, ud):
            core = st["core"]
            if core and core.owns(u.reg_read(UC_ARM_REG_PC)):
                return core.svc(u)
            r0, r1, r2 = (u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
            n = u.reg_read(UC_ARM_REG_R7)
            ret = 0
            if n == 5:
                path = bytes(u.mem_read(r0, 64)).split(b"\0")[0].decode()
                fd = nfd[0]; nfd[0] += 1
                files[fd] = [path, maps if path == "/proc/self/maps" else b"", 0]
                ret = fd if st["devmem"] or path != "/dev/mem" else -13
            elif n == 3:
                f = files[r0]
                ch = f[1][f[2]:f[2]+r2]; f[2] += len(ch)
                u.mem_write(r1, ch); ret = len(ch)
            elif n == 4:
                d = bytes(u.mem_read(r1, r2))
                if files[r0][0].endswith("face_120p.log"):
                    log.append(d.decode().strip())
                ret = len(d)
            elif n == 6:
                files.pop(r0, None)
            elif n == 125:
                mprots.append((r0, r1, r2))
                ret = st["mprotect"]
            elif n == 144:  # msync: is the loader's record mapped?
                ret = 0 if core and core.mapped(r0, r1) else -12
            elif n == 180:  # pread64(fd, buf, count, pad, off_lo, off_hi)
                phys = u.reg_read(UC_ARM_REG_R4)
                if files[r0][0] == "/dev/mem":
                    fo = phys - AVCAM_PA
                    ch = bytes(av_mem[fo:fo+r2]) if 0 <= fo and fo + r2 <= len(av_mem) else b"\x00" * r2
                    u.mem_write(r1, ch); ret = len(ch)
            elif n == 181:  # pwrite64(fd, buf, count, pad, off_lo, off_hi)
                phys = u.reg_read(UC_ARM_REG_R4)
                if files[r0][0] == "/dev/mem":
                    fo = phys - AVCAM_PA
                    d = bytes(u.mem_read(r1, r2))
                    av_mem[fo:fo+r2] = d; ret = len(d)
            elif n == 0x0f0002:
                flushes.append((r0, r1))
            u.reg_write(UC_ARM_REG_R0, ret & 0xffffffff)

        uc.hook_add(UC_HOOK_INTR, svc)

        def call(off, arg):
            uc.reg_write(UC_ARM_REG_SP, STACK_TOP - 64)
            uc.reg_write(UC_ARM_REG_R0, arg)
            uc.reg_write(UC_ARM_REG_LR, LR_SENT | 1)
            uc.emu_start((MOD_BASE + off) | 1, LR_SENT, count=500000)

        if script:
            def libs():
                return bytes(uc.mem_read(OBJ_BASE + 0xb4f000, 0x2000)), bytes(uc.mem_read(SYS_BASE + 0x20000, sys_len))
            core = CoreSim(uc, LR_SENT, STACK_TOP - 64, "Face Track 120p", MOD_BASE, csz, bss, on_off, off_off, flags)
            st["core"] = core
            return script(core, st, libs, av_mem, log, (bytes(orig_obj), bytes(orig_sys), bytes(av_orig)))
        call(on_off, 1)
        after_on_obj = bytes(uc.mem_read(OBJ_BASE + 0xb4f000, 0x2000))
        after_on_sys = bytes(uc.mem_read(SYS_BASE + 0x20000, sys_len))
        after_on_av = (
            bytes(av_mem[0x56967e:0x569682]),
            bytes(av_mem[0x569690:0x569692]),
            bytes(av_mem[0x36eeec:0x36eeee]),
            bytes(av_mem[0x36ef0a:0x36ef0e]),
            bytes(av_mem[0x36ef38:0x36ef3a]),
        )
        if not corrupt_obj and not corrupt_sys:
            call(off_off, 0)
        after_off_obj = bytes(uc.mem_read(OBJ_BASE + 0xb4f000, 0x2000))
        after_off_sys = bytes(uc.mem_read(SYS_BASE + 0x20000, sys_len))
        after_off_av = (
            bytes(av_mem[0x56967e:0x569682]),
            bytes(av_mem[0x569690:0x569692]),
            bytes(av_mem[0x36eeec:0x36eeee]),
            bytes(av_mem[0x36ef0a:0x36ef0e]),
            bytes(av_mem[0x36ef38:0x36ef3a]),
        )
        return orig_obj, orig_sys, after_on_obj, after_on_sys, after_off_obj, after_off_sys, log, mprots, flushes, after_on_av, after_off_av

    def test_01_on_and_off_exact_roundtrip(self):
        orig_o, orig_s, on_o, on_s, off_o, off_s, log, mprots, flushes, on_av, off_av = self._run_case()
        self.assertIn("f120_on 00160022", log)
        self.assertIn("f120_off 00160022", log)
        self.assertIn("f120_rtos_on 00000005", log)
        self.assertIn("f120_rtos_off 00000005", log)
        self.assertEqual(on_av, tuple(bytes.fromhex(h) for h in ("4ff00100", "0120", "0122", "4ff00102", "0123")))
        self.assertEqual(off_av, tuple(bytes.fromhex(h) for h in ("40eb0300", "0020", "0022", "42eb0c02", "0023")))
        self.assertNotEqual(on_o, bytes(orig_o))
        self.assertNotEqual(on_s, bytes(orig_s))
        self.assertEqual(off_o, bytes(orig_o), "OFF must restore libObj.so byte-for-byte")
        self.assertEqual(off_s, bytes(orig_s), "OFF must restore libSysDef.so byte-for-byte")
        self.assertEqual(len(flushes), 2)
        self.assertEqual([p for _, _, p in mprots], [7, 5, 7, 5])

    def test_02_bad_obj_fingerprint_fails_closed(self):
        orig_o, orig_s, on_o, on_s, _, _, log, mprots, _, _, _ = self._run_case(corrupt_obj=True)
        self.assertTrue(any("f120_obj_fp" in x for x in log), log)
        self.assertEqual((on_o, on_s, mprots), (bytes(orig_o), bytes(orig_s), []))

    def test_03_bad_sysdef_fingerprint_fails_closed(self):
        orig_o, orig_s, on_o, on_s, _, _, log, mprots, _, _, _ = self._run_case(corrupt_sys=True)
        self.assertTrue(any("f120_sys_fp" in x for x in log), log)
        self.assertEqual((on_o, on_s, mprots), (bytes(orig_o), bytes(orig_s), []))

    # The rest runs through the real loader (components/core.bin): state() is what the MODS page prints.
    def _refused(self, cause, undo, tag, **kw):
        """ON refused: nothing written, ERR on the page; the next press clears it; with the cause gone ON works."""
        def script(core, st, libs, av, log, stock):
            cause(st, av)
            before = bytes(av)
            self.assertEqual(core.press(), "ERR", tag)
            self.assertTrue(any(x.startswith(tag) for x in log), log)
            self.assertEqual((*libs(), bytes(av)), (stock[0], stock[1], before), "a refused ON changes nothing")
            if undo:
                undo(st, av)
                self.assertEqual(core.press(), "OFF")
                self.assertEqual((*libs(), bytes(av)), stock)
                self.assertEqual(core.press(), "ON")
                self.assertNotEqual(libs()[0], stock[0])
                self.assertEqual(core.press(), "OFF")
                self.assertEqual((*libs(), bytes(av)), stock)
        self._run_case(script=script, **kw)

    @staticmethod
    def _poke(pa, data):
        def f(st, av):
            av[pa - AVCAM_PA:pa - AVCAM_PA + len(data)] = data
        return f

    def test_04_refused_while_open_gate_is_on(self):
        self._refused(self._poke(OG_SIG_PA, OG_SIG_ON), self._poke(OG_SIG_PA, bytes.fromhex("600c620d")), "f120_og_on 0fd20c60")

    def test_05_changed_av_cam_site_is_seen_before_anything_is_written(self):
        self._refused(self._poke(SITE3_PA, b"\x5a\x22"), self._poke(SITE3_PA, b"\x00\x22"), "f120_rtos_fp 00000002")

    def test_06_every_other_refusal_is_shown_as_err(self):
        def none(st, av): pass
        def no_mem(st, av): st["devmem"] = False
        def mem(st, av): st["devmem"] = True
        def no_prot(st, av): st["mprotect"] = -13
        def prot(st, av): st["mprotect"] = 0
        self._refused(self._poke(AVCAM_PA + 4, b"XXXX"), self._poke(AVCAM_PA + 4, b"ORIL"), "f120_liro_bad")
        self._refused(no_mem, mem, "f120_mem_err 0000000d")
        self._refused(no_prot, prot, "f120_mprot_err")
        self._refused(none, None, "f120_obj_fp", corrupt_obj=True)
        self._refused(none, None, "f120_sys_fp", corrupt_sys=True)
        self._refused(none, None, "f120_nolib 00000001", no_lib=True)

    def test_07_off_still_restores_the_libraries_over_a_changed_site(self):
        """The libraries go back, the five av-cam sites do not (one holds a foreign value): the page must not say OFF."""
        def script(core, st, libs, av, log, stock):
            self.assertEqual(core.press(), "ON")
            self._poke(SITE3_PA, b"\x5a\x22")(st, av)
            for _ in range(2):
                log.clear()
                self.assertEqual((core.press(), core.name()), ("ERR", "Face Track: pull the battery"))
                self.assertEqual(libs(), stock[:2])
                self.assertIn("f120_rtos_fp 00000002", log)
                self.assertIn("off_shown_err 00000007", log)
                self.assertEqual(bytes(av[SITE3_PA - AVCAM_PA:SITE3_PA - AVCAM_PA + 2]), b"\x5a\x22", "a foreign value is left alone")
            self._poke(SITE3_PA, b"\x01\x22")(st, av)
            self.assertEqual((core.press(), core.name()), ("OFF", "Face Track 120p"))
            self.assertEqual((*libs(), bytes(av)), stock)
        self._run_case(script=script)

    def test_08_refused_on_then_off_holds_nothing(self):
        def script(core, st, libs, av, log, stock):
            self._poke(SITE3_PA, b"\x5a\x22")(st, av)
            self.assertEqual((core.press(), core.press(), core.name()), ("ERR", "OFF", "Face Track 120p"))
            self.assertEqual(libs(), stock[:2])
        self._run_case(script=script)


if __name__ == "__main__":
    unittest.main(verbosity=2)
