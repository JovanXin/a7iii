#!/bin/sh
# SPDX-License-Identifier: MIT
# How sharp are the photos of a test series? Without arguments: the card in this Mac. See score.py, or run this with -h.
here=$(cd "$(dirname "$0")" && pwd)
py="$here/../../re_venv/bin/python"
[ -x "$py" ] || py=python3
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 VECLIB_MAXIMUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
exec nice -n 10 "$py" "$here/score.py" "$@"
