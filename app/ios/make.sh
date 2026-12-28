#!/bin/sh
# Puts the app project for the iPad together from the Mac app's own source files, checks it as far as a Mac without Xcode can, and packs it.
set -e
cd "$(dirname "$0")"
P="A7 Monitor.swiftpm"
# Xcode writes the chosen signing team into the built Package.swift: keep it across rebuilds.
team=$(grep -m1 'teamIdentifier:' "build/$P/Package.swift" 2>/dev/null || true)
rm -rf build; mkdir -p "build/$P"
cp src/Package.swift src/PadApp.swift src/Info.plist "build/$P/"
if [ -n "$team" ]; then awk -v t="$team" '{print} /bundleIdentifier:/ {print t}' src/Package.swift > "build/$P/Package.swift"; fi
for f in Core Server SonyPTP USBLink WifiLink Demo Sets Scene Faces; do cp "../mac/Sources/$f.swift" "build/$P/"; done
# The page travels as text inside the program, so it does not matter where an iPad keeps an app's files.
{ echo '// Made by make.sh from app/page/monitor.html'; printf 'let pageHTML = ####"""\n'; cat ../page/monitor.html; printf '\n"""####\n'; } > "build/$P/Page.swift"
# The same files as a Mac program: finds every mistake except in the lines marked "os(iOS)".
nice -n 10 swiftc -swift-version 5 -target arm64-apple-macos14.0 -parse-as-library build/"$P"/PadApp.swift build/"$P"/Page.swift build/"$P"/[CSUWDF]*.swift -o build/pad-check
# With Xcode on the Mac also for the real thing, including the lines marked "os(iOS)".
if SDK=$(xcrun --sdk iphoneos --show-sdk-path 2>/dev/null); then nice -n 10 xcrun --sdk iphoneos swiftc -swift-version 5 -target arm64-apple-ios16.0 -sdk "$SDK" -parse-as-library -typecheck build/"$P"/PadApp.swift build/"$P"/Page.swift build/"$P"/[CSUWDF]*.swift && echo "iPhone and iPad: compiles"; fi
(cd build && zip -qr "A7 Monitor iPad.zip" "$P")
echo "ready: $PWD/build/$P"
