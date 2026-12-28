#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Builds MarkerButton.mod (needs BIONZ_ROOT and MLV2_ROOT, see ../cinema_common/lab_kit_build.py)."""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cinema_common"))
from lab_kit_build import build  # noqa: E402

SETTINGS = ["Button:0:C1|C2|C3|Trash",
            "Marker is set:0:At the press|2 s earlier|5 s earlier|10 s earlier",
            "Show on screen:1:Off|On"]

if __name__ == "__main__":
    build("Marker Button", "MarkerButton", HERE / "marker_button.c", SETTINGS, uses=("FILES",), my=440)
