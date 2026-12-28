#!/usr/bin/env python3
"""Turn the files of the Motion Log mod (MOTION/C0012.MLG on the memory card) into .gcsv files for Gyroflow.

  motion_gyroflow.py FILE.MLG [more files or folders]     writes C0012.gcsv next to each file and says what is in it
  --clips FOLDER     put each .gcsv next to the clip of the same name instead (found anywhere below FOLDER)
  --turn DEGREES     calibrate: during this recording the camera was turned once by so many degrees (left or right,
                     about the upright axis); the scale is worked out from it and remembered for the next files
  --scale X          use this scale: radians per second for one step of the camera's numbers
  --raw              use the numbers of the stabiliser's packets instead of one value per picture, if they come more often

Only the Python standard library is needed.
"""
import argparse
import json
import math
import pathlib
import struct
import sys

HEAD = struct.Struct("<11I64sBBH12sI")          # the 128 bytes at the start of the file (struct head in motion_log.c)
PIC = struct.Struct("<Ihhhhhh")                 # time in microseconds, yaw, pitch, roll, focal length, sensor x, y ...
RAW = struct.Struct("<IhhhH")
SAVED = pathlib.Path.home() / ".motion_log.json"
FAST = 4.0                                      # so many seconds the mod looks as often as it can ("Test data"); after that 100 times per second


class Log:
    def __init__(self, data):
        if len(data) < HEAD.size:
            raise ValueError("too short")
        h = HEAD.unpack_from(data)
        if h[0] != 0x31474C4D or h[1] != HEAD.size or h[14] != 24:
            raise ValueError("not a Motion Log file")
        (_, _, n_pic, n_raw, self.lost, self.t_rec, self.t_first, self.t_stop, self.clock, self.looks, self.gap,
         cal, self.sensor_on, _, _, clip, n_dump) = h
        if len(data) != HEAD.size + n_pic * 24 + n_raw * 12 + n_dump * 136:
            raise ValueError("incomplete")
        self.clip = clip.split(b"\0")[0].decode("ascii", "replace")
        self.k, self.k_roll = struct.unpack_from("<HH", cal, 0x26)
        self.pics, self.raw, self.sensor = [], [], []
        at, end = HEAD.size, 0.0
        for i, s in enumerate(self.since(struct.unpack_from("<I", data, at + 24 * i)[0] for i in range(n_pic))):
            _, yaw, pitch, roll, focal, x, y = PIC.unpack_from(data, at + 24 * i)
            self.pics.append((s, yaw, pitch, roll, focal, x, y, data[at + 24 * i + 18]))
        at += 24 * n_pic
        for i, s in enumerate(self.since(struct.unpack_from("<I", data, at + 12 * i)[0] for i in range(n_raw))):
            _, a, b, c, tag = RAW.unpack_from(data, at + 12 * i)
            (self.raw if tag & 3 == 1 else self.sensor).append((s, a, b, c, tag))
        at += 12 * n_raw
        self.packets = [(s, data[at + 136 * i + 4], data[at + 136 * i + 8:at + 136 * i + 136])
                        for i, s in enumerate(self.since(struct.unpack_from("<I", data, at + 136 * i)[0] for i in range(n_dump)))]
        last = struct.unpack_from("<I", data, HEAD.size + 24 * (n_pic - 1))[0] if n_pic else self.t_rec
        self.length = (self.pics[-1][0] if n_pic else 0.0) + signed(self.t_stop - last) / 1e6

    def since(self, times):
        """Seconds since the recording began. The camera counts microseconds in 32 bits, which start again after 71 minutes."""
        last, s = self.t_rec, 0
        for n, t in enumerate(times):
            s += signed(t - last) if n == 0 else (t - last) & 0xFFFFFFFF
            last = t
            yield s / 1e6


def signed(d):
    d &= 0xFFFFFFFF
    return d - (1 << 32) if d >= 1 << 31 else d


def rate(rows):
    return (len(rows) - 1) / (rows[-1][0] - rows[0][0]) if len(rows) > 1 and rows[-1][0] > rows[0][0] else 0.0


def turned(rows, scale):
    """Angle about each axis over the whole recording, in degrees, with the resting value taken off."""
    out = []
    for k in (1, 2, 3):
        still = resting(rows, k)
        out.append(math.degrees(sum((b[0] - a[0]) * ((a[k] + b[k]) / 2 - still) for a, b in zip(rows, rows[1:])) * scale))
    return out


