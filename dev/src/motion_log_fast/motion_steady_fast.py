#!/usr/bin/env python3
# A copy of tools/motion/motion_steady.py that also uses the fast gyroscope record (FINE places per log picture). Made 27 Dec 2026.
"""Steadies a clip of the Sony A7 III with the numbers that the mod Motion Log kept while it was filmed.

  steady-clip.sh C0012.MP4            writes "C0012 steady.mov"; the clip itself is never changed

  --less-crop     keeps more of the picture: zooms in by at most 1.25 instead of 1.4 (a little less calm)
  --zoom 1.3      your own limit; less is used where less is enough
  --very-calm     slower, softer changes between standing still and panning
  --standing      the camera stayed in one place (tripod look)       } found out by itself,
  --walking       the camera moved through the room (gimbal look)    } unless you say it
  --1080          makes a 1080p file out of a 4K clip; there the zoom costs no sharpness
  --prores        ProRes 422 HQ for DaVinci Resolve instead of H.264 (about ten times larger)
  --log FILE      the motion log, if it is not next to the clip or in MOTION/ on the same card
  --to FOLDER     where the new file goes; otherwise next to the clip, or Movies/Motion Log if that is a memory card
"""
# GPL-3.0-only, like the mod. How it works, in the order of the program:
#   look        reads the pictures once: points followed from each picture to the next, places seen again up to 1.5 s later,
#               straight upright edges
#   Camera      the numbers of the log as smooth curves: how the camera turned, where the stabilised sensor was
#   start_of    which number of the log belongs to the first picture
#   fit         lens and rolling shutter, from the picture
#   upright     the true vertical, and what the turning sensor shows at rest (it wanders)
#   standing    what the picture still does once turning and sensor are taken out: moved, tilted, larger (camera in one place)
#   walking     the same for a camera that moves through the room
#   hold_path   the calm path: as still as the room around the picture allows
#   render      the new pictures
# Places in the picture are in pixels of a 1920 wide picture, from its middle; times are in pictures of the log.
import argparse
import collections
import concurrent.futures
import json
import math
import os
import pathlib
import shutil
import subprocess
import sys

import cv2
import numpy as np
from numba import njit

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "tools/motion")]
import motion_gyroflow as mg  # noqa: E402
import motion_gyroflow_fast as mf  # noqa: E402

FINE = 12                                         # places per log picture in the turning

cv2.setNumThreads(1)
WORKERS = 5
WIDE = 1920.0                                     # all places are in pixels of a picture this wide
SENSOR_MM = 35.6                                  # width of the picture on the sensor (1.2 and 1.5 times less in the cropped modes)
NODES = ((-0.4306, 0.1739), (-0.17, 0.3261), (0.17, 0.3261), (0.4306, 0.1739))       # mean over the exposure time


class Stop(Exception):
    """A reason, in words for the user, why a clip cannot be steadied."""


def say(text):
    print(text, flush=True)


