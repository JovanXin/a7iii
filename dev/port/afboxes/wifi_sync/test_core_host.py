#!/usr/bin/env python3
"""Tests of ws_core.c on a computer, over 127.0.0.1, with invented photos. Compiles the server with the checks for
undefined behaviour and array bounds, and puts forbidden pages around all its buffers (Apple's address checker hangs before
main() on macOS 27). The server stops at once ("CARD TOUCHED WHILE BUSY") if it reads the card while the camera is busy."""
import concurrent.futures
import http.client
import io
import json
import os
import pathlib
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib

import core_ram
import page_header
import test_photos as tp

HERE = pathlib.Path(__file__).resolve().parent
N = 0


def ok(what, cond, more=""):
    global N
    N += 1
    if not cond:
        raise SystemExit(f"FAILED: {what} {more}")


class Server:
    def __init__(self, exe, card1, card2="-", pin="-", port=None):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = port or s.getsockname()[1]
        self.p = subprocess.Popen([exe, str(self.port), str(card1), str(card2), pin], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True)
        ok("server starts", self.p.stdout.readline() == "ready\n")
        self.key = None

    def cmd(self, line="stat"):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        w = self.p.stdout.readline().split()
        if not w:
            raise SystemExit("server died: " + self.p.stderr.read()[-3000:])
        return {w[i]: int(w[i + 1]) for i in range(0, len(w), 2)}

    def req(self, path, method="GET", body=None, headers=None, key=True, timeout=30):
        h = dict(headers or {})
        if key and self.key:
            h["X-Sync-Key"] = self.key
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        c.request(method, path, body, h)
        r = c.getresponse()
        d = r.read()
        c.close()
        return r.status, d, r.headers

    def json(self, path, **k):
        s, d, _ = self.req(path, **k)
        return json.loads(d) if s == 200 else (s, d)

    def items(self):
        out, n = {}, 0
        while True:
            j = self.json(f"/api/list?from={n}")
            for i, d, name, kind, size, when, sent in j["items"]:
                out[f"{j['dirs'][d][0]}/{j['dirs'][d][1]}/{name}.{'JPG' if kind == 0 else 'ARW'}"] = dict(i=i, size=size, when=when, sent=sent, id=f"{i}-{when:x}-{size:x}")
            n = j["next"]
            if n >= j["total"]:
                return out, j

    def until(self, f, what, secs=10):
        t = time.time()
        while time.time() - t < secs:
            if f():
                return ok(what, True)
            time.sleep(0.05)
        ok(what, False, str(self.cmd()))

    def close(self):
        self.cmd  # noqa: B018
        try:
            self.p.stdin.write("quit\n")
            self.p.stdin.close()
        except BrokenPipeError:
            pass
        err = self.p.stderr.read()
        self.p.wait(10)
        ok("server ends without a complaint", self.p.returncode == 0 and not err, err[-3000:])


def build(out):
    page_header.main()
    exe = str(pathlib.Path(out) / "test_host")
    subprocess.run(["nice", "-n", "10", "clang", "-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-deprecated-declarations",
                    "-fsanitize=undefined,bounds", "-fsanitize-trap=all", HERE / "ws_core.c", HERE / "af_boxes.c", HERE / "test_host.c", HERE / "build/ws_page.c", "-o", exe], check=True)
    return exe


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="wstest"))
    try:
        run(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"{N} checks passed")