def resting(rows, k):
    """The value the gyro shows when the camera is still: the middle value of the quietest second."""
    n = max(3, int(rate(rows)))
    if len(rows) <= n:
        return sorted(r[k] for r in rows)[len(rows) // 2] if rows else 0
    best = min(range(0, len(rows) - n + 1, max(1, n // 4)), key=lambda i: max(r[k] for r in rows[i:i + n]) - min(r[k] for r in rows[i:i + n]))
    return sorted(r[k] for r in rows[best:best + n])[n // 2]


def default_scale(log):
    """From Sony's own conversion in the camera core (0x638d3fc0): speed on the sensor in thousandths of a millimetre per
    second = value * k * 71 * focal length / 32768.  Assumes that unit; --turn measures it."""
    return (log.k or 108) * 71 / 32768 / 1000


def gcsv(log, rows, scale):
    name = log.clip or "clip"
    out = ["GYROFLOW IMU LOG", "version,1.3", "id,sony_a7m3_motion_log", "orientation,XYZ", f"note,{name}", "vendor,Sony",
           "videofilename," + name + ".MP4", "tscale,0.000001", f"gscale,{scale:.9f}", "ascale,1", "t,gx,gy,gz"]
    still = [resting(rows, k) for k in (1, 2, 3)]
    for r in rows:                                               # Gyroflow: x = pitch, y = yaw, z = roll
        out.append(f"{round(r[0] * 1e6)},{r[2] - still[1]},{r[1] - still[0]},{r[3] - still[2]}")
    return "\n".join(out) + "\n"


def report(log, rows, scale, fixed):
    say = [f"{log.clip or '(no clip name)'}: {log.length:.1f} s, {len(log.pics)} pictures ({rate(log.pics):.1f} per second)"]
    if log.lost:
        say.append(f"  {log.lost} pictures did not fit into the memory and are missing at the end")
    early, late = [r for r in log.raw if r[0] < FAST], [r for r in log.raw if r[0] >= FAST + 0.5]
    if early:
        say.append(f"  the stabiliser sent {rate(early):.0f} different values per second in the first {FAST:.0f} seconds" + (f", {rate(late):.0f} per second were seen later" if len(late) > 1 else ""))
    else:
        say.append("  the stabiliser's packet never changed")
    if any(r[4] == 5 for r in log.raw):
        say.append("  its check sum was wrong at times")
    say.append(f"  second motion sensor: {'on, ' + format(rate(log.sensor), '.0f') + ' values per second' if log.sensor_on else 'not switched on in this camera'}")
    say.append(f"  longest pause between two looks {log.gap / 1000:.1f} ms")
    if rows and any(any(r[1:4]) for r in rows):
        a = turned(rows, scale)
        say.append(f"  turned in all: yaw {a[0]:+.1f}, pitch {a[1]:+.1f}, roll {a[2]:+.1f} degrees ({'measured scale' if fixed else 'scale not measured yet, see --turn'})")
    else:
        say.append("  all numbers are zero: the stabiliser was off or did not answer")
    return "\n".join(say)


def packets(log):
    """What the four packets of the stabiliser hold: how often each comes, and which 16-bit numbers in it move."""
    say = []
    for k in range(4):
        rows = [(t, struct.unpack(">64h", d)) for t, w, d in log.packets if w == k]
        early = [r for r in rows if r[0] < FAST]
        steps = sorted(b[0] - a[0] for a, b in zip(early, early[1:]))
        say.append(f"  packet {k + 1}: {len(rows)} kept, {rate(early):.1f} per second in the first {FAST:.0f} seconds" + (f", {steps[len(steps) // 2] * 1000:.2f} ms apart (middle value)" if steps else ""))
        for i in range(64):
            v = [r[1][i] for r in rows]
            if v and max(v) != min(v):
                say.append(f"    byte 0x{2 * i:02x}: {min(v)} .. {max(v)}, {len(set(v))} different values")
    return "\n".join(say)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", type=pathlib.Path)
    p.add_argument("--clips", type=pathlib.Path)
    p.add_argument("--turn", type=float)
    p.add_argument("--scale", type=float)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--packets", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args()
    files = [f for q in a.files for f in (sorted(x for x in q.rglob("*") if x.suffix.upper() == ".MLG" and not x.name.startswith("._")) if q.is_dir() else [q])]
    if not files:
        sys.exit("No .MLG files there.")
    if a.turn is not None and len(files) != 1:
        sys.exit("--turn needs exactly one file.")
    if a.turn is not None and not 20 <= abs(a.turn) <= 720:
        sys.exit("--turn: a turn between 20 and 720 degrees gives a useful result.")
    clips = {x.stem.upper(): x for x in a.clips.rglob("*") if x.suffix.upper() == ".MP4" and not x.name.startswith("._")} if a.clips else {}
    bad = 0
    for f in files:
        try:
            log = Log(f.read_bytes())
        except (OSError, ValueError) as e:
            print(f"{f.name}: skipped ({e})")
            bad += 1
            continue
        rows = log.raw if a.raw and rate(log.raw) > 1.5 * rate(log.pics) else log.pics
        scale, fixed = a.scale, bool(a.scale)
        if scale is None:
            try:
                scale, fixed = float(json.loads(SAVED.read_text())["scale"]), True
            except (OSError, ValueError, KeyError, TypeError):
                scale = default_scale(log)
        if a.turn is not None:
            one = turned(rows, 1.0)[0]
            if abs(one) < 1:
                sys.exit(f"{f.name}: no turn found in this recording.")
            scale, fixed = abs(a.turn / one), True
            SAVED.write_text(json.dumps({"scale": scale}))
            print(f"Scale measured: {scale:.9f} (Sony's own numbers suggest {default_scale(log):.9f}). Remembered in {SAVED}.")
        print(report(log, rows, scale, fixed))
        if a.packets:
            print(packets(log))
        if not rows:
            bad += 1
            continue
        to = clips.get(log.clip.upper(), f).with_suffix(".gcsv")
        if a.clips and log.clip.upper() not in clips:
            print(f"  no clip {log.clip}.MP4 below {a.clips}; written next to the log")
        to.write_text(gcsv(log, rows, scale))
        print(f"  -> {to}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
