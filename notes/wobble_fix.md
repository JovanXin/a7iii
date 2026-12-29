# The sensor wobble: result, 28 Dec 2026
Session "Fix the A7 III sensor wobble". Scripts: `t/wobfix/` (run from `~/a7iii-lab`: `nice -n 15 re_venv/bin/python -B t/wobfix/X.py`). Chip side: `notes/wobble.md`.
Marks: [MEASURED] in the owner's clips, [CODE] read in or run from Sony's program, [CALC] model, [SIM] simulator or virtual camera.

## Where it stands
- **Cause: NOT proven.** What the wobble looks like is well measured, and what it is not is mostly settled (below).
- **A setting that should stop it whatever the exact cause: six bytes in the gain set that Sony uses for stabilising.** Passed every comparison with the motors 30 % stronger and weaker. [CALC only]
- **Mod "Wobble Fix" built** (`dev/src/wobble_fix`, default OFF, Motors: Sony): shows the wobble as a live number, changes the six bytes only if the owner picks Calm. 25 tests pass [SIM], also in the virtual camera, where Sony's own program did all the sending [SIM].
- **Pack: `~/a7iii-mods/experimental/wobble_test`** = `raw_test_2` unchanged + Wobble Fix (36 mods). README there has the owner's steps. Another base: `t/wobfix/make_pack.py BASE OUT`.
- **Nothing of it has run on the real camera.** Page 19 of the settings has never been changed there by any mod (pages 4 and 5 have). The owner decides about loading it: it changes motor values.

## The wobble [MEASURED]
- Only in C0001 and C0002, both from one power-on. A rocking motion of 20.6 to 23/s about a point 9 to 10.5 mm from the centre: motor 1's side 28 to 68 um, motor 2's side 16 to 20 um the other way. Slower as it grows (24.4/s when small, 20.2/s when large).
- Only while the sensor is above its centre (from about 3 um below it), bigger the higher. Calm clips have the same rocking as a small, dying swing at 28 to 30/s, .5 to .7 um.
- Sony's own wobble detector (chip 0xa7f0, packet id 7) had already fired at 23.8/s in that power-on before either clip; in the calm clips never.

## What it is not
- Not commanded, not another gain set, not the motor protection (code 0 in all clips), not the direction of gravity, not wrong place sensors (pictures against packets: scale .98 to 1.00).
- Not simply weaker motors: the sensor would then drop 23 to 30 um at every upward crossing of the centre; the clips show +9 and +2.7 um, as the calm ones do (`sag.py`).
- Not bumps in the ball tracks alone (4 to 14 um in the model) and not one single contact.
- **In the wobble all three motors act as if at 41 to 45 % for quick movements only.** With that above the centre, the model swings 51 um at 21/s; measured 69 at 22 (C0001) and 63 at 21.5 (C0002). What does that in the camera (a springy or loosely seated part, a mechanical push that depends on place and power-on) is OPEN.
- Friction with the strong integral, the first idea: friction calms the model, it does not start the swing.

## Why Sony's set is open to it [CALC]
The stabilising set (set 2) has a very strong integral (20 22 15). Growth of the rocking in 1/s, worst of four fitted bodies, motors at .35 / .43 / .5 / .7 / 1: set 2 **+17 / +15 / +12 / +4** / -14; six bytes -24 / -32 / -39 / -64 / -65; Sony's set 1 -37 / -49 / -60 / -100 / -235.
368 made-up springy parts in which set 2 swings: calm in all 368 with the integral at 6 6 4 or with set 1; 10 11 8 still swings in 168, set 0 in 198.

## The setting: page 19, bytes 0xdb to 0xe0, `14 16 0f 0a 08 06` -> `06 06 04 0e 0e 0a`
Integral 20 22 15 -> 6 6 4, forward term 10 8 6 -> 14 14 10. Strength, damping, clips, sets 0, 1 and 3, and Sony's choice of set stay.
Largest swing | smear within 1/60, 1/32, 1/15, 1/8, 1/4 s, um (a pixel is 5.9; six clips, bodies A to D; `final3.py`):

