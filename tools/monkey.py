#!/usr/bin/env python3
"""Random keys on a virtual camera for hours, with nobody watching.
  monkey.py RUN HOURS|HH:MM SEED [--from SNAPSHOT] [--mods all|new|none]    HH:MM = stop at that time. Uses the place RUN already has, never takes another, never
                                                                      starts the camera again, and leaves it paused at SNAPSHOT (a state with every mod OFF; names
                                                                      that start with "card" have a memory card in). To end it early: touch t/soak/monkey/stop
  ... --take [--pack FOLDER]                                          only with this: take a place from cam.sh, restart a dead camera, give the place back at the end
  monkey.py RUN --replay FOLDER [--none]                              repeat one finding (--none: same keys, every mod OFF)
Each round: snapshot, a random allowed mix of mods ON (random options), 100 to 220 random keys (in bursts and slowly), everything OFF, stock bytes and
screen compared (Sony's code, the camera core, pointer tables). The round's number and SEED give the same mix and the same keys again.
A fault: t/soak/monkey/<seed>_<round>/ (picture, console, logs, keys with camera times, mix), then one repeat with the same keys, then the same keys with no
mod ON (so that a limit of the emulator is not called a mod fault), then the next round. One line per fault in t/soak/monkey/findings.jsonl, one line a
minute in t/soak/monkey/<seed>.log. Ends by itself after HOURS."""
import glob, json, os, random, re, subprocess, sys, time, traceback
L = "/Users/jovanxin/a7iii-lab"; sys.path.insert(0, L + "/tools")
ARGV = sys.argv[1:]
import numpy as np
from soak import Cam, Crash, OUT
import pickle

MK = OUT + "/monkey"; os.makedirs(MK, exist_ok=True)
FLAG = {a: (ARGV[i + 1] if i + 1 < len(ARGV) else "") for i, a in enumerate(ARGV) if a.startswith("--")}
RUN = ARGV[0] if ARGV else ""
TAKE = "--take" in FLAG; START = FLAG.get("--from", "mk_off"); STOP = MK + "/stop"
PACK = FLAG.get("--pack", L + "/dev/experimental/t_test2")
NEW = ("Shot Lab", "Frame Lab", "Focus Lab", "Expo Lab", "Multi Shot", "Pre-Capture")
EXCL = [("6K 24p/30p", "Open Gate 3:2"), ("Open Gate 3:2", "Face Track 120p"), ("6K 24p/30p", "Pro 422 Advanced"), ("Film Sims 3D", "Recipe Lab"),
        ("Film Sims 3D", "Arri Curves")]
WEIGHT = {"up": 9, "down": 9, "left": 8, "right": 9, "ret": 10, "m": 9, "p": 3, "f": 5, "s": 9, "spc": 4, "s+spc": 3, "r": 3, "delete": 2, "a": 2, "b": 1,
          "bracket_left": 4, "bracket_right": 4, "equal": 2, "minus": 2, "1": 1, "2": 1, "3": 1, "5": 3, "6": 1, "7": 1, "8": 2, "9": 1, "0": 1}            # no power switch: the virtual camera stays black after it (seen 24 Dec), key 4 (S&Q) stops its core
for _k in FLAG.get("--no", "").split(","): WEIGHT.pop(_k, None)      # --no p,6,7 : without Playback and MR1/MR2, which stop the virtual camera also without mods (24 Dec 16:40)
NAMES, WT = list(WEIGHT), list(WEIGHT.values())


class Over(BaseException):
    pass


class Mon(Cam):
    end = None; rec = None; t_rec = 0.0; beat_at = 0.0; info = ""; nkeys = 0; faults = 0; rounds = 0; log = None

    def key(self, k, hold=120, gap=0.25):
        if self.end and (time.time() > self.end or os.path.exists(STOP)): raise Over()
        if self.rec is not None: self.rec.append([round(self.gt() - self.t_rec, 2), k, hold])
        self.nkeys += 1; self.beat()
        return super().key(k, hold, gap)

    def beat(self, force=False):
        if self.log and (force or time.time() - self.beat_at > 60):
            self.beat_at = time.time()
            self.log.write(f"{time.strftime('%d %b %H:%M:%S')} round {self.rounds} keys {self.nkeys} faults {self.faults} watchdog {self.wdt()} | {self.info}\n")

    # ---- what must be stock again (soak.py: stock)
    def learn(self):
        """Reference = START with every mod OFF; what changes by itself through dial, menu, playback and pictures is left out."""
        self.load(START); self.REFFILE = f = f"{MK}/ref_{self.run}_{START}.pkl"
        key = [l.split() for l in self.hmp("info snapshots").splitlines() if START in l.split()][:1]
        if os.path.exists(f):
            self.REF = pickle.load(open(f, "rb"))
            if self.REF.get("key") == key: self.lib_sums(); return
        self.ref_learn(); self.REF["key"] = key
        for ks in ("s:500 wait:1", "5 wait:3", "r:200 wait:2 ret wait:1", "8 wait:3", "s+spc:300 wait:20", "m wait:1.5 m wait:1", "p wait:2 s:300 wait:2", "7 wait:3", "1 wait:3", "a:300 equal wait:1 minus wait:1"):
            self.keys(ks); self.ref_unlearn()
        pickle.dump(self.REF, open(f, "wb"))
        for i in (1, 2, 3, 4):                                       # settings that random keys change; the virtual camera's own black picture (Playback after Movie) only ends that round
            try: one(self, [], {}, random.Random(f"learn:{i}"), f"learning round {i}, no mods")
            except Crash as e: print(f"learning round {i}, no mods: {str(e)[:120]}", flush=True)

    # ---- checks
    def quick(self, what, deep=False):
        b = self.health(deep)
        if b: self.dump(what); raise Crash(f"{what}: {b[:4]}")
        if self.kind(self.pic()) == "black":
            self.wait(4)
            if self.kind(self.pic()) == "black": super().key("s", 300, 3.0)
            if self.kind(self.pic()) == "black":
                self.wait(5)
                if self.kind(self.pic()) == "black": raise Crash(f"{what}: black picture")


