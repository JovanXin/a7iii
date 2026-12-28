# Wi-Fi Sync

Copies photos from the Sony A7 III (ILCE-7M3, firmware 4.04) to a computer or phone over Wi-Fi, without an app. Lives in the
camera's memory only: take the battery out and it is gone. It is OFF until you switch it on.

**The radio part has never run on a real camera.** What was tried, and how, is listed at the end.

- **In any browser**: open the address that stands on the camera's screen. You see your photos, newest first; new ones appear by
  themselves. Tap one for a large view, save one, several, or everything new.
- **On the Mac**: `sync-photos.sh` finds the camera, copies what is new into a folder per day, checks every file, and waits for
  the next photo.
- Nothing on the memory card is ever changed or deleted.

## Once: tell the camera your Wi-Fi (so that the Mac keeps its internet)

Without this the camera opens a Wi-Fi network of its own; that works too, but the Mac is then not in your usual network.

1. Put the camera's memory card into the Mac.
2. Open **TextEdit**, choose **Format > Make Plain Text**, and type two lines, with your own network's name and password:

       network=NAME OF YOUR WI-FI
       password=ITS PASSWORD

3. Save it as **WIFISYNC.TXT** on the card itself, not inside a folder.
4. Eject the card and put it back into the camera.

The password stays on this card in readable form: if you lend the card, delete the file first. The A7 III's Wi-Fi is made for
2.4 GHz. If your router shows two names, take the one without "5G"; the Mac and the phone may stay in the other one.
Networks with a sign-in page (hotels, schools) and networks that only speak WPA3 do not work; the camera then opens its own.

## Switch it on

1. Load the pack from the Mac and wait until the camera shows the live view again.
2. Sony's own Wi-Fi functions must be off: **MENU**, third tab (the globe, **Network**), Send to Smartphone and FTP not running.
3. **MENU**, then the last tab **MODS**. It has several pages: the right side of the wheel turns to the next one. Mark
   **Wi-Fi Sync** with the lower side of the wheel and press the **centre button**: its settings page opens.
4. **Mod Status** is marked. Press the centre button: it says ON. Press **MENU** until the live view is back.
5. After a while the box on the screen says where the photos are:

       192.168.1.23:8765  PIN 4711
       12 LEFT

6. On the phone or Mac open a browser and type the first part, here `192.168.1.23:8765`. Type the PIN once.

If the camera opened its own network, the box says `WI-FI A7III-SYNC  PASSWORD 1234567890` above that. Join this network on the
phone or Mac first. The password is a new one each time, and no PIN is needed.

To switch it off: steps 3 and 4; Mod Status says OFF. This also ends a transfer that is running; next time it goes on from there.

## In the browser

- **Save all new** brings everything that has not been saved yet, as one ZIP file. **Choose photos** marks several.
- The menu **JPEG and RAW** decides what is shown and saved on this device; the camera's own setting **Send** decides what is offered at all.
- **iPhone**: saved files land in the app Files, under Downloads. To get a photo into Photos: tap it, press **Full size**, hold your
  finger on it and choose Save to Photos.

## The live picture on the phone: Network, Sony remote

With **Network: Sony remote** the mod does not start any Wi-Fi. It waits for Sony's own **Ctrl w/ Smartphone**, serves the monitor
app in that network, and hands the page's questions to Sony's remote control inside the camera, and nothing else.

1. **MENU**, **MODS**, **Wi-Fi Sync**: **Network: Sony remote**, then **Mod Status: ON**.
2. **MENU**, Network tab, **Ctrl w/ Smartphone: On**, then **Connection**. The camera shows a QR code; the delete button changes it
   into the network's name and password.
3. Phone: join **DIRECT-xxxx:ILCE-7M3** with that password. If the phone says there is no internet, stay in it.
4. Browser: `192.168.122.1:8765/monitor`. The photos are at `192.168.122.1:8765`. No PIN: the network has a password already.

In the other two networks the address `/monitor` opens too, but there is no live picture: Sony's remote control is off then.

**Focus frames:** the app can also ask the mod for what the camera's autofocus works with: focus areas, faces, eyes and the tracked object.
The mod reads them from the camera's memory and never writes there. It looks only when the app asks, and only in firmware 4.04; in any other
case the app works as before, without frames. Not tried on a real camera yet.

## On the Mac

1. Open **Terminal**.
2. Type `~/a7iii-mods/sync-photos.sh` and press Enter.
3. Type the PIN from the camera's screen when it asks.
4. Leave it open. Photos arrive in `Pictures/A7III`, one folder per day. **Ctrl-C** stops it; start it again and it goes on.

`--to FOLDER` another folder, `--only jpeg` or `--only raw`, `--once` stop when everything is there, `--camera ADDRESS` if it does
not find the camera by itself. A file counts as copied only when its size and checksum are right. A different photo with the same
name is kept beside the first one, never over it.

## Settings on its page

| Line | Choices |
|---|---|
| Network | **Saved network** (from WIFISYNC.TXT, otherwise its own) · Own network · Sony remote (see below) |
| Send | **JPEG and RAW** · JPEG only · RAW only |
| Photos | **All on the card** · Last 24 hours · From now on |
| Wi-Fi rests | **Never** · After 5 min idle · After 15 min idle (it wakes with the next photo) |
| Box on the screen | **When it changes** · Always · Never |

