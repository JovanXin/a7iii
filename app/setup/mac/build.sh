#!/bin/sh
# Builds build/A7 Mods.app with Xcode's command line tools: no Xcode project, signed ad hoc.
set -e
cd "$(dirname "$0")"
NAME="A7 Mods" NEW=build/new APP="build/new/A7 Mods.app" PICS=build/assets
rm -rf "$NEW"; mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

# The icon and the accent colour change seldom, so they are kept between builds.
if [ ! -f $PICS/out/Assets.car ] || [ icon.swift -nt $PICS/out/Assets.car ] || [ build.sh -nt $PICS/out/Assets.car ]; then
    rm -rf $PICS; CAT=$PICS/Assets.xcassets; mkdir -p $CAT/AppIcon.appiconset $CAT/AccentColor.colorset $PICS/out
    nice -n 10 swiftc -O icon.swift -o $PICS/icon && $PICS/icon $CAT/AppIcon.appiconset
    python3 - $CAT <<'PY'
import json, pathlib, sys
cat = pathlib.Path(sys.argv[1]); info = {"info": {"author": "xcode", "version": 1}}
def colour(h): return {"color-space": "srgb", "components": {k: f"0x{h[i:i+2]}" for k, i in (("red", 0), ("green", 2), ("blue", 4))} | {"alpha": "1.000"}}
(cat / "Contents.json").write_text(json.dumps(info))
(cat / "AccentColor.colorset/Contents.json").write_text(json.dumps({"colors": [      # Palette.fill in Style.swift
    {"idiom": "universal", "color": colour("C24A12")},
    {"idiom": "universal", "color": colour("C8501A"), "appearances": [{"appearance": "luminosity", "value": "dark"}]}], **info}))
(cat / "AppIcon.appiconset/Contents.json").write_text(json.dumps({"images": [
    {"idiom": "mac", "size": f"{p}x{p}", "scale": f"{s}x", "filename": f"icon_{p}x{p}{'@2x' if s == 2 else ''}.png"} for p in (16, 32, 128, 256, 512) for s in (1, 2)], **info}))
PY
    xcrun actool $CAT --compile $PICS/out --platform macosx --minimum-deployment-target 15.0 --app-icon AppIcon --accent-color AccentColor --output-partial-info-plist $PICS/part.plist --errors --warnings > $PICS/actool.txt
fi
cp $PICS/out/* "$APP/Contents/Resources/"

nice -n 10 swiftc -swift-version 5 -O -target arm64-apple-macos15.0 -parse-as-library Sources/*.swift -o "$APP/Contents/MacOS/$NAME"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>local.a7mods</string>
<key>CFBundleName</key><string>A7 Mods</string>
<key>CFBundleExecutable</key><string>A7 Mods</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>CFBundleIconFile</key><string>AppIcon</string>
<key>CFBundleIconName</key><string>AppIcon</string>
<key>CFBundleDevelopmentRegion</key><string>en</string>
<key>NSAccentColorName</key><string>AccentColor</string>
<key>LSMinimumSystemVersion</key><string>15.0</string>
<key>LSApplicationCategoryType</key><string>public.app-category.photography</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSPrincipalClass</key><string>NSApplication</string>
<key>NSDesktopFolderUsageDescription</key><string>A7 Mods reads the .cube file you chose.</string>
<key>NSDocumentsFolderUsageDescription</key><string>A7 Mods reads the .cube file you chose.</string>
<key>NSDownloadsFolderUsageDescription</key><string>A7 Mods reads the .cube file you chose.</string>
</dict></plist>
PLIST
codesign -f -s - "$APP" 2>/dev/null
rm -rf "build/$NAME.app"; mv "$APP" "build/$NAME.app"; rm -rf "$NEW"      # at the very end, so that a broken build leaves the old app alone
echo "built: $PWD/build/$NAME.app"
