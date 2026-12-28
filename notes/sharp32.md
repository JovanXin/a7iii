# Why 1/32 s photos are sometimes not sharp (27 Dec 2026, evening)
Owner: "at 1/32th sometimes I don't get sharp photos with current ibis". My small model (t/steady/fast_shutter.py) said 0.5 to 2.5 px at 1/32: it leaves out the sensor's own wobble, the button press and the shutter's vibration. So it is a best case, not a forecast.

## Measured in the six clips (VIDEO; no photo has been recorded yet)
Real sensor place minus wanted place inside 1/32 s, 1 px = 5.93 um, peak to peak (t/steady/wobble2.py, shake32.py):
| Clip | median | worst 10 % | over 3 px |
|---|---|---|---|
| C0001 (26 Dec 20:39) | 3.3 px | 9.8 | 52 % (62 % even below 2 deg/s, inside the limit, no pan flag) |
| C0002 (26 Dec 21:08) | 5.2 | 11.2 | 70 % |
| C0003 (27 Dec, night) | 2.0 | 5.7 | 31 % |
| C0004 (same evening) | 1.0 | 2.3 | 4 % |
| C0020 (27 Dec 17:33, calm) | 0.6 | 1.4 | 3 % |
| C0021 (27 Dec 17:34, walking) | 1.6 | 5.5 | 28 % |
- About 22 swings a second, in bursts (likeness .94 after 50 ms, .5 after 0.2 s). Same focal length can be bad or good. Agent E saw it in the picture of C0001 (notes/follow.md section 4). Cause unknown; a poorly damped motor loop is likely.
- Total leftover at 1/32 s with the fast gyro, off the limit, no pan flag (wobble3.py, gyro rest value fitted): 0-1 deg/s 2.7 -> 0.7 px, 1-3 deg/s 5.5 -> about 1 px (worst 10 % 4 to 5). So IBIS at its best is fine at 1/32.
- With the pan flag set IBIS removes nothing: 25.2 -> 25.4 px in C0020 (left32b.py). Applies to photos only if they are taken on the live view path (silent? open, agent I).

## What would help (calculated from the measured wobble)
- Waiting for a quiet moment: +0.7 to 1.3 stop with no shutter delay in C0001, but only 0 to +0.3 in most clips with 50 to 100 ms delay (quiet.py). Weak.
- Best of a short burst (burst.py): best of 5 = +0.9 to +2.0 stops; over 3 px falls from 25..69 % to 0..24 %. 3 a second is a little better than 10 a second. Counts only the wobble, not subject movement or focus.
- left32.py is INVALID (gyro rest value not removed). left32b.py used an estimated rest value: only its pan flag line is safe.

## 27 Dec 19:33: what kind of swing (t/steady/loop_id.py, loop_kind.py; MEASURED, video)
- In EVERY clip the motor loop overshoots its commands: real/wanted 1.1 to 1.3 at 12-16/s, 1.3 to 1.8 at 16-20/s, up to 2 to 2.5 at 20-32/s (left/right peaks near 20-28/s, up/down near 25-45/s). In the good clips the commands explain 70 to 97 % of it. So the loop is poorly damped always.
- C0001 and C0002 have an extra 5.5 to 7.8 um swing at 16-25/s that the commands do NOT explain (likeness .1 to .3). It comes in bursts, 20 to 24/s, sizes far from steady (not a swing that runs at one fixed size).
- It does not follow the accelerometer or the gyro (likeness .1), so the body being shaken is not the cause as far as 60 readings a second can show.
- It DOES follow the sensor's own TILT (packet id 5, byte 0x3a): size against size .89 and .81 in the two bad clips, .2 to .5 in the others (.76 in calm C0020). Tilt and sideways movement share the same motors: next lead.

## 27 Dec 19:42: the wobble is a ROTATION of the sensor (t/steady/loop_tilt.py, loop_pivot.py, loop_time.py, loop_diff.py; MEASURED, video)
- In C0001 and C0002 up/down and tilt are one wave (likeness .87, always the same step: phase steadiness .99/.98), left/right partly (.65/.46). In the four other clips not (.2 to .45).
- Per tilt step 0.0275/0.0315 um up/down and 0.0249/0.0182 um left/right. With 3.867e-6 rad per tilt step (fitted from the pictures, t/motion1/cal3.json) the sensor turns about a point some 7 to 8 mm beside and 5 to 6 mm above/below its centre. Both vertical motors swing against each other, about 2:1.
- Size: tilt 248/278 steps rms = 0.055/0.06 deg = about 18 um at the left and right edge (about 3 px of a 24 MP photo), against 8 um in the middle. So photos and clips suffer more at the edges.
- It appears when the sensor is ABOVE its centre (up/down place > 0) and tilt is at rest (reading near 1750); below the centre it dies within a quarter second. C0002, 4.5 to 10.5 s, left/right parked at 0: up = 400..650 steps, down = 60..220.
- C0001 and C0002 are from one power-on (same leftover values in unused packet words), C0003/C0004 from a second, C0020/C0021 from a third. Temperature (id 8 +0x20 /256, probably deg C: 31 35 | 34 35 | 25 26) does not separate them. So: something set at power-on differs. OPEN.

