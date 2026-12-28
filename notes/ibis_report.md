# A report from the stabiliser's logs (agent F, finished 27 Dec 2026, 23:32)
Marks: [M] measured in the files, [C] calculated, [code] read in the program, [sim] simulated, [G] guess. Nothing ran on the camera, no mod built.
Own files: tools/ibis_report/, t/ibis_report/, this note. Nothing else was changed. No background program, no virtual camera place held.

## 1. How to run it
```
~/a7iii-lab/tools/ibis_report/ibis-report.sh FILE_OR_FOLDER... --out FOLDER
~/a7iii-lab/tools/ibis_report/ibis-report.sh --split FOLDER --out FOLDER
~/a7iii-lab/tools/ibis_report/ibis-report.sh --compare ON_FOLDER OFF_FOLDER --names "ON" "OFF" --out FOLDER
```
Writes report.html (graphs, tables) and report.txt. Every line says measured or calculated. It uses the shared converters as they are (dev/src/motion_log_fast, tools/motion).
- **--split** sorts the clips of one folder by the limit written in each file: wider than Sony's against Sony's own. Nobody has to remember which clip was which, and it says so if the mod was not at work.
- The limit is followed through the clip (zooming changes it), and the report says "Sony's own", "1.5 times Sony's own" or "less than Sony's rule". Sony's rule: 5.234 um for every mm, never over 500 um (steady_wide.md).
- The comparison says "within the noise", "can't say" (shake more than 25 % apart), or "better/worse by x stop", and "only a hint" under 3 clips of each.
- It is about video and live view. Photos have their own limit; only silent photos taken one at a time run on the live view limit [code, silent.md]. It never tells how sharp a photo gets.

**Filming ON against OFF:** 3 clips each, in the order ON OFF OFF ON ON OFF, 20 to 25 s, standing still, same focal length (35 to 50 mm), Test data ON. Not walking: there about 90 % of the quick shake stays whatever the limit is (pan.md section 3), so a difference can't show.
Test data ends after 6000 packets, about 25 s [code]; after that the limit still holds as long as nobody zooms, gain and switch-off are unknown.

## 2. The six clips
All six ran with Sony's own limit.
| Clip | Length, pictures | Packets missing | Focal, live limit | At the limit | Switched off by Sony, up/down, left/right | Follows quick shake (5 to 12/s), up/down, left/right | Real place behind the wanted one | Vibration | Pans |
|---|---|---|---|---|---|---|---|---|---|
| C0001 | 15.7 s, 939 | 0.9-2.2 % | 33 mm, 172 um | 27 % | 23, 52 % | 93±4, 93±3 % | 1.5, 3.0 ms | sensor 22.5/s 6.7 um, 25.5/s 2.9 um | to 58 deg/s |
| C0002 | 16.4 s, 982 | 1.4-3.0 % | 28, 148 | 40 % | 26, 74 % | can't tell | 2.3, 3.3 | none | to 51 |
| C0003 | 11.4 s, 685 | 0.4-3.2 % | 33, 172 | 50 % | 41, 75 % | can't tell | 1.5, 2.4 | gyro 17.1/s | to 101 |
| C0004 | 9.3 s, 555 | 0.2-2.2 % | 33, 172 | 27 % | 30, 64 % | 97±2 %, can't tell | 1.2, 2.2 | sensor 30/s 0.75 um | to 72 |
| C0020 | 9.3 s, 555 | 1.8-3.1 % | 42, 219 | 6 % | 14, 4 % | 96±2, 96±2 % | 1.2, 1.8 | gyro 6.5, 11.5, 39/s | none |
| C0021 | 11.9 s, 712 | 0.8-2.2 % | 28-30, 148, from 8.1 s 156 | 38 % | 34, 78 % | can't tell | 2.1, 2.6 | gyro 13/s | to 94 |

