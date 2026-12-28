#!/usr/bin/env python3
"""scenes.py: makes focus series with a known truth for the refocus view, runs the merge tool on them and renders what a real
lens would have shown, to compare with.

  PY=/Users/jovanxin/a7iii-mods/tools/stack/.venv/bin/python
  $PY scenes.py OUT branches|dusk|slope|cards [--n 12] [--tool STACK.PY]

Writes OUT/NAME/photos/*.JPG, OUT/NAME/out/* (what the merge tool gives) and OUT/NAME/layers.npz (for truth.py).
A scene is a list of layers from far to near: (premultiplied linear colour, cover, depth), depth 0 = near, 1 = far.
Depth counts like the focus ring: the blur of a thing grows evenly with its distance in depth from the focus."""
import json
import os
import subprocess
import sys

import cv2
import numpy as np

W, H = 2400, 1600


def to_light(v):
    v = np.asarray(v, np.float32)
    return np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4).astype(np.float32)


def to_code(v):
    v = np.clip(v, 0, 1)
    return np.where(v <= .0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - .055).astype(np.float32)


def bands(rng, h, w, first, last, power):
    out = np.zeros((h, w), np.float32)
    s = first
    while s >= last:
        n = rng.normal(size=(int(h / s) + 3, int(w / s) + 3)).astype(np.float32)
        out += cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC) * s ** power
        s /= 2
    return out / out.std()


def paint(img, cover, colour):
    """colour (h w 3 or 3 numbers) over img, cover 0..1"""
    c = cover[..., None]
    img[:] = img * (1 - c) + np.asarray(colour, np.float32) * c


def mask(f, over=4):
    """f(canvas, factor) draws white on black in `over` times the size"""
    a = np.zeros((H * over, W * over), np.uint8)
    f(a, over)
    return cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255


def text(img, t, x, y, size, colour, thick=2, turn=None):
    ink = np.zeros(img.shape[:2], np.uint8)
    cv2.putText(ink, t, (int(x), int(y)), cv2.FONT_HERSHEY_DUPLEX, size, 255, thick, cv2.LINE_AA)
    paint(img, ink.astype(np.float32) / 255, colour)


