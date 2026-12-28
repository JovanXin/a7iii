#!/bin/bash
# Loads this pack (your big pack with the fast gyro Motion Log) into the camera's memory. Take the battery out for 10 s first.
cd "$(dirname "$0")/../.." || exit 1
p=experimental/gyro_test2; l=(.venv/bin/python -B tools/loader/a7m3_loader.py); a=(--again "./$p/load.sh")
"${l[@]}" check "$p" "${a[@]}" && sudo -p "Your Mac password, to take over the camera's USB connection: " "${l[@]}" load "$p" "${a[@]}"