def run(tmp):
    exe = build(tmp)
    card = tmp / "card"
    (card / "DCIM").mkdir(parents=True)
    j1, j1t, j1v = tp.jpeg(1, extra=3_000_000)
    a1, a1t, a1v = tp.arw(1, 5_000_000)
    j2, j2t, _ = tp.jpeg(2, large=False)
    j3, _, _ = tp.jpeg(3, small=False, large=False)
    tp.put(card, "100MSDCF", "DSC00001.JPG", j1, "2026-12-23 10:00:00")
    tp.put(card, "100MSDCF", "DSC00001.ARW", a1, "2026-12-23 10:00:00")
    tp.put(card, "100MSDCF", "DSC00002.JPG", j2, "2026-12-24 09:00:00")
    tp.put(card, "101MSDCF", "_DSC0003.JPG", j3, "2026-12-24 11:00:02")
    for junk in ("DSC0001.JPG", "DSC00001.MP4", "readme.txt", "DSC0000A.JPG", "DSC00009.JPGX"):
        tp.put(card, "100MSDCF", junk, b"x" * 100, "2026-12-24 11:00:00")
    tp.put(card, "100MSDCF", "DSC00010.JPG", b"", "2026-12-24 11:00:00")
    tp.put(card, "MISC", "DSC00011.JPG", b"xx", "2026-12-24 11:00:00")
    s = Server(exe, card)

    # ---- the list
    s.until(lambda: s.cmd()["scanned"] >= 1, "the first look at the card ends")
    it, j = s.items()
    ok("exactly the photos are listed", sorted(it) == ["1/100MSDCF/DSC00001.ARW", "1/100MSDCF/DSC00001.JPG", "1/100MSDCF/DSC00002.JPG", "1/101MSDCF/_DSC0003.JPG"], str(it))
    ok("sizes", it["1/100MSDCF/DSC00001.JPG"]["size"] == len(j1) and it["1/100MSDCF/DSC00001.ARW"]["size"] == len(a1))
    ok("4 left", j["left"] == 4 and j["total"] == 4)
    J1, A1, J2, J3 = (it[k]["id"] for k in ("1/100MSDCF/DSC00001.JPG", "1/100MSDCF/DSC00001.ARW", "1/100MSDCF/DSC00002.JPG", "1/101MSDCF/_DSC0003.JPG"))

    # ---- the page
    st, d, h = s.req("/")
    ok("the page comes, packed", st == 200 and h["Content-Encoding"] == "gzip" and zlib.decompress(d, 31) == (HERE / "ws_page.html").read_bytes())
    ok("no outside files in the page", b"http://" not in zlib.decompress(d, 31) and b"https://" not in zlib.decompress(d, 31))

    # ---- the camera's own focus frames (af_boxes.c), with invented memory of the camera core
    ok("no focus frames known: the old answer", s.req("/api/cam/state")[1] == b'{"relay":1}')
    ram, want = core_ram.portrait()
    f = tmp / "core.bin"
    def core():
        f.write_bytes(ram.both())
        s.cmd(f"boxes {f}")
        return s.json("/api/cam/state?after=0")
    ok("a face, its eye in focus, another face", core() == want, str(core()))
    time.sleep(.9)
    got = s.json("/api/cam/state")
    ok("no new picture for a while: no frames", got["boxes"] == [] and got["af"] == "", str(got))
    ram.tick(8)
    ok("new pictures: they are back", core() == want)
    ram.focus(still=3)
    ram.tick(9)
    got = core()
    ok("searching: the last green frame does not count", got["af"] == "search" and [b[5] for b in got["boxes"]] == [0, 0, 2, 2], str(got))
    s.cmd("boxes -")
    ok("not readable any more", s.json("/api/cam/state") == {"relay": 1})

    # ---- previews
    for who, want in ((f"thumb/{J1}", j1t), (f"view/{J1}", j1v), (f"thumb/{A1}", a1t), (f"view/{A1}", a1v), (f"thumb/{J2}", j2t), (f"view/{J2}", j2), (f"view/{J3}", j3), (f"thumb/{J3}", None)):
        st, d, h = s.req("/api/" + who)
        ok(who, (st == 404) if want is None else (st == 200 and d == want), f"{st} {len(d)}")
    st, d, h = s.req(f"/api/thumb/{J1}")
    ok("an unchanged preview is not sent again", s.req(f"/api/thumb/{J1}", headers={"If-None-Match": h["ETag"]})[0] == 304)
    ok("previews do not count as saved", s.cmd()["left"] == 4)
    real = [p for p in (HERE / "../../../t/pc/card_g3/DSC00001.JPG", HERE / "../../../t/soak/card/files2/DSC00001.ARW") if p.exists()]
    for k, p in enumerate(real):                                   # files that Sony's firmware wrote in the virtual camera
        shutil.copy(p, card / "DCIM/101MSDCF" / f"DSC0100{k}{p.suffix}")
    s.cmd("shot")
    s.until(lambda: s.cmd()["total"] == 4 + len(real), "new files appear after a shot")
    if real:
        it, _ = s.items()
        for k, p in enumerate(real):
            d = p.read_bytes()
            i = it[f"1/101MSDCF/DSC0100{k}{p.suffix}"]["id"]
            for what, at, n in (("thumb", *((0x2 + 10 + 39012, 3718) if k == 0 else (43192, 3718))), ("view", *((0x186fa + 8 + 622846, 76353) if k == 0 else (131234, 76191)))):
                ok(f"{what} of a file of the camera {p.suffix}", s.req(f"/api/{what}/{i}")[1] == d[at:at + n])
            os.remove(card / "DCIM/101MSDCF" / f"DSC0100{k}{p.suffix}")
        s.cmd("shot")
        s.until(lambda: s.req("/api/flags")[1].count(b"x") == len(real), "deleted files are taken off the list")

    # ---- whole files, parts, checksums
    st, d, h = s.req(f"/api/file/{A1}")
    ok("a whole file", st == 200 and d == a1 and h["Content-Length"] == str(len(a1)) and 'attachment; filename="DSC00001.ARW"' in h["Content-Disposition"] and h["Content-Type"] == "image/x-sony-arw")
    s.until(lambda: s.cmd()["sent"] == 1, "it counts as saved")
    ok("3 left", s.cmd()["left"] == 3)
    ok("its checksum is known from sending", s.json(f"/api/crc/{A1}") == {"crc": f"{zlib.crc32(a1):08x}"})
    n = s.cmd()["reads"]
    s.json(f"/api/crc/{A1}")
    ok("without reading it again", s.cmd()["reads"] == n)
    ok("checksum of a file that was never sent", s.json(f"/api/crc/{J1}") == {"crc": f"{zlib.crc32(j1):08x}"})
    tag = h["ETag"]
    L = len(a1)
    for rng, a, b in (("bytes=1000-", 1000, L), ("bytes=0-0", 0, 1), ("bytes=5-104", 5, 105), (f"bytes={L-1}-", L - 1, L), ("bytes=-500", L - 500, L), (f"bytes=10-{L*2}", 10, L)):
        st, d, h = s.req(f"/api/file/{A1}", headers={"Range": rng, "If-Range": tag})
        ok("part " + rng, st == 206 and d == a1[a:b] and h["Content-Range"] == f"bytes {a}-{b-1}/{L}", f"{st} {len(d)} {h['Content-Range']}")
    ok("a part behind the end", s.req(f"/api/file/{A1}", headers={"Range": f"bytes={L}-"})[0] == 416)
    for bad in ("bytes=9-5", "bytes=a-b", "bytes=1-2,4-5", "chickens=1-2", "bytes=-", "bytes=99999999999-"):
        st, d, _ = s.req(f"/api/file/{A1}", headers={"Range": bad})
        ok("senseless part " + bad, st == 200 and d == a1, str(st))
    ok("a part of another version gives the whole file", s.req(f"/api/file/{A1}", headers={"Range": "bytes=5-", "If-Range": '"0-0"'})[0] == 200)
    st, d, h = s.req(f"/api/file/{A1}", method="HEAD")
    ok("HEAD", st == 200 and not d and h["Content-Length"] == str(L))
    st, d, h = s.req(f"/api/file/{J2}?show=1")
    ok("shown in the browser", h["Content-Disposition"].startswith("inline") and d == j2)
    s.until(lambda: s.cmd()["left"] == 2, "2 left")
    ok("part and HEAD do not count as saved", s.cmd()["sent"] >= 2 and s.items()[0]["1/100MSDCF/DSC00001.JPG"]["sent"] == 0)

    # ---- a download that breaks off does not count
    s.cmd("speed 3000")
    with socket.create_connection(("127.0.0.1", s.port), 10) as c:
        c.sendall(f"GET /api/file/{J1} HTTP/1.1\r\n\r\n".encode())
        n = 0
        while n < 200_000:
            n += len(c.recv(65536))
    time.sleep(0.4)
    s.cmd("speed 0")
    s.until(lambda: s.cmd()["sending"] == 0, "the server lets go")
    ok("a broken download does not count as saved", s.items()[0]["1/100MSDCF/DSC00001.JPG"]["sent"] == 0)

    # ---- links to photos that are not there
    i, w, z = J1.split("-")
    for bad in (f"{i}-{w}-{int(z,16)+1:x}", f"{i}-0-{z}", f"99-{w}-{z}", "x", "", f"{i}-{w}", f"4294967295-{w}-{z}", f"99999999999-{w}-{z}"):
        ok("wrong link " + bad, s.req(f"/api/file/{bad}")[0] == 404)
    ok("no way out of the folders", s.req("/api/file/../../etc/passwd")[0] == 404 and s.req("/etc/passwd")[0] == 404)

    # ---- ZIP
    gen = s.json("/api/state")["gen"]
    st, d, h = s.req(f"/api/zip?gen={gen}&ids=0-3")
    ok("ZIP has the length it said", st == 200 and int(h["Content-Length"]) == len(d) and h["Content-Type"] == "application/zip" and "A7III_2026-12-24.zip" in h["Content-Disposition"], str(st))
    z = zipfile.ZipFile(io.BytesIO(d))
    ok("ZIP is whole", z.testzip() is None and sorted(z.namelist()) == ["100MSDCF/DSC00001.ARW", "100MSDCF/DSC00001.JPG", "100MSDCF/DSC00002.JPG", "101MSDCF/_DSC0003.JPG"])
    ok("ZIP has the right photos", z.read("100MSDCF/DSC00001.ARW") == a1 and z.read("100MSDCF/DSC00001.JPG") == j1 and z.read("101MSDCF/_DSC0003.JPG") == j3)
    ok("ZIP has the time of the photo", z.getinfo("100MSDCF/DSC00001.ARW").date_time == (2026, 12, 23, 10, 0, 0))
    (tmp / "x.zip").write_bytes(d)
    ok("macOS unpacks it", subprocess.run(["ditto", "-xk", tmp / "x.zip", tmp / "x"]).returncode == 0 and (tmp / "x/100MSDCF/DSC00001.JPG").read_bytes() == j1)
    ok("unzip finds no fault", subprocess.run(["unzip", "-tq", tmp / "x.zip"], capture_output=True).returncode == 0)
    s.until(lambda: s.cmd()["left"] == 0, "everything counts as saved after the ZIP")
    ok("a list from yesterday", s.req("/api/zip?gen=00000000&ids=0-3")[0] == 409)
    for bad in ("", "&ids=", "&ids=9-12", "&ids=3-1", "&ids=x"):
        ok("ZIP of nothing" + bad, s.req(f"/api/zip?gen={gen}{bad}")[0] == 404)

    # ---- the same name with another photo; new folder; deleting
    j4, _, _ = tp.jpeg(4)
    tp.put(card, "101MSDCF", "_DSC0003.JPG", j4, "2026-12-24 12:00:00")
    s.cmd("shot")
    s.until(lambda: s.cmd()["left"] == 1, "another photo under the same name is a new one")
    ok("the old link is dead", s.req(f"/api/file/{J3}")[0] == 404)
    ok("the new one works", s.req(f"/api/file/{s.items()[0]['1/101MSDCF/_DSC0003.JPG']['id']}")[1] == j4)
    tp.put(card, "102MSDCF", "DSC00004.JPG", j3, "2026-12-24 12:30:00")
    s.cmd("shot")
    s.until(lambda: "1/102MSDCF/DSC00004.JPG" in s.items()[0], "a new folder")
    for w, want in ((2, {"1/102MSDCF/DSC00004.JPG", "1/101MSDCF/_DSC0003.JPG"}), (1, {"1/102MSDCF/DSC00004.JPG", "1/101MSDCF/_DSC0003.JPG", "1/100MSDCF/DSC00002.JPG"}), (0, None)):
        s.cmd(f"which {w}")
        got = set(s.items()[0])
        ok(f"which photos: {w}", got == want if want else len(got) == 5, str(got))
    for v, n in ((1, 4), (2, 1), (0, 5)):
        s.cmd(f"send {v}")
        ok(f"kind of file: {v}", len(s.items()[0]) == n)
    os.remove(card / "DCIM/102MSDCF/DSC00004.JPG")
    s.cmd("shot")
    s.until(lambda: len(s.items()[0]) == 4, "a deleted photo leaves the list")

    # ---- the camera is busy: nothing touches the card, afterwards it goes on
    s.cmd("speed 2000")
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        f = ex.submit(s.req, f"/api/file/{A1}")
        time.sleep(0.4)
        s.cmd("hold 1")
        g = [ex.submit(s.req, f"/api/thumb/{J1}"), ex.submit(s.req, f"/api/view/{A1}"), ex.submit(s.req, f"/api/crc/{J2}")]
        time.sleep(0.3)
        r0 = s.cmd()["reads"]
        ok("state while busy", s.json("/api/state")["busy"] == 1)
        time.sleep(1.0)
        ok("nothing is read while busy", s.cmd()["reads"] == r0 and not f.done() and not any(x.done() for x in g))
        s.cmd("hold 0")
        time.sleep(1.0)
        ok("nor right after it", s.cmd()["reads"] == r0)
        s.cmd("speed 0")
        ok("then the photo arrives whole", f.result(20)[1] == a1)
        ok("and the others", g[0].result(20)[1] == j1t and g[1].result(20)[1] == a1v and json.loads(g[2].result(20)[1])["crc"] == f"{zlib.crc32(j2):08x}")

        # ---- many at once
        rs = [ex.submit(s.req, f"/api/thumb/{J1}") for _ in range(60)] + [ex.submit(s.req, f"/api/file/{J1}") for _ in range(6)]
        ok("66 requests at once", all(r.result(60)[1] in (j1t, j1) for r in rs))

    # ---- saying what is saved
    s.cmd("card 1 -")
    s.until(lambda: s.cmd()["cards"] == 0 and s.items()[0] == {}, "card out")
    s.cmd(f"card 1 {card}")
    s.until(lambda: len(s.items()[0]) == 4, "card in")
    ok("what was saved is still known", s.cmd()["left"] == 0, str(s.cmd()))
    card2 = tmp / "card2"
    tp.put(card2, "100MSDCF", "DSC00001.JPG", j2, "2026-12-20 08:00:00")
    s.cmd(f"card 2 {card2}")
    s.until(lambda: "2/100MSDCF/DSC00001.JPG" in s.items()[0], "the second card")
    s.cmd("which 2")
    ok("photos of a card that was put in are not new ones", "2/100MSDCF/DSC00001.JPG" not in s.items()[0])
    s.cmd("which 0")
    two = s.items()[0]
    ok("each card has its own photo", s.req("/api/file/" + two["2/100MSDCF/DSC00001.JPG"]["id"])[1] == j2 and s.req("/api/file/" + two["1/100MSDCF/DSC00001.JPG"]["id"])[1] == j1)
    ok("a changed setting makes the old list number useless", s.req(f"/api/zip?gen={gen}&ids=0")[0] == 409)
    gen = s.json("/api/state")["gen"]
    st, d, _ = s.req(f"/api/zip?gen={gen}&ids={two['1/100MSDCF/DSC00001.JPG']['i']},{two['2/100MSDCF/DSC00001.JPG']['i']}")
    ok("both in one ZIP", sorted(zipfile.ZipFile(io.BytesIO(d)).namelist()) == ["100MSDCF/DSC00001.JPG", "slot2-100MSDCF/DSC00001.JPG"])
    tp.put(card2, "100MSDCF", "DSC00002.JPG", j3, "2026-12-24 13:00:00")
    s.cmd("shot")
    s.until(lambda: s.cmd()["left"] == 1, "a shot on the second card")
    i = s.items()[0]["2/100MSDCF/DSC00002.JPG"]["id"]
    ok("saved is noted", s.json("/api/sent", method="POST", body=f"{i}\n1-2-3\nrubbish\n") == {"noted": 1} and s.cmd()["left"] == 0)
    s.close()

    s = Server(exe, "-")
    s.until(lambda: s.json("/api/state")["ready"] == 1 and s.json("/api/state")["cards"] == 0, "started without a card")
    s.cmd(f"card 1 {card}")
    s.until(lambda: s.cmd()["total"] == 4, "and one is put in")
    s.close()

    # ---- a slow connection: the last bytes are on their way for 40 s, longer than the server waits for somebody who has gone
    slow_card = tmp / "slow"
    tp.put(slow_card, "100MSDCF", "DSC00001.ARW", tp.arw(5, 2_000_000)[0], "2026-12-24 10:00:00")
    for gone in (False, True):
        s = Server(exe, slow_card)
        s.until(lambda: s.cmd()["total"] == 1, "listed")
        i = s.json("/api/list?from=0")["items"][0]
        s.cmd("clock 30")                                          # 40 s pass in 1.3 s
        k = socket.create_connection(("127.0.0.1", s.port))
        if not gone:
            s.cmd("drain 50")
        k.sendall(f"GET /api/file/{i[0]}-{i[5]:x}-{i[4]:x} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
        n = 0
        while not gone:
            b = k.recv(65536)
            n += len(b)
            if not b:
                break
        time.sleep(0.8 if not gone else 3)
        if gone:
            ok("nobody takes it: not counted, and the place is free again", s.cmd()["left"] == 1 and s.cmd()["sending"] == 0, str(s.cmd()))
        else:
            ok("slow: everything is there, not all confirmed yet", n > 2_000_000 and s.cmd()["left"] == 1, f"{n} {s.cmd()}")
            s.until(lambda: s.cmd()["left"] == 0, "and then the photo counts as sent")
        k.close()
        s.close()

    # ---- PIN
    s = Server(exe, card, pin="4711")
    s.until(lambda: s.cmd()["scanned"] >= 1, "look at the card")
    for p in ("/api/state", "/api/list", "/api/flags", f"/api/file/{J1}", f"/api/thumb/{J1}", f"/api/view/{J1}", f"/api/crc/{J1}", "/api/zip?ids=0", "/api/nothing"):
        ok("no PIN, no " + p, s.req(p)[0] == 401)
    ok("no PIN, no note", s.req("/api/sent", method="POST", body="all")[0] == 401)
    ok("the page itself comes", s.req("/")[0] == 200)
    ok("a wrong key", s.req("/api/state", headers={"X-Sync-Key": "0" * 32})[0] == 401 and s.req("/api/state", headers={"Cookie": "a7sync="})[0] == 401)
    st, d, h = s.req("/api/login", method="POST", body="pin=4711")
    key = json.loads(d)["key"]
    ok("the right PIN", st == 200 and len(key) == 32 and "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"])
    ok("the key opens", s.req("/api/state", headers={"X-Sync-Key": key})[0] == 200)
    ok("the cookie opens", s.req("/api/state", headers={"Cookie": f"theme=x; a7sync={key}"})[0] == 200)
    ok("almost the key does not", s.req("/api/state", headers={"X-Sync-Key": key[:-1] + ("0" if key[-1] != "0" else "1")})[0] == 401)
    for k, bad in enumerate(("0000", "471", "47111", "", "x")):
        st, d, _ = s.req("/api/login", method="POST", body="pin=" + bad)
        ok("wrong PIN " + bad, st == 403 and json.loads(d)["wait"] == (30 if k == 4 else 0), d.decode())
    st, d, _ = s.req("/api/login", method="POST", body="pin=4711")
    ok("after five wrong ones even the right one waits", st == 403 and 25 <= json.loads(d)["wait"] <= 30)
    ok("who is in stays in", s.req("/api/state", headers={"X-Sync-Key": key})[0] == 200)

    # ---- finder and .local name
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
        u.settimeout(3)
        u.sendto(b"A7SYNC?", ("127.0.0.1", s.port + 1))
        ok("finder", u.recv(100).startswith(b"A7SYNC 8765 "))
        u.sendto(b"hello", ("127.0.0.1", s.port + 1))
        u.settimeout(0.4)
        try:
            u.recv(100)
            ok("finder is quiet otherwise", False)
        except socket.timeout:
            pass

    # ---- rubbish: nothing may crash or hang
    r = random.Random(5)
    heads = [b"GET ", b"POST ", b"HEAD ", b"", b"PUT "]
    paths = [b"/", b"/api/list?from=", b"/api/file/", b"/api/thumb/0-", b"/api/zip?gen=&ids=", b"/api/login", b"/api/sent", b"/api/crc/", J1.encode()]
    for k in range(400):
        m = r.choice(heads) + b"".join(r.choice(paths + [r.randbytes(r.randrange(20)), b"-", b"0", b"4294967296", b"%00", b"?", b"&"]) for _ in range(r.randrange(1, 6)))
        m += r.choice([b" HTTP/1.1\r\n", b"\r\n", b""]) + b"".join(r.choice([b"Range: bytes=", b"X-Sync-Key: " + key.encode() + b"\r\n", b"Content-Length: 5\r\n", b"Content-Length: 99999999999\r\n", b"Cookie:\r\n", r.randbytes(9), b"\r\n"]) for _ in range(r.randrange(5))) + r.choice([b"\r\n\r\n", b"", b"\r\n\r\npin=1"])
        with socket.create_connection(("127.0.0.1", s.port), 5) as c:
            c.settimeout(5)
            c.sendall(m)
            c.shutdown(socket.SHUT_WR)
            try:
                while c.recv(65536):
                    pass
            except OSError:
                pass
    with socket.create_connection(("127.0.0.1", s.port), 5) as c:
        c.sendall(b"GET /" + b"a" * 9000 + b" HTTP/1.1\r\n\r\n")
        ok("a request without end", b"431" in c.recv(100))
    s.key = key
    ok("still there", s.json("/api/state")["total"] == 4)
    s.close()

    # ---- broken photos: the previews may fail, the server may not
    bad = tmp / "bad"
    for k in range(60):
        src = bytearray(j1 if k % 2 else a1)[:300_000]
        for _ in range(r.randrange(1, 40)):
            src[r.randrange(0, 400 if r.random() < .8 else len(src))] = r.randrange(256)
        if k % 7 == 0:
            src = src[:r.randrange(1, 3000)]
        tp.put(bad, "100MSDCF", f"DSC0{k:04}.{'JPG' if k % 2 else 'ARW'}", bytes(src), "2026-12-24 10:00:00")
    s = Server(exe, bad)
    s.until(lambda: s.cmd()["total"] == 60, "60 broken photos")
    for f in s.items()[0].values():
        for what in ("thumb", "view"):
            st, d, h = s.req(f"/api/{what}/{f['id']}")
            ok("broken photo", st in (200, 404) and (st == 404 or len(d) == int(h["Content-Length"])))
    s.close()

    # ---- 3,000 photos, then more than fit
    many = tmp / "many"
    small = j3[:3000]
    for k in range(3000):
        tp.put(many, f"{100 + k // 1000}MSDCF", f"DSC0{k + 1:04}.JPG", small, "2026-12-24 10:00:00") if k % 500 == 0 else (many / "DCIM" / f"{100 + k // 1000}MSDCF" / f"DSC0{k + 1:04}.JPG").write_bytes(small)
    s = Server(exe, many)
    t = time.time()
    s.until(lambda: s.cmd()["scanned"] >= 1, "3,000 photos")
    first = time.time() - t
    ok("all are listed", len(s.items()[0]) == 3000)
    ok("a ZIP of 3,000", zipfile.ZipFile(io.BytesIO(s.req(f"/api/zip?gen={s.json('/api/state')['gen']}&ids=0-2999")[1])).testzip() is None)
    print(f"3,000 photos: first look {first:.2f} s on this computer")
    for k in range(3000, 12100):
        d = many / "DCIM" / f"{100 + k // 1000}MSDCF"
        d.mkdir(exist_ok=True)
        os.link(many / "DCIM/100MSDCF/DSC00001.JPG", d / f"DSC0{k % 9999 + 1:04}.JPG")
    s.cmd("card 1 -")
    s.until(lambda: s.cmd()["cards"] == 0, "card out")
    s.cmd(f"card 1 {many}")
    s.until(lambda: s.cmd()["full"] == 1, "more photos than fit are noticed", 40)
    ok("12,000 are listed", s.cmd()["total"] == 12000)
    s.close()


if __name__ == "__main__":
    sys.exit(main())
