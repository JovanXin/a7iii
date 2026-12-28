#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""ExpoProbe.mod, only for tests of the kit's camera part (probe.c). Goes to build_probe/, never into a pack for the camera."""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cinema_common"))
from lab_kit_build import build  # noqa: E402

if __name__ == "__main__":
    build("Expo Probe", "ExpoProbe", HERE / "probe.c", ["Nothing:0:A|B"], uses=("CAMERA",), my=180, out=HERE / "build_probe")
