# SPDX-License-Identifier: MIT
"""steady-score: how sharp is every photo of a test series, and if it is not sharp, was it movement or focus? Judged from the pictures alone.
Reads only. ARW (uncompressed is best) or JPG of a Sony camera. Files P*.PHM of the mod Photo Motion may be added; on a card it finds them itself.

  steady-score.sh                                 the camera's card in this Mac
  steady-score.sh FOLDER [P*.PHM ...]             a folder, or photos

It takes the photos of the newest day, splits them into series (a pause of 15 s, or another shutter time, shutter type or focal length starts a new one),
looks for photos of the same thing and compares each with the sharpest of them. Blur is given in pixels of the 6000 across, as the length of an even smear.
  sharp 2 or less, slightly soft up to 5, blurred more

  --from N --to N      only file numbers N to N
  --all                every day in the folder
  --compare A B        series A (say, mod OFF) against series B (mod ON): the gain in stops, or "too few photos". Several: --compare 1,2,3 7,8,9
  --csv FILE           one line per photo as well"""
import argparse, math, re, subprocess, sys
from datetime import datetime
from pathlib import Path
import numpy as np
import meta, blur, look

SHARP, SOFT = 2.0, 5.0                                                   # pixels
MOST = 400                                                               # photos in one go: about 2 MB of memory and half a second each
PAUSE = 15.0                                                             # seconds without a photo that end a series
READER = Path(__file__).resolve().parents[2] / "dev/src/photo_motion/photo_motion_read.py"
say = lambda *x: print(*x, flush=True)
sec = lambda t: "%.1f s" % t if t > .45 else "1/%.0f s" % (1 / t)
grade = lambda px: "sharp" if px <= SHARP else "slightly soft" if px <= SOFT else "blurred"
middle = lambda v: float(np.median(v))


# ---- the photos and their series ----
def collect(paths, a):
    """One entry per photo (the raw if there is a raw and a JPG), in the order they were taken."""
    by, seen = {}, 0
    for q in paths:
        q = Path(q).expanduser()
        for p in sorted(q.rglob("*")) if q.is_dir() else [q]:
            if p.suffix.lower() in (".arw", ".jpg", ".jpeg") and not p.name.startswith("."):
                k = (p.parent.name, p.stem.upper())
                if k not in by or p.suffix.lower() == ".arw":
                    by[k] = p
    out = []
    for p in by.values():
        n = re.findall(r"\d+", p.stem)
        n = int(n[-1]) if n else -1
        if (a.lo is not None and n < a.lo) or (a.hi is not None and n > a.hi):
            continue
        try:
            m = meta.read(p, 400000)
        except (OSError, ValueError):
            continue
        if m["time"] and m["taken"] and str(m["model"]).startswith(("ILCE", "ILME", "ZV-", "DSC-")):
            out.append(dress(m, n))
    out.sort(key=lambda m: (m["taken"], m["num"]))
    if out and not a.all and a.lo is None and a.hi is None:
        day = datetime.fromtimestamp(out[-1]["taken"]).date()
        seen = len(out)
        out = [m for m in out if datetime.fromtimestamp(m["taken"]).date() == day]
        seen -= len(out)
    return out, seen


def dress(m, n):
    m["num"], m["name"] = n, m["path"].stem
    m["kind_of"] = "silent" if m["shutter"] and "silent" in m["shutter"] else {"on": "first curtain", "off": "mechanical"}.get(m["efcs"], "shutter type not known")
    return m


def split(ms):
    out = []
    for m in ms:
        p = out[-1][-1] if out else None
        if p is None or m["taken"] - p["taken"] > PAUSE + p["time"] or abs(math.log2(m["time"] / p["time"])) > .15 or m["kind_of"] != p["kind_of"] \
                or abs((m["focal"] or 0) - (p["focal"] or 0)) > .04 * (p["focal"] or 1):
            out.append([])
        out[-1].append(m)
    return out


