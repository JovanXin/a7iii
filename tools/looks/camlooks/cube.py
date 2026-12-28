"""Reads a .cube file, checks it, and finds out what it expects: a finished Rec.709 picture or S-Log3 footage."""
import re
from pathlib import Path

import numpy as np

from .colour import trilinear
from .talk import Stop

MAX_BYTES = 64 * 1024 * 1024
_S = r"\s*"                                      # the names are read with one space for every _ - and .
_S3 = rf"s{_S}log{_S}3|sg3c|s{_S}gamut{_S}3"
# What a file name can say about the pictures a cube is made for. None of these comes out of this camera as it is.
OTHERS = tuple((what, re.compile(pattern)) for what, pattern in (
    ("scanned film (Cineon log), like all \"Film Looks\" in Resolve", r"cineon|2383|3513"),
    ("HDR pictures", r"\bnits\b|2084|\bpq\b|\bhlg\b|\bhdr\b"),
    ("linear light", r"\blinear"),
    ("Sony S-Log2", rf"s{_S}log{_S}2"),
    ("ARRI LogC", rf"log{_S}c[34]?(?![a-z])|\blogc"),
    ("RED cameras", r"log3g10|\brwg|redlog"),
    ("Blackmagic cameras", rf"bmd{_S}film|blackmagic.*film"),
    ("Panasonic V-Log", rf"(?<![a-z0-9])v{_S}log"),
    ("Canon Log", rf"canon{_S}log|(?<![a-z0-9])c{_S}log"),
    ("Nikon N-Log", rf"(?<![a-z0-9])n{_S}log"),
    ("Fujifilm F-Log", rf"(?<![a-z0-9])f{_S}log"),
    ("DJI D-Log", rf"(?<![a-z0-9])d{_S}log"),
    ("Olympus, Samsung or Apple log", rf"(?<![a-z0-9])(om|samsung|apple){_S}log"),
    ("DaVinci Intermediate", rf"davinci{_S}(intermediate|wide)|\bdwg\b"),
    ("ACES", r"\baces"),
    ("cinema projectors (DCI)", r"\bdci\b|\bxyz\b"),
))


class Cube:
    """One loaded .cube. sample(rgb) takes and returns 0..1 colours, like Resolve does with the file."""

    def __init__(self, name, title, shaper, shaper_range, table, low, high):
        self.name, self.title, self.shaper, self.shaper_range = name, title, shaper, shaper_range
        self.table, self.low, self.high = table, low, high

    @property
    def size(self):
        return 0 if self.table is None else self.table.shape[0]

    @property
    def range(self):
        """Lowest and highest input value; 0 and 1 in nearly every file."""
        low, high = self.shaper_range if self.shaper is not None else (self.low, self.high)
        return float(low.min()), float(high.max())

    def sample(self, rgb):
        v = np.asarray(rgb, float)
        if self.shaper is not None:
            lo, hi = self.shaper_range
            at = np.linspace(0, 1, len(self.shaper))
            v = np.stack([np.interp((v[..., k] - lo[k]) / (hi[k] - lo[k]), at, self.shaper[:, k]) for k in range(3)], -1)
        if self.table is not None:
            v = trilinear(self.table, (v - self.low) / (self.high - self.low) * (self.size - 1))
        return v


def read(path):
    path = Path(path).expanduser()
    if not path.is_file():
        raise Stop(f"there is no file {path}")
    if path.suffix.lower() != ".cube":
        raise Stop(f"{path.name} is not a .cube file. In DaVinci Resolve: right-click the clip's thumbnail on the Color page, "
                   "Generate LUT, 33 Point Cube.")
    if path.stat().st_size > MAX_BYTES:
        raise Stop(f"{path.name} is larger than any normal .cube file ({path.stat().st_size // 2**20} MB).")
    return parse(path.read_bytes().decode("utf-8-sig", "replace"), path.stem)


def _numbers(parts, n, where):
    try:
        v = [float(p) for p in parts]
    except ValueError:
        v = []
    if len(v) != n or not np.isfinite(v).all():
        raise Stop(f"{where} should hold {n} number{'s' * (n > 1)}, but it says \"{' '.join(parts)[:60]}\". Export the cube again.")
    return v