- No picture is missing. Gain 0.953 on both axes in every packet that counts (both gain words 0x7a00). In C0020 and C0021 only 131 of 546 and 164 of 710 packets count, the others hold fast words in that place.
- Photo strengths, first 6 6 and second 4 4, constant except C0020: the second falls to 3 at about 6.5 s and is back at 7.4 to 7.7 s (agrees with photo_pull.md).
- The furthest place the chip asked for equals the live limit in every clip (172, 149, 172, 172, 219, 156 um), so 1/256 mm and 0.1831 um per step are right [M].
- 100 % following = the picture stands still; the scale itself is known to ±4 %, the same for all clips. Quick shake is followed 1 to 3.5 ms early (the pull to the centre makes it look early).
- Slow shake (1 to 4/s): C0020 88±2, 90±2 %; C0001 up/down 71±6 %; others can't tell.
- How far the picture runs in 1/8 s, usual value with / without SteadyShot [C]: C0020 17 / 66 um; C0001 558 / 585, C0002 669 / 718, C0003 1181 / 1306, C0004 808 / 842, C0021 947 / 1015.

## 3. The switch-off while turning
While Sony's pan flag is set (packet id 8, bit 1 of byte 0x45 up/down, 0x3f left/right) the sensor follows **0.00** of the shake and runs back to the centre at 3.5 to 3.7/s, in all six clips [M, t/ibis_report/panoff.py]. The shares in the table agree with pan.md within 1 point.
What it costs: little in video, because the 0.30 degrees are already used up when it switches off. It matters for photos taken while the camera turns (pan.md sections 1 and 4).

## 4. Fast gyro words: what the shared converter gives (its 19:04 version, unchanged)
Records the chip made while the fast mode ran: C0020 about 6126, C0021 about 7869.
| | C0020 | C0021 |
|---|---|---|
| Old rule, pieces under 8 pictures dropped | 85.1 % | 90.2 % |
| Shared converter now | 5808 = 94.8 %, 29 pieces | 7592 = 96.5 %, 35 pieces |
| My one-clock version (proposal, t/ibis_report/one_clock.py) | 5974 = 97.5 % | 7815 = 99.3 % |

Still missing in the shared version: packets that never reached the file 33 of 2203 (1.5 %) and 9 of 2830 (0.3 %); packets it can't give to a picture 26 (1.2 %) and 39 (1.5 %); pieces under 3 pictures or fitting several ways 132 records (2.2 %) and 121 (1.5 %); cut ends 22 and 12 records.
- **Fault in the shared version:** C0020 pictures 53.0 to 54.9, 15 of 5808 readings are wrong (a packet put into the neighbouring picture, 75 steps off instead of 1). C0021 pictures 687.6 to 688.2, 8 readings one place (1.5 ms) early. All others are identical to mine.
- One clock against Sony's own 60/s numbers: 533 and 701 pictures, median difference 0.43 to 0.54 steps, correlation 0.9999 and 1.0000.
- Checked without Sony's numbers: tilt, never used for placing, fits 3 to 4 times (C0020) and 1.6 to 2.2 times (C0021) better than one picture off. With 5 % of packets thrown away and 10 % delayed up to 5 ms: 0 to 2 of about 2030 (C0020) and 0 of about 2660 (C0021) placed wrongly. Nothing is invented; what can't be dated stays out.
- The one-clock version was finished before the message not to redo this. It changes nothing of theirs and the report does not use it. 667/s only.

## 5. Timing
- Order in a picture: packet id 8, 5, 6, 7 at 0, 1/4, 1/2, 3/4 of it (4.17 ms apart). By the fast words the filling is even to 0.1 ms, except id 5, whose words end 2.5 ms early.
- A packet is seen late: middle 3.7 to 6.9 ms after its even place, 95 % within 11 to 14 ms, because the mod looks every 10 ms or so. Never use arrival times.
- Chip and pictures run off one clock: 11.12222 records per picture, to ±0.4 millionths.
- Sony's own number of a picture is on average 4.1 ms newer than the last whole fast reading in the same packet.
- **The 0.1 s is no clock error.** motion_gyroflow.py subtracts CLIP_LATE = 0.1 s on purpose (first picture of the clip; really 0.17 s in one clip and 0.02 s in the other).
- **The .gcsv is not the gyro:** it holds the camera's turning minus what the sensor took out. t/steady/fastfit.py and pull.py used it as gyro and could not work. Use log.runs, log.fast or the raw packets, placed in pictures.
- Real against wanted place needs no clock, both are in every packet: 1.00 to 1.01 times, 1.2 to 3.3 ms behind.
- The gyro's zero must come from rests() in motion_gyroflow.py. The middle value of a clip is wrong by up to 14 deg/s when the camera turns a lot (C0002, C0021).

