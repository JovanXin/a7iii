#!/usr/bin/env python3
"""Runs RawProbe.mod in the virtual camera (Sony's real 4.04 software) and checks the files on its memory card.

  ~/a7iii-lab/re_venv/bin/python emu_test.py WORK_FOLDER       about 3 minutes once tools/cam.sh has a free place

The emulator leaves the small RAW picture empty, so emu_ring.c plays the hardware and writes numbered test pictures where Sony's
software tells it to. One clip in Movie (HD 60p) and one in photo live view: every picture that is marked as whole must be exactly
one of the test pictures (calculated here on its own), in the right order. Uses the place "raw" and removes that camera afterwards.
"""
import os, pathlib, shutil, struct, subprocess, sys, time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
LAB = HERE.parents[2]
PY = str(LAB / "re_venv/bin/python")
DROP = "Pro422Advanced Face120p FilmSims3D RecipeLab ArriCurves Sixk2430 OpenGate7M3 FalseColor FnTiles".split()   # room for ours
RGB = np.array([[9, 9, 9], [9, 9, 1], [1, 9, 9], [1, 9, 1], [9, 1, 9], [9, 1, 1], [1, 1, 9], [1, 1, 1]], np.int64)


def run(*cmd, cwd=LAB, env=None):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode: raise SystemExit(f"{' '.join(map(str, cmd))[:200]}\n{r.stdout[-800:]}{r.stderr[-800:]}")
    return r.stdout


def cam(*a): return run(PY, "-u", "tools/emu.py", "-r", "raw", *a)
def keys(text): return cam("key", *text.split())
def log(): return cam("sh", "cat /tmp_bt/mods/raw_probe.log", "15")


def picture(n, w, h):
    """The same picture as pixel() in emu_ring.c."""
    y, x = np.mgrid[0:h, 0:w].astype(np.int64)
    p = 512 + 1200 * RGB[((x & ~1) + 8 * n) % w * 8 // w, (y & 1) + (x & 1)] + (x * 31 + y * 17 + n * 7) % 61
    m = (y < 8) & (x < 128)
    p[m] = np.where((n >> (x[m] // 8)) & 1, 12000, 600)
    return p.astype(np.uint16)


def card_files(img):
    """The .RPB files in the main folder of a FAT32 card image."""
    with open(img, "rb") as f:
        def at(pos, n): f.seek(pos); return f.read(n)
        lba = struct.unpack_from("<I", at(0, 512), 446 + 8)[0]; b = at(lba * 512, 512)
        bps, spc, res, nf = struct.unpack_from("<HBHB", b, 11); fsz, = struct.unpack_from("<I", b, 36); root, = struct.unpack_from("<I", b, 44)
        fat = at((lba + res) * bps, fsz * bps); data = lba + res + nf * fsz
        def read(c):
            out = []
            while 2 <= c < 0x0FFFFFF8: out.append(at((data + (c - 2) * spc) * bps, spc * bps)); c = struct.unpack_from("<I", fat, c * 4)[0] & 0x0FFFFFFF
            return b"".join(out)
        d, files = read(root), {}
        for i in range(0, len(d), 32):
            e = d[i:i + 32]
            if e[0] == 0: break
            if e[0] != 0xE5 and e[8:11] == b"RPB" and not e[11] & 0x18:
                first = struct.unpack_from("<H", e, 20)[0] << 16 | struct.unpack_from("<H", e, 26)[0]
                files[e[:8].decode().strip() + ".RPB"] = read(first)[:struct.unpack_from("<I", e, 28)[0]]
    return files


def check(name, b, size):
    u = struct.unpack_from("<256I", b, 0); w, h, nb, pos = u[2], u[3], u[4], u[1]; whole = exact = left_out = 0; last = -1; order = True
    while pos + 32 <= len(b):
        before, after = struct.unpack_from("<II", b, pos + 24); d = np.frombuffer(b, "<u2", nb // 2, pos + 32).reshape(h, w); pos += 32 + nb
        if before != after: left_out += 1; continue
        n = sum(1 << i for i in range(16) if d[4, 8 * i + 4] > 6000); whole += 1; exact += np.array_equal(d, picture(n, w, h)); order &= n > last; last = n
    ok = (w, h) == size and whole >= 12 and exact == whole and order
    print(f"{'ok ' if ok else 'BAD'} {name}: {w} x {h}, {whole} whole pictures, {exact} exactly the test picture, in order: {order}, left out: {left_out}")
    return ok


def main():
    work = pathlib.Path(sys.argv[1]).resolve(); (work / "bin").mkdir(parents=True, exist_ok=True)
    cp = work / "bin/cp"; cp.write_text('#!/bin/sh\nif [ "$1" = "--reflink=auto" ]; then shift; exec /bin/cp -c "$@"; fi\nexec /bin/cp "$@"\n'); cp.chmod(0o755)
    run(PY, "-m", "ziglang", "cc", "-target", "arm-linux-musleabi", "-mcpu=cortex_a5", "-static", "-Os", "-s", "-o", work / "emu_ring", HERE / "emu_ring.c")
    shutil.rmtree(work / "pack", ignore_errors=True)
    drop = [x for m in DROP for x in ("--drop", m + ".mod")]
    run(PY, "tools/cinema/build_lab_pack.py", work / "pack", "--add", "src/raw_probe/build/RawProbe.mod", "--log", "raw_probe.log", *drop, "--version", "raw-probe-test", cwd=LAB / "dev")
    print(run("zsh", "tools/cam.sh", "take", "raw", "--bare", env={**os.environ, "PATH": f"{work}/bin:{os.environ['PATH']}"}).splitlines()[-1], flush=True)
    t0, img, logs = time.time(), LAB / "emu/card_raw.img", ""
    try:
        cam("card"); time.sleep(20)
        cam("load", work / "pack"); cam("put", work / "emu_ring", "/tmp_network/emu_ring")
        keys("5 wait:4 m wait:2 " + "right wait:0.7 " * 7 + "wait:0.6 " + "down wait:0.5 " * 3 + "ret wait:1.2 ret wait:1")
        cam("shot", work / "on.png")
        cam("sh", "chmod 755 /tmp_network/emu_ring; (/tmp_network/emu_ring 120 > /tmp_network/ring.txt 2>&1 &)", "15")
        keys("m wait:11"); cam("shot", work / "movie.png")
        keys("1 wait:14"); cam("shot", work / "photo.png")
        keys("5 wait:4 m wait:2 " + "down wait:0.5 " * 3 + "ret wait:1.2 ret wait:1.5"); cam("shot", work / "off.png")
        logs = log(); cam("sh", "sync", "20")
    finally:
        run("zsh", "tools/cam.sh", "free", "raw"); print(f"place held for {time.time() - t0:.0f} s after the start", flush=True)
    files = card_files(img); (work / "log.txt").write_text(logs)
    for n, b in files.items(): (work / n).write_bytes(b)
    img.unlink(); shutil.rmtree(LAB / "emu/raw")
    good = [n in files and check(n, files[n], s) for n, s in (("RAWP0001.RPB", (384, 208)), ("RAWP0002.RPB", (352, 240)))]
    off = "rp_off" in logs; print("ok  switched off, thread ended" if off else "BAD no rp_off in the log"); print(logs)
    return 0 if all(good) and off else 1


if __name__ == "__main__":
    sys.exit(main())
