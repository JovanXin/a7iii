# AF map: the movie focus controller, A7 III fw 4.04
28 Dec 2026. Read and simulated only. Nothing built, nothing run on a camera, no change below has been tried on one.
READ = code followed at that address. RAN = the real routine 0x63d0d5de run in unicorn with a simple lens. GUESS = not proven.
Code: `fw404/av-cam.bin`. Values come from the lab's copy of the settings memory, not from the real camera. Speed and sensitivity times: see also `af_check_speed.md`.

## Result
1. **No prediction in movie.** The camera follows the newest measurement, so it is always late by its own delays (READ, RAN).
2. **Hunting = contrast AF.** It drives the lens when phase detection gives nothing: subject lost longer than 0.3 / 0.8 / 1.6 s, aperture above about F12, or a small face walking away.
3. **Jumps happen at "release".** While locked, only points close in depth can win. After a release the nearest point wins, or the background if nothing else is left.
4. **The controller reads its tunables every frame**, so a RAM change acts at once (RAN for two bytes and for the pointer change).
5. **Do not write into the tuning area itself:** the camera program can save it. Safe way: a private copy and one changed pointer (section 6, RAN).
6. Best chances: hold the subject longer, less bounce when following, softer starts, phase detection up to F22, steadier focus while zooming (section 8).

## 1. One frame (READ)
0x63803d3c -> 0x637c642c -> movie 0x637cbb04 -> 0x637cb90c -> 0x637d8d68 -> 0x63d0e910 -> **engine 0x63d0d5de** (object 0x640d8b00).
| Step | Where | What |
|---|---|---|
| measurement in | 0x63d0ca78 | newest record from the double buffer 0x642be964 (0x174 bytes each): defocus, lens position at that moment, "locked" |
| filters | 0x63d0cd9a | target = lens position then + defocus. Two versions: median of 5 + low-pass at menu speed, and a straight-line fit over 16 (or 8) samples |
| state | 0x63d0cee4, 0x63844a18 | dead band 0x63844790, state table 0x63e24e0c |
| release or lock | 0x63d0d072, 0x63845180 | six reasons, section 5 |
| lens command | 0x63d0d0d0, 0x637cbb04 | states 4-6: absolute position, no speed (0x637cbc0e). State 3: a step, cut to two thirds in movie (0x637cbbee) |

**Unit of defocus:** 12 x f-number (0x638469e0, READ). Probably micrometres, so 34 at F2.8, about 0.4 of the usual depth of focus (GUESS).
"Locked" means the chosen point is kept. The lens still moves.

| State | What it does | Enters | Leaves |
|---|---|---|---|
| 0-2 | start | AF starts | first result |
| 3 | moves by a share of the defocus; without a defocus, contrast AF drives | nothing valid and not locked; zoom ring turning and 4 measurements after it; small face that must go farther | 2 new measurements in the same direction |
| 4 pull | glides at menu speed | released, valid target | within 2.0 units: counts as reached, locks |
| 5 hold | lens still | locked and inside the dead band | line fit more than 0.5 unit away: 6 |
| 6 follow | goes straight to the line fit, menu speed not used | locked and outside the dead band | back inside: 5; released: 4 |

## 2. How one point is chosen (READ, `MultiSelectMovie` 0x63d14078)
- Kind (0x63d12f9c): AF area, or face window, or tracked object (order: see `af_map_tracking.md`). A face just lost: window x3 for up to 2 s or 3 misses.
- **Not locked: nearest first** (0x63854860). **Locked:** 3x3 points round the last one, then neighbours, 5x5, 7x7.
- Depth zone while locked (0x63854598, table 0x63e25550), in units, + = nearer: Standard -3 to +5, Responsive -4 to +8, locked on -3 to +3. The middle part is tried first. Subject smaller than 1:96: always -3 to +3. Points outside score 0.
- So background can only creep in while locked if it is within 3-4 units: about 25 cm behind a person at 2.5 m with 50 mm F2.8, if the unit is micrometres (GUESS). Farther background wins only after a release.
- Reliability and distance from the centre are computed (0x63855124, 0x63855180) but **not added** to the score (0x63d138ba).
- Kind in use: byte 0x642c3e2e (6 face, 7 object).

