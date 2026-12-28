#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Which rule finds the calm moments best? Tried on made-up hand shake with the size and the tempo of a real hand (measured in a
Motion Log of the A7 III: 17 to 25 steps while held still, 1 step = 0.056 degrees per second), and on the real log itself.
  when_to_fire.py                made-up shake, 200 presses for every exposure time and waiting time
  when_to_fire.py FILE.MLG A B   seconds A to B of a real clip"""
import pathlib
import sys

import numpy as np

G, GZ, HZ = 1.62162e-5, 6.7879e-6, 59.94       # radian per picture and step: up/down and left/right, tilt
F, R = 28 * 6000 / 35.6, 2000                 # px per radian at 28 mm; distance from the middle for the tilt
LAG = 5                                       # pictures from the last number to the start of the exposure (80 ms)


def hand(n, rng):
    """Slow swaying (0.3 to 3 Hz) and trembling (6 to 11 Hz)."""
    f = np.fft.rfftfreq(n, 1 / HZ)
    out = []
    for size in (1, 1, 1.6):
        s = np.zeros(n)
        for lo, hi, rms in ((.3, 3, 17), (6, 11, 9)):
            x = np.fft.rfft(rng.normal(size=n))
            x[(f < lo) | (f > hi)] = 0
            y = np.fft.irfft(x, n)
            s += y / y.std() * rms * size
        out.append(s)
    return np.array(out).T


def blur(v, T):
    n, frac = int(T * HZ), T * HZ - int(T * HZ)
    p = np.vstack([np.zeros(3), np.cumsum(v, 0)])
    out = np.full(len(v), np.nan)
    for i in range(48, len(v) - LAG - n - 2):
        w = p[i + LAG:i + LAG + n + 1] - p[i + LAG]
        w = np.vstack([w, w[-1] + frac * v[i + LAG + n]])
        r = np.ptp(w, 0)
        out[i] = np.sqrt((r[0] * G * F) ** 2 + (r[1] * G * F) ** 2 + (r[2] * GZ * R) ** 2)
    return out


def scores(v, T):
    n = len(v)
    c = np.cumsum(np.vstack([np.zeros(3), v]), 0)
    rest = np.full((n, 3), np.nan)
    rest[47:] = (c[48:] - c[:-48]) / 48
    d = v - rest
    W = np.array([1, 1, GZ * R / (G * F)])
    size = lambda x: np.sqrt(((x * W) ** 2).sum(1))
    prev = lambda k: np.vstack([np.full((k, 3), np.nan), d[:-k]])
    now = (d + prev(1)) / 2
    acc = (d + prev(1) - prev(2) - prev(3)) / 4                                    # change per picture, over four of them
    ahead = min(LAG + .5 + T * HZ / 2, 6.0)
    rms = np.sqrt(np.convolve(np.nan_to_num(size(d)) ** 2, np.ones(12) / 12)[:n])
    return {"speed now": size(d), "last 4": np.sqrt(np.convolve(np.nan_to_num(size(d)) ** 2, np.ones(4) / 4)[:n]), "last 12": rms,
            "ahead": size(now + acc * ahead), "ahead+bend": size(now + acc * ahead) + size(acc) * min(T * HZ / 8, 1.5),
            "ahead+last 12": size(now + acc * ahead) + rms * min(T * 3, 1.5)}


def press(score, start, wait, first=36):
    """Learns for 0.6 s, then fires at the first moment that is among the calmest of all seen since the press; the share grows
    from 6 % to 60 % while the time runs out."""
    n = int(wait * HZ)
    for i in range(start + first, start + first + n):
        x = (i - start - first) / n
        if score[i] <= np.quantile(score[start:i], .06 + .54 * x * x):
            return i
    return start + first + n


def run(v, waits=(2, 4, 8), step=23):
    for T in (1 / 60, 1 / 30, 1 / 15, 1 / 8, 1 / 4, 1 / 2, 1):
        B = blur(v, T)
        for wait in waits:
            line = []
            for name, s in scores(v, T).items():
                got = [B[press(s, a, wait)] for a in range(60, len(v) - int((wait + T + 1.5) * HZ), step)]
                line.append(f"{name} {np.nanmedian(got):.1f} ({np.nanquantile(got, .9):.1f})")
            print(f"1/{1 / T:<3.0f} s, waits {wait} s: any moment {np.nanmedian(B):5.1f} ({np.nanquantile(B, .9):.1f}) px   " + "   ".join(line))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[4] / "tools/motion"))
        import motion_gyroflow as m
        v = np.array([p[1:4] for p in m.Log(open(sys.argv[1], "rb").read()).pics], float)
        run(v[int(float(sys.argv[2]) * HZ):int(float(sys.argv[3]) * HZ)], (1, 2), 5)
    else:
        run(hand(int(75 * HZ), np.random.default_rng(3)))
