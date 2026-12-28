#!/usr/bin/env python3
"""Drive the virtual A7 III.  emu.py [-r RUN] CMD ...
  boot [loadvm=TAG overlay=FILE key=VALUE..]   start it (extra KEY=VALUE go to run.sh)
  key NAME[:ms] ...      press keys (ret up down left right m p s spc f ...)   wait:SEC pauses
  shot FILE.png          LCD picture
  sh 'COMMAND' [SEC]     run a command on the camera's root console
  hmp 'COMMAND'          QEMU monitor command
  mem PA LEN [FILE]      read physical memory
  quit"""
import sys, os, json, socket, time, subprocess, re, uuid, hashlib, select
SP = "/Users/jovanxin/a7iii-lab"
args = sys.argv[1:]
RUN = "r1"
if args[:1] == ["-r"]: RUN = args[1]; args = args[2:]
R = f"{SP}/emu/{RUN}"; Q = f"{R}/q.sock"; S = f"{R}/s.sock"

class Qmp:
    def __init__(s, t=30):
        for i in range(60):                                  # one client at a time: wait for the previous one to let go
            s.k = socket.socket(socket.AF_UNIX); s.k.settimeout(t)
            try: s.k.connect(Q); break
            except (ConnectionRefusedError, FileNotFoundError):
                s.k.close(); time.sleep(0.25)
        else: raise SystemExit("the emulator is not running")
        s.f = s.k.makefile("rw"); s.rd(); s("qmp_capabilities")
    def rd(s):
        while True:
            l = s.f.readline()
            if not l: raise SystemExit("emulator closed the connection")
            d = json.loads(l)
            if "event" not in d: return d
    def __call__(s, ex, **a):
        s.f.write(json.dumps({"execute": ex, **({"arguments": a} if a else {})}) + "\n"); s.f.flush(); d = s.rd()
        if "error" in d: raise SystemExit("QMP error: " + d["error"]["desc"])
        return d["return"]
    def hmp(s, c): return s("human-monitor-command", **{"command-line": c})
    def close(s):                                            # the makefile object keeps the socket open, so close both
        try: s.f.close()
        except OSError: pass
        s.k.close()

def shot(dst, q=None):
    """LCD picture as PNG (this QEMU build has no libpng, so convert its PPM here)."""
    import zlib, struct
    t = f"{R}/shot.ppm"; (q or Qmp())("screendump", filename=t); b = open(t, "rb").read()
    m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", b); w, h = int(m[1]), int(m[2]); d = b[m.end():]
    raw = b"".join(b"\0" + d[y*w*3:(y+1)*w*3] for y in range(h))
    ch = lambda n, x: struct.pack(">I", len(x)) + n + x + struct.pack(">I", zlib.crc32(n + x))
    open(dst, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 6)) + ch(b"IEND", b""))
    return w, h, d

def step(keys, tmax=25, save=None):
    """Press keys one by one; after each, wait until the LCD changed and then stood still for a second."""
    q = Qmp()
    for i, x in enumerate(keys):
        n, _, ms = x.partition(":")
        if n == "wait": time.sleep(float(ms)); continue
        f = f"{R}/st_{i:02d}.png"; a = shot(f, q)[2]
        q("send-key", keys=[{"type": "qcode", "data": y} for y in n.split("+")], **{"hold-time": int(ms or 300)})
        t0 = time.time(); last = a; still = 0.0
        while time.time() - t0 < tmax:
            time.sleep(0.4); b = shot(f, q)[2]
            still = still + 0.4 if b == last else 0.0; last = b
            if b != a and still >= 1.2: break
        print(f"{n}: {'changed' if last != a else 'NO CHANGE'} after {time.time()-t0:.1f}s -> {f}")