def compatible(mix, n): return all(not ({n, m} == set(e)) for m in mix for e in EXCL)


def plan(seed, n, which, mods):
    """Mix and options of round n, always the same for the same seed."""
    rnd = random.Random(f"{seed}:{n}"); names = [m for m in mods if which != "new" or m in NEW]
    if which == "none" or n % 8 == 0: return rnd, [], {}
    rnd.shuffle(names); k = len(names) if n == 1 else rnd.randint(1, min(9, len(names))); mix = []
    for m in names:
        if len(mix) < k and (compatible(mix, m) or rnd.random() < 0.1): mix.append(m)
    opts = {}
    for m in mix:
        it = mods[m]["items"]
        if it and rnd.random() < 0.6:
            i = rnd.randrange(len(it)); opts[m] = [i, rnd.randrange(len(it[i]["opts"])), rnd.random() < 0.5]
    return rnd, mix, opts


def burst(rnd):
    """5 to 20 keys: [key, hold ms, gap s]"""
    fast = rnd.random() < 0.5; out = []
    for _ in range(rnd.randint(5, 20)):
        k = rnd.choices(NAMES, WT)[0]
        hold = rnd.choice((60, 100, 150)) if fast else rnd.choice((100, 200, 400, 900))
        if k in ("s", "s+spc", "spc"): hold = rnd.choice((150, 300, 800, 2000))
        out.append([k, hold, rnd.uniform(0.02, 0.2) if fast else rnd.uniform(0.3, 2.0)])
        if k == "power": out.append(["wait", 0, rnd.uniform(1, 6)]); out.append(["power", 200, 6.0])
        if k == "r" and rnd.random() < 0.6: out.append(["ret", 120, 0.6])
    return out


def home(c):
    """Shooting picture with the dial on P."""
    for i in range(3):
        try: c.live(); break
        except Crash:
            if i == 2: raise
            c.keys("p:150 wait:1 s:400 wait:1 ret wait:1")
    c.key("1", 120, 3.0); c.live()


def one(c, mix, opts, keys, label):
    """One round. keys: a random.Random (new keys) or a list [t, key, hold] (a repeat). Returns notes; raises Crash."""
    note = {}; c.rec = None; c.load(START); c.info = f"{label}: switching {len(mix)} mods ON"; c.beat(True)
    for m in mix:
        o = opts.get(m)
        if o and o[2]: c.option(m, o[0], o[1])
        r, l = c.switch(m, True)
        if r["invalid"]: note.setdefault("refused", []).append(m)
        if o and not o[2]: c.option(m, o[0], o[1])
        c.quick(f"after {m} ON")
    c.live(); t = c.gt(); c.key("m", 120, 0); c.until(lambda: c.is_menu(c.pic()), 6); note["menu opens in s"] = round(c.gt() - t, 2)
    c.live(); c.quick("mix ON", True); c.info = f"{label}: {', '.join(mix) or 'no mods'}"; c.beat(True)
    c.t_rec = c.gt(); c.rec = []; k = 0
    if isinstance(keys, random.Random):
        want = keys.randint(100, 220)
        while k < want:
            for q, h, g in burst(keys):
                if q == "wait": c.wait(g)
                else: c.key(q, h, g); k += 1
            c.quick(f"after key {k}", k % 3 == 0)
            if keys.random() < 0.25: c.live()
    else:
        for t, q, h in keys:
            while c.gt() - c.t_rec < t: time.sleep(0.02)
            c.key(q, h, 0); k += 1
            if k % 12 == 0: c.quick(f"after key {k}", k % 36 == 0)
    c.wait(2); c.quick("after the last key", True); note["keys"] = k; c.note = note
    c.info = f"{label}: everything OFF"; home(c)
    for m, r in c.mods().items():
        if r["enabled"] or r["invalid"]:
            c.switch(m, False); c.quick(f"after {m} OFF")
            if c.mods()[m]["enabled"]: c.switch(m, False)
    home(c); c.wait(1.5); a = c.steady(2.0); c.keys("m wait:1.2 m wait:1.2"); c.live(); c.wait(0.5); n, box = c.differs(a, c.steady(2.0)); note["picture changed by a repaint"] = [n, box]
    st = c.stock(loose=True, used=mix); c.left = st
    if st and mix: raise Crash(f"after all OFF not stock: {json.dumps(st)[:900]}")
    if st: note["changes without mods too"] = st; c.ref_unlearn(); pickle.dump(c.REF, open(c.REFFILE, "wb"))
    c.quick("end of the round", True)
    return note


