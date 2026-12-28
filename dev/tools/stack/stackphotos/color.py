"""Colour: from the camera's own red, green and blue to a neutral finished picture, and the profiles to go with it.

The matrix comes from LibRaw's data for the camera, the white balance from the photo. The brightness curve below was
measured by comparing raw files of an A7 III with the camera's own Standard JPEGs, with slightly lighter shadows.
"""
import struct
from functools import lru_cache

import numba as nb
import numpy as np

WIDE_Y = np.array([0.2627, 0.6780, 0.0593], np.float32)          # brightness weights of the wide working space
SPACES = {                                                       # red, green, blue corners, white, transfer curve
    'srgb': ((.64, .33), (.30, .60), (.15, .06), 'srgb', 'sRGB'),
    'p3': ((.680, .320), (.265, .690), (.150, .060), 'srgb', 'Display P3'),
    'adobe': ((.64, .33), (.21, .71), (.15, .06), 2.19921875, 'Adobe RGB compatible'),
    'wide': ((.708, .292), (.170, .797), (.131, .046), 1.0, 'Linear Rec. 2020'),
}
D65 = np.array([0.95047, 1.0, 1.08883])
D50 = np.array([0.9642, 1.0, 0.8249])


@lru_cache(None)
def to_xyz(space):
    m = np.array([[x / y, 1.0, (1 - x - y) / y] for x, y in SPACES[space][:3]]).T
    return m * np.linalg.solve(m, D65)


def between(a, b):
    """Matrix from colour space a to colour space b (both linear)."""
    return np.linalg.solve(to_xyz(b), to_xyz(a))


def camera_matrix(xyz_to_cam):
    """White-balanced camera colours to the wide working space; grey stays exactly grey."""
    m = np.asarray(xyz_to_cam, float)[:3, :3] @ to_xyz('wide')
    return np.linalg.inv(m / m.sum(1, keepdims=True))


def decode(v, curve='srgb'):
    v = np.asarray(v, np.float32)
    if curve == 'srgb':
        return np.where(v <= 0.04045, v / 12.92, ((np.maximum(v, 0) + 0.055) / 1.055) ** 2.4).astype(np.float32)
    return np.maximum(v, 0) ** np.float32(curve)


def encode(x, curve='srgb'):
    x = np.asarray(x, np.float32)
    if curve == 'srgb':
        return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - 0.055).astype(np.float32)
    return np.maximum(x, 0) ** np.float32(1 / curve)


# brightness of the finished picture (sRGB-coded) for light 2^stop below clipping
_STOPS = np.array([-12, -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0.0])
_CURVE = np.array([.0022, .009, .019, .039, .077, .140, .243, .408, .628, .812, .925, 1.0])


def _smooth(x, xp, yp):
    """Monotone cubic through the points (Fritsch-Carlson slopes)."""
    h, d = np.diff(xp), np.diff(yp) / np.diff(xp)
    m = np.empty_like(yp)
    m[0], m[-1] = d[0], d[-1]
    w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    m[1:-1] = np.where(d[:-1] * d[1:] > 0, (w1 + w2) / (w1 / np.where(d[:-1] == 0, 1, d[:-1]) + w2 / np.where(d[1:] == 0, 1, d[1:])), 0)
    i = np.clip(np.searchsorted(xp, x) - 1, 0, len(h) - 1)
    t = (x - xp[i]) / h[i]
    return ((1 + 2 * t) * (1 - t) ** 2 * yp[i] + t * (1 - t) ** 2 * h[i] * m[i]
            + t * t * (3 - 2 * t) * yp[i + 1] + t * t * (t - 1) * h[i] * m[i + 1])


def tone(x):
    """The neutral brightness curve: scene light (1 = clipping) to display light."""
    x = np.asarray(x, float)
    ev = np.log2(np.maximum(x, 1e-9))
    y = decode(_smooth(np.clip(ev, _STOPS[0], 0), _STOPS, _CURVE)).astype(float)
    low = decode(_CURVE[0]) / 2.0 ** _STOPS[0]
    return np.where(ev < _STOPS[0], np.maximum(x, 0) * low, y)


def untone(y):
    """Display light back to scene light: the reverse of tone()."""
    x = np.concatenate([[0], np.geomspace(2.0 ** -14, 1, 4000)])
    return np.interp(y, tone(x), x).astype(np.float32)


N = 4096


def table(f):
    """A curve as a table indexed by the square root of the input."""
    return np.asarray(f((np.arange(N + 1) / N) ** 2), np.float32)


@nb.njit(cache=True, fastmath=True, inline='always')
def _look(t, x):
    if x <= 0:
        return t[0]
    if x >= 1:
        return t[N]
    p = np.sqrt(x) * N
    i = int(p)
    return t[i] + (t[i + 1] - t[i]) * (p - i)


