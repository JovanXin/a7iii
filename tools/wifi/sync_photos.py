"""Copies photos from the camera's Wi-Fi Sync mod to this computer. Only the Python standard library is needed (3.9 or newer).

A photo is first written to a hidden .part file, compared with the camera by size and CRC-32, and only then gets its name, in a way
that can never replace another file. What has been copied is noted in TARGET/.a7iii-sync/done.txt, so photos you delete or move on
this computer do not come back. The camera's card is only ever read."""
import argparse
import errno
import fcntl
import getpass
import http.client
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import time
import zlib

PORT, FIND_PORT = 8765, 8766
OWN_NETWORK, LOCAL_NAME = "192.168.122.1", "a7iii.local"
SPARE = 500_000_000                                     # leave this much of the disk free
CHUNK = 256 * 1024
KINDS = (".JPG", ".ARW")


class Gone(Exception):
    """The camera does not answer."""


class Busy(Exception):
    """It answers, but this photo cannot be had now."""


class Full(Exception):
    """No room on this computer: this much must be free."""

    def __init__(self, need):
        super().__init__(need)
        self.need = need


class Camera:
    def __init__(self, host, port=PORT, ask=None, remembered=None, timeout=12):
        self.host, self.port, self.key, self.ask, self.remembered, self.timeout = host, port, None, ask, remembered, timeout
        self.gen = None

    def open(self, method, path, body=None, headers=None, timeout=None):
        h = dict(headers or {})
        if self.key:
            h["X-Sync-Key"] = self.key
        c = http.client.HTTPConnection(self.host, self.port, timeout=timeout or self.timeout)
        try:
            c.request(method, path, body, h)
            return c, c.getresponse()
        except (OSError, http.client.HTTPException) as e:
            c.close()
            raise Gone(str(e)) from e

    def call(self, method, path, body=None, timeout=None):
        """-> (status, bytes); asks for the PIN when the camera wants one"""
        while True:
            c, r = self.open(method, path, body, timeout=timeout)
            try:
                data = r.read()
            except (OSError, http.client.HTTPException) as e:
                raise Gone(str(e)) from e
            finally:
                c.close()
            if r.status != 401:
                return r.status, data
            self.key = None
            self.login()

    def json(self, path, **k):
        status, data = self.call("GET", path, **k)
        if status != 200:
            raise Busy(f"{path.split('?')[0]}: {status}")
        try:
            return json.loads(data)
        except ValueError as e:
            raise Gone("not the camera's answer") from e

    def login(self):
        tries = [self.remembered] if self.remembered else []
        self.remembered = None
        while True:
            pin = tries.pop() if tries else self.ask()
            c, r = self.open("POST", "/api/login", "pin=" + pin)
            try:
                got = json.loads(r.read())
            except (OSError, ValueError, http.client.HTTPException) as e:
                raise Gone(str(e)) from e
            finally:
                c.close()
            if re.fullmatch(r"[0-9a-f]{32}", str(got.get("key", ""))):
                self.key, self.pin = got["key"], pin
                return
            wait = int(got.get("wait", 0))
            if wait:
                say(f"Too many wrong PINs. The camera takes the next one in {wait} seconds.")
                time.sleep(wait + 1)

    pin = None


class Download:
    """One GET that may pause: the camera sends nothing while it shoots or records. After every silence idle() is asked; it raises
    when there is nothing left to wait for."""

    def __init__(self, cam, path, headers, idle):
        self.idle, self.rest = idle, b""
        h = {"Host": f"{cam.host}:{cam.port}", "Connection": "close", **headers}
        if cam.key:
            h["X-Sync-Key"] = cam.key
        try:
            self.s = socket.create_connection((cam.host, cam.port), cam.timeout)
            self.s.sendall((f"GET {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in h.items()) + "\r\n").encode())
        except OSError as e:
            raise Gone(str(e)) from e
        head = b""
        while b"\r\n\r\n" not in head:
            b = self.read()
            if not b or len(head) > 65536:
                raise Gone("no proper answer")
            head += b
        head, _, self.rest = head.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        m = re.match(r"HTTP/1\.[01] (\d{3})", lines[0])
        if not m:
            raise Gone("no proper answer")
        self.status = int(m[1])
        self.headers = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in lines[1:])}

    def read(self):
        """The next piece, b"" at the end"""
        if self.rest:
            b, self.rest = self.rest, b""
            return b
        while True:
            try:
                return self.s.recv(CHUNK)
            except socket.timeout:
                self.idle()
            except OSError as e:
                raise Gone(str(e)) from e

    def close(self):
        self.s.close()


