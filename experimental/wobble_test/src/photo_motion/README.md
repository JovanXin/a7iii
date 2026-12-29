# Photo Motion (Sony A7 III, firmware 4.04)

Records what the stabilised sensor does around every photo. It only reads: photos, stabiliser and settings stay as Sony made them. RAM only, starts OFF, gone when the battery is taken out.

**Never tried on a camera. So far only simulated, with the finished mod file, Sony's real libraries and a made-up camera (see "What was tested").**

## What it saves
Around each photo, from 1 s before it to 0.3 s after it, 240 times a second. Photos that follow each other closely go into one file, with the time between them.
- **The four packets the stabiliser chip sends to the camera anyway, unchanged.** In them: the sensor's real place and the place the chip wants, the turning speed, the pull values, Sony's pan flags, the limit in use, and around the exposure the chip's own faster record (up to 500 a second).
- **What the camera says at the same moment:** shutter time, release running or exposing, mechanical / first curtain / silent, what it told the chip to do with the sensor before the exposure (centre it, hold it, go on), focal length, type of lens, the limits for photos and for live view with the numbers behind them.
- **Once after ON, and again in every file:** the camera's copies of the chip's settings pages 4, 5, 6 and 16 and what it last sent of them, the settings for centring, and the two sets of numbers behind the limits.

Files on the card, folder MOTION: `P` + time + `.PHM` for photos (about 75 KB for one photo), `S` + time + `.PHM` once after ON with the settings alone.

It writes only in a quiet moment: not while filming, not while a photo is taken, and not before 3 s + 1 s per photo + the longest shutter time have passed since the last photo (30 s + that time at most). If a photo starts while it writes, it stops, and later writes everything again under a new name.

## Limits
- One file holds 51 s. Take no more than about 40 s of photos in one go, then wait 25 s.
- 100 files for each time it is switched ON.
- Do not run it together with Motion Log or another recorder. Steady Range and Steady Wide may be ON; the reader says whose limits were in force.

## The photo test
About 20 minutes. The mod is in the pack `~/a7iii-mods/experimental/tests_1228` (load it with its `load.sh`). Normal E-mount lens around 35 mm, card in, mode M, ISO AUTO, **SteadyShot ON**, Motion Log and other recorders OFF, Steady Range and Steady Wide OFF.

| Shutter | Silent Shooting | e-Front Curtain Shut. |
|---|---|---|
| mechanical | OFF | OFF |
| first curtain | OFF | ON |
| silent | ON | (does not matter) |

1. MENU, **MODS**, **Photo Motion**, **Mod Status ON**. It must say ON, not ERR. Go back to the picture and wait 5 s.
2. **Mechanical, single photos, hand-held:** three photos at 1/8 s, wait 25 s; three at 1/4 s, wait 25 s; three at 1/2 s, wait 25 s. Just before some of the presses turn the camera slowly and on purpose, so that the sensor is off centre.
3. **One photo of 1/2 s each**, also with a slow turn just before the press: first curtain, silent, silent with continuous shooting, mechanical with continuous shooting. Wait 25 s.
4. **1/32 s (1/30 on the dial), hand-held, aiming at one thing:** 10 mechanical, about one every 2 s, wait 25 s. The same 10 with first curtain, wait 25 s. The same 10 silent, wait 25 s.
5. **The three series of step 4 with the camera on a table**, SteadyShot still ON. This separates the shutter's own vibration from your hands, and shows what the gyroscope says when nothing moves.
6. **Pan test**, next section. Wait 25 s.
7. One short burst (about 10 photos) at 1/30 s. Wait 25 s.
8. Mod Status OFF, wait 5 s, camera off, card into the Mac:

```bash
~/a7iii-lab/re_venv/bin/python ~/a7iii-lab/dev/src/photo_motion/photo_motion_read.py --short /Volumes/*/MOTION/P*.PHM
```

Look at the photos at 100 % and compare them with the line STEADIEST FIRST of each series.

To try Steady Wide or Steady Range: steps 2 and 4 with it OFF, then with it ON.

### The pan test
By the chip's program, a photo that starts while you turn the camera gets no stabilising in the direction of the turn: Sony has switched that axis off, and it seems to stay off for the whole exposure (notes/pan.md, section 4). This shows whether that is true.
1. First curtain, single photos, **1/60 s**.
2. Turn slowly and evenly to one side, 5 to 10 degrees a second: a quarter turn in about 12 s. Take 5 photos on the way, about one every 2 s. Do not stop or turn back in between.
3. Wait 25 s. Take 5 photos standing still, aiming at one thing. Wait 25 s.
4. The reader ends the file with a line PAN DETECTOR.
   - "it stood still in: photo 1 (left/right), ...": the notes are right, those photos were not stabilised to the side.
   - "it MOVED in: ...": the notes are wrong.
   - No such line for the turning photos: the axis was not switched off. Turn a little faster or longer before the first photo (it takes a bit more than 1 degree in one direction).
   - "cannot tell (at the limit)" or "cannot tell (no step 4)": that photo does not count.

   The five photos standing still should have no such line.

