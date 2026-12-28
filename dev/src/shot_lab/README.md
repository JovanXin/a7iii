# Shot Lab: one press, a whole set of photos

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

**It has never run on a real camera.** Everything below was tried in simulated tests and in a virtual camera that has no lens, no light and no memory card. What only your camera can show is listed at the end.

## Before you start (every mode)

1. MENU, tab **MODS**, open **Shot Lab**.
2. Set **Mode** and the other settings, then **Mod Status: ON**. Leave the menu and press the shutter **half-way**: a box at the bottom of the picture tells you what the next press will do.
3. Drive mode **Single Shooting**.
4. Put the camera on a tripod. For a focus stack also switch the lens to **AF** (a lens whose own switch is on MF cannot be moved).

To stop a running set: press the shutter button half-way, or MENU. Turning the mode dial or switching the camera off stops it too. Your focus mode, your focus position and your exposure are put back at the end.

Two exceptions:
- After the power switch or **Mod Status: OFF** in the middle of a focus stack, the lens stays where it was at that moment.
- If you turn the dial away from **M** in the middle of an HDR set, your shutter speed can only come back on M. The box says so at the next half press. Turn to M once **before** you switch the mod off.

## Focus stack

1. Mode **Focus stack**, Shots **9**, Focus step **2**, Steps per shot **1**, Direction **Farther**.
2. Focus on the **closest** point that must be sharp.
3. Press the shutter once. The first photo is yours, the mod takes the rest and moves focus between them.
4. The box counts `FOCUS STACK 3/9` and ends with `DONE 9`.
5. On the Mac: `./stack-photos.sh`.

- **Gaps between the sharp zones?** Use a smaller focus step. **Barely any difference between photos?** Use a bigger one, or more steps per shot.
- **Both ways** starts in the middle: half of the photos closer, half farther.
- **No limit** goes on until the lens reaches its end (or 999 photos). It always goes one way: with **Both ways** it goes farther.
- **Both ways** close to an end of the lens: the photos beyond that end all look the same. Use **Farther** or **Closer** there.
- **1 per press** moves focus after every photo that you take yourself, or that Sony's Interval Shooting takes. MENU ends it and brings focus back.

## HDR bracket

1. Mode dial on **P, A, S or M**. Mode **HDR bracket**, Shots **5**, HDR step **2 EV**.
2. Press the shutter once. You get your own exposure, then darker and brighter in turns: 0, −2, +2, −4, +4 EV.

- In **P, A, S** and in **M with ISO AUTO** the mod uses exposure compensation, up to 5 EV each way.
- In **M with a fixed ISO** it turns the shutter speed, from 1/8000 s to 30 s.
- When the camera can go no further, the set ends early: `DONE 4 OF 5 - NO MORE RANGE`.
- At most 9 photos. Sony's own bracketing does 5 × 3 EV or 9 × 1 EV; this one adds 9 × 2 EV and needs no drive mode.

## HDR stack

As the focus stack, with three exposures (0, −, +) at every focus position. Shots is the number of positions, so 5 means 15 photos.

## Photo series

The same photo again and again, with the exposure held: for noise averages, a "live ND" look, star trails, or sharper hand-held photos on the Mac. Pause before shot sets the time in between.

## Bulb timer

1. Mode dial on **M**, shutter speed on **BULB** (one click past 30 s).
2. Mode **Bulb timer**, Bulb min **4**.
3. Hold the shutter **half-way for 2 seconds** and let go. The exposure starts a second later and ends by itself. The box counts down. A full press or MENU ends it early.

## Focus pull (movie)

1. Mode dial on **Movie**. Mode **Focus pull**, pull sec **4**.
2. Focus on A, press the **trash button**. Focus on B, press it again.
3. Each further press runs from one point to the other in that time. Hold the button for a second to forget both points.

## Settings