def prepare(c):
    if START not in c.hmp("info snapshots"):
        if START != "mk_off": raise SystemExit(f"no snapshot {START}")
        c.load("loaded"); c.wait(2)
        for m, r in c.mods().items():
            if r["enabled"]: c.switch(m, False)
        c.page(2, 1, 2); c.key("ret", 120, 1.2); c.key("up", 110, 0.6); c.key("ret", 120, 1.5); c.pic(MK + "/format.png")      # XAVC S 4K, 24p: Open Gate needs it
        c.live(); c.key("s", 400, 1.5); c.save("mk_off"); c.pic(MK + "/off.png")
    c.load(START); c.live(); mods = c.mods()
    if any(r["enabled"] for r in mods.values()): raise SystemExit(f"snapshot {START} has mods ON")
    c.learn(); return mods


def revive(log):
    """New camera in the same place of cam.sh (only with --take: a restart deletes the snapshots)."""
    if not TAKE:
        log.write(f"{time.strftime('%d %b %H:%M:%S')} the camera does not react any more; not started again (no --take)\n"); raise SystemExit("camera dead")
    for i in range(6):
        log.write(f"{time.strftime('%d %b %H:%M:%S')} starting the camera again\n")
        try:
            subprocess.run(["zsh", L + "/tools/cam.sh", "reload", RUN, PACK], stdout=log, stderr=subprocess.STDOUT, timeout=900)
            c = Mon(RUN, f"monkey_{RUN}", quiet=True); return c, prepare(c)
        except Over: raise
        except BaseException as e: log.write(f"  {type(e).__name__}: {str(e)[:200]}\n"); time.sleep(20)
    raise SystemExit("the camera does not start any more")


def keep(c, d, text, mix, opts):
    """Everything about a fault, while the camera is still in that state."""
    os.makedirs(d, exist_ok=True); rec = list(c.rec or [])
    json.dump({"fault": text, "at": time.strftime("%Y-%m-%d %H:%M:%S"), "mix": mix, "opts": opts, "keys": rec}, open(d + "/finding.json", "w"))
    open(d + "/keys.txt", "w").write("camera seconds, key, held ms (last 200)\n" + "\n".join(f"{t:8.2f} {k} {h}" for t, k, h in rec[-200:]) + "\n")
    try: c.pic(d + "/picture.png")
    except BaseException: pass
    try:
        with open(f"{c.R}/serial.log", "rb") as f: f.seek(c.serial_pos); t = f.read().decode("latin1").replace("\r", "")
        open(d + "/console.txt", "w").write(t[-400000:])
    except BaseException: pass
    try: open(d + "/logs.txt", "w").write("\n\n".join(f"== {n}\n{t}" for n, t in c.logs().items()))
    except BaseException: pass
    return rec


def short(t): return re.sub(r"\b[0-9a-f]{8}(\+\d+)?\b|\d+", "#", t)[:160]


