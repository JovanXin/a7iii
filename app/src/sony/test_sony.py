#!/usr/bin/env python3
"""The phone's way without a computer, with stand-ins for both ends: page part (sony.js in node) -> web server of the Wi-Fi Sync mod (ws_core.c, the
same source as on the camera) -> pretend Sony camera on Sony's ports 64321, 10000 and 60152. Everything on 127.0.0.1."""
import hashlib, json, os, pathlib, socket, subprocess, sys, tempfile, time
from http.server import ThreadingHTTPServer
import threading
H = pathlib.Path(__file__).resolve().parent; L = H.parents[1]; sys.path[:0] = [str(H.parent / "mac"), str(L / "dev/src/wifi_sync")]
import test_app as TA, test_core_host as TC
N = BAD = 0
def ok(c, what, more=""):
    global N, BAD; N += 1
    if not c: BAD += 1; print("BAD ", what, more, flush=True)
T = pathlib.Path(tempfile.mkdtemp(prefix="sony")); TA.TMP = str(T)
subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x424:rate=1", "-frames:v", "1", "-q:v", "4", str(T / "frame.jpg")], check=True)
cam = TA.Wifi(); cam.port = 10000; cam.apis += [a for a in TA.MORE if a not in cam.apis]
srv = {}
def serve(p): s = srv[p] = ThreadingHTTPServer(("127.0.0.1", p), cam.srv.RequestHandlerClass); s.daemon_threads = True; s.handle_error = lambda *a: None; threading.Thread(target=s.serve_forever, daemon=True).start()
exe = TC.build(T); s = socket.socket(); s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]; s.close()
host = subprocess.Popen([exe, str(PORT), "-", "-", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); time.sleep(0.4)
def raw(data, wait=3.0, read=True):
    c = socket.create_connection(("127.0.0.1", PORT), 3); c.settimeout(wait); c.sendall(data); r = b""
    if not read: return c
    try:
        while (d := c.recv(65536)): r += d
    except (TimeoutError, OSError): pass
    c.close(); return r
G = lambda p, extra=b"": raw(b"GET " + p + b" HTTP/1.1\r\nHost: x\r\n" + extra + b"\r\n")
# ---- the pass-through itself
ok(b" 200 " in G(b"/api/cam/state") and b'"relay":1' in G(b"/api/cam/state"), "the server says: ask Sony's software")
ok(G(b"/api/cam/live?after=0").startswith(b"HTTP/1.1 204"), "no picture of its own")
ok(G(b"/api/sony/64321/dd.xml").startswith(b"HTTP/1.1 502"), "Sony's function off: says so at once")
for p in (64321, 10000, 60152): serve(p)
for bad in (b"22/x", b"8765/api/state", b"80/", b"10000", b"10000x/y", b"/", b"64321/a\nX: y", b"64321/" + b"a" * 500): ok(G(b"/api/sony/" + bad).startswith((b"HTTP/1.1 404", b"HTTP/1.1 400")), "refused", bad[:40])
r = G(b"/api/sony/64321/dd.xml"); ok(r.startswith(b"HTTP/1.1 200") and b">camera<" in r and r.endswith(b"</root>"), "Sony's own description comes through unchanged", r[:200])
big = json.dumps({"method": "nonsense", "params": ["x" * 30000], "id": 1, "version": "1.0"}).encode()
r = raw(b"POST /api/sony/10000/sony/camera HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n" % len(big) + big); ok(b'"error"' in r and cam.calls and cam.calls[-1][1] == ["x" * 30000], "a question of 30 KB arrives whole", r[:120])
for i in range(20): c = raw(b"GET /api/sony/60152/liveview HTTP/1.1\r\nHost: x\r\n\r\n", read=False); c.recv(1000); c.close()
time.sleep(0.5); ok(G(b"/api/cam/state").startswith(b"HTTP/1.1 200"), "20 pages that went away hold nothing back")
slow = raw(b"GET /api/sony/60152/liveview HTTP/1.1\r\nHost: x\r\n\r\n", read=False); time.sleep(1.0); t = time.time(); ok(G(b"/api/cam/state").startswith(b"HTTP/1.1 200") and time.time() - t < 0.5, "a reader that sleeps does not hold the others up"); slow.close()
# ---- the page's part
node = subprocess.Popen(["node", str(H / "node_side.mjs"), str(PORT)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def q(p, b=None):
    node.stdin.write(json.dumps({"p": p, "b": b}) + "\n"); node.stdin.flush()
    return json.loads(node.stdout.readline())
state = lambda after=0: q(f"/api/cam/state?after={after}")["j"]
def until(f, what, secs=12):
    t = time.time()
    while time.time() - t < secs:
        s = state()
        if f(s): ok(True, what); return s
        time.sleep(0.05)
    ok(False, what, json.dumps(s)[:600]); return s
do = lambda **k: q("/api/cam/do", "&".join(f"{a}={b}" for a, b in k.items()))["j"]
s = until(lambda s: not s["why"], "finds the camera")
ok(s["battery"] == 75 and s["min"] == 12 and s["shots"] == 321 and s["mode"] == "M" and s["movie"] == 1 and s["link"] == "mod", "battery, minutes, photos, mode", str(s)[:400])
ok(s["set"]["iso"] == {"v": "AUTO", "o": ["AUTO", "100", "400", "800"], "rw": 1} and s["set"]["shutter"]["o"] == ['30"', "1/50", "1/100"] and s["set"]["aperture"]["v"] == "2.8" and s["set"]["ev"]["v"] == "0.0" and len(s["set"]["ev"]["o"]) == 19 and s["set"]["wb"]["v"] == "AWB" and "5600K" in s["set"]["wb"]["o"], "settings with their choices", json.dumps(s["set"])[:700])
ok(set(s["can"]) == {"rec", "photo", "af", "touch"}, "what the camera offers", str(s["can"]))
sha = hashlib.sha1(cam.jpg).hexdigest(); n = 0; t = time.time()
for i in range(20):
    r = q(f"/api/cam/live?after={n}")
    if i == 0 and r["status"] == 204: r = q(f"/api/cam/live?after={n}")
    ok(r["status"] == 200 and r["n"] > n and r["sha"] == sha, "a whole new picture", str(r)[:200]); n = max(n, r["n"] or 0)
ok(time.time() - t < 4, "20 pictures in time", f"{time.time() - t:.1f} s")
s = state(); ok(s["size"] == [640, 424] and s["area"] == [0, 32, 640, 360], "size of the picture and of the film in it", str((s["size"], s["area"])))
ok(do(c="set", n="iso", v="800") == {"ok": 1} and cam.iso == "800", "ISO set"); until(lambda s: s["set"]["iso"]["v"] == "800", "and shown")
ok(do(c="step", n="aperture", by="1") == {"ok": 1} and cam.fnum == "4.0", "one step of aperture"); until(lambda s: s["set"]["aperture"]["v"] == "4.0", "and shown")
ok(do(c="set", n="ev", v="%2B1.0") == {"ok": 1} and cam.ev == 3, "exposure compensation", str(cam.ev)); until(lambda s: s["set"]["ev"]["v"] == "+1.0", "and shown")
ok(do(c="set", n="wb", v="5600K") == {"ok": 1} and cam.wb == ("Color Temperature", 5600), "white balance in kelvin", str(cam.wb)); until(lambda s: s["set"]["wb"]["v"] == "5600K", "and shown")
ok(do(c="rec", on="1") == {"ok": 1}, "record"); s = until(lambda s: s["rec"] == 1, "recording is shown"); time.sleep(1.1); ok(state()["rec_s"] >= 1, "its time runs"); do(c="rec", on="0"); until(lambda s: s["rec"] == 0, "and ends")
ok(do(c="af", on="1") == {"ok": 1} and do(c="af", on="0") == {"ok": 1} and ("cancelHalfPressShutter", []) in cam.calls, "half press and let go")
ok(do(c="photo") == {"ok": 1} and cam.calls[-1][0] in ("actTakePicture", "getEvent"), "photo"); ok(do(c="touch", x="0.25", y="0.5") == {"ok": 1} and ("setTouchAFPosition", [25, 50]) in cam.calls, "touch focus in percent")
for k in (dict(c="set", n="iso", v="999"), dict(c="step", n="aperture", by="2"), dict(c="touch", x="2", y="0"), dict(c="focus", by="1"), dict(c="set", n="nope", v="1")): a = do(**k); ok(a["ok"] == 0 and a["why"], "refused with a reason", str((k, a)))
# ---- the camera's own focus frames: the mod reads them, the page hangs them on the picture
import core_ram
ram, want = core_ram.portrait(); mem = T / "core.bin"; line = ";".join(",".join(map(str, b)) for b in want["boxes"]); tick = [100]
def frames(secs, f):
    """keeps the pretend camera core counting pictures while it looks"""
    global n
    t = time.time(); r = {}
    while time.time() - t < secs:
        tick[0] += 1; ram.tick(tick[0]); mem.write_bytes(ram.both()); host.stdin.write(f"boxes {mem}\n"); host.stdin.flush()
        r = q(f"/api/cam/live?after={n}"); n = max(n, r["n"] or 0)
        if f(r): return r
    return r
r = frames(1.0, lambda r: r.get("boxes")); ok(r.get("boxes") is None, "a mod that does not know them: nothing is claimed", str(r)[:200])
r = frames(8.0, lambda r: r.get("boxes") == line); ok(r.get("boxes") == line, "the camera's focus frames come with the picture", str(r)[:300]); ok(state()["af"] == "ok", "in focus", str(state())[:200])
ram.focus(still=0); ram.faces(); r = frames(4.0, lambda r: r.get("boxes") == ""); ok(r.get("boxes") == "" and state()["af"] == "", "and go away again", str(r)[:200])
host.stdin.write("boxes -\n"); host.stdin.flush(); t = time.time(); r = {"boxes": 1}
while r.get("boxes") is not None and time.time() - t < 6: r = q(f"/api/cam/live?after={n}"); n = max(n, r["n"] or 0)
ok(r.get("boxes") is None, "camera core not readable any more: none", str(r)[:200])
cam.broken = True; time.sleep(0.3); good = 0
for i in range(10): r = q(f"/api/cam/live?after={n}"); good += r["status"] == 200 and r["sha"] == sha; n = max(n, r["n"] or 0)
ok(good >= 8, "junk between the pictures is skipped", str(good)); cam.broken = False
cam.cuts = 1; time.sleep(1.5); r = q(f"/api/cam/live?after={n}"); r = r if r["status"] == 200 else q(f"/api/cam/live?after={n}"); ok(r["status"] == 200, "the stream breaks off and comes back", str(r)[:200])
v = state()["v"]; t = time.time(); a = q(f"/api/cam/state?after={v}"); ok(0.0 < time.time() - t < 4.6, "the long question ends in time", f"{time.time() - t:.1f}")
cam.down = True; cam.bump(); until(lambda s: "Ctrl w/ Smartphone" in s["why"], "camera gone: says what to do", 20); r = q("/api/cam/live?after=0"); ok(r["status"] == 204 and r["why"] == "off", "and shows no old picture", str(r)[:150])
cam.down = False; until(lambda s: not s["why"], "and comes back by itself", 20)
if "--chrome" in sys.argv:                                              # the page as the camera serves it, in a hidden Chrome
    p = subprocess.run(["node", str(H / "chrome_side.mjs"), f"http://127.0.0.1:{PORT}", str(T), str(T / "phone.png")], capture_output=True, text=True, timeout=70); print(p.stdout + p.stderr[-600:]); ok(p.returncode == 0, "the page in Chrome"); print("picture:", T / "phone.png")
node.stdin.close(); node.wait(5); host.stdin.write("stat\nquit\n"); host.stdin.flush(); err = host.communicate(timeout=8)[1]; ok(host.returncode == 0 and not err, "the server ends without a complaint", err[-500:])
print(f"{N} checks, {BAD} failed"); sys.exit(BAD > 0)
