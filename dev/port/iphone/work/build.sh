#!/bin/sh
cd "$(dirname "$0")/A7 Monitor.swiftpm"
xcodebuild -scheme "A7 Monitor" -destination "${1:-generic/platform=iOS Simulator}" -derivedDataPath ../dd ARCHS=arm64 ${2:-} build > ../build.log 2>&1
echo exit $?; grep -E "error:|warning: .*(Info|plist)|BUILD" ../build.log | sort -u | head -30