| Setting | Choices | Used by |
|---|---|---|
| Mode | Focus stack, HDR bracket, HDR stack, Photo series, Bulb timer, Focus pull | |
| Shots | 1 per press, 3, 5, 9, 20, No limit | all but bulb and pull; "1 per press" exists for the focus stack only, other modes take 3 |
| Focus step | 1 (finest) to 6 (widest) | focus stack, HDR stack |
| Steps per shot | 1, 2, 3, 4, 6, 10 | focus stack, HDR stack |
| Direction | Farther, Closer, Both ways | focus stack, HDR stack |
| HDR step | 1, 2, 3 EV | HDR bracket, HDR stack |
| Pause before shot | None, 1, 2, 5, 10, 30 s | stacks and series |
| Bulb min / pull sec | 1, 2, 4, 8, 15, 30 | bulb (minutes), pull (seconds) |

## What the box can say

| Text | What to do |
|---|---|
| CANNOT MOVE FOCUS: SET LENS SWITCH TO AF | The lens's own AF/MF switch is on MF |
| HDR NEEDS THE DIAL ON P/A/S/M | Auto, SCN and S&Q set the exposure themselves |
| HDR DOES NOT WORK WITH BULB | Choose a shutter speed |
| HDR: CAMERA KEEPS ITS EXPOSURE | The camera did not follow; the set ended, nothing was changed |
| TURN TO M ONCE: SHUTTER SPEED GOES BACK | You turned the dial away from M during an HDR set |
| CHECK YOUR EXPOSURE SETTING | The mod could not put it back yet. It tries again about two seconds after each half press; look at the shutter speed or compensation yourself. HDR starts no new set until it is right; a focus stack or a series does start, with the setting as it is |
| NOT NOW: FOCUS LAB IS RUNNING (or MULTI SHOT, PRE-CAPTURE) | Another mod is moving the lens or taking photos. Wait until it is done, or switch it off, and press again |
| FOCUS IS NOT BACK AT ITS START | The camera refused the last focus steps (for example because you opened playback). Focus again as usual |
| FOCUS REFUSED AT n - CODE c | The camera did not take a focus step for more than 3 seconds. The n photos so far are fine; start again. The code is for the log |
| END OF FOCUS AT n | The lens is at its end (closest distance or infinity). The set is complete up to there |
| STOPPED AT n | You ended the set with a half press, MENU, the mode dial or the power switch |
| THE CAMERA TOOK NO PICTURE | Bulb: the exposure did not start. Press again |
| SET SHUTTER SPEED TO BULB | The bulb timer needs the dial on M and the shutter speed on BULB |
| FOCUS PULL NOT AVAILABLE HERE | Focus pull works in movie mode only, with a lens that focuses by motor |
| CAMERA IS STILL IN MF: SET IT TO AF | The same for the focus mode |
| NO PICTURE AT n | The camera took no photo although the mod waited long enough (card full, buffer stuck) |

## How it was tested

- **Simulated tests:** `tools/sltest.sh` in the lab folder. They run the finished mod against a simulated camera with a lens, exposure, buttons, a slow screen and lost commands.
- **Virtual camera (Sony's real 4.04 software):** see the table.

| Tried | Result |
|---|---|
| HDR 5 × 2 EV, 5 × 3 EV and 9 × 1 EV in M with a fixed ISO, by the shutter speed | 4 of 4 sets complete with the finished version, exposure back every time |
| HDR 5 × 2 EV in S and A, by compensation | complete, exposure back |
| HDR 9 × 2 EV in S | 7 photos, because compensation ends at 5 EV each way; exposure back |
| HDR stack, 3 positions × 3 exposures, Both ways | 9 of 9 photos |
| Series of 5 (also with the camera on continuous drive) and of 20 | complete |
| Half press, MENU, or the power switch in the middle of an HDR set | the set ended after 3 photos, exposure back (after the power switch: once the camera was on again) |
| Focus pull | the camera accepted the commands; nothing can move there without a lens |

**Only your camera can show:** whether focus really moves and which way is "farther", how big the steps are with your lens, the timing with RAW + JPEG, the bulb timer, the focus pull, and how the finished photos look.