# ---------------------------------------------------------------------------------------------------------------- finding it
def answers(host, port=PORT, timeout=1.5):
    """Is the photo server at this address?"""
    c = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        c.request("GET", "/api/state")
        r = c.getresponse()
        d = json.loads(r.read(4000))
        return (r.status == 401 and d.get("pin") == 1) or (r.status == 200 and "gen" in d)
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False
    finally:
        c.close()


def shout(targets=("255.255.255.255",), port=FIND_PORT, secs=1.0):
    """Asks the network; -> [(address, port)]"""
    out = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for t in targets:
            try:
                s.sendto(b"A7SYNC?", (t, port))
            except OSError:
                pass
        end = time.monotonic() + secs
        while (left := end - time.monotonic()) > 0:
            s.settimeout(left)
            try:
                d, who = s.recvfrom(200)
            except OSError:
                break
            m = re.match(rb"A7SYNC (\d{1,5}) ", d)
            if m and (who[0], int(m[1])) not in out:
                out.append((who[0], int(m[1])))
    return out


def find(given=None, last=None):
    if given:
        host, _, port = given.partition(":")
        port = int(port or PORT)
        return (host, port) if answers(host, port, 4) else None
    for host, port in ([tuple(last)] if last else []) + shout() + [(OWN_NETWORK, PORT), (LOCAL_NAME, PORT)]:
        if answers(host, port):
            return host, port
    return None


# ---------------------------------------------------------------------------------------------------------------- this computer
LIVE = sys.stdout.isatty()
_line = ""


def say(text, live=False):
    """A plain line; live lines replace each other in a terminal and are left out elsewhere."""
    global _line
    if live and not LIVE:
        return
    if _line:
        print("\r" + " " * len(_line) + "\r", end="")
    _line = text if live else ""
    print(text, end="" if live else "\n", flush=True)


