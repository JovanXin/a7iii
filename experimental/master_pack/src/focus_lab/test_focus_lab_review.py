"""Focus Lab against a camera whose UI hears of a new focus mode late, with Auto Review, a held Step button and random users (independent review, 24 Dec).
Use: test_focus_lab_review.py [RANDOM_USERS (40)] [FIRST_SEED (0)]
The author's simulated camera (test_focus_lab_unicorn.py of $FL_SRC), with a UI that hears of a new focus mode later than the rule table
(ui_lag), a camera object that carries commands out later while it is busy (busy_until), Sony's Auto Review, and a mode dial."""
import os, pathlib, sys, types
SRC_DIR = pathlib.Path(os.environ.get("FL_SRC", pathlib.Path(__file__).resolve().parent))
_p = SRC_DIR / "test_focus_lab_unicorn.py"
_m = types.ModuleType("fl"); _m.__file__ = str(_p)
exec(compile(_p.read_text().split("\nfailed = 0\n")[0], str(_p), "exec"), _m.__dict__)
globals().update({k: v for k, v in vars(_m).items() if not k.startswith("__")})


class Cam2(Cam):
    def __init__(self, *a, ui_lag=0, **kw):
        super().__init__(*a, **kw)
        self.ui_lag, self.busy_until, self.fifo = ui_lag, 0, []
        self.ui = (self.act, self.set, self.af)

    def f_model(self, r):
        real = self.act, self.set, self.af
        d = self.dist() if self.act == 1 else 0
        self.act, self.set, self.af = self.ui
        super().f_model(r)
        if r[1] == 0x04:
            self.lists[r[2]] = {0x10A: d & 0xFFFFFFFF, 0x1A1: d < 0}
        self.act, self.set, self.af = real
        return 1

    def ui_hears(self, state):
        if state != self.ui:                                         # another sign on the display: Sony paints
            self.u.mem_write(OBJ + PAINT_N, b"\2")
        self.ui = state

    def tell_ui(self):
        """The news reach the UI in the order in which they happened."""
        self.ui_next = max(getattr(self, "ui_next", 0), self.now + self.ui_lag)
        self.at(self.ui_next - self.now, self.ui_hears, (self.act, self.set, self.af))

    def set_mode(self, v):
        """The camera object carries commands out one after the other; while it is busy (a photo) they wait."""
        self.fifo.append(v)
        self.drain()

    def drain(self):
        if not self.fifo:
            return
        if self.now < self.busy_until:
            self.at(min(50, self.busy_until - self.now), self.drain)
            return
        for v in self.fifo:
            super().set_mode(v)
            self.tell_ui()
        self.fifo.clear()

    def texts(self, ms, step=20):
        """Go on for ms and give every text that the box says meanwhile."""
        out = []
        for _ in range(ms // step):
            self.go(step)
            if self.msg() and (not out or out[-1] != self.msg()):
                out.append(self.msg())
        return out


def review(c, on):
    c.u.mem_write(WORD + 0x23, bytes([on])); c.u.mem_write(OBJ + PAINT_N, b"\2")   # another picture: Sony paints


def test_go_with_the_lens_already_there():
    for pos in (900, 1000, 1060, 5000):
        for lag in (0, 40, 80, 200, 500):
            c = Cam2((0, 0, 0, 0, 1), pos=pos, ui_lag=lag).on().go(800)
            c.press(C1, then=6000)
            assert c.get("held") and c.set == 1, (pos, lag, c.msg())
            c.press(C1, then=6000)
            assert not c.get("held") and c.set == 2, (pos, lag, c.msg())


def test_auto_review():
    c = Cam2((0, 0, 0, 0, 4), pos=5000).on().go(800).press(TRASH, then=6000)
    assert c.get("held")
    n = len(c.cmds); review(c, 1); c.go(400)
    assert not c.rects, "the box is drawn over the photo"
    c.press(TRASH, then=1500)
    assert c.get("held") and len(c.cmds) == n


def test_step_button_held_when_something_opens():
    for what in ("full", "half", "menu", "playback", "power"):
        c = Cam2((0, 0, 0, 0, 1, 0, 3), pos=5000).on().go(500).press(C1, then=6000)
        c.key(C3, 1); c.go(1000); n = c.steps
        assert n
        if what == "full": c.key(S1, 1); c.key(S2, 1)
        elif what == "half": c.key(S1, 1)
        elif what == "power": c.key(POWER, 1)
        else: c.view(MENU if what == "menu" else PLAYBACK)
        c.go(2000)
        assert c.steps == n, (what, c.steps - n)


def user(seed, steps=40):
    """A user who does anything at any time. Wanted, whenever all has been quiet for a while: focus held = camera on MF and the own AF mode noted;
    not held = the own mode. And no focus step while a photo is taken or another mod has the word."""
    import random
    rnd = random.Random(seed)
    opt = (0, 0, 0, 0, 1, rnd.randrange(2), 3, rnd.randrange(4))
    c = Cam2(opt, af=rnd.randrange(1, 9), pos=rnd.choice((900, 1000, 1200, 5000, 8000)), speed=rnd.choice((8.0, 3.0, .8)), ui_lag=0)
    own = AF[c.af]                                                       # the focus mode the user has chosen himself
    bad, story, on = [], [], False
    taking = [False]
    real_send = c.f_send
    def send(r, sync):
        m = c.objs[r[1]]
        if m["id"] == 0x650A:
            if taking[0]: bad.append(("step while a photo is taken", c.now))
            if c.owner() not in (2, 0): bad.append(("step while another mod has the word", c.owner(), c.now))
        return real_send(r, sync)
    for a, f in list(c.fn.items()):
        if a in (OBJ + 0x103764, OBJ + 0x100A98):
            c.fn[a] = (lambda r: send(r, True)) if a == OBJ + 0x103764 else (lambda r: send(r, False))
    c.on(); on = True
    c.go(800)
    def mode(): return 0x137 if c.set == 1 else AF[c.af]
    def quiet_check(tag):
        nonlocal bad
        c.busy_until = 0
        c.go(9000)
        for _ in range(8):                                           # a slow lens is still on its way
            if on and c.get("moving"): c.go(1500)
        if on and c.get("moving"): bad.append((tag, "still moving after 21 s"))
        held, locked = c.get("held") if on else 0, c.get("locked") if on else 0
        if held:
            if mode() != 0x137 or locked != own: bad.append((tag, "held but", hex(mode()), hex(locked), "own", hex(own)))
        elif mode() != own: bad.append((tag, "not held, camera", hex(mode()), "own", hex(own), "box", c.msg(), "locked", hex(locked)))
    for i in range(steps):
        c.ui_lag = rnd.choice((0, 0, 20, 60, 120, 250, 500))
        x = rnd.choice(("go", "go", "go", "go", "go", "half", "photo", "menu", "play", "power", "step", "longstep", "own", "busy", "other", "off" if rnd.random() < .3 else "go", "wait", "check"))
        story.append(x)
        if x == "go": c.press(C1, rnd.choice((60, 120)), rnd.choice((0, 60, 200, 700, 3000)))
        elif x == "half": c.press(S1, rnd.choice((100, 600)), rnd.choice((0, 300)))
        elif x == "photo":
            c.key(S1, 1); c.go(rnd.choice((20, 200))); c.key(S2, 1); c.go(40); taking[0] = True; c.busy_until = c.now + rnd.choice((200, 1500, 4000)); c.go(rnd.choice((100, 200))); taking[0] = False
            c.key(S2, 0); c.key(S1, 0); c.go(100)
        elif x in ("menu", "play"):
            c.view(MENU if x == "menu" else PLAYBACK); c.go(rnd.choice((100, 1200))); c.press(C1, 60, 60); c.view(0); c.go(rnd.choice((0, 250, 800)))
        elif x == "power": c.key(POWER, 1); c.go(rnd.choice((100, 1500))); c.key(POWER, 0); c.go(rnd.choice((0, 500, 2500)))
        elif x == "step": c.press(C3, 80, 200)
        elif x == "longstep": c.press(C3, 1100, 200)
        elif x == "own" and not c.get("moving"):
            c.go(1500)                                                   # it takes a menu to do that
            c.busy_until = 0; c.go(700)
            own = AF[rnd.randrange(1, 9)]; c.set_mode(own); c.u.mem_write(OBJ + PAINT_N, b"\2"); c.go(1200)
        elif x == "busy": c.busy_until = c.now + rnd.choice((300, 1500, 3500))
        elif x == "other" and c.owner() == 0: c.owner(rnd.choice((1, 3, 4))); c.press(C1, 80, 600); c.press(C3, 80, 300); c.owner(0)
        elif x == "off":
            c.off(); on = False; quiet_check(f"{i} off"); break
        elif x == "wait": c.go(rnd.choice((500, 5000)))
        elif x == "check": quiet_check(f"{i} " + " ".join(story[-6:]))
        if bad: break
    if on and not bad: quiet_check("end " + " ".join(story[-6:]))
    return bad and f"seed {seed}: {bad[0]} after {' '.join(story[-8:])} log {c.log[-3:]}"


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try: fn(); print("ok  ", name)
            except AssertionError as e: failed += 1; print("FAIL", name, str(e)[:400])
    n, first = int(sys.argv[1]) if len(sys.argv) > 1 else 40, int(sys.argv[2]) if len(sys.argv) > 2 else 0
    wrong = [x for x in (user(first + i) for i in range(n)) if x]
    print(*wrong[:5], sep="\n") if wrong else None
    print("all passed" if not failed and not wrong else f"{failed} tests and {len(wrong)} users failed", f"({n} random users from seed {first})")
    sys.exit(bool(failed or wrong))
