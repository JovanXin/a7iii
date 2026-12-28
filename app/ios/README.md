# A7 Monitor for iPhone and iPad

The same app as on the Mac: live picture, scopes, false colour, peaking, looks, photo sets and the camera's settings. Over a USB-C
cable or over Wi-Fi. No computer and no mods needed. Free.

**How far it is tested:** it builds for the real iPhone and ran in Apple's iPhone simulator with the demo camera (picture, all tabs, an
HDR set of 5 photos, saving). It has never run on a real iPhone or iPad, and never with a real camera. Whether an iPhone finds the
A7 III over the cable can only be seen on a real one.

You may not need it: any phone can open the same page in its browser, from the Mac app (menu **Phones**) or straight from the camera
with the Wi-Fi Sync mod (README.md, "Phone straight to the camera").

## Onto an iPhone (needs a Mac with Xcode)
1. Mac: open the folder `src/ios` here in Terminal and run `sh make.sh`. It writes `build/A7 Monitor.swiftpm`.
2. Plug the iPhone into the Mac, unlock it, tap **Trust**.
3. Open `build/A7 Monitor.swiftpm` in Xcode.
4. Xcode, **Settings...**, **Apple Accounts**: add your Apple account (a free one is enough) and sign in.
5. Click the project at the top of the left list, **Signing & Capabilities**, **Team**: your name (Personal Team). If the bundle
   identifier is refused, change `local.a7monitor.pad` to something of your own.
6. Choose your iPhone as the run destination at the top of the window.
7. iPhone: **Settings, Privacy & Security, Developer Mode**: on, and restart when it asks. The switch appears after Xcode has seen the phone.
8. Press **Run** in Xcode. If the iPhone says "Untrusted Developer": **Settings, General, VPN & Device Management**, your account,
   **Trust**, then Run again.

With a free account the app works for 7 days, then press Run again with the phone plugged in; your photos stay.

## Onto an iPad (no Mac needed)
1. iPad: get **Swift Playground** from the App Store (free, from Apple).
2. Save **A7 Monitor iPad.zip** in **Files** (AirDrop works) and tap it there once to unpack it.
3. Tap **A7 Monitor**. It opens in Swift Playground. Press the **play** button at the top. The first start takes a minute.
4. When it asks for the local network, allow it. When it asks to control the camera, allow that too.

## Every time, by cable
1. Camera: **MENU**, 5th tab (Setup), **USB Connection: PC Remote**. If the line is grey: MENU, Network tab, Ctrl w/ Smartphone: **Off**.
2. Same tab: **USB Power Supply: Off**, or the phone charges the camera.
3. Cable from the iPhone or iPad to the camera, camera on. In the app: **Connection, USB cable**.

If the camera does not appear within ten seconds: unplug, switch the camera off and on, plug in again. A device that cannot use a camera
by cable says so: use Wi-Fi there.

Saved pictures and photo sets are in **Files, On My iPhone (iPad), A7 Monitor**. The share button in the top bar sends them on.

## For the workshop
`make.sh` copies the Mac app's sources and `../page/monitor.html` together, compiles them here as a Mac program as a check, with Xcode
on the Mac also for the iPhone, and packs `build/A7 Monitor iPad.zip`. `build/pad-check -link demo` runs it without a camera. Only
`src/` belongs to the iPhone and iPad. Known and open: two windows side by side on an iPad would make two links to the camera.