# ---------------------------------------------------------------- the clip
class Clip:
    def __init__(self, path):
        self.path = path
        q = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], capture_output=True, text=True)
        try:
            info = json.loads(q.stdout)
            v = next(s for s in info["streams"] if s["codec_type"] == "video")
        except (ValueError, KeyError, StopIteration):
            raise Stop("this is not a video that can be read") from None
        self.w, self.h = int(v["width"]), int(v["height"])
        a, b = (int(x) for x in v["r_frame_rate"].split("/"))
        self.fps, self.rate = a / b, v["r_frame_rate"]
        self.count = int(v.get("nb_frames") or round(float(info["format"].get("duration", 0)) * self.fps))
        self.bits = int(info["format"].get("bit_rate") or 0)
        self.sound = any(s["codec_type"] == "audio" for s in info["streams"])
        self.data = any(s["codec_type"] == "data" for s in info["streams"])
        self.pixels = v.get("pix_fmt", "yuv420p").replace("yuvj", "yuv")
        self.full = v.get("color_range") == "pc" or "yuvj" in v.get("pix_fmt", "")
        self.tags = {k: v.get(k) for k in ("color_primaries", "color_transfer", "color_space")}
        self.scale = self.w / WIDE
        self.H = self.h / self.scale                          # height in our pixels
        if self.count < 1.5 * self.fps:
            raise Stop("it is shorter than a second and a half")

    def read(self, w, h, pixels, size, every=1):
        """The pictures one after another, as raw bytes of `size`."""
        filt = ["-vf", f"scale={w}:{h}:flags=area"] if (w, h) != (self.w, self.h) else []
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(self.path), "-map", "0:v:0", *filt, "-fps_mode", "passthrough", "-f", "rawvideo",
                              "-pix_fmt", pixels, "-"], stdout=subprocess.PIPE, bufsize=size)
        try:
            while True:
                raw = p.stdout.read(size)
                if len(raw) < size:
                    break
                yield raw
        finally:
            p.stdout.close()
            p.kill()
            p.wait()

    def exposure(self):
        """Exposure time in seconds (Sony writes it for every picture into the clip's data track), or None."""
        if not self.data:
            return None
        q = subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.path), "-map", "0:d:0", "-c", "copy", "-t", "20", "-f", "data", "-"], capture_output=True)
        found, at = [], q.stdout.find(b"\x81\x09\x00\x08")
        while at >= 0 and len(found) < 2000:
            a, b = int.from_bytes(q.stdout[at + 4:at + 8], "big"), int.from_bytes(q.stdout[at + 8:at + 12], "big")
            if a and b and 1e-5 < a / b < 0.3:
                found.append(a / b)
            at = q.stdout.find(b"\x81\x09\x00\x08", at + 12)
        return sorted(found)[len(found) // 2] if found else None


def find_log(clip, given):
    """The .MLG file of a clip: next to it, in a folder MOTION beside it, or on the card it lies on."""
    if given:
        return given
    name, seen = clip.stem.upper() + ".MLG", []
    here = clip.resolve().parent
    for up in [here, *list(here.parents)[:5]]:
        for folder in (up, up / "MOTION"):
            if folder.is_dir() and (folder.name.upper() == "MOTION" or folder == here):
                try:
                    seen += [x for x in folder.iterdir() if x.name.upper() == name]
                except OSError:
                    pass
        if seen or up == pathlib.Path.home() or up.parent == pathlib.Path("/Volumes"):
            break
    return seen[0] if seen else None


# ---------------------------------------------------------------- the log as curves (numba: these run for every point of every picture)
@njit(cache=True, nogil=True)
def cubic(v, x):
    x = min(max(x, 1.0), len(v) - 2.001)
    i = int(x)
    u = x - i
    a, b, c, d = v[i - 1], v[i], v[i + 1], v[i + 2]
    return b + 0.5 * u * (c - a + u * (2 * a - 5 * b + 4 * c - d + u * (3 * (b - c) + d - a)))


@njit(cache=True, nogil=True)
def mean(v, x, e):
    s = 0.0
    for o, w in NODES:
        s += w * cubic(v, x + o * e)
    return s


@njit(cache=True, nogil=True)
def rotation(a, b, c):
    """Turning by the vector (a, b, c): its length is the angle."""
    t = math.sqrt(a * a + b * b + c * c)
    s, k = (math.sin(t) / t, (1 - math.cos(t)) / (t * t)) if t > 1e-9 else (1.0, 0.5)
    m = np.empty((3, 3))
    m[0, 0], m[0, 1], m[0, 2] = 1 - k * (b * b + c * c), k * a * b - s * c, k * a * c + s * b
    m[1, 0], m[1, 1], m[1, 2] = k * a * b + s * c, 1 - k * (a * a + c * c), k * b * c - s * a
    m[2, 0], m[2, 1], m[2, 2] = k * a * c - s * b, k * b * c + s * a, 1 - k * (a * a + b * b)
    return m


@njit(cache=True, nogil=True)
def product(A, B):
    """A @ B for 3 x 3 (numba's own needs another library)."""
    m = np.empty((3, 3))
    for i in range(3):
        for j in range(3):
            m[i, j] = A[i, 0] * B[0, j] + A[i, 1] * B[1, j] + A[i, 2] * B[2, j]
    return m


# par: 0 place of picture 0 in the log, 1 log pictures per picture, 2 rolling shutter (from the top to the bottom of the picture),
#      3 exposure, 4 place of the sensor read so much later, 5 its turn, 6 height of the picture
@njit(cache=True, nogil=True)
def view(t, e, cum, Rs):
    """World -> camera at time t, mean over the exposure."""
    t, e = t * FINE, e * FINE
    i = int(min(max(t, 0.0), len(cum) - 2.0))
    m = rotation(mean(cum[:, 0], t, e) - cum[i, 0], mean(cum[:, 1], t, e) - cum[i, 1], mean(cum[:, 2], t, e) - cum[i, 2])
    return product(m, Rs[i])


@njit(cache=True, nogil=True)
def off_sensor(x, y, t, par, sh, sv, sr):
    """Place in the picture -> place without the stabilised sensor's own movement."""
    x -= mean(sh, 4 * (t + par[4]), 4 * par[3])
    y -= mean(sv, 4 * (t + par[4]), 4 * par[3])
    r = mean(sr, t + par[5], par[3])
    c, s = math.cos(r), math.sin(r)
    return c * x + s * y, c * y - s * x


@njit(cache=True, nogil=True)
def on_sensor(x, y, t, par, sh, sv, sr):
    r = mean(sr, t + par[5], par[3])
    c, s = math.cos(r), math.sin(r)
    return c * x - s * y + mean(sh, 4 * (t + par[4]), 4 * par[3]), s * x + c * y + mean(sv, 4 * (t + par[4]), 4 * par[3])


@njit(cache=True, nogil=True)
def follow(P, k1, Q, k2, F, par, cum, Rs, sh, sv, sr):
    """Where the places P of pictures k1 should be in pictures k2 if the camera only turned (Q: where they were seen; its rows give the times)."""
    out = np.empty((len(P), 2))
    for n in range(len(P)):
        t1, t2 = par[0] + par[1] * k1[n] + par[2] * P[n, 1] / par[6], par[0] + par[1] * k2[n] + par[2] * Q[n, 1] / par[6]
        x, y = off_sensor(P[n, 0], P[n, 1], t1, par, sh, sv, sr)
        A, B, f1, f2 = view(t1, par[3], cum, Rs), view(t2, par[3], cum, Rs), F[k1[n]], F[k2[n]]
        v = np.empty(3)
        for q in range(3):
            v[q] = A[0, q] * x / f1 + A[1, q] * y / f1 + A[2, q]
        a, b, c = B[0, 0] * v[0] + B[0, 1] * v[1] + B[0, 2] * v[2], B[1, 0] * v[0] + B[1, 1] * v[1] + B[1, 2] * v[2], B[2, 0] * v[0] + B[2, 1] * v[1] + B[2, 2] * v[2]
        out[n] = on_sensor(f2 * a / c, f2 * b / c, t2, par, sh, sv, sr)
    return out


@njit(cache=True, nogil=True)
def clean(P, k, F, par, cum, Rs, RK, sh, sv, sr):
    """Places in pictures k as they would be without rolling shutter and sensor movement: all rows taken at the picture's middle time."""
    out = np.empty((len(P), 2))
    for n in range(len(P)):
        t = par[0] + par[1] * k[n] + par[2] * P[n, 1] / par[6]
        x, y = off_sensor(P[n, 0], P[n, 1], t, par, sh, sv, sr)
        f, A, B = F[k[n]], view(t, par[3], cum, Rs), RK[k[n]]
        a = b = c = 0.0
        for q in range(3):
            v = A[0, q] * x / f + A[1, q] * y / f + A[2, q]
            a += B[0, q] * v
            b += B[1, q] * v
            c += B[2, q] * v
        out[n, 0], out[n, 1] = f * a / c, f * b / c
    return out


@njit(cache=True, nogil=True)
def source(X, Y, k, zoom, V, f, move, par, cum, Rs, RKk, sh, sv, sr):
    """Where in the camera's picture k the places X, Y of the steady picture come from. V: world -> steady camera; move: what the
    picture did beyond the turning (x, y, tilt, log of its size). The row decides the time and the time the row: three rounds."""
    ax, ay = np.empty(len(X)), np.empty(len(X))
    c, s, e = math.cos(move[2]), math.sin(move[2]), math.exp(move[3])
    for n in range(len(X)):
        v0, v1 = X[n] / (f * zoom), Y[n] / (f * zoom)
        w = [V[0, q] * v0 + V[1, q] * v1 + V[2, q] for q in range(3)]
        a = [RKk[r, 0] * w[0] + RKk[r, 1] * w[1] + RKk[r, 2] * w[2] for r in range(3)]
        x, y = f * a[0] / a[2] + move[0], f * a[1] / a[2] + move[1]
        x, y = e * (c * x - s * y) / f, e * (s * x + c * y) / f
        w = [RKk[0, q] * x + RKk[1, q] * y + RKk[2, q] for q in range(3)]
        px, py = 0.0, min(max(f * y, -par[6] / 2), par[6] / 2)
        for _ in range(3):
            t = par[0] + par[1] * k + par[2] * py / par[6]
            A = view(t, par[3], cum, Rs)
            z = A[2, 0] * w[0] + A[2, 1] * w[1] + A[2, 2] * w[2]
            px, py = on_sensor(f * (A[0, 0] * w[0] + A[0, 1] * w[1] + A[0, 2] * w[2]) / z, f * (A[1, 0] * w[0] + A[1, 1] * w[1] + A[1, 2] * w[2]) / z,
                               t, par, sh, sv, sr)
        ax[n], ay[n] = px, py
    return ax, ay


def rotations(v):
    """rotation() for many vectors at once."""
    t = np.sqrt((v * v).sum(-1)) + 1e-12
    s, k = np.sin(t) / t, (1 - np.cos(t)) / (t * t)
    a, b, c = v[..., 0], v[..., 1], v[..., 2]
    return np.stack([np.stack([1 - k * (b * b + c * c), k * a * b - s * c, k * a * c + s * b], -1), np.stack([k * a * b + s * c, 1 - k * (a * a + c * c), k * b * c - s * a], -1),
                     np.stack([k * a * c - s * b, k * b * c + s * a, 1 - k * (a * a + b * b)], -1)], -2)


@njit(cache=True)
def chain(d):
    """Frames from steps: out[0] = 1, out[i + 1] = d[i] out[i]."""
    out = np.empty((len(d) + 1, 3, 3))
    out[0] = np.eye(3)
    for i in range(len(d)):
        out[i + 1] = product(d[i], out[i])
    return out


SLOW = False                                      # True: leave the fast record out, to compare


class Camera:
    """What the log knows. Without a log (None): a camera that never turned; then the picture has to tell everything."""

    def __init__(self, log, clip):
        self.log = log
        if log is None:
            self.n = clip.count + 2
            self.beat, self.speed, self.rest, self.focal = 1 / clip.fps, np.zeros((self.n, 3)), np.zeros((self.n, 3)), np.zeros(self.n)
            self.place_h = self.place_v = np.zeros(4 * self.n)
            self.turn, self.down, self.fast = np.zeros(self.n), None, False
        else:
            self.n = log.number[-1] + 1
            x, self.beat = np.arange(self.n, dtype=float), log.beat
            get = lambda c, late=0.0: np.array(mg.smooth(log.number, [p[c] for p in log.pics], list(x - late / log.beat)))
            self.speed = np.stack([get(mg.UP), get(mg.SIDE), get(mg.TILT, mg.TILT_LATE)], 1)
            where, still = mg.rests(log)
            self.rest = np.stack([np.interp(x, where, [r[k] for r in still]) for k in range(3)], 1)
            self.focal = get(mg.FOCAL)
            grid = list(np.arange(4 * self.n) / 4)
            self.place_h, self.place_v = (np.array(mg.smooth(*log.series(q), grid)) for q in ("place_h", "place_v"))
            self.fast = sum(len(v) for v in log.fast.values()) > 3 * len(log.pics)
            where, v = log.series("turn")
            self.turn = np.array(mg.smooth(where, v, list(x))) if len(v) > 0.5 * len(log.pics) else np.zeros(self.n)
            where, v = log.series("gravity")
            # which way is down, in g and in the axes right, down, forward (the sensor itself shows what holds the camera up)
            self.down = np.stack([sign * np.interp(x, where, [a[k] for a in v]) / mg.GRAVITY for k, sign in ((0, 1), (1, -1), (2, -1))], 1) if len(v) > 0.8 * len(log.pics) else None
        self.more = np.zeros((FINE * (self.n - 1) + 1, 3))              # what the 60 values per second do not show
        if getattr(log, "runs", None) and not SLOW:
            for places, *fast in log.runs:
                for q, k in enumerate((mg.UP, mg.SIDE, mg.TILT)):
                    if fast[q]:
                        late = mg.TILT_LATE / log.beat if q == 2 else 0.0
                        a, b = math.ceil((places[0] + late) * FINE), min(len(self.more) - 1, math.floor((places[-1] + late) * FINE))
                        at = [i / FINE - late for i in range(max(0, a), b + 1)]
                        if at:
                            self.more[max(0, a):b + 1, q] = np.array(mg.line(places, fast[q], at)) - np.array(mg.smooth(log.number, [p[k] for p in log.pics], at))
        self.axes = 0.0 if log is None else mg.AXES
        self.turned()

    def turned(self):
        """The turning put together: cum = angles turned so far (as the world turns against the camera), Rs = world -> camera at every log picture."""
        w = -(self.speed - self.rest) * [mg.STEP, mg.STEP, mg.TILT_STEP] * self.beat
        c, s = math.cos(self.axes), math.sin(self.axes)
        w[:, 0], w[:, 1] = c * w[:, 0] - s * w[:, 1], s * w[:, 0] + c * w[:, 1]
        p = np.pad(w, ((1, 1), (0, 0)), "edge")
        step = (13 * (p[1:-2] + p[2:-1]) - p[:-3] - p[3:]) / 24          # a smooth curve through four values, not straight lines
        self.cum = np.concatenate([np.zeros((1, 3)), np.cumsum(step, 0)])
        self.Rs = chain(rotations(step))
        x = np.arange(len(self.more)) / FINE
        i = np.minimum(x.astype(int), self.n - 2)
        u = (x - i)[:, None]
        a, b_, c_, d = p[i], p[i + 1], p[i + 2], p[i + 3]
        extra = -self.more * [mg.STEP, mg.STEP, mg.TILT_STEP] * self.beat
        extra[:, 0], extra[:, 1] = c * extra[:, 0] - s * extra[:, 1], s * extra[:, 0] + c * extra[:, 1]
        fine = b_ + 0.5 * u * (c_ - a + u * (2 * a - 5 * b_ + 4 * c_ - d + u * (3 * (b_ - c_) + d - a))) + extra
        step = (fine[1:] + fine[:-1]) / 2 / FINE
        self.fcum = np.concatenate([np.zeros((1, 3)), np.cumsum(step, 0)])
        self.fRs = chain(rotations(step))

    def pack(self, sizes):
        """The arrays for the functions above. sizes: pixels per step of the sensor's place."""
        return self.fcum, self.fRs, self.place_h * sizes, -self.place_v * sizes, self.turn * mg.TURN_STEP


class Model:
    """Camera and clip together: which log picture belongs to which picture, how long the lens is (F: pixels, per picture)."""

    def __init__(self, cam, clip, n, per, exposure):
        self.cam, self.n, self.fps, self.H = cam, n, clip.fps, clip.H
        self.par = np.array([0.0, per, 0.35 * per, min(1.2 * per, (exposure or 0.5 / clip.fps) / cam.beat), -mg.PLACE_LATE / cam.beat, -mg.TURN_LATE / cam.beat, clip.H])
        self.f, self.crop = 0.0, 1.0

    def set(self, f, start, shutter):
        self.f = f
        self.par[0], self.par[2] = start, shutter
        t = np.clip(start + self.par[1] * np.arange(self.n), 0, self.cam.n - 1)
        mm = np.interp(t, np.arange(self.cam.n), self.cam.focal)
        middle = float(np.median(mm))
        zoomed = middle > 0 and np.ptp(mm) > 0.04 * middle                 # somebody turned the zoom ring
        self.F = f * (smooth(mm, 0.4 * self.fps) / middle if zoomed else np.ones(self.n))
        self.zoomed = zoomed
        self.arrays = self.cam.pack(mg.PLACE_MM * WIDE / SENSOR_MM * self.crop)
        self.views()

    def views(self):
        self.arrays = (self.cam.fcum, self.cam.fRs, *self.arrays[2:])
        t = self.par[0] + self.par[1] * np.arange(self.n)
        self.RK = np.stack([view(x, self.par[3], self.cam.fcum, self.cam.fRs) for x in t])

    def clean(self, P, k):
        return clean(P, k, self.F, self.par, self.cam.fcum, self.cam.fRs, self.RK, *self.arrays[2:])

    def follow(self, P, k1, Q, k2):
        return follow(P, k1, Q, k2, self.F, self.par, *self.arrays)


def smooth(v, width):
    """A soft mean over `width` values; the ends go on as they were heading."""
    k = max(3, int(width)) | 1
    w = np.hanning(k + 2)[1:-1]
    w /= w.sum()
    one = v.ndim == 1
    v = v[:, None] if one else v
    pad = min(k // 2, len(v) - 1)
    out = np.stack([np.convolve(np.pad(np.pad(v[:, j], pad, "reflect", reflect_type="odd"), k // 2 - pad, "edge"), w, "valid") for j in range(v.shape[1])], 1)
    return out[:, 0] if one else out


# ---------------------------------------------------------------- what the pictures show
AW = 960                                          # points are followed in pictures this wide
MOST = 240                                        # points kept per pair of pictures; more tell nothing new


def points(a, b, k):
    """Points of picture a found again in b, in every part of the picture: rows of (k, x, y, x, y)."""
    found = []
    h = a.shape[0]
    for r in range(6):
        p = cv2.goodFeaturesToTrack(a[r * h // 6:(r + 1) * h // 6], 60, 0.01, 10)
        if p is not None:
            p[:, 0, 1] += r * h // 6
            found.append(p)
    if not found:
        return np.zeros((0, 5), np.float32)
    p = np.concatenate(found)
    how = dict(winSize=(21, 21), maxLevel=4, criteria=(3, 40, 0.005))
    q, s1, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, **how)
    back, s2, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **how)
    ok = (s1.ravel() == 1) & (s2.ravel() == 1) & (np.abs(back - p).reshape(-1, 2).max(1) < 0.25)
    p, q = p.reshape(-1, 2)[ok], q.reshape(-1, 2)[ok]
    if len(p) >= 12:
        F, good = cv2.findHomography(p, q, cv2.RANSAC, 1.0)
        if F is not None:
            p, q = p[good.ravel() == 1], q[good.ravel() == 1]
    s, mid, some = WIDE / a.shape[1], np.array([a.shape[1], a.shape[0]]) / 2, spread_out(len(p))
    p, q = p[some], q[some]
    return np.c_[np.full(len(p), k), (p + 0.5 - mid) * s, (q + 0.5 - mid) * s].astype(np.float32)


def spread_out(n):
    return np.arange(n) if n <= MOST else np.linspace(0, n - 1, MOST).astype(int)


def marks(g):
    """Places that can be recognised again later (SIFT)."""
    s = 1280 / g.shape[1]
    a, d = cv2.SIFT_create(1500, contrastThreshold=0.02).detectAndCompute(cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), None)
    return None if d is None or len(a) < 30 else (np.array([x.pt for x in a], np.float32), d.astype(np.uint8), WIDE / 1280, (1280 / 2, g.shape[0] * s / 2))


def again(i, j, A, B):
    """The same places in the pictures i and j: rows of (i, j, x, y, x, y)."""
    none = np.zeros((0, 6), np.float32)
    if A is None or B is None:
        return none
    m = [x for x, y in cv2.BFMatcher().knnMatch(A[1].astype(np.float32), B[1].astype(np.float32), k=2) if x.distance < 0.72 * y.distance]
    if len(m) < 20:
        return none
    s, mid = A[2], np.array(A[3]) - 0.5
    p, q = (A[0][[x.queryIdx for x in m]] - mid) * s, (B[0][[x.trainIdx for x in m]] - mid) * s
    _, ok = cv2.findHomography(p, q, cv2.RANSAC, 4.0)
    if ok is None or ok.sum() < 20:
        return none
    ok = np.flatnonzero(ok.ravel())
    ok = ok[spread_out(len(ok))]
    return np.c_[np.full(len(ok), i), np.full(len(ok), j), p[ok], q[ok]].astype(np.float32)


EDGES = 5                                         # times a second


def edges(g):
    """Long straight edges that stand nearly upright in the picture: rows of (x, y, x, y)."""
    g = cv2.createCLAHE(3.0, (8, 8)).apply(cv2.GaussianBlur(g, (0, 0), 1.2))
    found = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD, 0.8).detect(g)[0]
    if found is None:
        return np.zeros((0, 4))
    s, mid = WIDE / g.shape[1], np.array([g.shape[1], g.shape[0]] * 2) / 2 - 0.5
    v = (found.reshape(-1, 4) - mid) * s
    d = v[:, 2:] - v[:, :2]
    return v[(np.hypot(*d.T) > 90) & (np.abs(d[:, 0]) < math.tan(math.radians(22)) * np.abs(d[:, 1]))]


def look(clip):
    """Reads the clip once. Returns the number of pictures, points followed, places seen again, edges {picture: lines}."""
    h = round(clip.H)
    jobs, tracks, pairs, lines, seen = collections.deque(), [], [], {}, collections.OrderedDict()
    every, upright_every = max(1, round(0.1 * clip.fps)), max(1, round(clip.fps / EDGES))
    apart = [max(1, round(s * clip.fps / every)) * every for s in (0.2, 0.4, 0.7, 1.5)]
    small = lambda g: cv2.createCLAHE(2.0, (8, 8)).apply(cv2.resize(g, (AW, round(AW * h / 1920)), interpolation=cv2.INTER_AREA))
    finer = lambda g: marks(cv2.createCLAHE(2.0, (8, 8)).apply(g))

    def done(wait):
        while jobs and (wait or len(jobs) > 6 * WORKERS or jobs[0][1].done()):
            kind, job, k = jobs.popleft()
            r = job.result()
            if kind == "points":
                tracks.append(r)
            elif kind == "pairs":
                pairs.append(r)
            else:
                lines[k] = r

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as run:
        last, n, told = None, 0, 0
        for raw in clip.read(1920, h, "gray", 1920 * h):
            g = np.frombuffer(raw, np.uint8).reshape(h, 1920)
            now = run.submit(small, g)
            if last is not None:
                jobs.append(("points", run.submit(lambda a, b, k: points(a.result(), b.result(), k), last, now, n - 1), n - 1))
            if n % every == 0:
                seen[n] = run.submit(finer, g)
                for d in apart:
                    if n - d in seen:
                        jobs.append(("pairs", run.submit(lambda i, j, a, b: again(i, j, a.result(), b.result()), n - d, n, seen[n - d], seen[n]), n))
                while next(iter(seen)) < n - max(apart):
                    seen.popitem(last=False)
            if n % upright_every == 0:
                jobs.append(("edges", run.submit(edges, g), n))
            last, n = now, n + 1
            done(False)
            if clip.count and n * 10 // clip.count > told and clip.count > 1500:
                told = n * 10 // clip.count
                say(f"  {min(told, 10) * 10} % of the pictures looked at")
        done(True)
    if n < 1.5 * clip.fps:
        raise Stop("its pictures cannot be read")
    join = lambda v, c: np.concatenate(v).astype(float) if v else np.zeros((0, c))
    return n, join(tracks, 5), join(pairs, 6), lines


# ---------------------------------------------------------------- where the clip begins in the log
def typical(T, n):
    """The middle movement of the points from each picture to the next, and whether there were enough."""
    d, ok, k = np.zeros((n - 1, 2)), np.zeros(n - 1, bool), T[:, 0].astype(int)
    at = np.searchsorted(k, np.arange(n))
    for i in range(n - 1):
        if at[i + 1] - at[i] >= 20:
            d[i], ok[i] = np.median(T[at[i]:at[i + 1], 3:5] - T[at[i]:at[i + 1], 1:3], 0), True
    return d, ok


def start_of(cam, d, ok, per, f, steps):
    """Which place in the log belongs to picture 0: the one where the turning looks most like the movement of the picture.
    The whole log is searched. Returns (how alike -1..1, how alike the best other place is, place, length of the lens against f)."""
    x = np.arange(4 * cam.n) / 4
    turn = [np.interp(x, np.arange(cam.n), cam.cum[:, q]) for q in range(2)]
    path = np.stack([f * turn[1] + cam.place_h * steps, -f * turn[0] - cam.place_v * steps], 1)
    # both without what is slower than about a second: resting values and walking would disturb
    width = max(9, round(1.0 / (cam.beat * per)))
    quick = lambda v: v - smooth(v, width)
    m = quick(np.where(ok[:, None], d, 0)) * ok[:, None]
    lim = 4 * np.median(np.abs(m[ok])) / 0.6745 + 1e-6
    short, N, best, curves = np.clip(m, -lim, lim), len(m), [], []
    for phase in range(4):
        at = np.arange(0, cam.n - 1.001, per) + phase / 4
        at = at[at <= cam.n - 1]
        curves.append(quick(np.diff(np.stack([np.interp(at, x, path[:, j]) for j in range(2)], 1), axis=0)))
        s = np.clip(curves[-1], -1.5 * lim, 1.5 * lim)
        L = len(s)
        size = 1 << (N + L).bit_length()
        four = lambda v: np.fft.rfft(v, size, axis=0)
        cross = lambda a, b: np.fft.irfft(np.conj(four(a)) * four(b), size, axis=0)          # sum over k of a[k] b[k + o]
        top = cross(short, s).sum(1)
        mine, its, both = cross((short ** 2).sum(1), np.ones(L)), cross(ok.astype(float), (s ** 2).sum(1)), cross(ok.astype(float), np.ones(L))
        o = np.arange(size)
        o = np.where(o >= size // 2, o - size, o)
        like = np.where(both > min(0.5 * ok.sum(), 6 / (cam.beat * per)), top / np.sqrt(np.maximum(mine * its, 1e-9)), -1)
        best += [(like[q], phase, int(o[q])) for q in np.argsort(-like)[:60]]
    best.sort(reverse=True)
    r, phase, o = best[0]
    place = lambda phase, o: o * per + phase / 4
    other = max([b[0] for b in best if abs(place(*b[1:]) - place(phase, o)) > max(3, 0.12 / cam.beat)], default=0.0)
    k = np.arange(max(0, -o), min(N, len(curves[phase]) - o))
    a, b = m[k], curves[phase][k + o]
    fair = (np.abs(a) < lim) & (np.abs(b) < 1.2 * lim) & ok[k][:, None]
    return r, other, place(phase, o), float((a * b * fair).sum() / max(1e-9, (b * b * fair).sum()))


def fit(mod, T, f_near, f_may):
    """Lens, start, rolling shutter, the turning sensor's axes and its resting values so that the turning explains how the points moved.
    Whatever else changes slowly (walking) is taken out with a movement of its own that may change every 0.15 s."""
    k = T[:, 0].astype(int)
    rng = np.random.default_rng(1)
    pick = np.sort(rng.permutation(len(T))[:60000])
    if mod.n > 75 * mod.fps:                                              # a long clip: its first, middle and last 20 seconds
        s = 20 * mod.fps
        parts = np.concatenate([np.flatnonzero((k >= a) & (k < a + s)) for a in (0, mod.n / 2 - s / 2, mod.n - s)])
        pick = np.sort(parts[rng.permutation(len(parts))[:60000]])
    k, a, b = k[pick], T[pick, 1:3], T[pick, 3:5]
    use = np.unique(k)
    row = np.searchsorted(use, k)
    knot, place = np.unique(np.floor(use / (0.15 * mod.fps)).astype(int), return_inverse=True)
    share = use / (0.15 * mod.fps) - np.floor(use / (0.15 * mod.fps))
    K = 4 * (len(knot) + 1)
    cols = np.zeros((len(b), 2, 4))
    cols[:, 0, 0] = cols[:, 1, 1] = 1
    cols[:, :, 2] = np.c_[-b[:, 1], b[:, 0]] / 500
    cols[:, :, 3] = b / 500
    first = np.searchsorted(row, np.arange(len(use)))
    U = 6                                                                 # unknowns besides the slow movement
    rest = mod.cam.rest
    x, near = np.array([mod.f, mod.par[0], mod.par[2], mod.cam.axes, 0, 0]), np.array([f_near, mod.par[0], 0.4 * mod.par[1], mg.AXES, 0, 0])
    may, step = np.array([f_may * f_near, 2.0, 0.4 * mod.par[1], 0.01, 10, 30]), np.array([2.0, 0.004, 0.004, 0.001, 0.5, 0.5])
    most = np.array([0.05 * f_near, 0.6, 0.1 * mod.par[1], 0.02, 20, 20])         # change per round

    def left(x):
        mod.cam.axes, mod.cam.rest = x[3], rest + [x[4], x[5], 0]
        mod.cam.turned()
        mod.set(*x[:3])
        return b - mod.follow(a, k, b, k + 1)

    slow, cost = np.zeros(K), None
    for turn in range(16):
        e = left(x)
        J = np.stack([(e - left(x + step * (np.arange(U) == q))) / step[q] for q in range(U)], 2)
        for _ in range(3):
            now = np.stack([slow[4 * place + q] * (1 - share) + slow[4 * place + 4 + q] * share for q in range(4)], 1)
            r = e - np.einsum("nij,nj->ni", cols, now[row])
            h = np.hypot(*r.T)
            scale = max(0.12, 1.2 * np.median(h), 1.5 * 0.5 ** turn)          # generous at first, or a wrong lens makes every pan look like a disturbance
            w = 1 / (1 + (h / (2 * scale)) ** 2) ** 2 / scale ** 2
            A = np.concatenate([cols, J], 2)
            M = np.add.reduceat(np.einsum("nki,n,nkj->nij", A, w, A), first, 0)
            y = np.add.reduceat(np.einsum("nki,n,nk->ni", A, w, e), first, 0)
            S, z = np.zeros((K + U, K + U)), np.zeros(K + U)
            for n in range(len(use)):
                i0, u = 4 * place[n], share[n]
                C = np.zeros((4 + U, 8 + U))
                C[range(4), range(4)], C[range(4), range(4, 8)], C[range(4, 4 + U), range(8, 8 + U)] = 1 - u, u, 1
                ix = np.r_[i0:i0 + 8, K:K + U]
                S[np.ix_(ix, ix)] += C.T @ M[n] @ C
                z[ix] += C.T @ y[n]
            S[np.arange(K), np.arange(K)] += 1e-3
            S[np.arange(K, K + U), np.arange(K, K + U)] += may ** -2.0
            z[K:] += (near - x) / may ** 2
            got = np.linalg.solve(S, z)
            slow = got[:K]
        d = np.clip(got[K:], -most, most)
        x = x + d
        x[2] = np.clip(x[2], 0.02 * mod.par[1], 1.1 * mod.par[1])
        cost = float(np.median(h))
        if turn > 3 and np.all(np.abs(d) < [0.3, 0.002, 0.002, 0.0002, 0.05, 0.05]):
            break
    left(x)
    sure = np.sqrt(np.diag(np.linalg.inv(S))[K:]) * 3
    return cost, sure


# ---------------------------------------------------------------- the true vertical
def edge_uprights(mod, lines):
    """The vertical as the upright edges in the pictures show it: rows of (picture, direction 'down' in the camera's axes)."""
    rows = []
    for k, ln in sorted(lines.items()):
        if len(ln) < 6 or k >= mod.n:
            continue
        L = np.hypot(*(ln[:, 2:] - ln[:, :2]).T)
        ln, L = ln[np.argsort(-L)[:60]], np.sort(L)[::-1][:60]
        kk = np.full(len(ln), k)
        ray = lambda p: np.c_[mod.clean(p, kk) / mod.F[k], np.ones(len(p))]
        nn = np.cross(ray(ln[:, :2]), ray(ln[:, 2:]))
        nn /= np.linalg.norm(nn, axis=1, keepdims=True)
        i, j = np.triu_indices(len(nn), 1)
        u = np.cross(nn[i], nn[j])
        q = np.linalg.norm(u, axis=1)
        u = u[q > 0.03] / q[q > 0.03, None]
        if not len(u):
            continue
        u *= np.sign(u[:, 1:2])                                           # y points down
        score = (L[:, None] * np.maximum(0, 1 - (np.abs(nn @ u.T) / 0.004) ** 2)).sum(0)
        u = u[np.argmax(score)]
        for _ in range(10):
            w = L / (1 + ((nn @ u) / 0.0015) ** 2)
            size, V = np.linalg.eigh((nn * w[:, None]).T @ nn)
            u = V[:, 0] * np.sign(V[1, 0])
        good = np.abs(nn @ u) < 0.003
        if good.sum() >= 6 and L[good].sum() > 1500 and size[1] / w.sum() > 2e-3:
            rows.append((k, *u))
    return np.array(rows).reshape(-1, 4)


def upright(mod, E, rests=True):
    """Corrects what the turning sensor shows at rest until the vertical stays where it is while the camera turns (not with rests=False),
    and returns the direction 'down' in the world (the axes of the first log picture), or None. The vertical comes from the edges E and
    the gravity sensor."""
    cam = mod.cam
    if cam.log is None:
        return None
    t, v, sure = [], [], []
    mod.edges = len(E) >= max(6, 0.15 * EDGES * mod.n / mod.fps)          # enough of them all over the clip
    if mod.edges:
        t.append(mod.par[0] + mod.par[1] * E[:, 0])
        v.append(E[:, 1:4])
        sure.append(np.full(len(E), 0.008))                               # half a degree
    if cam.down is not None:
        g = smooth(cam.down, 0.2 / cam.beat)
        size = np.linalg.norm(g, axis=1)
        q = np.arange(0, cam.n, max(1, round(0.1 / cam.beat)))
        shaken = smooth(np.abs(size - 1), 1.0 / cam.beat)[q]
        t.append(q.astype(float))
        v.append(g[q] / size[q, None])
        sure.append(np.sqrt(0.02 ** 2 + (12 * shaken) ** 2) if len(t) > 1 else 0.02 + 3 * shaken)
    if not t:
        return None
    t, v, sure = np.concatenate(t), np.concatenate(v), np.concatenate(sure)
    ok = (t >= 0) & (t < cam.n - 1)
    t, v, sure = t[ok], v[ok], sure[ok]
    if len(t) < 8:
        return None
    long = cam.n * cam.beat
    knots = np.linspace(0, cam.n - 1, max(2, round(long / 12) + 1))
    x = np.arange(cam.n)
    hats = np.stack([np.interp(x, knots, np.eye(len(knots))[j]) for j in range(len(knots))], 1)
    # may differ from the first guess by; tilt may wander more
    may = np.array([4.0, 4.0, 60.0]) if cam.down is not None else np.array([8.0, 8.0, 150.0])
    c, s = math.cos(cam.axes), math.sin(cam.axes)
    sizes = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) * np.array([mg.STEP, mg.STEP, mg.TILT_STEP]) * cam.beat
    base, corr, down, weight = cam.rest.copy(), np.zeros((len(knots), 3)), None, np.ones(len(t))
    for _ in range(8):
        cam.rest = base + hats @ corr
        cam.turned()
        i = np.minimum(t.astype(int), cam.n - 2)
        u = t - i
        world = np.einsum("nji,nj->ni", cam.Rs[i], v) * (1 - u)[:, None] + np.einsum("nji,nj->ni", cam.Rs[i + 1], v) * u[:, None]
        if down is None:
            down = np.median(world, 0)
        down = down / np.linalg.norm(down)
        # one step more at rest turns the world by so much: columns (time, world axis, sensor axis)
        turn = np.swapaxes(cam.Rs, 1, 2) @ sizes
        run = np.cumsum(turn[:, :, None, :] * hats[:, None, :, None], 0)[i]            # time, world, knot, axis
        cols = np.cross(run, down[None, :, None, None], axisa=1, axisb=1, axisc=1).reshape(len(t), 3, -1)
        A = np.concatenate([np.repeat(np.eye(3)[None], len(t), 0), cols], 2)
        r = world - down
        for _ in range(4):
            w = weight / sure ** 2 / 8
            M = np.einsum("nki,n,nkj->ij", A, w, A)
            y = np.einsum("nki,n,nk->i", A, w, r)
            far = np.tile(may, len(knots)) ** -2.0
            M[np.arange(3), np.arange(3)] += 1e-3
            M[np.arange(3, len(M)), np.arange(3, len(M))] += far if rests else 1e12
            y[3:] -= far * corr.ravel() if rests else 0
            got = np.linalg.solve(M, y)
            left = np.linalg.norm(r - np.einsum("nki,i->nk", A, got), axis=1)
            weight = 1 / (1 + (left / (2.5 * sure)) ** 2)
        down = down + got[:3]
        corr = corr + got[3:].reshape(-1, 3)
        if np.abs(got[3:]).max() < 0.05:
            break
    cam.rest = base + hats @ corr
    cam.turned()
    mod.views()
    return down / np.linalg.norm(down)


# ---------------------------------------------------------------- what the turning does not explain
def undo(P, move):
    """Clean places -> places as if the camera had only turned (move: rows of x, y, tilt, log of the size)."""
    c, s, e = np.cos(move[:, 2]), np.sin(move[:, 2]), np.exp(-move[:, 3])
    return np.stack([e * (c * P[:, 0] + s * P[:, 1]), e * (c * P[:, 1] - s * P[:, 0])], 1) - move[:, :2]


def turn_into(mod, P, i, j):
    """Clean places of pictures i as they appear in pictures j when the camera only turned."""
    v = np.einsum("nji,nj->ni", mod.RK[i], np.c_[P / mod.F[i][:, None], np.ones(len(P))])
    v = np.einsum("nij,nj->ni", mod.RK[j], v)
    return v[:, :2] / v[:, 2:] * mod.F[j][:, None], v[:, 2]


def step_by_step(mod, T):
    """From each picture to the next: how far it moved (x, y), tilted and grew beyond the turning."""
    k = T[:, 0].astype(int)
    a, b = mod.clean(T[:, 1:3], k), mod.clean(T[:, 3:5], k + 1)
    a, _ = turn_into(mod, a, k, k + 1)
    D = np.zeros((mod.n - 1, 4))
    at = np.searchsorted(k, np.arange(mod.n))
    for n in range(mod.n - 1):
        P, Q = a[at[n]:at[n + 1]], b[at[n]:at[n + 1]]
        if len(P) < 15:
            D[n] = D[n - 1] if n else 0
            continue
        cell = (np.clip((P[:, 0] + 960) // 240, 0, 7) * 5 + np.clip((P[:, 1] + mod.H / 2) // (mod.H / 5), 0, 4)).astype(int)
        even = 1 / np.sqrt(np.bincount(cell, minlength=40)[cell])
        X = np.zeros((2 * len(P), 4))
        X[::2, 0] = X[1::2, 1] = 1
        X[::2, 2], X[1::2, 2], X[::2, 3], X[1::2, 3] = -P[:, 1], P[:, 0], P[:, 0], P[:, 1]
        y, x = (Q - P).ravel(), np.array([*np.median(Q - P, 0), 0, 0])
        for _ in range(12):
            h = np.hypot(*(y - X @ x).reshape(-1, 2).T)
            w = np.repeat(even / (1 + (h / max(0.3, 1.5 * np.median(h))) ** 2), 2)
            x = np.linalg.solve(X.T @ (X * w[:, None]) + np.diag([1e-6, 1e-6, 1.0, 1.0]), X.T @ (y * w))
        D[n] = x
    return D


def walking(mod, D):
    """The camera moves through the room: things grow and shift, and that stays. Only what is faster is taken out.
    Returns move (rows of x, y, tilt, log of the size) and the shift as angles."""
    way = np.concatenate([np.zeros((1, 4)), np.cumsum(D, 0)])
    move = np.zeros((mod.n, 4))
    quick = [3] if mod.cam.log else [2, 3]                                # the turning sensor knows the tilt better than the picture does
    move[:, quick] = way[:, quick] - smooth(way[:, quick], 1.5 * mod.fps)
    return move, way[:, :2] / mod.F[:, None]


def solve_chain(blocks, side, y):
    """Solves a system in which every block of pictures only knows its neighbours (block Cholesky)."""
    n, L, C = len(blocks), [], []
    z = [v.copy() for v in y]
    for b in range(n):
        D = blocks[b].copy()
        if b:
            C.append(np.linalg.solve(L[b - 1], side[b - 1].T).T)
            D -= C[-1] @ C[-1].T
            z[b] -= C[-1] @ z[b - 1]
        L.append(np.linalg.cholesky(D))
        z[b] = np.linalg.solve(L[b], z[b])
    for b in reversed(range(n)):
        if b + 1 < n:
            z[b] -= C[b].T @ z[b + 1]
        z[b] = np.linalg.solve(L[b].T, z[b])
    return np.concatenate(z)


def standing(mod, T, G):
    """The camera stays in one place. Every picture gets a small shift, tilt and size of its own, so that points followed to the next
    picture and places seen again up to 1.5 s later all fit together. The gyroscope is only trusted for the turning."""
    thin = np.concatenate([np.arange(a, b, max(1, math.ceil((b - a) / 150))) for a, b in zip(*(np.searchsorted(T[:, 0], np.arange(mod.n) + o) for o in (0, 1)))])
    A = np.concatenate([np.c_[T[thin, 0], T[thin, 0] + 1, T[thin, 1:5]], G])
    far = np.r_[np.zeros(len(thin), bool), np.ones(len(G), bool)]
    o = np.lexsort((A[:, 1], A[:, 0]))
    A, far = A[o], far[o]
    i, j = A[:, 0].astype(int), A[:, 1].astype(int)
    ok = j < mod.n
    A, far, i, j = A[ok], far[ok], i[ok], j[ok]
    a, b = mod.clean(A[:, 2:4], i), mod.clean(A[:, 4:6], j)
    R = np.einsum("nij,nkj->nik", mod.RK[j], mod.RK[i])
    first = np.flatnonzero(np.r_[True, (np.diff(i) != 0) | (np.diff(j) != 0)])
    pi, pj = i[first], j[first]
    B = int((pj - pi).max()) + 1                                          # pictures per block
    move, sure, hold = np.zeros((mod.n, 4)), np.where(far, 1.0, 0.35), np.array([1e-6, 1e-6, 30.0, 300.0])
    fi, fj = mod.F[i][:, None], mod.F[j][:, None]

    def slope(P, m):
        q = P + m[:, :2]
        out = np.zeros((len(P), 2, 4))
        out[:, 0, 0] = out[:, 1, 1] = -1
        out[:, 0, 2], out[:, 1, 2], out[:, :, 3] = q[:, 1], -q[:, 0], -q
        return out

    for turn in range(14):
        Pa, Pb = undo(a, move[i]), undo(b, move[j])
        v = np.einsum("nij,nj->ni", R, np.c_[Pa / fi, np.ones(len(Pa))])
        Pm = v[:, :2] / v[:, 2:] * fj
        r = Pb - Pm
        dm = (R[:, :2, :2] - (Pm / fj)[:, :, None] * R[:, 2:3, :2]) / v[:, 2:, None] * (fj / fi)[:, :, None]
        w = 1 / (1 + (np.hypot(*r.T) / sure) ** 2) / sure ** 2 / np.where(far, 3.0, 1.0)
        K = np.concatenate([-np.einsum("nij,njk->nik", dm, slope(Pa, move[i])), slope(Pb, move[j])], 2)
        M = np.add.reduceat(np.einsum("nki,n,nkj->nij", K, w, K, optimize=True), first, 0)
        g = np.add.reduceat(np.einsum("nki,n,nk->ni", K, w, r, optimize=True), first, 0)
        nb = math.ceil(mod.n / B)
        size = [4 * (min(mod.n, (q + 1) * B) - q * B) for q in range(nb)]
        blocks = [np.diag(np.tile(hold, s // 4)) for s in size]
        side = [np.zeros((size[q + 1], size[q])) for q in range(nb - 1)]
        # three right sides: the corrections, and what happens when all pictures are tilted or enlarged together (to take that out again)
        y = [np.stack([-(np.tile(hold, s // 4) * move[q * B:q * B + s // 4].ravel()), np.tile([0.0, 0, 1, 0], s // 4), np.tile([0.0, 0, 0, 1], s // 4)], 1) for q, s in enumerate(size)]
        for p, q, m, d in zip(pi, pj, M, g):
            bp, bq = p // B, q // B
            sp, sq = slice(4 * (p - bp * B), 4 * (p - bp * B) + 4), slice(4 * (q - bq * B), 4 * (q - bq * B) + 4)
            blocks[bp][sp, sp] += m[:4, :4]
            blocks[bq][sq, sq] += m[4:, 4:]
            y[bp][sp, 0] -= d[:4]
            y[bq][sq, 0] -= d[4:]
            if bp == bq:
                blocks[bp][sp, sq] += m[:4, 4:]
                blocks[bp][sq, sp] += m[4:, :4]
            else:
                side[bp][sq, sp] += m[4:, :4]
        got = solve_chain(blocks, side, y).reshape(-1, 4, 3)
        step, all_ = got[:, :, 0], got[:, :, 1:]
        step = step - all_ @ np.linalg.solve(all_[:, 2:].mean(0), (move + step)[:, 2:].mean(0))        # mean tilt and mean size stay 0
        move = move + step
        if np.abs(step[:, :2]).max() < 0.01 and turn > 3:
            break
    return move


# ---------------------------------------------------------------- the calm path
@njit(cache=True)
def calm_knots(lo, hi, weights, scales, rounds, kap):
    """min of sum w1 |p'| + w2 |p''| + w3 |p'''| with lo <= p <= hi, by splitting (ADMM); the matrix has only three side diagonals."""
    k, rho = len(lo), 30.0
    C = np.zeros((3, 4))
    C[0, 0], C[0, 1] = -1, 1
    C[1, 0], C[1, 1], C[1, 2] = 1, -2, 1
    C[2, 0], C[2, 1], C[2, 2], C[2, 3] = -1, 3, -3, 1
    r = np.empty(3)
    for j in range(3):
        for q in range(4):
            C[j, q] *= scales[j]
        r[j] = 1.0 / (np.abs(C[j]).sum() ** 2)
    band = np.zeros((k, 4))                                               # band[i, d]: row i, column i - d
    for i in range(k):
        band[i, 0] = rho
    for j in range(3):
        g = rho * weights[j] ** 2 * r[j]
        for i in range(k - j - 1):
            for p in range(j + 2):
                for q in range(p + 1):
                    band[i + p, p - q] += g * C[j, p] * C[j, q]
    for i in range(k):                                                    # Cholesky
        for d in range(min(i, 3), -1, -1):
            s = band[i, d]
            for q in range(d + 1, min(i, 3) + 1):
                s -= band[i, q] * band[i - d, q - d]
            band[i, d] = math.sqrt(s) if d == 0 else s / band[i - d, 0]
    G = np.empty((3, 4))
    for j in range(3):
        G[j] = C[j] * weights[j] * math.sqrt(r[j])
    p = np.minimum(np.maximum(np.zeros(k), lo), hi)
    b, ub = p.copy(), np.zeros(k)
    z, u = np.zeros((3, k)), np.zeros((3, k))
    for j in range(3):
        for i in range(k - j - 1):
            for q in range(j + 2):
                z[j, i] += G[j, q] * p[i + q]
    for _ in range(rounds):
        y = rho * (b - ub)
        for j in range(3):
            for i in range(k - j - 1):
                e = rho * (z[j, i] - u[j, i])
                for q in range(j + 2):
                    y[i + q] += G[j, q] * e
        for i in range(k):
            for d in range(1, min(i, 3) + 1):
                y[i] -= band[i, d] * y[i - d]
            y[i] /= band[i, 0]
        for i in range(k - 1, -1, -1):
            for d in range(1, min(k - 1 - i, 3) + 1):
                y[i] -= band[i + d, d] * y[i + d]
            y[i] /= band[i, 0]
        p = y
        for j in range(3):
            c = kap / math.sqrt(r[j])
            for i in range(k - j - 1):
                t = u[j, i]
                for q in range(j + 2):
                    t += G[j, q] * p[i + q]
                z[j, i] = max(t - c, 0.0) if t > 0 else min(t + c, 0.0)
                u[j, i] = t - z[j, i]
        for i in range(k):
            b[i] = min(max(p[i] + ub[i], lo[i]), hi[i])
            ub[i] += p[i] - b[i]
    return b


def hold_path(measured, room, calm, fps):
    """The calm path for one direction: stands still or turns evenly wherever it can and never leaves measured +- room
    (after Grundmann and others 2011: least sum of speed, change of speed and jerk). calm: (weights, softening in seconds)."""
    weights, soft = calm
    n, hz = len(measured), 10
    k = max(8, round(n / fps * hz) + 1)
    x = np.linspace(0, n - 1, k)
    lo, hi = np.full(k, -np.inf), np.full(k, np.inf)
    near = np.clip(np.round(np.arange(n) / (n - 1) * (k - 1)).astype(int), 0, k - 1)
    for j in (-1, 0, 1):                                                  # a point of the path answers for all pictures around it
        i = np.clip(near + j, 0, k - 1)
        ok = np.abs(np.arange(n) - x[i]) <= 0.75 * (x[1] - x[0])
        np.maximum.at(lo, i[ok], (measured - room)[ok])
        np.minimum.at(hi, i[ok], (measured + room)[ok])
    bad = lo > hi
    lo[bad] = hi[bad] = (lo[bad] + hi[bad]) / 2
    size = max(1e-9, np.ptp(measured), np.max(room))
    middle = (lo.min() + hi.max()) / 2
    b = calm_knots((lo - middle) / size, (hi - middle) / size, np.array(weights), np.array([1.0, hz, hz ** 2.0]), 8000, 1e-3)
    b = np.concatenate([[2 * b[0] - b[1]], b, [2 * b[-1] - b[-2]]])
    at = np.arange(n) / (n - 1) * (k - 1) + 1
    i = np.minimum(at.astype(int), k - 1)
    u = at - i
    p0, p1, p2, p3 = b[i - 1], b[i], b[i + 1], b[i + 2]
    p = (p1 + 0.5 * u * (p2 - p0 + u * (2 * p0 - 5 * p1 + 4 * p2 - p3 + u * (3 * (p1 - p2) + p3 - p0)))) * size + middle
    m = max(3, int(soft * fps)) | 1
    w = np.hanning(m + 2)[1:-1]
    return np.convolve(np.pad(p, m // 2, "edge"), w / w.sum(), "valid")


def angles(M):
    """World -> camera as turn about the vertical, up/down, tilt."""
    f = M[:, 2]
    yaw, pitch = np.unwrap(np.arctan2(f[:, 0], f[:, 2])), np.arcsin(np.clip(f[:, 1], -1, 1))
    h = np.stack([np.cos(yaw), 0 * yaw, -np.sin(yaw)], 1)
    return yaw, pitch, np.unwrap(np.arctan2((M[:, 0] * np.cross(f, h)).sum(1), (M[:, 0] * h).sum(1)))


def compose(yaw, pitch, roll):
    f = np.stack([np.sin(yaw) * np.cos(pitch), np.sin(pitch), np.cos(yaw) * np.cos(pitch)], -1)
    h = np.stack([np.cos(yaw), 0 * yaw, -np.sin(yaw)], -1)
    d = np.cross(f, h)
    c, s = np.cos(roll)[..., None], np.sin(roll)[..., None]
    return np.stack([c * h + s * d, c * d - s * h, f], -2)


def level(mod):
    """'down' in the world from the turning alone, for logs without gravity: the axis that the camera's side stays square to.
    Only when the camera panned enough to tell; else None."""
    X = mod.RK[:, 0]
    size, V = np.linalg.eigh(X.T @ X / len(X))
    if math.sqrt(max(0, size[1])) < 0.12:                                 # it turned by less than about 25 degrees
        return None
    return V[:, 0] * np.sign((mod.RK[:, 1] @ V[:, 0]).mean() or 1)


class Plan:
    """The steady camera: where it looks in every picture, and how the new picture is taken out of the old one."""

    def __init__(self, mod, move, shift, down, zoom, calm):
        self.mod, self.move, self.shift, self.calm = mod, move, shift, calm
        self.n, self.f = mod.n, mod.F
        kk = np.arange(self.n)

        def world(P):
            v = np.c_[undo(P, move) / mod.F[:, None], np.ones(self.n)]
            return np.einsum("nji,nj->ni", mod.RK[kk], v)

        unit = lambda v: v / np.linalg.norm(v, axis=-1, keepdims=True)
        z = unit(world(np.zeros((self.n, 2))))
        x = unit(world(np.tile([50.0, 0.0], (self.n, 1))) - world(np.tile([-50.0, 0.0], (self.n, 1))))
        x = unit(x - z * (x * z).sum(1)[:, None])
        cam = np.stack([x, np.cross(z, x), z], 1)
        self.levelled = down is not None
        if down is not None:
            steep = np.abs(cam[:, 2] @ down).max()
            if steep > math.sin(math.radians(65)):                        # it looks straight up or down: no horizon there
                self.levelled = False
        if self.levelled:
            ahead = unit(cam[:, 2].mean(0) - down * (cam[:, 2].mean(0) @ down))
            W = np.stack([np.cross(down, ahead), down, ahead])
        else:
            u, _, v = np.linalg.svd(cam.mean(0))                          # the camera's average direction
            W = u @ np.diag([1, 1, np.linalg.det(u @ v)]) @ v
        self.W = W
        self.Y, self.X, self.T = angles(cam @ W.T)
        middle = float(np.median(self.T))
        turned = round(middle / (math.pi / 2)) * math.pi / 2              # held upright for a tall picture
        self.flat = turned if self.levelled and abs(middle - turned) < math.radians(12) else middle
        self.levelled = self.levelled and self.flat == turned
        self.zoom = zoom
        self.path()

    def path(self):
        mod, z = self.mod, self.zoom
        a, b = WIDE / 2, mod.H / 2
        # the horizon stays level as far as the room allows; beyond that the picture tilts along
        most = 0.6 * self.tilt_room(z)
        over = self.T - self.flat
        self.roll = self.flat + smooth(over - np.clip(over, -most, most), 0.6 * mod.fps)
        mx, my = np.full(self.n, a * (1 - 1 / z) - 24.0), np.full(self.n, b * (1 - 1 / z) - 24.0)
        wide = max(1, round(0.75 * mod.fps))
        gx, gy = np.meshgrid(np.linspace(-(a - 0.5), a - 0.5, 9), np.linspace(-(b - 0.5), b - 0.5, 7))
        rim = np.zeros(gx.shape, bool)
        rim[[0, -1]] = rim[:, [0, -1]] = True
        gx, gy = gx[rim], gy[rim]
        some = np.arange(0, self.n, max(1, round(mod.fps / 20)))
        for _ in range(14):
            self.y, self.x = (hold_path(q, np.maximum(m, 1.0) / self.f, self.calm, mod.fps) for q, m in ((self.Y - self.shift[:, 0], mx), (self.X - self.shift[:, 1], my)))
            self.V = compose(self.y + self.shift[:, 0], self.x + self.shift[:, 1], self.roll) @ self.W
            over = np.array([[np.abs(q).max() - m for q, m in zip(self.source(k, gx, gy), (a - 0.5, b - 0.5))] for k in some])
            self.over = float(over.max())
            if self.over < 0.4:
                break
            for m, o in ((mx, over[:, 0]), (my, over[:, 1])):
                o = np.interp(np.arange(self.n), some, np.maximum(0, o))
                o = np.array([o[max(0, i - wide):i + wide].max() for i in range(self.n)])
                m -= np.where(o > 0, o + 2, 0)
        self.room = float(min(mx.min(), my.min()))

    def tilt_room(self, z):
        """By how much a picture zoomed by z may be tilted before a corner shows."""
        a, b = WIDE, self.mod.H
        lo, hi = 0.0, math.pi / 2
        for _ in range(40):
            t = (lo + hi) / 2
            if a * math.sin(t) + b * math.cos(t) <= b * z and a * math.cos(t) + b * math.sin(t) <= a * z:
                lo = t
            else:
                hi = t
        return lo

    def source(self, k, x, y):
        mod = self.mod
        return source(x, y, float(k), self.zoom, self.V[k], float(self.f[k]), self.move[k], mod.par, mod.cam.fcum, mod.cam.fRs, mod.RK[k], *mod.arrays[2:])

    def after(self, P, k):
        """Where places of the pictures k are in the steady ones."""
        mod = self.mod
        q = undo(mod.clean(P, k), self.move[k]) / self.f[k][:, None]
        v = np.einsum("nij,nj->ni", self.V[k], np.einsum("nji,nj->ni", mod.RK[k], np.c_[q, np.ones(len(q))]))
        return v[:, :2] / v[:, 2:] * (self.f[k] * self.zoom)[:, None]


def shake(plan, T, fps):
    """How much the picture shakes, in pixels: everything that goes to and fro faster than twice a second. Before and after; and how far
    it moved from each picture to the next before."""
    k, n = T[:, 0].astype(int), plan.n
    out = []
    for p, q in ((T[:, 1:3], T[:, 3:5]), (plan.after(T[:, 1:3], k), plan.after(T[:, 3:5], k + 1))):
        d, ok = typical(np.c_[k, p, q], n)
        power = (np.abs(np.fft.rfft((d - d.mean(0)) * np.hanning(len(d))[:, None], axis=0)) ** 2).sum(1) * 2 / 0.375 / len(d) ** 2
        f = np.fft.rfftfreq(len(d), 1 / fps)
        out.append(math.sqrt((power / np.maximum(1e-9, 2 * np.sin(math.pi * f / fps)) ** 2)[f >= 2].sum()))
    return *out, np.hypot(*typical(T, n)[0].T)


# ---------------------------------------------------------------- the new pictures
def spread(g, n):
    """Weights that turn the values at the places g of a coarse grid into n values in between."""
    t = np.arange(n) / (n - 1) * (len(g) - 1)
    i = np.minimum(t.astype(int), len(g) - 2)
    A = np.zeros((n, len(g)), np.float32)
    A[np.arange(n), i], A[np.arange(n), i + 1] = 1 - (t - i), t - i
    return A


def encoder(clip, out, w, h, prores):
    """The ffmpeg command that turns raw pictures into the new file, with the clip's sound, colour tags and date; and about how many bytes that takes."""
    deep, wide = "10" in clip.pixels, "422" in clip.pixels
    prores = prores or deep
    numbers = {"color_primaries": {"bt709": 1, "smpte170m": 6, "bt2020": 9}, "color_transfer": {"bt709": 1, "smpte170m": 6, "iec61966-2-4": 11, "iec61966-2-1": 13, "bt2020-10": 14, "arib-std-b67": 18},
               "color_space": {"bt709": 1, "smpte170m": 6, "bt2020nc": 9}}
    tags = {k: v for k, v in clip.tags.items() if v in numbers[k]}
    # ffmpeg writes the tags that the pictures carry. Apple's encoders refuse the one that Sony uses most (iec61966-2-4: Rec. 709 with room for
    # stronger colours), so there the pictures are called bt709, and H.264 gets the right number back afterwards.
    apple = prores or not wide
    called = {k: "bt709" if v == "iec61966-2-4" and apple else v for k, v in tags.items()}
    names = {"color_primaries": "color_primaries", "color_transfer": "color_trc", "color_space": "colorspace"}
    levels = "pc" if clip.full else "tv"
    look = ["setparams=" + ":".join([*(f"{names[k]}={v}" for k, v in called.items()), "range=" + levels])]
    if prores:
        look += ["scale=in_range=pc:out_range=tv"] * clip.full + ["format=p210le"]           # ProRes always has the levels of video
        encode = ["-c:v", "prores_videotoolbox", "-profile:v", "hq"]
        rate = 220e6 * w * h * clip.fps / (1920 * 1080 * 30)
    else:
        rate = max(16e6, min(1.2 * clip.bits, 25e6 * w * h * clip.fps / (1920 * 1080 * 15))) if clip.bits else 40e6
        if wide:
            encode = ["-c:v", "libx264", "-profile:v", "high422", "-preset", "fast", "-crf", "16"]
        else:
            encode = ["-c:v", "h264_videotoolbox", "-profile:v", "high", "-b:v", f"{rate:.0f}", "-maxrate", f"{1.5 * rate:.0f}", "-bufsize", f"{2 * rate:.0f}"]
            if called != tags:
                names = {"color_primaries": "colour_primaries", "color_transfer": "transfer_characteristics", "color_space": "matrix_coefficients"}
                encode += ["-bsf:v", "h264_metadata=" + ":".join(f"{names[k]}={numbers[k][v]}" for k, v in tags.items())]
    command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", clip.pixels, "-color_range", levels, "-s", f"{w}x{h}", "-r", clip.rate, "-i", "-", "-i", str(clip.path),
               "-map", "0:v", "-map", "1:a?", "-map_metadata", "1", "-c:a", "copy", "-vf", ",".join(look), *encode, "-movflags", "+faststart+write_colr", "-f", "mov", str(out)]
    return command, rate * clip.count / clip.fps / 8


def maker(clip, plan, w, h):
    """work(k, raw): picture number k of the clip -> the steady one, both as raw bytes in the clip's own pixel format."""
    deep, wide = "10" in clip.pixels, "422" in clip.pixels
    dtype = np.dtype("<u2") if deep else np.dtype("u1")
    cw, ch = clip.w // 2, clip.h if wide else clip.h // 2
    a, b = WIDE / 2, clip.H / 2
    pixel = WIDE / w
    gx, gy = np.linspace(-(a - pixel / 2), a - pixel / 2, 33), np.linspace(-(b - pixel / 2), b - pixel / 2, 19)
    GX, GY = (g.ravel() for g in np.meshgrid(gx, gy))
    AY, AX = spread(gy, h), spread(gx, w).T
    shrink = clip.w / w / plan.zoom                                       # old pixels for one new pixel
    blur = 0.5 * math.sqrt(shrink ** 2 - 1) if shrink > 1.1 else 0

    def work(k, raw):
        x, y = plan.source(k, GX, GY)
        full = lambda v, middle: AY @ ((v + middle) * clip.scale - 0.5).reshape(19, 33).astype(np.float32) @ AX
        mx, my = full(x, a), full(y, b)
        v, n = np.frombuffer(raw, dtype), clip.w * clip.h
        planes = [v[:n].reshape(clip.h, clip.w), v[n:n + cw * ch].reshape(ch, cw), v[n + cw * ch:].reshape(ch, cw)]
        if blur:
            planes = [cv2.GaussianBlur(q, (0, 0), blur) for q in planes]
        # colour: half as wide, on the left one of two pixels; with 4:2:0 also half as high, between two rows
        if wide:
            ux, uy = mx[:, ::2] / 2, my[:, ::2]
        else:
            ux, uy = (mx[::2, ::2] + mx[1::2, ::2]) / 4, ((my[::2, ::2] + my[1::2, ::2]) / 2 - 0.5) / 2
        new = [cv2.remap(planes[0], mx, my, cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)]
        new += [cv2.remap(q, ux, uy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE) for q in planes[1:]]
        return b"".join((np.minimum(q, 1023) if deep else q).tobytes() for q in new)

    work.size = (clip.w * clip.h + 2 * cw * ch) * dtype.itemsize
    return work


def render(clip, plan, out, w, h, prores):
    work = maker(clip, plan, w, h)
    to = subprocess.Popen(encoder(clip, out, w, h, prores)[0], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    jobs, told = collections.deque(), 0
    try:
        with concurrent.futures.ThreadPoolExecutor(WORKERS) as run:
            for k, raw in enumerate(clip.read(clip.w, clip.h, clip.pixels, work.size)):
                if k >= plan.n:
                    break
                jobs.append(run.submit(work, k, raw))
                if len(jobs) > 2 * WORKERS:
                    to.stdin.write(jobs.popleft().result())
                if plan.n > 1500 and k * 10 // plan.n > told:
                    told = k * 10 // plan.n
                    say(f"  {told * 10} % of the new pictures made")
            while jobs:
                to.stdin.write(jobs.popleft().result())
        to.stdin.close()
    except BrokenPipeError:                                               # ffmpeg gave up; it says why below
        pass
    trouble = to.stderr.read().decode(errors="replace").strip()
    if to.wait():
        raise Stop("the new file could not be written: " + (trouble.splitlines() or ["ffmpeg gave no reason"])[-1])


# ---------------------------------------------------------------- one clip from beginning to end
CALM = {"calm": ((1.0, 0.03, 0.03), 0.6), "very calm": ((1.0, 0.1, 0.1), 1.2)}


def with_log(clip, log, n, T, lines, facts):
    """Fits the log to the pictures: (the model, 'down' in the world). None when the log does not belong to these pictures."""
    cam = Camera(log, clip)
    d, ok = typical(T, n)
    mm = float(np.median(cam.focal))
    f0 = mg.LENS * (mm or 35) * WIDE / SENSOR_MM
    # The stabiliser goes on at its own 60 (or 50, or 48) numbers a second, however many pictures the clip has. The two rates say how many
    # numbers belong to one picture, and so do the two lengths (they differ in slow motion, or when a log is not complete); the better fit decides.
    known = lambda v: min((0.4, 0.5, 1.0, 2.0, 2.5, 4.0, 5.0), key=lambda q: abs(math.log(q / v)))
    rates = 1 / (log.beat * clip.fps)
    ways = {1.0, known(rates) if abs(known(rates) / rates - 1) < 0.02 else rates, known(max(0.4, (cam.n - 1.2 / log.beat) / n))}
    like, other, start, size, per = max((*start_of(cam, d, ok, per, f0, mg.PLACE_MM * WIDE / SENSOR_MM), per) for per in ways)
    facts.update(like=like, other=other)
    if like < 0.45 or like - other < 0.08:
        if np.median(np.hypot(*d[ok].T)) < 0.3:
            raise Stop("it is calm already, there is nothing to steady")
        return None
    mod = Model(cam, clip, n, per, facts["exposure"])
    # the part of the sensor that is used: all of it, or 1/1.2 (some 4K modes), or 1/1.5 (APS-C), or something in between (clear zoom)
    part = lambda v: min((1.0, 1.2, 1.5), key=lambda c: abs(math.log(v / c)))
    if mm:
        size = min(max(size, 0.9), 3.2)
        mod.crop = part(size)
        mod.set(f0 * size, start, 0.4 * per)
        fit(mod, T, f0 * size, 0.2)
        size = mod.f / f0
        mod.crop = part(size) if abs(size / part(size) - 1) < 0.08 else size
        mod.set(f0 * mod.crop, *mod.par[[0, 2]])
    else:
        mod.set(f0 * min(max(size, 0.4), 6), start, 0.4 * per)
    f1 = f0 * mod.crop if mm else mod.f
    left, sure = fit(mod, T, f1, 0.06 if mm else 0.5)
    f, start, shutter = mod.f, mod.par[0], mod.par[2]
    facts["clear"] = bool(left < 1.5 and sure[1] < 0.5 and abs(f / f1 - 1) < 0.1 and abs(cam.axes - mg.AXES) < 0.04)
    if not facts["clear"]:                                                # the picture does not say it well enough: what is known of the camera
        f, shutter, cam.axes = f1, 0.42 * per, mg.AXES
        cam.turned()
    mod.set(f, start, shutter)
    down = upright(mod, edge_uprights(mod, lines))
    facts.update(f=f, start=start, shutter=shutter, left=left, sure=sure, per=per, crop=mod.crop, axes=math.degrees(cam.axes), vertical="edges" if mod.edges else "gravity")
    if down is None:
        down = level(mod)
        facts["vertical"] = "turning" if down is not None else ""
    return mod, down


def settle(mod, move):
    """What the picture did slowly beyond the turning goes into the resting values of the turning sensor: they are the likely reason,
    and a turned picture is not the same as a shifted one when it adds up over a long clip."""
    cam, x = mod.cam, np.arange(mod.cam.n)
    slow = smooth(move[:, :3], mod.fps)
    way = np.stack([np.interp((x - mod.par[0]) / mod.par[1], np.arange(mod.n), slow[:, q]) for q in range(3)], 1)
    speed = np.gradient(way, axis=0) / cam.beat
    cam.rest = cam.rest + np.stack([-speed[:, 1] / mod.f / mg.STEP, speed[:, 0] / mod.f / mg.STEP, speed[:, 2] / mg.TILT_STEP], 1)
    cam.turned()
    mod.views()


def study(clip, log, kind=None):
    """Everything before the calm path: the model of the camera, and what the picture did beyond the turning."""
    n, T, G, lines = look(clip)
    d, ok = typical(T, n)
    if ok.sum() < max(clip.fps, 0.1 * n):
        raise Stop("too little can be seen in the picture (too dark, or blurred)")
    facts, mod, down = dict(exposure=clip.exposure(), pictures=n), None, None
    if log is not None:
        found = with_log(clip, log, n, T, lines, facts)
        if found:
            mod, down = found
        else:
            say("  The motion log does not fit these pictures: another clip's log, or too much moves in front of the camera. Only the picture is used.")
    facts["log"] = mod is not None
    if mod is None:
        mod = Model(Camera(None, clip), clip, n, 1.0, facts["exposure"])
        mod.set(35 * WIDE / SENSOR_MM, 0.0, 0.0)
    D = step_by_step(mod, T)
    way = np.cumsum(D, 0)
    slow, second = smooth(way, 0.5 * clip.fps), max(2, round(clip.fps))
    even = np.median(np.diff(slow[:, :2], axis=0), 0)                     # what the turning sensor shows at rest looks like an even pan
    gone = np.hypot(*(slow[second:, :2] - slow[:-second, :2] - second * even).T)
    facts.update(grown=float(np.ptp(slow[:, 3])), shifted=float(np.percentile(gone, 90)) if len(gone) else 0.0)
    if kind is None:
        kind = "walking" if facts["grown"] > 0.08 or facts["shifted"] > 90 or mod.zoomed else "standing"
    if not len(G):
        kind = "walking"
    facts["kind"] = kind
    if kind == "walking":
        return mod, T, *walking(mod, D), down, facts
    move = standing(mod, T, G)
    if facts["log"] and np.ptp(move[:, :2], 0).max() > 20:
        settle(mod, move)
        if down is not None:
            down = upright(mod, edge_uprights(mod, lines), rests=False)
        move = standing(mod, T, G)
    return mod, T, move, np.zeros((n, 2)), down, facts


def choose(mod, move, shift, down, most, calm):
    """The calm path, with no more zoom than it needs."""
    plan = Plan(mod, move, shift, down, most, calm)
    way = lambda: np.abs(np.diff(plan.y * plan.f)).sum() + np.abs(np.diff(plan.x * plan.f)).sum()
    lean = lambda: np.abs(plan.roll - plan.flat).max()
    enough, upright_, lo, hi = 1.05 * way() + 15, lean() + 0.003, 1.04, most

    def fits(z):
        plan.zoom = z
        plan.path()
        return plan.over < 0.4 and plan.room > 8 and way() < enough and lean() < upright_

    while hi - lo > 0.05:
        z = (lo + hi) / 2
        lo, hi = (lo, z) if fits(z) else (z, hi)
    if plan.zoom != hi:
        fits(hi)
    return plan


def free_name(folder, stem):
    for n in range(1, 1000):
        p = folder / f"{stem} steady{'' if n == 1 else f' {n}'}.mov"
        if not p.exists():
            return p
    raise Stop("there are a thousand steady versions of it already")


def on_card(path):
    """Nothing is ever written onto a camera's card."""
    p = path.resolve()
    volume = next((x for x in p.parents if x.parent == pathlib.Path("/Volumes")), None)
    return "/PRIVATE/M4ROOT/" in str(p).upper() or bool(volume and any((volume / x).is_dir() for x in ("DCIM", "PRIVATE", "AVF_INFO")))


def steady(path, a):
    clip = Clip(path)
    found = find_log(path, a.log)
    if found:
        try:
            log = mf.Log(found.read_bytes())
        except (OSError, ValueError) as e:
            raise Stop(f"its motion log {found.name} cannot be read ({e})") from None
        if len(log.pics) < 0.5 * clip.fps or not any(any(p[1:4]) for p in log.pics):
            raise Stop("its motion log holds no numbers")
    else:
        log = None
        say(f"{path.name}: no motion log found (MOTION/{path.stem}.MLG). Only the picture is used; that works for calm clips.")
    folder = a.to or (pathlib.Path.home() / "Movies/Motion Log" if on_card(path) else path.resolve().parent)
    w, h = (1920, round(1920 * clip.h / clip.w)) if a.full_hd and clip.w > 1920 else (clip.w, clip.h)
    _, bytes_ = encoder(clip, "x", w, h, a.prores)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(folder).free
    except OSError as e:
        raise Stop(f"nothing can be written into {folder} ({e.strerror})") from None
    if free < bytes_ + 1e9:
        raise Stop(f"there is too little room on the disk: about {bytes_ / 1e9 + 1:.0f} GB are needed, {free / 1e9:.1f} GB are free")
    out = free_name(folder, path.stem)
    say(f"{path.name}: looking at the pictures ...")
    mod, T, move, shift, down, facts = study(clip, log, a.kind)
    plan = choose(mod, move, shift, down, a.zoom, CALM["very calm" if a.very_calm else "calm"])
    before, after, steps = shake(plan, T, clip.fps)
    say(f"  {'the camera stayed in one place' if facts['kind'] == 'standing' else 'the camera moved through the room'}; making the new pictures ...")
    part = out.with_name("." + out.stem + ".part.mov")
    try:
        render(clip, plan, part, w, h, a.prores)
        part.rename(out)
    finally:
        part.unlink(missing_ok=True)
    report(clip, plan, before, after, steps, facts, w, out)
    return plan, facts, before, after


def report(clip, plan, before, after, steps, facts, w, out):
    times = before / max(after, 0.05)
    say(f"  The shaking went from {before:.1f} to {after:.1f} pixels: {times:.0f} times calmer." if times >= 1.95 else
        f"  The shaking went from {before:.1f} to {after:.1f} pixels." + (" There was not much to gain." if before < 1 else ""))
    say(f"  Zoomed in {plan.zoom:.2f} times." + (" The horizon is level." if plan.levelled else " The camera's usual tilt was kept, because the true vertical is not known.") +
        (" A 1080p file of this clip (--1080) would lose no sharpness." if clip.w > 1920 and w == clip.w and plan.zoom > 1.1 else ""))
    if facts.get("clear") is False:
        say("  The picture was not clear enough to measure the lens, so usual values were taken. Look closely at the result.")
    if facts.get("exposure"):
        smear = np.percentile(steps, 90) * facts["exposure"] * clip.fps
        if smear > 5:
            say(f"  The exposure time was 1/{1 / facts['exposure']:.0f} s. In the strongest jolts that smears the picture by about {smear:.0f} pixels, and this blur stays. "
                f"Next time film with 1/{250 if clip.fps < 70 else 500} s or shorter (mode S or M).")
    say(f"  -> {out}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, prog="steady-clip.sh")
    p.add_argument("clips", nargs="+", type=pathlib.Path)
    p.add_argument("--zoom", type=float)
    p.add_argument("--less-crop", action="store_true")
    p.add_argument("--very-calm", action="store_true")
    p.add_argument("--standing", dest="kind", action="store_const", const="standing")
    p.add_argument("--walking", dest="kind", action="store_const", const="walking")
    p.add_argument("--1080", dest="full_hd", action="store_true")
    p.add_argument("--prores", action="store_true")
    p.add_argument("--log", type=pathlib.Path)
    p.add_argument("--to", type=pathlib.Path)
    a = p.parse_args()
    a.zoom = a.zoom or (1.25 if a.less_crop else 1.4)
    if not 1.05 <= a.zoom <= 2.5:
        sys.exit("--zoom must be between 1.05 and 2.5.")
    if a.log and len(a.clips) > 1:
        sys.exit("--log belongs to one clip.")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit("This needs ffmpeg. Install it with:  brew install ffmpeg")
    bad = 0
    for c in a.clips:
        try:
            if not c.is_file():
                raise Stop("there is no such file")
            steady(c, a)
        except Stop as e:
            say(f"{c.name}: not steadied, {e}.")
            bad += 1
        except KeyboardInterrupt:
            sys.exit("\nStopped. Nothing was left behind.")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
