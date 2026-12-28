# Our pack: 25 mods

Load it with `./load-mod.sh lab`. It holds the author's 22 December pack with repaired versions of most of its mods, new mods, and a new loader with room for 48 mods instead of 16. It lives in the camera's memory: take the battery out and it is gone. After loading, Fn Tiles, False Color, Cinema HUD and Mods Tab Look are ON, as in the author's pack; all others are OFF.

The MODS tab now has 5 pages. Press the right side of the wheel for the next page, the left side to go back. The menu opens again where you left it. The centre button switches a mod or opens its settings.

**The new and repaired mods have not run on a real camera yet.** How to use them, and the first test: the guide "Sony A7 III mods: how to use each one", tab "New mods".

| Mod | New or repaired | What it does |
|---|---|---|
| Pre-Capture | new | photos from before you pressed |
| Shot Lab | new | focus stack, HDR bracket, HDR stack, photo series, bulb timer, focus pull |
| Multi Shot | new | 4 photos merged into one JPEG in the camera (12 is experimental) |
| Focus Lab | new | distance, depth of field, one button to infinity, single focus steps |
| Frame Lab | new | frames for other lenses, picture shapes, grids |
| Expo Lab | new | exposure read-out, shutter angle, histogram |
| Motion Log | new | records the camera's movement while you film, for Gyroflow (`./motion-gyroflow.sh`) |
| Long Clips | new | clips longer than 29 min 50 s: up to 1, 2 or 13 hours |
| Wi-Fi Sync | new | photos to the Mac (`./sync-photos.sh`) or into any phone's browser, without cable or app. With Network: Sony remote it also puts the monitor app on a phone |
| RAW Probe | test tool | writes a tiny RAW clip (384 x 208) as proof of what can be reached. Leave it OFF otherwise |
| False Color | 3.0 | S-Log3 in stops, skin only, clipping only, night screen |
| Open Gate 3:2 | repaired | the MODS page now tells the truth when the mod could not be switched on or off. Before, it could say OFF while it was still in |
| 6K 24p/30p | repaired | refuses to switch on over Open Gate or over a Pro 422 setting it would leave half done |
| Pro 422 Advanced, Face Track 120p | repaired | ON and OFF on the MODS page are true |
| Film Sims 3D | repaired | no restart when another colour mod is on, Sony's Picture Effect keeps working, the banner disappears completely, no longer eats memory with every use |
| Recipe Lab | repaired | as Film Sims 3D |
| Arri Curves | repaired | ARRI Classic or S-Cinetone curve for a Picture Profile with S-Log3; refuses to switch on over another colour mod |
| Cinema HUD | repaired | the red recording frame goes away after the recording |
| Fn Tiles | repaired | ON is true |
| Rear LCD 60fps | added | the author's own mod: the rear screen shows 60 pictures per second. Confirmed on a real A7 III by its author |
| S-Log3 Ext | added | the author's own mod: more room at the top of S-Log3. Confirmed on a real A7 III by its author. Not together with Arri Curves or Film Sims 3D |
| Silent Unlock | added | Picture Profile, Picture Effect, Auto HDR, multi-frame noise reduction and flash also with Silent Shooting |
| Full Touch Menu, Mods Tab Look | as before | the author's own files |

**The loader.** The author's version has 16 places and can leave the camera's screen frozen after a load, until the battery is out. Ours has 48 places and leaves the screen's own threads alone. If it ever refuses twice (-92 or -96, nothing is changed then), `./load-mod.sh lab-old` loads 16 of the mods with the author's loader (folder `old_loader`).

**The monitor app** for Mac, iPad and phone is in `../../app`. By cable it needs no mods.

**One pack at a time:** take the battery out for 10 seconds before you load another pack over this one.

`BUILD_INFO.txt` and `SHA256SUMS` say exactly which files are inside.
