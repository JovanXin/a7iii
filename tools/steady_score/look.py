# SPDX-License-Identifier: MIT
"""One photo on its own, without a sharp one to compare: how wide are its cleanest edges, and does that depend on the direction?

An edge that lies across the movement is drawn out by the length of the movement; an edge along it stays crisp. Bad focus widens all of them.
Width of an edge = its height divided by its steepest slope (pixels): the length for an even smear, about 2.5 to 3 for a sharp photo.
Many edges in a photo are soft for other reasons (depth, round shapes), so the narrow side of the crowd counts: the 20 % line of
width^2 = across^2 + smear^2 cos^2(edge direction - movement direction)."""
import numpy as np

T = 448                                                                  # piece, pixels


def light(pic, y, x, n=T):
    """n x n light values from (y, x): greens of the raw with the gaps filled from their four neighbours, or the JPEG's."""
    y, x = y // 2 * 2, x // 2 * 2
    if not pic.is_raw:
        return pic.lum[y:y + n, x:x + n]
    a = pic.raw[max(y - 2, 0):y + n + 2, max(x - 2, 0):x + n + 2].astype(np.float32) - pic.black
    m = (np.add.outer(np.arange(a.shape[0]), np.arange(a.shape[1])) % 2 == 1)
    g = np.where(m, a, 0)
    s = np.zeros_like(g)
    s[1:-1, 1:-1] = (g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]) / 4
    g = np.where(m, a, s)
    oy, ox = min(y, 2), min(x, 2)
    return g[oy:oy + n, ox:ox + n]


def _conv(a, k, axis):
    r = len(k) // 2
    p = np.pad(a, [(r, r) if i == axis else (0, 0) for i in range(2)], mode="edge")
    out = np.zeros_like(a)
    for i, c in enumerate(k):
        out += c * (p[i:i + a.shape[0]] if axis == 0 else p[:, i:i + a.shape[1]])
    return out


_x = np.arange(-4, 5)
_G = np.exp(-_x ** 2 / (2 * 1.3 ** 2)).astype(np.float32)
_G /= _G.sum()
_D = (_x * _G / (1.3 ** 2)).astype(np.float32)                           # slope of the softened picture, per pixel
S = np.arange(-20, 20.01, .5)
Q = np.arange(-6, 7)
CLEAR = 5.0                                                              # an edge must be this many times higher than the noise of one pixel