def sheet(out, files, cols=3):
    """Contact sheet of screenshots at half size."""
    import zlib, struct, numpy as np
    ims = []
    for f in files:
        b = open(f, "rb").read(); w, h = struct.unpack(">II", b[16:24]); i = b.index(b"IDAT"); n = struct.unpack(">I", b[i-4:i])[0]
        r = np.frombuffer(zlib.decompress(b[i+4:i+4+n]), np.uint8).reshape(h, w*3+1)[:, 1:].reshape(h, w, 3)
        ims.append(((r[0::2, 0::2].astype(int) + r[1::2, 0::2] + r[0::2, 1::2] + r[1::2, 1::2]) // 4).astype(np.uint8))
    h, w = ims[0].shape[:2]; rows = -(-len(ims) // cols); s = np.full((rows*(h+6), cols*(w+6), 3), 90, np.uint8)
    for k, im in enumerate(ims): y, x = divmod(k, cols); s[y*(h+6):y*(h+6)+h, x*(w+6):x*(w+6)+w] = im
    ch = lambda n, x: struct.pack(">I", len(x)) + n + x + struct.pack(">I", zlib.crc32(n + x))
    raw = b"".join(b"\0" + s[y].tobytes() for y in range(s.shape[0]))
    open(out, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", s.shape[1], s.shape[0], 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 6)) + ch(b"IEND", b""))

def fnv(b):
    h = 0x811C9DC5
    for x in b: h = ((h ^ x) * 0x01000193) & 0xFFFFFFFF
    return h

def put(src, dst):
    """Copy a host file into the running camera through the shared window."""
    import struct, mmap
    b = open(src, "rb").read(); assert len(b) <= (16 << 20) - 4096
    with open(f"{R}/hostwin.bin", "r+b") as f:
        m = mmap.mmap(f.fileno(), 0); m[0x1000:0x1000+len(b)] = b; m[0:16] = struct.pack("<IIII", 0x4E495748, 1, len(b), fnv(b)); m.flush(); m.close()
    o, rc = sh(f"/setting/HWGET.BIN {dst}", 60); print(f"put {os.path.basename(src)} -> {dst}: {o.strip()} rc={rc}")
    if rc: raise SystemExit("transfer failed")

def mean(d): return sum(d[::97]) / len(d[::97])

def menu_up(q):
    """Press MENU until the menu (mostly black) replaces the live picture."""
    for _ in range(5):
        if mean(shot(f"{R}/m.png", q)[2]) < 60: return
        q("send-key", keys=[{"type": "qcode", "data": "m"}], **{"hold-time": 250}); time.sleep(3.5)
    raise SystemExit("the menu does not open")

def setup(tag="ready"):
    """First-boot questions, then power save to 30 minutes, then a snapshot called ready."""
    ref = None
    for _ in range(200):                                    # wait for the Language page: a still screen with orange on it
        try: w, h, d = shot(f"{R}/lang.png")
        except (OSError, SystemExit): time.sleep(1); continue
        i = (100 * w + 100) * 3; px = d[i:i+3]
        if px[0] > 120 and px[2] < 60 and d == ref: break
        ref = d; time.sleep(1)
    else: raise SystemExit("the Language page never came")
    print("language page up", flush=True); time.sleep(1)
    step("ret:600 ret:600 ret:600 ret:600 down:200 ret:300 ret:300 down:200 down:200 ret:300 ret:300 down:200 ret:300".split())
    q = Qmp()
    for _ in range(30):                                     # wait for the live picture
        if mean(shot(f"{R}/m.png", q)[2]) > 90: break
        time.sleep(1)
    else: raise SystemExit("no live picture after the wizard")
    time.sleep(2); q.close(); power30(tag)

SETUP2, MIN30 = "70470157861e497f", "fa4cbb62bd87b4c4"        # hashes of the page title "Setup2" and of the chosen value "30 Min"
def part(d, w, x0, y0, x1, y1): return hashlib.sha256(b"".join(d[(y*w+x0)*3:(y*w+x1)*3] for y in range(y0, y1))).hexdigest()[:16]

def power30(tag="ready"):
    """Power save to 30 minutes, back to shooting, snapshot. Goes by what the screen shows: the menu reopens on its last page, and
    the camera closes it once by itself a few seconds after the first boot."""
    for _ in range(90):
        q = Qmp(); menu_up(q); q.close(); w, h, d = shot(f"{R}/pwr.png")
        if part(d, w, 0, 66, 640, 122) != SETUP2: step(["left:200"]); continue
        if part(d, w, 470, 186, 630, 216) == MIN30: break
        r, g, b = d[(200*w+20)*3:][:3]                        # orange = the cursor is on the second line, Pwr Save Start Time
        step("ret:250 up:200 up:200 up:200 ret:250 up:200 ret:250".split() if r > 90 and b < 60 else ["down:200"])
    else: raise SystemExit("power save page not found, see pwr.png")
    print("power save is 30 min"); step(["m:250"]); time.sleep(1); q = Qmp(600)
    if mean(shot(f"{R}/ready.png", q)[2]) < 90: raise SystemExit("not at the shooting screen, see ready.png")
    q.hmp("savevm " + tag); print(q.hmp("info snapshots"))

def card(img=None):
    """Put a blank 4 GB card into slot 1 of the running camera (started with SD_SLOT=empty)."""
    dst = f"{SP}/emu/card_{RUN}.img"
    if not os.path.exists(dst): subprocess.run(["cp", "-c", img or f"{SP}/emu/card0.img", dst], check=True)
    q = Qmp(60)
    q("blockdev-add", **{"driver": "raw", "node-name": "card", "file": {"driver": "file", "filename": dst}})
    dev = [d for d in q("query-block") if d["device"] == "a6400-sd"][0]["qdev"]
    q("blockdev-insert-medium", id=dev, **{"node-name": "card"}); print("card in:", dst)

def load(pack, wait=170):
    """Install a mod pack the way the USB loader does: libJit.so runs once, then the archive is handed over."""
    t0 = time.time()
    put(f"{pack}/libJit.so", "/tmp_network/libJit.so")
    print(sh("LD_PRELOAD=/tmp_network/libJit.so /bin/busybox true; rm -f /tmp_network/libJit.so; sleep 2; ls /tmp_bt/mlv2")[0].strip())
    put(f"{pack}/MLV2.TAR", "/tmp_bt/mlv2/p000"); sh("echo ok > /tmp_bt/mlv2/usb_ready")
    while time.time() - t0 < wait:
        o, _ = sh("cat /tmp_bt/mlv2/receipt", 30)
        if re.search("A7M3_RAM_(USB_DONE|LOCKED|REFUSED|GUARD_REFUSED|USB_TIMEOUT|BAD|LOW)|VERIFY_FAILED", o): break
        time.sleep(3)
    print(o); print(f"{time.time()-t0:.0f} s")

def boot(kv):
    os.makedirs(R, exist_ok=True)
    if not os.path.exists(f"{R}/hostwin.bin"): open(f"{R}/hostwin.bin", "wb").truncate(16 << 20)
    env = dict(os.environ, RECIPE="ilce_7m3", A6400_PACKAGED_DATA_DIR=f"{SP}/emu/data", A6400_QEMU_DIR=f"{SP}/qemu",
               RUN_DIR=R, SERIAL=f"unix:{S},server=on,wait=off", NFC_RFDET_IDLE="1",
               HOSTWIN=f"{R}/hostwin.bin", SETTING_FILES=f"{SP}/emu/bin/hostwin_get:HWGET.BIN", EMOUNT_LENS="fe50f18")
    env["PATH"] = f"{SP}/re_venv/bin:" + env["PATH"]
    extra = f"-icount shift=0,sleep=on -qmp unix:{Q},server=on,wait=off"
    for a in kv:
        k, v = a.split("=", 1)
        if k == "loadvm": env["LOADVM"] = v
        elif k == "overlay": env["SNAPSHOT_OVERLAY"] = v
        elif k == "extra": extra += " " + v
        else: env[k] = v
    env["QEMU_EXTRA"] = extra
    for x in (S, Q):      # the camera that ran here before may still be ending: nobody may reach its sockets any more (its waiting line never says that it is gone: a console that is dead for good)
        try: os.unlink(x)
        except FileNotFoundError: pass
    log = open(f"{R}/qemu.log", "ab")
    p = subprocess.Popen(["nice", "-n", "5", "bash", f"{SP}/ext/bionz_alex/emulators/qemu-a6400/run.sh"], env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    open(f"{R}/pid", "w").write(str(p.pid)); print("pid", p.pid)
    # keep a copy of everything the camera prints on its console
    subprocess.Popen([sys.executable, __file__, "-r", RUN, "_serial"], stdin=subprocess.DEVNULL, stdout=open(f"{R}/serial.err", "ab"), stderr=subprocess.STDOUT, start_new_session=True)

def serial_hub():
    """Owns the console socket: appends output to serial.log, sends lines dropped in cmd/ one at a time."""
    for _ in range(3000):      # ten minutes: on a busy Mac the camera's program starts late. (With 60 s it went on with a socket that was never connected: a console that is dead for good)
        try: k = socket.socket(socket.AF_UNIX); k.connect(S); break
        except OSError: k.close(); time.sleep(0.2)
    else: raise SystemExit("no camera to connect to")
    k.settimeout(0.1); os.makedirs(f"{R}/cmd", exist_ok=True); out = open(f"{R}/serial.log", "ab", buffering=0)
    def push(b):   # a busy camera may take its time to accept a line: keep reading meanwhile and never give up
        while b:
            r, w, _ = select.select([k], [k], [], 1)
            if r:
                d = k.recv(65536)
                if not d: raise OSError("closed")
                out.write(d)
            if w:
                try: b = b[k.send(b):]
                except socket.timeout: pass
    while True:
        try:
            d = k.recv(65536)
            if not d: return
            out.write(d)
        except socket.timeout: pass
        except OSError: return
        for n in sorted(os.listdir(f"{R}/cmd")):
            if n.endswith(".sh"):
                t = open(f"{R}/cmd/{n}", "rb").read(); os.unlink(f"{R}/cmd/{n}")
                try:
                    for i in range(0, len(t), 48): push(t[i:i+48]); time.sleep(0.03)
                except OSError: return

def sh(cmd, t=60):
    os.makedirs(f"{R}/cmd", exist_ok=True); u = uuid.uuid4().hex[:8]; log = f"{R}/serial.log"
    pos = os.path.getsize(log) if os.path.exists(log) else 0
    n = f"{R}/cmd/{time.time():.3f}"
    open(n + ".tmp", "w").write(f"echo B''EG{u}; {cmd}; echo E''ND{u} $?\n"); os.rename(n + ".tmp", n + ".sh")
    end = time.time() + t
    while time.time() < end:
        with open(log, "rb") as f: f.seek(pos); b = f.read().decode("latin1").replace("\r", "")
        m = re.search(f"BEG{u}\n(.*?)END{u} (\\d+)", b, re.S)
        if m: return "".join(l for l in m.group(1).splitlines(True) if "AL_EMMC_SEQ" not in l), int(m.group(2))
        time.sleep(0.15)
    return "(no answer) " + b[-600:], -1

if __name__ == "__main__":
    c, a = (args[0], args[1:]) if args else ("help", [])
    if c == "boot": boot(a)
    elif c == "_serial": serial_hub()
    elif c == "key":
        q = Qmp()
        for x in a:
            n, _, ms = x.partition(":")
            if n == "wait": time.sleep(float(ms)); continue
            keys = [{"type": "qcode", "data": y} for y in n.split("+")]
            q("send-key", keys=keys, **{"hold-time": int(ms or 200)}); time.sleep(max(1.2, int(ms or 200) / 1000 + 1.0))
    elif c == "shot": shot(a[0]); print(a[0])
    elif c == "step": step(a)
    elif c == "put": put(*a)
    elif c == "card": card(*a)
    elif c == "setup": setup()
    elif c == "power30": power30()
    elif c == "load": load(a[0])
    elif c == "sheet": sheet(a[0], a[1:]); print(a[0])
    elif c == "sh":
        o, rc = sh(a[0], float(a[1]) if len(a) > 1 else 60); print(o, end="" if o.endswith("\n") else "\n"); print("exit", rc); sys.exit(0 if rc == 0 else 1)
    elif c == "hmp": print(Qmp(600).hmp(a[0]))
    elif c == "mem":
        f = a[2] if len(a) > 2 else f"{R}/mem.bin"; Qmp()("pmemsave", val=int(a[0], 0), size=int(a[1], 0), filename=os.path.abspath(f))
        if len(a) < 3: print(open(f, "rb").read().hex(" ", 4))
    elif c == "lens":
        q = Qmp(); g = lambda n: q("qom-get", path="/machine/cxd90045-emount-lens", property=n)
        print({n: g(n) for n in "lens-model lens-attached focus-position focus-target aperture-f100 bl-packets-tx bl-packets-rx".split()})
    elif c == "quit":     # and wait until it is really gone: its disk file is copied right after this
        Qmp()("quit"); pid = int(open(f"{R}/pid").read())
        for _ in range(150):
            try: os.kill(pid, 0)
            except OSError: break
            time.sleep(0.2)
        else: print(f"the camera's program {pid} is still running")
    else: print(__doc__)