A change counts at once. A change of Network restarts the Wi-Fi, which takes a while. WIFISYNC.TXT is read when you switch the mod on.

More lines for WIFISYNC.TXT, all optional: `pin=4711` (always the same PIN, 4 to 8 digits) · `name=my-a7` (then the address
`my-a7.local:8765` works on Macs and iPhones; without it `a7iii.local:8765`) · `own_network=NAME` and `own_password=8 OR MORE LETTERS`
for the camera's own network.

## What the box says

| Box | Meaning |
|---|---|
| `12 LEFT` | so many photos have not been saved anywhere yet |
| `ALL SENT` | everything has been saved once |
| `PAUSED  12 LEFT` | the camera is taking or writing photos or recording; the transfer goes on 1.5 seconds later |
| `NETWORK NOT FOUND, OPENING MY OWN` | name or password in WIFISYNC.TXT is wrong, or the network is not in reach |
| `THE CAMERA USES WI-FI ITSELF: SWITCH IT OFF` | one of Sony's Wi-Fi functions is running |
| `WI-FI DID NOT START` | it tries again after a minute, five times |
| `WI-FI IS STUCK: BATTERY OUT, THEN IN AGAIN` | the driver could not be stopped. Do that before the camera goes to sleep |

If the mod's line says **ERR**, the camera's software is not exactly 4.04, or something else changed it. The mod has touched nothing.

## Limits

- Wi-Fi uses battery and warms the camera. Use "Wi-Fi rests" for a long day.
- The camera sleeps as usual (menu **Power Save Start Time**); the transfer stops then and goes on when the camera wakes. For a
  big transfer set that time to 30 minutes.
- The page is plain http: in a network with strangers, other people could read the traffic. The PIN keeps them off the page; after
  five wrong ones it stays closed for a while. In such places, and in networks without a password, use the camera's own network.
- Videos are not offered, only JPEG and ARW.
- "All sent" is forgotten when the battery comes out. `sync-photos.sh` remembers by itself what it has.
- Except with Network: Sony remote, do not run it together with Sony's Wi-Fi functions (Ctrl w/ Smartphone, Send to Smartphone, FTP).

## What is proven, and how

See `notes/research_wifi.md` in the lab folder for details.

- **Server and page**: `test_core_host.py`, `test_page.py`: the same C code as in the camera, on the Mac, with invented photos.
- **Mac tool**: `tools/wifi/test_sync_photos.py`: broken connections, resume, damaged data, full disk, 3,000 files.
- **Camera part**: `test_wifi_sync_unicorn.py`: the finished file as ARM code with the libraries of 4.04 and a simulated radio.
- **Virtual camera** (Sony's real 4.04 software, no radio chip), `test_in_camera.py`: the page over the camera's own address: ON, PIN, a photo
  from the memory card identical to the card's bytes, a photo taken during a transfer, every setting with the menu keys, box not over menu
  and playback, OFF in the middle of a transfer. The real start of the radio was tried there too: Sony's first four drivers load, the fifth
  (mmcioWrapper) answers with an error because there is no chip (kernel log: `mmcio_mount failed!`), and the mod
  takes everything back and says WI-FI DID NOT START. Sony's own Wi-Fi and address programs accept
  the settings files that the mod writes. It was never ON there for longer than about 155 seconds of the camera's clock; the 5 minutes we ask for are still to be done.
- **Live picture on the phone**: `app/sony/test_sony.py`: the page's code, this server and a pretend Sony camera, 68 checks: picture stream,
  settings, recording, broken streams, pages that disappear. Sony's side is modelled on an a6400; the A7 III's own firmware holds the same
  commands and ports. That the camera lets a program inside it ask Sony's servers has not been seen on a real one.
- **Only the real camera can show**: whether the radio starts, joining your network, the address from your router, speed, reach,
  heat, battery use, and sleep with the driver loaded.

## Build and test

    python3 build_wifi_sync.py                       build/WiFiSync.mod (ziglang, pyelftools; BIONZ_ROOT=lab/ext/bionz_alex, MLV2_ROOT=lab/ext/prism/tools/native_camera/mlv2)
    python3 test_core_host.py                        server, about 20 s
    python3 test_page.py                             page in a hidden Chrome
    python3 test_wifi_sync_unicorn.py                about 15 s; needs the libraries and im.elf of firmware 4.04 (fw404/lib, fw404/lib2, or FW_LIB)
    python3 test_in_camera.py CAMERA                 in the virtual camera (tools/cam.sh), with the small client test_cam_client.c

## Licence

GPL-3.0-only: it is built with helper files of Abet Llacer (`cinema_common`, from github.com/abetllacer/a7iii-mods-private). Parts from WiFiSync under the MIT License (which files, pins and library functions the radio, the card and the sleep of the camera need):

> Copyright (c) 2026 ivica00
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files
> (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge,
> publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do
> so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
> MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
> FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
> WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
