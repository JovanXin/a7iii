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
