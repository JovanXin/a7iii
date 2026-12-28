#!/usr/bin/env python3
"""Tests for A7 Monitor without a camera. Run ./build.sh first, then: python3 test_app.py [group ...]"""
import glob
import http.client, json, os, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "build/A7 Monitor.app/Contents/MacOS/A7 Monitor")
TMP = tempfile.mkdtemp(prefix="a7test-")
failed, passed = [], 0

def check(cond, what):
    global passed
    if cond: passed += 1
    else:
        failed.append(what); print("  FAIL:", what, flush=True)

def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 9)); return s.getsockname()[0]
    except OSError: return None
    finally: s.close()

class App:
    def __init__(self, *args, env=None):
        e = {**os.environ, "A7_PHOTO_DIR": os.path.join(TMP, "photos"), **(env or {})}
        self.p = subprocess.Popen([BIN, "--headless"] + list(args), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=e)
        self.out, self.err = [], []
        for stream, store in ((self.p.stdout, self.out), (self.p.stderr, self.err)):
            threading.Thread(target=lambda s=stream, t=store: t.extend(iter(s.readline, "")), daemon=True).start()
        line = self.line("PORT ")
        self.port, self.pin = int(line.split()[1]), line.split()[3]
    def line(self, start, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            for l in list(self.out):
                if l.startswith(start): return l.strip()
            time.sleep(0.02)
        raise RuntimeError("no %r line; %s" % (start, self.err[-5:]))
    def tell(self, s): self.p.stdin.write(s + "\n"); self.p.stdin.flush()
    def req(self, method, path, body=None, headers=None, host="127.0.0.1", conn=None, timeout=10):
        c = conn or http.client.HTTPConnection(host, self.port, timeout=timeout)
        c.request(method, path, body, headers or {})
        r = c.getresponse(); d = r.read()
        if not conn: c.close()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, d
    def state(self, after=0):
        return json.loads(self.req("GET", "/api/cam/state?after=%d" % after)[2])
    def do(self, **f):
        return json.loads(self.req("POST", "/api/cam/do", urllib.parse.urlencode(f),
                                   {"Content-Type": "application/x-www-form-urlencoded"}, timeout=12)[2])
    def wait(self, pred, what, timeout=8):
        s, v, end = None, 0, time.time() + timeout
        while time.time() < end:
            s = self.state(v); v = s["v"]
            try:
                if pred(s): check(True, what); return s
            except (KeyError, IndexError): pass
        check(False, "%s (last state %s)" % (what, json.dumps(s)[:400])); return s
    def live(self, after=0):
        return self.req("GET", "/api/cam/live?after=%d" % after)
    def picture(self, what, after=0, timeout=8):
        end = time.time() + timeout
        while time.time() < end:
            st, h, d = self.live(after)
            if st == 200:
                check(d[:2] == b"\xff\xd8" and d[-2:] == b"\xff\xd9" and int(h["x-frame"]) > after and "x-time" in h
                      and int(h["content-length"]) == len(d) and h["content-type"] == "image/jpeg", what)
                return int(h["x-frame"])
        check(False, what + " (no picture)"); return after
    def close(self):
        try: self.p.stdin.close(); self.p.wait(5)
        except Exception: self.p.kill()

def v(s, n): return s["set"][n]["v"]

# ------------------------------------------------------------------ server and demo
def t_server():
    a = App("--port", "0")
    try:
        for p in ("/", "/monitor"):
            st, h, d = a.req("GET", p)
            check(st == 200 and h["content-type"].startswith("text/html") and len(d) > 100 and h.get("x-frame-options") == "DENY", "page " + p)
        check(a.req("GET", "/nope")[0] == 404 and a.req("GET", "/api/nope")[0] == 404, "404")
        s = a.state()
        keys = "v camera link size area mode movie rec rec_s busy battery min shots format profile log lens mm set can".split()
        check(all(k in s for k in keys) and s["link"] == "demo" and s["size"] == [1024, 680], "state fields")
        n = a.picture("first picture")
        n2 = a.picture("next picture is newer", n)
        time.sleep(0.6)
        n3 = a.picture("newest wins", n2)
        check(n3 - n2 > 5, "pictures nobody asked for are skipped, not queued (%d)" % (n3 - n2))
        got = []
        ts = [threading.Thread(target=lambda: got.append(a.live(n3)[0])) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        check(got == [200, 200], "two picture requests at once")
        # long poll
        t = time.time(); s2 = a.state(s["v"] if a.state()["v"] == s["v"] else a.state()["v"]); d = time.time() - t
        check(3.7 < d < 5 and s2["v"] == a.state()["v"], "state waits 4 s when nothing changes (%.1f)" % d)
        res = []
        th = threading.Thread(target=lambda: res.append((a.state(s2["v"]), time.time()))); th.start()
        time.sleep(0.3); t = time.time(); check(a.do(c="rec", on=1) == {"ok": 1}, "rec on"); th.join()
        check(res[0][1] - t < 1 and res[0][0]["rec"] == 1 and res[0][0]["v"] > s2["v"], "a change wakes the state poll")
        time.sleep(1.1); check(a.state()["rec_s"] >= 1, "rec_s counts")
        a.do(c="rec", on=0); check(a.state()["rec"] == 0, "rec off")
        check(a.do(c="set", n="iso", v="1600")["ok"] == 1 and v(a.state(), "iso") == "1600", "set")
        check(a.do(c="set", n="iso", v="123456")["ok"] == 0 and v(a.state(), "iso") == "1600", "set refuses unknown value")
        check(a.do(c="set", n="shutter", v='0.5"')["ok"] == 1 and v(a.state(), "shutter") == '0.5"', "percent encoding")
        a.do(c="set", n="ev", v="+0.7"); check(v(a.state(), "ev") == "+0.7", "plus sign survives encoding")
        a.do(c="step", n="iso", by="1"); check(v(a.state(), "iso") == "3200", "step up")
        a.do(c="step", n="iso", by="-1"); check(v(a.state(), "iso") == "1600", "step down")
        shots = a.state()["shots"]; a.do(c="photo"); check(a.state()["shots"] == shots - 1, "photo")
        check(a.do(c="af", on=1)["ok"] == 1 and a.do(c="af", on=0)["ok"] == 1, "af")
        check(a.do(c="focus", by=-3)["ok"] == 1 and a.do(c="focus", by=9)["ok"] == 0, "focus")
        check(a.do(c="touch", x=0.42, y=0.61)["ok"] == 1 and a.do(c="touch", x=2, y=0)["ok"] == 0, "touch")
        r = a.do(c="bogus"); check(r["ok"] == 0 and r["why"], "unknown command says why")
        # keep-alive, pipelining, split requests
        c = http.client.HTTPConnection("127.0.0.1", a.port, timeout=10)
        ok = True
        for i in range(20):
            ok &= a.req("GET", "/api/cam/state?after=0", conn=c)[0] == 200
        sock = c.sock; ok &= a.req("GET", "/monitor", conn=c)[0] == 200 and c.sock is sock; c.close()
        check(ok, "keep-alive")
        s = socket.create_connection(("127.0.0.1", a.port), 5)
        one = "GET /api/cam/state?after=0 HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % a.port
        for ch in (one + one).encode(): s.send(bytes([ch]))
        buf = b""; s.settimeout(3)
        while buf.count(b"HTTP/1.1 200") < 2:
            x = s.recv(65536)
            if not x: break
            buf += x
        check(buf.count(b"HTTP/1.1 200") == 2, "bytes one at a time, two requests in a row"); s.close()
        s = socket.create_connection(("127.0.0.1", a.port), 5); s.send(b"GET / HTTP/1.1\r\n" + b"X: " + b"a" * 40000)
        try: check(s.recv(100) == b"", "endless header is cut off")
        except ConnectionError: check(True, "endless header is cut off")
        s.close()
        cur, out = a.state()["v"], []
        ts = [threading.Thread(target=lambda: out.append(a.state(cur)["v"])) for _ in range(40)]
        [t.start() for t in ts]; time.sleep(0.5)
        check(a.picture("pictures flow with 40 polls open") > 0, "busy server")
        a.do(c="rec", on=1); [t.join() for t in ts]
        check(len(out) == 40 and all(x > cur for x in out), "40 waiting polls all answered")
        a.do(c="rec", on=0)
        # foreign pages cannot press the button
        P = a.port
        form = {"Content-Type": "application/x-www-form-urlencoded"}
        for bad in ({"Origin": "http://evil.example"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:1"},
                    {"Origin": "https://127.0.0.1:%d" % P}, {"Origin": "http://127.0.0.1.evil.example:%d" % P},
                    {"Host": "evil.example:%d" % P}, {"Host": "127.0.0.1:81"}, {"Sec-Fetch-Site": "cross-site"}):
            st = a.req("POST", "/api/cam/do", "c=rec&on=1", dict(form, **bad))[0]
            check(st == 403 and a.state()["rec"] == 0, "refused %s (%d)" % (bad, st))
        for good in ("http://127.0.0.1:%d" % P, "http://localhost:%d" % P):
            check(a.req("POST", "/api/cam/do", "c=af&on=0", dict(form, Origin=good, Host=good[7:]))[0] == 200, "own origin " + good)
        ip = lan_ip()
        if ip:
            try: socket.create_connection((ip, a.port), 1).close(); check(False, "by default only 127.0.0.1 listens")
            except OSError: check(True, "by default only 127.0.0.1 listens")
            a.tell("lan 1"); time.sleep(0.5)
            check(a.req("GET", "/api/cam/state?after=0", host=ip)[0] == 200, "phones switched on: LAN address answers")
            a.tell("lan 0"); time.sleep(0.5)
            try: socket.create_connection((ip, a.port), 1).close(); check(False, "phones switched off again")
            except OSError: check(True, "phones switched off again")
            check(a.req("GET", "/monitor")[0] == 200, "localhost still there after the switch")
        b = App("--port", str(a.port))
        check(b.port != a.port and b.port > a.port and b.req("GET", "/")[0] == 200, "next free port when taken"); b.close()
    finally: a.close()

def t_pin():
    a = App("--port", "0", "--pin-for-all", "--lock-seconds", "1", "--lan")
    try:
        for path in ("/api/cam/state?after=0", "/api/cam/live?after=0"):
            st, _, d = a.req("GET", path)
            check(st == 401 and json.loads(d) == {"pin": 1}, "PIN asked " + path)
        check(a.req("POST", "/api/cam/do", "c=rec&on=1")[0] == 401, "commands need the PIN")
        check(a.req("GET", "/monitor")[0] == 200, "page itself needs no PIN")
        wrong = "%04d" % ((int(a.pin) + 1) % 10000)
        def login(p):
            st, h, d = a.req("POST", "/api/login", "pin=" + p); return st, h, json.loads(d)
        for i in range(4):
            st, _, j = login(wrong); check(st == 403 and j == {"wrong": 1, "wait": 0}, "wrong try %d" % i)
        st, _, j = login(wrong); check(st == 403 and j["wait"] == 1, "fifth wrong try locks")
        check(login(a.pin)[0] == 403, "right PIN refused while locked")
        time.sleep(1.1); st, _, j = login(wrong); check(st == 403 and j["wait"] == 2, "lock grows")
        time.sleep(2.1); st, h, j = login(a.pin)
        check(st == 200 and len(j.get("key", "")) == 32 and "HttpOnly" in h.get("set-cookie", ""), "login")
        key, cookie = j.get("key", ""), h.get("set-cookie", "").split(";")[0]
        check(a.req("GET", "/api/cam/state?after=0", headers={"Cookie": cookie})[0] == 200, "cookie works")
        check(a.req("GET", "/api/cam/state?after=0", headers={"X-Sync-Key": key})[0] == 200, "X-Sync-Key works")
        check(a.req("GET", "/api/cam/state?after=0", headers={"X-Sync-Key": "0" * 32})[0] == 401, "wrong key")
        check(a.req("POST", "/api/cam/do", "c=rec&on=1", {"X-Sync-Key": key, "Origin": "http://evil.example"})[0] == 403, "key does not excuse foreign Origin")
        a.tell("lan 0"); time.sleep(0.5)
        check(a.req("GET", "/api/cam/state?after=0", headers={"X-Sync-Key": key})[0] == 401, "switching phones off forgets their keys")
    finally: a.close()

# ------------------------------------------------------------------ USB with the pretend PTP camera
def t_usb():
    a = App("--port", "0", "--link", "fake-usb")
    try:
        s = a.wait(lambda s: v(s, "iso") == "AUTO", "handshake and settings")
        check(s["link"] == "usb" and v(s, "shutter") == "1/100" and v(s, "aperture") == "2.8" and v(s, "wb") == "AWB"
              and v(s, "focus") == "AF-C" and s["battery"] == 73 and s["mode"] == "M" and s["min"] == -1, "values")
        check(set(s["can"]) == {"rec", "photo", "af", "focus"}, "no touch over USB")
        n = a.picture("live picture after 0x200F")
        for name, want in (("iso", "800"), ("shutter", "1/50"), ("shutter", "1/200"), ("aperture", "4.0"), ("ev", "+0.7"), ("iso", "100")):
            check(a.do(c="set", n=name, v=want)["ok"] == 1, "set %s taken" % name)
            a.wait(lambda s: v(s, name) == want, "%s walks to %s" % (name, want))
        log = "".join(a.err)
        check(log.count("step d21e 1") >= 10 and "step d21e -1" in log and "9205 ignored" not in log, "stepped with 0x9207, never 0x9205")
        a.do(c="step", n="iso", by=1); a.wait(lambda s: v(s, "iso") == "125", "one notch up")
        a.picture("pictures keep coming", n)
        a.do(c="set", n="wb", v="Daylight"); a.wait(lambda s: v(s, "wb") == "Daylight", "wb with 0x9205")
        a.do(c="set", n="wb", v="3200K"); a.wait(lambda s: v(s, "wb") == "3200K", "colour temperature")
        a.do(c="set", n="focus", v="MF"); a.wait(lambda s: v(s, "focus") == "MF", "focus mode")
        a.tell("body d21e 640"); a.wait(lambda s: v(s, "iso") == "640", "a change on the camera body shows up")
        a.tell("isolimit"); a.tell("body d21e 200")
        a.wait(lambda s: v(s, "iso") == "200", "at the limit")
        a.do(c="set", n="iso", v="800")
        s = a.wait(lambda s: "stops at 200" in s["why"], "says that the value does not move")
        check(v(s, "iso") == "200", "never reports the wish as the value")
        a.tell("expmode P"); s = a.wait(lambda s: s["mode"] == "P", "mode P")
        check(s["set"]["shutter"]["rw"] == 0 and a.do(c="set", n="shutter", v="1/50")["ok"] == 0, "refused in the wrong mode")
        a.tell("expmode movie"); s = a.wait(lambda s: s["movie"] == 1, "movie mode"); check(s["area"] == [0, 52, 1024, 576], "16:9 area")
        check(a.do(c="rec", on=1)["ok"] == 1, "rec"); a.wait(lambda s: s["rec"] == 1, "recording")
        a.do(c="rec", on=1); time.sleep(0.6); check(a.state()["rec"] == 1, "rec on twice does not toggle off")
        a.do(c="rec", on=0); a.wait(lambda s: s["rec"] == 0, "stopped")
        a.do(c="focus", by=-2); time.sleep(0.2); check("fake: focus -3" in "".join(a.err), "focus nearer")
        d = os.path.join(TMP, "photos")
        check(a.do(c="photo")["ok"] == 1, "photo")
        end = time.time() + 5
        while time.time() < end and not os.path.exists(os.path.join(d, "DSC00042.JPG")): time.sleep(0.05)
        check(os.path.exists(os.path.join(d, "DSC00042.JPG")) and open(os.path.join(d, "DSC00042.JPG"), "rb").read(2) == b"\xff\xd8", "waiting photo saved")
        a.picture("pictures again after the photo", a.picture("flush"))
        a.do(c="photo")
        end = time.time() + 5
        while time.time() < end and not os.path.exists(os.path.join(d, "DSC00042-2.JPG")): time.sleep(0.05)
        check(sorted(os.listdir(d)) == ["DSC00042-2.JPG", "DSC00042.JPG"], "nothing overwritten: %s" % os.listdir(d))
        a.tell("badframes 1"); time.sleep(0.3); n = a.picture("flush"); st, h, _ = a.live(n)
        check(st == 204 and h.get("x-why") == "busy", "broken pictures are not passed on")
        a.tell("badframes 0"); a.picture("good again", n)
        a.tell("unplug")
        s = a.wait(lambda s: s["can"] == [] and s["set"] == {}, "cable out")
        check("PC Remote" in s["why"] and "MENU" in s["why"] and s["battery"] == -1, "says what to press")
        a.live(0); t = time.time(); st, h, _ = a.live(10 ** 12)
        st, h, _ = a.live(0)
        check(st == 204 and h.get("x-why") == "off" and time.time() - t >= 0.9, "204 off after a second (%s %s)" % (st, h.get("x-why")))
        r = a.do(c="rec", on=1); check(r["ok"] == 0 and r["why"], "command without a camera")
        a.tell("plug"); a.wait(lambda s: "rec" in s["can"] and s["why"] == "", "reconnects by itself"); a.picture("pictures after replug")
        a.tell("usbmode msc"); a.tell("unplug"); time.sleep(0.3); a.tell("plug")
        a.wait(lambda s: "refused" in s["why"] and "Ctrl w/ Smartphone" in s["why"], "wrong USB mode explained")
        a.tell("usbmode pcremote"); a.wait(lambda s: "rec" in s["can"], "back")
        a.tell("link demo"); a.wait(lambda s: s["link"] == "demo" and s["can"], "switch link while running")
        a.picture("demo pictures after the switch")
    finally: a.close()

# ------------------------------------------------------------------ the camera's Wi-Fi
# the 47 methods an a6400 listed (docs/evidence/0658)
A6400 = """actHalfPressShutter cancelHalfPressShutter getApplicationInfo getAvailableApiList getAvailableContShootingMode
getAvailableExposureCompensation getAvailableExposureMode getAvailableFNumber getAvailableIsoSpeedRate getAvailableShootMode
getAvailableShutterSpeed getAvailableWhiteBalance getContShootingMode getEvent getExposureCompensation getExposureMode getFNumber
getIsoSpeedRate getShootMode getShutterSpeed getSupportedContShootingMode getSupportedExposureCompensation getSupportedExposureMode
getSupportedFNumber getSupportedFlashMode getSupportedIsoSpeedRate getSupportedMovieFileFormat getSupportedMovieQuality
getSupportedNearModeInPF getSupportedProgramShift getSupportedSelfTimer getSupportedShootMode getSupportedShutterSpeed
getSupportedViewAngleMode getSupportedWhiteBalance getSupportedWirelessFlashSetting getTemporarilyUnavailableApiList getWhiteBalance
setContShootingMode setExposureCompensation setFNumber setIsoSpeedRate setWhiteBalance startContShooting startLiveview
stopContShooting stopLiveview""".split()
MORE = ["startMovieRec", "stopMovieRec", "actTakePicture", "setTouchAFPosition", "setShutterSpeed"]

class Wifi:
    def __init__(self):
        assert len(A6400) == 47
        self.apis = list(A6400); self.iso = "AUTO"; self.fnum = "2.8"; self.ev = 0; self.wb = ("Auto WB", -1); self.status = "IDLE"
        self.ver = 1; self.cond = threading.Condition(); self.calls = []; self.down = False; self.broken = False; self.cuts = 0; self.garbage = 0
        jpg = open(os.path.join(TMP, "frame.jpg"), "rb").read(); self.jpg = jpg
        cam = self
        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def answer(self, body, type="application/json"):
                self.send_response(200); self.send_header("Content-Type", type); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
            def do_GET(self):
                if cam.down: self.close_connection = True; return
                if self.path == "/dd.xml":
                    return self.answer(("<root><av:X_ScalarWebAPI_ServiceList><av:X_ScalarWebAPI_Service><av:X_ScalarWebAPI_ServiceType>guide</av:X_ScalarWebAPI_ServiceType>"
                        "<av:X_ScalarWebAPI_ActionList_URL>http://127.0.0.1:1/wrong</av:X_ScalarWebAPI_ActionList_URL></av:X_ScalarWebAPI_Service>"
                        "<av:X_ScalarWebAPI_Service><av:X_ScalarWebAPI_ServiceType>camera</av:X_ScalarWebAPI_ServiceType>"
                        "<av:X_ScalarWebAPI_ActionList_URL>http://127.0.0.1:%d/sony</av:X_ScalarWebAPI_ActionList_URL></av:X_ScalarWebAPI_Service>"
                        "</av:X_ScalarWebAPI_ServiceList></root>" % cam.port).encode(), "text/xml")
                if self.path == "/liveview":
                    self.send_response(200); self.send_header("Connection", "close"); self.end_headers(); self.close_connection = True
                    seq = 0
                    try:
                        while not cam.down:
                            seq += 1
                            def packet(kind, body, pad=3):
                                return (struct.pack(">BBHI", 0xFF, kind, seq & 0xFFFF, seq) + b"\x24\x35\x68\x79" + len(body).to_bytes(3, "big")
                                        + bytes([pad]) + bytes(120) + body + bytes(pad))
                            data = packet(2, bytes(160)) + packet(1, cam.jpg)
                            if cam.broken:                       # junk, a truncated packet, a lying length
                                data = os.urandom(3000) + packet(1, cam.jpg)[:5000] + packet(1, b"not a jpeg") + b"\xff\x01" + bytes(300) + data
                            for i in range(0, len(data), 7001): self.wfile.write(data[i:i + 7001])
                            if cam.cuts: cam.cuts -= 1; self.wfile.write(data[:4000]); return
                            time.sleep(0.05)
                    except OSError: pass
            def do_POST(self):
                q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if cam.down: self.close_connection = True; return
                m, p = q["method"], q["params"]; cam.calls.append((m, p))
                if cam.garbage: cam.garbage -= 1; return self.answer(b"{\"result\": [tru")
                def res(*r): self.answer(json.dumps({"result": list(r), "id": q["id"]}).encode())
                if self.path != "/sony/camera" or (m != "getVersions" and m not in cam.apis):
                    return self.answer(json.dumps({"error": [12, m], "id": q["id"]}).encode())
                if m == "getVersions": return res(["1.0", "1.3"])
                if m == "getAvailableApiList": return res(cam.apis)
                if m == "startLiveview": return res("http://127.0.0.1:%d/liveview" % cam.port)
                if m == "getAvailableIsoSpeedRate": return res(cam.iso, ["AUTO", "100", "400", "800"])
                if m == "getAvailableShutterSpeed": return res("1/50", ["30\"", "1/50", "1/100"])
                if m == "getAvailableWhiteBalance":
                    return res({"whiteBalanceMode": cam.wb[0], "colorTemperature": -1}, [{"whiteBalanceMode": "Auto WB", "colorTemperatureRange": []},
                        {"whiteBalanceMode": "Daylight", "colorTemperatureRange": []}, {"whiteBalanceMode": "Color Temperature", "colorTemperatureRange": [9900, 2500, 100]}])
                if m == "getEvent":
                    with cam.cond:
                        if p[0]:
                            seen = getattr(self, "seen", cam.sent)
                            cam.cond.wait_for(lambda: cam.ver != seen or cam.down, 3)
                        cam.sent = cam.ver
                    if cam.down: self.close_connection = True; return
                    ev = [{"type": "availableApiList", "names": cam.apis}, {"type": "cameraStatus", "cameraStatus": cam.status}, None, [],
                          {"type": "isoSpeedRate", "currentIsoSpeedRate": cam.iso, "isoSpeedRateCandidates": []},
                          {"type": "shutterSpeed", "currentShutterSpeed": "1/50", "shutterSpeedCandidates": []},
                          {"type": "fNumber", "currentFNumber": cam.fnum, "fNumberCandidates": ["2.8", "4.0", "5.6"]},
                          {"type": "exposureCompensation", "currentExposureCompensation": cam.ev, "maxExposureCompensation": 9, "minExposureCompensation": -9, "stepIndexOfExposureCompensation": 1},
                          {"type": "whiteBalance", "currentWhiteBalanceMode": cam.wb[0], "currentColorTemperature": cam.wb[1]},
                          {"type": "exposureMode", "currentExposureMode": "Manual"}, {"type": "shootMode", "currentShootMode": "movie"},
                          [{"type": "storageInformation", "numberOfRecordableImages": 321, "recordableTime": 12, "recordTarget": True}],
                          {"type": "batteryInfo", "batteryInfo": [{"levelNumer": 3, "levelDenom": 4}]}]
                    return res(*ev)
                if m == "setIsoSpeedRate": cam.iso = p[0]
                if m == "setFNumber": cam.fnum = p[0]
                if m == "setExposureCompensation": cam.ev = p[0]
                if m == "setWhiteBalance": cam.wb = (p[0], p[2])
                if m == "startMovieRec": cam.status = "MovieRecording"
                if m == "stopMovieRec": cam.status = "IDLE"
                cam.bump(); res(0)
        self.sent = 1
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H); self.srv.daemon_threads = True
        self.srv.handle_error = lambda *a: None
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def bump(self):
        with self.cond: self.ver += 1; self.cond.notify_all()

def t_wifi():
    d = App("--port", "0"); st, _, jpg = d.live(0); d.close()
    open(os.path.join(TMP, "frame.jpg"), "wb").write(jpg)
    cam = Wifi()
    a = App("--port", "0", "--link", "wifi=http://127.0.0.1:%d" % cam.port)
    try:
        s = a.wait(lambda s: v(s, "iso") == "AUTO" and s["battery"] == 75, "state from getEvent")
        check(s["link"] == "wifi" and s["shots"] == 321 and s["min"] == 12 and s["mode"] == "M" and v(s, "ev") == "0.0" and v(s, "wb") == "AWB", "values")
        check(set(s["can"]) == {"af"} and s["set"]["shutter"]["rw"] == 0 and s["set"]["iso"]["rw"] == 1, "only what the 47 methods allow: %s" % s["can"])
        n = a.picture("live stream")
        a.do(c="set", n="iso", v="400"); a.wait(lambda s: v(s, "iso") == "400", "set iso")
        a.do(c="step", n="aperture", by=1); a.wait(lambda s: v(s, "aperture") == "4.0", "step aperture")
        a.do(c="set", n="ev", v="+0.7"); a.wait(lambda s: v(s, "ev") == "+0.7", "ev by index")
        check(("setExposureCompensation", [2]) in cam.calls, "ev index sent")
        a.do(c="set", n="wb", v="5600K"); a.wait(lambda s: v(s, "wb") == "5600K", "colour temperature")
        r = a.do(c="rec", on=1); check(r["ok"] == 0 and not any(m == "startMovieRec" for m, _ in cam.calls), "unlisted method is never called")
        check(a.do(c="set", n="shutter", v="1/100")["ok"] == 0, "shutter is read only here")
        cam.apis = A6400 + MORE; cam.bump()
        s = a.wait(lambda s: {"rec", "photo", "touch", "af"} <= set(s["can"]), "more methods, more buttons")
        a.do(c="rec", on=1); a.wait(lambda s: s["rec"] == 1, "recording from the event")
        a.do(c="rec", on=0); a.wait(lambda s: s["rec"] == 0, "stopped")
        a.do(c="photo"); a.do(c="touch", x=0.25, y=0.5)
        check(any(m == "actTakePicture" for m, _ in cam.calls) and ("setTouchAFPosition", [25.0, 50.0]) in cam.calls, "photo and touch")
        cam.iso = "800"; cam.bump(); a.wait(lambda s: v(s, "iso") == "800", "long poll brings a change from the camera")
        cam.broken = True; time.sleep(0.3); n = a.picture("pictures through junk", n)
        for _ in range(5): n = a.picture("junk never comes out", n)
        cam.broken = False
        cam.cuts = 1; time.sleep(1); n = a.picture("stream is reopened after a cut", n)
        cam.garbage = 1; cam.iso = "100"; cam.bump(); a.wait(lambda s: v(s, "iso") == "100", "survives broken JSON")
        cam.down = True; cam.bump()
        s = a.wait(lambda s: s["can"] == [] and "Ctrl w/ Smartphone" in s["why"], "camera gone, says what to press", 12)
        time.sleep(0.3)
        st, h, _ = a.live(10 ** 12); st, h, _ = a.live(0)
        check(st == 204 and h.get("x-why") == "off", "204 off")
        cam.down = False; a.wait(lambda s: "rec" in s["can"], "reconnects", 12); a.picture("pictures again")
    finally: a.close(); cam.srv.shutdown()

def t_mod():
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind(("127.0.0.1", 0)); u.settimeout(8)
    a = App("--port", "0", "--link", "mod=127.0.0.1:%d" % u.getsockname()[1])
    try:
        data, who = u.recvfrom(100); check(data == b"A7SYNC?", "asks A7SYNC?")
        u.sendto(b"nonsense", who); data, who = u.recvfrom(100); u.sendto(b"A7SYNC 8799 abc", who)
        check(a.line("MOD ") == "MOD http://127.0.0.1:8799/monitor", "finds the camera with the mod")
    finally: a.close(); u.close()

# ------------------------------------------------------------------ photo sets (SETS.md)
STUB = """#!/bin/bash
# stands in for the stacking tool: same JSON lines, result = copy of the first photo, arguments written to args.txt
mode=$1; shift; out=; files=(); all="$mode $*"
while [ $# -gt 0 ]; do case "$1" in --out) out=$2; shift 2;; --*) shift;; /*) files+=("$1"); shift;; *) shift;; esac; done
echo "$all" >> "$out/args.txt"
echo '{"text":"Reading the photos","part":0.1}'
[ -n "$STUB_SLOW" ] && sleep 6
if [ -n "$STUB_FAIL" ]; then echo '{"error":"These photos do not fit together."}'; exit 1; fi
cp "${files[0]}" "$out/result.jpg"
if [[ $mode = focus || $mode = hdrstack ]]; then
  depth="\\"depth\\":\\"$out/depth.png\\","; echo grey > "$out/depth.png"
  cp "${files[0]}" "$out/depth_refocus.jpg"; echo small > "$out/depth_refocus.png"; echo '{"photo":[0]}' > "$out/depth_refocus.json"
fi
echo "{\\"done\\":[\\"$out/result.jpg\\"],\\"show\\":\\"$out/result.jpg\\",$depth\\"notes\\":[\\"${#files[@]} files\\"]}"
"""
class SetApp(App):
    def __init__(self, *args, env=None):
        global stub
        stub = os.path.join(TMP, "stub.sh"); open(stub, "w").write(STUB)
        super().__init__("--port", "0", *args, env={"A7_STACK": stub, "A7_PHOTO_DIR": os.path.join(TMP, "sets%d" % time.time_ns()), **(env or {})})
    def lab(self, after=0): return json.loads(self.req("GET", "/api/lab/state?after=%d" % after)[2])
    def go(self, **f):
        return json.loads(self.req("POST", "/api/lab/do", urllib.parse.urlencode(f), {"Content-Type": "application/x-www-form-urlencoded"})[2])
    def until(self, pred, timeout=60):
        s, v, end = None, 0, time.time() + timeout
        while time.time() < end:
            s = self.lab(v); v = s["v"]
            if pred(s): return s
        raise RuntimeError("sets: not reached, " + json.dumps({k: s[k] for k in ("run", "done")})[:600])
    def run(self, mode, timeout=90, **f):
        """starts a set, returns its result and what the page saw on the way"""
        n = len(self.lab()["done"]); r = self.go(c="start", mode=mode, **f); seen = []
        if not r["ok"]: raise RuntimeError("%s: %s" % (mode, r))
        def ready(s):
            if s["run"]: seen.append(s["run"])
            return s["run"] is None and len(s["done"]) > n
        return self.until(ready, timeout)["done"][0], seen

def t_sets():
    a = SetApp("--link", "demo")
    try:
        a.wait(lambda s: "photo" in s["can"], "demo is there")
        s = a.lab(); ids = [m["id"] for m in s["modes"]]
        check(ids == "hdr focus hdrstack nd clean highres vanish light trails gnd pano double timelapse motion best".split() and s["merge"] == 1 and s["local"] == 1, "all kinds of sets, in the order of SETS.md")
        check(all(set("id title text shoot why tap ghost opt".split()) <= set(m) and all(any(o[0] == x["v"] for o in x["o"]) for x in m["opt"]) for m in s["modes"]), "fields and defaults")
        check([m["id"] for m in s["modes"] if not m["shoot"]] == ["motion", "best"], "two need finished photos")
        t = time.time(); a.lab(s["v"]); check(3.5 < time.time() - t < 5, "waits for something new")
        old = {k: x["v"] for k, x in a.state()["set"].items()}
        d, seen = a.run("hdr")
        check(d["bad"] == 0 and d["n"] == 5 and d["w"] == 1536 and d["h"] == 1024 and d["title"] == "HDR", "HDR: 5 photos, one result " + str(d))
        check([r["shot"] for r in seen if r["phase"] == "shoot"][-1] == 5 and seen[-1]["phase"] in ("merge", "prepare") and all(r["of"] in (0, 5) for r in seen), "HDR: progress")
        now = {k: x["v"] for k, x in a.state()["set"].items()}
        check(now == old, "HDR: settings back as they were")
        st, h, b = a.req("GET", "/api/lab/picture?id=%d" % d["id"]); check(st == 200 and b[:2] == b"\xff\xd8" and "attachment" in h["content-disposition"], "the finished picture as a file")
        st, h, b2 = a.req("GET", "/api/lab/picture?id=%d&w=400" % d["id"]); check(st == 200 and len(b2) < len(b) / 3, "and small")
        check(a.req("GET", "/api/lab/photo?id=%d&i=4&w=320" % d["id"])[0] == 200 and a.req("GET", "/api/lab/photo?id=%d&i=5&w=320" % d["id"])[0] == 404, "its photos")
        check(a.req("GET", "/api/lab/depth?id=%d" % d["id"])[0] == 404, "no depth map")
        check(d["refocus"] == 0 and d["near"] == 0 and a.req("GET", "/api/lab/refocus?id=%d&f=jpg" % d["id"])[0] == 404, "and nothing to refocus")
        root = [l for l in glob.glob(os.path.join(TMP, "sets*", "* HDR"))][0]
        ph = sorted(glob.glob(root + "/photos/*")); args = open(root + "/args.txt").read()
        check(len(ph) == 5 and args.startswith("hdr ") and "--strength 1\n" in args and all(p in args for p in ph) and glob.glob(root + "/set-*.json"), "folder with photos, result and notes")
        o = json.loads(json.dumps(d))["opt"]; check(o and o[0]["k"] == "strength", "can be merged again with other options")
        r = a.go(c="again", id=d["id"], strength="1.4"); s = a.until(lambda s: s["run"] is None and len(s["done"]) == 2)
        check(r["ok"] and "--strength 1.4" in open(root + "/args.txt").read().splitlines()[-1] and s["done"][0]["bad"] == 0, "merged again, stronger")
        check(a.go(c="again", id=d["id"], strength="9")["ok"] == 0 and a.go(c="start", mode="hdr", shots="4")["ok"] == 0 and a.go(c="start", mode="nope")["ok"] == 0 and a.go(c="start", mode="motion")["ok"] == 0, "wrong requests refused")
        # tap mode
        check(a.go(c="start", mode="pano")["ok"] == 1, "panorama starts")
        s = a.until(lambda s: s["run"] and s["run"]["phase"] == "wait"); check(s["run"]["shot"] == 1 and s["run"]["finish"] == 0 and a.go(c="finish")["ok"] == 0, "waits after the first photo, one is not enough")
        check(a.go(c="start", mode="hdr")["ok"] == 0, "one set at a time")
        check(a.do(c="photo")["ok"] == 0 and a.do(c="rec", on=1)["ok"] == 0 and a.do(c="step", n="iso", by=1)["ok"] == 1, "between the photos settings work, shooting does not"); a.do(c="step", n="iso", by=-1)
        a.go(c="next"); s = a.until(lambda s: s["run"] and s["run"]["phase"] == "wait" and s["run"]["shot"] == 2); check(s["run"]["finish"] == 1, "two are enough")
        a.go(c="next"); a.until(lambda s: s["run"] and s["run"]["phase"] == "wait" and s["run"]["shot"] == 3); a.go(c="finish")
        s = a.until(lambda s: s["run"] is None); check(s["done"][0]["n"] == 3 and s["done"][0]["bad"] == 0, "panorama of 3")
        # endless until finished; stopped
        a.go(c="start", mode="light"); a.until(lambda s: s["run"] and s["run"]["shot"] >= 4 and s["run"]["finish"]); check(a.do(c="set", n="iso", v="100")["why"] == "A photo set is running", "hands off while it shoots")
        a.go(c="finish"); s = a.until(lambda s: s["run"] is None); check(s["done"][0]["n"] >= 4 and s["done"][0]["bad"] == 0, "light trails until I say so")
        a.go(c="start", mode="timelapse", every="2", shots="60"); a.until(lambda s: s["run"] and s["run"]["shot"] >= 2); a.go(c="stop")
        t = time.time(); s = a.until(lambda s: s["run"] is None); d = s["done"][0]
        check(time.time() - t < 3 and d["bad"] == 1 and "Stopped" in d["text"] and "kept in" in d["text"], "time-lapse stopped at once, photos kept: " + d["text"])
        a.tell("merge best " + root + "/photos"); s = a.until(lambda s: s["run"] is None and s["done"][0]["mode"] == "best"); check(s["done"][0]["bad"] == 0 and s["done"][0]["n"] == 5, "merges a folder of finished photos")
        n = len(s["done"]); folder = os.path.dirname(root)
    finally: a.close()
    b = SetApp("--link", "demo", env={"A7_PHOTO_DIR": folder, "STUB_FAIL": "1"})
    try:
        s = b.lab(); check(len(s["done"]) == min(20, n) and s["done"][0]["mode"] == "best", "the list is there again after a restart")
        b.wait(lambda s: "photo" in s["can"], "demo is there again"); d, _ = b.run("clean", shots="4")
        check(d["bad"] == 1 and d["text"].startswith("These photos do not fit together. The photos are in ") and d["n"] == 4, "says why merging failed and where the photos are")
    finally: b.close()
    b = SetApp("--link", "demo", env={"STUB_SLOW": "1"})
    try:
        b.wait(lambda s: "photo" in s["can"], "demo is there again"); b.go(c="start", mode="clean", shots="4"); b.until(lambda s: s["run"] and s["run"]["phase"] == "merge" and s["run"]["part"] == 0.1); b.go(c="stop")
        t = time.time(); d = b.until(lambda s: s["run"] is None)["done"][0]; check(time.time() - t < 3 and d["bad"] == 1 and "Stopped" in d["text"], "merging can be stopped")
    finally: b.close()

def t_setsusb():
    a = SetApp("--link", "fake-usb")
    try:
        a.wait(lambda s: "photo" in s["can"], "camera is there", 12); [a.picture("live", 0) for _ in range(8) if not time.sleep(0.1)]
        near = [l for l in a.err if "around the picture: in front" in l]; check(near and re.search(r"in front \d+, picture \d+, behind \d+: [0-9a-f]{32}", near[0]), "what stands around the picture is in the log: " + (near or ["nothing"])[0][:90])
        check(a.go(c="start", mode="hdr")["ok"] == 1, "HDR starts"); s = a.until(lambda s: s["run"] is None); check("Set ISO to a fixed number" in s["done"][0]["text"] and s["done"][0]["bad"] == 1, "ISO AUTO: says what to do")
        a.do(c="set", n="iso", v="100"); s = a.wait(lambda s: v(s, "iso") == "100", "ISO 100", 12); old = {k: x["v"] for k, x in s["set"].items()}
        d, seen = a.run("hdr", shots="3", step="2"); s = a.state()
        check(d["bad"] == 0 and d["n"] == 3, "HDR by cable " + d["text"]); check({k: x["v"] for k, x in s["set"].items()} == old, "time and focus mode back")
        t = [r["text"] for r in seen if r["phase"] == "shoot"]; check(["1/400", "1/100", "1/25"] == sorted(set(t), key=t.index), "three times, 2 EV apart " + str(sorted(set(t), key=t.index)))
        a.err.clear(); d, _ = a.run("focus", shots="5", step="3", per="2")
        moves = [int(l.split()[-1]) for l in a.err if "fake: focus" in l]; check(d["bad"] == 0 and d["n"] == 5 and sum(moves) == 0 and len(moves) == 16 and moves[0] > 0, "focus stack: 8 steps there, 8 back %s" % moves)
        check(any("500a 1" in l for l in a.err) and v(a.state(), "focus") == old["focus"], "focus held in MF meanwhile")
        door = "/api/lab/refocus?id=%d&f=" % d["id"]; jpg = a.req("GET", door + "jpg"); root = glob.glob(os.path.join(TMP, "sets*", "* Focus stack"))[0]
        check(d["depth"] == 1 and d["refocus"] == 1 and d["near"] == 1, "focus stack: can be refocused, the first photo is the nearest")
        check(jpg[1]["content-type"] == "image/jpeg" and jpg[2][:2] == b"\xff\xd8" and a.req("GET", door + "png")[2] == b"small\n" and json.loads(a.req("GET", door + "json")[2]) == {"photo": [0]}, "the three files for it")
        check([a.req("GET", door + k)[0] for k in ("", "tif", "../result.jpg")] == [404] * 3 and a.req("GET", "/api/lab/refocus?id=99&f=jpg")[0] == 404, "and no others")
        n = len(a.lab()["done"]); a.go(c="again", id=d["id"]); s = a.until(lambda s: s["run"] is None and len(s["done"]) > n); check(s["done"][0]["near"] == 1 and s["done"][0]["refocus"] == 1, "merged again: still so")
        notes = [json.load(open(p)) for p in glob.glob(root + "/set-*.json")]; check(notes and all(x["near"] == 1 for x in notes), "kept for the next start")
        os.remove(root + "/depth_refocus.json"); check(a.lab()["done"][0]["refocus"] == 0 and a.lab()["done"][0]["depth"] == 1 and a.req("GET", door + "json")[0] == 404, "one of the files is gone: no refocusing")
        d, _ = a.run("focus", shots="5", step="3", per="2", dir="near"); check(d["bad"] == 0 and d["near"] == -1, "focus moves closer: the last photo is the nearest")
        a.tell("both 1"); d, _ = a.run("clean", shots="4"); f = glob.glob(os.path.join(os.path.dirname(root), "* Low noise", "photos", "*")); check(d["n"] == 4 and len(f) == 8 and "8 files" in d["text"], "RAW+JPEG: 8 files are 4 photos"); a.tell("both 0")
        a.tell("expmode A"); a.wait(lambda s: s["mode"] == "A", "dial on A"); d, seen = a.run("gnd"); check(d["bad"] == 0 and d["n"] == 3 and v(a.state(), "ev") == old["ev"], "A: by exposure compensation " + d["text"])
        a.tell("expmode movie"); s = a.until(lambda s: not s["modes"][0]["shoot"]); check("mode dial" in s["modes"][0]["why"], "movie dial: says what to turn"); a.tell("expmode M"); a.until(lambda s: s["modes"][0]["shoot"] == 1)
        a.go(c="start", mode="hdr", shots="7", step="1"); a.until(lambda s: s["run"] and s["run"]["shot"] >= 2); a.tell("unplug"); s = a.until(lambda s: s["run"] is None, 60); d = s["done"][0]
        check(d["bad"] == 1 and "kept in" in d["text"] and "put back as soon as" in d["text"], "cable out in the middle: " + d["text"])
        a.tell("plug"); a.wait(lambda s: "photo" in s["can"] and v(s, "focus") == old["focus"] and v(s, "shutter") == old["shutter"], "plugged in again: time and focus mode are put back", 25)
        a.until(lambda s: s["modes"][0]["shoot"] == 1); check(not glob.glob(os.path.join(TMP, "sets*", ".put-back.json")), "nothing left to put back"); a.tell("nophotos 1")
        a.go(c="start", mode="clean", shots="4"); s = a.until(lambda s: s["run"] is None, 60); check("No photo came over the cable" in s["done"][0]["text"], "camera keeps the photos: says so")
        a.do(c="af", on=1); a.wait(lambda s: s["af"] == "ok", "in focus"); a.do(c="af", on=0); a.wait(lambda s: s["af"] == "", "and released")
    finally: a.close()

if __name__ == "__main__":
    groups = sys.argv[1:] or ["server", "pin", "usb", "wifi", "mod", "sets", "setsusb"]
    start = time.time()
    for g in groups:
        t = time.time()
        try: globals()["t_" + g]()
        except Exception as e:
            import traceback; traceback.print_exc(); failed.append("%s: %r" % (g, e))
        print("%-7s %.1f s" % (g, time.time() - t), flush=True)
    shutil.rmtree(TMP, ignore_errors=True)
    print("%d checks passed, %d failed, %.0f s" % (passed, len(failed), time.time() - start))
    sys.exit(1 if failed else 0)
