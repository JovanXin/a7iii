"""What the camera does with a look, as arithmetic.

The steps for one pixel, after white balance ("light" is linear, 0..8191, middle grey about 635 in a photo):
  1. a 3 x 3 matrix, in linear light
  2. the look's tone curve, the same for red, green and blue
  3. brightness Y and two colour differences. Eight numbers per look set them, separately for positive and negative R-G and B-G:
       blue difference = gain x (B-G) + cross x (R-G)        red difference = gain x (R-G) + cross x (B-G)
     Order in the file: cross R-G+, cross B-G+, cross R-G-, cross B-G- (1/512 each), gain R-G+, gain B-G+, gain R-G-, gain B-G-
     (1/128 each).
  4. the 3D table: 5 steps of brightness x 9 x 9 steps of colour difference, holding small corrections. Colour is stretched near
     grey before it is looked up, so the steps lie close together there. One count is 1/256 of the brightness range, or 3/4 of
     1/128 of the stretched colour range. Between the points: straight lines.
Photos (JPEG) and the live side (screen, movies) use the same steps with their own curve and eight numbers, and different colour
coding: BT.601 for JPEG, BT.709 for movies.

Checked against 25 raw + JPEG pairs of an A7 III: the average difference is 0.9 (CIEDE2000), 0.7 for strong colours.
"""
import numpy as np

from .colour import trilinear
from .table import FULL, knots

FULL_SCALE = 65472                             # 1023 x 64: the curve is read with 10 bits
STRETCH = 5.7                                  # how much closer the colour steps lie at grey
STEPS = np.array([4 / 256, 4 * 0.75 / 128, 4 * 0.75 / 128])   # one table count, in table positions (0..4, 0..8, 0..8)
JPEG, MOVIE = (0.299, 0.114), (0.2126, 0.0722)  # weight of red and blue in Y
PHOTO_SPACING, LIVE_SPACING = (2, 2, 3, 4, 4, 4, 4, 3, 3), (2, 2, 3, 4, 4, 4, 3, 3, 4)   # as in the looks that come with the mod

# The camera's own Standard picture in daylight. The matrices are those published in the prism repository (MIT, see
# ../LICENSE-lut-converter.txt); the rest are formulas that fit the camera's JPEGs.
CAMERA = np.array([[1141, -205, 88], [-52, 1229, -154], [70, -225, 1179]]) / 1024          # Creative Style Standard
CAMERA_SGAMUT3_CINE = np.array([[1181, -188, 31], [51, 1024, -51], [118, -356, 1263]]) / 1024   # Picture Profile 8
STANDARD = np.array([-68, -81, -106, -35, 92, 118, 141, 97])
NEUTRAL = np.array([-86, -42, -86, -42, 64, 64, 64, 64])                                  # exact colour, nothing added
_TONE = (0.4921, -1.2954, 19.6352, -73.7469, 145.1756, -157.8191, 87.7482, -19.1887)


def standard_tone(light):
    """Brightness 0..1 of a grey in a photo."""
    t = np.log1p(np.clip(light, 0, 4096) / 128) / np.log1p(32)
    return np.clip(sum(c * t ** (k + 1) for k, c in enumerate(_TONE)), 0, 1)


_X = np.r_[0:8192]
_Y = np.maximum.accumulate(standard_tone(_X)) + _X * 1e-12


def standard_light(tone):
    """The photo light that gives this brightness."""
    return np.interp(tone, _Y, _X)


def stretch(c):
    """Colour difference -0.5..0.5 to table position 0..8."""
    return 4 + 4 * np.sign(c) * np.log1p(STRETCH * np.clip(np.abs(c) * 2, 0, 1)) / np.log1p(STRETCH)


def unstretch(p):
    return np.sign(p - 4) * np.expm1(np.clip(np.abs(p - 4) / 4, 0, 1) * np.log1p(STRETCH)) / STRETCH / 2


def _standard_table():
    """In photos the camera darkens strong colours a little. A look switches that off, so it has to be part of the look."""
    c = unstretch(np.arange(9.0))
    blue, red = np.meshgrid(c, c, indexing="ij")
    p, up = 1.6, lambda x: np.maximum(x, 0)
    darker = 0.294 * up(-red) ** p + 0.234 * up(red) ** p + 0.392 * up(blue) ** p
    d = np.zeros((5, 9, 9, 3))
    d[1:, ..., 0] = -256 * darker
    d[4, ..., 0] -= 256 * 0.234 * (up(red) + up(blue))
    return np.maximum(np.round(d), -64)


STANDARD_TABLE = _standard_table()


def weights(coding):
    return np.array([coding[0], 1 - coding[0] - coding[1], coding[1]])