## The reader
`photo_motion_read.py [--short] [--settings] [--csv] FILE.PHM ...` (needs numpy)
- `--short`: one line per photo and a comparison of the series. Without it, everything it knows about each photo:

| Line | Meaning |
|---|---|
| Straying | how far the sensor was from where the chip wanted it, inside the exposure, in pixels |
| Left over against the gyroscope | how much of your movement was left in the picture, with and without the stabiliser. Needs the table series, or a series of 8 s and more aimed at one thing |
| Jump to the centre, Swing | what the sensor did between the press and the exposure, and whether it was still swinging |
| Before / Start / End | where the sensor was |
| Moved to the centre | whether it went to the centre before the exposure |
| Following, pull | how much of the movement the chip answered (1 = all), and how strongly it pulled back to the centre |
| Pan detector | was an axis switched off, and did its place stand still |
| Limit, Exposure, Live view | how far the sensor could go, how long it was at that limit, and whose numbers were in force |
| Before the exposure | centred, held or went on: what the camera chose and what the sensor did |

- `--settings`: the camera's settings of the chip against our stored copy, and the chip's own stop for the sensor.
- `--csv`: also a table per photo.
- `--mlg 0.5`: takes half-second pieces of a Motion Log clip as if they were photos.

## If the page says ERR
It did not go ON and nothing is running. The log `/tmp_bt/mods/photo_motion.log` has a line `pm_refused` with the reason: 1xx another firmware's library, 200 to 202 another camera program, 3xx no memory, 500 no thread. "Photo Motion: press again" after OFF: it was still writing, press once more.

## What was tested (all simulated)
`test_photo_motion_unicorn.py` runs the finished file under both loaders. The camera's memory is mapped read-only there, so a single write by the mod would stop the test.
- Six kinds of photo (mechanical, first curtain, silent, 1/500 to 1/2 s): every packet kept, unchanged, none missing.
- Refuses when any library function, the camera program or the firmware mark differs, and when memory, thread or any of its views is missing.
- Bursts, photos far apart, a photo that starts while the file is written.
- Sleep and playback (no packets), a movie right after a photo, OFF at once, OFF during a photo, ON again, camera words that hang.
- No card, full card, two cards. Looks 10 to 20 ms late, half-written packets, PAL, the camera's clock starting again, 8 s and 60 s exposures.
- Beside the real SteadyRange.mod and the real SteadyWide.mod, each switched ON before or after it: every packet, the right limits, and their numbers back after OFF.

`test_photo_motion_read.py` checks the reader against a made-up camera whose movement is known, and against six real clips.
- Straying at most 0.1 px off in 24 mixed photos. Straying, left over and following right in 60 photos that end far off centre.
- Following at most 0.03 off. The order STEADIEST FIRST right in three bursts of 10.
- The limits from the lens table: the same as Sony's own routine in 120 of 120 cases, half of them with Steady Wide's numbers.
- The pan test: an axis that is held, one that moves all the same, one at its limit, a silent photo, and standing still.

## What is not proven
- Everything on a real camera. The addresses come from the camera's program and from saved memory.
- Which photos have the chip's "exposing" step, and how well it fits the real opening of the shutter. Silent single photos seem to have none; their times then come from the camera's words and are some ms off.
- "Turning astray" and the absolute size of "left over": their scales are worked out (the gyroscope's to about 4 %).
- Whether a busy camera lets the mod look every 10 ms. The reader counts missing packets.

## Risks
- It cannot change a setting or the stabiliser, but it does use the card. It waits until Sony has long finished, as Motion Log does.
- One thread does both jobs, so packets can be missing in the moments in which it writes. A photo that starts then is kept, but its first moments can have gaps.

## File layout
Little-endian, except the packets, which are as the chip sends them (big-endian).
- 64 bytes: `PHM1`, size of this part, version 1, number of settings blocks (12), number of slots, bytes per slot (192), clock, time of saving, photos, half-written packets met, packets lost because the memory was full, looks, longest pause between two looks, start, end, file number.
- 12 blocks of 16 + 256 bytes: page, sent or not, address, address in the camera's own list, the bytes. Pages 4, 5, 6, 16; 0x100 = item 0x170000, 0x101 = item 0x030099, 0x102 = lens table with its focal lengths, 0x103 = item 0xf0024.
- Slots of 192 bytes: 64 bytes of the camera's words (`struct slot` in photo_motion.c), 128 bytes packet.

## Build and tests
```bash
source ~/a7iii-lab/tools/kitenv.sh; export PY RE_PYTHON=$PY
cd ~/a7iii-lab/dev/src/photo_motion
$PY build_photo_motion.py
$PY test_photo_motion_read.py             # 11 groups, a name runs one of them
bash ~/a7iii-lab/t/photo_motion/chain.sh  # the mod, 9 groups under both loaders
```

Licence: GPL-3.0-only. Reading the packets and writing files come from Motion Log, helper files from Abet Llacer (cinema_common).
