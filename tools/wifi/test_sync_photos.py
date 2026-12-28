#!/usr/bin/env python3
"""Tests of sync_photos.py against the camera's own server code (dev/src/wifi_sync, compiled for this computer, 127.0.0.1 only) with
invented photos: copying, going on after breaks, wrong data, equal names, full disk, disks without links, camera gone, 3,000 files."""
import hashlib
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "dev/src/wifi_sync"))
import test_core_host as tc  # noqa: E402
import test_photos as tp  # noqa: E402

ok = tc.ok
MACS_OWN = "/usr/bin/python3"                                # the Python every Mac has (3.9)


class Tool:
    """The tool in its own process, with quick polling; everything it prints is kept"""

    def __init__(self, s, to, *more, spare=0, python=None, extra="pass"):
        code = (f"import sys; sys.path.insert(0, {str(HERE)!r}); import sync_photos as m; m.SPARE={spare}; m.POLL=0.1; {extra}; "
                f"sys.exit(m.main(sys.argv[1:]))")
        self.out = tempfile.NamedTemporaryFile("w+", delete=False)
        self.p = subprocess.Popen([python or sys.executable, "-B", "-c", code, "--to", str(to), "--camera", f"127.0.0.1:{s.port}", *more],
                                  preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler),   # also when started in the background
                                  stdin=subprocess.DEVNULL, stdout=self.out, stderr=subprocess.STDOUT, env={**os.environ, "TMPDIR": tempfile.gettempdir()})

    def text(self):
        return pathlib.Path(self.out.name).read_text()

    def until(self, words, secs=30, n=1):
        end = time.time() + secs
        while time.time() < end:
            if self.text().count(words) >= n:
                return ok(words, True)
            if self.p.poll() is not None and self.text().count(words) < n:
                break
            time.sleep(0.03)
        ok("the tool says: " + words, False, self.text()[-1500:])

    def end(self, code=0, secs=60):
        self.p.wait(secs)
        ok(f"it ends with {code}", self.p.returncode == code, f"{self.p.returncode} {self.text()[-1500:]}")
        return self

    def stop(self, sig=signal.SIGINT):
        self.p.send_signal(sig)
        self.p.wait(20)
        return self.text()


def files(d):
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(pathlib.Path(d).rglob("*")) if p.is_file() and ".a7iii-sync" not in p.parts and not p.name.startswith("._")}   # ._: made by macOS on exFAT


def card_print(card):
    h = hashlib.sha256()
    for p in sorted(pathlib.Path(card).rglob("*")):
        st = p.stat()
        h.update(f"{p} {st.st_mtime_ns} {st.st_size} {p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()}".encode())
    return h.hexdigest()


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="wssync"))
    try:
        run(tmp, tc.build(tmp))
    finally:
        subprocess.run(["hdiutil", "detach", "-quiet", tmp / "vol"], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"{tc.N} checks passed")


