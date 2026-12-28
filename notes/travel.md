# Travel limit of the stabiliser (agent D, 27 Dec 2026)
**For the recorder (read only):** the chip's own stop comes from settings PAGE 4 (item 0x170004, chip 0x13100), bytes +0x7e..+0x85 and the switch byte +0x35. READ ONLY: page 4 also holds the motor gains.
- Camera's copy of page 4: VA 0x6467e857. So PA 0x0467e88c (1 byte, +0x35), PA 0x0467e8d5..0x0467e8dc (8 bytes, +0x7e), PA 0x0467e8e8 (1 byte, +0x91). "Sent" copy: +0x100 (VA 0x6467e957).
- **More useful still, the camera's own limit words (um, one halfword each):** live view/video PA 0x04613fae, EXPOSURE PA 0x04613fba, Sony's lens table result PA 0x04613fb8, focal length x16 PA 0x04613fbe, lens's own two limits PA 0x04320136 and 0x04320138, lens type (32 bit) PA 0x04320150 (5 = second routine).
- Virtual camera's copy: +0x35 = 0c, +0x7e.. = 81 80 81 80 04 04 04 04, +0x91 = 76.

## 1. What stops the sensor
| Stop | Size | Where | Evidence |
|---|---|---|---|
| Live view and video | smallest of 0.30 deg (K), 500 um, the lens's own word, about 80 % of the lens table | camera 0x638cee88.. (first routine), 0x638cf23c.. (second) | run on real code; 0.30 deg also seen in all six clips |
| Exposure | see section 2 | camera -> message 0x44 -> chip 0x118c0 | traced and run piece by piece, not seen on the camera |
| Chip | 384 units = **1.5 mm** (NOT 1 mm: the unit is 1/256 mm, camera 0x638cc7a6 multiplies um by 256/1000) | page 4 +0x7e; a second ceiling of 6 mm (0x600) never counts | code; the 384 is the virtual camera's copy |
- It is a CIRCLE (chip 0x19f0): both axes are shortened together. Simulated: (700,700) at limit 704 -> (498,498).
- Which limit: chip 0x511c. Step 4 (exposing) = 0x118c0, normal and other steps = 0x118be, recentring (kind 1) = only the chip's stop. Simulated.
- **Tilt shares the travel** (chip 0xdea4): largest tilt = (1.5 mm - travel LIMIT) x 640 per unit, at most page 4 +0x91 x 1024. It counts the limit, not the place. Simulated: no loss up to about 760 um, 32 % less at 1000, 43 % at 1080, nothing left at 1500 um.
- One step in the packets = 1000/256/21.33 = 0.1831 um (from the code; notes so far used 0.1805).
- Range of motors and position sensors: no number found in the code.

### Seen in the six clips (all video)
| Clip | Focal | Limit | Wanted, largest | Real, largest |
|---|---|---|---|---|
| C0002, C0021 | 28..30 mm | 0.148..0.156 mm | 0.149 / 0.157 mm | 0.222 / 0.211 mm |
| C0001, C0003, C0004 | 33 mm | 0.172 mm | 0.172 mm | 0.244 / 0.212 / 0.208 mm |
| C0020 | 42 mm | 0.219 mm | 0.219 mm | 0.238 mm |
The real place overshoots the limit for moments (99.9 % of the readings: up to 0.22 mm at 33 mm). Nothing here comes near 1.5 mm, so the chip's stop is untested on this body.

## 2. The exposure does NOT use the 0.30 degrees with native lenses
First routine (0x638ce3f8 on; lens types 3 and 4): the exposure word is Sony's lens table, never K. Run on real code at 18 focal lengths with K = 1340 and 8040: the exposure word is the same.
- Table = the LARGER of what the lens itself allows (9 bytes from the lens x 10 um) and Sony's floor (0x64702ee4: 10 90 380 550 900 1080 980 600 610 um at 1 8 35 65 160 200 300 500 1000 mm).
- During a release the live-view word becomes min(table, K): the steps around the exposure still have the 0.30 degrees.
Second routine (0x638cf07c, lens type 5): the exposure word IS K x focal length (or item +0x20, which is 0, for lenses the camera flags as special). Its list of lens numbers (43, 44, 45, 47, 48, 54, 59, 60, 61, 67, 70, 25781, 25791) looks like A-mount numbers, so probably A-mount lenses on an adapter [guess].
**So Steady Range does not widen the exposure with a native lens; Sony already gives about 0.6 deg at 16 to 35 mm.** The gains calculated for photos in steady_range.md (2x: +0.6 to 1.2 stop at 1/4 s) compared with 0.30 deg and do not hold for native lenses. What Steady Range can still do there: more room in live view and video, and a different starting place for the photo.

## 3. Why 0.30 degrees
Not settled, still a guess. For: Sony's floor table peaks at 200 mm with 1080 um = 0.31 deg, close to 0.30 deg x 200 mm = 1047 um. Against: the chip's stop is 1.5 mm (0.43 deg at 200 mm), video is held at 0.5 mm from 95 mm up, and the photo table gives wide lenses twice the 0.30. So 0.30 is the live-view and video number, not the photo number.

## 4. Per lens (um; first routine, lens allows nothing extra)
| mm | Video 0.30 | 1.5x | 2x | Max | Photo, always |
|---|---|---|---|---|---|
| 16 | 83 | 125 | 137 | 137 | 170 (0.61 deg) |
| 24 | 125 | 188 | 210 | 210 | 260 (0.62) |
| 28 | 146 | 219 | 242 | 242 | 300 (0.61) |
| 35 | 183 | 274 | 306 | 306 | 380 (0.62) |
| 50 | 261 | 371 | 371 | 371 | 460 (0.53) |
| 85 | 444 | 499 | 499 | 499 | 620 (0.42) |
| 135 | 500 | 500 | 500 | 500 | 800 (0.34) |
| 200 | 500 | 500 | 500 | 500 | 1080 (0.31) |
| 400 | 500 | 500 | 500 | 500 | 790 (0.11) |
A lens that allows more (example 1000 um): 2x / Max in video = 251 / 500 at 24 mm, 366 / 500 at 35 mm, 500 / 500 from 50 mm.
- **Constant angle, constant travel or a mix:** Sony's own caps already make a mix out of 1.5x, 2x and Max: angle at the wide end, lens table in the middle, 500 um at the long end. A number that follows the focal length can only pick values between these. **No gain, no mod built.** 2x is the sensible choice: it gives the full room wherever the lens allows nothing extra, and stays below Sony's own photo allowance.
- Optical inputs: only geometry. Moving the sensor by s needs a lens circle of 21.63 mm + s: 22.0 mm at 0.31, 22.1 mm at 0.5. Real shading and corner softness of the owner's lenses: unknown, nothing assumed. Below Sony's photo table the corner risk is one Sony itself accepts for photos.
- Pans: wider = the sensor travels further before it stops and starts back from further out. Not measured. A small model put the sensor at the limit 74 % of clip C0001 where the clip shows 28 %, so its figures are not used.

## Files
t/travel/routine1.py (Sony's first routine, real code), chip.py (limit choice, circle, tilt), lenses.py (table; ignore its time-at-the-limit numbers).
OPEN: page 4 of the real camera; which routine the owner's lenses use (type word above); the exposure word on the real camera; the lens's own allowance.
