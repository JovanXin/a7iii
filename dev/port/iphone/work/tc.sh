#!/bin/sh
# typecheck for device and simulator SDKs
cd "$(dirname "$0")/A7 Monitor.swiftpm"
for s in iphoneos:arm64-apple-ios16.0 iphonesimulator:arm64-apple-ios16.0-simulator; do
  sdk=${s%:*}; echo "== $sdk"
  xcrun --sdk $sdk swiftc -swift-version 5 -target ${s#*:} -sdk "$(xcrun --sdk $sdk --show-sdk-path)" -parse-as-library -typecheck $(ls *.swift | grep -v "^Package") 2>&1 | grep -E "(error|warning):" | sed 's#.*/##' | sort -u | head -30
done