def run(tmp, exe):
    card = tmp / "card"
    j = {k: tp.jpeg(k, extra=600_000)[0] for k in (1, 2, 3, 4, 5)}
    a1, a2 = tp.arw(1, 9_000_000)[0], tp.arw(2, 7_000_000)[0]
    tp.put(card, "100MSDCF", "DSC00001.JPG", j[1], "2026-12-23 10:00:00")
    tp.put(card, "100MSDCF", "DSC00001.ARW", a1, "2026-12-23 10:00:02")
    tp.put(card, "100MSDCF", "DSC00002.JPG", j[2], "2026-12-24 09:30:00")
    s = tc.Server(exe, card)

    # ---- plain copying, by day, with the time of the photo; the Mac's own Python too
    before = card_print(card)
    to = tmp / "a"
    t = Tool(s, to, "--once", python=MACS_OWN if os.path.exists(MACS_OWN) else None).end()
    want = {"2026-12-23/DSC00001.JPG": j[1], "2026-12-23/DSC00001.ARW": a1, "2026-12-24/DSC00002.JPG": j[2]}
    ok("three photos in two folders", files(to) == want, str(list(files(to))))
    ok("the time of the photo", time.strftime("%Y-%m-%d %H:%M", time.localtime((to / "2026-12-24/DSC00002.JPG").stat().st_mtime)) == "2026-12-24 09:30")
    ok("newest first, JPEG before RAW", [x.split()[0] for x in t.text().splitlines() if "MB/s" in x] == ["2026-12-24/DSC00002.JPG", "2026-12-23/DSC00001.JPG", "2026-12-23/DSC00001.ARW"], t.text())
    ok("no leftovers", not list((to / ".a7iii-sync").glob("*.part")))
    s.until(lambda: s.cmd()["left"] == 0, "the camera says all sent")
    r = s.cmd()["sent"]
    Tool(s, to, "--once").end()
    ok("a second run copies nothing", s.cmd()["sent"] == r)
    os.remove(to / "2026-12-24/DSC00002.JPG")
    Tool(s, to, "--once").end()
    ok("a photo deleted on the Mac does not come back", set(files(to)) == set(want) - {"2026-12-24/DSC00002.JPG"})
    ok("the card is untouched", card_print(card) == before)
    for only, n in (("jpeg", 2), ("raw", 1)):
        Tool(s, tmp / only, "--once", "--only", only).end()
        ok("only " + only, len(files(tmp / only)) == n)
    Tool(s, tmp / "raw", "--once").end()
    ok("then the rest beside it", set(files(tmp / "raw")) == set(want))

    # ---- never over another file
    to = tmp / "b"
    (to / "2026-12-23").mkdir(parents=True)
    (to / "2026-12-23/DSC00001.JPG").write_bytes(b"mine")
    (to / "2026-12-24").mkdir()
    (to / "2026-12-24/DSC00002.JPG").write_bytes(j[2])
    Tool(s, to, "--once").end()
    got = files(to)
    ok("another file of that name stays, RAW and JPEG keep the same number", got == {
        "2026-12-23/DSC00001.JPG": b"mine", "2026-12-23/DSC00001 (2).JPG": j[1], "2026-12-23/DSC00001 (2).ARW": a1, "2026-12-24/DSC00002.JPG": j[2]}, str(list(got)))
    # the same number again on the same day, with other content
    tp.put(card, "100MSDCF", "DSC00001.JPG", j[3], "2026-12-23 18:00:00")
    tp.put(card, "100MSDCF", "DSC00001.ARW", a2, "2026-12-23 18:00:02")
    s.cmd("shot")
    s.until(lambda: s.cmd()["left"] == 2, "two new ones")
    Tool(s, tmp / "a", "--once").end()
    got = files(tmp / "a")
    ok("same name, other photo", got["2026-12-23/DSC00001 (2).JPG"] == j[3] and got["2026-12-23/DSC00001 (2).ARW"] == a2 and got["2026-12-23/DSC00001.JPG"] == j[1], str(list(got)))

    # ---- stays and takes the next photo
    to = tmp / "c"
    t = Tool(s, to)
    t.until("Waiting for the next one")
    tp.put(card, "100MSDCF", "DSC00003.JPG", j[4], "2026-12-24 15:00:00")
    s.cmd("shot")
    t.until("2026-12-24/DSC00003.JPG")
    t.until("Waiting for the next one", n=2)
    t2 = Tool(s, to, "--once")
    t2.p.wait(20)
    ok("two at once in one folder are refused", t2.p.returncode == 1 and "already running" in t2.text(), t2.text())

    # ---- "Send" is changed on the camera while the tool waits
    s.cmd("send 1")
    tp.put(card, "100MSDCF", "DSC00003.ARW", a1, "2026-12-24 15:00:02")
    s.cmd("shot")
    s.until(lambda: s.cmd()["total"] == 6, "the RAW is known but not offered")
    time.sleep(2)
    ok("JPEG only: the RAW stays", "DSC00003.ARW" not in t.text())
    s.cmd("send 0")
    t.until("2026-12-24/DSC00003.ARW")
    t.until("Waiting for the next one", n=3)

    # ---- the camera goes and comes back while the tool runs
    port = s.port
    s.close()
    t.until("Looking for")
    tp.put(card, "100MSDCF", "DSC00004.JPG", j[5], "2026-12-24 16:00:00")
    s = tc.Server(exe, card, port=port)
    t.until("2026-12-24/DSC00004.JPG")
    ok("Ctrl-C ends it calmly", "Stopped." in t.stop() and t.p.returncode == 0 and "Traceback" not in t.text(), t.text()[-600:])
    ok("after coming back only the new one was copied", s.cmd()["sent"] == 1, str(s.cmd()))
    ok("everything is there", len(files(to)) == 6, str(list(files(to))))

    # ---- breaks in the middle: cut connections, killed tool, camera restarted; the rest is fetched, not the whole
    to = tmp / "d"
    big = tp.arw(9, 40_000_000)[0]
    tp.put(card, "101MSDCF", "DSC00009.ARW", big, "2026-12-24 20:00:00")
    s.cmd("shot")
    s.until(lambda: s.cmd()["total"] >= 6, "the large one is listed")
    part = lambda: sum(f.stat().st_size for f in (to / ".a7iii-sync").glob("*.part"))  # noqa: E731

    def halfway(more):
        at = part()
        s.until(lambda: part() > at + more, "under way", 20)

    s.cmd("speed 12000")
    t = Tool(s, to)
    halfway(5_000_000)
    s.cmd("cut")
    t.until("connection to the camera is gone")
    halfway(4_000_000)
    ok("killed hard", t.stop(signal.SIGKILL) is not None)
    at = part()
    ok("a piece is kept", at > 9_000_000)
    s.close()
    s = tc.Server(exe, card, port=port)
    s.cmd("speed 12000")
    r0 = s.cmd()["reads"]
    t = Tool(s, to, "--once", "--only", "raw")
    halfway(3_000_000)
    s.cmd("speed 0")
    t.end()
    ok("whole and right after three breaks", files(to)["2026-12-24/DSC00009.ARW"] == big)
    ok("the camera's list counts it, though it came in pieces", s.items()[0]["1/101MSDCF/DSC00009.ARW"]["sent"] == 1)

    # ---- a damaged piece on this computer is noticed and fetched again
    to = tmp / "e"
    s.cmd("speed 12000")
    t = Tool(s, to, "--only", "raw")
    halfway(5_000_000)
    t.stop()
    f = next((to / ".a7iii-sync").glob("*.part"))
    with open(f, "r+b") as h:
        h.seek(1_000_000)
        h.write(b"damaged")
    s.cmd("speed 0")
    t = Tool(s, to, "--once", "--only", "raw").end()
    ok("noticed", "did not arrive correctly" in t.text(), t.text())
    ok("and right in the end", files(to)["2026-12-24/DSC00009.ARW"] == big)

    # ---- the camera records for a while: the tool waits, on the same connection
    to = tmp / "f"
    s.cmd("speed 8000")
    t = Tool(s, to, "--once", "--only", "raw", extra="m.Camera.__init__.__defaults__=(8765,None,None,1)")
    halfway(3_000_000)
    s.cmd("hold 1")
    time.sleep(0.5)
    at = part()
    time.sleep(7)
    ok("nothing comes while the camera is busy, nobody gives up", part() == at and t.p.poll() is None and "gone" not in t.text(), t.text()[-500:])
    s.cmd("hold 0")
    s.cmd("speed 0")
    t.end()
    ok("then it goes on", files(to)["2026-12-24/DSC00009.ARW"] == big and "gone" not in t.text())

    # ---- PIN
    s.close()
    s = tc.Server(exe, card, pin="2468", port=port)
    to = tmp / "g"
    t = Tool(s, to, "--once")
    t.p.wait(20)
    ok("without a PIN it says what is missing", t.p.returncode == 1 and "asks for its PIN" in t.text(), t.text())
    Tool(s, to, "--once", "--pin", "2468", "--only", "jpeg").end()
    ok("with the PIN it works", len(files(to)) == 4)
    ok("address and PIN are kept for this user only", (to / ".a7iii-sync/camera.json").stat().st_mode & 0o777 == 0o600)
    Tool(s, to, "--once").end()
    ok("the next time without asking", len(files(to)) == 7, str(list(files(to))))
    s.close()

    # ---- a full disk (a small disk image of its own), then room again; a disk that knows no links
    s = tc.Server(exe, card, port=port)
    for fs, name in (("HFS+", "apple"), ("ExFAT", "exfat")):
        img, vol = tmp / f"{name}.dmg", tmp / "vol"
        subprocess.run(["hdiutil", "create", "-quiet", "-size", "60m", "-fs", fs, "-volname", "wstest", img], check=True)
        vol.mkdir(exist_ok=True)
        subprocess.run(["hdiutil", "attach", "-quiet", "-nobrowse", "-mountpoint", vol, img], check=True)
        try:
            to = vol / "photos"
            ballast = vol / "ballast"
            ballast.write_bytes(bytes(30_000_000))
            t = Tool(s, to, "--once", spare=2_000_000)
            t.end(3)
            ok(f"{fs}: says that the disk is full", "Not enough room" in t.text(), t.text())
            t = Tool(s, to, spare=2_000_000)
            t.until("Going on by itself")
            time.sleep(0.5)
            ok(f"{fs}: says it once", t.text().count("Not enough room") == 1, t.text())
            if fs == "HFS+":                                  # without the reserve the disk really runs full
                t.stop()
                t = Tool(s, to, spare=-100_000_000)
                t.until("Not enough room")
                t.stop()
                ok("really full: no half photo under a real name", all(v in (big, a2, *j.values()) for v in files(to).values()))
                t = Tool(s, to, spare=2_000_000)
                t.until("Going on by itself")
            ballast.unlink()
            t.until("All photos are saved")
            t.stop()
            got = files(to)
            ok(f"{fs}: goes on when there is room", len(got) == 7 and got["2026-12-24/DSC00009.ARW"] == big, str(list(got)))
            ok(f"{fs}: no leftovers", not list((to / ".a7iii-sync").glob("*.part")))
        finally:
            subprocess.run(["hdiutil", "detach", "-quiet", vol], check=True)
            img.unlink()
    s.close()

    # ---- both cards with the same photo; a dishonest server
    card2 = tmp / "card2"
    shutil.copytree(card, card2, copy_function=shutil.copy2)
    s = tc.Server(exe, card, card2)
    to = tmp / "h"
    Tool(s, to, "--once").end()
    ok("the same photo on both cards comes once", len(files(to)) == 7, str(list(files(to))))
    s.close()
    sys.path.insert(0, str(HERE))
    import sync_photos as m
    for row, dirs in (([0, 0, "../../x", 0, 5, 5, 0], [[1, "100MSDCF"]]), ([0, 0, "DSC00001", 0, 5, 5, 0], [[1, "../.."]]), ([0, 0, "DSC00001", 7, 5, 5, 0], [[1, "100MSDCF"]])):
        try:
            m.Photo(row, dirs)
            ok("strange names are refused", False, str(row))
        except ValueError:
            ok("strange names are refused", True)

    # ---- finding the camera by asking (here only on 127.0.0.1)
    s = tc.Server(exe, card)
    ok("the finder's answer is understood", m.shout(["127.0.0.1"], s.port + 1, 0.5) == [("127.0.0.1", 8765)])
    ok("is it a camera?", m.answers("127.0.0.1", s.port) and not m.answers("127.0.0.1", 9))
    s.close()

    # ---- 3,000 photos, stopped in the middle
    many, small = tmp / "many", tp.jpeg(7, small=False, large=False)[0][:4000]
    for k in range(3000):
        d = many / "DCIM" / f"{100 + k // 999}MSDCF"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"DSC0{k + 1:04}.JPG").write_bytes(k.to_bytes(4, "big") + small)
    s = tc.Server(exe, many)
    to = tmp / "i"
    t = Tool(s, to)
    s.until(lambda: len(files(to)) > 700, "700 of 3,000", 60)
    t.stop()
    n = len(files(to))
    began = time.time()
    Tool(s, to, "--once").end(secs=100)
    got = files(to)
    ok("3,000 photos, each once", len(got) == 3000 and len({v[:4] for v in got.values()}) == 3000)
    s.until(lambda: s.cmd()["left"] == 0, "none left on the camera")
    print(f"3,000 photos: {n} before the stop, the rest in {time.time() - began:.0f} s")
    began = time.time()
    Tool(s, to, "--once").end()
    print(f"nothing new among 3,000: {time.time() - began:.1f} s")
    s.close()


if __name__ == "__main__":
    main()