## 3. Tunables
A = 0x6461ac26 (property 0x30062, pointer slot 0x64759028). B = 0x646239a6 (property **0x3005d**, slot 0x64756d9c). 0 usually means "use the built-in value".
| Byte | Ships | Reader | Meaning; higher / lower |
|---|---|---|---|
| **A+0x12** | 5 | 0x63844790 | dead band, 0.1 unit. Higher = calmer, but may rest up to that far off |
| **A+0x15** | 0 (16 and 8) | 0x63846128 | samples in the line fit, max 20. Lower = quicker, less bounce, more nervous |
| **A+0x17** | 0 | 0x63844f0c | hold after the subject is lost, x100 ms (built in 300 / 800 / 1600) |
| **A+0x18** | 0 | 0x63844f78 | same while zooming. Built in: no hold at all |
| **A+0x30** | 1 | 0x6384631c | 2 = second-order glide: soft start |
| **A+0x13** | 20 | 0x63844790 | distance where a pull counts as reached, 0.1 unit. The rest is one jump. Lower = softer landing, later lock |
| A+0x14 | 0 | 0x6384631c | glide speed in 0.01 Hz instead of the menu |
| A+0x31 | 2 | 0x6384631c | median on / off (0). Its length, 5, is fixed (0x63d0e7f6) |
| A+0x19, +0x1a | 0 | 0x63844fd4, 0x63845044 | hold while something nearer is in the window / in the coarse data, x100 ms |
| A+0x16 | 0 | 0x638450cc, 0x63845156 | bit 0 = ignore the coarse "nearer" rule, bit 1 = ignore the Wide edge rule |
| A+0x26, +0x0c | 77, 51 | 0x63844e10 | share of the defocus per step in state 3 (of 255), locked / not locked. Higher = tighter while zooming, can swing |
| A+0x0b | 10 | 0x63844790 | dead band while zooming |
| A+0x06 | 0 (48) | 0x638466e4 | face width below which "go farther" is left to contrast AF; 1 = never. Probably of 640 (GUESS) |
| A+0x33, +0x49 | 0, 255 | 0x63846128 | subject size from which the 8-sample fit is used (Responsive 1:64, Standard never) |
| A+0x02 | 0 | 0x63844790, 0x63844b44 | force: 1 holds the lens, 3 raw, 4 glide, 5 fit |
| A+0x1e | 5 | 0x63844dc0 | speed limit handed to contrast AF; its use there was not followed |
| A+0x1d | 0 | 0x63844aec | limits speeding up only when already moving. No soft start (RAN) |
| A+0x03 / +0xff | 1 / 1 | 0x637d8d68 / 0x637cbbcc | new controller on / two-thirds step on |
| **B+0x53** | 0 | 0x63845180 | 1 = never release, 2 = release and choose again |
| B+0x1f, +0x20 | 0, 0 | 0x63854e00 | search round a lost face: x100 ms (2000), misses (3) |
| B+0x19 | 0 | 0x637cba1e | largest lens step per frame while recording (0 = none) |
| B+0x34 | 0 (4) | 0x63844720 | measurements in state 3 after zooming stops |
| B+0x5d | 0 | 0x637cd7ac | not 0 = no per-lens speed cap |
| B+0x54, +0x9a | 0 | 0x63854a04, 0x63845994 | force one point / lens shuttle test: leave alone |
| 0x6462a1ac u16 | 0 (0x1730) | 0x638468bc | **largest aperture code for phase detection**: 0x1730 = F12.07, 0x1900 = F22 (RAN) |

