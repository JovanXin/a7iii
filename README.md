# Sony A7 III mods

New features for the Sony A7 III (ILCE-7M3), firmware 4.04: RAW video, stronger stabilisation, eye AF in video and more. The mods load over USB into the camera's memory. Nothing is flashed, and taking the battery out removes them.

> [!WARNING]
> Experimental and unofficial, with no connection to Sony. It can freeze the camera or lose footage. Use it on firmware 4.04 only, with cards that hold nothing important, and at your own risk.

## Headline features

| Feature | What you get | How far it is |
|---|---|---|
| **RAW video** | RAW frames saved beside your normal clip, started and stopped with the red button | **Filmed on a real camera** with the first build: 1,005 frames in three films, up to 32 s, none lost. The build in the current pack is newer and has only been simulated |
| **Stronger stabilisation (IBIS)** | The sensor may move up to twice as far as Sony allows, or to its maximum | **Run on a real camera:** at 2x, a walking clip was about a third steadier than Sony's setting. One comparison, so not a proof |
| **Gyro recording** | Camera movement logged up to 667 times a second on three axes, for Gyroflow | **Recorded on a real camera** |
| **Pre-Capture** | Photos from just before you pressed the shutter | **Saves photos on a real camera.** A screen that went black and some photos that would not play back are fixed in simulation only |
| **Eye AF in video** | Focus aims at one eye instead of the middle of the face, with a box on the eye | Simulated only. Not yet confirmed on a real face |

"Simulated" means Sony's own firmware running in a virtual camera, or parts of it in a test program. Neither has a lens or a real sensor.

### RAW video
The A7 III has no RAW video setting, but its main chip has a second picture output that Sony uses for photos. RAW Film asks for that output on every movie frame and writes it to both memory cards at once. A Mac tool turns the result into CinemaDNG, which DaVinci Resolve opens as one clip.

There are two formats, both Sony's own compressed RAW:

| | Compact (default) | Normal |
|---|---|---|
| Tones | read from the sensor at 12 bits, stored in 10 with the finest steps in the shadows | 12-bit steps |
| 4K 24p, Super 35 | until the cards are full (filmed: 32 s) | 2 s (filmed: 2 s) |
| 4K 30p, Super 35 | 15 to 25 s | 1.4 s |
| 4K 24p, full frame | 1.5 s | under 1 s |
| HD 24p and 30p, full frame | until the cards are full | until the cards are full |

Only the two entries marked "filmed" were tested on the camera, with the first build. The rest is calculated for the current one, with a normal clip at 60M recording beside it and for cards that wrote about 120 MB/s together. Compact 4K 24p takes about 6.8 GB a minute.

**Do not use RAW in HD 50p or 60p with the current pack, because it could freeze the camera.** Turn Open Gate 3:2 off first.

More: [how it works in plain words](notes/how_raw_video_works.md), [technical guide](notes/RAW_VIDEO_README.md), [source](dev/src/raw_film_next), [Mac converter](tools/rawvideo/rawfilm.py)

### Stronger stabilisation
Steady Wide raises the limit on how far the sensor may move, separately for video and photos: 1.5x, 2x or maximum. 2x did best in the walking test, and maximum was no better. Wobble Fix is a separate experiment against a sensor wobble seen in some clips. It runs on the camera, but whether it cures the wobble is still open.

More: [how the stabiliser works](notes/how_ibis_works.md), [Steady Wide](dev/src/steady_wide), [Wobble Fix](dev/src/wobble_fix)

### Eye AF in video
Video Eye AF uses the camera's own face and eye finder. You choose the nearer, left or right eye, and a normal or small focus area.

More: [Video Eye AF](dev/src/video_eye), [how the A7 III's autofocus works, with 16 ideas for it](notes/af_ideas.md)

## Also in the pack
The current pack has 38 mods. These are by other people and were tested on real cameras by their makers:

- **Open Gate 3:2:** the full sensor height in 4K 24p
- **Pro 422 Advanced:** 4:2:2 recording at up to 200 Mbps
- **Film Sims 3D and Recipe Lab:** film looks and colour recipes. Recipe Lab changes normal camera settings, and those stay after the battery is out
- **False Color, Cinema HUD, Face Track 120p and 6K-oversampled HD**

These are ours, and have only been simulated so far:

- **Shot Lab:** focus stacks, HDR brackets, bulb timer and focus pulls
- **Multi Shot:** four photos merged into one in the camera
- **Focus Lab, Expo Lab and Frame Lab:** focus distance, exposure read-outs and frame guides
- **Long Clips:** recording past the 29-minute limit
- **Button C1, C2, C3 and Trash:** give a button a mod job, such as the next film look
- **Wi-Fi Sync:** photos to a computer or a phone browser

### A7 Monitor
A Mac app that shows the camera's live picture with a waveform, false colour, peaking and LUTs, plus the camera's settings.

![A7 Monitor in demo mode: live picture, waveform and camera settings](app/page/shots/10_desktop.png)

*Demo picture, not camera footage.*

## Install
You need a Mac, a USB cable, a battery at least half full and an A7 III on firmware 4.04.

1. Get the packs, which are on the `mods` branch:

   ```bash
   git clone -b mods https://github.com/JovanXin/a7iii.git ~/a7iii-mods
   ```

2. Follow [the steps in the pack's README](https://github.com/JovanXin/a7iii/tree/mods/experimental/video_eye_2#first-test-10-minutes) to prepare the camera. They include a full battery reset, so don't skip them.

3. Load the pack. It asks for your Mac password and a YES, and must end with `INSTALLED`:

   ```bash
   ~/a7iii-mods/experimental/video_eye_2/load.sh
   ```

4. Unplug the cable, then open and close MENU once. The mods are in the new **MODS** tab, and ours start switched off.

**To remove everything:** switch the camera off, take the battery out, turn the power switch on for 5 seconds, then off, and wait 10 seconds. The packs `raw_film_1` and `video_eye_1` have known faults, so don't load them.

## What is where

| Place | Contents |
|---|---|
| [`dev/src`](dev/src) | source, build script and tests of each mod |
| [`tools`](tools) | RAW converter, Gyroflow converter, firmware tools |
| [`app`](app) | A7 Monitor and A7 Mods |
| [`notes`](notes) | how the camera works, and what was tested |
| [`mods` branch](https://github.com/JovanXin/a7iii/tree/mods) | packs that are ready to load |

Sony's firmware is not included. [REBUILD.md](REBUILD.md) explains how to make the virtual camera from Sony's own update file.

## Credits
This builds on the work of others:

- **[abetllacer](https://github.com/abetllacer/a7iii-mods-private):** the original A7 III pack, with Pro 422 Advanced, Cinema HUD, False Color, Face Track 120p, 6K and Fn Tiles
- **ivica00 and AlphaPrism-dev:** the MODS tab and loader, Arri Curves, touch menu, Rear LCD 60fps, S-Log3 Ext and Silent Unlock
- **nolan2628:** Film Sims 3D
- **voxivoid:** Recipe Lab
- **azarcoya97 and ivica00:** research and tests for Open Gate
- **klauckter, amjadnab and yanispap:** the idea behind HDMI 4K Info, the Encoder Modes values and the Cinema HUD repair
- **ma1co and others:** Sony-PMCA-RE, the USB connection to the camera

## Licence
The packs are GPL-3.0, with some parts under MIT. The licence texts are in [`dev/LICENSES`](dev/LICENSES), and [Encoder Modes](dev/src/encoder_modes) has additional terms.
