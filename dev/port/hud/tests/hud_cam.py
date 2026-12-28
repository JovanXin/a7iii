"""Virtual camera session of the job hud: hud_cam.py TAG PART...   pictures in dev/port/hud/tests/out/TAG_*"""
import sys, pathlib
TAG, PARTS = sys.argv[1], sys.argv[2:]
OUTD = "/Users/jovanxin/a7iii-lab/dev/port/hud/tests/out"
pathlib.Path(OUTD).mkdir(exist_ok=True)
src = pathlib.Path("/Users/jovanxin/a7iii-lab/t/fixes/camfix.py").read_text()
src = src[:src.index("\nfor a in ARG:")].replace('"/Users/jovanxin/a7iii-lab/t/fixes"', repr(OUTD)).replace('MyCam("fixes", "fixes"', 'MyCam("hud", "hud"')
sys.argv = ["camfix.py"]
exec(compile(src, "camfix", "exec"))
pic0 = pic
def pic(n): pic0(f"{TAG}_{n}")
WANT = ("fn_tiles", "false_color", "cinema_hud", "mlv2", "core", "loader")
def news(a, tag, n=1800):
    d = c.newlog(a, c.logs()); P(f"   [{tag}] new log lines:")
    for k, v in d.items():
        if any(w in k for w in WANT): P(f"     {k}: " + " | ".join(str(v).splitlines())[:n])
def base():
    c.load("loaded"); P("loader version", hex(c.u32(c.find_ctx() + 4)), "menu", c.menu())
    for n, r in c.mods().items(): P(f"   {r['i']:2d} {n:18s} {r['file']:20s} {'ERR' if r['invalid'] else 'ON' if r['enabled'] else 'OFF'}")
    P(c.sh("cd /tmp_bt/mods; for f in fn_tiles false_color cinema_hud; do echo \"== $f\"; cat $f.log; done", 20)[:1800]); pic("mods"); P("health", c.health())
def tiles():
    a = c.logs(); dial("5", "Movie"); c.live(); c.wait(1); c.key("f", 120, 1.8); pic("fn_movie")
    for i in range(3): c.key("ret", 120, 1.3); pic(f"fn_fc{i + 1}")
    news(a, "False Color tile, 3 presses"); a = c.logs()
    c.key("down", 120, 0.8); pic("fn_down")
    for i in range(3): c.key("ret", 120, 1.3); pic(f"fn_gd{i + 1}")
    news(a, "tile below, 3 presses"); a = c.logs()
    c.key("f", 120, 1.5); c.wait(1); pic("live_guide"); P("   screen:", c.kind(c.pic())); news(a, "Fn closed")
    dial("1", "P"); c.live(); a = c.logs(); c.key("f", 120, 1.8); pic("fn_photo"); c.key("f", 120, 1.2); news(a, "Fn in P"); P("health", c.health())
def red():
    dial("5", "Movie"); c.live(); c.wait(1); fn = lib("viewUnified2") + 0x2EDDB2; assert c.rd(fn, 4).hex() == "80b51622"
    def watch(secs):
        t = c.gt(); out = []
        while c.gt() - t < secs:
            r = ring(c.pic()); x = round(c.gt() - t, 2)
            if not out or out[-1][1] != r: out.append((x, r))
        return out
    a = c.logs(); P("   red before:", ring(c.pic())); vpoke(fn, "01207047"); P("   recording: (second, red pixels)", watch(4)); pic("rec")
    vpoke(fn, "00207047"); P("   recording over:", watch(4)); pic("rec_end"); vpoke(fn, "80b51622"); c.wait(1); P("   red at the end:", ring(c.pic())); news(a, "red frame"); P("health", c.health())
def ab():
    """control in one boot: the patch's own flag (paint_ok, state +124) set, cleared from outside (= the author's behaviour), set again"""
    dial("5", "Movie"); c.live(); c.wait(1); fn = lib("viewUnified2") + 0x2EDDB2; assert c.rd(fn, 4).hex() == "80b51622"
    st = bss(HUD, 0x48554433); P("   flags redraw_ok, paint_ok:", c.u32(st + 120), c.u32(st + 124)); assert c.u32(st + 124) == 1
    def watch(secs):
        t = c.gt(); out = []
        while c.gt() - t < secs: out.append(ring(c.pic()))
        return out
    try:
        for k, flag in enumerate((1, 0, 1)):
            vpoke(st + 124, "%02x000000" % flag); vpoke(fn, "01207047"); c.wait(1); r = watch(1.5); pic(f"ab{k}_flag{flag}_rec")
            vpoke(fn, "00207047"); c.wait(1); w = watch(3); pic(f"ab{k}_flag{flag}_after")
            P(f"   RESULT repaint {'allowed' if flag else 'SWITCHED OFF (= the author)'}: recording: {sum(x > 5000 for x in r)} of {len(r)} pictures red | 1 to 4 s after the end: {sum(x > 5000 for x in w)} of {len(w)} pictures red")
            c.key("m", 120, 1.2); c.live(); c.wait(0.7); P("   after a visit to the menu, red:", max(ring(c.pic()) for _ in range(4)))
    finally: vpoke(fn, "80b51622")
    P("health", c.health())
def fnoff():
    a = c.logs(); press(FN, f"{TAG}_fnoff", 600); news(a, "Fn Tiles OFF"); c.live(); c.key("f", 120, 1.8); pic("fn_movie_off"); c.key("f", 120, 1.2)
    a = c.logs(); press(FN, f"{TAG}_fnon", 600); news(a, "Fn Tiles ON"); c.live(); c.key("f", 120, 1.8); pic("fn_movie_on"); c.key("f", 120, 1.2); P("health", c.health())
def fnset():
    for p in (8, 9): c.page(2, p, 1); pic(f"cam2_p{p}"); P("   menu", c.menu())
for x in PARTS:
    t = time.time(); P(f"== {TAG} {x}")
    try: globals()[x]()
    except BaseException as e: P("  STOP", type(e).__name__, str(e)[:300]); import traceback; traceback.print_exc()
    P(f"-- {x}: {time.time() - t:.0f} s")
P("done")
