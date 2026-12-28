#!/bin/bash
# Copies new photos from the A7 III over Wi-Fi (mod "Wi-Fi Sync") into folders by day, checks every one, and waits for the next.
#   ./sync-photos.sh                      into ~/Pictures/A7III
#   ./sync-photos.sh --to /Volumes/Disk/Photos
#   ./sync-photos.sh --only jpeg          (or raw)
#   ./sync-photos.sh --once               copy what is there, then end
#   ./sync-photos.sh --camera 192.168.1.23   if it is not found by itself: the address on the camera's screen
# Stop with Ctrl-C; start again and it goes on where it stopped. Nothing on the camera is changed or deleted.
exec /usr/bin/env python3 -B "$(cd "$(dirname "$0")" && pwd)/tools/wifi/sync_photos.py" "$@"
