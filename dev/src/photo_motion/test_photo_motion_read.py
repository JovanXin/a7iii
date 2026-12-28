#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Tests photo_motion_read.py against photos whose truth is known: the made-up camera of t/photo_motion/sim.py, recorded by a stand-in for the mod
(same looks every 10 ms, same file; that the real mod writes the same is what test_photo_motion_unicorn.py shows), and against the real clips.
  test_photo_motion_read.py [group ...]     groups: follow stray left rank force gaps clips"""
import math, os, pathlib, random, struct, sys
sys.dont_write_bytecode = True
import numpy as np
HERE = pathlib.Path(__file__).resolve().parent; LAB = HERE.parents[2]; sys.path[:0] = [str(HERE), str(LAB / "t/photo_motion")]
import sim, photo_motion_read as rd
from sim import Photo, Session
BAD = 0
def ok(what, good, more=""):
    global BAD; BAD += not good; print(("ok   " if good else "FAIL ") + what + ("" if good else f"   {more}"), flush=True)


def record(ses, name="made up", clock=50000, begin=None, end=None, drop=()):
    """The file the mod would write about this session. drop: packets (by their place in the file) that it did not see."""
    mem, slots, last, was = {}, [], [None] * 4, None; rnd = random.Random(7)
    def poke(pa, b):
        for i, v in enumerate(b): mem[pa + i] = v
    get = lambda pa, n: bytes(mem.get(pa + i, 0) for i in range(n)); num = lambda pa, n: int.from_bytes(get(pa, n), "little")
    begin = max(0, ses.photos[0].at - 1) if begin is None else begin; end = ses.photos[-1].end + .3 if end is None else end; us = 10000
    while us < end * 1e6:
        us += 10000 + rnd.choice((13, 40, 90, 13)); ses.go(us, poke); flags = get(0x046810E5, 5)
        w = [num(0x0460EFAA, 2) & 255, flags[1], flags[4], flags[0], num(0x04685BBA, 1), num(0x043122AD, 1), 0, num(0x0460F15E, 2), num(0x043102D8, 2), num(0x0431030C, 1), num(0x046810C8, 1), 0, num(0x0432F384, 4), num(0x0432F3A8, 4), num(0x04339E28, 4),
             *(num(a, 2) for a in (0x04613FAE, 0x04613FB8, 0x04613FBA, 0x04613FBE, 0x04320136, 0x04320138)), num(0x04320150, 4), num(0x04614ABA, 2), get(0x04702EE4, 9)]
        for k in range(4):
            b = get(0x040BD9B0 + 128 * k, 128); x = 0
            for v in struct.unpack("<64H", b): x ^= v
            if b == last[k] or x != 0x0F0F: continue
            if last[k] and b[126:] == last[k][126:]:                       # as the mod: an old last half-word counts only if nothing has changed 0.2 ms later
                ses.go(us + 200, poke)
                if get(0x040BD9B0 + 128 * k, 128) != b: continue
            last[k] = b
            if us >= begin * 1e6: slots.append(rd.SLOT.pack(us, k, *w, b))
    slots = [x for i, x in enumerate(slots) if i not in drop]
    return rd.File(rd.HEAD.pack(0x314D4850, 64, 1, 0, len(slots), rd.SLOT.size, clock, us, len(ses.photos), 0, 0, 0, 10000, 0, us, 0) + b"".join(slots), name)


def truths(ses):
    """Per photo from the made-up camera itself, 2000 a second: rows (time, wanted 2, turning 2, real 2) while it was exposing."""
    a = np.array(ses.true); return [a[(a[:, 0] >= p.open) & (a[:, 0] < p.shut)] for p in ses.photos]
def pp(v): return math.hypot(*np.ptp(v, axis=0))


def follow():
    """Start place, following, pull and time at the limit, 24 photos of all kinds."""
    n = told = pulls = 0; worst = [0, 0, 0, 0]
    for seed in range(12):
        r = random.Random(seed); ph = [Photo(1.3, r.choice((1 / 8, 1 / 4, 1 / 2, 1 / 32)), r.choice(("mech", "efcs", "silent", "trap")), how=r.choice((1, 2, 3))), Photo(3.2, r.choice((1 / 4, 1 / 2, .8)), "efcs", how=r.choice((1, 3)))]
        s = Session(ph, seed=seed, shake=r.choice((.6, 1, 1.6)), follow=r.choice((.85, .94, 1.0)), photo_pull=r.choice((.3, 1.2, 2.5))); P = rd.photos(record(s))
        ok(f"seed {seed}: both photos found, shutter times", len(P) == 2 and all(q.want and abs(q.want / p.sec - 1) < .01 for q, p in zip(P, ph)), [q.want for q in P])
        for q, p, t in zip(P, ph, truths(s)):
            n += 1; trap = p.kind == "trap"; d = abs(q.start - (t[0, 5:7] + (3, 2))).max(); worst[0] = max(worst[0], d); lim = np.mean(np.hypot(*t[:, 1:3].T) >= .98 * (s.limit if trap else s.xlimit)); worst[3] = max(worst[3], abs(lim - q.limit_part))
            if d > (60 if trap else 25) or abs(lim - q.limit_part) > .12 or q.word.kind != p.how: ok(f"   {p.kind} {p.sec:.3f}", False, (d, lim, q.limit_part, q.word.kind, p.how))
            for f in q.fit:
                if q.limit_part > .1 or not f or f[1] > .15: continue
                told += 1; e = abs(f[0] - s.follow); worst[1] = max(worst[1], e)
                if e > .04 + 3 * f[1]: ok(f"   following {p.kind} {p.sec:.3f}: {f[0]:.2f} +-{f[1]:.2f}, true {s.follow}", False)
                if f[3]: pulls += 1; e = abs(f[2] - s.photo_pull); worst[2] = max(worst[2], e / (.25 + 3 * f[3])); ok(f"   pull {p.kind} {p.sec:.3f}: {f[2]:.2f} +-{f[3]:.2f}, true {s.photo_pull}", False) if e > .25 + 3 * f[3] else 0
            seen = rd.before_it(q)
            if not trap and (f"= kind {p.how}" not in seen or "DISAGREES" in seen): ok(f"   kind {p.how} {p.kind}", False, seen)
    ok(f"{n} photos: start place at most {worst[0]:.0f} steps off, following told for {told} axes, at most {worst[1]:.2f} off, pull told for {pulls}, share at the limit at most {worst[3]:.2f} off", n == 24 and told > 15 and pulls > 8)


def stray():
    """Straying, swing and what followed the jump, against the made-up sensor itself."""
    for swing, loop, how, sec_, kind in ((0, None, 1, 1 / 32, "mech"), (6, None, 3, 1 / 32, "efcs"), (15, None, 1, 1 / 32, "silent"), (0, (22, .08), 1, 1 / 32, "mech"), (0, (22, .08), 1, 1 / 8, "efcs"), (4, (22, .3), 2, 1 / 60, "mech"), (10, None, 3, 1 / 125, "efcs")):
        for seed in (1, 2):
            s = Session([Photo(1.5, sec_, kind, how=how)], seed=seed, swing=swing, loop=loop); q = rd.photos(record(s))[0]; t = truths(s)[0]; true = pp((t[:, 5:7] - t[:, 1:3]) * rd.PX)
            ok(f"swing {swing} um, loop {loop}, kind {how}, {rd.sec(sec_)} {kind}: strayed {q.stray[0]:.1f} px, true {true:.1f}", abs(q.stray[0] - true) < .3 + .15 * true, q.nstray)
            if swing and not loop: ok(f"   swing before the release {q.swing[0]:.1f} px at {q.swing[1]:.0f}/s, true {2 * math.sqrt(2) * swing / 5.933:.1f} at 22", abs(q.swing[0] - 2 * math.sqrt(2) * swing / 5.933) < .6 and abs(q.swing[1] - 22) <= 1)
            if how == 1: ok(f"   jump: {q.jump and {k: v if v is None else round(v, 3) for k, v in q.jump.items()}}", q.jump and abs(q.jump["ago"] - .1) < .012 and (q.jump["past"] > 2) == bool(loop), q.eve)
            else: ok("   no jump", q.jump is None, q.jump)
            if q.eve: ok(f"   in the last {q.eve[1] * 1000:.0f} ms: {q.eve[0]:.1f} px", (q.eve[0] >= 1.5) == bool(swing or loop) or how != 1, q.eve)


def left():
    """Left over against the gyroscope: with a recording on a table, and with the average over a series of 10."""
    rest = dict(rest=(-1.1, .8), rest_main=(-1.45, 1.75)); geo = math.pi / 180 * 33000 / rd.STEP * rd.PX
    table = record(Session([Photo(3, 1 / 32)], shake=.004, **rest), "table", 50100)
    for seed in (1, 2, 3):
        ph = [Photo(1.2 + 1.7 * i, 1 / 32, ("mech", "efcs")[i % 2], how=1) for i in range(10)]; s = Session(ph, seed=seed, swing=lambda t: 3 + 3 * math.sin(1.9 * t), **rest); f = record(s, "hand"); T = truths(s)
        true = [pp(np.cumsum(t[:, 3:5], 0) / sim.HZ * geo - t[:, 5:7] * rd.PX) for t in T]; bare = [pp(np.cumsum(t[:, 3:5], 0) / sim.HZ * geo) for t in T]
        for files, name in (([f, table], "table"), ([f], "average")):
            R = rd.gyro_rest(files); P = rd.photos(f, R[f]); e = [q.left[0] - a for q, a in zip(P, true)]; b = [q.bare[0] - a for q, a in zip(P, bare)]; off = abs(R[f][0] - np.array(rest["rest"])).max()
            ok(f"seed {seed}, rest value from the {name}: {off:.2f} degrees a second off (says +-{R[f][1]:.2f}); left over at most {max(map(abs, e)):.1f} px off (says +-{P[0].left_err:.1f}), without IBIS {max(map(abs, b)):.1f}; true {min(true):.1f} to {max(true):.1f} and {min(bare):.1f} to {max(bare):.1f}", off < 1.5 * R[f][1] + .02 and max(map(abs, e)) < .4 + 2 * P[0].left_err and max(map(abs, b)) < .4 + 2 * P[0].left_err, (e, b))
    q = rd.photos(record(Session([Photo(1.5, 1 / 32)], **rest)))[0]; ok("one photo alone: says that it cannot be worked out", q.left is None and "rest value is not known" in "\n".join(rd.steady_lines(q)))
    f = record(Session([Photo(1.2 + 1.7 * i, 1 / 32) for i in range(6)], drift=8, **rest)); ok("the camera was turned all the time: the average is not used", rd.gyro_rest([f]) == {})


def rank():
    """A burst: does the ranking follow the truth?"""
    for seed in (1, 2, 3):
        r = random.Random(seed); size = [r.uniform(0, 12) for _ in range(10)]; ph = [Photo(1.2 + .33 * i, 1 / 32, "efcs", lead=.08, how=1, first=not i, last=i == 9) for i in range(10)]
        s = Session(ph, seed=seed, swing=lambda t: size[max(0, min(9, int((t - 1.1) / .33)))]); f = record(s); P = rd.photos(f); true = [pp((t[:, 5:7] - t[:, 1:3]) * rd.PX) for t in truths(s)]; line = rd.ranking(P)
        mine = [int(x.split()[1]) - 1 for x in line.split("px): ")[1].split(", ")]; wrong = [(a, b) for i, a in enumerate(mine) for b in mine[i + 1:] if true[a] > true[b] + .4]
        ok(f"seed {seed}: {line}", len(mine) == 10 and not wrong, ([round(true[i], 1) for i in mine], wrong))
    a = rd.report(f, None, P); ok("the report has 10 photos with clock times and the ranking", a.count("\nPhoto ") == 10 and "STEADIEST FIRST" in a and all(b.when > c.when or b.when == c.when for b, c in zip(P[1:], P)))


def force():
    """Which limit was in force: the reader's own sum against Sony's code, with Sony's lens table and with changed ones."""
    r = random.Random(3); n = 0
    for i in range(60):
        t = sim.TABLE if i < 15 else bytes(min(255, round(x * r.uniform(1, 2.2))) for x in sim.TABLE); mm = r.choice((r.randint(2, 40), r.randint(10, 210), r.randint(100, 1200))); v = sim.um(mm, 1340, 1, t); n += v["table"] == v["expose"] == rd.lens_table(t, mm * 16)
    ok(f"the lens table worked out as Sony's own routine does it: {n} of 60", n == 60)
    wide = bytes(x * 3 // 2 for x in sim.TABLE)
    s = Session([Photo(1.2, 1 / 8, how=3), Photo(3.2, 1 / 8, how=3), Photo(5.2, 1 / 8, how=3)], change=[(2.2, wide, 1340), (4.2, sim.TABLE, 2680)], drift=6); P = rd.photos(record(s)); a = [rd.in_force(q.um) for q in P]
    ok("three photos: Sony's own; table changed; K changed", "Sony's own lens table; it gives 350 um" in a[0][0] and "CHANGED lens table" in a[1][0] and "gives 530 um at 33 mm, Sony's 350 um; the camera worked with 530 um: the change IS in force" in a[1][0] and "CHANGED" not in a[2][0] and "CHANGED K 2680" in a[2][1] and "345 um" in a[2][1], a)
    ok("   the limits used for the time at the limit", [round(q.use * rd.STEP) for q in P] == [350, 530, 350] and [round(q.live * rd.STEP) for q in P] == [172, 172, 345], [(q.use * rd.STEP, q.live * rd.STEP) for q in P])
    P[1].um.um_expo = 350; ok("   a change that the camera has not taken over is called so", "the change is NOT in force" in rd.in_force(P[1].um)[0], rd.in_force(P[1].um)[0])


def gaps():
    """Lost packets are counted and do not spoil the record."""
    s = lambda: Session([Photo(1.5, 1 / 8, how=3)], seed=4); whole = rd.photos(record(s()))[0]; d = set(range(40, 49)) | {150, 151, 260, 300}; q = rd.photos(record(s(), drop=d))[0]
    ok(f"13 packets left out: the reader says {q.lost}; whole file: {whole.lost}", q.lost == 13 and whole.lost == 0); ok("   following stays", all(a and b and abs(a[0] - b[0]) < .05 for a, b in zip(whole.fit, q.fit)), (whole.fit, q.fit))


def clips():
    """The packets of the real clips, against numbers found in other ways (notes/travel.md, notes/photo_pull.md, notes/sharp32.md)."""
    for n, mm, lim, mid in (("motion1/C0001", 33, 940, 3.3), ("motion2/C0002", 28, 812, 5.2), ("gyro_fast/check27/C0003", 33, 940, 2.0), ("gyro_fast/check27/C0004", 33, 940, 1.0), ("gyro_fast/real3/C0020", 42, 1194, .6), ("gyro_fast/real3/C0021", 29, None, 1.6)):
        S = rd.from_mlg((LAB / f"t/{n}.MLG").read_bytes()); T, rate = rd.beat(S); K = [(t, p) for t, p in zip(T, S) if p.which < 4]; t = np.array([a for a, _ in K]); E = np.array([(p.s16(0x30) - p.s16(0x7A), p.s16(0x32) - p.s16(0x7C)) for _, p in K]) * rd.PX
        nr = np.array([p.nr for _, p in K]); at = [i for i in range(0, len(t) - 9, 6) if nr[i + 9] - nr[i] == 9]; v = [rd.peak(t, E, t[i], t[i] + 1 / 32, 1 / 32)[0] for i in at]; r = rd.analyse(S, T, np.zeros((0, 11)), t[len(t) // 2], t[len(t) // 2] + .5)
        ok(f"{n}: {rate:g}/s, {r.focal:g} mm, limit {r.limit:.0f} steps, straying in 1/32 s: middle {np.median(v):.1f} px, worst 10 % {np.percentile(v, 90):.1f} ({len(v)} places)", abs(rate - 59.94) < .01 and abs(r.focal - mm) < 1.1 and (not lim or abs(r.limit - lim) < 3) and abs(np.median(v) - mid) < .15 * mid + .1, (r.focal, r.limit))
        ok(f"   photo pull values {r.pull_before + r.pull_in}", all(x[:2] == (6, 6) and set(x[2:]) <= {3, 4} for x in r.pull_before + r.pull_in), r.pull_before)


if __name__ == "__main__":
    for g in sys.argv[1:] or ["follow", "stray", "left", "rank", "force", "gaps", "clips"]: globals()[g]()
    print("ALL GOOD" if not BAD else f"{BAD} FAILED"); sys.exit(bool(BAD))
