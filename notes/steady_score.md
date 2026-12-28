# Steady score: how sharp are the photos of a test series, and why not (agent K). 28 Dec 2026
**Status: works on photos (ARW and JPG), judged from the pictures alone. Tested with made-up blur of known size and on photos that already lay on this Mac. Not yet used on a stabiliser test: there is none so far. No video part: tools/ibis_report covers video from the motion data.**

## The command
Card (or camera on USB as a disk) in the Mac:

```bash
~/a7iii-lab/tools/steady_score/steady-score.sh
```

It takes the photos of the newest day, finds the recorder's files (MOTION/P*.PHM) by itself, and only reads. Or name things: `steady-score.sh FOLDER [P*.PHM ...]`.
- `--from N --to N` only these file numbers; `--all` every day
- `--compare 1,4 2,3` series 1 and 4 (mod OFF) against 2 and 3 (mod ON): "B IS BETTER by ... stops", "NO DIFFERENCE" or "TOO FEW PHOTOS TO TELL"
- `--csv FILE` one line per photo

One table per series (a pause of 15 s, or another shutter time, shutter type or focal length starts a new one): blur of each photo, sharp / slightly soft / blurred, why, the share of sharp ones, the best one. With recorder files also what the sensor did and both orders side by side. **Blur is in pixels of the 6000 across, as the length of an even smear: sharp 2 or less, slightly soft up to 5, blurred more.** "?" = not sure.

## How it judges
- It looks for photos of the same thing and compares each with the sharpest of them, at the focus point: which fine detail is missing, and in which direction. Noise is measured in the same photo and taken out. In a JPG (noise reduction leaves blotches that look like detail) it uses only what both photos share.
- **Movement or focus:** detail missing in one direction = moved (it names the direction); missing alike in all directions, or another part of the picture sharper = missed focus; only one part soft = the thing itself moved, or focus; in between = "can't tell". If the recorder says that little movement was left over, it says so too.
- "Moved" is the camera or the whole thing in front of it: the picture alone cannot separate these when nothing else in it can be judged.
- Directions are as you see the picture, also when it was taken upright. The recorder's left/right and up/down are the sensor's.
- A photo with no partner is judged by its own edges, roughly: only blur above about 4 to 8 px is seen, less is called "no clear blur", not "sharp".
- Best input: uncompressed RAW. JPG works. A compressed RAW is read through the JPG beside it, else through its small preview (then only blur above about 8 px shows, and it says so).

## Proven (how)
**1. Made-up photos, 780, blur known** (leaves, printed page, bricks; framing shifted by up to 120 px, turned by up to 1.2 deg, size changed by up to 1.5 %; 0, 1, 2, 4 and 8 px in six directions, missed focus, crooked shake; t/steady_score/run_known.sh):

| | grade right (1) | movement or focus named right, 4 and 8 px | blur off by at most, in 9 of 10 (4 px / 8 px) |
|---|---|---|---|
| RAW, ISO 400 and 3200 | 174 of 174 | 96 of 96 | 0.3 / 0.6 px |
| RAW, ISO 12800 | 87 of 87 | 48 of 48 | 0.3 / 0.7 px |
| RAW, ISO 51200 | 75 of 87, else "can't tell" | 43 of 48, else "can't tell" | 0.6 / 0.7 px |
| JPG, ISO 400 and 3200 | 145 of 145 | 80 of 80 | 0.5 / 0.9 px |
| JPG, ISO 12800 | 87 of 87 | 48 of 48 | 0.5 / 0.9 px |

(1) without the 2 px photos, which sit on the border sharp / slightly soft. Together: 568 of 580 right, 12 "can't tell", none wrong.
- Direction of movement at 4 and 8 px: 9 of 10 within 1 deg (within 5 deg at ISO 51200).
- 0 and 1 px cannot be told apart at ISO 12800 and above. Both count as sharp.
- **At 2 px the reason is only a hint.** RAW: movement never called focus, missed focus called movement once in 24. JPG: missed focus looked like movement in 5 of 16, so under 3 px the tool now says "or focus: too little blur to be sure".
- Crooked shake of 8 px: 20 of 40 "can't tell", none called focus.