# ---- what to compare with ----
def open_pic(m):
    """The photo with its small versions kept, so that finding the same thing in it costs no second reading."""
    p = m.get("pic")
    if p is None:
        p = m["pic"] = blur.Pic(m=m)
        P = blur._power(p, 1, blur._places(p, 1, None))
        f, c = (blur.R > .12) & (blur.R < .3), (blur.R > .02) & (blur.R < .06)
        m["detail"] = float(max(P[f].mean() - blur._floor(P, False), 0) / P[c].mean())
        p.level(4)
        m["plain"] = blur_free(p)
    return p


def close_pic(m):
    if m.get("pic") is not None:
        m["pic"].rest()


def blur_free(p):
    """Nothing to see: a wall, black, or sky."""
    x = p.level(4)
    d = x[2:-2:4, 2:-2:4]
    return bool(x.mean() <= 0 or np.abs(np.diff(d, axis=0)).mean() / max(float(x.mean()), 1e-6) < .012)


def zone(m):
    """Where to look: round the focus point, if the camera wrote one down, else the middle."""
    p, y, x = m["pic"], None, None
    t, mk = m["_tiff"], m.get("_maker") or {}
    v = t.val(mk[0x2027]) if t is not None and 0x2027 in mk else None
    if isinstance(v, list) and len(v) == 4 and v[0] > v[1] > 0 and v[2] > 0 and v[3] > 0:
        y, x = v[3] * p.h / v[1], v[2] * p.w / v[0]
    if y is None or not (.08 * p.h < y < .92 * p.h and .05 * p.w < x < .95 * p.w):
        y, x = p.h / 2, p.w / 2
    return y, x, 640


def measure(ref, m, where=None):
    """Blur of photo m against the photo ref, at the place where ref was focused."""
    z = where or ref["zone"]
    mp = blur.align(ref["pic"], m["pic"])
    if mp is None:
        return None, None
    mp = blur.refine(ref["pic"], m["pic"], mp, z[0], z[1])
    v = blur.alike(ref["pic"], m["pic"], mp, z[0], z[1])
    return (blur.smear(ref["pic"], m["pic"], mp, z), mp) if v is None or v > .4 else (None, None)


def partners(ms):
    """Finds the photos that show the same thing and the sharpest of each such heap: m['ref']. Photos without a partner get None."""
    heaps = []
    for m in sorted(ms, key=lambda m: -m["detail"]):
        m["ref"], m["zone"] = None, zone(m)
        if m["plain"]:
            continue
        for h in sorted(heaps, key=lambda h: min(abs(q["taken"] - m["taken"]) for q in h))[:12]:      # the same thing was most likely taken at about the same time
            if abs((h[0]["focal"] or 0) - (m["focal"] or 0)) <= .04 * (m["focal"] or 1) and h[0]["pic"].is_raw == m["pic"].is_raw:
                if blur.align(h[0]["pic"], m["pic"]) is not None:
                    h.append(m)
                    break
        else:
            heaps.append([m])
    for h in heaps:
        best = h[0]
        for _ in range(3):                                               # another one may be sharper than the one with the most detail (noise is detail too)
            low, new = -1.0, None
            for m in h[:7]:
                if m is not best:
                    r, _ = measure(best, m)
                    if r and r["signed"] + r["err"] < low:
                        low, new = r["signed"] + r["err"], m
                    close_pic(m)
            if new is None:
                break
            best = new
        for m in h:
            m["ref"] = best if len(h) > 1 else None
            m["heap"] = h
        close_pic(best)
    return heaps


# ---- one photo ----
upright = lambda m: m.get("orient", 1) in (5, 6, 7, 8)                   # the camera was held upright: left/right on the sensor is up/down in the picture


def which_way(deg):
    return "left/right" if deg < 20 or deg > 160 else "up/down" if 70 < deg < 110 else "slanted /" if deg < 90 else "slanted \\"


