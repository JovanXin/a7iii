#!/bin/bash
# Finishes photo series on the Mac: HDR brackets, focus series, long exposures, star trails, high resolution, less noise.
#   ./stack-photos.sh FOLDER          looks what the photos are, does what is clear and asks about the rest
#   ./stack-photos.sh hdr PHOTOS      does what you say: hdr, focus, hdrstack, nd, trails, light, gnd, double, motion, best,
#                                     timelapse, highres, clean, vanish or pano
# Your photos are never changed; results go into a new folder "stacked" beside them.
# All options: ./stack-photos.sh --help     Guide: tools/stack/README.md
tool="$(cd "$(dirname "$0")" && pwd)/tools/stack"
python="$tool/.venv/bin/python"

if ! "$python" -c "import cv2, numba, numpy, PIL, rawpy" 2>/dev/null; then
  if ! command -v uv >/dev/null; then
    echo "This needs the program uv, which is not installed. See https://docs.astral.sh/uv/"
    exit 1
  fi
  echo "First run: setting up the tool's own Python in tools/stack/.venv (about 250 MB on disk) ..."
  uv venv --quiet --clear --python 3.12 "$tool/.venv" &&
    uv pip install --quiet --python "$python" --require-hashes -r "$tool/requirements.txt" ||
    { echo "The setup did not work. Check the internet connection and start again."; exit 1; }
  echo "Done. The first picture of each kind takes about 10 seconds longer than later ones."
fi
# MallocLargeCache=0: macOS hands memory back at once, so other programs keep theirs. nice: they also go first.
export MallocLargeCache=0 STACK_CALL="$0"
exec nice -n 10 "$python" "$tool/stack.py" "$@"
