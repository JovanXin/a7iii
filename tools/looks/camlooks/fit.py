"""Turns a cube into the numbers of a look, and measures how close the camera will come to it."""
from dataclasses import dataclass, field

import numpy as np

from . import model as m
from .colour import colour_error, gamut_matrix, slog3, srgb_to_linear, trilinear
from .table import Look

# S-Log3 in the camera (Picture Profile 8, live side): light 4.65 is black, 711 is a reflectance of 1, the sensor is full at 4096.
BLACK, ONE, FULL = 4.65, 711.0, 4096.0
GREY_SLOG3, GREY_STANDARD = BLACK + 0.18 * ONE, 635.0


class Rec709:
    """A cube for finished pictures. It goes on top of the camera's Standard picture (Picture Profile off)."""
    kind, sides, base_colour, base_table = "rec709", ("photo", "live"), m.STANDARD, m.STANDARD_TABLE
    importance = 4, 1                          # photos and movies share one 3D table; the photo side is the one that was measured
    matrix = m.CAMERA

    def __init__(self, cube):
        self.cube = cube

    def target(self, picture):
        return np.clip(self.cube.sample(np.clip(picture, 0, 1)), 0, 1)

    def tone(self, light, side):
        """Brightness of a grey after the cube, for the light that reaches the curve."""
        v = m.standard_tone(light if side == "photo" else 2 * light)          # photos arrive twice as bright as the live side
        return _grey_response(lambda x: self.target(x), v)

    def light(self, tone_mapped, side):
        return m.standard_light(tone_mapped) / (1 if side == "photo" else 2)

    def from_pictures(self, rgb):
        """(what reaches the curve on a photo, what the cube makes of the picture)"""
        rgb = np.asarray(rgb, float)
        v = m.standard_undo(rgb)
        grey = (rgb @ m.weights(m.JPEG))[..., None]
        for keep in (0.95, 0.9, 0.8, 0.6, 0.3, 0.0):                          # a few colours no light gives: the nearest that exists
            lost = ~(np.isfinite(v).all(-1) & (v >= -1e-6).all(-1) & (v <= 1 + 1e-6).all(-1))
            if not lost.any():
                break
            v[lost] = m.standard_undo(np.clip(grey + keep * (rgb - grey), 0, 1)[lost])
        return np.clip(np.nan_to_num(v), 0, 1), self.target(rgb)

    def samples(self, rng, count):
        """Colours spread evenly over everything a picture can show; colours near grey count more, as they do in real pictures."""
        g = np.linspace(0, 1, 21)
        rgb = rng.random((count, 3)) if count else np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3)
        rgb = np.r_[rgb, np.repeat(np.linspace(0, 1, 129)[:, None], 3, 1)]
        v = m.standard_undo(rgb)
        ok = np.isfinite(v).all(-1) & (np.abs(v - 0.5) <= 0.5 + 1e-6).all(-1)
        rgb, v = rgb[ok], np.clip(v[ok], 0, 1)
        c = np.hypot(*np.moveaxis(m.to_ycc(rgb), -1, 0)[1:])
        return v, self.target(rgb), 0.1 + 2 * np.exp(-(c / 0.13) ** 2) * (1 + 3 * (c < 0.004)), rgb


class SLog3:
    """A cube for S-Log3 footage. The look replaces the S-Log3 curve of Picture Profile 8, so the camera shows the graded picture."""
    kind, sides, base_colour, base_table = "slog3", ("profile", "live"), m.NEUTRAL, np.zeros((5, 9, 9, 3))
    importance = 1, 1
    matrix = gamut_matrix("S-Gamut3.Cine", "Rec.709") @ m.CAMERA_SGAMUT3_CINE

    def __init__(self, cube, gamut="S-Gamut3.Cine"):
        self.cube, self.to_gamut = cube, gamut_matrix("Rec.709", gamut)

    def target(self, scene):
        """scene: linear light in Rec.709 colours, 0.18 = middle grey."""
        code = slog3(np.minimum(np.asarray(scene, float) @ self.to_gamut.T, (FULL - BLACK) / ONE))
        return np.clip(self.cube.sample(np.clip(code, 0, 1)), 0, 1)

    def tone(self, light, side):
        if side == "photo":                                                   # only used with Picture Profile off: same grey there
            light = light * GREY_SLOG3 / GREY_STANDARD
        return _grey_response(self.target, (np.minimum(light, FULL) - BLACK) / ONE)

    def light(self, scene, side):
        return np.clip(scene * ONE + BLACK, 0, 8191)

    def from_pictures(self, rgb):
        scene = srgb_to_linear(rgb)
        return scene, self.target(scene)

    def samples(self, rng, count):
        """Rec.709 colours at 20 brightnesses from deep shadow to where the sensor is full."""
        g = np.linspace(0, 1, 15)
        if count:
            hue = rng.random((count, 3))
            hue /= hue.max(-1, keepdims=True)
            scene = hue * 2.0 ** rng.uniform(-7, 2.5, (count, 1))
        else:
            hue = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3)
            hue = hue[hue.max(-1) == 1]
            scene = (hue[None] * 2.0 ** np.arange(-7, 2.51, 0.5)[:, None, None]).reshape(-1, 3)
        sat = 1 - scene.min(-1) / scene.max(-1)
        grey = 2.0 ** np.linspace(-9, 2.5, 140)[:, None] * np.ones(3)
        scene = np.r_[scene, grey]
        return scene, self.target(scene), np.r_[0.08 + 2 * np.exp(-(sat / 0.55) ** 2), np.full(len(grey), 6.0)], scene