def judge(m):
    """Fills m['px'] (blur), m['err'], m['grade'], m['why']; px None = no number."""
    ref, r = m["ref"], None
    m.update(px=None, err=None, grade="can't tell", why="", shift=None, order=None, r=None)
    if m["plain"]:
        m["why"] = "nothing to see in it: too dark or too even"
        return
    if ref is m:                                                         # the yardstick: only its own edges can speak
        w = alone(m)
        m.update(shift=(0.0, 0.0), own=w, order=0.0)
        if w[2] is None:
            m.update(px=0.0, err=.4, grade="sharp")
        else:
            m.update(px=blur.shape(w[2])["total"], grade=w[0] + "?", why=w[1])
            m["err"] = .25 * m["px"]
        return
    if ref is not None:
        r, mp = measure(ref, m)
    if r is None:
        w = alone(m)
        m.update(grade=w[0] + "?" if w[2] is not None else w[0], why=w[1] + " (seen alone)", own=w)
        return
    z = ref["zone"]
    y, x = mp(z[0], z[1])
    own = ref["own"][2]
    if own is not None:                                                  # what the yardstick lacks comes on top, roughly known
        r = dict(blur.shape(r["S"] + own), err=math.hypot(r["err"], .25 * ref["px"]), rough=True)
    m.update(px=r["total"], err=r["err"], shift=(y - z[0], x - z[1]), r=r, order=r["signed"])
    settle(m)


def settle(m):
    """Grade and reason from the numbers."""
    r = m["r"]
    t, e = r["total"], 2 * r["err"]
    lo, hi = grade(max(t - e, 0)), grade(t + e)
    m["grade"], m["why"] = grade(t), ""
    if lo == "sharp" and hi == "blurred":
        m.update(grade="can't tell", why="too dark, noisy or plain (between %.0f and %.0f px)" % (max(t - e, 0), t + e), px=None, order=None)
        return
    if (lo != hi and e > .75) or r.get("rough"):
        m["grade"], m["why"] = grade(t) + "?", "or " + (lo if lo != m["grade"] else hi) if lo != hi else ""
    if t <= SHARP or e > .8 * t:
        return
    parts = nine(m) if not r.get("rough") else []
    q = r["across"] / max(r["length"], .1)
    sharper = [p for p in parts if p["signed"] < -1.5 - p["err"]]
    still = [p for p in parts if p["total"] < max(.35 * t, 1.0)]
    if len(sharper) >= 2 or (len(sharper) == 1 and q > .6):
        w = "missed focus: another part is sharper"
    elif parts and len(still) >= .6 * len(parts):
        w = "only here, the rest is sharp: the thing itself moved, or focus"
    elif q < .45:
        w = "moved " + which_way((r["angle"] + 90 * upright(m)) % 180)
        if e > .45 * t if m["pic"].is_raw else t < 3:                    # there missed focus was called movement in 5 of 16 JPGs with 2 px (test_known.py)
            w += ", or focus: too little blur to be sure"
    elif q > .8:
        w = "no direction: missed focus" + ("" if m["time"] < 1 / 20 else " (rarely: a round shake)")
    else:
        w = "can't tell: focus, or moved in two directions"
    m["why"] = (m["why"] + "; " if m["why"] else "") + w


def nine(m):
    """The same comparison in nine parts of the picture (those with enough to see)."""
    ref, out = m["ref"], []
    mp = blur.align(ref["pic"], m["pic"])
    for i in range(3):
        for j in range(3):
            y, x = ref["pic"].h * (2 * i + 1) / 6, ref["pic"].w * (2 * j + 1) / 6
            if math.hypot(y - ref["zone"][0], x - ref["zone"][1]) < 700:
                continue
            q = blur.smear(ref["pic"], m["pic"], blur.refine(ref["pic"], m["pic"], mp, y, x), (y, x, 200), top=2)
            if q and q["err"] < .35 * max(q["total"], 2.0):
                out.append(q)
    return out


def alone(m):
    """Without a partner: from the photo's own edges."""
    p = m["pic"]
    y, x, _ = m["zone"]
    d = look.T * .8
    q = look.one(p, spots=[(y + a * d, x + b * d) for a in (-1, 0, 1) for b in (-1, 0, 1)])
    return look.words(q, p.is_raw, upright(m))


# ---- files of the recorder ----
LINE = re.compile(r"^  photo (\d+), (\d\d):(\d\d):(\d\d): (time not known|[\d./]+ s) (mechanical or electronic first curtain|electronic first curtain|mechanical|silent): (.*)$")