def size(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB" if n >= 1e7 else f"{n / 1e6:.1f} MB"


def crc_file(path, crc=0):
    with open(path, "rb") as f:
        while b := f.read(CHUNK):
            crc = zlib.crc32(b, crc)
    return crc


def free(path):
    return shutil.disk_usage(path).free


class Awake:
    """Keeps the Mac from falling asleep while photos are being copied (Apple's own caffeinate)."""
    p = None

    def set(self, on):
        if on and not self.p and shutil.which("caffeinate"):
            self.p = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        elif not on and self.p:
            self.p.terminate()
            self.p.wait()
            self.p = None


class Photo:
    def __init__(self, row, dirs):
        i, d, name, kind, n, when, sent = row
        self.card, self.folder = dirs[d]
        if not (re.fullmatch(r"[A-Z0-9_]{1,8}", name) and re.fullmatch(r"[A-Z0-9_]{1,8}", self.folder) and kind in (0, 1)):
            raise ValueError("strange name")                # nothing the other side says can lead out of the target folder
        self.stem, self.ext, self.size, self.when, self.sent = name, KINDS[kind], int(n), int(when), sent
        self.id = f"{int(i)}-{self.when:x}-{self.size:x}"
        self.name = name + self.ext
        self.key = f"{self.folder}/{self.name} {self.when:08x} {self.size}"
        self.tag = f'"{self.when:08x}-{self.size:08x}"'

    @property
    def time(self):
        w = self.when
        return (1980 + (w >> 25), w >> 21 & 15, w >> 16 & 31, w >> 11 & 31, w >> 5 & 63, (w & 31) * 2)

    @property
    def day(self):
        y, m, d = self.time[:3]
        return f"{y}-{m:02}-{d:02}"

    @property
    def minutes(self):
        return minutes(self.when)


def minutes(w):
    """A FAT time as a number of minutes (good enough to tell whether two are close)"""
    return (((w >> 25) * 12 + (w >> 21 & 15)) * 31 + (w >> 16 & 31)) * 1440 + (w >> 11 & 31) * 60 + (w >> 5 & 63)


class Store:
    """The target folder and what is known to be in it."""

    def __init__(self, root):
        self.root = pathlib.Path(root).expanduser().resolve()
        self.own = self.root / ".a7iii-sync"
        self.own.mkdir(parents=True, exist_ok=True)
        self.lock = open(self.own / "lock", "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("sync-photos is already running for this folder.") from None
        self.done, self.shots = {}, {}
        self.log = self.own / "done.txt"
        if self.log.exists():
            for line in self.log.read_text("utf-8", "replace").splitlines():
                f = line.split("\t")
                if len(f) == 3:                             # a half-written last line after a power cut is left out
                    self.note(*f)

    def note(self, key, path, crc):
        self.done[key] = path
        name, when, _ = key.split(" ")
        folder, _, file = name.partition("/")
        self.shots.setdefault((folder, file[:-4]), []).append((minutes(int(when, 16)), pathlib.PurePath(path).stem[len(file) - 4:]))

    def add(self, photo, path, crc):
        rel = str(path.relative_to(self.root))
        new = not self.log.exists() or not self.log.stat().st_size
        with open(self.log, "a", encoding="utf-8") as f:
            if not new:
                with open(self.log, "rb") as r:
                    r.seek(-1, 2)
                    if r.read(1) != b"\n":
                        f.write("\n")
            f.write(f"{photo.key}\t{rel}\t{crc:08x}\n")
            f.flush()
            os.fsync(f.fileno())
        self.note(photo.key, rel, f"{crc:08x}")

    def endings(self, photo):
        """Which endings to try: the one its RAW or JPEG partner has, then "", " (2)", " (3)" ..."""
        for minutes, end in self.shots.get((photo.folder, photo.stem), []):
            if abs(minutes - photo.minutes) <= 1:
                yield end
        yield ""
        n = 2
        while True:
            yield f" ({n})"
            n += 1

    def same(self, photo, crc):
        """This very photo, already lying in its folder?"""
        d = self.root / photo.day
        for f in sorted(d.glob(photo.stem + "*")) if d.is_dir() else []:
            if re.fullmatch(re.escape(photo.stem) + r"( \(\d+\))?" + re.escape(photo.ext), f.name, re.I) and f.is_file() and f.stat().st_size == photo.size:
                if crc_file(f) == crc():
                    return f
        return None

    def keep(self, photo, part, crc):
        """Gives the checked file its name; never replaces anything."""
        d = self.root / photo.day
        d.mkdir(exist_ok=True)
        t = time.mktime(tuple(photo.time) + (0, 0, -1)) if 1 <= photo.time[1] <= 12 and photo.time[2] else time.time()
        os.utime(part, (t, t))
        partner = {end for m, end in self.shots.get((photo.folder, photo.stem), []) if abs(m - photo.minutes) <= 1}
        for end in self.endings(photo):
            path = d / (photo.stem + end + photo.ext)
            if end not in partner and any(os.path.lexists(d / (photo.stem + end + e)) for e in KINDS):
                continue                                    # another photo has this number: JPEG and RAW stay together
            try:
                try:
                    os.link(part, path)                     # fails if the name is taken, even if that happened just now
                except FileExistsError:
                    continue
                except OSError as e:
                    if e.errno not in (errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EMLINK, errno.ENOSYS):
                        raise
                    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))      # disks without links (exFAT): reserve it
                    os.replace(part, path)
            except FileExistsError:
                continue
            if os.path.lexists(part):
                os.unlink(part)
            return path


