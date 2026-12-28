# Multi Shot: 4 or 12 photos merged into one, inside the camera

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

One press takes 4 or 12 photos in a row, and the camera itself merges them into **one JPEG with less noise**. Made for dim rooms and evening streets without a tripod. These are Sony's own "Multi Frame NR" and "Hand-held Twilight", which other Sony cameras have in their menus. The image processor in the A7 III can do both too, only its menus do not offer them.

**It has never run on a real camera.** What has been tried, and how, is listed below.

## How to use it

1. Mode dial on **P, A, S or M**.
2. Drive mode: **Single Shooting** (the self-timer works too).
3. MENU, Camera Settings1, **File Format: JPEG**.
4. MENU, Camera Settings1, **DRO/Auto HDR: Off**. (A new camera has "DRO Auto" there.)
5. Only if you use them: **Picture Profile: Off** and **Picture Effect: Off** (Camera Settings1), **Silent Shooting: Off** (Camera Settings2). A Picture Profile set for video, S-Log for example, counts for photos too.
6. MENU, tab **MODS**, open **Multi Shot**, choose at "Photos per press" (see below), then **Mod Status: ON**. Leave the menu.
7. The box says `MULTI SHOT: 4 PHOTOS IN 1` with an orange stripe: the next press gets merged. The box goes away after 6 seconds and is back as soon as you touch the shutter button.
8. Press the shutter and hold still for as long as the box says `HOLD STILL: TAKING 4 PHOTOS`.
9. When you are done: MODS, **Multi Shot**, **Mod Status: OFF**. The next press takes one normal photo again.

Steps 2 to 5 are needed once; the camera remembers them. The dial positions 1 and 2 work as well, with the settings stored there, so you can keep one of them ready for Multi Shot. If you forget one, nothing goes wrong: the press takes a normal photo and the box says which setting it is.

Your ISO, shutter speed and aperture stay as you set them, for each of the photos.

## Settings

| Photos per press | What it does |
|---|---|
| **4** | Multi Frame NR with 4 photos. On paper that halves the noise. |
| 12 experimental | The same with 12 photos: on paper a bit less than a third of the noise. Takes three times as long, so hold still longer. **Try this last:** in the virtual camera the 12 photos were taken, but the finished picture never came (see "What was tested"). |
| 4 hand-held night | 4 photos, merged the way of Sony's scene "Hand-held Twilight". Which of the two looks better has to be seen on the camera. |

You can change it while the mod is ON.

**For people who move, in dim light:** dial on S, a short time such as 1/250 s, ISO AUTO, and "4 hand-held night". Other Sony cameras have a scene "Anti Motion Blur" for this; in the camera's program it uses the same merging as "Hand-held Twilight", only with a shorter time, so it is not a choice of its own here.

## When it takes a normal photo

The mod only merges when the camera can do it. Otherwise the press takes one normal photo, and the box says why (white stripe):

| The box says | What to do |
|---|---|
| `NORMAL PHOTO: SET FILE FORMAT TO JPEG` | RAW or RAW+JPEG is set. With RAW the camera stops in the middle of the set, so the mod does not start one. |
| `NORMAL PHOTO: SET DRIVE MODE TO SINGLE` | Continuous shooting or bracketing is set. |
| `NORMAL PHOTO: SHUTTER TOO SLOW` | The shutter speed is 1 second or longer. In P and A, where the camera chooses it, the limit is 0.8 s, and merging comes back at 0.5 s. |
| `NORMAL PHOTO: NOT WITH BULB` | Turn the shutter speed away from BULB. |
| `NORMAL PHOTO: TURN DIAL TO P/A/S/M` | The dial is on Auto or SCN. |
| `NORMAL PHOTO: FLASH IS ON` | Switch the flash off. |
| `NORMAL PHOTO: TURN HDR OFF` or `TURN DRO OFF` | Camera Settings1, DRO/Auto HDR: Off. |
| `NORMAL PHOTO: TURN PICTURE PROFILE OFF` | Camera Settings1, Picture Profile: Off. Switch it back on before you film. |
| `NORMAL PHOTO: TURN PICTURE EFFECT OFF` | Camera Settings1, Picture Effect: Off. |
| `NORMAL PHOTO: TURN SILENT SHOOTING OFF` | Camera Settings2, Silent Shooting: Off. |
| `NORMAL PHOTO: SET ISO TO 100 OR MORE` | ISO 50, 64 or 80 is set. ISO AUTO is fine too. |
| `NORMAL PHOTO: INTERVAL SHOOTING IS ON` | Switch interval shooting off. |
| `MULTI SHOT: OFF WHILE SHOT LAB IS ON` | Both use the shutter button. Switch Shot Lab off. |
| `NOT NOW: FOCUS LAB IS RUNNING` (or another mod) | Wait until that mod has finished. |
| `MULTI SHOT: JUST A MOMENT` | You have just changed something. Ready again in under a second. |
| `NORMAL PHOTO: LET GO AND PRESS AGAIN` | The button was already half-way down when you changed something. |
| `NORMAL PHOTO: CAMERA REFUSED` or `CAMERA USES ANOTHER MODE` | The camera does not take the setting. Turn the mode dial there and back. If it stays, please keep the log `multi_shot.log`. |

