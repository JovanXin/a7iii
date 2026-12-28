"""Real detail from many slightly shifted photos.

Every photo of a hand-held series samples the scene at other places. Starting from the plain average (enlarged if asked),
the picture is corrected in a few rounds: predict what each sensor pixel of each photo should have seen, compare with what
it did see, and spread the differences back to where they came from. Only measured differences ever add detail; where
photos disagree (movement) or are missing, the average simply stays.

This is iterative back-projection (Irani and Peleg, 1991) applied directly to the sensor's colour mosaic.
"""
import os
import tempfile

import cv2
import numba as nb
import numpy as np

from .align import STEP, _sample, apply

Q1, Q0, NONE = 40000.0, 4000.0, 65535                        # light is stored as 16-bit numbers: v * Q1 + Q0; NONE: no data


@nb.njit(cache=True, parallel=True, fastmath=False)
def _quantize(m, out):
    for y in nb.prange(m.shape[0]):
        for x in range(m.shape[1]):
            v = m[y, x]
            out[y, x] = NONE if v != v else np.uint16(min(max(v * Q1 + Q0 + 0.5, 0.0), 65534.0))


@nb.njit(cache=True, fastmath=True, inline='always')
def _node(mesh, y, x):
    """Bilinear look-up in a coordinate mesh."""
    fy, fx = y / STEP, x / STEP
    i = min(max(int(np.floor(fy)), 0), mesh.shape[0] - 2)
    j = min(max(int(np.floor(fx)), 0), mesh.shape[1] - 2)
    fy, fx = fy - i, fx - j
    a = mesh[i, j, 0] * (1 - fx) + mesh[i, j + 1, 0] * fx
    b = mesh[i + 1, j, 0] * (1 - fx) + mesh[i + 1, j + 1, 0] * fx
    c = mesh[i, j, 1] * (1 - fx) + mesh[i, j + 1, 1] * fx
    d = mesh[i + 1, j, 1] * (1 - fx) + mesh[i + 1, j + 1, 1] * fx
    return a * (1 - fy) + b * fy, c * (1 - fy) + d * fy


@nb.njit(cache=True, parallel=True, fastmath=True)
def _differences(raw, y0, inv, pic, top, scale, out):
    """What the sensor saw minus what the present picture predicts, for raw rows from y0 on. 1e9 = no prediction."""
    H, W = pic.shape[0], pic.shape[1]
    for i in nb.prange(raw.shape[0]):
        jy = y0 + i
        for jx in range(raw.shape[1]):
            px, py = _node(inv, float(jy), float(jx))
            u = (px + 0.5) * scale - 0.5
            v = (py + 0.5) * scale - 0.5 - top
            iu, iv = int(np.floor(u)), int(np.floor(v))
            if iu < 1 or iv < 1 or iu >= W - 2 or iv >= H - 2 or raw[i, jx] == NONE:
                out[i, jx] = 1e9
                continue
            c = (jy & 1) + (jx & 1)
            tu, tv = np.float32(u - iu), np.float32(v - iv)
            a0 = ((-0.5 * tu + 1.0) * tu - 0.5) * tu
            a1 = (1.5 * tu - 2.5) * tu * tu + 1.0
            a2 = ((-1.5 * tu + 2.0) * tu + 0.5) * tu
            a3 = (0.5 * tu - 0.5) * tu * tu
            b0 = ((-0.5 * tv + 1.0) * tv - 0.5) * tv
            b1 = (1.5 * tv - 2.5) * tv * tv + 1.0
            b2 = ((-1.5 * tv + 2.0) * tv + 0.5) * tv
            b3 = (0.5 * tv - 0.5) * tv * tv
            s = np.float32(0)
            for k, b in ((-1, b0), (0, b1), (1, b2), (2, b3)):
                r = pic[iv + k]
                s += b * (a0 * r[iu - 1, c] + a1 * r[iu, c] + a2 * r[iu + 1, c] + a3 * r[iu + 2, c])
            out[i, jx] = (raw[i, jx] - Q0) / Q1 - s


