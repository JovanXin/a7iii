# Movie AF speed, sensitivity, lock-on range, lens output: a sceptical check (28 Dec 2026)

Code: `fw404/av-cam.bin` (firmware 4.04). READ = code followed at that address. RAN = that code run in unicorn. GUESS = not proven.
Nothing here has been on a camera. Times are the code's own timing with an ideal lens (reaches each command in one frame), one frame of phase delay and a 2-frame lock.

## Result
1. **AF Drive Speed does nothing while the camera follows a locked subject** (RAN: High, Mid, Low give the same 103/196 ms to 50/90 % at 30/s). It shapes the glide after the lock is let go, the scan, and a per-frame limit for a few lenses.
2. **Sensitivity is five timers and one instant check**, not one hold time. A lost subject is let go after 0.3 / 0.8 / 1.6 s (High / Mid / Low) (RAN).
3. **The lens normally gets an absolute position and no speed** (RAN). The known line named the other path, which is used only in the scan or when the engine is off.
4. **All 7 speeds, any speed between, and all 5 sensitivities can be reached with 1 or 2 bytes** (RAN). The cleanest places are Sony's own tables; they are in no saved setting.
5. **Do not use the tuning area for this:** the camera program writes it back to the saved settings (READ, section 6).

## 1. Known lines: held or not
| Known line | Verdict |
|---|---|
| Speed table 0x63e4fb30 in 1/100 Hz; High 6, Mid 4, Low 0 | held, RAN |
| Override 0x6467cc7f = level + 1 | held, RAN: 1/2/3 = High/Mid/Low, 4..10 = index 6..0, 11..255 = index 4 |
| Tuning +0x14 replaces the number, +0x30 = 2 second order | held, RAN |
| Sensitivity table 0x63e24e40, override 0x6467cd2c, tuning +0x1a | held, RAN, unit ms; but it is only one of five timers |
| Settings pointer 0x64213860 -> 0x640e0998, engine addresses | held, RAN / READ |
| "The filter smooths the target" | only in state 4 (glide, lock off). It is computed every frame, but states 5 and 6 ignore it, RAN |
| Time source in microseconds | **wrong**: 0x63ce03ae counts 0.5 us ticks, users divide by 2000 to get ms, RAN |
| States Search, Wait, MoveToPeak, Stop, Tracking, Approach, Locked, Scan | **wrong engine**: they belong to the class machine at 0x63849090; never entered in any run. The movie engine has numbers: 0/1/2 start, 3 scan, 4 glide, 5 hold, 6 follow |
| Output through 0x6385d414(amount, speed) | **wrong for normal use**, see section 5, RAN |
| Range setting used in 0x63846128 | half right: it also picks the subject zones, and the menu setting is dead, section 4 |

## 2. Speed (RAN)
Time to 50 % / 90 % in ms. "Filter" = the filter functions alone. "Glide" = whole engine, from the frame the lock is off, step +4000 lens units, shipped tuning.
| Index | Hz | Menu | Filter, 1st order | Filter, 2nd order | Glide 30/s | Glide 60/s |
|---|---|---|---|---|---|---|
| 6 | 1.60 | High | 69/229 | 75/184 | 135/294 | 102/262 |
| 5 | 0.80 | - | 138/458 | 159/378 | 205/525 | 171/492 |
| 4 | 0.50 | Mid | 221/733 | 259/611 | 288/799 | 254/767 |
| 3 | 0.25 | - | 442/1467 | 526/1230 | 508/1533 | 475/1502 |
| 2 | 0.13 | - | 849/2821 | 1020/2374 | 916/2888 | 883/2856 |
| 1 | 0.09 | - | 1226/4075 | 1477/3433 | 1294/4143 | 1261/4108 |
| 0 | 0.07 | Low | 1577/5239 | 1901/4417 | 1644/5306 | 1611/5272 |

- The extra 33 to 67 ms is a **median of 5 samples** in front of the filter (0x63d0e7ee, on by tuning +0x31 = 2): it costs 2 phase samples. The known lines missed it.
- Step size and direction do not matter, and there is no overshoot. The glide ends about 2 focus depths from the target; then the engine locks again and closes the rest in about 2 frames.
- What else limits speed: the scan step (0x63844dc0, own copy of the table at 0x63e4fb22: indexes 6 and 5 free, 4..0 limited), and a per-frame cap for listed lenses (0x637cd7ac): 4x / 2x / 0.75x the lens scale for High / Mid / Low.
- On a capped lens the speed does slow the following too (RAN, whole frames, 30/s): High 133/200, Mid 167/300, Low 400/667 ms. Lens ids 0x802c, 0x8034, 0x8036, 0x8037, 0x8038, or [lens+0x4e]&15 = 2 with [lens+0x15c] bit 0 clear. Whether the Tamron 28-75 meets that last test is not settled.
- AF Drive Speed has only four readers (READ, getter 0x637f6f34): two engine input builders, this cap, and a log copy (0x637f8244).

