# The pan switch-off (agent E, 27 Dec 2026, finished)

Marks: [measured] from the six clips, [code] read in the chip's program A, [checked] our copy compared with Sony's code or the recording, [sim] simulated, [guess].
Nothing here was tried on the camera. **No mod was built.**

## 1. Answer
- **Video: no gain worth building.** The switch-off is not the loss it looked like. It triggers after 1.12 deg of turning one way, and by then Sony's 0.30 deg of travel is long used up. Never switching off leaves slightly MORE quick shake in moving shots (96 % against 92 %) and makes the picture creep on after a pan.
- **Photos: there is a real loss, in one case only.** If a photo starts while an axis is switched off, that axis gets no stabilising for the whole exposure. (Corrected 28 Dec: tilt works all the same, from 1 ms into the exposure on; levers.md.) Photos taken while the camera turns could be about 1.5 stops steadier up to 1/60 s [sim]. The price: real panning photos would be spoiled.
- The only setting that reaches it is one bit in page 4 that also picks the pull table in live view. That breaks the narrow rule, so it needs a decision, and first a test on the real camera.

## 2. What Sony does [code]
**Switching off** (0x7d70, 1000 times a second per axis)
- Fine gyro minus a learned rest value (0x112b8). Readings of the same sign are summed (0x112d8). Above 100000 = **1.12 deg one way, at any speed**, the axis is off (0.11 s at 10 deg/s, 1.1 s at 1 deg/s). One reading the other way sets the sum to 0.
- On again at ONE reading the other way, or after 2 s nearly motionless. After 188 deg in one go the rest value is dropped and it waits 2 s.
- The speed rule (0x8168; page 4 +0xee, +0xef) counts only while the rest value is unknown. The rest value is unknown after the chip starts and after such a 188 deg turn, until the camera has been still for 1 s.

**While off:** the size of the gyro path is 0; the place fades at 3.42/s (page 16 +0xae = ff90, in 0x6e4; measured 3.42 to 3.45). **At the end** the path starts again from 0 and the old place stays as an offset that fades at the same speed, so there is no jump.
**Tilt** in video and live view works only while neither axis is off. In photos it works either way: Sony takes the flag down as the exposure starts (agent L, levers.md, 28 Dec).

**Checks**
- Detector copy against Sony's code: several runs of random steps (last one 12,000, both axes), 0 different. Replayed on the six clips: same state 96 to 99.8 % of the time.
- Whole path (t/pan/path.c) with only the gyro as input: recorded flags met with kappa .89 to .99, shares equal to 1 or 2 points, recorded place met with an error of .07 to .27 of its spread. Shake left over from the recorded place and from the model: 11.0/11.1, 14.0/14.0, 20.0/20.2, 18.7/18.8, 13.4/13.6, 23.8/23.9 px.
- **For agent H:** the filter block works in memory order: high-pass, leaky sum, lag, lead, size, notch. Error .17 against .47 with the sum last. The lag filter is real.
- Shares of time off (up/down, left/right, whole clip): C0001 .24 .52, C0002 .27 .74, C0003 .41 .75, C0004 .31 .64, C0020 .14 .04, C0021 .34 .78. My first, lower shares came from a mask that missed switch-offs shorter than 83 ms; one lasts 0.1 to 0.3 s in the middle.

## 3. Video: other values [sim]
At the moment of a switch-off the travel in use is 1.00 of the limit in the middle; 69 to 89 % of the 145 switch-offs come above 0.95. With 500 um it is still 0.75 to 0.89.

Quick shake left, 2 to 10/s, five moving clips together (calm clip in brackets):
| Travel | Sony | angle 2x | angle 5x | off 0.1 s at most | never off |
|---|---|---|---|---|---|
| 0.30 deg | 92 % (88) | 91 (91) | 91 (87) | 96 (88) | 96 (87) |
| 1.5x | 90 (83) | 89 (84) | 88 (81) | 94 (83) | 95 (81) |
| 2x | 89 (81) | 87 (77) | 86 (76) | 93 (80) | 95 (76) |
| 500 um | 88 (79) | 84 (73) | 82 (73) | 91 (79) | 93 (73) |
- Slow sway, 0.5 to 2/s: 97 to 102 % left everywhere. Time at the limit, moving clips: Sony 37 %, angle 5x 63 %, never off 92 % (500 um: 4, 21, 62 %).
- Best case, angle 5x with 500 um: 6 points better than Sony with 500 um. But the angle is a constant in the program (0x7f3e, 0x7f4c). I found no setting or message that reaches it.
- Tilt back on does not change the answer. Even perfect tilt takes 0 to 9 % off the shake at the very corner (11.8 to 11.1 px in C0001, 26.2 to 23.9 in C0021) and less further in.

