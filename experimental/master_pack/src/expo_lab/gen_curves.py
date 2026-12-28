#!/usr/bin/env python3
"""Write expo_curves.h: how bright each of the 128 levels of Sony's live histogram is, in tenths of a stop.

Level i of the histogram is
  photo   the picture values 2i and 2i+1 of 0..255
  movie   the video codes 16+2i and 17+2i (Sony takes the black offset away; its own histogram draws movie levels 8 columns
          further right to make up for it, viewUnified2 +0x59b6e8), so 100 % is at 109 and 109 % at 119
Curves, all published formulas:
  photo, normal   sRGB (IEC 61966-2-1), 0 = white
  movie, normal   Rec.709, 0 = 100 %
  S-Log3          Sony's formula, 0 = 18 % grey (code 420 of 1023)
The camera's own Creative Styles and knees differ near white, so "room" is a good estimate there, not a measurement.
"""
import math
import pathlib

GREY = 0.18


def srgb(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def rec709(v):
    return v / 4.5 if v < 0.081 else ((v + 0.099) / 1.099) ** (1 / 0.45)


def slog3(code):
    """10-bit code -> reflectance."""
    if code >= 171.2102946929:
        return 10 ** ((code - 420) / 261.5) * 0.19 - 0.01
    return (code - 95) * 0.01125 / (171.2102946929 - 95)


def linear(k, i):
    if k == 0:
        return srgb((2 * i + 1) / 255)
    if k == 1:
        return rec709((2 * i + 1) / 219)
    return slog3(4 * (2 * i + 1 + (16 if k == 3 else 0))) / GREY


def table(k):
    out = []
    for i in range(128):
        v = linear(k, i)
        out.append(max(-127, min(127, round(10 * math.log2(v)))) if v > 0 else -127)
    return out


def main():
    names = ["photo, normal: 0 = white", "movie, normal: 0 = 100 %", "photo, S-Log3: 0 = 18 % grey", "movie, S-Log3: 0 = 18 % grey"]
    text = ["/* Written by gen_curves.py: brightness of the 128 histogram levels, in tenths of a stop. */", "#ifndef EXPO_CURVES_H",
            "#define EXPO_CURVES_H", "#include <stdint.h>", "", "static const int8_t EV10[4][128] = {"]
    for k in range(4):
        t = table(k)
        text.append(f"    {{   /* {names[k]} */")
        text += ["        " + " ".join(f"{v}," for v in t[i:i + 16]) for i in range(0, 128, 16)]
        text.append("    },")
    text += ["};", "#endif", ""]
    (pathlib.Path(__file__).resolve().parent / "expo_curves.h").write_text("\n".join(text))


if __name__ == "__main__":
    main()