def recorder(files):
    """What the reader of Photo Motion says about every photo: list of dicts, in the order of the files."""
    if not files:
        return []
    r = subprocess.run([sys.executable, str(READER), "--short", *map(str, files)], capture_output=True, text=True)
    out, name = [], ""
    for l in r.stdout.splitlines():
        h = re.match(r"^(\S.*\.PHM): \d+ photo", l, re.I)
        if h:
            name = h.group(1)
        g = LINE.match(l)
        if g:
            t, txt = g.group(5), g.group(7)
            f = lambda w: (lambda q: float(q.group(1)) if q else None)(re.search(w + r" ([\d.]+) px", txt))
            t = None if t[0] == "t" else (lambda v: 1 / float(v[2:]) if v.startswith("1/") else float(v))(t[:-2])
            out.append(dict(file=name, nr=int(g.group(1)), clock=int(g.group(2)) * 3600 + int(g.group(3)) * 60 + int(g.group(4)), time=t, kind_of=g.group(6).replace("electronic ", ""),
                            stray=f("strayed"), left=f("left over"), off=" and ".join(re.findall(r"([a-z/]+) switched off by the pan detector", txt))))
    if not out:
        say("No photo found in the PHM files" + (": " + (r.stderr.strip().splitlines() or [""])[-1] if r.stderr else "."))
    return out


def in_step(A, B, fits, d):
    """Pairs of two rows that keep their order: [(i, j)], each second of difference costs 1, every one left out 2.5. A, B: seconds; d: how much A's clock is ahead."""
    gap = lambda i, j: abs((A[i] - B[j] - d + 43200) % 86400 - 43200)
    n, m, OUT = len(A), len(B), 2.5
    C, how = np.zeros((n + 1, m + 1)), {}
    C[:, 0], C[0] = np.arange(n + 1) * OUT, np.arange(m + 1) * OUT
    for i in range(n):
        for j in range(m):
            g = gap(i, j)
            c = [(C[i, j] + g if g <= 4 and fits(i, j) else 1e9, 0), (C[i, j + 1] + OUT, 1), (C[i + 1, j] + OUT, 2)]
            C[i + 1, j + 1], how[i, j] = min(c)
    out, i, j = [], n, m
    while i and j:
        w = how[i - 1, j - 1]
        if w == 0:
            out.append((i - 1, j - 1))
        i, j = i - (w != 2), j - (w != 1)
    return out[::-1], float(C[n, m])


def beside(paths, ms):
    """The recorder's files in the same folder, or in the folder MOTION of the same card, saved within a day of the newest photo; and how many others lie there."""
    out = set()
    for q in map(lambda p: Path(p).expanduser().resolve(), paths):
        for d in [q] + [d / "MOTION" for d in (q, *list(q.parents)[:3])]:
            out |= set(d.glob("P*.PHM")) if d.is_dir() else set()
    near = [p for p in out if abs(p.stat().st_mtime - ms[-1]["taken"]) < 86400]
    return sorted(near, key=lambda p: p.name), len(out) - len(near)


