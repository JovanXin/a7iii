"""Colour maths: S-Log3, gamuts, CIELAB, CIEDE2000, table interpolation.

Taken from the LUT converter in the prism research repository (apps/lut-converter: lut_core/color.py and interp.py),
Copyright (c) 2026 ivica00, MIT License (see ../LICENSE-lut-converter.txt). Shortened to what this tool needs.
"""
import numpy as np

D65 = (0.3127, 0.3290)
PRIMARIES = {
    "Rec.709": ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060)),
    "S-Gamut3.Cine": ((0.766, 0.275), (0.225, 0.800), (0.089, -0.087)),
    "S-Gamut3": ((0.730, 0.280), (0.140, 0.855), (0.100, -0.050)),
}


def rgb_to_xyz(name):
    p = np.array([[x / y, 1.0, (1 - x - y) / y] for x, y in PRIMARIES[name]]).T
    w = np.array([D65[0] / D65[1], 1.0, (1 - D65[0] - D65[1]) / D65[1]])
    return p * np.linalg.solve(p, w)[None, :]


def gamut_matrix(source, target):
    """3x3 for linear RGB column vectors, white stays white."""
    return np.linalg.inv(rgb_to_xyz(target)) @ rgb_to_xyz(source)


def slog3(x):
    """Scene reflectance (0.18 = middle grey) to S-Log3 signal 0..1."""
    x = np.asarray(x, float)
    hi = (420.0 + np.log10(np.maximum(x + 0.01, 1e-12) / 0.19) * 261.5) / 1023.0
    lo = (x * (171.2102946929 - 95.0) / 0.01125 + 95.0) / 1023.0
    return np.where(x >= 0.01125, hi, lo)


def slog3_inverse(v):
    v = np.asarray(v, float)
    hi = np.power(10.0, (v * 1023.0 - 420.0) / 261.5) * 0.19 - 0.01
    lo = (v * 1023.0 - 95.0) * 0.01125 / (171.2102946929 - 95.0)
    return np.where(v >= 171.2102946929 / 1023.0, hi, lo)


def srgb_to_linear(v):
    v = np.clip(np.asarray(v, float), 0, 1)
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def lab(rgb):
    """Display RGB 0..1 (sRGB) to CIELAB, D65."""
    xyz = srgb_to_linear(rgb) @ rgb_to_xyz("Rec.709").T
    t = xyz / np.array([D65[0] / D65[1], 1.0, (1 - D65[0] - D65[1]) / D65[1]])
    d = 6.0 / 29.0
    f = np.where(t > d ** 3, np.cbrt(t), t / (3 * d * d) + 4.0 / 29.0)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def colour_error(rgb1, rgb2):
    """CIEDE2000 between two display colours: 1 is about the smallest visible step, side by side."""
    l1, a1, b1 = np.moveaxis(lab(rgb1), -1, 0)
    l2, a2, b2 = np.moveaxis(lab(rgb2), -1, 0)
    c = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = 0.5 * (1 - np.sqrt(c**7 / (c**7 + 25**7)))
    a1, a2 = (1 + g) * a1, (1 + g) * a2
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    h1, h2 = np.degrees(np.arctan2(b1, a1)) % 360, np.degrees(np.arctan2(b2, a2)) % 360
    dh = h2 - h1
    neutral = (c1 * c2) == 0
    short = np.abs(dh) <= 180
    dh = np.where(neutral, 0, np.where(short, dh, (dh + 180) % 360 - 180))
    dl, dc = l2 - l1, c2 - c1
    d_h = 2 * np.sqrt(c1 * c2) * np.sin(np.radians(dh / 2))
    l, c = (l1 + l2) / 2, (c1 + c2) / 2
    h = h1 + h2
    h = np.where(neutral, h, np.where(short, h / 2, (h / 2 + 180) % 360))
    t = (1 - 0.17 * np.cos(np.radians(h - 30)) + 0.24 * np.cos(np.radians(2 * h))
         + 0.32 * np.cos(np.radians(3 * h + 6)) - 0.20 * np.cos(np.radians(4 * h - 63)))
    ls = 1 + 0.015 * (l - 50)**2 / np.sqrt(20 + (l - 50)**2)
    cs, hs = 1 + 0.045 * c, 1 + 0.015 * c * t
    rt = -2 * np.sqrt(c**7 / (c**7 + 25**7)) * np.sin(np.radians(60 * np.exp(-((h - 275) / 25)**2)))
    x, y, z = dl / ls, dc / cs, d_h / hs
    return np.sqrt(np.maximum(0, x*x + y*y + z*z + rt*y*z))


def trilinear(table, at):
    """table[a, b, c, k]; at[..., 3]: fractional positions along the three axes."""
    dims = np.array(table.shape[:3])
    at = np.clip(np.asarray(at, dtype=np.float64), 0, dims - 1)
    i0 = np.minimum(np.floor(at).astype(np.int64), dims - 2)
    f = at - i0
    out = 0.0
    for dx in (0, 1):
        wx = f[..., 0] if dx else 1 - f[..., 0]
        for dy in (0, 1):
            wy = f[..., 1] if dy else 1 - f[..., 1]
            for dz in (0, 1):
                wz = f[..., 2] if dz else 1 - f[..., 2]
                out = out + (wx * wy * wz)[..., None] * table[i0[..., 0] + dx, i0[..., 1] + dy, i0[..., 2] + dz]
    return out