def edges(a, most=90):
    """Clean, straight, lonely edges of a piece: rows of (y, x, direction across the edge in radians 0..pi, width in pixels, contrast)."""
    mean = float(a.mean())
    if mean <= 0:
        return np.zeros((0, 5))
    gy, gx = _conv(_conv(a, _D, 0), _G, 1), _conv(_conv(a, _G, 0), _D, 1)
    mag = np.hypot(gx, gy)
    n = np.median(np.abs(a[:, 2:] - a[:, :-2])) / .6745 / np.sqrt(2)       # light noise (and fine texture)
    lim = max(CLEAR / 25 * n, .004 * mean)                                # so high and 12 pixels wide still gets looked at
    b = 25
    h, w = a.shape
    c = mag[b:h - b, b:w - b]
    c = c[:c.shape[0] // 12 * 12, :c.shape[1] // 12 * 12]
    z = c.reshape(c.shape[0] // 12, 12, c.shape[1] // 12, 12).transpose(0, 2, 1, 3).reshape(-1, 144)
    j = z.argmax(1)
    v = z[np.arange(len(z)), j]
    cell = np.arange(len(z))
    yy = cell // (c.shape[1] // 12) * 12 + j // 12 + b
    xx = cell % (c.shape[1] // 12) * 12 + j % 12 + b
    k = np.argsort(-v)
    k = k[v[k] > lim][:most * 4]
    if not len(k):
        return np.zeros((0, 5))
    yy, xx = yy[k], xx[k]
    ux, uy = gx[yy, xx] / mag[yy, xx], gy[yy, xx] / mag[yy, xx]
    py = yy[:, None, None] + uy[:, None, None] * S[None, None] + ux[:, None, None] * Q[None, :, None]
    px = xx[:, None, None] + ux[:, None, None] * S[None, None] - uy[:, None, None] * Q[None, :, None]
    py, px = np.clip(py, 0, h - 1.001), np.clip(px, 0, w - 1.001)
    i, l = py.astype(int), px.astype(int)
    fy, fx = (py - i).astype(np.float32), (px - l).astype(np.float32)
    p = (a[i, l] * (1 - fx) + a[i, l + 1] * fx) * (1 - fy) + (a[i + 1, l] * (1 - fx) + a[i + 1, l + 1] * fx) * fy
    out = []
    for e in range(len(yy)):
        r = p[e]
        u, d = r[:5].mean(0), r[-5:].mean(0)                              # both ends of the stretch must tell the same story: a straight edge
        m = r.mean(0)
        s = np.convolve(m, [.06, .24, .4, .24, .06], "same")
        g = (s[4:] - s[:-4]) / 2                                          # slope per pixel over 2 pixels
        t = S[2:-2]
        o = np.abs(t) <= 4
        top = g[o].max()
        if top <= 0:
            continue
        q = int(np.flatnonzero(o)[g[o].argmax()])
        lo, hi = q, q
        while lo > 0 and g[lo - 1] > .12 * top:
            lo -= 1
        while hi < len(g) - 1 and g[hi + 1] > .12 * top:
            hi += 1
        if lo < 5 or hi > len(g) - 6:
            continue
        flat = max(np.abs(g[lo - 4:lo - 1]).max(), np.abs(g[hi + 2:hi + 5]).max())
        con = s[hi + 2] - s[lo + 2]
        if flat > .3 * top or con < CLEAR * n or con < .03 * mean:
            continue
        half = lambda f: t[lo:hi + 1][np.argmin(np.abs(np.convolve(f, [.25, .5, .25], "same")[lo + 2:hi + 3] - (s[lo + 2] + con / 2)))]
        if abs(half(u) - half(d)) > .35 * con / top + .8:
            continue
        g2 = np.sort(g[lo:hi + 1])[::-1]
        out.append((yy[e], xx[e], np.arctan2(uy[e], ux[e]) % np.pi, con / g2[:3].mean(), con / mean))
        if len(out) >= most:
            break
    return np.array(out).reshape(-1, 5)


def line(th, w, tau=.2, rounds=60):
    """The tau line of width^2 over direction: (across, smear, direction of the movement in degrees 0..180: 0 = left/right, 90 = up/down)."""
    X = np.c_[np.ones(len(th)), np.cos(2 * th), np.sin(2 * th)]
    y = np.minimum(w, 40.) ** 2
    y = np.log(y)                                                        # logs: a few very wide edges must not pull
    b = np.array([np.quantile(y, tau), 0, 0])
    for _ in range(rounds):
        r = y - X @ b
        wt = np.where(r > 0, tau, 1 - tau) / np.maximum(np.abs(r), .03)
        A = X * wt[:, None]
        b = np.linalg.solve(A.T @ X + np.diag([1e-6, .5, .5]), A.T @ y)
    s = np.hypot(b[1], b[2])
    big, small = np.exp(b[0] + s), np.exp(b[0] - s)
    return float(np.sqrt(small)), float(np.sqrt(max(big - small, 0))), float(np.degrees(.5 * np.arctan2(b[2], b[1])) % 180)


def one(pic, grid=(5, 7), step=1, spots=None):
    """Everything about one photo: list of edges with their place, the line for all of it, and for the nine parts of the picture.
    step 2: on the picture at half size (less noise, but nothing below about 5 pixels can be seen). spots: only round these places."""
    E = []
    size = T * step
    where = spots or [(i * pic.h / grid[0] + pic.h / grid[0] / 2, j * pic.w / grid[1] + pic.w / grid[1] / 2) for i in range(grid[0]) for j in range(grid[1])]
    for y, x in where:
        y, x = int(np.clip(y - size / 2, 0, pic.h - size)), int(np.clip(x - size / 2, 0, pic.w - size))
        e = edges(light(pic, y, x) if step == 1 else pic.level(1)[y // 2:y // 2 + T, x // 2:x // 2 + T])
        if len(e):
            e[:, 0] = e[:, 0] * step + y
            e[:, 1] = e[:, 1] * step + x
            e[:, 3] *= step
            E.append(e)
    E = np.concatenate(E) if E else np.zeros((0, 5))
    out = dict(edges=len(E), E=E, all=line(E[:, 2], E[:, 3]) if len(E) >= 60 else None, parts={})
    if len(E):
        a, b = np.minimum(E[:, 0] * 3 // pic.h, 2).astype(int), np.minimum(E[:, 1] * 3 // pic.w, 2).astype(int)
        for i in range(3):
            for j in range(3):
                k = (a == i) & (b == j)
                if k.sum() >= 40 and len(np.unique((E[k, 2] / np.pi * 6).astype(int))) >= 4:
                    out["parts"][(i, j)] = line(E[k, 2], E[k, 3])
    return out


def words(r, raw, upright=False):
    """(no clear blur / slightly soft / blurred / can't tell, why, rough spread or None) for a photo that has nothing to be compared with.
    Movement under about 4 pixels cannot be seen this way. upright: the camera was held upright, so left/right on the sensor is up/down in the picture."""
    if r["all"] is None:
        return "can't tell", "too few clean edges", None
    across, smear, deg = r["all"]
    s = (deg + 90 * upright) % 180
    way = "left/right" if s < 20 or s > 160 else "up/down" if 70 < s < 110 else "slanted \\" if s < 90 else "slanted /"
    base = 3.4 if raw else 2.9                                           # the finest edges of a sharp photo; the camera sharpens its JPGs
    name = lambda px: "slightly soft" if px <= 5 else "blurred"
    if across > base + 1.1 and smear < across:
        px = 2.3 * np.sqrt(across ** 2 - base ** 2)
        return name(px), "no direction: missed focus, about %.0f px" % px, np.eye(2) * px ** 2 / 24
    if smear > 2.9:
        px, a = 1.6 * smear, np.radians(deg)
        d = np.array([np.cos(a), np.sin(a)])
        return name(px), "moved %s, about %.0f px" % (way, px), np.outer(d, d) * px ** 2 / 12
    return "no clear blur", "under about 4 px", None
