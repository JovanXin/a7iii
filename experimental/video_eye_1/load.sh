#!/bin/bash
# Replaced on 29 Dec 2026: see the first lines of README.md.
echo "video_eye_1 has been replaced by video_eye_2. Loading that one instead."
exec "$(dirname "$0")/../video_eye_2/load.sh"