## 6. Were Sony's settings put back? Yes, by the log
The log is on this Mac: ~/a7iii-mods/camera_logs/logs_20261227_190107/motion_log.log. Both clips: ml_fast_on 2, ml_fast_sent 2, ml_fast_off 0. ml_fast_off is 0 only when the copy and the "sent" copy hold Sony's bytes and the sender is parked again [code, motion_fast.h].
More proof from the chip itself: the first 80 ms of C0021 (22 packets) hold no fast words, so the chip was back to normal after C0020 [M]. After C0021 there is only the log's word.

## 7. What a better log should save
| Save | It would answer |
|---|---|
| Pan flags, limit, gain, photo strengths once per picture, without Test data | the same report for clips over 25 s |
| Wanted place 240 times a second in the normal format | motor lag without Test data |
| A number that counts packets, or a look every 4 ms | no lost packet, none without a sure time |
| The camera's limit words (PA 0x04613fae video, 0x04613fba exposure, 0x04613fb8 lens table, 0x04613fbe focal x 16) and the lens type (PA 0x0431fb50) | which limit was the smallest |
| Which mods and options were on, SteadyShot on or off | ON and OFF can't be mixed up for any mod, not only the limit |
| The moment of the clip's first picture | replaces the guessed 0.1 s |
| Shutter time and picture rate | real blur instead of "a 1/8 s shutter" |

## 8. What was checked
All in t/ibis_report, run from ~/a7iii-lab with re_venv/bin/python; results in t/ibis_report/out.
- `test_report.py`: 61 checks on made-up clips with a known answer, ALL PASS (test.txt). Among them following share, delay, limits, a zoom in the middle, pull changes, pan, vibration, sensor lag, switch-off, mixed folders, damaged files.
- `test_report.py truth`: a limit twice as wide is found as 0.2 to 0.4 stop better. That is what identical shake in both sets gives too, to about 0.1 stop (truth.txt).
- `test_report.py rate 10 SEED`: two sets without a true difference, about 300 comparisons, 1182 verdicts: 7 said better or worse (0.6 %). Before a difference in shake counted as uncertainty it was 4 of 23 with 1.2 times the shake (rate.txt).
- `smallest.py`: by the real scatter of the calm part of C0020, 3 clips of 20 s on each side show differences from about 0.25 to 0.3 stop. video_pull.md expects 0.6 (1.5x), 0.9 (2x) and 1.0 (Max) while standing at 42 mm [sim]. Only 5 calm seconds of one clip were there to judge from (smallest.txt).
- The six clips are unchanged (check sums before and after). The pages were looked at (a.png is C0021, b.png a made-up comparison).

## 9. Not proven
- No real ON against OFF pair exists yet. The comparison has only seen made-up sets, and C0020 against C0021, where it rightly refused.
- The scale of the gyro (±4 %), see follow.md. With the 60/s gyro (C0001 to C0004) following of quick shake reads a little too high.
- The clip's first picture (0.02 to 0.17 s). The constant words 111, -185 and 8 in the fast record [G: the gyro's zero].
- The 2000/s mode has not been seen in a real clip.

**For the owner's test:** the pack ~/a7iii-mods/experimental/steady_test has both Motion Log and Steady Range. Steady Range has never run on a camera. Steady Wide is in no pack; its README asks for 2 clips each and does not mention Test data, 3 each are needed for more than a hint.
