# Levers nobody has looked at yet (agent L, 27 Dec 2026)

**State: paused at about 19:55 for the usage limit. Not finished.** The code reading is mostly done. The gains in stops for levers 1 and 3 are not calculated yet, and there has been no web search. Nothing was built, and nothing here has been tested on the camera.

Marks: [code] = read in the firmware, [log] = seen in the recorded clips, [calc] = calculated, [guess] = not checked.
Chip addresses are 0x1xxxx. A camera address 0x64xxxxxx is a memory address; subtract 0x60000000 for the physical one.

## Draft ranking

| # | Lever | Where | Gain so far | Change in RAM? | Main risk |
|---|---|---|---|---|---|
| 1 | Tilt correction stays on while an axis is flagged as a pan | page 5 +0x03 bit 1 (chip 0x13203, camera copy 0x6467ff5a, sent copy 0x6467fa5a), stored 00 | 0.16 to 0.40° of roll left uncorrected in moving clips; 0.16° is 60 µm at the picture corner. Stops: not calculated | yes, by the page sender (it has worked on the real camera for pages 4 and 5) | page 5 is a motor page and off limits: the owner has to decide |
| 2 | The pan detector switches the axes off | agent E, page 4 +0xee, +0xef | see E | see E | see E |
| 3 | More lead in the photo gyro filter | page 16 (item 0x170010), chip 0x133e8..0x133ff, camera copy 0x6467eb57, sent copy 0x64680657 | about 2.7 ms late: 11 % of the shake left at 6.5/s, 5 % at 3/s [calc]. Stops: not calculated | probably; page 16 has never been sent by us | more gyro noise and vibration; change only the zeros, never the poles |
| 4 | Focal length trim per lens and zoom position | gain byte page 6 +0x32/+0x33 (0.8 % steps), or the camera word 0x64613fbe | unknown: no error is proven (see below) | yes | a wrong trim makes it worse |
| 5 | Photo path (gentle pull) in live view and video | page 4 +0xac, or engineering 0x11a26 | overlaps with agent H | yes | runs into the limit sooner |
| 6 | Keep stabilising between burst photos | page 5 +0x76 bit 3, stored 02 (off) | unknown | page 5, off limits | the sensor starts photo 2 off centre |
| 7 | Close-up shift correction for lenses that do not get it | camera words 0x64613fb0 and 0x64613fc2 | unknown, close-ups only | yes | wrong distance gives wrong correction |
| 8 | Sensor helps a stabilised lens | K block +0x1e (movie), +0x19 (forces axes) | unknown | yes | lens and sensor both correct the same shake |
| 9 | Soft centring | agent I | see I | | |

**Levers 1 and 2 belong together.** Tilt uses the same two pan flags. If E raises the detector's thresholds, tilt comes back with it and lever 1 is not needed. If E keeps the axes on in some other way, tilt stays off and becomes the largest leftover in the corners.

**First three to build (draft):** 2 with tilt checked in the same test, then 3, then 4 after a calibration clip.

## Proven

**Tilt stops during pans.** [code] Chip 0xd75a works only while pan flags 0x11208 and 0x11209 and overrides 0x11bc4/0x11bc5 are all 0; otherwise the turn decays (3.4/s). [log, six clips, `tilt.py`] A flag is set on either axis for 63, 83, 85, 70, 15 and 83 % of the time (C0001, 2, 3, 4, 20, 21). Without a flag the sensor's turn follows the roll at 1.05 (C0020), 0.84 (C0004) and 0.72 (C0001). With a flag it follows at 0.00 to 0.01. Flags are frozen while exposing, so a photo that starts with one gets no tilt correction.
- Page 5 +0x03: bit 1 = always work, bit 0 = always off, bit 3 = output zero.
- Range ±1.84° (page 4 +0x90/91 = 0x76); up to 1.2° seen. The range and the gain are fine.
- In photos tilt works only during the exposure, not in live view.
- Test: fast Motion Log clip with slow pans, with and without the bit; `tilt.py` must go from 0.00 to about 1.0 under a flag.

**The sensor is late.** [log, `late.py`, C0020 only] Left/right follows at 1.00 ± 0.02 at 5 to 8/s and is 1.7 ± 0.3 ms late, judged by the picture. One clip, a close scene, 63 % of pictures usable; up/down could not be judged. The photo filter has 0.35 ms less lead than the video filter (4.30/4.35 against 4.69 ms) and gets no lead from the pull, so photos are probably about 1 ms later still [calc].
- Test: the same scene at 1/8 s, many photos with and without the change, in random order.

