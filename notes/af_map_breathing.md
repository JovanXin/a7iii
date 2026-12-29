# Focus breathing compensation on the A7 III (fw 4.04): can it be done?

28 Dec 2026. Static reading of `fw404/av-cam.bin`, plus Sony's own crop code run in a simulator on the saved memory of the virtual camera, plus the owner's existing clips read on the Mac.
Nothing was built, nothing ran on a camera. **READ** = read in the code (address). **RAN** = simulated or computed (what). **GUESS** = my inference.

## Result

1. **Afterwards on the Mac: yes, and it can start today.** Every normal clip already stores a focus distance for every picture (RAN). Only a per-lens table is missing, and one tripod clip per focal length gives it.
2. **Live: possible in principle, not proven.** Sony's per-frame crop code accepts a new ratio every picture, in steps of about 0.024 %, without a ramp, and keeps the centre (RAN, photo live view memory). That is fine enough.
3. **The lens gives no breathing data that I could find.** The reported focal length does not move with focus (RAN on two clips). So live also needs our own per-lens table.
4. Sony's own zoom commands are too coarse (1 % steps). Live needs a change in the core's code in memory, inside a job that must finish within each frame.
5. Advice: do the Mac version first. It gives the lens table that a live version would need anyway.

## 1. What the lens tells the body

Lens status is decoded at 0x63868224 from tagged pieces of the lens message into a block at **0x6430ea18** (READ).

| Address | Value | Evidence |
|---|---|---|
| 0x6430ea18 u16 | focus position, 0..0x7fff, no unit | READ 0x63868600 |
| 0x6430ea1c u16 | zoom position (used to notice zooming) | READ 0x638686ec, 0x6386b580 |
| 0x6430ea24 u16 | distance code | READ, tag 4 |
| 0x6430ea28 u16 | focal length in 0.1 mm | READ; unit from depth-of-field code 0x635cff70 |
| 0x6430ea2a u16 | nominal focal length, compared with the lens's wide and tele ends | READ 0x63866adc |
| 0x6430ea44, 0x6430ea48 | near end, far end of focus | READ |

- **Focal length does not follow focus.** RAN on Motion Log files: t/motion2/C0002 stayed at exactly 29.0 mm in 973 samples while focus went 1.00 to 3.55 m; t/motion1/C0001 stayed at 33.0 mm in 924 samples (3.29 to 4.26 m).
- Sony relies on that: any change of 0x6430ea28 counts as "the lens is zooming" (READ 0x6386b5a4).
- None of the tags this decoder reads (4, 8, 9, 0xb-0xd, 0x12, 0x40-0x45, 0x47, 0x48) is used as a field-of-view value (READ). A newer lens may send more; this body would not look at it (GUESS).
- `us_FocalLength_*`, `LensAsyncParam_t`, `LensInterpretChunk`, "[LC<-ZPD] SetLensParam": names only, I found no code that uses them. The `DividedInfo*` tables I looked at (focus curve, vignetting, aperture, stabiliser) hold no field-of-view table. 0x643079d0 holds status fields; I did not follow it to the end.
- **How often:** the stored distance often changes in consecutive frames (C0016: 143 of 224 changes were one frame apart), so it is refreshed at about frame rate (RAN).

## 2. Distortion correction in live view and movie

- `MakDistVec` 0x6394c612 runs inside the per-frame job CalcRC 0x635d6230 (READ). It is skipped or neutral in some modes.
- It writes two grids of 11 x 11 values (horizontal, vertical) to **0x640E43C4** and **0x640E44B6** (READ).
- Inputs: picture geometry and 16 coefficients from the lens (0x639669f0). **Focus and zoom position do not go in** (READ). It follows focus only if the lens changes its coefficients.
- The coefficients arrive repeatedly and are averaged over up to 5 messages (READ 0x6389d678).
- Overall magnification does not seem to be part of it (GUESS). The grid could carry a scale, but the crop below is simpler.
- In the saved memory the grids are all zero, so the simulation says nothing about zoom and distortion together.

## 3. Digital zoom: where the crop is made

| Step | Where | Evidence |
|---|---|---|
| Per-frame job "RC_Updt" | 0x63950e8c, from VD_Post 0x63950fce and HS_Main 0x63951780 | READ |
| Settings to input block 0x643582d4 | 0x63960698 | READ |
| Ratio and size | 0x635d6ad8, state 0x643579f4, final ratio +0x24 | READ, RAN |
| **Final crop rectangle** | **0x640E4388**: x, y, w, h (u16), then four 12-bit fractions; written by 0x6395faa8 | READ, RAN |
| Taken over for each picture | EndExp 0x6393eae0 copies it into that picture's own record | READ 0x6393ed02 |
| To the scaler | 0x63939446 joins whole + fraction; 0x63a3d156 puts the fractions in register words | READ |

**RAN** (both routines, saved memory). The stock frame gave exactly the saved rectangle, so the simulation is sound. Zoom was off in the saved state (sync info 0x640e13c4 +0x5d0 = 0); I set it to 1 for these tests.

| Test | Result |
|---|---|
| Sony's command, mode 3, 1.01 / 1.02 / 1.05 | real zoom 1.0078 / 1.0195 / 1.0469, at once, no ramp |
| Fine ratio put in place of the conversion 0x6395f680, mode 3 | 1.00049, 1.00073, 1.05, 1.10 followed at once |
| Base ratio +0x64 changed, mode 0 | same |
| Base ratio +0x64 changed, mode 2 | **no effect** |
| "Direct zoom" value 0x645ff774 +0x7fc | **no effect** in the state I ran |
| Every ratio 1.00 to 1.10 through the last division | largest step 0.0244 %, about 0.5 px at each edge of a 3936 px picture |
| Centre of the crop | unchanged to 0.001 px |