def match(ms, rec):
    """Puts m['rec'] on the photos. The two clocks may differ: the difference that fits the whole row best counts. Returns how it was done."""
    for m in ms:
        m["rec"] = None
    if not rec:
        return ""
    day = lambda m: (lambda d: d.hour * 3600 + d.minute * 60 + d.second)(datetime.fromtimestamp(m["taken"]))
    ok = lambda m, r: (r["time"] is None or abs(math.log2(r["time"] / m["time"])) < .3) and (m["kind_of"] in r["kind_of"] or m["kind_of"].startswith("shutter"))
    A, B, votes = [day(m) for m in ms], [r["clock"] for r in rec], {}
    F = {(i, j): ok(m, r) for i, m in enumerate(ms) for j, r in enumerate(rec)}
    for (i, j), v in F.items():
        if v:
            votes[(A[i] - B[j]) % 86400] = votes.get((A[i] - B[j]) % 86400, 0) + 1
    near = lambda d: sum(votes.get((d + i) % 86400, 0) for i in (-1, 0, 1))
    away = lambda d: abs((d + 43200) % 86400 - 43200)
    found = []
    for d in sorted(votes, key=lambda d: (-near(d), away(d)))[:8]:
        P, c = in_step(A, B, lambda i, j: F[i, j], d)
        if P:                                                            # again with the difference of the pairs found
            d += float(np.mean([(A[i] - B[j] - d + 43200) % 86400 - 43200 for i, j in P]))
            P, c = in_step(A, B, lambda i, j: F[i, j], d)
        found.append((round(c), away(d), c, P, d))
    best = min(found, key=lambda f: f[:3], default=None)                 # equally good: the one with the clocks closest together
    if best and len(best[3]) >= max(1, .6 * min(len(ms), len(rec))):
        for i, j in best[3]:
            ms[i]["rec"] = rec[j]
        h, two = (best[4] + 43200) % 86400 - 43200, any(away(f[4] - best[4]) > 5 and f[2] - best[2] < 2.5 for f in found)
        return "%d of %d recorded photos matched by time%s.%s" % (len(best[3]), len(rec), " (the camera's two clocks are %.0f s apart)" % h if abs(h) > 2 else "",
                                                                  " CAREFUL: the times fit in more than one way, so the recorder's numbers may stand beside the wrong photos." if two else "")
    S, G, n = split(ms), {}, 0
    for r in rec:
        G.setdefault(r["file"], []).append(r)
    for f in G.values():                                                 # by order: a series with as many photos, the same shutter times and types
        for s in S:
            if len(s) == len(f) and not s[0]["rec"] and all(ok(m, r) for m, r in zip(s, f)):
                for m, r in zip(s, f):
                    m["rec"], n = r, n + 1
                break
    return "%d of %d recorded photos matched by order (the times did not fit)." % (n, len(rec)) if n else "NONE of the %d recorded photos fits these photos." % len(rec)


# ---- tables ----
def places(v):
    """1 = smallest; None stays None."""
    o = sorted(x for x in v if x is not None)
    return [None if x is None else o.index(x) + 1 for x in v]


def agree(a, b):
    """How alike two orders are: 1 the same, 0 nothing in common, -1 reversed."""
    k = lambda v: np.argsort(np.argsort(v)).astype(float)
    a, b = k(a), k(b)
    return float(np.corrcoef(a, b)[0, 1]) if len(a) > 2 and a.std() and b.std() else 0.0


def head_line(n, s):
    iso, f = [m["iso"] for m in s if m["iso"]], s[0]["focal"] or 0
    t = datetime.fromtimestamp(s[0]["taken"]).strftime("%H:%M:%S")
    x = [m["shift"] for m in s if m["shift"] is not None]
    x = np.array(x) - np.median(x, 0) if len(x) >= 3 else None
    moved = "" if x is None else ", camera stood still between the photos" if np.hypot(*x.T).max() < 6 else ", hand-held"
    return "Series %d, from %s: %d photo%s, %s, %s, %.0f mm, ISO %s%s" % (n, t, len(s), "s" if len(s) > 1 else "", sec(s[0]["time"]), s[0]["kind_of"], f,
                                                                        "%d" % iso[0] if len(set(iso)) == 1 else "%d to %d" % (min(iso), max(iso)) if iso else "?", moved)