def main():
    seed = ARGV[2]; which = FLAG.get("--mods", "all"); log = open(f"{MK}/{seed}.log", "a", buffering=1)
    if ":" in ARGV[1]:
        t = time.localtime(); h, m = map(int, ARGV[1].split(":")); end = time.time() + ((h * 60 + m) - (t.tm_hour * 60 + t.tm_min)) % 1440 * 60 - t.tm_sec
    else: end = time.time() + float(ARGV[1]) * 3600
    seen = {}; mine = any(open(o).read().split(" ")[0] == RUN for o in glob.glob(L + "/emu/slots/*/owner"))
    if not mine and not TAKE: raise SystemExit(f"{RUN} has no camera place (cam.sh list); monkey.py takes one only with --take")
    if os.path.exists(STOP): os.unlink(STOP)
    if not mine:
        log.write(f"{time.strftime('%d %b %H:%M:%S')} waiting for a camera\n")
        try: subprocess.run(["zsh", L + "/tools/cam.sh", "take", RUN, PACK], stdout=log, stderr=subprocess.STDOUT, timeout=max(60, end - time.time()))
        except subprocess.TimeoutExpired: log.write("no camera until the end\n"); return
    try: c = Mon(RUN, f"monkey_{RUN}", quiet=True); mods = prepare(c)
    except Exception as e: log.write(f"start: {type(e).__name__} {str(e)[:300]}\n"); c, mods = revive(log)
    log.write(f"{time.strftime('%d %b %H:%M:%S')} start, end {time.strftime('%H:%M', time.localtime(end))}, seed {seed}, mods {which}: {list(mods)}; from {START}; {int(c.REF['core_same'].sum())} of {len(c.REF['core_same'])} pages of the camera core and {sum(int(x.sum()) for x in c.REF['data_same'])} words of the libraries' tables compared\n")
    n = 0
    try:
        while time.time() < end and not os.path.exists(STOP):
            n += 1; rnd, mix, opts = plan(seed, n, which, mods); c.log, c.end, c.rounds = log, end, n; d = f"{MK}/{seed}_{n}"
            try:
                note = one(c, mix, opts, rnd, f"round {n}")
                log.write(f"{time.strftime('%d %b %H:%M:%S')} round {n} ok: {mix} {note}\n"); continue
            except (Crash, RuntimeError, OSError, KeyError, ValueError, TypeError, IndexError) as e:
                text = f"{type(e).__name__}: {str(e)[:500]}"; tb = traceback.format_exc()[-1500:]
            c.faults += 1; f = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "seed": seed, "round": n, "fault": text, "mods": mix, "opts": opts, "folder": d}
            log.write(f"{f['at']} FAULT round {n}: {text[:300]}\n")
            left = getattr(c, "left", None) if "not stock" in text else None; f["left"] = left
            try: rec = keep(c, d, text, mix, opts); open(d + "/trace.txt", "w").write(tb)
            except Exception as e: rec = []; log.write(f"  not kept: {e}\n")
            s = short(text); seen[s] = seen.get(s, 0) + 1
            for name, m2 in (("repeats", mix), ("without mods", [])):
                if seen[s] > 2 or not rec: f[name] = "not tried"; continue            # the same fault was already repeated twice
                try:
                    nt = one(c, m2, opts, rec, f"round {n} again" + ("" if m2 else " without mods")); f[name] = "no"
                    if left and not m2:                                        # words that change with the same keys and no mod are the camera's own
                        own = json.dumps(nt.get("changes without mods too", {})); w = [x for v in left.values() for y in (v.values() if isinstance(v, dict) else [v]) for x in y]
                        rest = [x for x in w if re.match(r"^\w+\+|^[0-9a-f]{8} ", x) and x.split(" ")[0] not in own]; f[name] = f"{'no, but the same words change' if not rest else 'no'}; only with mods: {rest[:12]}"
                except (Crash, RuntimeError, OSError, KeyError, ValueError, TypeError, IndexError) as e: f[name] = ("yes" if short(f"{type(e).__name__}: {e}") == s else "other fault") + f": {str(e)[:200]}"
                log.write(f"  {name}: {f[name][:200]}\n")
                try: c.pic(f"{d}/{name.replace(' ', '_')}.png")
                except Exception: pass
                if not mix: break
            open(f"{MK}/findings.jsonl", "a").write(json.dumps(f) + "\n")
            try: c.rec = None; c.load(START); c.gt()
            except Exception as e:
                log.write(f"  the snapshot does not load any more: {str(e)[:200]}\n"); fa, nk = c.faults, c.nkeys; c, mods = revive(log); c.faults, c.nkeys = fa, nk
    except Over: pass
    c.end = None; c.rec = None
    try: c.load(START); c.hmp("stop")
    except Exception as e: log.write(f"last load: {e}\n")
    try: c.q.k.close()
    except Exception: pass
    if TAKE: subprocess.run(["zsh", L + "/tools/cam.sh", "free", RUN], stdout=log, stderr=subprocess.STDOUT, timeout=120)
    if os.path.exists(STOP): os.unlink(STOP)
    log.write(f"{time.strftime('%d %b %H:%M:%S')} end: {n} rounds, {c.nkeys} keys, {c.faults} faults\n"); print("end", n, c.nkeys, c.faults)


if __name__ == "__main__":
    if len(ARGV) < 3: print(__doc__); sys.exit(1)
    if ARGV[1] == "--replay":
        F = json.load(open(ARGV[2] + "/finding.json")); c = Mon(RUN, f"monkey_{RUN}"); prepare(c)
        print(one(c, [] if "--none" in FLAG else F["mix"], F["opts"], F["keys"], "replay"))
    else: main()