# ---------------------------------------------------------------------------------------------------------------- copying
class Sync:
    def __init__(self, cam, store, only=None, once=False):
        self.cam, self.store, self.only, self.once = cam, store, only, once
        self.told, self.left, self.copied = set(), 0, 0

    def photos(self):
        """Everything on the camera that is wanted, newest first, a JPEG before its RAW"""
        out, at, total, gen = [], 0, 1, None
        while at < total:
            j = self.cam.json(f"/api/list?from={at}")
            if gen not in (None, j["gen"]):
                return self.photos()
            gen, total = j["gen"], j["total"]
            for row in j["items"]:
                try:
                    out.append(Photo(row, j["dirs"]))
                except (ValueError, TypeError, IndexError, KeyError):
                    pass
            if j["next"] <= at:
                break
            at = j["next"]
        out = [p for p in out if not self.only or p.ext == self.only]
        shot = {}                                           # a RAW is written a few seconds after its JPEG
        for p in out:
            shot[p.folder, p.stem] = max(p.when, shot.get((p.folder, p.stem), 0))
        out.sort(key=lambda p: (-shot[p.folder, p.stem], p.folder, p.stem, p.ext == ".ARW"))
        return out

    def tell(self, photos):
        """The camera counts these as saved."""
        new = [p.id for p in photos if not p.sent and p.id not in self.told]
        for i in range(0, len(new), 200):
            self.cam.call("POST", "/api/sent", "\n".join(new[i:i + 200]))
        self.told.update(new)

    def patience(self, p):
        """-> what to do after a silence: wait as long as the camera is busy, otherwise give up soon"""
        quiet = 0

        def idle():
            nonlocal quiet
            busy = self.cam.json("/api/state", timeout=8).get("busy")      # Gone, if nobody answers
            quiet = 0 if busy else quiet + 1
            if busy:
                say(f"{p.name}: the camera is busy, waiting", live=True)
            elif quiet > 2:
                raise Gone("no more data")
        return idle

    def camera_crc(self, p):
        d = Download(self.cam, f"/api/crc/{p.id}", {}, self.patience(p))
        try:
            text = b""
            while b := d.read():
                text += b
        finally:
            d.close()
        m = re.fullmatch(rb'\s*\{"crc":"([0-9a-f]{8})"\}\s*', text)
        if d.status != 200 or not m:
            raise Busy(f"no checksum, {d.status}")
        return int(m[1], 16)

    def fetch(self, p):
        """Copies one photo into its .part file, going on where the last try stopped. -> (file, crc)"""
        part = self.store.own / (re.sub(r"[^A-Za-z0-9.]", "_", p.key) + ".part")
        have = part.stat().st_size if part.exists() else 0
        if have > p.size:
            part.unlink()
            have = 0
        crc = crc_file(part) if have else 0
        if free(self.store.root) < p.size - have + SPARE:
            raise Full(p.size - have + SPARE)
        if have == p.size:
            return part, crc
        d = Download(self.cam, f"/api/file/{p.id}", {"Range": f"bytes={have}-", "If-Range": p.tag} if have else {}, self.patience(p))
        try:
            if d.status == 200:
                have = crc = 0
            elif d.status != 206 or d.headers.get("content-range") != f"bytes {have}-{p.size - 1}/{p.size}":
                raise Busy(f"the camera says {d.status}")
            began, start, shown = time.monotonic(), have, 0
            with open(part, "ab" if have else "wb") as f:
                while have < p.size:
                    b = d.read()
                    if not b:
                        raise Gone("the connection broke")
                    f.write(b)
                    crc = zlib.crc32(b, crc)
                    have += len(b)
                    now = time.monotonic()
                    if now - shown > 0.25:
                        shown = now
                        say(f"{p.name}  {have * 100 // p.size}% of {size(p.size)}  {(have - start) / 1e6 / max(now - began, 0.001):.1f} MB/s  {self.left} left", live=True)
                f.flush()
                os.fsync(f.fileno())
        except OSError as e:
            if e.errno in (errno.ENOSPC, errno.EDQUOT):
                raise Full(p.size - have + SPARE) from e
            raise
        finally:
            d.close()
        return part, crc

    def one(self, p):
        there = self.store.same(p, lambda: self.camera_crc(p))
        if there:
            self.store.add(p, there, crc_file(there))
            self.tell([p])
            return
        for go in range(3):
            began = time.monotonic()
            part, crc = self.fetch(p)
            if part.stat().st_size == p.size and crc == self.camera_crc(p):
                break
            part.unlink()
            say(f"{p.name}: did not arrive correctly, copying it again")
        else:
            raise Busy("three times not correct")
        path = self.store.keep(p, part, crc)
        self.store.add(p, path, crc)
        self.tell([p])
        self.left -= 1
        self.copied += 1
        say(f"{path.relative_to(self.store.root)}  {size(p.size)}  {p.size / 1e6 / max(time.monotonic() - began, 0.001):.1f} MB/s  {self.left} left")

    def round(self, awake):
        """Copies everything new; newer photos that appear meanwhile come first. -> number of photos that could not be had"""
        failed, seen = set(), None
        while True:
            s = self.cam.json("/api/state")
            if (s["gen"], s["ver"]) != seen:
                if s["gen"] != self.cam.gen:
                    self.cam.gen, self.told = s["gen"], set()
                seen = s["gen"], s["ver"]
                every = self.photos()
                self.tell([p for p in every if p.key in self.store.done])
            todo, keys = [], set()
            for p in every:                                 # both cards can hold the same photo: once is enough
                if p.key not in self.store.done and p.key not in failed and p.key not in keys:
                    keys.add(p.key)
                    todo.append(p)
            self.left = len(todo)
            if not todo:
                awake.set(False)
                return len(failed), s
            awake.set(True)
            try:
                self.one(todo[0])
            except Busy as e:
                failed.add(todo[0].key)
                say(f"{todo[0].name}: left out for now ({e})")

    def run(self):
        awake, told = Awake(), None
        try:
            while True:
                try:
                    failed, s = self.round(awake)
                except Full as e:
                    awake.set(False)
                    text = f"Not enough room on this disk: {size(e.need)} must be free, {size(free(self.store.root))} are."
                    say(text if self.once else text + " Going on by itself as soon as there is room.")
                    if self.once:
                        return 3
                    while free(self.store.root) < e.need:
                        time.sleep(POLL)
                        self.cam.json("/api/state")         # notice when the camera goes meanwhile
                    continue
                if s.get("ready"):
                    text = f"{failed} photos could not be copied." if failed else "All photos are saved."
                    if self.once:
                        say(text)
                        return 1 if failed else 0
                    if told != (self.copied, failed):       # say it once, not after every look
                        say(text + (" Trying again soon." if failed else " Waiting for the next one (Ctrl-C stops)."))
                        told = self.copied, failed
                end = time.monotonic() + (30 if failed else 1e9)
                while time.monotonic() < end:
                    time.sleep(POLL if s.get("ready") else 0.3)
                    n = self.cam.json("/api/state")
                    if (n["ver"], n["gen"], n.get("ready")) != (s["ver"], s["gen"], s.get("ready")):
                        break
        finally:
            awake.set(False)