**Which axes the sensor does** [code, 0x638ccacc]. State 0 = photo, 1 = movie, 2 = modes 0x50b to 0x50e (meaning unknown), 3 = off.
- Photo with a stabilised lens: the lens does all up/down and left/right; the sensor does only tilt and shift.
- Movie with a stabilised lens: lens type 2 the same; for type 1, K block +0x1e decides whether the sensor joins in.
- K block +0x19 (or byte +0x15 of the block at GOT 0x4500) overrides all of it: bit 0 = up/down and left/right, bit 1 = tilt, bit 2 = shift.
- This routine also writes 0x6468395a (tilt allowed): 1 in photo and movie, 0 otherwise.

**Focal length.** [code] 0x638cd5f4 picks the first that exists: a correction table sent by the lens itself (0x83 bytes, up to 9 zoom positions, by focusing distance), Sony's own table (35 entries at 0x63e2d574), or the plain figure the lens reports. The chip gets it in 1/16 mm.
- [log] In the clips the chip got exactly 33.0, 29.0, 42.0 and 29.0/30.0 mm, so for this lens it is the plain figure in whole mm, with no correction for focusing distance. Rounding costs at most about 1.8 %.
- The "7 % longer lens" in our tools does not prove an error: 1.07/17.8 is 1/16.64, within 1.5 % of the chip's nominal 1/16.4 at 33 mm. Lens and gyro scale cannot be separated from that fit.
- C0002: our log's own column says 28 mm where the chip got 29.0. Not explained.

**Shift correction.** [code] For an E-mount lens that is in no table and does not set its own "valid" bit, the magnification is set to 0 and the shift axes do nothing. In our clips they were active only in C0020.

**Photo gain against video gain** [calc from stored numbers]: photos are 5.2 % (up/down) and 1.1 % (left/right) higher, so E's shortfall in video need not exist in photos.

## Ruled out

- Stronger movie mode: the chip ignores the low digit of modes 0x3x [code].
- Another panning mode or a movie-specific pan detector: none found in the chip [code].
- "Photo gain zero" trigger 0x11925: page 16 +0x21/22 are 00, so it never fires [code].
- Tilt gain and tilt limit: 1.05, and 1.2° used of 1.84° [log].
- Timing error from the pull: the filter's slow sections cancel it (0.305 against 0.30/s in photos) [code].
- Gyro rest value: kept through pans and put back afterwards. Only the start matters: hold still for 1 to 4 s after switching on [code].
- Whole-mm focal length in message bytes +8/+9: the chip never reads them [code].

## Open

1. Stops for levers 1 and 3 (and 4 as a comparison).
2. K block +0x1e and +0x19: values in our stored copy.
3. Lens kinds 3, 4, 5: 5 looks like an A-mount lens on an adapter, from the lens numbers [guess].
4. Which page number reaches the chip's engineering block 0x119d6..0x11ad5.
5. Frame rate: 0x638d54d4 = 1 scales the limits by K block +0x58/+0x59; which modes set it is not read.
6. Camera-side release timing (0x6387e72c, 0x6387e8dc, 0x6387e4e8, 0x6387e58c).
7. Items 0x0f0022/23/16/02/07, 0x170011, 0x170013.
8. Web: newer bodies, papers and patents, handling of deliberate pans, public modifications. No search done.

## Exact next step

In `~/a7iii-lab/t/levers`, with `nice -n 10 ../../re_venv/bin/python`:
1. Write `stops.py`. Load C0020 with `t/follow/data.py`, shift the sensor's place by 0 to 3 ms and scale it by 0.95 to 1.10, and take the blur over 1/60 to 1 s. For tilt, add up the roll gyro over the same times in the six clips and compare 21.6 mm times the roll with the blur that is left from the other two axes.
2. Read K block +0x19 and +0x1e with `bk.item(0x0f0024)`.
3. Then open points 4 to 6, the web searches, and the final report.

Disk: about 8 GB free when I stopped, below the 10 GB rule. My files are under 2 MB.

## Files

All in `~/a7iii-lab/t/levers/`: `tilt.py`, `late.py`, `vchk.py`, `resp.py`, `foc2.py` (focal length the chip got), `chipA.ann.txt` (readable chip program with our stored settings), `g.sh ADDR` and `d.py START END` (print chip code), `lin.py`, `lits.py`, `calls.py` (camera code).