RAW, HDR, DRO, Picture Profile, Picture Effect, silent shooting, flash and ISO below 100 are on this list because Sony's own rules in the camera never allow them together with Multi Frame NR.

In movie mode the mod does nothing and shows nothing.

## Good to know

- **Nothing is left behind.** The mod changes no stored setting. Power off, a pulled battery or OFF: the camera takes normal photos as before.
- If a merged photo never gets finished (the camera keeps writing and the next press does nothing): Multi Shot OFF, then switch the camera off and on. If it does not switch off, take the battery out for a moment.
- If the camera is still busy when you press OFF, the menu can stand still for up to 6 seconds.
- If the mod's line says **ERR** and `press OFF again`, the camera was too busy to go back to normal photos. Leave the menu, open it again from the shooting screen and press the line once more.
- The mod and **Pre-Capture** never use the same press: Multi Shot needs Single Shooting, Pre-Capture needs Cont. Shooting. While both are ON, Pre-Capture's box asks you to switch Multi Shot off.
- Switch Multi Shot off before you register a face in the menu (not tried together).
- Things that move between the photos can blur or double. How well Sony's merging copes with that is one of the things only a real camera can show.

## What was tested

Never on a real camera. Everything below is a computer running Sony's real firmware 4.04, or tests that run the mod together with Sony's own functions taken from it.

**Virtual camera** (dial on M, 1/250 s, ISO AUTO, JPEG, memory card in), with this build (afterwards only the name of the choice "12 experimental" was changed):

| What | Result |
|---|---|
| ON with DRO on Auto, as it comes from the factory | normal photo, box `NORMAL PHOTO: TURN DRO OFF` |
| DRO off, **4 photos**, twice in a row | 4 exposures each time, merged, one JPEG each on the card (6000 x 4000). The camera itself wrote "Multi Frame NR: on" into the file |
| **4 hand-held night** | 4 exposures, merged, one JPEG on the card |
| **12 photos** | 12 exposures and the live view comes back, but the merging never starts: **no picture on the card in 9 tries**, and the next photo is refused. Sony's own hidden setting for 12 does the same there without this mod (3 tries), so it is not the mod's doing. Whether a real A7 III finishes it is open |
| OFF, then a photo | one exposure, one normal JPEG, Sony's program restored to the byte |
| RAW+JPEG, chosen in the menu | one exposure, both files on the card, right reason in the box |
| Picture Profile, Picture Effect, silent shooting, each switched on by a test command | the camera goes back to normal photos, right reason in the box (no photo taken) |
| Half press, MENU, playback, dial to P, Auto, Movie, 1, 2 and back to M | right box each time, ready again on M after less than a second |
| Shot Lab ON, Pre-Capture ON (no photo taken) | Shot Lab: back to normal photos, box `MULTI SHOT: OFF WHILE SHOT LAB IS ON`, ready again after Shot Lab is OFF. Pre-Capture: Multi Shot stays as it was |

With 4 photos the mod changes a single byte of what the image processor is told. Sony's own multi-shot setting (which the menus hide) changes that same byte, also switches DRO, flash and long exposure noise reduction off, and makes the same kind of file.

The virtual camera has no real sensor and does not really compute the merging, so its pictures say nothing about quality. It also has a weakness here: at its normal speed it often stops before the merging, with Sony's own multi-shot setting too, and then the picture is never finished. The results above come from runs in which it was slowed down. The power switch could not be tried, because its screen stays black afterwards.

**Simulated tests:** 40, all passed. Every setting and every line of the table above, ON and OFF at any moment of a set, a camera that refuses or answers late, Shot Lab and Pre-Capture at the same time, and more than 600 random users whose every photo is checked. Of 38 mistakes built in on purpose, the tests noticed 37; the last one changes nothing in a state a camera can be in.

## Not known yet

Only a real camera can show: how much noise goes away, how moving things and shaky hands come out, whether 12 photos get finished, how long a set takes, and how loud and warm it gets.
