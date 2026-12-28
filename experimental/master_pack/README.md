# Master pack: 32 mods

Load it with the app `app/A7 Mods.app` (it checks everything first and shows each step), or with `./load-mod.sh master` in the Terminal. It lives in the camera's memory only: take the battery out and it is gone. One exception: the camera settings that Recipe Lab changes. For the Sony A7 III (ILCE-7M3) with firmware 4.04, nothing else.

- **The 12 mods of the repository** (github.com/abetllacer/a7iii-mods-private, pack of 22 December 2026). Eleven are the author's own files, byte for byte; each of them has run on a real camera. In Cinema HUD one fault is repaired: the red recording frame now goes away after the recording. The same repair has worked on the A7 III of yanispap, who found it (issue 12 of the repository); this build of it has not run on a real camera.
- **20 more mods. All of them are OFF until you switch them on.** Two (Rear LCD 60fps, S-Log3 Ext) were confirmed on a real A7 III by their author. **The others have never run on a real camera.** They worked in simulated tests, most of them also in a virtual camera with Sony's own software.
- **The loader** is a repaired version of the author's: 48 places instead of 16, it leaves the threads that draw the screen alone, and it can no longer put half a change into code that Sony's program is running at that moment. It has not run on a real camera either. `./load-mod.sh v2` loads the author's pack exactly as it was tested, with the author's loader.

After loading, press MENU once and close it: that starts the mods. Cinema HUD, False Color, Fn Tiles and Mods Tab Look are ON then, as in the author's pack. The MODS tab is the last one in the menu. It lists all mods in alphabetical order; the right side of the wheel shows the next page.

How to load, in which order to test and how to use each mod: the guide "Sony A7 III mods: how to use each one", tab "New mods".

## The repository's 12: camera-tested by their author

| Mod | What it does |
|---|---|
| Pro 422 Advanced | 4:2:2 10-bit recording at several frame rates and data rates |
| Cinema HUD | red frame while recording, 14 frame guides, thirds grid |
| Face Track 120p | face tracking at 120p |
| Film Sims 3D | film looks |
| Recipe Lab | picture recipes. **They change normal camera settings (Creative Style, white balance, Picture Effect, DRO), and those stay, even with the battery out. OFF sets factory values: write yours down first** |
| Arri Curves | ARRI Classic or S-Cinetone curve |
| Full Touch Menu | touch in the menus |
| 6K 24p/30p | Full HD made from 6K |
| Mods Tab Look | how the MODS tab looks |
| Open Gate 3:2 | the full sensor in 4K 24p |
| False Color | exposure as colours on the rear screen |
| Fn Tiles | False Color, Guides and Grid in the Fn menu in movie mode |

## 20 more: tested by simulation only, unless it says otherwise

| Mod | What it does |
|---|---|
| Button C1, Button C2, Button C3, Button Trash | gives that camera button a job: next film look, next recipe, False Color, guides, or a mod on and off. First set the button to Not set in Sony's Custom Key menu: `guides/button_keys.md` |
| Frame Lab | frames for other lenses, picture shapes, grids |
| Expo Lab | exposure read-out, shutter angle, histogram |
| Focus Lab | distance, depth of field, one button to infinity, single focus steps |
| Motion Log | records the camera's movement while you film, for Gyroflow (`./motion-gyroflow.sh`) |
| Shot Lab | focus stack, HDR bracket, HDR stack, photo series, bulb timer, focus pull |
| Pre-Capture | photos from before you pressed |
| Multi Shot | 4 photos merged into one JPEG in the camera (12 is experimental) |
| Long Clips | clips longer than 29 min 50 s: up to 1, 2 or 13 hours |
| Wi-Fi Sync | photos to the Mac (`./sync-photos.sh`) or into any phone's browser; also puts the monitor app on a phone, with the camera's own focus frames |
| Rear LCD 60fps | the rear screen shows 60 pictures per second. Confirmed on a real A7 III by its author (AlphaPrism-dev, MIT) |
| S-Log3 Ext | more room at the top of S-Log3. Confirmed on a real A7 III by its author (AlphaPrism-dev, MIT). Not together with Arri Curves or Film Sims 3D |
| Silent Unlock | Picture Profile, Picture Effect, Auto HDR, multi-frame noise reduction and flash also with Silent Shooting (AlphaPrism-dev, MIT) |
| HDMI 4K Info | shooting info, and if you like the face frame, on an HDMI monitor while recording 4K. Idea and places in the code by klauckter |
| Encoder Modes | higher data rates and all-intra where Pro 422 Advanced has none. Values tested by amjadnab on their own A7 III |
| HD OpenGate Probe | test tool: only reads what a Full HD Open Gate would need. Leave it OFF otherwise |
| RAW Probe | test tool: writes a tiny RAW clip (384 x 208). Leave it OFF otherwise |

## If it does not load

If the loader refuses twice (-92 or -96, nothing is changed then), `./load-mod.sh master-old` loads the author's 12 mods, all unchanged, and four of ours with the author's loader (folder `old_loader`).

One pack at a time: take the battery out for 10 seconds before you load another pack over this one.

## Who made the mods

| Maker | What |
|---|---|
| abetllacer | the original pack for the A7 III, with Pro 422 Advanced, Cinema HUD, False Color, Face Track 120p, 6K 24p/30p and Fn Tiles |
| nolan2628 | Film Sims 3D |
| voxivoid | Recipe Lab |
| ivica00 and AlphaPrism-dev | the MODS tab, the loader, Arri Curves, Full Touch Menu and Mods Tab Look |
| azarcoya97 and ivica00 | research and tests for Open Gate 3:2 |
| AlphaPrism-dev | Rear LCD 60fps, S-Log3 Ext and Silent Unlock |
| klauckter | the idea behind HDMI 4K Info |
| amjadnab | the tested values in Encoder Modes |
| yanispap | why the red frame of Cinema HUD stayed on, and the repair |
| ma1co and others | Sony-PMCA-RE, the USB connection to the camera |

## Licence

GPL-3.0, see `LICENSE`; Encoder Modes has additional terms, see `src/encoder_modes/NOTICE`. The three mods by AlphaPrism-dev are MIT. The sources of our mods, of the loader and of the repaired Cinema HUD are in `src`. The sources of the author's mods: github.com/abetllacer/a7iii-mods-private, folder `src`, commit b7ace77.

`BUILD_INFO.txt` and `SHA256SUMS` say exactly which files are inside.