def _grey_response(target, values):
    out = target(np.repeat(np.asarray(values, float)[..., None], 3, -1))
    return (out @ m.weights(m.JPEG) + out @ m.weights(m.MOVIE)) / 2


# ------------------------------------------------------------------ the fit

def _corner_weights(p):
    """For each position in the 3D table: the eight points around it and how much each counts."""
    top = np.array([5, 9, 9]) - 1
    low = np.minimum(np.floor(np.clip(p, 0, top)).astype(int), top - 1)
    f = np.clip(p, 0, top) - low
    index, share = [], []
    for corner in np.ndindex(2, 2, 2):
        index.append((low + corner) @ (81, 9, 1))
        share.append(np.where(corner, f, 1 - f).prod(-1))
    return np.stack(index, 1), np.stack(share, 1)


def _smoothness():
    at, rows = np.arange(405).reshape(5, 9, 9), []
    for axis in range(3):
        line = np.moveaxis(at, axis, 0)
        for a, b, c in zip(line[:-2], line[1:-1], line[2:]):
            r = np.zeros((a.size, 405))
            n = np.arange(a.size)
            r[n, a.ravel()], r[n, b.ravel()], r[n, c.ravel()] = 1, -2, 1
            rows.append(r)
    rows = np.concatenate(rows)
    return rows.T @ rows


_SMOOTH = _smoothness()


def _solve_table(p, wanted, w, base):
    """The 405 corrections that bring positions p closest to where the cube wants them, as smooth as possible in between."""
    index, share = _corner_weights(p)
    a = np.zeros((len(p), 405))
    np.put_along_axis(a, index, share, 1)
    rest = wanted - trilinear(base, p)
    h = a.T @ (a * w[:, None]) / w.sum() + (0.02 * _SMOOTH + 1e-4 * np.eye(405)) / 405
    d = np.linalg.solve(h, a.T @ (rest * w[:, None]) / w.sum()).reshape(5, 9, 9, 3)
    return np.clip(np.round(base + d), -63, 63)


def _numbers(v, target, w):
    """The eight colour numbers that come closest without the 3D table; a tint of the greys is left to the table."""
    t, f = m.to_ycc(target), m.parts(v)
    grey = np.abs(f).sum(-1) < 1e-6
    order = np.argsort(v[grey, 1])
    y = v @ m.weights(m.JPEG)
    want = np.stack([t[:, k] - np.interp(y, v[grey, 1][order], t[grey, k][order]) for k in (1, 2)], 1)
    k = np.sqrt(w / (np.hypot(*want.T) + 0.03))[:, None]
    blue, red = np.linalg.lstsq(f * k, want * k, rcond=None)[0].T
    return m.whole(np.r_[np.array([blue[0], red[2], blue[1], red[3]]) * 512, np.array([red[0], blue[2], red[1], blue[3]]) * 128])


@dataclass
class Result:
    kind: str
    scene: object
    parts: dict                                # what goes into the look
    error: dict = field(default_factory=dict)  # per side: colour error of every test colour
    groups: list = field(default_factory=list)

    def look(self, name, ident):
        return Look(ident=f"own-{ident}"[:31], name=name, short="".join(c for c in name if c.isalnum())[:11], word=0x0A00, mask=0x0F,
                    flags=0, blend=(32, 32, 1, 0), photo_spacing=m.PHOTO_SPACING, live_spacing=m.LIVE_SPACING, tail=b"\0\0", **self.parts)

    def camera(self, values, side):
        """The camera's picture for sample values of the scene."""
        look = self.look("x", "x")
        curve = "photo" if side == "photo" else "live"
        v = m.curve(self.scene.light(values, side), getattr(look, f"{curve}_curve"), getattr(look, f"{curve}_spacing"))
        jpeg = side != "live"
        return m.finish(v, look.photo_colour if jpeg else look.live_colour, look.delta, m.JPEG if jpeg else m.MOVIE)