## 27 Dec 19:50: Sony's motor settings, and the first model that fits (t/steady/loop_page19.py, loop_lin.py)
- Motor gains are on **page 19** (chip 0x13400; Sony's stored copy), four sets of 12 bytes: P x3, integral x3, forward x3, damping x3 (256 - byte). Set 0 +0x96, set 1 +0xa2, set 2 +0xd8, set 3 +0xae. [code 0x9486]
  set 0: 5 5 5 | 4 3 4 | 6 5 5 | 10 9 7   set 1: 15 13 18 | 6 6 4 | 8 8 8 | 23 18 18   set 2 = set 3: 12 14 8 | 20 22 15 | 10 8 6 | 17 17 12
- Page 5 +0x7f (chip 0x1327f, stored 0): bit 4 set = force the set in the low digit. [code 0x9494]
- Which set runs [code 0x5226]: jump to the centre before a photo = set 1. Stabilising (live view, video, exposure) = set 2, or set 0 above a threshold (value 0x118ba against page 5 +0x5c/+0x5e, meaning not known yet); 0x11929 set = set 3.
- Loop runs 27 MHz / 1024 = 26,367 times a second. Output = P x error + integral + forward x highpass(wanted) - damping x highpass(measured), then low pass near 600/s (4th order) and notches near 394, 778, 1044/s.
- MODEL (calculated) against the four calm clips, up/down, real/wanted: 5/s 1.02 (measured 1.01), 10/s 1.07 (1.07), 15/s 1.17 (1.18), 20/s 1.33 (1.41), 25/s 1.54 (1.58), 30/s 1.72 (2.01), 35/s 1.77 (1.72), 40/s 1.66 (1.64). One main unknown (motor strength 111,000/s2).
- With it: phase reserve about 30 deg; the loop hunts at about 31/s if its gain falls 2.3 times, and at about 160/s if it rises 2.2 times.

## 27 Dec 19:58: refined fit, and where this work stops here (t/steady/loop_fit2.py, plant in t/steady/loop_plant.json)
The wobble work moves to its own session ("Fix the A7 III sensor wobble") from here on.
- Calm clips, set 2, motor strength / spring / rubbing fitted: up/down motor 1: 109,970 /s2, 0.3/s, 29/s; motor 2: 95,088, 9.0/s, 30/s; left/right motor 3: 53,093, 17.7/s, 65/s. Real/wanted, measured against model: up/down 10/s 1.07/1.08, 20/s 1.41/1.37, 30/s 2.01/1.76, 40/s 1.64/1.58; left/right 10/s 1.15/1.14, 20/s 1.85/1.77, 25/s 1.84/1.93, 30/s 1.40/1.36, 40/s 0.57/0.63.
- Reserves of set 2 in that model: up/down gain 1 at 68 to 71/s, phase reserve 32 deg, hunting at 28 to 29/s if the gain falls 2.6 to 3 times, ringing at 154 to 161/s if it rises 2.2 to 2.4 times. Left/right gain 1 at 36/s, 50 deg.
- Set 0 fits up/down clearly worse (misfit .0127 against .0019), so set 2 (or 3, same gains) ran in these clips.
- Left/right cannot tell set 2 from set 0 (misfit .0067 against .0070).
- NOT DONE: the tilt loop in the model (both vertical motors against each other; its strength depends on the turning weight), sticking friction, other gain sets, how page 19 reaches the chip, photo exposure.
- IDEA, NOT PROVEN: extra friction on one side of the travel (for example a ball that does not roll freely above the centre after one power-on) plus Sony's strong integral = hunting. It would explain why it depends on the power-on and on the place, and why the sensor turns instead of sliding. A gentler integral (Sony's own set 1 has a third of it) should then calm it.
- set 3 is chosen by 0x11929 (a value the camera sends that stays set for 100 steps, code 0x6fe2 to 0x7094); 0x118ba = chip word 0x110f2, meaning not looked up.