@nb.njit(cache=True, fastmath=True, inline='always')
def _dither(y, x, c):
    h = (y * 73856093) ^ (x * 19349663) ^ (c * 83492791)
    h = (h ^ (h >> 13)) * 1274126177
    return ((h >> 8) & 0xffff) / 65536.0


@nb.njit(cache=True, parallel=True, fastmath=True)
def _develop(src, m1, curve, m2, code, full, dither, out, row0):
    for y in nb.prange(src.shape[0]):
        for x in range(src.shape[1]):
            a, b, c = src[y, x, 0], src[y, x, 1], src[y, x, 2]
            r = m1[0, 0] * a + m1[0, 1] * b + m1[0, 2] * c
            g = m1[1, 0] * a + m1[1, 1] * b + m1[1, 2] * c
            u = m1[2, 0] * a + m1[2, 1] * b + m1[2, 2] * c
            if curve.size > 1:
                # two thirds curve per colour (as cameras do), one third on brightness only (keeps hue)
                l = 0.2627 * r + 0.6780 * g + 0.0593 * u
                k = (_look(curve, l) / l if l > 1e-7 else 0.0) * 0.35
                r = 0.65 * _look(curve, r) + k * r
                g = 0.65 * _look(curve, g) + k * g
                u = 0.65 * _look(curve, u) + k * u
            a = m2[0, 0] * r + m2[0, 1] * g + m2[0, 2] * u
            b = m2[1, 0] * r + m2[1, 1] * g + m2[1, 2] * u
            c = m2[2, 0] * r + m2[2, 1] * g + m2[2, 2] * u
            # colours the target space cannot hold: move them towards grey of the same brightness
            lo = min(a, b, c)
            if lo < 0:
                l = max(0.2627 * r + 0.6780 * g + 0.0593 * u, 0.0)
                t = l / (l - lo) if l - lo > 1e-9 else 0.0
                t = 0.5 * (1 + t)
                a, b, c = l + t * (a - l), l + t * (b - l), l + t * (c - l)
            for i, v in ((0, a), (1, b), (2, c)):
                v = _look(code, v) * full
                d = _dither(y + row0, x, i) if dither else 0.5
                out[y, x, i] = min(max(v + d, 0.0), full)


@lru_cache(None)
def _tables(space):
    c = SPACES[space][3]
    return table(lambda x: encode(x, c)), table(tone)


def develop(src, cam, space, bits, out=None, curve=True, row0=0):
    """Linear pixels to finished ones. cam: matrix to the wide space. bits: 8 or 16."""
    code, crv = _tables(space)
    m1 = np.asarray(cam, np.float32)
    m2 = between('wide', space).astype(np.float32)
    if out is None:
        out = np.empty(src.shape, np.uint16 if bits == 16 else np.uint8)
    one = np.zeros(1, np.float32)
    _develop(src, m1, crv if curve else one, m2, code, np.float32(65535 if bits == 16 else 255), bits == 8, out, row0)
    return out


@nb.njit(cache=True, parallel=True, fastmath=True)
def _code(src, code, full, dither, out, row0):
    for y in nb.prange(src.shape[0]):
        for x in range(src.shape[1]):
            for i in range(3):
                d = _dither(y + row0, x, i) if dither else 0.5
                out[y, x, i] = min(max(_look(code, src[y, x, i]) * full + d, 0.0), full)


def code_only(src, code, bits, row0=0):
    """Linear pixels of photos that were finished before (JPEG, TIFF): put back into their own colour space."""
    out = np.empty(src.shape, np.uint16 if bits == 16 else np.uint8)
    _code(src, np.asarray(code, np.float32), np.float32(65535 if bits == 16 else 255), bits == 8, out, row0)
    return out


@nb.njit(cache=True, parallel=True, fastmath=True)
def _wide(src, m, gain, out):
    for y in nb.prange(src.shape[0]):
        for x in range(src.shape[1]):
            a, b, c = src[y, x, 0] * gain, src[y, x, 1] * gain, src[y, x, 2] * gain
            for i in range(3):
                out[y, x, i] = m[i, 0] * a + m[i, 1] * b + m[i, 2] * c


def to_wide(src, cam, gain=1.0):
    """Linear pixels in the linear Rec. 2020 space, as 32-bit numbers."""
    out = np.empty(src.shape, np.float32)
    _wide(src, np.asarray(cam, np.float32), np.float32(gain), out)
    return out


# ---- colour profiles -------------------------------------------------------------------------------------------------

def _curv(curve):
    if curve == 1.0:
        return b'curv\0\0\0\0' + struct.pack('>I', 0)
    if curve == 'srgb':
        v = np.round(decode(np.arange(1024) / 1023.0) * 65535).astype('>u2').tobytes()
        return b'curv\0\0\0\0' + struct.pack('>I', 1024) + v
    return b'curv\0\0\0\0' + struct.pack('>IH', 1, round(curve * 256))


