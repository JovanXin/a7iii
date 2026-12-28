#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
import pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cinema_common"))
from lab_kit_build import build
build("Calm Probe", "CalmProbe", HERE / "probe.c", ["Fires:1:Off|PC|Key, PC|PC x3|Key, PC x3|Key only"], uses=("CAMERA", "FOCUS"), my=32, out=HERE / "build_probe")