def fit(cube, kind, gamut="S-Gamut3.Cine", seed=1):
    scene = Rec709(cube) if kind == "rec709" else SLog3(cube, gamut)
    values, target, w, _ = scene.samples(None, 0)
    photo_curve = m.curve_points(lambda x: scene.tone(x, "photo"), m.PHOTO_SPACING)
    live_curve = m.curve_points(lambda x: scene.tone(x, "live"), m.LIVE_SPACING)
    tone_mapped = [m.curve(scene.light(values, side), *((photo_curve, m.PHOTO_SPACING) if side == "photo" else (live_curve, m.LIVE_SPACING)))
                   for side in scene.sides]
    matrix = np.round(scene.matrix * 1024).astype(int)
    own, best = _numbers(tone_mapped[0], target, w), None
    for share in (0, 0.1, 0.25, 0.5, 1):                        # colour numbers near the usual ones leave the table less to do
        colour = m.whole(own + share * (scene.base_colour - own))
        numbers, at, wanted = (colour, m.recode(colour)), [], []
        for v, c, coding in zip(tone_mapped, numbers, (m.JPEG, m.MOVIE)):
            at.append(m.positions(m.differences(v, c, coding)))
            wanted.append((m.positions(m.to_ycc(target, coding)) - at[-1]) / m.STEPS)
        both = np.concatenate([w * i for i in scene.importance])
        delta = _solve_table(np.concatenate(at), np.concatenate(wanted), both, scene.base_table)
        e = [colour_error(m.finish(v, c, delta, coding), target) for v, c, coding in zip(tone_mapped, numbers, (m.JPEG, m.MOVIE))]
        score = sum(i * ((x * w).sum() / w.sum() + 0.15 * np.percentile(x, 95)) for i, x in zip(scene.importance, e))
        if best is None or score < best[0]:
            best = score, dict(photo_matrix=matrix, live_matrix=matrix, photo_colour=numbers[0], live_colour=numbers[1],
                               delta=delta.astype(int), photo_curve=photo_curve, live_curve=live_curve)
    result = Result(kind, scene, best[1])
    _measure(result, np.random.default_rng(seed))
    return result


# ------------------------------------------------------------------ how close is it

def _measure(result, rng):
    """Colours the fit has not seen, spread evenly: error for photos and for movies, and which kinds of colour are worst."""
    values, target, _, shown = result.scene.samples(rng, 6000)
    for side in result.scene.sides:
        result.error[side] = colour_error(result.camera(values, side), target)
    worst = np.maximum(*result.error.values())
    top, low = shown.max(-1), shown.min(-1)
    sat, bright = 1 - low / np.maximum(top, 1e-9), (top if result.kind == "rec709" else m.standard_tone(top * 3528))
    hue = _hue(shown)
    colourful = (sat > 0.55) & (bright > 0.25)
    sectors = (("reds", 345, 15), ("oranges and yellows", 15, 75), ("greens", 75, 165), ("cyans", 165, 195), ("blues", 195, 270),
               ("purples and pinks", 270, 345))
    groups = [("greys", sat < 0.08), ("skin tones", (sat > 0.2) & (sat < 0.6) & (hue > 8) & (hue < 40) & (bright > 0.35) & (bright < 0.95)),
              ("very dark colours", bright < 0.2)]
    if result.kind == "slog3":
        groups.append(("very bright coloured lamps", (sat > 0.8) & (top > 0.18 * 8)))
    groups += [(f"strong {name}", colourful & ((hue >= a) & (hue < b) if a < b else (hue >= a) | (hue < b))) for name, a, b in sectors]
    result.groups = [(name, float(worst[s].mean()), float(np.percentile(worst[s], 95))) for name, s in groups if s.sum() >= 15]


def _hue(rgb):
    top, low = rgb.max(-1), rgb.min(-1)
    d = np.maximum(top - low, 1e-12)
    r, g, b = np.moveaxis(rgb, -1, 0)
    h = np.where(top == r, (g - b) / d, np.where(top == g, 2 + (b - r) / d, 4 + (r - g) / d))
    return (h * 60) % 360


def verdict(result):
    """(0 very close | 1 close | 2 visible differences | 3 not this look any more, words)"""
    e = np.maximum(*result.error.values())
    mean, p95 = e.mean(), np.percentile(e, 95)
    for level, (a, b, words) in enumerate(((1.0, 3.0, "very close: side by side you will hardly see a difference"),
                                           (2.0, 6.0, "close: small differences in some colours"),
                                           (4.0, 12.0, "only roughly the same: some colours are clearly different"))):
        if mean <= a and p95 <= b:
            return level, words
    return 3, "NOT the same look: the camera's small colour table cannot hold what this cube does"
