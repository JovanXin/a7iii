#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Tests of MarkerButton.mod in the simulated camera: the built file, the real loader and Sony's real libraries, in Unicorn.
  test_marker_button_unicorn.py [NAME ... | 1 | 2 | 3]      single tests, or a third of them
What this cannot show: the picture, the feel of the real button, and a real memory card."""
import pathlib
import sys

ME = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ME.parent / "cinema_common"))
from kit_sim import *  # noqa: E402,F403
from kit_sim import Kit, tested  # noqa: E402
from kit_tests import *  # noqa: E402,F403

MOD = pathlib.Path(os.environ.get("MOD_PATH", ME / "build/MarkerButton.mod"))
KEY = [(C1A, C1B), C2, C3, TRASH]


def boot(**k):
    k.setdefault("movie", True)
    return camera(MOD, **k)


def clip(c, *presses, length=20000, name="C0012", when=200, drive="D", key=KEY[0], after=4000):
    """A recording with presses (time it goes down, ms held). Returns the text file."""
    c.record(True)
    t0 = c.now
    for at, ms in presses:
        c.go(at - (c.now - t0))
        c.press(key, ms)
    c.go(length - (c.now - t0))
    c.record(False)
    c.clips.append((name + ".MP4", when, drive))
    c.go(after)
    return c.made.get(f"{drive}:/MARKERS/{name}.TXT", b"").decode()


def rows(text):
    head, *out = text.splitlines()[2:]
    assert text.startswith("A7 MARKERS 1\nCLIP C") and head.startswith("LENGTH ") and text.endswith("\n"), text
    out = [x.split() for x in out]
    assert [int(x[0]) for x in out] == list(range(1, len(out) + 1))
    return float(head[7:]), [(float(x[1]), x[2]) for x in out]


def page():
    c = camera(MOD, auto=False)
    c.pick("Marker Button")
    r = [x for p in range(len(c.pages())) for x in c.rows(p)]
    assert r == [("< Back", ""), ("Mod Status", "OFF"), ("Button", "C1"), ("Marker is set", "At the press"), ("Show on screen", "On")], r


def markers():
    c = boot(start=700)
    assert said(c) == "MARKER C1 SETS ONE WHILE YOU FILM", said(c)
    c.go(4000)
    c.record(True)
    t0 = c.now
    c.go(3000 - (c.now - t0))
    c.press(KEY[0], 90)
    c.go(60)
    assert said(c) == "MARKER 1 AT 0:03", said(c)
    c.go(2000)
    assert said(c) == ""
    c.go(75000 - (c.now - t0))
    c.key(KEY[0], True)
    c.go(550)
    assert said(c) == ""
    c.go(120)
    assert said(c) == "MARKER 2 AT 1:15 GOOD TAKE", said(c)            # still held
    c.go(2500)
    c.key(KEY[0], False)
    c.go(80000 - (c.now - t0))
    c.record(False)
    c.clips.append(("C0012.MP4", 200, "D"))
    c.go(1300)
    assert "D:/MARKERS/C0012.TXT" not in c.made
    c.go(400)
    assert said(c) == "MARKER ALL 2 SAVED FOR C0012", said(c)
    length, r = rows(c.made["D:/MARKERS/C0012.TXT"].decode())
    assert abs(length - 80) < .05 and r[0][1] == "MARK" and r[1][1] == "GOOD" and abs(r[0][0] - 3) < .05 and abs(r[1][0] - 75) < .05, (length, r)
    c.go(4000)
    assert said(c) == ""
    length, r = rows(clip(c, (500, 100), (9900, 100), name="C0013", when=300, length=12000))
    assert len(r) == 2 and abs(r[0][0] - .5) < .05 and abs(r[1][0] - 9.9) < .05
    assert clip(c, name="C0014", when=400) == "" and len(c.made) == 3 and said(c) == ""       # no marker, no file (folder and two files)
    quiet(c)


def every_button():
    for i, name in enumerate(("C1", "C2", "C3", "TRASH")):
        c = boot(values={0: i})
        assert said(c) == f"MARKER {name} SETS ONE WHILE YOU FILM"
        for k in range(4):
            c.record(True), c.go(1000)
            c.press(KEY[k], 80, 100)
            assert (said(c) == "MARKER 1 AT 0:01") == (k == i), (i, k, said(c))
            c.record(False), c.go(4500)


def earlier():
    for v, back in enumerate((0, 2, 5, 10)):
        c = boot(values={1: v})
        _, r = rows(clip(c, (1000, 90), (4000, 90), (18000, 90)))
        assert all(abs(t - max(0, w - back)) < .05 for (t, _), w in zip(r, (1, 4, 18))), (back, r)


def nothing_on_the_screen():
    c = boot(values={2: 0})
    c.go(3000)
    c.record(True), c.go(2000), c.press(KEY[0], 90, 100)
    assert said(c) == ""
    c.record(False)
    c.clips.append(("C0012.MP4", 200, "D"))
    c.go(1700)
    assert said(c) == "" and len(rows(c.made["D:/MARKERS/C0012.TXT"].decode())[1]) == 1
    c = boot(values={2: 0})
    c.locked = True
    clip(c, (1000, 90), after=1700)
    assert said(c) == "MARKER NOT SAVED: CHECK THE CARD", said(c)       # but this is always told


def next_clip_at_once():
    """The red button again 0.4 s after the end: the file gets the name of the clip that ended, not of the new one."""
    c = boot()
    clip(c, (1000, 90), (2000, 90), after=400)
    c.record(True)
    c.clips.append(("C0013.MP4", 201, "D"))                                # it is on the card from its first second
    t0 = c.now
    c.go(5000)
    assert set(c.made) == {"D:/MARKERS", "D:/MARKERS/C0012.TXT"}, c.made
    c.press(KEY[0], 90)
    c.go(7000 - (c.now - t0))
    c.record(False)
    c.go(3000)
    length, r = rows(c.made["D:/MARKERS/C0013.TXT"].decode())
    assert abs(length - 7) < .05 and abs(r[0][0] - 5) < .05 and len(r) == 1 and len(rows(c.made["D:/MARKERS/C0012.TXT"].decode())[1]) == 2


def cards_and_names():
    c = boot(cards=("mmc", "mmcb"), clips=(("C0044.MP4", 90, "D"), ("C0011.MP4", 100, "E")))
    assert len(rows(clip(c, (1000, 90), name="C0012", when=150, drive="E"))[1]) == 1
    assert len(rows(clip(c, (1000, 90), name="C0045", when=160, drive="D"))[1]) == 1
    c = boot(clips=())                                                     # an empty card
    assert len(rows(clip(c, (1000, 90), name="C0001", when=5))[1]) == 1
    c = boot(cards=())                                                     # no card at all
    clip(c, (1000, 90), after=1700)
    assert said(c) == "MARKER NOT SAVED: NO CARD" and not c.made, said(c)
    c = boot()                                                             # AVCHD: no new MP4
    c.record(True), c.go(3000), c.press(KEY[0], 90, 200), c.record(False), c.go(1700)
    name, = [n for n in c.made if n.endswith(".TXT")]
    assert re.fullmatch(r"D:/MARKERS/T\d{6}\.TXT", name) and said(c) == "MARKER 1 SAVED FOR " + name[11:18], (name, said(c))
    quiet(c)


def ninety_nine():
    c = boot()
    c.record(True)
    for i in range(101):
        c.go(500)
        c.press(KEY[0], 60)
    c.go(60)
    assert said(c) == "MARKER 99 IS THE LIMIT", said(c)
    c.record(False)
    c.clips.append(("C0012.MP4", 200, "D"))
    c.go(1700)
    text = c.made["D:/MARKERS/C0012.TXT"].decode()
    assert len(rows(text)[1]) == 99 and len(text) < 1984 and said(c) == "MARKER ALL 99 SAVED FOR C0012"
    c = boot()                                                             # the longest lines: an hour in
    c.record(True), c.go(200)
    c.now += 3_600_000 * 9
    for _ in range(99):
        c.go(300), c.press(KEY[0], 700)
    c.record(False)
    c.clips.append(("C0012.MP4", 200, "D"))
    c.go(1700)
    text = c.made["D:/MARKERS/C0012.TXT"].decode()
    assert len(rows(text)[1]) == 99 and "32400." in text and all(k == "GOOD" for _, k in rows(text)[1])


def what_is_a_press():
    c = boot()
    c.go(3000)
    c.press(KEY[0], 90, 60)
    assert said(c) == "MARKER ONLY WHILE RECORDING", said(c)
    c.go(2000)
    c.over(2)                                                              # the menu is open
    c.press(KEY[0], 90, 60)
    c.over(0)
    c.go(300)
    assert said(c) == ""
    c.key(KEY[0], True)                                                    # held when the recording starts, let go in it: at 0:00
    c.go(100)
    c.record(True)
    c.go(200)
    c.key(KEY[0], False)
    c.go(1000)
    c.key(S1, True)                                                        # while recording a press counts, whatever else is held or shown
    c.over(0x4000)
    c.press(KEY[0], 90, 500)
    c.over(0)
    c.key(S1, False)
    c.go(2000)
    c.record(False)
    c.clips.append(("C0012.MP4", 200, "D"))
    c.go(1700)
    _, r = rows(c.made["D:/MARKERS/C0012.TXT"].decode())
    assert [k for _, k in r] == ["MARK", "MARK"] and r[0][0] == 0 and abs(r[1][0] - 1.2) < .05, r
    c.go(3000)
    c.record(True), c.go(5000), c.key(KEY[0], True), c.go(100)             # let go in the moment the recording stops: it still counts
    c.record(False), c.key(KEY[0], False), c.go(60)
    c.clips.append(("C0013.MP4", 300, "D"))
    assert said(c) == "MARKER 1 AT 0:05", said(c)
    c.go(1700)
    assert len(rows(c.made["D:/MARKERS/C0013.TXT"].decode())[1]) == 1
    c = boot(movie=False)                                                  # photo mode: the button is not ours to comment on
    c.go(3000)
    c.press(KEY[0], 90, 100)
    assert said(c) == "" and not c.made


def sonys_own_function():
    for i, (n, (photo, movie)) in enumerate(CUSTOM.items()):
        c = boot(values={0: i}, start=0)
        c.backup[movie] = 7
        c.go(500)
        c.go(3500)
        assert said(c) == f"MARKER SONY MENU: SET CUSTOM BUTTON {n[1]} TO NOT SET", (n, said(c))
        c = boot(values={0: i}, start=0, movie=False)                       # in photo mode nobody asks; in movie mode then once
        c.backup[movie] = 7
        for _ in range(60):
            c.go(100)
            assert "SONY" not in said(c)
        c.set_movie(True)
        c.go(300)
        assert "SONY MENU" in said(c)
        c.go(3500)
        c.go(3000)
        assert said(c) == ""


def another_mod_has_the_button():
    b = Mod(BUTTONS["ButtonC1"].raw).setup(choice=4, auto=True).raw
    c = camera(MOD, others={"ButtonC1.mod": b, "FalseColor.mod": Mod(PACKED["FalseColor.mod"]).setup(auto=False).raw}, threads=("",), movie=True, start=0)
    seen = []
    for _ in range(900):
        c.go(10)
        if said(c) and (not seen or seen[-1] != said(c)):
            seen.append(said(c))
    assert "MARKER C1 IS USED BY ITS BUTTON MOD" in seen, seen


def refuses():
    n = refuses_another_camera(MOD, ("FILES",))
    assert n == 25, n


def off_any_time():
    off_and_on(MOD, [lambda c: None,
                     lambda c: (c.go(3000), c.press(KEY[0], 90, 40)),              # with a message on the screen
                     lambda c: (c.record(True), c.go(1000), c.press(KEY[0], 90)),  # while recording (cannot happen by hand)
                     lambda c: (c.film(2000), c.go(200)),                          # while it waits for Sony to finish the clip
                     lambda c: c.key(KEY[0], True)], movie=True)


def memory():
    def use(c):
        c.go(3000)
        clip(c, (1000, 90), (3000, 800), length=6000)
        c.press(KEY[0], 90, 2000)
    assert only_its_own_memory(MOD, use, movie=True) > 300


TESTS = [page, markers, every_button, earlier, nothing_on_the_screen, next_clip_at_once, cards_and_names, ninety_nine, what_is_a_press, sonys_own_function,
         another_mod_has_the_button, refuses, off_any_time, memory]
if __name__ == "__main__":
    tested(TESTS, sys.argv[1:])