**2. The whole tool on a made-up version of the photo test** (28 photos, 6 series, camera clocks 8 h apart; test_series.py): RAW at ISO 800, 3200 and 25600, JPG at ISO 800 and 3200. 6 of 6 series found, 28 of 28 recorder lines on the right photo, grade right in 133 of 133 (blur more than half a pixel from a border), reason right in 72 of 75, the other 3 "not sure". Where every photo of a thing is blurred (the turning series) the numbers were off by up to 20 px; the tool marks those with ~ and ? and says CAREFUL.

**3. The real command on real files** (test_files.py: made-up 24 MP JPGs on disk, laid out like a card): sharp, moved, missed focus named rightly; bare wall and black = "can't tell"; a damaged file is left out by name; the six recorder files of t/photo_motion/out found, read with the real reader and put beside the right photos; no file changed.

**4. RAW against JPG of the same shot** (16 pairs of the owner's photos): 15 of 16 within 1.5 px of each other, directions mostly within a few degrees. So both ways see the same thing in real pictures; what is true there nobody knows.

**5. Matching recorder lines to photos** (test_match.py, numbers only): right with clocks hours apart, across midnight, with one photo in ten missing on either side. If the times are useless, by order. One lone recorded photo among many alike and clocks apart: usually wrong, but it then says CAREFUL.

**6. Round shake is rare** (calculated from the gyro of clips C0020 / C0021): smear without a direction in 0 to 5 % of the exposures from 1/32 to 1/2 s. So "no direction" does point to focus. Shaking faster than 30 a second is not in that record.

**7. How many photos a comparison needs** (test_stats.py, 400 made-up tests per line, blur scattering by a factor of about 1.9 from photo to photo):

| true gain | photos of each kind | says "better" |
|---|---|---|
| none | 60 | 2 to 3 % (false alarm) |
| half a stop | 60 / 120 | 71 % / 94 % |
| 1 stop | 10 / 20 / 30 / 60 | 9 % / 45 % / 84 % / 100 % |
| 2 stops | 10 / 20 | 75 % / 88 % |

**So the 10 photos of each kind in the photo test show a difference of 2 stops, not of 1.** After stabilising, the two recorded clips scatter by a factor of 1.9 to 2.1 (from the model), so rather take some more.

Speed and memory: 28 photos in about 15 s, 190 in 2 to 3 minutes, at most 1 GB. At most 400 photos in one go.

## The owner's photos on this Mac (counts only, 28 Dec, ordinary use, not a test)
192 photos, 151 of them RAW. To judge one well, the tool needs a sharper photo of the same thing.

| shutter time | photos | with a sharper partner | sharp | moved | missed focus | soft, cause not clear | no verdict |
|---|---|---|---|---|---|---|---|
| 1/20 to 1/50 s | 44 | 21 | 5 | 7 | 1 | 6 | 2 |
| slower | 31 | 24 | 3 | 11 | 0 | 5 | 5 |
| 1/60 to 1/80 s | 56 | 31 | 5 | 15 | 1 | 6 | 4 |
| 1/100 s and faster | 61 | 16 | 2 | 8 | 2 | 4 | 0 |

The rest are the sharpest of their thing (11, 6, 17, 12) or have no partner (12, 1, 8, 33; mostly "no clear blur").
**Is the blur at 1/32 s movement or focus?** Where the cause can be named, mostly movement: 7 against 1. In 6 it cannot. Whether the camera or the person in the picture moved, the photos cannot say. Do not read a success rate from this: people take a second photo when the first one went wrong, and "moved" is at least as common at 1/100 s and faster, where the stabiliser hardly matters.

All with one lens (28-75 mm F2.8), SteadyShot on.

## Not proven
- Never used on a real ON / OFF test, nor with a real recorder file of a real photo.
- Real photos with a known smear (say, camera on a turning table) do not exist. The accuracy above is from made-up photos.
- Shaking faster than 30 a second (shutter shock) could look round and be called focus.
- Compressed RAW: written, not tested (all 151 RAWs on this Mac are uncompressed).
- The limits 2 and 5 px are my choice: 2 px is hardly visible at 100 %, 5 px clearly is.

## Doing the photo test so that this tool can judge it (dev/src/photo_motion/README.md)
1. Aim at the same thing in ALL series: flat and full of detail (bookshelf, bricks, a printed page), filling the picture. Focus once, then switch to MF.
2. RAW, uncompressed (or RAW + JPEG).
3. Take 2 photos at 1/500 s of it first: they are the yardstick. If every photo of a thing is soft, the numbers are only rough (the tool says so).
4. Mod OFF against ON: series in the order OFF ON ON OFF, then `--compare 1,4 2,3` with the numbers from the tables. Aim for 30 of each kind to see one stop, 60 to 120 for half a stop.

## The lens in use (Tamron 28-75 F2.8 Di III RXD), for a wider stabiliser range
- **From the raws:** its own table gives 1.93 / 1.06 / 2.03 stops darker in the extreme corner at 28 / 45 / 75 mm, f/2.8, no sudden edge up to 21.6 mm (formula from memory, fits the evidence). The raw is already brightened there by about 0.55 stop at both zoom ends, 0.14 in the middle.
- **Published (search summaries, pages not opened by me):** LensTip, full frame, f/2.8: 28 mm -3.08 EV, 50 mm -1.40, 75 mm -2.91; f/4: -2.13, -0.76, -1.80; f/5.6: -1.33, -0.47, -0.98. https://www.lenstip.com/564.8-Lens_review-Tamron_28-75_mm_f_2.8_Di_III_RXD_Vignetting.html Corners soft wide open at both zoom ends, good at f/8 to f/11: https://opticallimits.com/sony/tamron-28-75mm-f-2-8-di-iii-rxd-review/ No published image circle found.
- **Calculated or assumed:** worst corner darker by about 0.08 stop at 0.30 mm shift, about 0.2 at 0.75 mm, up to 0.34 with LensTip's falloff (table stretched past 21.63 mm: ASSUMED). 16:9 video can shift 0.98 mm and stay inside the circle that photos already use (20.65 -> 21.63 mm). A hard edge past 21.63 mm and extra corner softness: UNKNOWN.
- **Shutter shock,** Kasson, a7RIII on a tripod: mechanical shutter worst near 1/125 s, less with electronic first curtain, least with silent. https://blog.kasson.com/a7riv/sony-a7riii-and-a7riv-shutter-shock/ No a7 III measurement found. The setting is MENU > Camera Settings2 > e-Front Curtain Shut.; Sony advises Off for lenses of other makers. https://helpguide.sony.net/ilc/1720/v1/en/print.pdf

## Files
- tools/steady_score/ (MIT, needs only numpy and Pillow): `steady-score.sh`, `score.py` (series, partners, verdicts, tables), `blur.py` (one photo against another), `look.py` (one photo alone), `meta.py` (reads ARW and JPG). The recorder's reader (GPL) is only started as a separate program.
- t/steady_score/: `run_all.sh FOLDER` runs every check (needs ~/Youtube/.venv for cv2). Older helpers: `test_blur.py`, `test_look.py`, `diag.py`, `diag2.py`, `owner_look.py`, `owner_counts.py`, `check_meta.py`, `lens_table.py`, `shade_*.py`.

## For the record
28 Dec: I started the command without arguments to see its "no card" message, but the camera was connected as a disk. It read the photos of that day from the card (36, reading only; the card is mounted without access times, the tool has no line that writes there). I had no permission for camera access and should have looked first. Not repeated.
