#!/bin/zsh
# The markers of Marker Button for DaVinci Resolve: put the memory card into the Mac, then run this.
exec /usr/bin/env python3 -B "${0:A:h}/markers.py" "$@"
