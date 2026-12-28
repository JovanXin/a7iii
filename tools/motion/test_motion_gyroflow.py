"""Tests of motion_gyroflow.py with made-up recordings.  python3 test_motion_gyroflow.py"""
import json, math, os, pathlib, struct, subprocess, sys, tempfile
T = pathlib.Path(__file__).with_name("motion_gyroflow.py"); bad = 0
def ok(n, c, more=""):
    global bad
    bad += not c; print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {more}"))
def make(path, secs=8, fps=60, scale=0.000234, turn=90.0, t0=1000, clip=b"C0012", raw=480, sensor=0, bias=7, cut=0):
    pics = b""; n = int(secs * fps); w = math.radians(turn) / 3 / scale                    # turned from second 3 to 6
    for i in range(n):
        s = i / fps; v = round(bias + (w if 3 <= s < 6 else 0))
        pics += struct.pack("<I6hBBHBB2x", (t0 + round(s * 1e6)) & 0xffffffff, v, -3, 1, 50, 5, -5, i & 15, 0, fps, 0, 1)
    rw = b"".join(struct.pack("<IhhhH", (t0 + round(i / raw * 1e6)) & 0xffffffff, bias + round(w if 3 <= i / raw < 6 else 0) + i % 2, -3, 1, 1) for i in range(int(raw * secs)))
    cal = bytearray(64); struct.pack_into("<HH", cal, 0x26, 108, 43)
    h = struct.pack("<11I64sBBH12sI", 0x31474C4D, 128, n, len(rw) // 12, 0, t0, t0, (t0 + int(secs * 1e6)) & 0xffffffff, 1766600000, secs * 900, 2100, bytes(cal), sensor, 0, 24, clip, 8)
    dump = b"".join(struct.pack("<IB3x", t0 + 4000 * i, i & 3) + struct.pack(">64h", *[i if j == 21 else 5 for j in range(64)]) for i in range(8)); b = h + pics + rw + dump; path.write_bytes(b[:len(b) - cut])
def run(home, *a):
    r = subprocess.run([sys.executable, str(T), *map(str, a)], capture_output=True, text=True, env={**os.environ, "HOME": str(home)}); return r.returncode, r.stdout + r.stderr
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d); card = d / "card/MOTION"; card.mkdir(parents=True); make(card / "C0012.MLG")
    rc, o = run(d, card); g = (card / "C0012.gcsv").read_text().splitlines()
    ok("one file: written, 60 pictures per second, 90 degrees", rc == 0 and "480 pictures (60.0 per second)" in o and "yaw +90.0" in o or "yaw +89" in o or "yaw +90.1" in o, o)
    ok("the head Gyroflow asks for", g[0] == "GYROFLOW IMU LOG" and "tscale,0.000001" in g and g[g.index("t,gx,gy,gz") + 1] == "0,0,0,0", g[:14])
    ok("one line per picture, x = pitch, y = yaw", len(g) - g.index("t,gx,gy,gz") - 1 == 480 and int(g[g.index("t,gx,gy,gz") + 1 + 240].split(",")[2]) > 1000, g[-3:])
    rc, o = run(d, card / "C0012.MLG", "--turn", "180"); s = json.loads((d / ".motion_log.json").read_text())["scale"]
    ok("--turn: the scale is measured and remembered", rc == 0 and abs(s / 0.000468 - 1) < 0.01, (o, s))
    rc, o = run(d, card / "C0012.MLG"); ok("the next run uses it", "measured scale" in o and "yaw +180" in o or "yaw +179.9" in o, o)
    rc, o = run(d, card / "C0012.MLG", "--raw", "--scale", "0.000234"); g = (card / "C0012.gcsv").read_text().splitlines()
    ok("--raw: 480 values per second", len(g) > 3500 and "sent 480 different values per second in the first 4 seconds, 480 per second were seen later" in o, o)
    make(card / "C0013.MLG", t0=0xffffffff - 2_000_000, clip=b"C0013"); rc, o = run(d, card / "C0013.MLG", "--scale", "0.000234")
    ok("the camera's clock wraps during the recording", rc == 0 and "8.0 s" in o and ("yaw +90" in o or "yaw +89.9" in o), o)
    make(card / "C0018.MLG", secs=10000, fps=2, raw=1, clip=b"C0018", t0=0xfff00000); rc, o = run(d, card / "C0018.MLG", "--scale", "0.000234"); g = (card / "C0018.gcsv").read_text().splitlines()
    ok("nearly three hours: the clock wraps more than once", rc == 0 and "10000.0 s, 20000 pictures (2.0 per second)" in o and g[-1].startswith("9999500000,") and ("yaw +90" in o or "yaw +89" in o or "yaw +75" in o), (o, g[-1])); (card / "C0018.MLG").unlink()
    clips = d / "clips/PRIVATE/M4ROOT/CLIP"; clips.mkdir(parents=True); (clips / "C0012.MP4").write_bytes(b"x"); rc, o = run(d, card, "--clips", d / "clips")
    ok("--clips: next to the clip; the one without a clip next to its log", (clips / "C0012.gcsv").exists() and (card / "C0013.gcsv").exists() and "no clip C0013" in o, o)
    make(card / "C0014.MLG", cut=5); (card / "C0015.MLG").write_bytes(b"\0" * 300); rc, o = run(d, card / "C0014.MLG", card / "C0015.MLG")
    ok("damaged files are named and skipped", rc == 1 and "C0014.MLG: skipped (incomplete)" in o and "C0015.MLG: skipped (not a" in o, o)
    make(card / "C0016.MLG", turn=0, bias=0, raw=1); rc, o = run(d, card / "C0016.MLG", "--turn", "90"); ok("--turn without a turn is refused", rc != 0 and "no turn" in o, o)
    make(card / "C0017.MLG", secs=0, raw=1); rc, o = run(d, card / "C0017.MLG"); ok("a file without numbers does not crash", rc == 1 and "Traceback" not in o, o)
    rc, o = run(d, card / "C0012.MLG", "--packets"); ok("--packets: what moves in each packet", "packet 4: 2 kept, 62.5 per second in the first 4 seconds, 16.00 ms apart" in o and "byte 0x2a: 3 .. 7, 2 different" in o, o)
print("failed:", bad); sys.exit(bool(bad))
