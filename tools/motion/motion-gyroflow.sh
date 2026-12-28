#!/bin/bash
# Turns the Motion Log mod's files (MOTION/C0012.MLG on the memory card) into .gcsv files for Gyroflow.
#   ./motion-gyroflow.sh /Volumes/Untitled            every log on the card
#   ./motion-gyroflow.sh LOGS --clips FOLDER          puts each .gcsv next to the clip of the same name
#   ./motion-gyroflow.sh C0012.MLG --turn 90          measures the scale once: a clip in which you turned the camera by 90 degrees
# Your clips and logs are never changed. Guide: experimental/lab_pack/guides/motion_log.md
exec python3 -I "$(cd "$(dirname "$0")" && pwd)/tools/motion/motion_gyroflow.py" "$@"