def table(n, s):
    say("\n" + head_line(n, s))
    rec = any(m["rec"] for m in s)
    num = [m["order"] for m in s]
    left = rec and all(m["rec"] is None or m["rec"]["left"] is not None for m in s)
    sen = [(m["rec"] or {}).get("left" if left else "stray") for m in s]
    a, b = places([None if q is None else p for p, q in zip(num, sen)] if rec else num), places([None if p is None else q for p, q in zip(num, sen)])
    say("  %-10s %8s  %-14s" % ("photo", "blur", "") + (" %8s  %-9s" % ("sensor", "order") if rec else "") + " why")
    for i, m in enumerate(s):
        t = "  %-10s %8s  %-14s" % (m["name"][-10:], "" if m["px"] is None else "~%.0f px" % m["px"] if (m["r"] or {}).get("rough") or m["ref"] is m and m["why"] else "%.1f px" % m["px"] if m["px"] >= .95 else "under 1", m["grade"])
        if rec:
            t += " %8s  %-9s" % ("%.1f px" % sen[i] if sen[i] is not None else "-", "%s / %s" % (a[i], b[i]) if a[i] and b[i] else "")
        say((t + " " + reason(m, sen[i] if left else None)).rstrip())
    k = {g: sum(m["grade"].startswith(g) for m in s) for g in ("sharp", "slightly soft", "blurred", "no clear blur", "can't tell")}
    known = k["sharp"] + k["slightly soft"] + k["blurred"]
    best = min((m for m in s if m["order"] is not None), key=lambda m: m["order"], default=None)
    say("  " + ("SHARP %d of %d (%d %%), slightly soft %d, blurred %d" % (k["sharp"], known, round(100 * k["sharp"] / known), k["slightly soft"], k["blurred"]) if known else "SHARP: can't tell for any of them")
        + "".join(", %s %d" % (g, k[g]) for g in ("no clear blur", "can't tell") if k[g] and known) + "." + (" Best: %s." % best["name"] if best is not None and len(s) > 1 else ""))
    pair = [(p, q) for p, q in zip(num, sen) if p is not None and q is not None]
    if len(pair) >= 3:
        c, p = agree(*zip(*pair)), [x for x, _ in pair]
        say("  Order: by picture / by sensor (%s). %s" % ("left over against the gyroscope" if left else "how far the sensor strayed; it does not see your own movement or focus",
            "All within 1.5 px: the order means nothing." if max(p) - min(p) < 1.5 else ("They agree." if c > .7 else "They partly agree." if c > .35 else "They do NOT agree.") + (" (Too few photos to prove it.)" if len(pair) < 6 else "")))
    ref = {id(m["ref"]): m["ref"] for m in s if m["ref"] is not None}
    for h in ref.values():
        if h not in s:
            say("  Compared with %s, the sharpest photo of the same thing." % h["name"])
        if h["own"][2] is not None:
            say("  CAREFUL: even the sharpest photo of this thing, %s, looks %s. The numbers are rough." % (h["name"], h["own"][0]))
    for n in sorted({m["pic"].note for m in s if m["pic"].note}):
        say("  CAREFUL: " + n + ".")
    fair = [m for m in s if m["ref"] is not None and m["iso"] and m["ref"]["iso"] and not m["pic"].is_raw and abs(math.log2(m["iso"] / m["ref"]["iso"])) > 1.5]
    if fair:
        say("  CAREFUL: %d JPG(s) with a very different ISO from the photo they are compared with: small blur is uncertain. Raw files would do better." % len(fair))


def reason(m, left):
    """Adds what the recorder knows: when little movement was left over, the blur has another cause."""
    w = m["why"]
    if left is not None and m["px"] is not None and m["px"] > SHARP:
        if m["px"] - 2 * m["err"] > 2 * left + 1.5:
            w += ("; " if w else "") + "NOT the movement: the recorder says %.1f px left over" % left
    if (m["rec"] or {}).get("off"):
        w += ("; " if w else "") + "recorder: %s switched off by the pan detector" % m["rec"]["off"]
    return w


def overview(S):
    say("\nAll series\n   n  shutter   type            photos  sharp   middle  worst")
    for i, s in enumerate(S):
        v = [m["px"] for m in s if m["px"] is not None]
        k = [m for m in s if m["grade"].rstrip("?") in ("sharp", "slightly soft", "blurred")]
        say("  %2d  %-8s  %-14s  %4d    %-6s %s" % (i + 1, sec(s[0]["time"]), s[0]["kind_of"], len(s), "%d/%d" % (sum(m["grade"].startswith("sharp") for m in k), len(k)),
                                                  "%4.1f px %5.1f px" % (middle(v), max(v)) if v else ""))


# ---- two heaps of series against each other ----
T95 = [12.7, 4.3, 3.18, 2.78, 2.57, 2.45, 2.36, 2.31, 2.26, 2.23, 2.2, 2.18, 2.16, 2.14, 2.13, 2.12, 2.11, 2.1, 2.09, 2.09, 2.08, 2.07, 2.07, 2.06, 2.06, 2.06, 2.05, 2.05, 2.05, 2.04]
y_of = lambda px: math.log2(math.hypot(px, .5))                          # below half a pixel nobody sees a difference


