#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Builds WobbleFix.mod (needs BIONZ_ROOT and MLV2_ROOT, see ../cinema_common/lab_kit_build.py)."""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cinema_common"))
from lab_kit_build import build  # noqa: E402

SETTINGS = ["Motors:0:Sony|Calm", "Show wobble:1:Off|On"]

if __name__ == "__main__":
    build("Wobble Fix", "WobbleFix", HERE / "wobble_fix.c", SETTINGS, my=520)