## 3. Sensitivity (RAN, 0x63846748 -> index 0..4)
| Timer | Fires when | idx 0 (Low) | 1 | 2 (Mid) | 3 (High) | 4 |
|---|---|---|---|---|---|---|
| 0x63844f0c, table 0x63e24e2c | no valid defocus | 1600 | 1200 | 800 | 300 | 100 ms |
| 0x63844fd4, table 0x63e24e68 | [PD+0x28] not 0 | never | 4000 | 2000 | 1000 | 500 |
| 0x63845044, table 0x63e24e40 | [PD+0x3c] not 0, only area 0 or 0xb | never | 4000 | 2000 | 1000 | 500 |
| 0x638450f4, table 0x63e24e54 | byte [PD+0x2c] not 0 | never | 4000 | 2000 | 1000 | 500 |
| 0x63844f78 | its own condition | at once | at once | at once | at once | at once |
- They do one thing: ask for the lock to be released. The glide of section 2 follows. One frame without the condition restarts the count.
- A new face id, object id or source flag releases **at once at every sensitivity** (0x63d0da12, READ, source flag RAN).
- Override 0x6467cd2c: 1/2/3 = High/Mid/Low, 4..8 = index 4..0, from 9 on = index 3. PD = 0x642be964+0x174. What +0x28, +0x2c and +0x3c mean is a GUESS (other candidates).
- Whole chain, sensitivity High, speed Mid, 30/s: condition starts, release asked at 1000, lock off at 1067, half way at 1354, 90 % at 1866 ms.

## 4. Lock-on range
- The getter 0x637f7004 looks at the menu sensitivity first and returns High 1, Mid 2, Low 4. The range setting +0x67c and its override 0x6467cd44 are ignored with all three menu choices (RAN). The sensitivity override does not move the range.
- Use 1, 0x63846128, only in state 6: above a defocus limit the short history (8) replaces the long one (16). A step then takes 75/120 instead of 112/196 ms (RAN, 30/s). Mid and Low never reach it; High needs a defocus above 1020 (tuning +0x49 x 4).
- Use 2, missed so far: 0x63854598 picks the distance zones for the choice of subject, table 0x63e25550 (High row 3, Mid row 2, Low row 0; Low is the narrowest) (READ, range read RAN).

## 5. Lens output (RAN: 0x637cbb04, 0x63d0e8d4, 0x63865ea8)
| Engine byte +0x2ca | When | What is sent |
|---|---|---|
| 0 | states 0, 1, 4, 5, 6 | 0x637cbc0e -> 0x63d16d42(target, 0, 0, 0): absolute position, no speed. Lens types 1, 2, 5: lens command 0x1d with the 16-bit position; others 0x63863abc or 0x63d18c36 |
| 1 | state 3 (scan), or the engine is not allowed to drive (params +0x1a = 0) | 0x6385d414(amount, speed). With [lens+0x1bd] = 0 only 67 % of the step goes out (0x637cbbe8; off when tuning +3 or +0xff = 0) |

## 6. RAM writes, undo, menu
| Goal | Address: stock -> new | Undo | Fights with the menu? |
|---|---|---|---|
| (a) all 7 speeds | 0x6467cc7f: 0 -> 4..10 | 0 | the byte wins silently: the menu shows the old choice and seems dead until it is 0 |
| (b) any speed | 16-bit table entry: Low 0x63e4fb30 (7), Mid 0x63e4fb38 (50), High 0x63e4fb3c (160). RAN: Mid := 65 gives 236/630, 100 gives 177/432; High := 300 gives 103/188 ms | stock number | no: each menu choice keeps its own number |
| (c) all 5 sensitivities | 0x6467cd2c: 0 -> 4..8 = 500, 1000, 2000, 4000 ms, never | 0 | as (a) |
| (c+) own hold time | 32-bit entries of the four tables in section 3 (-1 = never). RAN on 0x63e24e4c := 100, 250, 700; 0x63e24e40 := 6000 | stock number | no |

- A change acts from the next frame, also in the middle of a glide (RAN). Each table has one reader (READ).
- Table (b) changes the glide only; scan and lens cap keep the menu level. Byte (a) moves all three together.
- The override bytes are Sony service bytes (bank 4). Only a service command writes them (0x63d402ba); no clearing at a mode change found (READ). Sleep not tested.
- **Tuning bytes** (0x6461ac3a speed, 0x6461ac40 hold, 0x6461ac56 second order, 0x6461ac57 median) work in the simulation too. But 0x6461ac26 is one of 168 areas that CamShadowFinalize 0x6392e164 -> 0x6392dc80 writes back with Backup_write_multi, from the end function of the camera program (0x635e4150). A changed byte could survive a battery pull. When that function runs is not followed. The override bytes and the tables are outside all 168 areas (checked against the list 0x64707ec8).

## 7. Best openings
1. **Own numbers behind High / Mid / Low** (tables, section 6 b and c+). Small effort, low risk, menu keeps working. The owner would see faster or softer pulls when AF changes subject, not better tracking.
2. **Faster than High:** 300 instead of 160 at 0x63e4fb3c: 188 instead of 294 ms to 90 %. Risk: nervous focus on weak phase data.
3. **Speed or sensitivity on a button while recording:** byte (a) or (c), since it acts at the next frame.
4. **Range apart from sensitivity:** needs a code change in 0x637f7004 (Sony's setting is there but ignored). Medium effort.
5. **Better tracking of a locked subject** must come from state 6 (predictor 0x63846128) and the choice of subject, not from AF Drive Speed.

## 8. Open, and my own mistakes
- Only the camera can show: phase samples per second in each recording mode, how fast the lens really follows absolute positions, the lens type and cap of the Tamron, how often each release reason occurs, sleep and mode changes.
- Not followed: 0x637c831c (also reads sensitivity), 0x6384fe8c, who starts 0x635e4150, the meaning of [obj+0x3c] in the zone choice.
- I first read the median as 10 samples (it is 5) and first took the 67 % step for normal movie AF (it is the scan path). Both were corrected by running the code.
- Scripts: `/private/tmp/claude-501/s/685656449983/scratchpad/check/` t1 to t17, `eng.py` (whole engine), `camu.py` (harness).
