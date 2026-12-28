#!/bin/bash
# Puts your own .cube looks (DaVinci Resolve) into Film Sims 3D and builds a pack for the camera. Sends nothing to the camera.
#   ./add-look.sh MyLook.cube "My Look"    adds a look
#   ./add-look.sh --list                   shows all looks and their places
#   ./add-look.sh --restore                brings the author's looks back
# All options: ./add-look.sh --help     Guide: tools/looks/README.md
tool="$(cd "$(dirname "$0")" && pwd)/tools/looks"
python="$tool/.venv/bin/python"

if ! "$python" -c "import numpy, PIL" 2>/dev/null; then
  echo "First run: setting up the tool's own Python in tools/looks/.venv (downloads about 25 MB) ..."
  if command -v uv >/dev/null; then
    uv venv --quiet --clear --python 3.12 "$tool/.venv" && uv pip install --quiet --python "$python" --require-hashes -r "$tool/requirements.txt"
  else
    for p in python3.12 python3.13 python3.14 python3; do
      "$p" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null && break
      p=
    done
    [ -n "$p" ] || { echo "This needs Python 3.12 or newer: https://www.python.org/downloads/"; exit 1; }
    "$p" -m venv --clear "$tool/.venv" && "$python" -m pip install --quiet --disable-pip-version-check --require-hashes -r "$tool/requirements.txt"
  fi || { echo "The setup did not work. Check the internet connection and start again."; exit 1; }
fi
exec "$python" -B "$tool/look.py" "$@"
