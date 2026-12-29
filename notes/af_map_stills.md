# AF map: photo autofocus (AF-S, AF-C, bursts), A7 III fw 4.04
28 Dec 2026, checked 29 Dec by the main session (last section). Nothing built, nothing run on a camera. No change below has been tried on one.
READ = code followed at that address. GUESS = my reading of names or numbers. RAN only where another note is named.
Core = `fw404/av-cam.bin` (0x635C6000, PA = VA - 0x60000000). Tuning values come from the lab's copy of the settings memory, not from the real camera.

## Result
1. **AF-C predicts in photos, also between burst frames** (movie does not, `af_map_movie.md`). It fits a straight line through up to 16 past measurements. READ
2. **Bursts freeze above F11 because of one number:** 0x63d52d76 holds 115, meaning F11.5. Photos at F13 or smaller are marked unusable and the lens stays. READ
3. **"Focus Priority" aperture drive is only a name here.** The core tests for value 2 only, and 2 is Silent Priority, already in the menu. READ
4. AF-C sensitivity is five rows of times and windows. No hidden level, but any row can hold own numbers. READ
5. **AF-S without the final back-and-forth exists and is switched off** by a tuning byte. READ
6. All four burst speeds use the same focus code. Speed only decides where the measurement comes from. READ

## 1. Photo AF in seven steps
| | AF-S | AF-C | Where |
|---|---|---|---|
| 1 | half press; kind 3 = phase move plus contrast scan | kind 1 or 2 = phase only, no scan while phase data is valid | 0x63803d3c, 0x6382f870, 0x635cdcc0. READ |
| 2 | 693 points (33 x 21) give a defocus; aperture opened to F5.6 or F8 while searching | the same measurement for every live-view frame | 0x63858400; 0x637f2c58. READ |
| 3 | one point wins. Window order: face, eyes, tracked object, AF area | the same, but inside a depth window round the expected focus (section 5) | 0x6384fe8c. READ |
| 4 | lens goes near the subject | every measurement is stored: defocus, lens position, time | 0x63823a24; ring 0x642bd314, 16 records of 0x128 bytes. READ |
| 5 | short contrast scan | line fit gives the focus at the moment of the next exposure | 0x6381c578; 0x6384dbe4. READ |
| 6 | move to the contrast peak, then locked | lens sent there, again and again | 0x63824e44; 0x6384d038. READ |
| 7 | photo | burst: each photo gives a new measurement, a new fit and a new lens target before the next one | 0x63840ca4, 0x638412bc -> 0x6384b3bc. READ |

- Native E-mount lenses use this path. The `PhaseAF::CPafState` machine named in the brief runs only for adapted lenses (type 2 at 0x6420fcfc). READ
- Lens target clamp: 0x6382c23c. Contrast scan towards one end: 0x6382c9c0. Last lens call for all: 0x63d16d42 -> 0x63d18c36. READ

## 2. Bursts above F11: what freezes the focus
| Step | Where | |
|---|---|---|
| The photo's f-number x 100 is stored with the photo (F11 = 1100, F13 = 1300; table 0x63e7a7e2) | 0x63ba281c -> 0x63bcecf0, read at 0x63840ca4 | READ |
| **Test: f-number x 100 < 10 x 115** | 0x63d0e926; the 115 is `movs r0,#0x73` at **0x63d52d76** | READ |
| If not: the measurement is marked "aperture too small" (record +4) | 0x6384c238 | READ |
| Marked records are left out of the fit | 0x6384d364, 0x6384d704 | READ |
| Newest record marked: kind 4 = no new target for a photo, so the lens stays | 0x6384c974 -> 0x6384c99e, 0x6384d202 | READ |
| The half press uses the same test and chooses another AF state for the first photo | 0x63cf5694, 0x637f0ad4 | READ; meaning GUESS |

- It fits Sony's guide: above F11 in Hi+, Hi and Mid, focus stays where the first shot put it (`af_newer_bodies.md`).
- Second limit, for live-view frames: aperture code below 0x1730 = F12.07 (0x63d52d70, `af_map_movie.md`). Photo live view normally closes no further than F11 (0x63b732ee, 0x63b732f8); during a burst F16 is allowed (0x63dbb83a). READ
- **Can it be changed? Yes, by number:** see section 4, chance 1. All users of the 115 move together. Whether phase data at F13-F22 is good enough: only the camera can show.
- Flash and silent shutter: I found no test for them in the focus code.

## 3. The "Focus Priority" aperture drive lead (settings +0x304)
- Stored 0, 1, 2 = Normal, AF priority, Silent priority, sent to the core as 0, 1, 2 (libObj 0x47b1ec, 0xab35d4). READ
- The menu item Aperture Drive has two entries. **The second one sends 2** (viewUnified2 0x47aa88), so 2 is Sony's Silent Priority, not the A9's Focus Priority. READ
- The rule function 0xb3f520 at 0xb4d93e, 0xb525d2, 0xb52b1c, 0xb52c4e forces **AF priority back to Normal**. It says nothing about 2. READ
- Who reads the flag: focus code 0x637caa24 (limits look-ahead to 200 ms when the aperture has more than 6 steps to go) and exposure code 0x63b93828, 0x63b9af80, 0x63b9e79e (photo aperture command, live-view aperture limits, aperture moved in other steps). **All test "== 2".** READ
- So: setting 2 is enough, but it only gives Silent Priority. **Value 1 behaves like Normal.** Nothing here opens the aperture between burst photos or lifts the F11 limit. READ
- What could go wrong with 2: slower aperture, less look-ahead, so AF-C may follow worse. No gain for tracking. GUESS