- One exception: 1.00024 left the rectangle at the 1.0 value; steps showed from 1.00049 on. A constant crop above 1 avoids that spot.
- The button zoom ramps in a logarithmic scale with speeds from table 0x6395f6c8 (READ). Mode 3 has no ramp (RAN).
- **AF frames: open.** The AF set-up (0x6393c900) runs before EndExp in the same sequence, and EndExp then gives the face unit the new crop (READ 0x6393ef12). Whether AF frames are one picture behind is not settled.
- **Clear Image Zoom in 4K 24/30p, full frame or Super 35, and what blocks zoom while recording: not found.** CalcRC itself has no recording check that I saw. The switch at sync info +0x5d0 is one real block; I do not know its value in movie mode.

## 4. Stabiliser and other per-frame offsets

- I found no electronic stabiliser crop in the movie path. This body moves the sensor instead.
- "MARBLE" and "tanzaku" are noise reduction (READ 0x6396d898, 0x63997990). "eye_stabi" smooths eye frames (READ 0x63b17ff4).
- Per-frame centre offsets exist as inputs (0x643582d4 +0x34, +0x38, +0x3c, +0x3e, +0x56, +0x58; READ 0x635d7698). They shift the crop and do not scale it.

## 5. Verdict for LIVE

**Best place:** the ratio conversion 0x6395f680. It is a small function, called only from 0x635d6ad8 (two places), and its answer is the ratio in 1/65536. The zoom mode must be 3.
**Second place:** the constant 1.0 at 0x639608e2. Changing one 16-bit half-word (0x639608e4) covers ratios 1.0 to 1.5 (RAN: encoding and result). The zoom mode must be 0.
Writing 0x640E4388 from outside is not reliable: the job rewrites it for every picture and it can be copied at any moment.

| Question | Answer |
|---|---|
| Step size | 0.024 %, well below 0.1 % (RAN) |
| Missing | per-lens table; zoom mode and block in real 4K movie mode; a code hook in the frame job; smoothing |
| Smoothing | needed. Focus position has fine steps, but how noisy it is while recording is not measured |
| Delay | probably one or two frames between focus and crop (GUESS); it shows only in fast pulls |
| Crop cost | constant crop = the lens's largest breathing, e.g. 5 to 10 %. The scaler input is 3936 px wide in 4K 24p and 4096 px in 4K 30p (notes/raw4k.md), so beyond 1.025x and 1.067x the picture is enlarged a little |
| Risk | the job must finish within each frame; a bad value or a late job could break pictures or stop recording (GUESS). AF frames could be slightly off. Digital zoom could not be used at the same time |

## 6. AFTERWARDS on the Mac

**What clips already hold (RAN on 12 clips):** tag 0x8001 in the metadata track, one focus distance per picture, in metres. Steps are about 2.2 %. No focal length tag was found.
**Is that enough?** For a simple 50 mm lens at 1 m, one 2.2 % step is about 0.12 % in scale; for 29 mm about 0.07 % (computed from the thin-lens formula; real lenses differ). So it works if the curve is smoothed over several frames.

**Motion Log does not save focus.** It saves tilt, speeds, sensor place and focal length in whole mm. To add per picture:

| Value | Address | Why |
|---|---|---|
| picture number | 0x6460efaa u16 | match to the clip |
| focus position | 0x6430ea18 u16 | fine steps, best input |
| distance code | 0x6430ea24 u16 | check against the clip's own distance |
| focal length, 0.1 mm | 0x6430ea28 u16 | pick the right curve |
| zoom position | 0x6430ea1c u16 | finer than focal length on zooms |
| near and far end | 0x6430ea44, 0x6430ea48 | scale the position per lens |
| crop rectangle (optional) | 0x640E4388, 16 bytes | shows digital zoom |

**Calibrate a lens:** camera on a tripod, stabiliser off, still scene with detail out to the corners, small aperture. Record one slow full pull near to far and back. Zoom lens: repeat at 4 or 5 focal lengths. Measure the scale of each frame against the far-focus frame, then fit a smooth curve of scale against focus position. The way back shows whether the lens has play.

**Correct a clip:** per frame, read focus, look up the scale S, smooth over time, and enlarge by (largest S in the clip) / S around the picture centre. The crop then stays constant. Do it in the same resampling step as Steady Wide or Wobble Fix, so the picture is resampled once. Cost: the largest breathing in that clip, not of the whole lens.

## Corrections to my own earlier reading
- I first took "base ratio +0x64" as a hook that always works. The simulation shows it does nothing in zoom mode 2.
- I first read the "direct zoom" value as a working direct input. It had no effect in the state I ran.
- I first thought "marble/tanzaku" might be stabiliser strips. It is noise reduction.
- 0x6430ea1c, called L_FOCAL in focus_lab.c, is a zoom position. The focal length is at 0x6430ea28.

## Not settled
Zoom mode and zoom block in a real 4K recording; Clear Image Zoom limits; AF frames with a changing crop; whether the scaler hardware uses all 12 fraction bits; time left in the frame job; other lenses than the ones in the clips; the movie frame path was not simulated for this (saved memory is photo live view).

Scripts (temporary folder): /private/tmp/claude-501/s/685656449983/scratchpad/breath/ (calcrc.py, calc4.py = crop tests; run.py = step size; rtmd.py = distances in clips; fl.py = focal length in Motion Log files).