## 4. Hunting and pulsing: causes and what calms them
| Cause | Calmed by |
|---|---|
| No valid defocus (low contrast, dark, subject gone) until release, then contrast AF | A+0x17 = 30-50: held 3000 / 5000 ms instead of 800 (RAN) |
| Same while the zoom ring turns: lock dropped at once | A+0x18 = 8 or more (RAN with 30) |
| Aperture above F12: phase off, contrast only | limit to 0x1900. Quality of the phase data there is unknown |
| Face under 48 wide that moves away: phase drove 0 of 119 frames (RAN) | A+0x06 = 1: phase drove all of them |
| Noisy measurement moves a locked lens | A+0x12 = 8-10 |
| 16-sample fit runs past the target and comes back | A+0x15 = 8 with A+0x12 = 10 |
Contrast AF itself (0x637e16c8) was not mapped. Its wobble step can be overridden by byte 0x6467cd22 (255 = off, READ 0x637e4b0e).

## 5. Jumps: the six release reasons (0x63845180)
| Reason | Responsive / Standard / hidden "locked on" |
|---|---|
| new touch point, or **another face or object id** | at once, always (0x63d0da12) |
| no valid defocus | 300 / 800 / 1600 ms |
| the same while zooming | at once |
| something nearer in the window | 1 / 2 s / never |
| something nearer in the coarse data (area modes 0, 1, 11) | 1 / 2 s / never |
| Wide: point outside the central 75 % | 1 / 2 s / never |
Holding values: sensitivity byte 0x6467cd2c = 8 (locked on), A+0x17/+0x18, A+0x16 = 3. With B+0x53 = 1 it never let go and contrast AF never drove (RAN).

## 6. When a change acts, and how to make it safely
- Tunables are loaded where they are used, in per-frame code (READ). RAN: A+0x17, A+0x14 and the pointer change took effect in the running engine. Fixed at start: median length.
- **The end routine of the camera program writes all 168 settings areas back** (0x63926492 -> 0x6392e164 -> 0x6392dd0a; writer named in `af_check_speed.md`). When it runs is unknown.
- **Way round it (RAN):** copy the 256 bytes elsewhere, change the copy, write its address into the slot. Hold went from 800 to 3000 ms and the stock bytes stayed stock.
  Undo = one 32-bit write. All 115 functions using that slot (66 for area B) see the copy, stills too. No code addresses the area directly (READ).
- The aperture limit can be changed in code: 0x63d52d70 `41 f2 30 70` -> `41 f6 00 10`. One caller. Also applies to live view.

## 7. Prediction, and simulation numbers
- The line fit is evaluated at the time of its own newest sample (0x63d0d854). `MarioAFA` (0x63848194) only judges "still or moving". `AfPredictData` strings have no reader.
- Look-ahead could go in the 20 bytes at 0x63d0d954 (two stores there only feed trace getters). Measurement 1 frame old: +33 ms cuts the lag at 16 units/s from 0.54 to 0.01 unit, but overshoot at a stop grows from 0.91 to 1.20. +67 ms gives 1.71.

| Lean of 4 units in 1/3 s, measurement 2 frames old | peak at 24 / 30 / 60 per s | wander with noise 0.5, units/s |
|---|---|---|
| shipped | 122 / 118 / 104 % | 0.50 / 0.76 / 1.94 |
| A+0x15 = 8 | 111 / 108 / 103 % | 2.65 / 3.45 / 6.92 |
| A+0x15 = 8, A+0x12 = 8 | 111 / 106 / 100 % | 1.08 / 1.23 / 3.45 |
| **A+0x15 = 8, A+0x12 = 10** | 107 / 106 / 80 % | 0.31 / 0.43 / 1.32 |

- Pull from rest, share done in the first frame: Fast 28.7, Normal 9.9, Slow 1.4 %. With A+0x30 = 2: Normal 3.6, Slow 0.1 %, and 90 % is reached a little sooner. If the lens is already moving, it can run past.
- Landing jump: Normal 1.5, Slow 1.9 units; with A+0x13 = 5 almost none, but Normal locks after 1.27 instead of 0.80 s.
- Zooming, focus shifting 6 units/s: error 0.81 unit shipped, 0.41 with shares 102/128, steady with measurements up to 2 frames old. At 3 frames a small swing. Higher shares: no.