def compare(rows):
    """rows: (log2 of the shutter time, 0 = A / 1 = B, y = log2 blur, series). Gain of B in stops, its 95 % range, slope, scatter."""
    t, on, y, bl = (np.array(v, float) for v in zip(*rows))
    t = t - t.mean()
    X = np.c_[np.ones(len(y)), t, on]
    many = len(set(np.round(t, 1))) > 1
    s = max(float(np.std(y - X @ np.linalg.lstsq(X, y, rcond=None)[0])), .15)
    pr = .35 if many else .25                                            # blur grows about as fast as the time; with one time that has to be assumed
    A, Y = np.vstack([X / s, [0, 1 / pr, 0]]), np.r_[y / s, 1 / pr]
    C = np.linalg.inv(A.T @ A)
    a, b, c = C @ (A.T @ Y)
    b = max(b, .4)
    g = -c / b
    e = y - X @ np.array([a, b, c])
    s = float(np.sqrt((e ** 2).sum() / max(len(y) - 3, 1)))
    wide = lambda df: T95[min(df, 30) - 1] if df <= 30 else 1.96
    half = wide(max(len(y) - 3, 1)) * math.sqrt(C[2, 2] * (s / max(s, .15)) ** 2 + g * g * C[1, 1]) / b
    blocks = {}
    for k, o, q in zip(bl, on, e + c * on):
        blocks.setdefault((k, o), []).append(q)
    m = {o: [np.mean(v) for (k, oo), v in blocks.items() if oo == o] for o in (0., 1.)}
    fair = min(len(m[0.]), len(m[1.])) >= 2
    if fair:                                                             # series as the unit: catches tiredness, light, a different stance
        df = len(m[0.]) + len(m[1.]) - 2
        se = math.sqrt((np.var(m[0.], ddof=1) * (len(m[0.]) - 1) + np.var(m[1.], ddof=1) * (len(m[1.]) - 1)) / df * (1 / len(m[0.]) + 1 / len(m[1.])))
        half = max(half, wide(df) * se / b)
    else:                                                                # cannot be seen from one series: a second one could lie 0.3 (in powers of 2) elsewhere
        half = math.hypot(half, 1.96 * .3 * math.sqrt(1 / max(len(m[0.]), 1) + 1 / max(len(m[1.]), 1)) / b)
    n = (int((on == 0).sum()), int((on == 1).sum()))
    return dict(gain=g, half=half, slope=b, scatter=s, n=n, fair=fair, need=max(math.ceil(2 * 2.8 ** 2 * (s / b) ** 2 / .5 ** 2), 8), one=not many)


def verdict(c):
    lo, hi = c["gain"] - c["half"], c["gain"] + c["half"]
    r = "%+.1f stops (between %+.1f and %+.1f)" % (c["gain"], lo, hi)
    n = "there are %d and %d" % c["n"]
    if min(c["n"]) < 8:
        return "TOO FEW PHOTOS TO TELL (%s; to see half a stop about %d of each are needed)." % (n, c["need"])
    if lo > 0:
        return "B IS BETTER by %s." % r
    if hi < 0:
        return "B IS WORSE by %s." % r
    if max(-lo, hi) <= .5:
        return "NO DIFFERENCE bigger than half a stop: %s." % r
    return "TOO FEW PHOTOS TO TELL: %s. To see half a stop about %d of each are needed; %s." % (r, c["need"], n)