**A deliberate pan** (33 mm)
| | Sony | never off |
|---|---|---|
| Picture starts to move after | 0.15 to 0.33 s | the same |
| In the pan | briefly faster than the pan when the axis goes off (1.5 deg/s pan: 2.5) | even |
| After the stop | still at once | creeps on 0.1 to 0.3 deg for up to 4 s (25 deg/s: 0.7 deg within 0.1 s), at 500 um up to 0.94 deg |
- Off for 0.1 s at most: jerks all through the pan.
- Only very slow pans gain from never off: at 1.5 deg/s 47 % of the shake left instead of 63 (500 um: 20 instead of 67). From 4 deg/s at 0.30 deg it is worse.
- **Small extra for Steady Range:** with 500 um a 1.5 deg/s pan briefly shows 3.7 deg/s. Run-back 38 instead of 112 (page 16 +0xae, 1.16/s) brings that to 2.3, about Sony's normal behaviour, with the same shake left. The tilt fade (0xff0) reads the same word. Page 16 has never been sent on the real camera.

## 4. Photos
- Sony's own release steps and output routine in our simulator, kinds 1 and 3, first curtain and mechanical: the switched-off axis keeps exactly the same place through the exposure; the other axis works. The state is frozen while exposing. [checked]
- A photo every 40 ms of the moving clips, movement in 24 MP pixels, middle value; sharp = under 2 px [sim, photo path in simple form]:
| Shutter | SteadyShot off | Sony | without the pan rule | sharp: Sony / without | calm clip sharp: Sony / without |
|---|---|---|---|---|---|
| 1/250 | 6.4 | 6.1 | 1.9 | 22 / 51 % | 88 / 100 % |
| 1/125 | 13.7 | 13.0 | 4.0 | 14 / 37 % | 84 / 99 % |
| 1/60 | 29 | 27 | 9.8 | 7 / 16 % | 82 / 87 % |
| 1/30 | 58 | 54 | 28 | 2 / 4 % | 48 / 49 % |
- 81 % of the moments in the moving clips had an axis off. Standing still it does not happen, and there is nothing to gain. How often it happens in the owner's real photos is unknown.

## 5. Bytes and readers [code]
| Byte (stored value) | Read at | Pan logic only? |
|---|---|---|
| page 4 +0x54, 55, 56 (0 0 0) | 0x7e14, 0x7e28, 0x8410 | yes, stillness test |
| page 4 +0xee, ef (2a 04) | 0x7c56, 0x7c6a, 0x8290, 0x82a6; 0x7c7a at start | yes, speed rule |
| page 4 +0x4e, 4f (02 00) | 0x8208 | yes, speed rule |
| page 4 +0x31 bit 5 (byte 24) | 0x8064, 0x8372 | **no:** also picks the live view pull table (0xc392, 0xae92). Bits 2 and 4 belong to other routines (0x5440, 0x59c2) |
| page 4 +0x30 bit 3 (byte 8c) | 0x80d2, 0x8368 | no, same as above; other bits read in five places |
| page 16 +0xae (ff90) | 0x9e6, 0xa2e, 0xffa, 0xfa8 | no, run-back and tilt fade |
- The pure detector bytes cannot switch the rule off: they do not touch a rest value that is already known, and the 2 s motionless test is fixed in the program. A looser stillness test would take the pan speed for rest and switch the axis off after the stop.
- "+0xee = 0x32, +0xef = 0" from the coordinator is not what the stored copy holds (2a, 04). The real camera's values are not known; they do not matter for the 1.12 deg rule.
- Lever for photos: +0x31 from 24 to 04 and +0xee to ff. With bit 5 cleared, Sony's routine stabilises the exposure even if the pan state is left on (t/pan/photo_bit.py). In video the same change leaves 96 % (Sony 92), at 500 um 94 (88), so it would be for photo mode only.

## 6. Before anyone builds the photo version
1. Test on the real camera, nothing changed: photos at 1/60 s while turning slowly (5 to 10 deg/s) and standing still, with a log of the wanted place during the exposure. It must stand still on the turning axis. If it moves, section 4 is wrong.
2. A decision, because the bit is not a pure detector bit.
3. Risks: panning photos smear the subject (the mod must be off for them), live view pulls more gently, page 4 is the motor page although no motor value would change.

Files, t/pan/: path.c/.py (the path), detector.py, closed.py, pathfit.py, whatif.py, whatif2.py, whatif3.py, check_left.py, pans.py, back.py, older.py, photo_gate.py, photo_seq.py, photo_bit.py, photo_blur.py, px.py, readers.py. Old and wrong, do not use: full.c/.py, chain.c/.py, fit2.py, tilt2.py (its tilt model does not fit the recording).
