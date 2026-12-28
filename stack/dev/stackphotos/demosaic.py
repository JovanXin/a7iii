"""Turns the sensor's one-colour-per-pixel mosaic into full RGB, fast enough for long series.

Green is estimated along rows and along columns, the two are mixed by how smoothly the colour difference runs in each
direction, and red and blue follow from smoothed colour differences. Works on linear, white-balanced floats and does
not clip, so averages and merges stay exact.
"""
import numba as nb
import numpy as np

PAD = 8


@nb.njit(cache=True, fastmath=True)
def _block(m, r0, r1, c0, out):
    """Rows r0..r1 of the padded mosaic m. c0 = colours of the 2x2 cell: 0 red, 1 green, 2 blue."""
    H, W = m.shape
    n = r1 - r0
    y0 = r0 - 6
    hh = n + 12
    dh = np.zeros((hh, W), np.float32)
    dv = np.zeros((hh, W), np.float32)
    # green minus the other colour, estimated along the row and along the column
    for i in range(hh):
        y = y0 + i
        for x in range(2, W - 2):
            g_here = c0[y & 1, x & 1] == 1
            a = m[y, x]
            h = 0.5 * (m[y, x - 1] + m[y, x + 1]) + 0.25 * (2 * a - m[y, x - 2] - m[y, x + 2])
            v = 0.5 * (m[y - 1, x] + m[y + 1, x]) + 0.25 * (2 * a - m[y - 2, x] - m[y + 2, x])
            if g_here:
                dh[i, x] = a - h
                dv[i, x] = a - v
            else:
                dh[i, x] = h - a
                dv[i, x] = v - a
    # smoothness of each estimate along its own direction, summed over a 5x5 neighbourhood
    gh = np.zeros((hh, W), np.float32)
    gv = np.zeros((hh, W), np.float32)
    for i in range(1, hh - 1):
        for x in range(3, W - 3):
            gh[i, x] = abs(dh[i, x - 1] - dh[i, x + 1]) + abs(2 * dh[i, x] - dh[i, x - 1] - dh[i, x + 1])
            gv[i, x] = abs(dv[i - 1, x] - dv[i + 1, x]) + abs(2 * dv[i, x] - dv[i - 1, x] - dv[i + 1, x])
    sh = np.zeros((hh, W), np.float32)
    sv = np.zeros((hh, W), np.float32)
    for i in range(1, hh - 1):
        for x in range(5, W - 5):
            sh[i, x] = gh[i, x - 2] + gh[i, x + 2] + 2 * (gh[i, x - 1] + gh[i, x + 1]) + 3 * gh[i, x]
            sv[i, x] = gv[i, x - 2] + gv[i, x + 2] + 2 * (gv[i, x - 1] + gv[i, x + 1]) + 3 * gv[i, x]
    # d = green minus the pixel's own colour at red and blue pixels; wh = trust in the row direction
    d = np.zeros((hh, W), np.float32)
    wh = np.full((hh, W), np.float32(0.5))
    for i in range(3, hh - 3):
        y = y0 + i
        for x in range(5, W - 5):
            a = sh[i - 2, x] + sh[i + 2, x] + 2 * (sh[i - 1, x] + sh[i + 1, x]) + 3 * sh[i, x] + 1e-6
            b = sv[i - 2, x] + sv[i + 2, x] + 2 * (sv[i - 1, x] + sv[i + 1, x]) + 3 * sv[i, x] + 1e-6
            a *= a
            b *= b
            w = b / (a + b)
            wh[i, x] = w
            if c0[y & 1, x & 1] != 1:
                eh = 0.25 * (dh[i, x - 1] + dh[i, x + 1]) + 0.5 * dh[i, x]
                ev = 0.25 * (dv[i - 1, x] + dv[i + 1, x]) + 0.5 * dv[i, x]
                d[i, x] = w * eh + (1 - w) * ev
    # the other colour at red and blue pixels, from the four diagonal neighbours
    e = np.zeros((hh, W), np.float32)
    for i in range(4, hh - 4):
        y = y0 + i
        for x in range(6, W - 6):
            if c0[y & 1, x & 1] != 1:
                p = abs(d[i - 1, x - 1] - d[i + 1, x + 1]) + abs(m[y - 1, x - 1] - m[y + 1, x + 1]) + 1e-6
                q = abs(d[i - 1, x + 1] - d[i + 1, x - 1]) + abs(m[y - 1, x + 1] - m[y + 1, x - 1]) + 1e-6
                e[i, x] = 0.5 * (q * (d[i - 1, x - 1] + d[i + 1, x + 1]) + p * (d[i - 1, x + 1] + d[i + 1, x - 1])) / (p + q)
    for i in range(6, hh - 6):
        y = y0 + i
        o = out[y - PAD]
        for x in range(PAD, W - PAD):
            c = c0[y & 1, x & 1]
            a = m[y, x]
            if c != 1:
                g = a + d[i, x]
                o[x - PAD, 1] = g
                o[x - PAD, c] = a
                o[x - PAD, 2 - c] = g - e[i, x]
            else:
                o[x - PAD, 1] = a
                w = wh[i, x]
                rc = c0[y & 1, (x + 1) & 1]          # colour sitting left and right of this green pixel
                h1 = 0.5 * (d[i, x - 1] + d[i, x + 1])
                v1 = 0.5 * (e[i - 1, x] + e[i + 1, x])
                h2 = 0.5 * (e[i, x - 1] + e[i, x + 1])
                v2 = 0.5 * (d[i - 1, x] + d[i + 1, x])
                w1 = (w + 0.5) / 2                    # the real samples of that colour get at least a quarter
                o[x - PAD, rc] = a - (w1 * h1 + (1 - w1) * v1) if w < 0.5 else a - (w * h1 + (1 - w) * v1)
                o[x - PAD, 2 - rc] = a - (w * h2 + (1 - w) * v2)


@nb.njit(cache=True, parallel=True, fastmath=True)
def _run(m, c0, out):
    h = out.shape[0]
    step = 64
    for k in nb.prange((h + step - 1) // step):
        a = PAD + k * step
        _block(m, a, min(a + step, PAD + h), c0, out)


def demosaic(mosaic, pattern, out=None):
    """mosaic: float32 (h, w), linear and white balanced. pattern: 2x2 colour numbers. Returns float32 (h, w, 3)."""
    h, w = mosaic.shape
    m = np.pad(mosaic, PAD, mode='reflect')          # an even reflect keeps the colour pattern in step
    if out is None:
        out = np.empty((h, w, 3), np.float32)
    _run(m, np.asarray(pattern, np.int64), out)
    return out
