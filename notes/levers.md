# Levers nobody has looked at yet (agent L, 27 and 28 Dec 2026)

**State: finished, 28 Dec 2026.** Nothing was built and nothing here was tested on the camera. No web search was done.

Marks: [code] = read in the firmware, [sim] = Sony's own code run in our simulator, [log] = seen in the recorded clips, [calc] = calculated from the clips, [guess] = not checked.
Chip addresses are 0x1xxxx. A camera address 0x64xxxxxx is a memory address; subtract 0x60000000 for the physical one.

## Final ranking

| # | Lever | Gain | Risk | Verdict |
|---|---|---|---|---|
| 1 | Silent single photos on the photo path (agent I, silent.md: kind byte 2 to 3) | calm hand, 1/32 s: 2.8 px now, 1.0 to 2.1 px after = 0.4 to 1.5 stops [calc]. New: tilt comes back with it; without tilt the corner would miss 0.3 to 0.4 stop of that, 0.5 to 0.7 with a restless hand [calc] | low: one byte in RAM. Only part of the gain if the line falls when the readout starts | **build**, after the recording in silent.md section 8 |
| 2 | Photos taken while the camera turns (agent E, pan.md 4 to 6: page 4 +0x31 and +0xee) | up to about 1.5 stops, up to 1/60 s [sim]. New: tilt needs no extra change | real panning photos are spoiled, so it needs its own switch; the bit has a second job in live view | **build only after** the test in pan.md section 6 |
| 3 | Focal length trim | 0.1 stop if the length were 4 % too long, 0.2 to 0.25 at 9 %, 0.3 to 0.45 at 13 % [calc]. No error is proven | a wrong trim costs the same amount | **measure only**, one calibration clip |
| 4 | More lead in the photo gyro filter | about +0.1 stop, range -0.2 to +0.3 [calc] | more noise, and a little more movement near 22 a second | not worth it |
| 5 | Tilt correction stays on under a pan flag | photos 0 [sim]; walking video 0 to 0.13 stop, only at the very corner [calc] | page 5 has to be changed | not worth it alone |
| 6 | Keep stabilising between burst photos (page 5 +0x76 bit 3) | unknown | photo 2 starts off centre, with less travel left | not worth it |
| 7 | Close-up shift correction for lenses that do not get it | close-ups only; the lens in the clips gets it already | a wrong distance makes it worse | not worth it |
| 8 | Sensor helps a stabilised lens (K block +0x1e, +0x19; both stored 00 = off) | unknown | lens and sensor correct the same shake twice | not worth it |

The photo path in live view and video belongs to Steady Range and Steady Wide, soft centring to agent I.

## More lead in the photo filter (lever 3 of the draft)

**Question:** the sensor is about 2.7 ms late in photos. What does more lead bring?

**Answer: about +0.1 stop, range -0.2 to +0.3.** Gain in stops, middle value [calc, `stops.py`]. The three numbers are for a low, middle and high guess of the lateness (up/down 0 / 1.0 / 1.9 ms, left/right 1.7 / 2.7 / 3.5 ms).

| Hand, shutter | Blur now | Lead +1.5 ms | Lead +2.7 ms | Perfect timing, no side effects |
|---|---|---|---|---|
| calm (under 1.5 deg/s), 1/60 | 0.5 px | -.07 -.06 +.03 | -.15 -.13 .00 | +.07 +.08 +.17 |
| calm, 1/32 | 0.9 | -.08 -.08 -.03 | -.12 -.11 -.09 | -.01 .00 +.06 |
| calm, 1/16 | 1.9 | .00 +.01 +.04 | -.04 -.02 +.04 | +.03 +.06 +.11 |
| calm, 1/8 | 3.7 | +.04 +.02 -.01 | +.01 +.04 +.02 | +.04 +.05 +.05 |
| restless (1.5 to 4), 1/60 | 0.6 | +.01 +.12 +.19 | -.06 +.12 +.24 | +.03 +.16 +.30 |
| restless, 1/32 | 1.1 | +.10 +.07 +.18 | +.01 +.08 +.15 | +.14 +.18 +.29 |
| restless, 1/16 | 2.2 | +.06 +.12 +.07 | -.06 +.13 +.12 | +.07 +.18 +.20 |
| restless, 1/8 | 4.8 | +.03 +.05 +.02 | +.03 +.08 +.08 | +.05 +.12 +.15 |

