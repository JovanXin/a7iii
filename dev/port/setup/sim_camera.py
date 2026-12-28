"""A simulated A7 III on USB, for testing the loader without a camera.

It takes the place of libusb, so the real pyusb and the repo's real pmca code run on top of it, on a clock of its own.
Where the behaviour comes from:
  service mode, file commands and their error numbers   pmca, and the camera's own libJiritsu.so (4.04), read statically
  the launcher and its receipt                          the script inside the pack's libJit.so, and a receipt written by
                                                        the real firmware in the virtual camera (23 Dec 2026)
  USB that stalls or drops during the install           the project's notes E0843 and E0846
  what kextstat and diskutil print                      this Mac with the real camera connected (22 Dec 2026)
"""
from __future__ import annotations

import errno
import hashlib
import heapq
import itertools
import posixpath
import re
import struct
from types import SimpleNamespace as Thing

from pmca.usb import constants, crypto
import usb.backend
import usb.core

MASS_STORAGE, SERVICE, AUTO, MTP = 0x0C02, 0x0336, 0x0C01, 0x0C03
STAGE, MODS, KIT = "/tmp_bt/mlv2", "/tmp_bt/mods", "/tmp_bt/kit/mlv2_ram_launch.sh"
RECEIPT, LIBJIT = STAGE + "/receipt", "/tmp/jiritsu/libJit.so"
MiB = 1 << 20

STATE = "preload=absent setting_manifest=7113ab7318c165396a3d9acebead402d57603c59c2e72ec62da614fc0ce43db4"
TARGET = "TARGET /proc/158 view_bias=fd2a6000 testcmd_bias=00398000"
STEPS = {
    "start": ["A7M3_RAM_LAUNCH_START pid=499 kit=/tmp_bt/kit"],
    "pre": ["A7M3_RAM_PRE " + STATE],
    "ready": ["A7M3_RAM_READY im_pid=158", "A7M3_RAM_USB_WAIT"],
    "unpack": ["card.tar: OK"],
    "check": [TARGET, "STATE hooks=stock v1_build=-1 shim=zero", "MLV2_RESULT=0 changed=0"],
    "install": [TARGET, "FREEZE_PARKED tid=398 state=D", "FREEZE threads=176 attempt=1",
                "STATE hooks=stock v1_build=-1 shim=zero",
                "INSTALLED shim=059fa800..059fabf0 hooks=059fab01,059fab51,059fab61",
                "RESUME_PARKED tid=398 state=D (detached at exit, no stop pending)", "RESUME count=175 late=0 result=0",
                "MLV2_RESULT=0 changed=1"],
    "verify": [TARGET, "STATE hooks=v2 v1_build=-1 shim=shim", "MLV2_RESULT=0 changed=0"],
    "post": ["A7M3_RAM_INSTALLED", "A7M3_RAM_POST " + STATE, "A7M3_RAM_PERSISTENT_UNCHANGED", "A7M3_RAM_USB_DONE"],
}
GOOD_RECEIPT = "\n".join(line for lines in STEPS.values() for line in lines) + "\n"


def no_real_usb() -> None:
    """From here on nothing in this process can reach a real USB device."""
    import usb.backend.libusb0
    import usb.backend.libusb1
    import usb.backend.openusb

    def blocked(*_args, **_kwargs):
        raise RuntimeError("a test tried to use real USB")

    for backend in (usb.backend.libusb0, usb.backend.libusb1, usb.backend.openusb):
        backend.get_backend = blocked


class Clock:
    """Time that only passes when somebody waits; jobs run when their moment comes."""

    def __init__(self):
        self.time, self.jobs, self.count = 1000.0, [], itertools.count()

    def now(self) -> float:
        return self.time

    def after(self, seconds: float, job) -> None:
        heapq.heappush(self.jobs, (self.time + seconds, next(self.count), job))

    def sleep(self, seconds: float) -> None:
        end = self.time + seconds
        while self.jobs and self.jobs[0][0] <= end:
            self.time, _, job = heapq.heappop(self.jobs)
            job()
        self.time = max(self.time, end)

    def run(self, steps) -> None:
        """Run a generator that yields the seconds it wants to wait."""
        wait = next(steps, None)
        if wait is not None:
            self.after(wait, lambda: self.run(steps))


