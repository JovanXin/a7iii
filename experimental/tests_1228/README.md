# Test pack, 28 December

Your `gyro_test3` pack (it ran on your camera on 27 December), unchanged, plus three new mods at the end of the list. 35 mods. All three start OFF.

| New mod | What it does | Time |
|---|---|---|
| **RAW Test** (page 5 of the list) | takes the first RAW pictures out of 4K movie mode and measures your cards. **Start here.** | 10 min |
| **Photo Motion** (page 4) | records what the stabiliser does around each photo: shows why some 1/30 s photos are not sharp. Changes nothing. | 20 min |
| **Steady Wide** (page 6) | lets the sensor move further, in video and in long photos | 20 min |

**None of the three has ever run on a camera. They were tested in simulated processors with Sony's own code.**
Use only one of them at a time, and leave Motion Log, Pre-Capture and RAW Probe OFF meanwhile.

## Load
1. Battery out for 10 seconds, then back in.
2. In Terminal:

```bash
~/a7iii-mods/experimental/tests_1228/load.sh
```

## Test 1: RAW Test
Read `src/raw_test/README.md` first: it has the steps, one by one. In short:
1. Two cards without anything important on them, camera on a table, a scene that does not move.
2. Movie mode, 4K, 24p. MENU, MODS, RAW Test: Pictures **None**, Mod Status **ON**, leave the menu. It measures your cards (one minute). Then OFF.
3. Camera menu: APS-C/Super 35mm **On**. RAW Test: Pictures **All 5 kinds**, Card speed test **No**, **ON**, leave the menu, hands off.
4. The box ends with `DONE - 5 PICTURES SAVED`. Then the same with APS-C/Super 35mm **Off**.
5. Copy the `RT...` files of both cards into a folder `rawtest` on the desktop:

```bash
~/a7iii-lab/re_venv/bin/python ~/a7iii-lab/tools/raw4k/rawtest.py ~/Desktop/rawtest --out ~/Desktop/rawtest_pictures
```

**If the box says `STOP - TAKE THE BATTERY OUT`: do that first, before anything else.**

## Test 2: Photo Motion
Steps in `src/photo_motion/README.md`.

## Test 3: Steady Wide
Steps in `src/steady_wide/README.md`. **A knock, buzz or tremble: Mod Status OFF at once, battery out, stop using it.**

## Back to normal
Mod Status OFF for each mod. Taking the battery out removes everything. ERR in the list means that a mod refused to start and changed nothing.
