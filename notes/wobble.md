# The sensor's wobble, chip side: the motor loop and its settings (firmware 4.04)

27 Dec 2026, closed at the hand-over to the wobble session. Clip measurements and the fitted model: end of notes/sharp32.md.
Marks: **[code]** read in the chip's program, **[calc]** worked out from it by hand, **[log]** measured in clips (by the coordinator), **[guess]**.
"Stored" = the settings bytes in the virtual camera's copy. The real body may hold others. Nothing here was tried on a camera, and nothing was simulated by me.

## Answer
- **There is no tilt loop.** Tilt is only the difference between the two vertical motors, and the same gains drive up/down and tilt. No setting softens tilt alone. [code]
- **The motor gains are on page 19 (stored item 0x170013), not on page 4 or 5.** Live view, video and the exposure of a photo all use set 2. Only the wait between set-up and exposure (photo kind 1) uses the calmer set 1. So the wobble can happen in a photo exactly as in video. [code + stored; not seen in a photo yet]
- **At power-on** I found nothing that measures the motors or position sensors and then changes the loop. What the camera can load is the gains, the sensor curve and the offsets (section 4).
- **The cause is not proven.** "Integral too strong for a weakened motor" fits small swings only: in swings as large as those in C0001/C0002 the integral is clipped to about a tenth, while the busier vertical motor reaches its drive limit. [calc, section 5]

## 1. The loop [code; frequencies calc]
Signal processor, program 1, data from 0xff3fb000. "Word n" = 0xff3fb000 + 4n. 27 MHz / 1024 = **26,367 turns a second**. Places: 1.0 = 2^28 = 341.33 packet steps = 62.5 um. Gains marked Q16 = value / 65536. Three motors, each with its own sensor and loop, no cross terms.