- **Best case,** with the slow gyro drift taken out (`stops2.py`): +1.5 ms brings -.05 to +.22, +2.7 ms -.19 to +.27, perfect timing +.1 to +.55. So the filter change wins back about 40 % of what the lateness costs.
- **Walking** (C0021, as if both axes stayed on): -.1 to +.05.
- **Why so little:** at 1/60 and 1/32 s the blur is already about 1 px or less. At longer times slow drift decides, not lateness.
- **Rests on:** one calm clip of 9 s (C0020, 42 mm, gyro 667 a second) with overlapping windows. Only the left/right lateness in video (1.7 +- 0.3 ms) is measured from the picture. The extra 1 ms in photos is calculated, and up/down could not be judged.
- **Noise:** the filter's output grows by

| | 6.5/s | 12/s | 22/s | 30/s | above 60/s |
|---|---|---|---|---|---|
| +1.5 ms | 2 % | 5 % | 11 % | 15 % | 22 to 26 % |
| +2.7 ms | 3 % | 9 % | 20 % | 28 % | 40 to 48 % |

- Standing still that is harmless: 0.22 to 0.24 um now at 40 to 120/s, at most 0.36 um after. Walking has 1.5 to 1.7 um there.
- **The 22-a-second wobble:** more lead neither feeds nor calms it, because the wobble is not in the wanted place. But the motors enlarge commanded movement at 20/s by 1.3 (up/down) and 1.9 times (left/right). The real place at 16 to 32/s grows by 4 to 6 % with +1.5 ms and by 7 to 11 % with +2.7 ms.
- **Where the lateness comes from [log]:** the motor loop. At 6/s the real place follows the wanted one 1.0 ms late up/down and 1.8 ms left/right.
- **Bytes for +1.5 ms, if ever wanted:** chip 0x133e8 `11ba939e 108869a9 0b153542`, 0x133f4 `121af290 10e3dc00 0b0e2580` (page 16, camera copy 0x6467eb57, sent copy 0x64680657). Page 16 has never been sent on the real camera.

## Tilt correction during a pan (lever 1 of the draft)

**Photos: nothing to gain. My note of 27 Dec was wrong here.** It said that a photo that starts with a pan flag gets no tilt correction. Whole photos through Sony's camera and chip code show otherwise [sim, `tilt_photo.py`, `tilt_tl.py`]:
- If an axis is switched off at the press, its pan state (0x112bc) stays on through the exposure, and that axis stands still.
- Tilt looks at another byte, the flag 0x11208/0x11209. Sony takes it down as soon as the exposure starts. Tilt starts 1 ms into the exposure and follows the roll at 1.00, turning or still. Checked for mechanical, first curtain and silent continuous.
- So "and tilt is off too" in pan.md (short answer, photos) does not hold for these photos.
- **Silent single photos never get tilt**, flag or not, because the exposing step never comes. What missing tilt costs at the corner [calc, `tilt_stops.py`]:

| Hand | 1/60 | 1/32 | 1/16 | 1/8 |
|---|---|---|---|---|
| standing, under 1.5 deg/s | 0.3 to 0.4 stop | 0.3 to 0.4 | 0.2 to 0.3 | 0.2 |
| 1.5 to 4 deg/s | 0.55 to 0.65 | 0.5 to 0.7 | 0.6 | 0.35 to 0.45 |

- These figures assume the photo path. On today's silent path the centre is worse, so there the corner loses less.
- A pan state at the moment of the press [log]: 1 to 3 % of moments standing still, 10 to 17 % at 1.5 to 4 deg/s, 68 % at 4 to 15 deg/s.

**Walking video: 0 to 0.13 stop at the very corner,** less further in. Blur inside one picture at 1/32 s while moving goes from 25.0 to 24.5 px [calc]. For the shake between pictures agent E found 0 to 9 % less at the corner.

## For the session "Fix the A7 III sensor wobble"

