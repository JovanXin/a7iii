"""The comparison picture: your cube next to what the camera will make of the look."""
import colorsys
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import model as m
from .colour import colour_error, gamut_matrix, slog3, srgb_to_linear

WIDTH, EDGE = 1600, 30
FONTS = ("/System/Library/Fonts/HelveticaNeue.ttc", "/System/Library/Fonts/Helvetica.ttc")


def _font(size):
    for path in FONTS:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def chart():
    """36 test colours: twelve strong hues, twelve everyday colours (six of them skin), twelve greys."""
    hues = [colorsys.hsv_to_rgb(k / 12, 0.75, 0.8) for k in range(12)]
    everyday = [(0.96, 0.82, 0.72), (0.88, 0.69, 0.56), (0.78, 0.57, 0.44), (0.62, 0.43, 0.32), (0.44, 0.29, 0.21), (0.28, 0.18, 0.13),
                (0.35, 0.45, 0.24), (0.55, 0.62, 0.35), (0.45, 0.62, 0.80), (0.20, 0.32, 0.50), (0.80, 0.70, 0.50), (0.45, 0.30, 0.40)]
    return np.array(hues + everyday + [(v, v, v) for v in np.linspace(0, 1, 12)])


def _pixels(rgb):
    return Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8))


def find_photo():
    """A JPEG of this camera from the Pictures folder: the most colourful of the twelve newest. Photos are only read."""
    query = 'kMDItemAcquisitionModel == "ILCE-7M3" && kMDItemContentType == "public.jpeg"'
    try:
        found = subprocess.run(["mdfind", "-onlyin", str(Path.home() / "Pictures"), query], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    files = sorted((Path(p) for p in found.splitlines() if Path(p).is_file()), key=lambda p: p.stat().st_mtime)[-12:]
    best = None
    for path in files:
        try:
            small = load(path, 160)
        except OSError:
            continue
        colourful = (small.max(-1) - small.min(-1)).mean() * (0.15 < small.mean() < 0.75)
        if best is None or colourful > best[0]:
            best = colourful, path
    return best and best[1]


def load(path, width):
    with Image.open(path) as im:
        im.draft("RGB", (width * 2, width * 2))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((width, width), Image.LANCZOS)
        return np.asarray(im, float) / 255


def compare(result, name, place, photo, path):
    """Writes the picture and returns the average colour error on the photo (None without one)."""
    side = result.scene.sides[0]
    patches = chart()
    values, cube = result.scene.from_pictures(patches)
    camera = result.camera(values, side)
    cell = (WIDTH - 2 * EDGE) // 12
    shown = None if photo is None else load(photo, (WIDTH - 2 * EDGE - 40) // 3)
    top = EDGE + 50
    below = top + 3 * (cell * 3 // 4) + 40
    image = Image.new("RGB", (WIDTH, below + (0 if shown is None else shown.shape[0] + 60) + EDGE - 20), (24, 24, 24))
    draw, big, small = ImageDraw.Draw(image), _font(30), _font(22)
    draw.text((EDGE, EDGE - 8), f"{name}   ({place}/56)", font=big, fill=(235, 235, 235))
    draw.text((WIDTH - EDGE, EDGE), "each field: left your cube, right the camera", font=small, fill=(180, 180, 180), anchor="ra")
    for n, (a, b) in enumerate(zip(cube, camera)):
        x, y, h = EDGE + n % 12 * cell, top + n // 12 * (cell * 3 // 4), cell * 3 // 4
        for part, colour in enumerate((a, b)):
            left = x + part * (cell - 6) // 2
            draw.rectangle((left, y, left + (cell - 6) // 2 - 1, y + h - 7), fill=tuple(int(c * 255 + 0.5) for c in colour))
    error = None
    if shown is not None:
        values, cube = result.scene.from_pictures(shown)
        camera = result.camera(values, side)
        error = float(colour_error(cube, camera).mean())
        before = shown
        if result.kind == "slog3":
            before = slog3(srgb_to_linear(shown) @ gamut_matrix("Rec.709", "S-Gamut3.Cine").T)
        labels = ("without the look" if result.kind == "rec709" else "as S-Log3 footage", "your cube", "the camera")
        for k, (label, part) in enumerate(zip(labels, (before, cube, camera))):
            x = EDGE + k * (shown.shape[1] + 20)
            image.paste(_pixels(part), (x, below))
            draw.text((x, below + shown.shape[0] + 8), label, font=small, fill=(200, 200, 200))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    return error