## 4. Best chances for someone shooting people
None of these write into a saved area. Code and tables below lie under all 168 areas (lowest 0x6433ab40, list 0x64707ec8, checked).
| | The owner would notice | Change | Label, risk |
|---|---|---|---|
| **1** | AF-C keeps following in bursts at F13 to F22 (studio light, bright sun) | 0x63d52d76: `73 20` -> `e1 20` (F11.5 -> F22.5). For live-view frames also 0x63d52d70: `41 f2 30 70` -> `41 f6 00 10` | test READ, effect GUESS. The second change also acts in movie. Phase data may be too weak and give soft frames |
| **2** | Focus stays on the person when someone walks through or the face is lost for a moment. Example for Standard: hold 1.5 s, ignore nearer things 3 s | 0x63e253ac: `90 01 00 00` -> `dc 05 00 00`; 0x63e253b4: `20 03 00 00` -> `b8 0b 00 00`. Burst twin: 0x63e2513c: `f4 01 00 00` -> `dc 05 00 00`; 0x63e25144: `20 03 00 00` -> `b8 0b 00 00`. Fast subjects use row 4, so put the same values there (0x63e253d4, 0x63e253dc; burst 0x63e25164, 0x63e2516c; stock 200, 300, 300, 300) | READ. Small. Row 4 is also menu level 4. A wrong first lock is held longer. Level 1 in the menu already gives 2 and 5 s, but with a narrower window |
| **3** | AF-S lands in one move, without the back-and-forth | private copy of 0x6462a0c6, slot 0x64755fbc: byte +0x7b `0a` -> `2a`: **not enough alone, it still refuses** (RAN, last section). What works: copy of 0x6461ac26 (slot 0x64759028), byte +0xec -> `ff`, which skips all checks | switch RAN, both bytes are read through the slots (0x635cddcc, 0x635cddf4); effect GUESS. Small. Less exact focus, because the contrast check is gone |
| **4** | Focus also between the frames of a bracket | same private copy, byte +0xc0: `00` -> `01` (`ff` = never) | READ (0x63840b50). Small. Slower bracket |
| **5** | A fence or people in front never win in photos | own near limit, `af_map_aids.md` section 3 | photo part RAN there |

- No mod needed for more sharp burst frames: "Priority Set in AF-C" = AF makes each photo wait for the lens (section 7).
- **First step for all:** a read-only log of the 16 records at 0x642bd314 after a burst. It shows the real spacing, noise, prediction error and the mark of section 2.
- Code changes: the core's instruction cache may keep the old bytes (known risk from the aids note). Undo = stock bytes.

## 5. AF-C tracking sensitivity
Table 0x63e25350 normal, 0x63e250e0 probably in bursts (GUESS). Row = 0x28 bytes, level 1 first (order GUESS, table is monotone). Chosen at 0x63851e66. READ
| Level | Window in front / behind (+0, +1) | Hold when the subject is gone (+0xc), ms, normal / burst | Nearer thing ignored (+0x14), ms | In window until locked (+0x10), ms |
|---|---|---|---|---|
| 1 Locked on | 60 / 50 | 2000 / 2100 | 5000 | 300 |
| 2 | 70 / 50 | 800 / 900 | 2000 | 200 |
| 3 Standard | 70 / 70 | 400 / 500 | 800 | 200 |
| 4 | 90 / 70 | 200 / 300 | 300 | 150 |
| 5 Responsive | 100 / 100 | 100 / 100 | 100 | 100 |

- Windows are tenths of the focus tolerance (0x6385274c). Users: hold 0x6384f88c, lock 0x6384f458, up to 5 hits in a row 0x6384f5c4. READ
- **Standard (level 3) uses the row of level 4 when a speed value passes a limit** (0x63851e7a). READ; that it is the subject's speed: GUESS. Extra tables by speed: 0x63e25260, 0x63e251a8, 0x63e25454, 0x63e25314. READ
- Sensitivity only decides "keep the old subject or take the new one". I found no use of it in the prediction. +0x1c and +0x24: users not found.

## 6. Prediction numbers
| What | Value | Where |
|---|---|---|
| History | 16 measurements, at most 650 ms back | 0x642bd314; 0x6384daca. READ |
| Two line fits side by side | long: at least 200 ms and 8 records; short: 100 ms and 4 | 0x6384dc5e, 0x6384dc74. READ |
| Fit | constant speed, outliers dropped, more than 3 good records needed | 0x6384d704, 0x63d119b8. READ |
| Long -> short | long fit worse by more than 5.0 units once, or 1.0 three times | 0x6384e278. READ |
| Uneven speed | thresholds 700 / 500, three times in a row | 0x63d120ca. READ |
| Look-ahead | next exposure plus delays; move time worked out up to 3 times | 0x6384cd88, 0x6384b3bc. READ |
At 10 frames/s the short fit spans about 0.3 s, so a sudden stop or turn shows up late (my arithmetic). Newer bodies' tuning is unknown, so I propose no new values before a log.