class SimCamera(usb.backend.IBackend):
    """The camera as libusb would show it. Tests change its attributes to make it misbehave."""

    def __init__(self, mode: int | None = MASS_STORAGE):
        self.clock = Clock()
        self.mode, self.plugged, self.plugged_at = mode, 1, 0.0  # `plugged` counts how often it came onto USB
        self.others: list[int] = []  # product numbers of further Sony devices on USB
        # What goes wrong:
        self.claim_error = None  # (text, libusb number, errno) when a program tries to take over the interface
        self.sony_driver = self.disk_busy = False  # on the Mac
        self.service_refused = False  # stays in Mass Storage mode
        self.jitter: dict[str, list[int]] = {}  # {path: error numbers for the next reads of it}
        self.put_error: dict[str, int] = {}  # {path: error number when it is written}
        self.fails: tuple[str, list[str]] = ("", [])  # (launcher step, what it prints instead before it stops)
        self.then: tuple[float, list[str]] | None = None  # (seconds, what it prints after that, still before it stops)
        self.start_seconds, self.freeze_seconds, self.extra_seconds = 0.4, 3.0, 0.0
        self.unplug_at, self.back_in = "", None  # the cable comes out at this file, and goes back in after so many seconds
        self.drop = None  # (seconds after usb_ready, seconds until it is back or None, product number then)
        # Its memory:
        self.files: dict[str, bytes] = {}
        self.sockets: set[str] = set()
        self.folders = {"/tmp", "/tmp/jiritsu", "/tmp_bt"}
        self.mounts: dict[str, int] = {}  # {memory disk: size}
        # What happened, for the tests:
        self.commands: list[tuple[float, int, str]] = []  # (time, command, path)
        self.usb_times: list[float] = []
        self.claims: list[int] = []
        self.stops: list[float] = []
        self.unmounted: list[str] = []
        self.ready_at = None
        self.used_after_error: list[str] = []
        self.new_connection()

    # ------------------------------------------------------------ the launcher on the camera

    def constructor(self, library: bytes) -> None:
        """What libJit.so does when the camera loads it."""
        if "/tmp_bt" in self.mounts:
            return  # without a word
        self.mounts["/tmp_bt"] = 4 * MiB
        self.files[KIT] = script = library[library.index(b"#!/bin/sh"):].split(b"\0")[0]
        self.clock.run(self.launcher(re.search(rb"set -- ([0-9a-f]{64})", script).group(1).decode()))

    def launcher(self, digest: str):
        def step(name: str) -> bool:
            broken = self.fails[0] == name
            self.say(self.fails[1] if broken else STEPS[name])
            if broken and self.then:
                self.clock.after(self.then[0], lambda: self.say(self.then[1]))
            return not broken

        yield self.start_seconds
        if STAGE in self.folders:
            return  # mkdir "$stage" || exit 0
        self.folders.add(STAGE)
        if not step("start"):
            return
        yield 1.5
        if not step("pre"):
            return
        yield 1
        if not step("ready"):
            return
        for _ in range(60):
            if STAGE + "/usb_ready" in self.files:
                break
            yield 1
        else:
            self.write(RECEIPT, self.files[RECEIPT] + b"A7M3_RAM_USB_TIMEOUT\n")
            return self.clean_stage()
        yield 0.5 + self.extra_seconds
        parts = sorted(path for path in self.files if re.fullmatch(STAGE + r"/p\d\d\d", path))
        archive = b"".join(self.files[path] for path in parts)
        self.clean_stage()
        if hashlib.sha256(archive).hexdigest() != digest:
            self.fails = ("unpack", ["card.tar: FAILED", "sha256sum: WARNING: 1 of 1 computed checksums did NOT match"])
        if not step("unpack"):
            return
        yield 1
        if not step("check"):
            return
        self.frozen = self.freeze_seconds > 0
        yield self.freeze_seconds
        self.frozen = False
        self.answer_waiting()
        if not step("install"):
            return
        yield 0.5
        if step("verify"):
            yield 1
            if step("post"):
                self.folders.add(MODS)

    def say(self, lines: list[str]) -> None:
        self.write(RECEIPT, self.files.get(RECEIPT, b"") + "".join(line + "\n" for line in lines).encode())

    def clean_stage(self) -> None:
        for path in [p for p in self.files if re.fullmatch(STAGE + r"/(p\d\d\d|usb_ready)", p)]:
            del self.files[path]

    # ------------------------------------------------------------ its memory

    def write(self, path: str, data: bytes) -> bool:
        disk = next((name for name in self.mounts if path.startswith(name + "/")), None)
        used = sum(len(one) for name, one in self.files.items() if disk and name.startswith(disk + "/") and name != path)
        if disk and used + len(data) > self.mounts[disk]:
            return False
        folder = posixpath.dirname(path)
        while folder != "/":
            self.folders.add(folder)
            folder = posixpath.dirname(folder)
        self.files[path] = data
        return True

    def bluetooth_on(self) -> None:
        self.mounts["/tmp_bt"] = MiB
        self.files.update({"/tmp_bt/bsa_s_pid": b"231\n", "/tmp_bt/ble_local_keys": b"secret"})
        self.sockets.add("/tmp_bt/bt-daemon-socket")

    def loaded(self, pack: str, receipt: str = GOOD_RECEIPT, **logs: str) -> None:
        """As after a load of the pack whose MLV2.TAR has this checksum."""
        self.mounts["/tmp_bt"] = 4 * MiB
        self.folders |= {STAGE, MODS}
        self.files.update({KIT: f"#!/bin/sh\nset -- {pack}\n".encode(), RECEIPT: receipt.encode()})
        self.files.update({f"{MODS}/{name}.log": text.encode() for name, text in logs.items()})

    def battery_out(self) -> None:
        self.files = {path: data for path, data in self.files.items() if not path.startswith("/tmp_bt/")}
        self.folders -= {STAGE, MODS}
        self.mounts.clear()

    # ------------------------------------------------------------ the file commands (libJiritsu.so)

    def file_command(self, code: int, body: bytes) -> tuple[int, bytes]:
        if code == 0x400F:  # path
            name = body[1:-1].decode()
            if body[:1] + body[-1:] != b"\0\0" or len(body) > 0x200 or re.search(r"[\n\r,]", name):
                return 0x10000201, b""
            self.path = posixpath.normpath(name if name.startswith("/tmp/jiritsu") else "/tmp/jiritsu/" + name)
            self.commands.append((self.clock.now(), code, self.path))
            return 0, b""
        path, self.path = (self.path, None) if code != 0x4002 else ("", self.path)
        self.commands.append((self.clock.now(), code, path or body.hex()))
        if path and path == self.unplug_at:
            self.unplug_at = ""
            self.clock.after(0, lambda: self.replug(self.back_in))
        if code == 0x4002:  # mount, unmount
            self.service_folder = body == b"\0\0"
            return (0, b"") if body in (b"\0\0", b"\0\1") else (0x10000201, b"")
        assert self.service_folder, "a file command without the service folder"
        if path is None:
            return 0x10000201, b""
        if code == 0x4010:  # write
            return (self.put(path, body[3:]) if body[:3] == b"\0\xff\0" else 0x10000201), b""
        if code == 0x4011:  # read
            return self.get(path) if body == b"\0\xff\0" else (0x10000201, b"")
        if code == 0x4012 and body == b"\0":  # delete
            return (0 if self.files.pop(path, None) is not None else 0x1000000B), b""
        raise AssertionError(f"the loader must never send command {code:#06x}")

    def put(self, path: str, data: bytes) -> int:
        if path == LIBJIT and "/tmp/jbusy" in self.files:
            return 0x10000011
        if path in self.put_error:
            return self.put_error[path]
        if not self.write(path, data):
            return 0x10000009
        if path == LIBJIT:
            self.constructor(data)
        if path == STAGE + "/usb_ready":
            self.ready_at = self.clock.now()
            if self.drop:
                self.clock.after(self.drop[0], lambda: self.replug(*self.drop[1:]))
        return 0

    def get(self, path: str) -> tuple[int, bytes]:
        assert "keys" not in path and "fifo" not in path, f"the loader must never open {path}"
        if self.jitter.get(path):
            return self.jitter[path].pop(0), b""
        if path in self.sockets:
            return 0x10000008, b""
        return (0, self.files[path]) if path in self.files else (0x10000006, b"")

    # ------------------------------------------------------------ service mode (pmca/usb/sony.py)

    def new_connection(self) -> None:
        self.incoming, self.outgoing = [], []
        self.signed_in, self.rounds, self.sequence = False, 0, 1
        self.path, self.service_folder, self.frozen, self.failed = None, False, False, False

    def replug(self, back_in: float | None, mode: int = MASS_STORAGE) -> None:
        """The camera leaves USB and, after `back_in` seconds, comes back."""
        self.mode = None
        if back_in is not None:
            def back():
                frozen = self.frozen
                self.mode, self.plugged, self.plugged_at = mode, self.plugged + 1, self.clock.now()
                self.new_connection()
                self.frozen = frozen
            self.clock.after(back_in, back)

    def sign_in(self, packet: bytes) -> bytes:
        command, _salt, data = struct.unpack(">HH512s", packet)
        command, answer = ~command & 0xFFFF, bytes(512)
        sha256 = self.mode == SERVICE  # both ways of signing in are used, one per mode
        if command == 1:
            self.challenge = bytes((self.rounds * 7 + n * 13) & 0xFF for n in range(512))
            result, answer = (8 if sha256 else 2), self.challenge
        elif command == 3:
            keys = constants.senserKeysSha256 if sha256 else constants.senserKeysSha1
            secret = self.challenge + keys[self.rounds] if self.mode == SERVICE else self.challenge[:4]
            want = hashlib.sha256(secret).digest() if sha256 else crypto.sha1_faulty(secret)
            self.rounds += data[:1 + len(want)] == b"\1" + want
            result = 4
        else:
            assert command == 5
            self.signed_in = self.rounds == 3
            result, answer = 6, bytes([1 if self.signed_in else 2]) + bytes(511)
        return struct.pack(">HH512s", ~(result + 0x0123) & 0xFFFF, 0x0123, answer)

    def answer_waiting(self) -> None:
        while self.incoming and not self.frozen:
            packet = self.incoming.pop(0)
            if not self.signed_in:
                self.outgoing.append(self.sign_in(packet))
                continue
            size, function, sequence = struct.unpack_from("<IHH", packet)
            category, code = struct.unpack_from("<HH", packet, 12)
            assert (size, function, category) == (len(packet) - 12, 0x40, 0x1001), "only file commands may be sent"
            if self.failed:
                self.used_after_error.append(f"{code:#06x}")
            status, data = self.file_command(code, packet[16:])
            data = struct.pack("<I", status) + data
            self.outgoing.append(struct.pack("<IHHBBBB", len(data), function, sequence, 0, 0, 0, 0))
            self.outgoing += [data[at:at + 0x8000] for at in range(0, len(data), 0x8000)]

    # ------------------------------------------------------------ libusb

    def error(self, text: str, number: int, code: int | None):
        self.failed = True
        kind = usb.core.USBTimeoutError if number == -7 else usb.core.USBError
        return kind(text, number, code)

    def transfer(self, handle, size: int) -> None:
        self.usb_times.append(self.clock.now())
        self.clock.sleep(0.002 + size / 10e6)
        if handle.number != self.plugged or self.mode is None:
            raise self.error("No such device (it may have been disconnected)", -4, errno.ENODEV)

    def enumerate_devices(self):
        if self.mode is not None:
            yield Thing(product=self.mode, number=self.plugged)
        for product in self.others:
            yield Thing(product=product, number=0)

    def get_device_descriptor(self, dev):
        return Thing(bLength=18, bDescriptorType=1, bcdUSB=0x200, bDeviceClass=0, bDeviceSubClass=0, bDeviceProtocol=0,
                     bMaxPacketSize0=64, idVendor=0x054C, idProduct=dev.product, bcdDevice=0x100, iManufacturer=0,
                     iProduct=0, iSerialNumber=0, bNumConfigurations=1, address=dev.number, bus=1, port_number=1,
                     port_numbers=(1,), speed=3)

    def get_configuration_descriptor(self, dev, config):
        if config:
            raise IndexError
        return Thing(bLength=9, bDescriptorType=2, wTotalLength=32, bNumInterfaces=1, bConfigurationValue=1,
                     iConfiguration=0, bmAttributes=0xC0, bMaxPower=0, extra_descriptors=[])

    def get_interface_descriptor(self, dev, intf, alt, config):
        if intf or alt or config:
            raise IndexError
        return Thing(bLength=9, bDescriptorType=4, bInterfaceNumber=0, bAlternateSetting=0, bNumEndpoints=2,
                     bInterfaceClass=255 if dev.product == SERVICE else 8, bInterfaceSubClass=0, bInterfaceProtocol=0,
                     iInterface=0, extra_descriptors=[])

    def get_endpoint_descriptor(self, dev, ep, intf, alt, config):
        address = (0x81, 0x02)[ep]
        return Thing(bLength=7, bDescriptorType=5, bEndpointAddress=address, bmAttributes=2, wMaxPacketSize=512,
                     bInterval=0, bRefresh=0, bSynchAddress=0, extra_descriptors=[])

    def open_device(self, dev):
        return Thing(product=dev.product, number=dev.number)

    def close_device(self, handle):
        pass

    def set_configuration(self, handle, value):
        pass

    def get_configuration(self, handle):
        return 1

    def is_kernel_driver_active(self, handle, intf):
        return handle.product == MASS_STORAGE

    def detach_kernel_driver(self, handle, intf):
        pass

    def claim_interface(self, handle, intf):
        self.claims.append(handle.product)
        if handle.number != self.plugged or self.mode is None:
            raise self.error("No such device (it may have been disconnected)", -4, errno.ENODEV)
        if self.claim_error:
            raise self.error(*self.claim_error)
        assert self.mode == SERVICE or not self.mounted_disks(), "the camera's disks were still in use by the Mac"
        self.failed = False

    def release_interface(self, handle, intf):
        pass

    def ctrl_transfer(self, handle, kind, request, value, index, data, timeout):
        self.transfer(handle, 0)
        assert (kind, request) == (0x43, 1)
        if (value, index) == (0x37FF, 0xD7AA):  # start
            self.incoming, self.outgoing, self.rounds = [], [], 0
        else:
            assert (value, index) == (0xC800, 0x2855)  # stop
            self.stops.append(self.clock.now())
            if self.signed_in and not self.service_refused:
                self.clock.after(0, lambda: self.replug(1.5, MASS_STORAGE if handle.product == SERVICE else SERVICE))
        return 0

    def bulk_write(self, handle, ep, intf, data, timeout):
        self.transfer(handle, len(data))
        self.incoming.append(bytes(data))
        self.answer_waiting()
        return len(data)

    def bulk_read(self, handle, ep, intf, buff, timeout):
        self.transfer(handle, 0)
        end = self.clock.now() + timeout / 1000
        while not self.outgoing and self.clock.now() < end:
            self.clock.sleep(0.05)
            self.transfer(handle, 0)
        if not self.outgoing:
            raise self.error("Operation timed out", -7, errno.ETIMEDOUT)
        packet = self.outgoing.pop(0)
        assert len(packet) <= len(buff), "libusb would report an overflow"
        for at, byte in enumerate(packet):
            buff[at] = byte
        return len(packet)

    # ------------------------------------------------------------ the Mac's own tools

    def disks(self) -> list[str]:
        """The camera's disks as the Mac lists them: a small one with Sony's software, and the memory card."""
        there = self.mode == MASS_STORAGE and self.clock.now() > self.plugged_at + 2
        return [f"/dev/disk{self.plugged * 2 + n}" for n in (2, 3)] if there else []

    def mounted_disks(self) -> list[str]:
        """The Mac opens them a moment after they are listed, whatever was unmounted before that."""
        ready = self.clock.now() > self.plugged_at + 4
        return [disk for disk in self.disks() if disk not in self.unmounted] if ready else []

    def mac(self, *command: str) -> tuple[int, str]:
        tool, *rest = command
        if tool.endswith("kextstat"):
            return 0, "Index Refs Address            Size       Wired      Name (Version) UUID <Linked Against>\n" + (
                "  268    0 0                  0x578c     0x578c     com.sony.driver.dsccamDeviceInfo00 (1) "
                "F4E22627-2A26-3C60-BB36-45F500CDAAEF <66 65 23 6 5>\n" * self.sony_driver)
        if rest == ["list", "external", "physical"]:
            return 0, "".join(f"{disk} (external, physical):\n   #:                       TYPE NAME\n\n"
                              for disk in [*self.disks(), "/dev/disk20"])
        if rest[0] == "info":
            name = "DSC" if rest[1] in self.disks() else "DSC Backup SSD"
            return 0, f"   Device Identifier:         x\n   Device / Media Name:       {name}\n   Protocol:                  USB\n"
        assert rest[0] == "unmountDisk" and rest[1] in self.disks(), f"the loader touched another disk: {command}"
        if self.disk_busy:
            return 1, f"Unmount of {rest[1]} failed: at least one volume could not be unmounted\n"
        self.unmounted += [rest[1]] if rest[1] in self.mounted_disks() else []
        return 0, f"Unmount of all volumes on {rest[1]} was successful\n"
