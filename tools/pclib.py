"""pclib.py : the Pre-Capture mod in a virtual camera. PC(run) is the tester's Cam (tools/soak.py) plus the mod's own state.

  c = PC("pre"); c.load("pc0"); c.st()            -> dict of the numbers in struct pc_state
  c.watch(sec, "s:3000")                          -> presses keys without waiting, prints every change of the state in the camera's time
  c.down("s"), c.up("s")                          -> hold and let go a key (s = half press, spc = full press)
"""
import os, struct, sys, time
L = "/Users/jovanxin/a7iii-lab"
sys.path[:0] = [L + "/tools", L + "/dev/src/pre_capture"]
os.environ.setdefault("FW_LIB", L + "/fw404/lib")
if os.path.exists(L + "/t/build_pre/PreCapture.mod"): os.environ.setdefault("MOD_PATH", L + "/t/build_pre/PreCapture.mod")   # the build this camera runs
from soak import Cam                                                     # noqa: E402
_argv, sys.argv = sys.argv, ["x"]
import test_pre_capture_unicorn as T                                     # noqa: E402
sys.argv = _argv

SHOW = "phase limit held got ends saved late lost failed told starts fails busy half full fire run left locks".split()
PHASE = {0: "off", 1: "HOLD", 2: "AFTER", 3: "DROP"}


class PC(Cam):
    name = "Pre-Capture"

    def base(self):
        r = self.mods()[self.name]
        return r["addr"]

    def reset_marks(self):
        super().reset_marks()
        self._st = None

    def st(self):
        if self._st is None:
            self._st = self.base() + ((len(T.MODF["code"]) + 3) & ~3)
        n = T.F["ph"] if "ph" in T.F else T.STATE
        b = self.rd(self._st, n)
        d = {k: struct.unpack_from("<I", b, o)[0] for k, o in T.F.items() if o + 4 <= n and k not in ("cfg", "text", "ph")}
        d["cfg"] = list(b[T.F["cfg"]:T.F["cfg"] + 4])
        t = b[T.F["text"]:T.F["text"] + 44]
        d["text"] = t.split(b"\0")[0].decode("latin1")
        return d

    def photos(self):
        """The records of photos that are not free: (id, FREE/HELD/DOOMED, has)."""
        n = T.STATE - T.F["ph"]; b = self.rd(self._st + T.F["ph"], n); sz = n // 96; out = []
        for i in range(96):
            pid, t, used, has = struct.unpack_from("<IIBB", b, i * sz)
            if used: out.append((pid, {1: "held", 2: "doomed"}.get(used, used), has, t))
        return sorted(out)

    # keys that stay down
    def _ev(self, k, down):
        self.q("input-send-event", events=[{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": k}}}])
        self.keylog.write(f"{time.time()-self.t0:.2f} {self.gt():.2f} {k} {'down' if down else 'up'}\n")

    def down(self, k): self._ev(k, True)
    def up(self, k): self._ev(k, False)

    def line(self, d):
        return " ".join(f"{k}={PHASE.get(d[k], d[k]) if k == 'phase' else d[k]}" for k in SHOW) + f" | {d['text']}"

    def watch(self, sec, t0=None, last=None, until=None, dt=0.0):
        """Print each change of the state for `sec` camera seconds. Returns the last state."""
        a = self.gt(); t0 = a if t0 is None else t0; h = time.time()
        while self.gt() - a < sec and time.time() - h < 30 + sec * 30:
            d = self.st(); key = {k: d[k] for k in SHOW}; key["text"] = d["text"]
            if key != last:
                ch = SHOW if last is None else [k for k in SHOW if key[k] != last[k]]
                print(f"{self.gt()-t0:7.2f}  " + " ".join(f"{k}={PHASE.get(d[k], d[k]) if k == 'phase' else d[k]}" for k in ch) + (f"  | {d['text']}" if last is None or key["text"] != last["text"] else ""), flush=True)
                last = key
            if until and until(d): break
            if dt: self.wait(dt)
        return d

    def pclog(self):
        return self.sh("cat /tmp_bt/mods/pre_capture.log", 20)


def _load(self, tag="loaded"):
    """Like Cam.load, but the card stays in (its file holds the same snapshots)."""
    r = self.hmp(f"loadvm {tag}")
    if r.strip(): raise RuntimeError("loadvm: " + r.strip())
    self.hmp("cont"); self.keylog.write(f"# {time.time()-self.t0:.1f} loadvm {tag}\n"); time.sleep(0.2)
    self.reset_marks(); self.pid = self.sh("/bin/busybox pidof im.elf").split()


PC.load = _load