| Case | Sony | integral 6 6 4 only | **six bytes** |
|---|---|---|---|
| normal | 6.0; 2.01 2.83 3.42 3.57 3.63 | 4.9; 1.86 2.95 4.60 5.20 5.38 | 3.7; 1.34 2.10 3.26 3.69 3.82 |
| motors x .43 above the centre | 51.9; 8.65 12.93 16.21 17.56 18.24 | 13.2; 5.04 7.90 14.03 19.07 23.05 | 13.2; 4.88 7.64 13.67 18.76 22.84 |
| motors x .43 everywhere | 54.3; 10.95 16.36 18.35 18.71 18.82 | 10.8; 2.96 4.58 6.78 7.48 7.72 | 9.7; 2.49 3.81 5.49 6.02 6.21 |
| motors x 1.3 | 3.9; 1.68 2.40 3.00 3.16 3.22 | 4.3; 1.72 2.74 4.34 4.93 5.10 | 3.0; 1.19 1.89 2.99 3.41 3.53 |
| friction .03 g | 5.5; 2.24 3.25 4.14 4.35 4.42 | 5.2; 2.26 3.63 5.96 6.92 7.18 | 3.9; 1.76 2.83 4.66 5.43 5.65 |
| friction .10 g | 6.9; 3.07 4.58 6.21 6.58 6.70 | 6.0; 3.12 5.10 8.79 10.71 11.28 | 5.2; 2.71 4.42 7.64 9.35 9.86 |

- **Price:** slow movement is followed a little less tightly: from 1/15 s on the same or somewhat worse than Sony, up to 1.5 times with friction. Lifting the sensor from its lower stop takes 46 to 114 ms instead of 21 to 43, without overshoot.
- **Buzz reserve unchanged:** motors x 1.63 / 1.88 / 1.16 / 2.00 until it buzzes (Sony 1.65 / 1.91 / 1.19 / 2.03). Vibration of 100 to 140/s passes 1.2 to 1.3 times stronger than now, 10 to 50/s weaker.
- **Sony's set 1 for everything (one byte) was dropped:** buzzes at x 1.15 in one body, x 1.4 in the others.
- **How far to trust it:** good for comparing settings. The error measured in calm clips is 1.4 to 1.7 times the model's.

## How a setting reaches the chip [CODE, run]
- Camera core: list of copies 0x646fb9f4, list of what was sent 0x646fba50. Page 5: copy 0x6467ff57, sent 0x6467fa57. Page 19: copy 0x64680257, sent 0x6467f257. Sony's program 0x6386d6fc runs once per picture, from page 0x64751290 and offset 0x6475128e on: the first four bytes that differ go out. At rest: page 22, offset 0xffff.
- Chip receiver 0x8eaa: pages 2 and 5 -> 0x13200, 19 -> 0x13400, 1 and 4 -> 0x13100, 3 and 6 -> 0x13500, 15 and 16 -> 0x13300 (an earlier note had the last two swapped).
- **New bytes of a running set do nothing until the set number changes** (0x9486 compares with 0x12145). Page 5 byte 0x7f: 0x11 forces set 1, 0 = Sony's choice. So: force set 1, change set 2's bytes, let go. Set 1 runs for about 0.2 s. No jolt in the model (`switch.py`).
- Who uses set 2: everything up to 500 mm, photos included. Above that set 0, and back to set 2 at 450 mm or less (corrected 28 Dec, 15:15; it said 80 mm). The jump to the centre uses set 1. The camera uses none of the six bytes itself.
- Each start of the chip gets the camera's copies of pages 4, 5, 16, 19 and 6, so a restart never leaves half a change. After the power switch (the mods stay) the chip starts with whatever the copies hold. Only the battery puts Sony's copies back if the mod could not.

## The live number [MEASURED in the clips, `meter4.py`]
Real minus wanted turn, once per picture; filter `(e - x5 - 4(x0 - x4) + 5(x1 - x3)) / 6`, root of the mean over 64 pictures, as pixels at the corner of a 24 MP photo. Median / most: C0001 7.5 / 19.8, C0002 10.0 / 14.6; calm C0003 1.6 / 2.8, C0004 .95 / 1.5, C0020 .5 / 1.25, C0021 1.7 / 2.4. **Under 3 = normal, over 5 = the wobble.** (`meter.py`, `meter2.py`, `meter3.py` are wrong: they averaged neighbouring packets and lost 60 % of the swing.)
Buzz guard: more than 7 um from one quarter picture to the next for about 2 s; the real clips reach 2.4 (`buzzmeter2.py`).

## The mod's way, and its tests
- REST -> FORCE (page 5 told) -> NUMBERS (page 19 told) -> FREE (page 5 told) -> PARK -> REST, each step only after the bytes have gone out and camera and chip have talked three times more. The lists are cut before pages 6 and 20 meanwhile, so nothing else goes out. 0.36 to 0.55 s in the virtual camera.
- It refuses on any byte it does not know, waits while Motion Log's fast record has the sender, never changes to Calm in a recording or with a finger on the shutter, and goes back by itself on a buzz or a motor-protection code.
- OFF from the menu worked in the virtual camera (the exchange goes on there while the menu is open). If it does not on the real camera, the page says "leave the menu" and the mod finishes the job at the live picture.
- `test_wobble_fix_unicorn.py`: the finished mod under the real loader, Sony's real sender, the chip's real receiver and set loading, packets of the six clips. Also with the real Motion Log beside it, starting and stopping at any moment.
- **Virtual camera, 28 Dec 12:15 to 12:45, the final build (sha256 f556348919b46af7) in the pack itself:** ON, live number from C0001's packets, Calm, OFF from the menu while Calm, in photo and in video mode. After OFF the settings pages 5 and 19, both lists and the sender's place are byte for byte as before; the other bytes that differ there change by themselves with the mod off. No faults. `vc.py`, `player/` (a stand-in that only delivers the clips' packets: the virtual camera has no chip, but Sony's sender does run in it). The number stays high there with Calm, because the packets are a recording.
- Its clock stood still twice for 20 to 30 s; the first time the mod had never been on. The Mac had swapped it out.
- Not tried: Wobble Fix together with Photo Motion, Steady Wide or RAW Test; a real recording in the virtual camera.

