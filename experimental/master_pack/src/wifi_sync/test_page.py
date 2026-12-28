#!/usr/bin/env python3
"""The gallery page in a hidden Chrome against ws_core.c on this computer (127.0.0.1): PIN, choosing, saving, a new photo appearing
by itself, large view, busy, camera gone and back.   test_page.py [FOLDER_FOR_PICTURES]"""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

import test_core_host as tc
import test_photos as tp

ok = tc.ok


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="wspage"))
    try:
        run(tmp, sys.argv[1] if len(sys.argv) > 1 else "")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"{tc.N} checks passed")


def run(tmp, pics):
    exe = tc.build(tmp)
    card, down = tmp / "card", tmp / "down"
    down.mkdir()
    n = 0
    for d, c in (("2026-12-21", 9), ("2026-12-23", 14), ("2026-12-24", 13)):
        for k in range(c):
            n += 1
            t = f"{d} {9 + k // 3:02}:{(k * 17) % 60:02}:00"
            tp.put(card, "100MSDCF", f"DSC0{n:04}.JPG", tp.jpeg(n)[0], t)
            if n % 3 == 0:
                tp.put(card, "100MSDCF", f"DSC0{n:04}.ARW", tp.arw(n, 900_000)[0], t)
    s = tc.Server(exe, card, pin="4711")
    p = subprocess.Popen(["nice", "-n", "10", "node", pathlib.Path(__file__).with_name("test_page.mjs"), f"http://127.0.0.1:{s.port}/", down, "4711", pics],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    got = {}

    def go():
        p.stdin.write("\n")
        p.stdin.flush()

    for line in p.stdout:
        k, v = json.loads(line)
        got[k] = v
        if k == "zip3":                                            # this Chrome does not number a second file of the same name
            next(down.glob("*.zip")).rename(down / "first.zip")
        elif k == "shoot":
            tp.put(card, "100MSDCF", "DSC00099.JPG", tp.jpeg(99)[0], "2026-12-24 18:00:00")
            s.cmd("shot")
            go()
        elif k in ("rawset", "bothset"):
            s.cmd("send 2" if k == "rawset" else "send 0")
            go()
        elif k in ("busy", "free"):
            s.cmd("hold 1" if k == "busy" else "hold 0")
            go()
        elif k == "gone":
            s.close()
            go()
        elif k == "back":
            s = tc.Server(exe, card, pin="4711", port=s.port)
            go()
    p.wait(20)
    s.close()
    for k in ("gate", "wrong", "open", "after3", "allsaved", "disabled", "appears", "none left", "RAW only on the camera", "both again", "busy text", "no connection", "asks again"):
        ok(k, got.get(k) is True, str(got))
    ok("36 tiles, none saved, nothing wider than the screen", got["start"] == ["36 left to save", 36, 0, True], str(got["start"]))
    ok("three chosen", got["chosen"].startswith("Save 3 photos ("), got["chosen"])
    ok("downloads end well", [got[k] for k in ("zip3", "zipall", "jpg")] == ["completed"] * 3, str(got))
    ok("everything saved", got["text"] == "All 36 photos saved", got["text"])
    ok("the new photo came without loading the page again", got["without reload"] == 37)
    ok("large view", got["large"] == [1616, "DSC00099", True] and got["older"] == "DSC00036", str(got["large"]))
    ok("RAW only", got["raw only"] == 12)
    ok("no script errors", got["errors"] == [], str(got["errors"]))
    zips = sorted(down.glob("*.zip"), key=lambda f: f.stat().st_size)
    names = [set(zipfile.ZipFile(z).namelist()) for z in zips]
    ok("the ZIPs are whole", all(zipfile.ZipFile(z).testzip() is None for z in zips))
    ok("together they hold every file once", len(names) == 2 and not names[0] & names[1] and len(names[0] | names[1]) == 48, str([len(x) for x in names]))
    ok("one JPEG as it is", (down / "DSC00099.JPG").read_bytes() == (card / "DCIM/100MSDCF/DSC00099.JPG").read_bytes())


if __name__ == "__main__":
    main()