## 8. Best chances
| | The owner would notice | Change | Effort, risk |
|---|---|---|---|
| 1 | focus stays put when someone walks past or the subject is lost for a moment | A+0x17 = 30, A+0x18 = 30, sensitivity byte 8; button: B+0x53 = 1 | small; stays on empty space until released |
| 2 | less bounce when a person leans in | A+0x15 = 8, A+0x12 = 10 at 24-30p | small; may rest up to 1 unit off |
| 3 | pulls start softly | A+0x30 = 2, A+0x13 = 5-10, own speed A+0x14 | small; locks later |
| 4 | less pumping at F13-F22 | 0x63d52d70 | small; phase may be too weak there |
| 5 | focus closer while zooming | A+0x18 = 8, shares 102/128 | small; swing if the camera is slower than assumed |
| 6 | less lag on walking subjects | look-ahead 33 ms with a limit | medium; more overshoot and nerves |
First step for all: a read-only log of 0x642bcc98-0x642bce34 and 0x642c3da0-0x642c4260, to get the real delay, noise and lock times.

## 9. Corrections
- The classes Search, Wait, MoveToPeak, Tracking, Approach, Locked, Scan belong to another machine (0x63849090, called from stills code), not to movie. The brief had this wrong.
- I first called record byte +0x3a "lens at its end". It is the direction of a lens value on a 0..0x4000 scale, used with the "is zooming" flag: the zoom ring (strong GUESS; 0x63869d92, 0x637e882a, 0x6385fc1c).
- I first said the two-thirds step applies to all movie AF, and that nothing saves the tuning area. Both wrong; the checking agent found it, I re-read it.
- `af_check_speed.md` calls the limit for the 8-sample fit a defocus. I read it as subject magnification (0x63d13022).

### Checked and corrected by the main session (23:55, own scripts `check/v4_movie.py`, `v5_lag.py`, `v6_feel.py`)
- **RAN, agrees:** hold after a loss 800 -> 3000 / 5000 ms with A+0x17 = 30 / 50 through the private copy, stock table untouched; B+0x53 = 1 never lets go; no prediction (focus is behind by exactly the age of the measurement);
  soft start A+0x30 = 2: first step 10 -> 4 %, half way 267 -> 300 ms, 90 % 767 -> 667 ms.
- **Correction, A+0x15 does not act at once.** The sample count in the running filter only grows (0x63d0d888-0x63d0d894). Set to 8 while AF runs: no change at all (peak 118 %). Set before AF starts: peak 108 %, but it also rests 8 % past the subject instead of 1 %. With A+0x12 = 10: 106 % and 6 %.
  So chance 2 in section 8 is a trade (less bounce, slightly less exact), and it needs an AF restart.

- **What makes it let go (RAN, `check/v7_face.py`, Standard; kind = record +0x20, face id = face entry +0x20):**

| What happens | Lets go after |
|---|---|
| face lost, but points at that depth can still be measured (hair, shoulders) | never in 4 s |
| face lost and nothing measurable there | 0.8 s; with A+0x17 = 30: 3.0 s |
| camera switches straight from one face to another | at once, also with "locked on" |
| the same with B+0x53 = 1 | never in 4 s |
| face lost for 0.3 s, then another or the same face | never in 4 s, while the old depth can be measured |

  The kind and depth of the window are chosen before this step and were not part of this run. "Sensitivity" values 3-7 give 100 / 300 / 800 / 1200 / 1600 ms after a loss (getter 0x637f6fc0 run with byte 0x6467cd2c = 4-8).

## 10. Not settled
Real measurement rate, delay and noise; the unit in micrometres; contrast AF inside; what else switches phase detection off (bytes 0x6467e2fa, 0x6467e2f4; 0x637f778c); meaning of [0x64213868]+0x90;
when the write-back runs; whether the real camera holds the same tuning bytes. Scripts: `/private/tmp/claude-501/s/685656449983/scratchpad/movie/` (eng.py, sim1-16.py, sims.out, dec.py).