## Left open
1. The cause. Clips or photos from one power-on with the wobble, once with Sony's and once with the calm bytes, would settle whether the integral feeds it.
2. Whether page 19 arrives on the real chip. The number must fall within a second of choosing Calm; if it stays high with CALM in the line, it did not arrive, or the model is wrong.
3. If Calm helps but is not enough: forward term 17 17 12 (bytes 0xde to 0xe0 = `11 11 0c`) follows still better in the model, with more of the 100 to 140/s vibration.
4. Others' files: `wobble.md`, `gains.py`, `margin.py` use 1.0 = 62.5 um; right is 1.0 = 4096 steps = 750 um. `force.py` cannot be used.

## 28 Dec, about 15:00: the owner wants to try it; the guide was corrected first
- MOST is not reset by the power switch: only a change of Motors (or mod OFF, ON) starts it from zero (`wobble_fix.c`, `kit_step` and stage PARK). A knock or the sensor's own start-up can push it up, and it then stays up. So while searching, the guide now goes by the FIRST number (the last second); MOST only counts after a change of Motors.
- The log is not affected: its line every ten seconds has its own maximum. When the log is here, use those lines, not the MOST numbers read off the screen.
- Only the guide changed (`README.md` here and in the pack, `t/wobfix/guide_edit.py`, `make_pack.py`; old texts in `t/wobfix/old/`). The mod and the pack's files are the tested ones (f556348919b46af7, 0203ad282bf06e6c).
- Idea for a next build: also reset MOST after a break of more than two seconds in the packets.
- **28 Dec, 14:57: the owner loaded the pack `wobble_test` into the real camera: INSTALLED**, settings files unchanged (`~/a7iii-mods/camera_logs/load_20261228_145737`). It took the place of `raw_test_2`; RAW Test is in this pack too, unchanged. Wobble Fix is still OFF there; no reading from the real camera yet.

## 28 Dec, 15:00: first test on the real camera [CAM, owner's words and photos]
- Owner: MOST never above about 1 px, with Sony and with Calm, tilting up and down; only shaking the camera pushed it up. **So that start had no wobble, and Calm's effect on the wobble is still untested on a camera.** No buzz mentioned (not asked yet). Log not fetched yet.
- Photos: Tamron 28-75 at 75 mm, APS-C crop, 1/30 s, f/2.8, ISO 1000, tree in a room, bursts: DSC09718-23 (6, before), 09724-33 (Sony), 09734-43 (Calm, 12 s later). Copy: `t/wobfix/photos_1228` (607 MB, the originals stay on the card "Untitled").
- `tools/steady_score`: median blur Sony 2.6, Calm 2.1 px of the 6000 across; sharp 2 of 10 and 3 of 10 (three of Calm's under 1 px, none of Sony's). Swapping labels gives this by chance in 6 of 100 cases if every photo counted by itself; but it is ONE burst each, one hold each. **A hint for Calm, no proof.** (`photos_stat.py`)
- All 26: 5 sharp, 20 slightly soft, 1 blurred, without any wobble. At 75 mm and 1/30 s the rest of the hand's movement is enough to explain soft photos.
- (The contradiction about the focal length limit is settled below: 450/500 mm.)
- The wobble was only ever measured in VIDEO (1080p 60p), in one of three power-ons. Next search: dial on movie, several starts.
- (Card warning withdrawn by the owner, see below.)

