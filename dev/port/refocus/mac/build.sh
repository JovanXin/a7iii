#!/bin/sh
# Builds build/A7 Monitor.app with the command line tools only. "./build.sh page" only puts a changed page into the app that is already built.
set -e
cd "$(dirname "$0")"
APP="build/A7 Monitor.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
[ "$1" = page ] || nice -n 10 swiftc -swift-version 5 -O -target arm64-apple-macos14.0 -parse-as-library Sources/*.swift -o "$APP/Contents/MacOS/A7 Monitor"
if [ -f ../page/monitor.html ]; then
    cp -R ../page/monitor.html "$APP/Contents/Resources/monitor.html"; echo "page: ../page/monitor.html"
else
    cp Resources/placeholder.html "$APP/Contents/Resources/monitor.html"; echo "page: placeholder"
fi
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>local.a7monitor</string>
<key>CFBundleName</key><string>A7 Monitor</string>
<key>CFBundleExecutable</key><string>A7 Monitor</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSPrincipalClass</key><string>NSApplication</string>
<key>NSLocalNetworkUsageDescription</key><string>A7 Monitor talks to your camera over Wi-Fi and can show the monitor on your phone or tablet.</string>
<key>NSBonjourServices</key><array><string>_http._tcp</string></array>
<key>NSCameraUsageDescription</key><string>A7 Monitor reads the live picture from your Sony camera over USB.</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
codesign -f -s - "$APP"
echo "built: $PWD/$APP"