def against(S, a, b):
    P = {k: [int(x) for x in v.replace(" ", "").split(",")] for k, v in (("A", a), ("B", b))}
    if any(not 1 <= i <= len(S) for v in P.values() for i in v):
        return say("\n--compare: there are only series 1 to %d." % len(S))
    rows = [(math.log2(m["time"]), float(k == "B"), y_of(m["px"]), i) for k, v in P.items() for i in v for m in S[i - 1] if m["px"] is not None and m["ref"] is not m]
    say("\nA = series %s, B = series %s" % (a, b))
    if len({r[1] for r in rows}) < 2:
        return say("TOO FEW PHOTOS TO TELL.")
    refs = {k: {id(m["ref"]) for i in v for m in S[i - 1] if m["ref"]} for k, v in P.items()}
    c = compare(rows)
    say(verdict(c))
    if c["one"]:
        say("Only one shutter time: it is assumed that blur doubles when the time doubles.")
    if not c["fair"]:
        say("CAREFUL: only one series on one side. Tired arms, light or another stance could explain a difference: take A B B A.")
    if refs["A"] != refs["B"]:
        say("CAREFUL: A and B do not show the same thing, each was compared with its own sharpest photo.")


def main():
    ap = argparse.ArgumentParser(prog="steady-score.sh", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, usage="steady-score.sh FOLDER [P*.PHM ...] [options]")
    ap.add_argument("paths", nargs="*", help=argparse.SUPPRESS)
    for o, k in (("--from", dict(dest="lo", type=int)), ("--to", dict(dest="hi", type=int)), ("--all", dict(action="store_true")), ("--compare", dict(nargs=2)), ("--csv", {})):
        ap.add_argument(o, help=argparse.SUPPRESS, **k)
    a = ap.parse_intermixed_args()
    phm = [p for p in a.paths if p.lower().endswith(".phm")]
    where = [p for p in a.paths if p not in phm] or sorted(map(str, Path("/Volumes").glob("*/DCIM")))
    if not where:
        return say("No camera card found in this Mac. Put it in, or name a folder: steady-score.sh FOLDER")
    ms, older = collect(where, a)
    if not ms:
        return say("No Sony photos (ARW or JPG) found in " + ", ".join(where))
    if len(ms) > MOST:
        say("%d photos: only the newest %d are taken. --from N --to N picks others." % (len(ms), MOST))
        ms = ms[-MOST:]
    if not phm:
        phm, others = beside(where, ms)
        if phm or others:
            say("Found %d recorder files (P*.PHM) that go with these photos%s." % (len(phm), "; %d more from another day (name them to use them)" % others if others else ""))
    S = run(ms, recorder(phm), older)
    if a.compare:
        against(S, *a.compare)
    if a.csv:
        with open(a.csv, "w") as f:
            f.write("series,photo,shutter_s,type,focal_mm,iso,blur_px,err_px,grade,direction_deg,sensor_px,left_px,why\n")
            for i, s in enumerate(S):
                for m in s:
                    q, r = m["rec"] or {}, m.get("r") or {}
                    f.write(",".join(str(x) if x is not None else "" for x in (i + 1, m["name"], "%.5f" % m["time"], m["kind_of"], m["focal"], m["iso"], m["px"] and round(m["px"], 2), m["err"] and round(m["err"], 2),
                                     m["grade"], round(r["angle"]) if r else None, q.get("stray"), q.get("left"), '"%s"' % m["why"])) + "\n")
        say("Table: " + a.csv)


def run(ms, rec=(), older=0):
    good = []
    for m in ms:
        try:
            open_pic(m)
            close_pic(m)
            good.append(m)
        except (OSError, ValueError, KeyError, TypeError, IndexError, SyntaxError):
            say("Could not read %s: left out." % m["name"])
    ms, S = good, split(good)
    say("%d photos in %d series%s." % (len(ms), len(S), "; %d of earlier days left out (--all takes them)" % older if older else ""))
    how = match(ms, list(rec))
    if how:
        say(how)
    for h in partners(ms) + [[m] for m in ms if m["plain"]]:
        for m in sorted(h, key=lambda m: m["ref"] is not m):             # the yardstick first
            judge(m)
            if m["ref"] is not m:
                close_pic(m)
        close_pic(h[0]["ref"] or h[0])
    for i, s in enumerate(S):
        table(i + 1, s)
    if len(S) > 1:
        overview(S)
    say("\nsharp = smeared by 2 px or less, slightly soft = up to 5, of the 6000 across. '?' = not sure.")
    return S


if __name__ == "__main__":
    main()