@nb.njit(cache=True, parallel=True, fastmath=True)
def _spread(diff, y0, fwd, trust, top, scale, reach, num, den, sq):
    """Collects, for every picture pixel, the differences measured near it in one photo."""
    H, W = num.shape[0], num.shape[1]
    rows, cols = diff.shape
    r2 = np.float32(1.0 / (reach * reach))
    n = int(reach + 0.5)
    th, tw = trust.shape
    for i in nb.prange(H):
        y = (i + top + 0.5) / scale - 0.5
        ty = min(max(int(y / 4), 0), th - 1)
        for j in range(W):
            x = (j + 0.5) / scale - 0.5
            t = trust[ty, min(max(int(x / 4), 0), tw - 1)]
            if t == 0:
                continue
            u, v = _node(fwd, y, x)
            cu, cv = int(np.floor(u + 0.5)), int(np.floor(v + 0.5))
            if cu < n or cu >= cols - n or cv - y0 < n or cv - y0 >= rows - n:
                continue
            k = np.float32(t / 255.0)
            for b in range(-n, n + 1):
                dy = np.float32(cv + b - v)
                row = diff[cv + b - y0]
                for a in range(-n, n + 1):
                    dx = np.float32(cu + a - u)
                    q = np.float32(1.0) - (dx * dx + dy * dy) * r2
                    if q <= 0:
                        continue
                    d = row[cu + a]
                    if d > 1e8:
                        continue
                    q = q * q * k
                    c = ((cv + b) & 1) + ((cu + a) & 1)
                    num[i, j, c] += q * d
                    den[i, j, c] += q
                    sq[i, j, c] += q * q


@nb.njit(cache=True, parallel=True, fastmath=True)
def _judge(pic, num, den, sq, hold, na, nb2, out):
    """Turns the sums into corrections (left in num) and returns their energy in units of the expected noise.

    A pixel is only corrected as far as all three colours were measured near it; otherwise the pattern of the colour
    filters would show."""
    for i in nb.prange(pic.shape[0]):
        for j in range(pic.shape[1]):
            e = np.float32(0)
            low = min(den[i, j, 0], den[i, j, 1], den[i, j, 2])
            sure = low / (low + hold)
            for c in range(3):
                k = sure / max(den[i, j, c], np.float32(1e-6))
                d = num[i, j, c] * k
                num[i, j, c] = d
                var = (na[c] * max(pic[i, j, c], np.float32(0)) + nb2[c]) * (sq[i, j, c] * k * k) + np.float32(1e-12)
                e += d * d / var
            out[i, j] = e / 3


@nb.njit(cache=True, parallel=True, fastmath=True)
def _correct(pic, d, energy, floor, limit):
    """Adds the corrections, held back where they are no stronger than noise."""
    for i in nb.prange(pic.shape[0]):
        for j in range(pic.shape[1]):
            g = max(np.float32(1.0) - floor / max(energy[i, j], np.float32(1e-6)), np.float32(0.0))
            for c in range(3):
                pic[i, j, c] += g * min(max(d[i, j, c], -limit), limit)


