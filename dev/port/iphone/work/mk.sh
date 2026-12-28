#!/bin/sh
# iphone helper: build the .swiftpm from work/snap + src
cd "$(dirname "$0")"; P="A7 Monitor.swiftpm"; mkdir -p "$P"; rm -f "$P"/*.swift
cp ../src/Package.swift ../src/PadApp.swift ../src/Info.plist "$P/"
for f in Core Server SonyPTP USBLink WifiLink Demo Sets Scene Faces ModLink; do [ -f snap/$f.swift ] && cp snap/$f.swift "$P/"; done
{ echo '// Made by make.sh from app/page/monitor.html'; printf 'let pageHTML = ####"""\n'; cat snap/monitor.html; printf '\n"""####\n'; } > "$P/Page.swift"
