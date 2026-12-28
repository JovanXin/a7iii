#!/bin/bash
# Turns a silent RAW burst (10 photos per second) into a CinemaDNG clip that DaVinci Resolve opens as one film clip.
#   ./raw-burst.sh FOLDER                      all .ARW photos of the folder in their order, 10 fps, into FOLDER/raw-clip
#   ./raw-burst.sh FOLDER --crop 6000x3376     the same in 16:9
# One burst per folder. Your photos are never changed. Needs about 50 MB of disk space per photo.
here="$(cd "$(dirname "$0")" && pwd)"
python="$here/tools/stack/.venv/bin/python"
folder="${1%/}"
if [ ! -d "$folder" ]; then echo "Which folder? For example: ./raw-burst.sh ~/Desktop/burst1"; exit 1; fi
shift
photos=()
while IFS= read -r p; do photos+=("$p"); done < <(find "$folder" -maxdepth 1 -type f -iname '*.arw' ! -name '._*' | LC_ALL=C sort)
if [ ${#photos[@]} -lt 2 ]; then echo "There are no RAW photos (.ARW) in $folder"; exit 1; fi
if ! "$python" -c "import numpy" 2>/dev/null; then "$here/stack-photos.sh" --help >/dev/null || exit 1; fi
"$python" -I "$here/tools/rawvideo/rawvideo.py" burst "$folder/raw-clip" --fps 10 "$@" "${photos[@]}" &&
  echo "In DaVinci Resolve: Media page, open the folder $folder/raw-clip. It shows one clip."
