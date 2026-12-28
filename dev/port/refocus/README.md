# A7 Monitor

A free monitor and remote for the Sony A7 III: live picture with false colour, zebra, peaking, waveform, parade, vectorscope,
histogram, looks (.cube), zoom, desqueeze, frame guides, and the camera's own settings. One page, three ways to the camera:

| | You need | Mods needed |
|---|---|---|
| **By cable, Mac** | `A7 Monitor.app` and a USB cable | no |
| **By cable, iPhone or iPad** | USB-C; an iPad needs Apple's free Swift Playground, an iPhone a Mac with Xcode once (steps: `iPhone_iPad.md`) | no |
| **Phone straight to the camera** | any browser | yes: Wi-Fi Sync from the mod pack |
| **Phone through the Mac** | the Mac app and one Wi-Fi for both | no |

**Nothing here has met the real camera yet.** Everything is tested against pretend cameras.

## By cable, Mac
1. Camera: **MENU**, 5th tab (Setup), **USB Connection: PC Remote**. If the line is grey: MENU, Network tab, Ctrl w/ Smartphone: **Off**.
2. Plug in the cable, switch the camera on.
3. Open **A7 Monitor**. Menu **Connection, USB cable**.
4. No picture after ten seconds: quit Photos, Image Capture and Sony's Imaging Edge, then unplug and plug in again.

## Photo sets: several photos become one (tab "Sets", Mac with cable)
Choose a kind and press **Start**. The app sets the camera, takes the photos, fetches them over the cable, merges them and puts
your settings back. The photos and the result stay in `Pictures/A7 Monitor`, one folder for each set. With **Merge photos from
the card or a folder** the same works for photos you already have.

| Set | What it makes |
|---|---|
| HDR | 3, 5 or 7 exposures become one picture with detail in the sky and on the ground |
| Focus stack | sharp from front to back; **Choose what is sharp** then lets you tap the nearest and the farthest sharp thing; **Refocus** shows only what you tap sharp and the rest soft, as with an open aperture (a preview at most 1600 pixels wide) |
| Focus stack with HDR | both together |
| Long exposure | smooth water and clouds in daylight, without a grey filter |
| Low noise | 4, 8 or 16 photos become one with much less noise |
| High resolution | a larger picture with finer detail, camera in your hands |
| Empty street | people and cars that move disappear |
| Light trails, Star trails | all lights of all photos in one picture |
| Graduated filter | a darker sky, the ground as it is |
| Panorama, Multiple exposure | you release each photo; the last one lies over the live picture to help you aim |
| Time-lapse | a film without flicker, ProRes for DaVinci Resolve |
| Action, Sharpest ones | made from a burst that is already on the card |

The app says for each kind whether it needs a tripod.

## Live effects (tab "Live", every device)
Long exposure, light trails, a brighter night view, all in focus, and a ghost of an earlier picture, all in the live picture.
Also a focus meter with a number, a trigger that takes a photo when something moves or gets brighter, and the last 10 seconds of
the live picture to go back to. **Save still** keeps what you see; the photo on the card is not changed.

## Autofocus
What you see depends on how the camera is connected:
- **Phone or computer straight to the camera, with the Wi-Fi Sync mod:** the camera's own focus frames, faces, eyes and the tracked
  object, on the live picture. Green = in focus, yellow = still searching, white = found, but not in focus. Switch: Focus tab,
  **Focus frames of the camera**.
- **USB cable:** only whether it is in focus, searching, or did not find anything. Sony does not send the frames over the cable.
- **Sony's Wi-Fi without the mod:** nothing about the focus.

**Faces** (Focus tab) are found by the Mac or iPad itself, not by the camera.

## Phone straight to the camera
The camera's own remote control sends the picture; the mod only hands out the page and passes the commands on.
1. Load the mod pack. **MENU, MODS, Wi-Fi Sync**: set **Network** to **Sony remote**, then **Mod Status** to **ON**.
2. **MENU**, Network tab, **Ctrl w/ Smartphone**: switch it **On**, then open **Connection**. The camera shows a QR code; the
   **delete button** (trash can) changes it into the network's name and password.
3. Phone: join the Wi-Fi **DIRECT-xxxx:ILCE-7M3** with that password. If the phone says there is no internet, stay in it.
4. Open **192.168.122.1:8765/monitor** in the browser. Add it to the home screen if you like it.

Without the mod pack a phone goes through the Mac: Mac app, menu **Phones, Allow Phones and Tablets**, then **Show QR Code**: scan it, type the PIN.

## Sony's own limits
- Over Wi-Fi the A7 III's picture is about 640 pixels wide, over USB about 1024. Good for exposure, framing and focus peaking on
  large shapes, not for judging the finest focus. Use the zoom in the camera for that.
- HDMI stays the only way to a full-size live picture.

## For the workshop
`src/` holds everything: `page/` the monitor itself (one HTML file, the same for all three ways), `mac/`, `ios/`, `sony/` the
page's link to Sony's own remote control, `LINK.md` the interface between page and server. Each folder has its own tests.