def parse(text, name="cube"):
    n1 = n3 = 0
    title, rows = "", []
    range1, range3 = [np.zeros(3), np.ones(3)], [np.zeros(3), np.ones(3)]
    for no, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, *rest = line.split()
        where = f"line {no} of {name}.cube"
        key = key.upper()
        if key[0].isdigit() or key[0] in "+-." or key in ("NAN", "INF"):
            rows.append(_numbers([key, *rest], 3, where))
        elif key == "TITLE":
            title = line[5:].strip().strip('"')
        elif key in ("LUT_1D_SIZE", "LUT_3D_SIZE"):
            size = _numbers(rest, 1, where)[0]
            if size != int(size) or not 2 <= size <= (65536 if key == "LUT_1D_SIZE" else 256):
                raise Stop(f"{where} gives an impossible size ({rest[0]}).")
            n1, n3 = (int(size), n3) if key == "LUT_1D_SIZE" else (n1, int(size))
        elif key in ("LUT_1D_INPUT_RANGE", "LUT_3D_INPUT_RANGE"):
            lo, hi = _numbers(rest, 2, where)
            (range1 if key == "LUT_1D_INPUT_RANGE" else range3)[:] = [np.full(3, lo), np.full(3, hi)]
        elif key in ("DOMAIN_MIN", "DOMAIN_MAX"):
            for r in (range1, range3):
                r[key == "DOMAIN_MAX"] = np.array(_numbers(rest, 3, where))
        elif re.fullmatch(r"[A-Z][A-Z0-9_]+", line.split()[0]):
            continue                           # a note of the program that wrote the file, such as BMD_TITLE
        else:
            raise Stop(f"{where} starts with \"{key[:30]}\", which this tool does not know. Is it really a .cube file from Resolve?")
    if not n1 and not n3:
        raise Stop(f"{name}.cube does not say how large it is (no LUT_3D_SIZE line).")
    need = n1 + n3 ** 3
    if len(rows) != need:
        raise Stop(f"{name}.cube holds {len(rows)} colours but should hold {need}. The file is cut off or damaged: export it again.")
    if any((r[1] <= r[0]).any() for r in (range1, range3)):
        raise Stop(f"{name}.cube has an input range that ends before it starts.")
    rows = np.array(rows, float)
    # In the file red runs fastest; the table here is [red, green, blue].
    table = rows[n1:].reshape(n3, n3, n3, 3).transpose(2, 1, 0, 3) if n3 else None
    return Cube(name, title, rows[:n1] if n1 else None, range1, table, *range3)


def write(path, function, size=33, title=""):
    """A .cube file from a function on colours (used by the tests and for examples)."""
    g = np.linspace(0, 1, size)
    b, gr, r = np.meshgrid(g, g, g, indexing="ij")
    rows = function(np.stack([r, gr, b], -1).reshape(-1, 3))
    Path(path).write_text(f'TITLE "{title}"\nLUT_3D_SIZE {size}\n' + "\n".join("%.6f %.6f %.6f" % tuple(v) for v in rows) + "\n")


def _luma(rgb):
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def describe(cube):
    """Contrast and colour gain around middle grey, and where the cube puts black and white."""
    grey = lambda v: float(_luma(cube.sample(np.full(3, v))))
    contrast = (grey(0.55) - grey(0.35)) / 0.20
    base = np.full(3, 0.45)
    gains = []
    for k in range(6):
        d = np.zeros(3)
        d[k % 3] = 0.04 if k < 3 else -0.04
        d -= d.mean()
        out = cube.sample(base + d) - cube.sample(base)
        gains.append(np.linalg.norm(out - out.mean()) / np.linalg.norm(d))
    return {"contrast": contrast, "colour": float(np.median(gains)), "black": grey(0.0), "log_black": grey(95 / 1023),
            "grey": grey(420 / 1023), "white": grey(1.0)}


def _words(cube):
    return re.sub(r"[\s._-]+", " ", f"{cube.name} {cube.title}".lower())


def expects(cube):
    """What the cube is made for: "rec709" (finished pictures), "slog3", "other" (footage this camera does not make) or None (the
    numbers do not decide it), and the reason in words. A clear file name counts more than the numbers."""
    text = _words(cube)
    f = describe(cube)
    numbers = f"it makes the contrast {f['contrast']:.1f} times and colours {f['colour']:.1f} times as strong"
    if re.search(rf"to{_S}({_S3})", text):
        return "other", "its name says that it turns pictures into S-Log3, so it is a conversion and not a look"
    if re.search(_S3, text):
        return "slog3", "its name says S-Log3"
    for what, pattern in OTHERS:
        if pattern.search(text):
            return "other", f"its name says that it is made for {what}"
    if f["white"] > 1.5:
        return "other", f"its white is {f['white']:.0f} times as bright as a screen's, so it is made for HDR or linear light"
    score = (f["contrast"] > 1.75) + (f["contrast"] > 2.1) + (f["log_black"] - f["black"] < 0.03) + (f["log_black"] < 0.06)
    score += (f["colour"] > 1.75) - (f["colour"] < 1.2) - 2 * (f["contrast"] < 1.45)
    if score >= 3:
        return "slog3", f"{numbers}, as looks for flat log footage do"
    if score <= 1 and not (f["colour"] > 1.7 and f["contrast"] < 1.45):
        return "rec709", f"{numbers}, as looks for finished pictures do"
    return None, numbers


def gamut(cube):
    """S-Gamut3 instead of the usual S-Gamut3.Cine, if the name says so."""
    text = _words(cube)
    return "S-Gamut3" if re.search(r"gamut\s*3", text) and "cine" not in text else "S-Gamut3.Cine"