1. **The wobble does not come from the wanted tilt** [log + code, `wob_flag.py`]. This was open in wobble.md. Under a pan flag Sony's tilt routine (0xd75a) ignores the gyro and only lets the turn fade. C0002 has 48 windows of 0.6 s with a flag all through. The turn follows the roll at 0.00 to 0.01 there, and yet it swings at 17 to 28/s by 21 um at the picture edge (29 in the strongest tenth). So the swing starts in the motor loop or behind it.
2. **Tilt hangs on the pan flag in video.** If a pan fix keeps the axes on but leaves the flag up, tilt stays off, and the corner loses 0.5 to 0.7 stop at 1/60 to 1/32 s [calc]. Then page 5 +0x03 = 02 is needed as well (chip 0x13203, camera copy 0x6467ff5a, sent copy 0x6467fa5a, stored 00). Photos do not need it.
3. **Check after any pan fix:** `t/levers/tilt.py`. Under a flag the turn must follow the roll at about 1.0 instead of 0.00.
4. **Measure the follow again with Calm.** It changes the loop that makes the sensor 1.0 to 1.8 ms late and enlarges movement near 20/s, so photo sharpness can change either way.
5. Flags in the packets: id 8, byte 0x45 bit 1 (up/down) and 0x3f bit 1 (left/right). The tilt fade reads page 16 +0xae, the same word as the run-back.
6. **Correction to my draft:** the pan rule is 1.12 degrees turned one way, a constant in the program. Page 4 +0xee is not its threshold (pan.md).

## Proven

- **Tilt in video** [code; log, six clips, `tilt.py`]: works only while flags 0x11208/0x11209 and overrides 0x11bc4/0x11bc5 are 0; otherwise the turn fades at 3.4/s. Without a flag it follows the roll at 1.05 (C0020), 0.84 (C0004) and 0.72 (C0001).
- **Page 5 +0x03** [code]: bit 1 = tilt always works, bit 0 = always off, bit 3 = output zero.
- **Tilt range** [code, log]: 1.84 degrees each way, up to 1.2 used. In photo mode tilt works only during the exposure, not in live view.
- **Which axes the sensor does** [code, 0x638ccacc]. Photo with a stabilised lens: only tilt and shift. Movie with one: the same for lens type 2; for type 1, K block +0x1e decides.
- **Focal length** [code, 0x638cd5f4]: a table from the lens, Sony's own table (35 entries, 0x63e2d574) or the plain figure from the lens. In the clips the chip got whole millimetres (33.0, 29.0, 42.0), at most about 1.8 % off by rounding. The product of lens and gyro scale fits within 1.5 %. C0002: our log says 28 mm, the chip got 29.0; not explained.
- **Shift correction** [code]: does nothing for an E-mount lens that is in no table and does not set its own "valid" bit. In our clips it was active only in C0020.
- **Photo gain** [calc from stored numbers]: 5.2 % (up/down) and 1.1 % (left/right) above the video gain.

## Ruled out

- Stronger movie mode: the chip ignores the low digit of modes 0x3x [code].
- Another panning mode or a movie-specific pan detector: none found in the chip [code].
- "Photo gain zero" trigger 0x11925: page 16 +0x21/22 are 00, so it never fires [code].
- More tilt gain or range: gain is 1.05, and 1.2 of 1.84 degrees were used [log].
- Timing error from the pull: the filter's slow sections cancel it [code].
- Gyro rest value: kept through pans. Only the start matters: hold still for 1 to 4 s after switching on [code].
- Whole-millimetre focal length in message bytes +8/+9: the chip never reads them [code].

## Still open, none of it changes the ranking

- Lateness up/down, and in a real photo. Test: the same scene at 1/8 s, many photos.
- Tilt in a real photo: everything above on photos is simulated.
- Which modes set 0x638d54d4 = 1 (scales the limits by K block +0x58/+0x59, stored 00).
- Items 0x0f0022/23/16/02/07 and 0x170011 are unread.

## Files

All in `~/a7iii-lab/t/levers/`.
- Lead: `stops.py`, `stops2.py` (drift taken out, several sizes), `late.py`. Focal length: `focal.py`, `foc2.py`.
- Tilt: `tilt.py` (clips), `tilt_stops.py` (corner blur), `tilt_photo.py`, `tilt_when.py`, `tilt_tl.py`, `tilt_leak.py` (Sony's code; run the first three in `t/silent`). Wobble: `wob_flag.py`.
- Reading: `chipA.ann.txt` (readable chip program with our stored settings), `g.sh NAME`, `d.py`, `lin.py`, `lits.py`, `calls.py`, `resp.py`, `vchk.py`.