def recode(colour):
    """The eight numbers for movies that give the same colours as these eight in a JPEG."""
    to709 = _coding(MOVIE) @ np.linalg.inv(_coding(JPEG))
    n = to709[1:, 1:]                                                    # colour differences only depend on each other
    cross, gain = np.asarray(colour, float)[:4] / 512, np.asarray(colour, float)[4:] / 128
    out = np.empty(8)
    for s in (0, 2):                                                     # positive, negative
        out[s] = (n[0, 0] * cross[s] + n[0, 1] * gain[s]) * 512          # R-G in the blue difference
        out[4 + s] = (n[1, 0] * cross[s] + n[1, 1] * gain[s]) * 128      # R-G in the red difference
        out[5 + s] = (n[0, 0] * gain[s + 1] + n[0, 1] * cross[s + 1]) * 128
        out[1 + s] = (n[1, 0] * gain[s + 1] + n[1, 1] * cross[s + 1]) * 512
    return whole(out)


def whole(colour):
    """The eight numbers as the camera can hold them."""
    return np.round(np.r_[np.clip(colour[:4], -256, 255), np.clip(colour[4:], 0, 255)]).astype(int)


def _coding(coding):
    kr, kb = coding
    y = weights(coding)
    return np.stack([y, (np.array([0, 0, 1]) - y) / 2 / (1 - kb), (np.array([1, 0, 0]) - y) / 2 / (1 - kr)])


def to_ycc(rgb, coding=JPEG):
    return rgb @ _coding(coding).T


def to_rgb(ycc, coding=JPEG):
    return ycc @ np.linalg.inv(_coding(coding)).T


def parts(v):
    """R-G and B-G, split into their positive and negative halves."""
    rg, bg = v[..., 0] - v[..., 1], v[..., 2] - v[..., 1]
    return np.stack([np.maximum(rg, 0), np.minimum(rg, 0), np.maximum(bg, 0), np.minimum(bg, 0)], -1)


def differences(v, colour, coding=JPEG):
    """Step 3."""
    c, f = np.asarray(colour, float), parts(v)
    blue = f @ np.array([c[0] / 512, c[2] / 512, c[5] / 128, c[7] / 128])
    red = f @ np.array([c[4] / 128, c[6] / 128, c[1] / 512, c[3] / 512])
    return np.stack([v @ weights(coding), blue, red], -1)


def undo_differences(ycc, colour, coding=JPEG):
    """Step 3 backwards; not-a-number where no light gives this colour."""
    c, (y, cb, cr), w = np.asarray(colour, float), np.moveaxis(ycc, -1, 0), weights(coding)
    out = np.full(ycc.shape, np.nan)
    for r in (0, 2):
        for b in (0, 2):
            xr, gr, xb, gb = c[r] / 512, c[4 + r] / 128, c[1 + b] / 512, c[5 + b] / 128
            det = gr * gb - xb * xr
            rg, bg = (cr * gb - xb * cb) / det, (gr * cb - xr * cr) / det
            ok = (rg * (1 - r) >= -1e-9) & (bg * (1 - b) >= -1e-9)
            g = y - w[0] * rg - w[2] * bg
            out = np.where(ok[..., None], np.stack([g + rg, g, g + bg], -1), out)
    return out


def positions(ycc):
    return np.stack([np.clip(ycc[..., 0], 0, 1) * 4, stretch(ycc[..., 1]), stretch(ycc[..., 2])], -1)


def from_positions(p):
    return np.stack([np.clip(p[..., 0], 0, 4) / 4, unstretch(np.clip(p[..., 1], 0, 8)), unstretch(np.clip(p[..., 2], 0, 8))], -1)


def curve(light, points, spacing):
    return np.minimum(np.interp(light, np.r_[0.0, knots(spacing)], np.r_[0.0, points]) / FULL_SCALE, 1)


def finish(v, colour, delta, coding=JPEG):
    """Steps 3 and 4: tone-mapped R, G, B to the picture, 0..1."""
    p = positions(differences(v, colour, coding))
    p = p + trilinear(np.asarray(delta, float), p) * STEPS
    return np.clip(to_rgb(from_positions(p), coding), 0, 1)


def standard_picture(v):
    return finish(v, STANDARD, STANDARD_TABLE)


def standard_undo(rgb):
    """The tone-mapped R, G, B behind a pixel of a Standard photo; not-a-number where there is none."""
    ycc = to_ycc(np.asarray(rgb, float))
    before = ycc.copy()
    for _ in range(12):
        before[..., 0] = ycc[..., 0] - trilinear(STANDARD_TABLE, positions(before))[..., 0] / 256
    return undo_differences(before, STANDARD)


def look_picture(light, look, side):
    """What the camera makes of light (before its matrix) with this look. side: "photo", "live", or "profile" for a photo taken with
    a Picture Profile, which goes through the live curve."""
    s, c = ("photo" if side != "live" else "live"), ("photo" if side == "photo" else "live")
    v = np.clip(np.asarray(light, float) @ (np.asarray(getattr(look, f"{s}_matrix"), float).T / 1024), 0, 8191)
    v = curve(v, getattr(look, f"{c}_curve"), getattr(look, f"{c}_spacing"))
    return finish(v, getattr(look, f"{s}_colour"), look.delta, JPEG if s == "photo" else MOVIE)


def curve_points(tone, spacing):
    """The 96 numbers of a curve from a function brightness(light)."""
    y = np.maximum.accumulate(np.clip(tone(knots(spacing)), 0, 1))
    return np.minimum(np.round(y * FULL_SCALE), FULL).astype(int)
