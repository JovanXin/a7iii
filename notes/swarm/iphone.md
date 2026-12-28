# iphone helper notes (newest on top)
## 24 Dec 23:55: done. Own simulator deleted, derived data deleted, heavy lock released.

### Hand over (dev/port/iphone/)
- src/PadApp.swift, src/Package.swift, src/Info.plist (new), make.sh -> app/ios/ (Info.plist goes to app/ios/src/).
- Shared files: nothing needed to compile; USBLink.swift as fixed by the coordinator is what was built.
- Wish for Sets.swift (line 144): on iOS send "local": 0, or the page shows "Show in the Finder" on the phone:
  `#if os(iOS)` let finder = 0 `#else` let finder = local ? 1 : 0 `#endif` -> "local": finder. Check other uses of lab.local first.
  app/ios/README.md still says it never ran / no Xcode; needs updating.

### Faults fixed
1. Crash on start in the simulator (USB is the default link; requestControlAuthorization missing there). Coordinator's shared fix.
2. "Save" on a picture seemed to do nothing and the file went to a temp folder: now kept in Documents/A7 Monitor and the share sheet opens.
3. "Save Image" would have ended the app: NSPhotoLibraryAddUsageDescription added (the permission question was seen).
4. Files app: UIFileSharingEnabled + LSSupportsOpeningDocumentsInPlace added.
5. Page reloaded after any Control Center / banner / permission question: now only after real background.
6. Top bar wrapped on an iPhone: one line each, share and photos are signs only; note shows the first sentence only.
7. "Photos" share list skipped photos of sets (subfolders).
8. make.sh keeps the team chosen in Xcode across rebuilds and copies Info.plist (syntax-checked only, not run).

### Proven (Xcode 27.3, iOS 27.3)
- xcodebuild of the .swiftpm succeeds for iOS device (unsigned) and simulator; no .xcodeproj needed. Only Swift warnings (implicit strong capture: Demo, Faces, Sets).
- Simulated, iPhone 17e only: demo picture about 25/s portrait, landscape, notch and home bar fine; tabs Focus, Frame, Live, Sets, Save, Setup seen open (screenshot tabs.jpg), Exposure tools list read, Colour not opened (name matched 3 things);
  one HDR set wrote 5 JPGs + json; saving a still wrote the file and opened the share sheet; came back from Safari with picture running.
- First start after boot can stay black / "No connection" for some seconds (Mac load was 136).
### NOT done
- Large iPhone, iPad, Files app looked at with own eyes (only the files on disk and the plist keys), "Show on other devices", Wi-Fi link.
### Only a real iPhone/iPad can show
- USB: camera found, permission question, session open, PTP commands and speed, power draw, replug, lock screen/background with cable.
- SDK headers (only read): ImageCaptureCore iOS 13; PTP send with completion iOS 13; device type mask + delegate variant iOS 15.2; authorisation calls iOS 14; no iPad-only marking. Apple docs: NSCameraUsageDescription (present). Third-party app "Shutter" advertises wired USB on iPhone iOS 16+ (web search, not tested).
- Two iPad windows would make two camera links (UIApplicationSupportsMultipleScenes is true); not tried.

### Own iPhone with a free Apple ID (owner does this; names not all re-seen on screen)
1. Run `sh make.sh` in app/ios. 2. Plug iPhone into the Mac, unlock, tap Trust on the phone.
3. Open app/ios/build/"A7 Monitor.swiftpm" in Xcode. 4. Xcode menu > Settings… > Apple Accounts > + and sign in yourself.
5. Click the project (top of the left list) > Signing & Capabilities > Team: your name (Personal Team). If the Bundle Identifier is refused, change local.a7monitor.pad to something of your own.
6. In the toolbar choose your iPhone as run destination. 7. iPhone: Settings > Privacy & Security > Developer Mode: on, restart, confirm (the switch appears after Xcode has seen the phone).
8. Press Run (Cmd-R). 9. If the phone says Untrusted Developer: Settings > General > VPN & Device Management > your Apple ID > Trust, then Run again.
10. Works 7 days, then press Run again with the phone plugged in (data stays). Free account limit: 3 apps on a phone.
11. Unplug from Mac, camera: USB Connection PC Remote, USB Power Supply Off, cable iPhone to camera (USB-C to USB-C for iPhone 15 and later; older Lightning phones untested).