Each turn, in this order:
1. **Wanted place** (words 004-006, new 2000 times a second): straight line between values, adds 0.5 ms.
2. **Share between the motors:** motor 1 = up/down - 0.3447 x tilt; motor 2 = up/down + 0.3534 x tilt; motor 3 = left/right.
3. **Position sensors:** input - 0.5, plus coil compensation (word 087/089/08b x that motor's drive, passed between 5 Hz and 2.5 kHz), low-pass 1000 Hz, then a sixth-order curve (seven numbers per sensor: 097-09d, 09f-0a5, 0a7-0ad).
4. **Error** = wanted + offset (0d5-0d7) - place.
5. **Integral:** error clipped to +-(0d8..), dead band 0, x Ki, added up, clipped to +-0.498.
6. **Sum** = Kp x error + integral + (058..) x speed of wanted + (05c..) x speed of place. Speeds are first-order high-passes: wanted 800 Hz; place 650 / 600 / 450 Hz for motors 1 / 2 / 3.
7. **Filters:** fourth-order low-pass near 600 Hz, then three notches with Q = 2 at 394, 778, 1045 Hz (motor 3: 393, 1045, 1535 Hz). At 22/s they only add 1.07 ms of delay (motor 3: 1.02).
8. **On/off per motor** (044-046): 0x80000000 passes the drive on, anything else replaces it.
9. **Limits:** +-0.5 (038-03a). While the summed power (drive squared x 030-032) is above word 03b, the lower limits 03c-03e apply.
10. **Output:** drive as a whole number of +-2047, limited to 2047 - word 02b. Word 02b also adds a constant to the output register whatever the drive is; probably a minimum pulse [guess].
11. The sensors are combined back into up/down, left/right, tilt: the "real place" in the packets.

Not in it: a notch or damping near 22/s, a dither, an anti-stick pulse, a friction term. The integral's dead band exists but is 0.

## 2. Settings byte to loop word [code]
Writer: chip 0x9486, called every step from 0x6006; it acts only when the set number changes. Page 19 sits at chip 0x13400. No other reader of these bytes was found, except 0x9970, which only decides in which order to change them.

| Words (motor 1, 2, 3) | Meaning | Bytes in the set | Rule | Set 0 | Set 1 | Set 2 | Set 3 |
|---|---|---|---|---|---|---|---|
| | first byte, page 19 | | | +0x96 | +0xa2 | **+0xd8** | +0xae |
| 04c 04d 04e | Kp, Q16 | 0-2 | byte << 12 | 05 05 05 | 0f 0d 12 | **0c 0e 08** | = set 2 |
| 050 051 052 | Ki per turn, Q16 | 3-5 | byte << 4 | 04 03 04 | 06 06 04 | **14 16 0f** | = set 2 |
| 058 059 05a | speed of wanted, Q16 | 6-8 | byte << 16 | 06 05 05 | 08 08 08 | **0a 08 06** | = set 2 |
| 05c 05d 05e | speed of place, Q16 | 9-11 | (byte - 256) << 16 | f6 f7 f9 | e9 ee ee | **ef ef f4** | = set 2 |
| 0d8 0dd 0e2 (and 0d9 0de 0e3 = minus) | clip of the integral's input | three longs, page 19 | as is | +0x38: 03000000 04000000 03000000 | +0x44: 02000000 02000000 03000000 | **+0xf2: 00999999 008ba2e8 00cccccc** | +0x50: = set 2 |
| 0c3-5, 0c9-b, 0cf-d1 | speed filter of wanted | in the program | copied | 800 Hz | 400 Hz | 800 Hz | 800 Hz |
| 087 089 08b | coil compensation / 4096 | page 19 +0x30..32 (set 3: +0x33..35) | byte - 256 | -90 -90 -94 | same | same | same |

| | Set 0 | Set 1 | Set 2 (= built into the program) |
|---|---|---|---|
| Kp | 0.3125 | 0.9375 / 0.8125 / 1.125 | 0.75 / 0.875 / 0.5 |
| Ki x 65536 | 64 / 48 / 64 | 96 / 96 / 64 | 320 / 352 / 240 |
| speed of wanted | 6 / 5 / 5 | 8 / 8 / 8 | 10 / 8 / 6 |
| speed of place | -10 / -9 / -7 | -23 / -18 / -18 | -17 / -17 / -12 |
| integral's input clip, um | 11.7 / 15.6 / 11.7 | 7.8 / 7.8 / 11.7 | 2.3 / 2.1 / 3.1 |

Other words asked for:
- **034-036:** not a setting. The drive after the on/off switch, computed every turn.
- **054-056:** 0, and the program never reads them.
- **0da 0df 0e4** (dead band): never written, 0.
- **02b:** page 19 +0x8a..+0x8d (04 08 0c 10) x 16, chosen by a number 0-3: page 4 +0x9b if its bit 0x10 is set, else command byte 0x55 (low half - 1), else page 5 +0x6f. Stored: number 0 = 64.
- **044-046:** chip 0x86b2 (test modes) and 0x853c (protection); normally the loop is on.
- **038-03a:** 0x07ffffff from 0x853c. If a drive stays above 0.4 for 600 checks at 60/s (10 s), that motor is cut to 0.199.
- **03b-03e, power limit, in use** (page 4 +0x7b bit 0 is set): word 03b comes from the camera's command (word 0x26) or, if that is 0, from a row number per state: page 5 +0x6e live view 24, +0x70 24, +0x71 2a (kind 1 before the exposure), +0x72 24, +0x73 24, +0x74 15. The row also gives 03c-03e: row 24 = 0.405 / 0.406 / 0.286, row 2a = 0.437 / 0.439 / 0.308, row 15 = 0.309 / 0.310 / 0.218.

**Bytes near this that are not motor gains:** page 5 +0x5c, +0x5e (focal length limits), +0x77 (shutter speed limit), +0x6c, +0x6d (release timing); page 4 +0xd5..+0xd7 (place offsets per motor, stored 0); page 6 +0x4e/4f (a constant added to the wanted tilt, so a rest angle). Page 5 +0x7f and page 4 +0xbf are no gains themselves but choose a gain set.

## 3. Which set runs when [code, stored bytes]
- **Live view, video, half press:** set 2; set 0 (weak) above 500 mm, back to 2 at 450 mm or less (page 5 +0x5c = 7200, +0x5e = 8000). The compared value 0x118ba is the **focal length in 1/16 mm**: it feeds 0x11400, which packet id 6 byte 0x34 shows.
- **Set 3:** when the position sensors are read from their second source (chip flag 0x11929; page 4 +0xd4 low bits or command byte 0x6e bit 0x80). Same gains as set 2. In that mode the loop also replaces the wanted tilt by 0.
- **Forced:** page 5 +0x7f = 0x10 + set number. Stored 00.

Photo, by kind (kinds: notes/recentre.md):

| Step | Kind 1 | Kinds 2 and 3 |
|---|---|---|
| Release to set-up | set 2 (kind 2 runs here) | set 2 |
| Set-up, jump to 0,0, wait (steps 1-3) | **set 1** | set 2 |
| Exposure (step 4) | **set 2** | set 2 |
| Step 5 and the first 50 ms of step 6 | set 2 | set 2 |
| Later step 6, step 7 | set 1 | set 2 |

- The exposure falls back to weak set 0 above 500 mm, if the camera sends shutter code 0, or if the shutter code is at or below a limit from page 5 +0x77. Stored ff = no limit. The code (command word 0x5a) looks like exposure steps of 1/256 with 0x1000 = 1 s [guess].
- Changing the set causes no jump in the integral, which is stored already multiplied by Ki. The other terms do step [code].
- **Not done:** how much of the jump to 0,0 is still ringing when the exposure starts, and the blur at 1/60, 1/32 and 1/16 s. The time from set-up to exposure is unknown; leads: camera timer of 9000 us at 0x63917c20, set-up path 0x639175cc, 0x63961868, 0x63961770, 0x6387e8dc.

## 4. Power-on: what could differ from one to the next
| What | Where it comes from | Can it change the loop? |
|---|---|---|
| Start values, filter memories, integrals | chip file, 0 | no, the same every time [code] |
| Gain set | "none yet" (0x12145 = 4), then loaded at the first step | only if page 19 arrives different or late; how the camera sends page 19 was not looked up |
| **Sensor curve, one word at a time** | camera command: byte 0x65 = 1, number at 0x66, value at 0x6a; writes loop word 095 + number (chip 0x648c) | **yes.** The curve's slope is part of the loop gain, and it differs with the place |
| All Kp and Ki | camera command: byte 0x2c = 1, nine longs from 0x80 (chip 0x941e) | yes; whether the camera ever does it is open |
| Offsets per motor | page 4 +0xd5..+0xd7 or the command | moves the place, not the gain |
| Program 2, inputs a9/aa, outputs 13/15 | regulated all the time | **no: this trims the offset of the analogue motion sensor**, not the position sensors' current. Its reading goes to the gyro step 0xbd96 |

**Lead [guess]:** the first loop word the camera can reach with that command is exactly the start of the sensor curves, and the built-in curves are the same for motors 1 and 2. So a body's own calibration is probably loaded this way after power-on. A wrong or missing word would last until the next power-on and change the gain with the place, which is how the wobble behaves [log].

Not read completely: the start sequence 0x4e60 to 0x4f30 and 0x72f6 (steps 0 to 4). "Nothing found" is not "nothing there".

## 5. What the numbers say about the suspects [calc, t/wobble/margin.py]
Plain mass, motor strengths from the coordinator's fit. "Reserve down" = how far the gain may fall before small errors stop dying out.

| | Set 1 | Set 2 |
|---|---|---|
| Swings at, when the gain is too low (motors 1 / 2 / 3) | 13 / 14 / 10 a second | 28 / 28 / 24 a second |
| Reserve down | 15 / 10 / 15 times | 2.7 / 2.6 / 1.2 times (motor 3 without its rubbing) |
| Gain 1 at | 99 / 72 / 54 a second | 73 / 68 / 36 a second |

These agree with the coordinator's fitted model (hunting at 28 to 29/s after a loss of 2.6 to 3 times; gain 1 at 68 to 71 and 36/s).

- **Integral:** strong only for errors under about 2.3 um. With the wanted place still, one vertical motor swings about 12 um peak and the other about 32 um. There the integral works at 8 to 24 % of its small-error strength, too little to keep a 22/s swing alive by itself.
- **Drive limit:** the busier motor then needs 0.45 to 0.53 of full drive, right at the limit of 0.5, and over 0.405 if the power limit acts. Bursts are larger than this average. So the limits must be in the simulation.
- **Tilt and sideways:** motors 1 and 2 have different gains (Kp 0.75 and 0.875). If their real strengths differ from what Sony assumed, an up/down command also tilts the sensor.
- **Unchecked and important:** whether the *wanted* tilt (loop word 006) is still during the wobble. If it swings too, the motors only obey and the cause lies in front of the loop.

## 6. Ways to act, none tested
| Change | Effect | Risk |
|---|---|---|
| Page 19 +0xdb..+0xdd (Ki of set 2), 14 16 0f to about 07 07 05 | reserve down about 3 times larger, nothing else changes | slower against gravity and rubbing; may not cure large swings |
| Page 5 +0x7f = 11 (set 1 always) | reserve down 10 to 15 times | damping gain 1.35 / 1.06 / 1.5 times higher, so that much less reserve against ringing near 155/s; follows the wanted place differently |
| Best of a short burst | +0.9 to +2.0 stops [sharp32.md] | none for the motors |

The first two change how the motors run: the owner decides, after a simulation with clip, limits, tilt and friction.

## 7. What a recording must show
- **A photo, 500/s record:** words 0, 1, 2 wanted up/down, left/right, **tilt**; words 3, 4, 5 the three sensors; low 4 bits of word 6 = step. Swing of sensor 1 against sensor 2 in step 4 = the wobble is in photos. Word 2 swinging along = the cause is in front of the loop.
- **Several power-ons,** each with the sensor held above and below its centre. The same wobble all through one power-on and none in the next would support section 4.
- **Chip status bytes,** if their packet place can be found (packers from 0x3674, 0x37de, 0x3a40; I did not find it): 0x1138e = set in use + 1, 0x11388 = number of word 02b, 0x113e0..0x113ef = power row, times over the limit, power now, highest power, 0x11270..72 = motor cut by the protection, 0x11228/29 = sensor source.

## 8. How sure
- **Proven in code:** order of the loop, every word and byte in section 2, choice of set in section 3, the routes in section 4.
- **The signal processor's instruction set is not documented; I worked it out.** Support: all filters come out with sensible values, program 1 has no unknown codes (program 2 has three), and the model built on these numbers matches the calm clips.
- **Open:** the cause; the real body's page 19, 5, 4 and 6; how page 19 and the sensor curve reach the chip; whether the wanted tilt is still; the wobble in a photo; ringing after the jump; what 0xaef4 and 0xc3ec do with the set number.

## Files (t/wobble/)
- `dsp.py 1|2` lists the signal processor's programs; output in `dsp1.txt` (motor loop) and `dsp2.txt`.
- `coef.py` filters and loop rate; `gains.py` page 19 in plain units (run with re_venv/bin/python); `ramtab.py` filter tables of the sets and the power rows (its table values print as 0: the chip fills them at start from 0x109ac); `margin.py` section 5.
- Chip listing: `t/gyro_rate/h8_A.txt`; stored settings: `t/gyro_rate/bk.py`.
