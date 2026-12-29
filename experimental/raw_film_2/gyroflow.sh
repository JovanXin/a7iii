#!/bin/bash
# Turns the MOTION/*.MLG files you name (or the ones on the memory card) into .gcsv files on the Desktop, for Gyroflow.
d="$HOME/Desktop/Gyro test"; mkdir -p "$d"
[ $# -gt 0 ] || set -- /Volumes/*/MOTION/*.MLG
cp "$@" "$d/" || { echo "No .MLG files found. Is the card in the Mac?"; exit 1; }
exec python3 -B "$(dirname "$0")/convert/motion_gyroflow_fast.py" "$d"