# ---------- far background ----------
def garden(rng, horizon, dusk):
    yy = np.linspace(0, 1, H)[:, None]
    t = np.clip(yy * H / horizon, 0, 1)
    top, low = ((.03, .05, .12), (.30, .17, .13)) if dusk else ((.25, .42, .72), (.80, .84, .86))
    img = (np.array(top, np.float32) * (1 - t[..., None]) + np.array(low, np.float32) * t[..., None]) * np.ones((H, W, 1), np.float32)
    img *= np.exp(.10 * bands(rng, H, W, W / 3, 60, .9))[..., None]
    x = np.arange(W)
    # hills, trees, houses with windows
    for k, (base, high, col) in enumerate([(.70, .10, (.16, .22, .25)), (.80, .12, (.07, .13, .07)), (.90, .10, (.035, .075, .03))]):
        edge = horizon * (base - high * (.5 + .5 * np.sin(x / W * (5 + 3 * k) + k * 2))) - 18 * k * np.abs(bands(rng, 1, W, 60, 3, .5)[0])
        c = np.clip(np.arange(H)[:, None] - edge[None] + .5, 0, 1).astype(np.float32)
        leaf = np.exp((.25 + .2 * k) * bands(rng, H, W, 30, 2.5, .45))[..., None] * np.array(col, np.float32) * (.18 if dusk else 1)
        paint(img, c, leaf)
    for i in range(9):
        x0, wd, hg = int(rng.uniform(.02, .95) * W), int(rng.uniform(90, 210)), int(rng.uniform(80, 230))
        y0 = int(horizon) - hg
        wall = np.array([(.55, .45, .33), (.60, .58, .52), (.40, .20, .13), (.33, .36, .40)][i % 4], np.float32) * (.12 if dusk else 1)
        a = np.zeros((H, W), np.uint8)
        cv2.rectangle(a, (x0, y0), (x0 + wd, H), 255, -1)
        paint(img, a.astype(np.float32) / 255, wall)
        a[:] = 0
        cv2.fillPoly(a, [np.array([[x0 - 12, y0], [x0 + wd + 12, y0], [x0 + wd // 2, y0 - 60]])], 255, cv2.LINE_AA)
        paint(img, a.astype(np.float32) / 255, wall * (.35, .22, .2))
        for wy in range(y0 + 18, int(horizon) - 20, 44):
            for wx in range(x0 + 12, x0 + wd - 20, 36):
                on = rng.random() < (.55 if dusk else .15)
                a[:] = 0
                cv2.rectangle(a, (wx, wy), (wx + 17, wy + 24), 255, -1)
                paint(img, a.astype(np.float32) / 255, (1.6, 1.0, .42) if on and dusk else (.55, .62, .7) if on else (.03, .035, .045))
    if dusk:      # lamps: much brighter than white
        for i in range(46):
            px, py = rng.uniform(.02, .98) * W, horizon * rng.uniform(.25, .97)
            c = np.array([(9, 5.4, 2.2), (8, 7.6, 7), (9, 2, 1.2), (3, 7, 4)][i % 4], np.float32) * rng.uniform(.5, 1.5)
            a = np.zeros((H, W), np.uint8)
            cv2.circle(a, (int(px * 16), int(py * 16)), int(rng.uniform(2.2, 4.5) * 16), 255, -1, cv2.LINE_AA, 4)
            paint(img, a.astype(np.float32) / 255, c)
    return img


# ---------- a table or path that runs from the front to the horizon ----------
def ground(rng, horizon, dusk, words=True):
    th, tw = 3000, 2400
    tex = np.ones((th, tw, 3), np.float32) * (.30, .19, .11)
    grain = bands(rng, th // 12, tw, 60, 1.5, .35)
    grain = cv2.resize(grain, (tw, th), interpolation=cv2.INTER_CUBIC)
    tex *= np.exp(.22 * grain + .16 * bands(rng, th, tw, 20, 1.5, .1))[..., None]
    for i in range(0, tw, 200):
        tex[:, i:i + 200] *= rng.uniform(.75, 1.25)
        tex[:, i:i + 5] *= .15
    if words:
        for j, y in enumerate(range(260, th, 330)):
            text(tex, ['f/1.4  FOCUS 0123456789', 'ILCE-7M3  near and far', 'sharp here? 1 2 3 4 5 6', 'SLANTED SURFACE abcdef'][j % 4], 90 + 160 * (j % 3), y, 4.6, (.85, .82, .74) if j % 2 else (.03, .025, .02), 9)
        for i in range(26):
            cx, cy, r = int(rng.uniform(60, tw - 60)), int(rng.uniform(60, th - 60)), int(rng.uniform(26, 60))
            a = np.zeros((th, tw), np.uint8)
            cv2.circle(a, (cx, cy), r, 255, -1, cv2.LINE_AA)
            paint(tex, a.astype(np.float32) / 255, np.array([(.75, .62, .25), (.6, .6, .62), (.55, .28, .14)][i % 3]) * rng.uniform(.6, 1.1))
            a[:] = 0
            cv2.circle(a, (cx, cy), int(r * .72), 255, 3, cv2.LINE_AA)
            paint(tex, a.astype(np.float32) / 255, (.05, .05, .05))
    src = np.float32([[0, 0], [tw, 0], [tw, th], [0, th]])
    dst = np.float32([[W * .36, horizon], [W * .64, horizon], [W * 2.1, H], [-W * 1.1, H]])
    m = cv2.getPerspectiveTransform(src, dst)
    big = cv2.warpPerspective(tex, cv2.getPerspectiveTransform(src, dst * 2), (W * 2, H * 2), flags=cv2.INTER_AREA)
    img = cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA)
    a = np.zeros((H * 2, W * 2), np.uint8)
    cv2.fillPoly(a, [np.int32(dst * 2)], 255)
    a = cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    yy = np.arange(H, dtype=np.float32)[:, None] * np.ones((1, W), np.float32)
    z = np.clip(1 - (yy - horizon) / (H - horizon) * .92, .05, 1)
    return img * (.25 if dusk else 1), a, z


def on_ground(z, horizon):
    return horizon + (1 - z) / .92 * (H - horizon)


def ball(x, y, r, col, dusk):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = (xx - x) / r, (yy - y) / r
    d = np.sqrt(u * u + v * v)
    n = np.sqrt(np.clip(1 - d * d, 0, 1))
    light = .16 + .95 * np.clip(-.5 * u - .6 * v + .62 * n, 0, 1)
    stripe = .5 + .5 * np.sign(np.sin((u * .8 + v * .5) * 11 / np.maximum(.35 + n * .6, .3)))
    img = np.array(col, np.float32) * (light * (.55 + .45 * stripe))[..., None]
    shine = np.exp(-((u + .38) ** 2 + (v + .42) ** 2) / .006)
    img += shine[..., None] * (6. if dusk else 2.)
    return img * (.35 if dusk else 1), np.clip((1 - d) * r + .5, 0, 1)


def branch(rng, starts, leaves=1.0):
    """thin branches, 1.5 to 20 dots wide, with leaves; returns colour and cover"""
    s = 3
    a, c = np.zeros((H * s, W * s), np.uint8), np.zeros((H * s, W * s, 3), np.float32)

    def line(p, ang, wd, length, depth):
        n = max(3, int(length / 26))
        for _ in range(n):
            q = p + np.array([np.cos(ang), np.sin(ang)]) * length / n
            for k, (off, col) in enumerate([(0, (.055, .035, .022)), (-.22, (.17, .115, .075)), (.28, (.02, .013, .009))]):
                o = np.array([-np.sin(ang), np.cos(ang)]) * off * wd
                w2 = max(1, int(round(wd * s * (1 if k == 0 else .3))))
                cv2.line(c, tuple(np.int32((p + o) * s * 16)), tuple(np.int32((q + o) * s * 16)), col, w2, cv2.LINE_AA, 4)
                if k == 0:
                    cv2.line(a, tuple(np.int32((p + o) * s * 16)), tuple(np.int32((q + o) * s * 16)), 255, w2, cv2.LINE_AA, 4)
            if depth and rng.random() < .30 * leaves:
                leaf(q, ang + rng.uniform(-1.4, 1.4), rng.uniform(26, 62))
            if depth < 4 and rng.random() < .42:
                line(q, ang + rng.choice([-1, 1]) * rng.uniform(.35, .95), wd * rng.uniform(.45, .7), length * rng.uniform(.4, .75), depth + 1)
            ang += rng.normal() * .13
            wd *= .93
            p = q
            if wd < 1.3:
                return

    def leaf(p, ang, size):
        t = np.linspace(0, np.pi, 18)
        prof = np.sin(t) ** .8 * .28
        ax = (1 - np.cos(t)) / 2
        d, o = np.array([np.cos(ang), np.sin(ang)]), np.array([-np.sin(ang), np.cos(ang)])
        up = p + size * (ax[:, None] * d + prof[:, None] * o)
        dn = p + size * (ax[:, None] * d - prof[:, None] * o)
        col = np.array([(.36, .10, .02), (.50, .22, .02), (.12, .19, .03), (.42, .05, .03)][rng.integers(4)], np.float32) * rng.uniform(.7, 1.3)
        for poly, k in ((np.vstack([up, dn[::-1]]), 1.), (np.vstack([up, (p + size * ax[:, None] * d)[::-1]]), 1.35)):
            cv2.fillPoly(c, [np.int32(poly * s * 16)], tuple(float(v) for v in col * k), cv2.LINE_AA, 4)
        cv2.fillPoly(a, [np.int32(np.vstack([up, dn[::-1]]) * s * 16)], 255, cv2.LINE_AA, 4)
        cv2.line(c, tuple(np.int32(p * s * 16)), tuple(np.int32((p + size * d) * s * 16)), tuple(float(v) for v in col * .4), 3, cv2.LINE_AA, 4)
    for (x, y, ang, wd, length) in starts:
        line(np.array([x, y], np.float64), ang, wd, length, 0)
    k = (a > 0)
    c[~k] = 0
    pre = cv2.resize(c * (a[..., None].astype(np.float32) / 255), (W, H), interpolation=cv2.INTER_AREA)
    return pre, cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255


def make(name):
    rng = np.random.default_rng({'branches': 5, 'dusk': 11, 'slope': 2, 'cards': 7}[name])
    dusk, horizon = name == 'dusk', H * .56
    flat = lambda z: np.full((H, W), z, np.float32)
    layers = []

    def add(img, a, z, ready=False):
        layers.append(((img if ready else img * a[..., None]).astype(np.float32), a.astype(np.float32), z if isinstance(z, np.ndarray) else flat(z)))
    if name == 'slope':                                      # nothing but one slanted surface that fills the picture
        img, a, z = ground(rng, -H * .15, False)
        add(img, np.ones((H, W), np.float32), np.clip(1 - np.arange(H, dtype=np.float32)[:, None] / H * np.ones((1, W), np.float32), 0, 1))
        return layers
    if name == 'cards':                                      # overlapping cards at five depths, hard edges, lettering
        img = np.ones((H, W, 3), np.float32) * (.45, .47, .50) * np.exp(.10 * bands(rng, H, W, 40, 2, .2))[..., None]
        for y in range(80, H, 130):
            text(img, 'far wall 0123456789 abcdefghijklmnopqrstuvwxyz ' * 2, 10, y, 2.2, (.06, .06, .08), 4)
        add(img, np.ones((H, W), np.float32), 1.0)
        for i, z in enumerate((.75, .5, .25, 0.0)):
            col = [(.55, .16, .10), (.12, .30, .52), (.62, .50, .12), (.16, .38, .16)][i]
            x, y = 190 + 470 * i, 190 + 190 * i
            box = cv2.boxPoints(((x + 330., y + 330.), (700., 560.), (-14., 9., -6., 17.)[i]))
            a = mask(lambda m, o: cv2.fillPoly(m, [np.int32(box * o)], 255))
            img = np.ones((H, W, 3), np.float32) * col * np.exp(.12 * bands(rng, H, W, 30, 2, .2))[..., None]
            for k in range(9):
                text(img, 'card %d  the quick brown fox' % (i + 1), x - 40, y + 70 + 74 * k, 1.9, (.9, .9, .85), 4)
            add(img, a, z)
        return layers
    add(garden(rng, horizon, dusk), np.ones((H, W), np.float32), 1.0)
    img, a, z = ground(rng, horizon, dusk)
    add(img, a, z)
    for x, z, r, col in ((.66, .62, 120, (.12, .28, .55)), (.30, .36, 190, (.60, .13, .08))):
        img, a = ball(x * W, on_ground(z, horizon) - r * .93, r, col, dusk)
        add(img, a, z)
    pre, a = branch(rng, [(-20, H * .10, .22, 20, 1500), (W + 20, H * .30, np.pi - .25, 16, 1300), (W * .52, -20, 1.45, 9, 800)])
    add(pre * (.5 if dusk else 1), a, .04, True)
    return layers


# ---------- the lens ----------
def disc(r):
    n = int(np.ceil(r)) + 1
    yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
    k = np.clip(r + .5 - np.sqrt(xx * xx + yy * yy), 0, 1).astype(np.float32)
    return k / k.sum()


def blur(a, r):
    return a.copy() if r < .3 else cv2.filter2D(a, -1, disc(r), borderType=cv2.BORDER_REFLECT_101)


def view(layers, focus, strength, free=0.0):
    """What a lens focused at `focus` shows; strength: blur radius in dots over the full depth. free: depth that stays sharp."""
    out = None
    for pre, a, z in layers:
        r = np.maximum(np.abs(z - focus) - free, 0) * strength
        if np.ptp(z) < 1e-6:
            c, q = blur(pre, float(r.flat[0])), blur(a, float(r.flat[0]))
        else:
            c, q = np.zeros_like(pre), np.zeros_like(a)
            top, steps = r.max(), [0.0]
            while steps[-1] < top:
                steps.append(steps[-1] + max(.5, steps[-1] * .08))
            for i, s in enumerate(steps):
                lo, hi = steps[i - 1] if i else -1, steps[i + 1] if i + 1 < len(steps) else s + 1
                m = np.clip(np.minimum((r - lo) / (s - lo), (hi - r) / (hi - s)), 0, 1)
                ys = np.nonzero(m.any(1))[0]
                if len(ys):
                    k = int(s) + 4
                    b, e = max(0, ys[0] - k), min(len(m), ys[-1] + k + 1)
                    c[b:e] += blur((pre * m[..., None])[b:e], s)
                    q[b:e] += blur((a * m)[b:e], s)
            c, q = c / np.maximum(q, 1)[..., None], np.minimum(q, 1)
        out = c if out is None else out * (1 - q[..., None]) + c
    return out


def shrink(layers, w):
    """the layers at w dots wide"""
    h = int(round(layers[0][1].shape[0] * w / layers[0][1].shape[1]))
    f = lambda v: cv2.resize(v, (w, h), interpolation=cv2.INTER_AREA)
    return [(f(p), f(a), f(z)) for p, a, z in layers]


def main():
    out, name = sys.argv[1], sys.argv[2]
    arg = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    n, tool = int(arg('--n', 12)), arg('--tool', '')
    strength = float(arg('--strength', 26))
    d = os.path.join(out, name)
    os.makedirs(os.path.join(d, 'photos'), exist_ok=True)
    layers = make(name)
    np.savez_compressed(os.path.join(d, 'layers.npz'), **{'%s%d' % (k, i): v.astype(np.float16) for i, l in enumerate(shrink(layers, 1600)) for k, v in zip('paz', l)})
    rng = np.random.default_rng(1)
    sys.path.insert(0, os.path.join(os.path.dirname(tool), 'tests') if tool else '.')
    for i in range(n):
        v = cv2.GaussianBlur(view(layers, i / (n - 1), strength), (0, 0), .6)
        v = to_code(v + rng.normal(size=v.shape).astype(np.float32) * .003 * np.sqrt(np.maximum(v, 0) + .02))
        import synth
        synth.write_jpg(os.path.join(d, 'photos', 'DSC%05d.JPG' % (i + 1)), np.uint8(np.round(v * 255)), synth.later(3 * i), 1 / 60)
        print('photo', i + 1, flush=True)
    if tool:
        r = subprocess.run([sys.executable, tool, 'focus'] + [os.path.join(d, 'photos', 'DSC%05d.JPG' % (i + 1)) for i in range(n)] + ['--out', os.path.join(d, 'out'), '--app'],
                           capture_output=True, text=True)
        print(r.stdout.splitlines()[-1], r.stderr[-800:])


if __name__ == '__main__':
    main()