POLL = 2.0


def main(argv=None):
    a = argparse.ArgumentParser(prog="sync-photos.sh", description="Copies new photos from the A7 III over Wi-Fi.")
    a.add_argument("--to", default="~/Pictures/A7III", help="folder for the photos (default: ~/Pictures/A7III)")
    a.add_argument("--only", choices=("jpeg", "raw"), help="copy only one kind of file")
    a.add_argument("--once", action="store_true", help="copy what is there, then end")
    a.add_argument("--camera", metavar="ADDRESS", help="the address on the camera's screen, if it is not found by itself")
    a.add_argument("--pin", help="the PIN on the camera's screen (it is asked for when needed)")
    o = a.parse_args(argv)
    if o.pin and not re.fullmatch(r"\d{4,8}", o.pin):
        a.error("the PIN has 4 to 8 digits")
    try:
        store = Store(o.to)
    except OSError as e:
        raise SystemExit(f"Cannot use the folder {o.to}: {e.strerror}") from None
    note = store.own / "camera.json"                        # last address and PIN, readable only by you
    try:
        last = json.loads(note.read_text())
    except (OSError, ValueError):
        last = {}

    def ask():
        if not sys.stdin.isatty():
            raise SystemExit("The camera asks for its PIN: start again with --pin and the number on its screen.")
        while True:
            say("", live=True)
            pin = input("PIN on the camera's screen: ").strip()
            if re.fullmatch(r"\d{4,8}", pin):
                return pin

    pin, searching, began = o.pin or last.get("pin"), False, time.monotonic()
    try:
        while True:
            at = find(o.camera, last.get("at"))
            if not at:
                if not searching:
                    say("Looking for the camera. Is Wi-Fi Sync on, and this Mac in the network its screen shows?")
                    searching = True
                if o.once and time.monotonic() - began > 30:
                    say("The camera was not found.")
                    return 2
                time.sleep(POLL)
                continue
            searching = False
            cam = Camera(*at, ask=ask, remembered=pin)
            say(f"Camera found at {at[0]}. Photos go to {store.root}")
            try:
                cam.json("/api/state")                      # asks for the PIN now, if one is needed
                last = {"at": list(at), "pin": cam.pin or pin}
                pin = last["pin"]
                fd = os.open(note, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with open(fd, "w") as f:
                    json.dump(last, f)
                return Sync(cam, store, {"jpeg": ".JPG", "raw": ".ARW"}.get(o.only), o.once).run()
            except (Gone, Busy) as e:
                pin, began = cam.pin or pin, time.monotonic()
                say("The connection to the camera is gone. Looking for it again." if isinstance(e, Gone) else "The camera is not ready. Trying again.")
                time.sleep(POLL)
    except KeyboardInterrupt:
        say("Stopped. Start again to go on where it stopped.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