def _build(name, columns, curve):
    """An ICC profile (version 2, matrix and curve). columns: XYZ of red, green and blue under D50."""
    fix = lambda v: struct.pack('>i', round(float(v) * 65536))
    xyz = lambda v: b'XYZ \0\0\0\0' + b''.join(fix(q) for q in v)
    raw = name.encode() + b'\0'
    desc = b'desc\0\0\0\0' + struct.pack('>I', len(raw)) + raw + b'\0' * 78
    trc = _curv(curve)
    items = [(b'desc', desc), (b'cprt', b'text\0\0\0\0No copyright, use freely\0'), (b'wtpt', xyz(D50)),
             (b'rXYZ', xyz(columns[0])), (b'gXYZ', xyz(columns[1])), (b'bXYZ', xyz(columns[2])),
             (b'rTRC', trc), (b'gTRC', trc), (b'bTRC', trc)]
    at, body, index, seen = 128 + 4 + 12 * len(items), b'', b'', {}
    for sig, d in items:
        if d not in seen:
            seen[d] = at + len(body)
            body += d + b'\0' * (-len(d) % 4)
        index += sig + struct.pack('>II', seen[d], len(d))
    head = (struct.pack('>I', at + len(body)) + b'\0\0\0\0' + struct.pack('>I', 0x02400000) + b'mntrRGB XYZ '
            + struct.pack('>6H', 2026, 1, 1, 0, 0, 0) + b'acspAPPL' + b'\0' * 4 + b'\0' * 4 + b'\0' * 4 + b'\0' * 8
            + struct.pack('>I', 0) + b''.join(fix(q) for q in D50))
    return head.ljust(128, b'\0') + struct.pack('>I', len(items)) + index + body


@lru_cache(None)
def profile(space):
    """The ICC profile for one of SPACES."""
    curve, name = SPACES[space][3:5]
    brad = np.array([[.8951, .2664, -.1614], [-.7502, 1.7135, .0367], [.0389, -.0685, 1.0296]])
    adapt = np.linalg.inv(brad) @ np.diag((brad @ D50) / (brad @ D65)) @ brad
    return _build(name, (adapt @ to_xyz(space)).T, curve)


def linear_profile(icc):
    """The same colours as a photo's own profile, but for plain linear light."""
    got = {}
    try:
        n = struct.unpack_from('>I', icc, 128)[0]
        for i in range(n):
            sig, off, _ = struct.unpack_from('>4sII', icc, 132 + 12 * i)
            if sig in (b'rXYZ', b'gXYZ', b'bXYZ'):
                got[sig] = [v / 65536 for v in struct.unpack_from('>3i', icc, off + 8)]
    except (struct.error, TypeError):
        pass
    if len(got) != 3:
        return linear_profile(profile('srgb'))
    return _build('Linear light', [got[k] for k in (b'rXYZ', b'gXYZ', b'bXYZ')], 1.0)


def profile_curve(icc):
    """The brightness curve inside a matrix profile as (decode table, encode table), or None if there is none.

    Both tables have 4096 steps over 0..1; the first turns stored values into light, the second does the reverse.
    """
    try:
        n = struct.unpack_from('>I', icc, 128)[0]
        for i in range(n):
            sig, off, size = struct.unpack_from('>4sII', icc, 132 + 12 * i)
            if sig != b'gTRC':
                continue
            x = np.linspace(0, 1, N + 1)
            if icc[off:off + 4] == b'curv':
                k = struct.unpack_from('>I', icc, off + 8)[0]
                if k == 0:
                    y = x
                elif k == 1:
                    y = x ** (struct.unpack_from('>H', icc, off + 12)[0] / 256)
                else:
                    t = np.frombuffer(icc, '>u2', k, off + 12) / 65535.0
                    y = np.interp(x, np.linspace(0, 1, k), t)
            elif icc[off:off + 4] == b'para':
                f = struct.unpack_from('>H', icc, off + 8)[0]
                p = [v / 65536 for v in struct.unpack_from('>%di' % (1, 3, 4, 5, 7)[f], icc, off + 12)]
                g, a, b, c, d, e, h = (p + [0] * 7)[:7]
                if f == 0:
                    y = x ** g
                elif f == 1:
                    y = np.where(x >= -b / a, np.maximum(a * x + b, 0) ** g, 0)
                elif f == 2:
                    y = np.where(x >= -b / a, np.maximum(a * x + b, 0) ** g + c, c)
                elif f == 3:
                    y = np.where(x >= d, np.maximum(a * x + b, 0) ** g, c * x)
                else:
                    y = np.where(x >= d, np.maximum(a * x + b, 0) ** g + e, c * x + h)
            else:
                return None
            y = np.maximum.accumulate(np.clip(y, 0, 1))
            back = np.interp((np.arange(N + 1) / N) ** 2, y + np.arange(N + 1) * 1e-12, x)      # indexed by root of light
            return y.astype(np.float32), back.astype(np.float32)
    except (struct.error, ZeroDivisionError, ValueError, IndexError):
        pass
    return None
