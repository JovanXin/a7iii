"""Made-up photo series with known truth, written as real files (raw DNG mosaics, JPEG, TIFF)."""
import datetime
import os
import struct
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from stackphotos import color, exif                                                    # noqa: E402
from stackphotos.cli import _threads                                                   # noqa: E402

_threads()

XYZ_TO_CAM = np.array([[0.7374, -0.2389, -0.0551], [-0.5435, 1.3162, 0.2519], [-0.1006, 0.1795, 0.6552]])
WB = np.array([2.60, 1.0, 1.40])
BLACK, WHITE = 512, 15360
CAM = color.camera_matrix(XYZ_TO_CAM)                                                  # camera colours to wide space


def _bands(rng, h, w, first, last, power):
    """Natural-looking random detail: every octave adds finer, weaker structure."""
    out = np.zeros((h, w), np.float32)
    s = first
    while s >= last:
        n = rng.normal(size=(int(h / s) + 3, int(w / s) + 3)).astype(np.float32)
        out += cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC) * s ** power
        s /= 2
    return out / out.std()


def scene(w, h, seed=0, high=0.9):
    """A picture in the camera's own linear colours (0..1): soft areas, fine texture, hard edges, lines, lettering."""
    rng = np.random.default_rng(seed)
    light = 0.16 * np.exp(0.55 * _bands(rng, h, w, w / 3, 16, 0.8))
    tex = _bands(rng, h, w, 10, 1.2, 0.25)
    where = np.clip(_bands(rng, h, w, w / 5, w / 32, 1.0) * 0.6 + 0.6, 0.05, 1.2)
    warm, green = 0.16 * _bands(rng, h, w, w / 3, 40, 0.8), 0.08 * _bands(rng, h, w, w / 3, 40, 0.8)
    light = light * np.exp(0.25 * where * tex)
    img = np.stack([light * np.exp(warm), light * np.exp(green), light * np.exp(-warm)], -1)
    for _ in range(40):                                                                # hard-edged shapes
        v = 0.02 + 0.75 * rng.random() ** 1.5
        c = tuple(float(q) for q in np.clip(v * np.exp(0.45 * rng.normal(size=3)), 0.01, 0.9))
        x, y, r = rng.integers(0, w), rng.integers(0, h), rng.integers(w // 70, w // 18)
        k = rng.integers(0, 4)
        if k == 0:
            cv2.circle(img, (int(x), int(y)), int(r), c, -1, cv2.LINE_AA)
        elif k == 1:
            p = cv2.boxPoints(((float(x), float(y)), (float(r) * 2, float(r)), float(rng.random() * 90)))
            cv2.fillPoly(img, [np.int32(p * 16)], c, cv2.LINE_AA, 4)
        else:
            for i in range(9):
                cv2.line(img, (int(x + i * r / 5), int(y)), (int(x + i * r / 5 + r / 2), int(y + r * 2)), c, 1 + i % 3, cv2.LINE_AA)
    for i in range(12):
        t = ('stack', 'A7 III', 'f/2.8', 'focus', '1/250', 'bracket', '0123')[i % 7]
        ink = np.zeros((h, w), np.uint8)
        cv2.putText(ink, t, (int(rng.integers(0, w * 3 // 4)), int(rng.integers(h // 10, h))), cv2.FONT_HERSHEY_SIMPLEX,
                    float(w / 1600 * (0.4 + rng.random())), 255, 1 + i % 2, cv2.LINE_AA)
        ink = ink[..., None].astype(np.float32) / 255
        img = img * (1 - ink) + ink * np.array((0.7, 0.7, 0.65) if i % 2 else (0.02, 0.02, 0.03), np.float32)
    return np.clip(img @ np.linalg.inv(CAM).T.astype(np.float32), 0.002, high).astype(np.float32)


def mosaic(img):
    m = img[..., 1].copy()
    m[0::2, 0::2] = img[0::2, 0::2, 0]
    m[1::2, 1::2] = img[1::2, 1::2, 2]
    return m


def sensor(img, exposure=1.0, full=60000.0, read=3.0, rng=None):
    """White-balanced camera light to raw numbers: colour filters, clipping, photon and read noise, 14 bits.

    full: electrons at clipping (60000 is about ISO 100-200; 1500 about ISO 6400)."""
    g = mosaic(np.ones(img.shape, np.float32) * (1 / WB).astype(np.float32))
    e = mosaic(img) * g * exposure * full
    if rng is not None:
        e = np.where(e < 1e4, rng.poisson(np.clip(e, 0, 1e4)), e + rng.normal(size=e.shape) * np.sqrt(np.maximum(e, 0)))
        e = e + rng.normal(size=e.shape) * read
    v = e / full * (WHITE - BLACK) + BLACK
    return np.clip(np.round(v), 0, WHITE + 300).astype(np.uint16)


_L = lambda *v: (4, len(v), struct.pack('<%dI' % len(v), *v))
_S = lambda *v: (3, len(v), struct.pack('<%dH' % len(v), *v))
_R = lambda *v: (5, len(v), b''.join(struct.pack('<II', int(round(x * 1000000)), 1000000) for x in v))
_SR = lambda *v: (10, len(v), b''.join(struct.pack('<ii', int(round(x * 10000)), 10000) for x in v))
_A = lambda t: (2, len(t) + 1, t.encode() + b'\0')


def facts(taken, shutter, iso=100, aperture=8.0, focal=50.0, bias=0.0):
    t = taken.strftime('%Y:%m:%d %H:%M:%S')
    sh = (5, 1, struct.pack('<II', 1, int(round(1 / shutter))) if shutter < 0.3 else struct.pack('<II', int(round(shutter * 10)), 10))
    return {0x829a: sh, 0x829d: _R(aperture), 0x8827: _S(iso), 0x9003: _A(t), 0x9004: _A(t), 0x9204: _SR(bias),
            0x9291: _A('%03d' % (taken.microsecond // 1000)), 0x920a: _R(focal), 0xa434: _A('Test lens 50 mm')}


def write_dng(path, raw, taken, shutter, orientation=1, **kw):
    h, w = raw.shape
    with open(path, 'wb') as f:
        f.write(b'II*\0\0\0\0\0')
        f.write(raw.astype('<u2').tobytes())
        at = f.tell()
        main = {254: _L(0), 256: _L(w), 257: _L(h), 258: _S(16), 259: _S(1), 262: _S(32803), 271: _A('SONY'), 272: _A('ILCE-7M3'),
                273: _L(8), 274: _S(orientation), 277: _S(1), 278: _L(h), 279: _L(raw.nbytes), 284: _S(1),
                306: _A(taken.strftime('%Y:%m:%d %H:%M:%S')), 33421: _S(2, 2), 33422: (1, 4, bytes([0, 1, 1, 2])),
                50706: (1, 4, bytes([1, 4, 0, 0])), 50707: (1, 4, bytes([1, 1, 0, 0])), 50708: _A('Sony ILCE-7M3'),
                50714: _S(BLACK), 50717: _S(WHITE), 50721: _SR(*XYZ_TO_CAM.ravel()), 50728: _R(*(1 / WB)), 50778: _S(21)}
        f.write(exif.pack_all(main, facts(taken, shutter, **kw), {}, at))
        f.seek(4)
        f.write(struct.pack('<I', at))


def squeeze(raw):
    """Sony's compressed raw format: 16 pixels of one colour in 16 bytes, as brightest, darkest and 14 steps of 7 bits.

    Returns the bytes and the numbers a reader gets back from them (width: a multiple of 32)."""
    edge = [0] + [v // 4 for v in CURVE] + [4095]
    curve = np.concatenate([[0]] + [np.full(edge[i + 1] - edge[i], 1 << i) for i in range(5)]).cumsum()
    level = curve[0:4096:2]                                                     # what each 11-bit number stands for
    h, w = raw.shape
    near = np.searchsorted((level[1:] + level[:-1]) / 2, raw).astype(np.int64)
    v = near.reshape(h, w // 32, 16, 2).swapaxes(2, 3)                          # rows, blocks, even and odd columns, 16 pixels
    hi, lo = v.argmax(3), v.argmin(3)
    lo = np.where(hi == lo, (hi + 1) % 16, lo)
    top, low = v.max(3), v.min(3)
    shift = sum((top - low >= 128 << k).astype(np.int64) for k in range(4))
    bits = [np.uint64(top | low << 11 | hi << 22 | lo << 26), np.zeros(top.shape, np.uint64)]
    back = np.empty_like(v)
    for i in range(16):
        step = (v[..., i] - low) >> shift
        back[..., i] = np.where(i == hi, top, np.where(i == lo, low, np.minimum((step << shift) + low, 2047)))
        at = 30 + 7 * (i - (hi < i) - (lo < i))
        for k in (0, 1):                                                       # two halves of 64 bits
            here = at - 64 * k
            part = np.where((here >= 0) & (here < 64), np.uint64(step) << np.uint64(np.clip(here, 0, 63)),
                            np.where((here < 0) & (here > -7), np.uint64(step) >> np.uint64(np.clip(-here, 0, 63)), np.uint64(0)))
            bits[k] |= np.where((i == hi) | (i == lo), np.uint64(0), part)
    return np.stack(bits, 3).astype('<u8').tobytes(), level[back].swapaxes(2, 3).reshape(h, w).astype(np.uint16)


CURVE = (8000, 10400, 12900, 14100)                                             # the A7 III's own numbers


def write_arw(path, raw, taken, shutter, compressed=True, **kw):
    """The sensor numbers in a Sony file, compressed or not."""
    h, w = raw.shape
    data = squeeze(raw)[0] if compressed else raw.astype('<u2').tobytes()
    with open(path, 'wb') as f:
        f.write(b'II*\0\0\0\0\0' + data)
        at = f.tell()
        neutral = [int(round(1024 * WB[c])) for c in (0, 1, 1, 2)]
        main = {254: _L(0), 256: _L(w), 257: _L(h), 258: _S(8 if compressed else 14), 259: _S(32767), 262: _S(32803), 271: _A('SONY'),
                272: _A('ILCE-7M3'), 273: _L(8), 274: _S(1), 277: _S(1), 278: _L(h), 279: _L(len(data)), 284: _S(1),
                306: _A(taken.strftime('%Y:%m:%d %H:%M:%S')), 0x7000: _S(2 if compressed else 0), 0x7010: _S(*CURVE),
                0x7310: _S(*[BLACK] * 4), 0x7313: (8, 4, struct.pack('<4h', *neutral)), 0x787f: _S(*[WHITE] * 3),
                33421: _S(2, 2), 33422: (1, 4, bytes([0, 1, 1, 2]))}
        f.write(exif.pack_all(main, facts(taken, shutter, **kw), {}, at))
        f.seek(4)
        f.write(struct.pack('<I', at))


def write_jpg(path, a8, taken, shutter, quality=96, **kw):
    """a8: finished RGB, 8 bit."""
    ok, d = cv2.imencode('.jpg', a8[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, quality, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, 0x111111])
    d = d.tobytes()
    main = {271: _A('SONY'), 272: _A('ILCE-7M3'), 274: _S(1), 306: _A(taken.strftime('%Y:%m:%d %H:%M:%S'))}
    x = b'Exif\0\0II*\0' + struct.pack('<I', 8) + exif.pack_all(main, facts(taken, shutter, **kw), {}, 8)
    with open(path, 'wb') as f:
        f.write(d[:2] + b'\xff\xe1' + struct.pack('>H', len(x) + 2) + x + d[2:])


T0 = datetime.datetime(2026, 5, 1, 12, 0, 0)


def later(s):
    return T0 + datetime.timedelta(seconds=s)


def moved(big, H, w, h, over=2):
    """A w x h view of the finer picture `big` (over times larger), moved by H (view pixels to scene pixels at view scale).

    Each pixel averages over x over points, like a real pixel with an anti-alias filter."""
    out = np.zeros((h, w, big.shape[2]), np.float32) if big.ndim == 3 else np.zeros((h, w), np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    n = over
    for a in range(n):
        for b in range(n):
            x, y = xx + (a + .5) / n - .5, yy + (b + .5) / n - .5
            d = H[2, 0] * x + H[2, 1] * y + H[2, 2]
            u, v = (H[0, 0] * x + H[0, 1] * y + H[0, 2]) / d, (H[1, 0] * x + H[1, 1] * y + H[1, 2]) / d
            u, v = (u + .5) * over - .5, (v + .5) * over - .5
            out += cv2.remap(big, u.astype(np.float32), v.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
    return out / n / n


def psnr(a, b, cut=16):
    """Similarity in decibels, on display-coded values."""
    f = lambda x: color.encode(np.clip(x, 0, 1))
    d = (f(a) - f(b))[cut:-cut, cut:-cut]
    return float(-10 * np.log10(np.mean(d ** 2) + 1e-12))


def disc(r):
    """The blur of an out-of-focus point: a disc of radius r pixels."""
    n = int(np.ceil(r)) + 1
    yy, xx = np.mgrid[-n:n + 1, -n:n + 1]
    k = np.clip(r + 0.5 - np.sqrt(xx * xx + yy * yy), 0, 1).astype(np.float32)
    return k / k.sum()


def blur(a, r):
    return a.copy() if r < 0.3 else cv2.filter2D(a, -1, disc(r), borderType=cv2.BORDER_REFLECT_101)


def depth_scene(w, h, seed=0):
    """Layers from far to near: (picture, cover, depth). Depth 1 is far, 0 is near; the ground slopes towards the viewer."""
    rng = np.random.default_rng(seed)
    layers = [(scene(w, h, seed), None, np.linspace(1.0, 0.45, h)[:, None] * np.ones((1, w)))]
    tex = scene(w, h, seed + 50)
    for z in (0.62, 0.35):
        a = np.zeros((h, w), np.uint8)
        for _ in range(4):
            c, r = (int(rng.integers(w)), int(rng.integers(h))), int(rng.integers(w // 16, w // 8))
            t = np.linspace(0, 2 * np.pi, 60)[:-1]
            rad = r * (1 + 0.12 * np.sin(5 * t + rng.random() * 6) + 0.06 * np.sin(11 * t))
            cv2.fillPoly(a, [np.int32(np.stack([c[0] + rad * np.cos(t), c[1] + rad * np.sin(t)], 1) * 16)], 255, cv2.LINE_AA, 4)
        layers.append((np.roll(tex, int(z * 1000), 1) * (0.5 + z), a.astype(np.float32) / 255, z))
    a = np.zeros((h, w), np.uint8)                                             # thin hairs right in front
    for _ in range(14):
        p = [(int(rng.integers(w)), int(rng.integers(h))) for _ in range(2)]
        cv2.line(a, p[0], p[1], 255, int(rng.integers(1, 4)), cv2.LINE_AA)
    layers.append((np.ones((h, w, 3), np.float32) * np.array((.35, .30, .22), np.float32), a.astype(np.float32) / 255, 0.1))
    return layers


def depth_view(layers, focus, strength=12.0, lens=0.6):
    """What a lens focused at `focus` sees. strength: blur radius in pixels for the full depth range; 0 = all sharp.
    lens: softness of the lens itself."""
    pic, _, z = layers[0]
    r = np.abs(z - focus) * strength
    steps = np.arange(0, int(np.ceil(r.max())) + 1)
    out = np.zeros_like(pic)
    for s in steps:                                                            # the slope: mix the two nearest blurs
        m = np.maximum(1 - np.abs(r - s), 0).astype(np.float32)
        if m.any():
            ys = np.nonzero(m.any(1))[0]
            a, b = max(0, ys[0] - 30), min(len(m), ys[-1] + 31)
            out[a:b] += blur(pic[a:b], float(s)) * m[a:b, :, None]
    for pic, cover, z in layers[1:]:
        r = abs(z - focus) * strength
        c = blur(cover, r)[..., None]
        out = out * (1 - c) + blur(pic * cover[..., None], r)
    return cv2.GaussianBlur(out, (0, 0), lens) if lens else out


def near_edges(layers, r):
    """Marks places within r pixels of a jump in depth (where focus stacks go wrong most easily)."""
    m = np.zeros(layers[0][0].shape[:2], np.uint8)
    for _, cover, _ in layers[1:]:
        c = (cover > 0.5).astype(np.uint8)
        m |= cv2.dilate(c, np.ones((3, 3), np.uint8)) - cv2.erode(c, np.ones((3, 3), np.uint8))
    return cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0


class Night:
    """A night sky turning round a pole above a dark landscape with lamps, a car and a plane."""

    def __init__(self, w, h, frames, shutter=30.0, interval=32.0, focal=85.0, stars=420, seed=3, pole=(0.35, -0.15), drift=0.15):
        self.w, self.h, self.n, self.shutter, self.interval, self.focal = w, h, frames, shutter, interval, focal
        self.f = focal / 35.9 * max(w, h)
        self.drift = drift
        rng = np.random.default_rng(seed)
        p = np.array([(pole[0] - .5) * w / self.f, (pole[1] - .5) * h / self.f, 1.0])
        self.axis = p / np.linalg.norm(p)
        xy = np.stack([rng.uniform(-.3, 1.3, stars * 2) * w, rng.uniform(-.5, 1.1, stars * 2) * h], 1)
        d = np.concatenate([(xy - [w / 2, h / 2]) / self.f, np.ones((len(xy), 1))], 1)
        self.dirs = d / np.linalg.norm(d, axis=1, keepdims=True)
        self.flux = np.minimum(0.15 * rng.pareto(1.3, len(xy)) + 0.05, 8.0)
        self.tint = np.exp(rng.normal(size=(len(xy), 3)) * [.25, .05, .25])
        x = np.arange(w)
        edge = 0.72 * h + 0.06 * h * np.sin(x / w * 9) + 0.02 * h * np.sin(x / w * 71) + 12 * np.abs(((x // 7) * 7919 % 13) / 13 - .5)
        self.ground = np.clip(np.arange(h)[:, None] - edge[None] + 0.5, 0, 1).astype(np.float32)[..., None]
        self.sky = (np.array([.020, .018, .022], np.float32) * (0.5 + 0.9 * np.linspace(0, 1, h)[:, None, None])).astype(np.float32)
        self.land = scene(w, h, seed) * 0.02
        for _ in range(14):                                                    # lit windows
            a, b = int(rng.integers(10, w - 10)), int(rng.uniform(.84, .97) * h)
            self.land[b:b + 4, a:a + 3] = np.array([.6, .4, .2]) * rng.uniform(.3, 1.4)
        self.hot = np.stack([rng.integers(4, h - 4, 160), rng.integers(4, w - 4, 160)], 1)
        self.hot_v = rng.uniform(.03, .6, 160)

    def at(self, seconds):
        """Star positions in pixels (Rodrigues' rotation)."""
        a = seconds * 7.292e-5
        k, v = self.axis, self.dirs
        r = v * np.cos(a) + np.cross(k, v) * np.sin(a) + k * (v @ k)[:, None] * (1 - np.cos(a))
        return r[:, :2] / r[:, 2:] * self.f + [self.w / 2, self.h / 2]

    def lights(self, start, length=None, steps=None):
        """The light of the stars collected from `start` on."""
        length = self.shutter if length is None else length
        out = np.zeros((self.h + 12, self.w + 12, 3), np.float32)
        speed = np.abs(self.at(start + length) - self.at(start)).max()
        steps = steps or max(3, int(speed * 1.5))
        o = np.arange(-4, 5)
        for t in (np.arange(steps) + 0.5) / steps * length + start:
            p = self.at(t) + 6
            ok = (p > 5).all(1) & (p[:, 0] < self.w + 6) & (p[:, 1] < self.h + 6)
            q = np.floor(p[ok]).astype(int)
            f = p[ok] - q
            gx, gy = [np.exp(-0.5 * ((o[None] - f[:, i:i + 1]) / 0.85) ** 2) for i in (0, 1)]
            patch = gy[:, :, None] * gx[:, None, :] / (2 * np.pi * 0.85 ** 2)
            v = patch[..., None] * (self.flux[ok][:, None] * self.tint[ok])[:, None, None] / steps
            yy, xx = q[:, 1, None, None] + o[None, :, None], q[:, 0, None, None] + o[None, None, :]
            keep = (yy >= 0) & (xx >= 0) & (yy < out.shape[0]) & (xx < out.shape[1])
            yy, xx, keep = np.broadcast_arrays(yy, xx, keep)
            np.add.at(out, (yy[keep], xx[keep]), v[keep])
        return out[6:-6, 6:-6]

    def frame(self, i, extras=True):
        """Photo i without noise."""
        g = self.ground
        sky = self.sky * (1 + self.drift * i / max(self.n - 1, 1)) + self.lights(i * self.interval)
        land = self.land.copy()
        if extras:
            if 4 <= i <= 8:                                                    # a car drives past
                y = int(.93 * self.h)
                a = int((i - 4) * .17 * self.w)
                cv2.line(land, (a, y), (a + int(.15 * self.w), y - 6), (.9, .75, .5), 2, cv2.LINE_AA)
            if 9 <= i <= 12:                                                   # a plane crosses the sky
                a = np.array([.1 + .2 * (i - 9), .15 + .08 * (i - 9)]) * [self.w, self.h]
                b = a + np.array([.19, .076]) * [self.w, self.h]
                line = np.zeros_like(sky)
                cv2.line(line, tuple(int(v) for v in a), tuple(int(v) for v in b), (.12, .10, .10), 1, cv2.LINE_AA)
                sky = sky + line
        return sky * (1 - g) + land * g

    def truth(self, fine=6):
        """The perfect result: trails without gaps or noise, on the average sky."""
        end = (self.n - 1) * self.interval
        high = np.zeros((self.h, self.w, 3), np.float32)
        for t in np.linspace(0, end, (self.n - 1) * fine + 1):
            high = np.maximum(high, self.lights(t))
        g = self.ground
        return (self.sky * (1 + self.drift / 2) + high) * (1 - g) + self.land * g

    def raw(self, i, full=3000.0, extras=True):
        a = sensor(self.frame(i, extras), 1.0, full, 3.0, np.random.default_rng(900 + i)).astype(int)
        add = (self.hot_v * (WHITE - BLACK)).astype(int)
        a[self.hot[:, 0], self.hot[:, 1]] = np.minimum(a[self.hot[:, 0], self.hot[:, 1]] + add, WHITE + 300)
        return a.astype(np.uint16)


def painted(w, h, n=8, seed=8, dark=0.03):
    """Light painting: a dark place, photo 0 as it is, then in every photo another part lit with a torch; photos 2 and 5
    also show a lamp waved through the air. Returns the noise-free photos; the right answer is their maximum."""
    rng = np.random.default_rng(seed)
    base = scene(w, h, seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    out = []
    for i in range(n):
        light = np.zeros((h, w, 3), np.float32) + dark
        if i:
            x, y = (0.1 + 0.8 * (i - 1) / max(n - 2, 1)) * w, (0.35 + 0.3 * (i % 2)) * h
            tint = np.array([(1.1, .95, .75), (.8, 1, 1.25), (1.2, .7, .5)][i % 3], np.float32)
            light = light + 1.1 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * (0.10 * w) ** 2))[..., None] * tint
        v = base * light
        if i in (2, 5):
            t = np.linspace(0, 1, 200)
            p = np.stack([(0.15 + 0.7 * t) * w, (0.5 + 0.25 * np.sin(9 * t + i) * (1 - 0.5 * t)) * h], 1)
            line = np.zeros((h, w), np.uint8)
            cv2.polylines(line, [np.int32(p * 16)], False, 255, 3, cv2.LINE_AA, 4)
            line = line.astype(np.float32)[..., None] / 255
            v = v * (1 - line) + line * np.array([(.9, .5, .15), (.2, .6, 1.0)][i == 5], np.float32)
        out.append(np.minimum(v, 1.0).astype(np.float32))
    return out