## 28 Dec, 15:07: the log of that test (`~/a7iii-mods/camera_logs/logs_20261228_150656`) [CAM]
- **The change of settings works on the real camera:** Calm in, Sony back, Calm in, 0.33 to 0.37 s each; page 19 taken for the first time there. That the CHIP runs the new numbers is not shown directly, only that camera and chip exchanged them.
- **No buzz, no motor protection:** buzz value 0.3 and 1.1 in the lines with Calm (0.2 to 2.3 with Sony), the mod steps in at 7.
- **The test did not look for the wobble properly.** First 30 s (Sony): number 0.1 to 0.3 on average, mean place within 3 um of the centre. The quietest SECOND of any hand-held clip is 0.17 to 0.42, ten-second means 0.6 to 1.6 (`resting.py`). So the sensor was practically still although the owner tilted the camera. Most likely the stabiliser rests in photo mode until half press [GUESS, one half press while tilting shows it]. This takes back "that start had no wobble": only the three bursts (2 to 5 s each) say so.
- Lines with 2.8 and 4.8 at most say "calm", but they CANNOT be given to Calm: a ten-second line runs on across a change of Motors and gets the name of the setting at its end; bursts and shaking fell into them too. Next build: close the line at a change, note photos and the time, say RESTING when the sensor is only held.
- The first six photos (DSC09718-23) may have been taken with either setting.
- The camera was left with Calm active and the mod ON.
- **Focal length limit settled: 450/500 mm, not 80 mm** (`focal.py`, `focal2.py`): 0x118ba goes, smoothed, straight into 0x11400, which shows 528 and 464 in the clips = 33 and 29 mm in 1/16 mm. So set 2, and with it Calm, serves practically every lens. Guide and comment corrected; the mod file is byte for byte the same.
- **Card "Untitled": the owner says there are no lost photos on it (28 Dec, 15:06). It may be used for shooting and tests. Formatting it or deleting anything on it still needs the owner's OK.** Older warnings in RAW_VIDEO_README.md (line 145) and RESUME.md (line 5) are out of date; those files belong to other sessions.

## 28 Dec, about 15:15: search in movie mode [CAM, owner's words]
- "yeah didn't really see anything with the wobbling." Number of starts not known; log not fetched yet. So Calm's effect on the wobble stays untested on a camera. The wobble has been seen in one of at least four sessions.
- Same afternoon the owner tried Steady Wide for the first time (12 photos at 75 mm, 1/15 s, no usable difference): `steady_wide_first_photos.md` in the shared notes folder.

## 28 Dec, 15:19: log of the search in movie mode (`~/a7iii-mods/camera_logs/logs_20261228_151930`) [CAM]
- **Sony's settings in movie mode: two lines, most 0.8 and 1.7, mean 0.5 and 0.8.** In the second the sensor stood 18 um above its centre on average, where the wobble would show: that start was a calm one. Only 20 to 35 s with Sony, so one or two starts; the wobble was in one of three before.
- Calm, two more lines: most 2.2 and 0.9, mean 0.9 and 0.4. Same size as Sony's. Neither better nor worse so far.
- The sensor's mean place is now tens of um off the centre (photo mode without half press: within 3). Fits "the stabiliser rests in photo mode until half press".
- **One spike with Calm: `buzz 21.2`, same line `place -56`.** The mod goes back after three such seconds in a row and did not, so it lasted under about two. Most likely the sensor dropping to its lower stop and being lifted again (power switch or mode dial): `drop.py` gives the place (-50 um) but only 4 to 13 um of buzz, so a jump in the reading at the chip's start must add to it, or it was a short real buzz. NOT settled. Owner asked twice about buzz, none mentioned.
- CORRECTION to the 15:07 section: the mod does not measure while the shutter is fully pressed, so the bursts are in no line at all. The 2.8 and 4.8 come from moving the camera, or from the change itself.
- Wobble Fix was switched OFF before the Steady Wide test.
- Next build (ideas, not started): find the wobble by itself (over 5 for some seconds: clear message on the screen and a log line, so that nobody has to watch); log every start and close the line at a change; leave the first second after a start out of the buzz value; MOST from zero at every start.
- 15:20, Steady Wide at 28 mm, 0.4 s: first hint of a gain (middle blur Sony 7.5, 1.5x 3.4, 2x 4.9, Max 6.9 px; one burst each). Details in `steady_wide_first_photos.md` in the shared notes folder.
- 15:36, a second round of 1.5x against Sony at 30 mm, 0.4 s: a tie. Calculated: the extra room only helps when the camera moves a lot; best setting live view Sony, photos 1.5x. Same notes file. No news on the wobble.
- 15:43, 28 mm, 1 s, standing: 1.5x barely ahead of Sony, all six blurred. Calculated: at 1 s the pull to the centre during the exposure blurs, not the room (`pull1s.py`, same notes file). No news on the wobble.
- 15:50, four walking clips (Steady Wide Max, 2x, OFF, Max; Wobble Fix OFF): no wobble in the pictures, also with the sensor 0.35 mm from the centre. The search was tested with an artificial wobble (2 um found). Steady Wide itself works (2x: a third steadier than Sony while walking, Max no better); Sony's panning switch-off is what limits it. All in `steady_wide_video_test.md` in the shared notes folder.