## 7. Bursts
- Where the measurement comes from (0x638409f0): the photo's own phase data, or one live-view frame between photos if the time is long enough. READ. Which speeds get which: GUESS (Hi+, Hi, Mid the photo; Lo live view).
- Focus between photos needs: AF-C or AF-A, drive mode burst (core 1, 0x13 or 0x21), no focus hold, and a lens that reports feature 0x4a or 0x34 (0x63d1e644). READ
- Waiting (0x6384148c, limit 0x6384b4cc): AF = waits, at most 8 sensor frames. Release = does not wait. Balanced = waits only if the move fits its limit (live view: 4 frames, 0x63d19914). READ
- The camera always waits when a time value is above 4000 ticks (0x646f7af0, 2 ms). GUESS: exposures longer than 1/500 s.

## 8. AF areas and micro adjustment
Picture = 640 x 428 units, point step 18 x 20 (`af_map_aids.md`). Builder 0x638429a0. Boxes READ, names GUESS.
| Mode | Box in units |
|---|---|
| 1 Center | 83 x 58 |
| 3 Flexible Spot S / M / L | 28 x 22 / 58 x 42 / 88 x 62 |
| 12 Expand Spot | 28 x 22, then 56 x 44 around it |
| 11 Zone | 3 x 3 positions of 292 x 200, middle third first |
- **A smaller spot is only four numbers:** halves 14 and 11 at 0x63842a56, 0x63842a5a, 0x63842a5e, 0x63842a64. With 9 and 10 it holds about one point; below that it can hold none. The frame on screen would stay size S. READ, effect GUESS
- Micro adjustment (settings +0x5cc to +0x5df): the only AF readers I found, 0x6383dcbe and 0x637c7d84, belong to the adapted-lens path. So nothing for E-mount lenses, wide or tele (GUESS). An own offset would have to go into the defocus, or the next measurement undoes it.

## 9. Present but off or unused
- One-move AF-S (0x635cde3e, 0x635cde50). Its checks: face or animal AF, F-number above 6.3, defocus too large, lens id 0x8019 or lens kind 4 only, gain. READ
- Two more burst modes, 0x13 and 0x21, are handled by the focus code; no menu entry found. "Hybrid AF off" is turned into "auto" (libObj 0xabee14). READ

## 10. Corrections of my own
- I searched for the F11 test among aperture codes and f-number x 10 and first believed there was none. It works in x 100.
- I first called 0x638487c4, 0x63848d80, 0x63849204 movie states. Their machine (0x63849090) is started from the photo scan code (0x6381c578, 0x63825e1c). Which states run in a photo: not followed.
- I first took 0x63846aa0 ("MarioAFA") for the prediction. It only judges whether the subject moves.

## 11. Open
- Phase quality at F13-F22, real measurement rate in each burst speed, which lenses are "kind 4": only the camera can show.
- Not followed: AF bracket (0x637e6586), AF drive speed in photos (settings +0x580), area names in the menu, the eye window sizes (0x638425d8), 0x63d52d7a (F11.3, used at 0x637fb0d2; probably the live-view aperture that AF asks for).
- Scripts: `/private/tmp/claude-501/s/685656449983/scratchpad/still/` (pc.py decompiles one function, cg.py lists callers, chk.py prints the bytes used in section 4).

## 12. Checked by the main session, 29 Dec (Sony's code run in the simulator)
- **F11.5 burst limit (section 2, chance 1):** stock F8-F11 pass, F13-F22 fail; with the changed number all pass. RAN
- **Sensitivity tables (section 5):** values and stock bytes confirmed. They lie in no save list I could read.
- **One-move AF-S (chance 3):** +0x7b = 2a alone refuses, with or without a face. +0xec = ff alone is enough, in every focus mode. A version that keeps Sony's quality checks is in `af_map_limits.md` section 6. RAN
- **Aperture while AF-S searches:** F5.7, in some steps F8. Sony's service values can move it to F2.8 (`af_map_limits.md` section 10). RAN
- **What the two times do, followed to the timer:** 0x6384f000 copies row +0xc (hold), +0x10 (lock) and +0x14 (nearer thing) into the working record; 0x6384f88c compares the elapsed time with them x 2000 ticks (1 ms). READ
- **Two cases use other rows, so a change does not act there:** the subject moves towards or away from the camera faster than a limit (level 4's row instead of level 3's), and flag [subject + 0x23] is set (single rows 0x63e2529c, 0x63e252c4, 0x63e252ec: hold 3000, 900, 300 ms). When that flag is set: not followed.
- **Burst twin of the sensitivity table** (0x63e250e0): still "probably".