def inverse_mesh(move, size):
    """Mesh over the photo's own pixels that gives the matching reference position."""
    w, h = size
    ny, nx = -(-(h - 1) // STEP) + 1, -(-(w - 1) // STEP) + 1
    yy, xx = np.mgrid[0:ny, 0:nx] * float(STEP)
    q = np.stack([xx, yy], -1).reshape(-1, 2)
    p = apply(np.linalg.inv(move.H), q)
    if move.bend is not None:
        b = move.bend
        for _ in range(8):
            p = apply(np.linalg.inv(move.H), q - _sample(b, p))
    return p.reshape(ny, nx, 2)


class Store:
    """Keeps the sensor data of many photos on disk (in the temporary folder), so memory stays small."""

    def __init__(self):
        self.dir = tempfile.TemporaryDirectory(prefix='stack-photos-')
        self.items = []

    def add(self, photo, move, trust):
        """trust: weight picture at half size (0..1) or None."""
        if not self.items:
            g = np.array(photo.wb if photo.wb is not None else (1, 1, 1), np.float32)
            self.na, self.nb = np.float32(photo.noise[0]) * g, np.float32(photo.noise[1]) * g * g
        m = photo.mosaic
        if m is None:                                        # a finished picture: take the colours a sensor would have
            a = photo.rgb()
            m = a[..., 1].copy()
            m[0::2, 0::2], m[1::2, 1::2] = a[0::2, 0::2, 0], a[1::2, 1::2, 2]
        h, w = m.shape
        path = os.path.join(self.dir.name, '%04d' % len(self.items))
        q = np.empty((h, w), np.uint16)
        _quantize(m, q)
        q.tofile(path)
        del q, m
        if trust is None:
            t = np.full((h // 4, w // 4), 255, np.uint8)
        else:
            t = cv2.erode(trust, np.ones((3, 3), np.uint8))
            t = np.round(cv2.resize(t, (w // 4, h // 4), interpolation=cv2.INTER_AREA) * 255).astype(np.uint8)
        fwd = move.mesh() if move is not None else None
        if fwd is None:
            ny, nx = -(-(h - 1) // STEP) + 1, -(-(w - 1) // STEP) + 1
            yy, xx = np.mgrid[0:ny, 0:nx] * float(STEP)
            fwd = np.stack([xx, yy], -1)
            inv = fwd
        else:
            inv = inverse_mesh(move, (w, h))
        self.items.append((path, (h, w), fwd, inv, t))

    def close(self):
        self.dir.cleanup()


def _aperture(scale):
    """The extra blur of a sensor pixel against a finer picture pixel (same spread as the difference of the two boxes)."""
    a = (scale * scale - 1) / 24
    return np.array([a, 1 - 2 * a, a], np.float32)


def refine(prior, store, scale, rounds, talk, sink, reach=None, hold=0.6, use=None, band=384, rows=None, floor=0.7,
           what='Working out detail'):
    """Refines `prior` (linear RGB at the reference's size) to `scale` times its size.

    sink(y, part) receives finished rows in order. use: which stored photos to use. rows: only these picture rows."""
    h0, w0 = prior.shape[:2]
    H, W = int(round(h0 * scale)) // 2 * 2, int(round(w0 * scale)) // 2 * 2
    items = store.items if use is None else [store.items[i] for i in use]
    reach = reach or float(np.clip(np.sqrt(8.0 / len(items)), 0.95, 1.9))      # about six samples of each colour
    pad = int(10 * scale) + 4 * rounds
    blur = _aperture(scale)
    ya, yb = rows or (0, H)
    files = [open(it[0], 'rb') for it in items]
    parts = list(range(ya, yb, band))
    for n, y in enumerate(parts):
        if talk:
            talk.step(what, n + 1, len(parts), 'part')
        e = min(y + band, yb)
        t, b = max(0, y - pad), min(H, e + pad)
        mx = np.broadcast_to(((np.arange(W) + 0.5) / scale - 0.5).astype(np.float32), (b - t, W))
        my = np.broadcast_to((((np.arange(t, b) + 0.5) / scale - 0.5))[:, None], (b - t, W))
        lo = max(0, int(my[0, 0]) - 6)
        hi = min(h0, int(my[-1, 0]) + 8)
        if scale == 1:
            pic = prior[t:b].copy()
        else:
            pic = cv2.remap(prior[lo:hi], mx.copy(), (my - lo).astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
        num, den, sq = np.zeros_like(pic), np.zeros_like(pic), np.zeros_like(pic)
        for r in range(rounds):
            num[:] = 0
            den[:] = 0
            sq[:] = 0
            seen = pic if scale == 1 else cv2.sepFilter2D(pic, cv2.CV_32F, blur, blur, borderType=cv2.BORDER_REFLECT_101)
            for (_, (h, w), fwd, inv, trust), f in zip(items, files):
                i0, i1 = max(0, int(my[0, 0] // STEP)), int(my[-1, 0] // STEP) + 2
                part = fwd[i0:i1 + 1, :, 1]
                r0 = int(np.clip(np.floor(part.min()) - 3, 0, h))
                r1 = int(np.clip(np.ceil(part.max()) + 4, 0, h))
                if r1 - r0 < 4:
                    continue
                d = np.empty((r1 - r0, w), np.float32)
                f.seek(r0 * w * 2)
                raw = np.fromfile(f, np.uint16, (r1 - r0) * w).reshape(r1 - r0, w)
                _differences(raw, r0, inv, seen, t, float(scale), d)
                _spread(d, r0, fwd, trust, t, float(scale), reach, num, den, sq)
            energy = np.empty(pic.shape[:2], np.float32)
            _judge(pic, num, den, sq, np.float32(hold), store.na, store.nb, energy)
            energy = cv2.GaussianBlur(energy, (0, 0), 1.0 * scale)
            _correct(pic, num, energy, np.float32(floor), np.float32(0.5))
        sink(y, pic[y - t:e - t])
    for f in files:
        f.close()
    if talk:
        talk.done()
    return H, W
