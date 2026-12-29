# AF map: what limits autofocus (low light, small apertures, movie frame rates, AF lamp), A7 III fw 4.04
28 Dec 2026, corrected 29 Dec by the main session (last section). Nothing built, nothing run on a camera. No change below has been tried on one.
READ = code followed at that address. RAN = Sony's code run, or values printed, on the saved memory of the virtual camera (photo live view, dark, no lens). GUESS = my reading of names or numbers.
Core = `fw404/av-cam.bin` (0x635C6000, PA = VA - 0x60000000). SET = settings block 0x645ff774. "Shipped" = the lab's copy of the saved settings, not the real camera.

## Result
1. **I found nothing that turns AF or phase detection off by movie frame rate, S&Q, resolution or crop.** The F-number does: bursts stop measuring above F11.5, live view and video above F12 (last section). Sony's sensor table reads the phase rows in all live view and movie modes, HD 120p and 4K included (RAN, 47 modes).
2. **HD delivers twice as many phase readings as 4K** at 24p and 30p: 48-60 against 24-30 a second (section 4).
3. **In the dark the core does not give up, it gets slow.** Live view stretches to 4 periods of 1/60 s: 15 pictures and 15 phase readings a second in photo mode (RAN).
4. **"Aperture Drive in AF" is stored and then ignored** by this core. No value of it can make the camera focus wide open.
5. **A phase-only focus plan ("scanless") is built in but switched off in two places.** Two code changes, 16 bytes, switch it on in the simulator, with Sony's own quality limits.
6. **AF lamp:** one branch blocks it in AF-C. In movies three places do.
7. **Tuning bytes are not RAM-only.** Every tuning area I used is in the list the core writes back to the saved settings (section 7). Change code instead.

## Corrections of my own
- I first called the phase-only plan "one byte". Wrong: its limit function is an empty stub, so with that byte alone it still refuses (RAN).
- I first called the tuning bytes harmless RAM. Wrong, see section 7. `af_check_speed.md` found this first, for one area.
- States 0x24b-0x24d are half-press AF in movie modes, not bursts (0x637f0bba). SET+0x54c = 1 means lamp OFF.
- 0x637f02dc is a report about phase use, not the switch. 0x637f7fa8 compares a zoom percentage with 110, not F11.
- 'LC_MovieAF' 0x637d8d68 is the general AF calculation, for photos too.

## 1. Low light
| Judge | Compared with | Shipped | What follows | |
|---|---|---|---|---|
| Brightness 0x637cca98 | table 0x6460cc36 +0x10, +0xe | 0x880 both | reason 4-6 in 0x64214ac6, low-light level 0x64214616 = 1, number 0x64214618 goes 4 -> 5 | READ |
| same | +0xa, +0x14 | 0xc00, 0x1300 | reasons 7, 8, 9: brighter steps, normal level | READ |
| Exposure flag 0x63ba5410 | 0x643451f7 x -16 | -6.0 EV | dark flags +0x6fe, +0x6ff for AF and lamp | READ |
| Contrast 0x6380c63c | 0x6461cb06 | 224 of 256 (187 with a flag) | result 0x40 or 0x50; used by the contrast scan only | READ; which one is "low" is a GUESS |
| Reliability 0x638207d2 | +0x1c, +0x1d, +0x1e | 0x80, 0x60, 0x20 | classes 3, 2, 1, 0; best of the last 5 frames (0x637cc8b4) | READ |
| Smallest move 0x63846c1e | 0x646f7b4c | 800 | smaller defocus: no move | READ; if it is ever reached: open |

- Unit of the brightness numbers: 1/256 EV. The zero point is not settled. What the number 4 -> 5 counts is a GUESS (measurements averaged).
- 0x637ee340 refills the table from the tuning bytes 0x646284ef-0x64628506 and 0x6461cafb-0x6461cb1a **every frame** (0x637ca1da, 0x637ca466). Writing into the table does not hold. READ
- **Exposure:** the phase rows have their own shutter and gain, programmed in 0x6394f350 from the exposure record [frame+0x28]. READ. In the saved dark scene: picture and phase rows both 3 whole periods + a rest, gain 0x0c04 (RAN).
- The code that picks the 4 periods, and its upper limit, was **not found**. Dead ends: 0x63ba2544 (photo state 0x305 only), 0x638e4d60 (only passes the number on), 0x63992d2a, 0x63bd7584 (face finder).
- **Movies:** one phase reading lasts at most one sensor frame, so 4K can collect light longer per reading than HD (GUESS from the frame times). Auto Slow Shutter is stored at SET+0x298 (0x63be2566); its reader was not found.

## 2. Aperture
| Fact | Where | |
|---|---|---|
| Menu 0, 1, 2 = Standard, Focus Priority, Silent; anything else becomes Standard | libObj 0x47b1ec, 0xab35d4; message 0x7726 | READ |
| The A7 III menu offers only Standard and Silent | Sony's guide | |
| Stored at SET+0x304 | 0x63be06b2 | READ |
| One user: a flag "value is 2" (0x637caa36), handed on to 0x63858e60. Nobody on that path reads it | getter 0x637f70b0 | READ |
| Second reader only logs; the copy for exposure leaves the value out | 0x63bea4fc, 0x638e69bc | READ |

- So "Focus Priority" is not a hidden switch here.
- **Who opens the iris for AF-S: 0x637f2c58** (settled 29 Dec, last section). Quick test without code: F11, half-press, look into the lens. In memory: lens info +0x8e = F-number x 10, +0x94 = widest x 10.
- Sony's names for the iris block (section 8): force request PA 0x0431229a, target 0x0431229c, fixed by user 0x0431229e, half-press 0x043122af, current 0x043122d2. I found no code that uses it, so it may be unused here.

## 3. F-number: all 24 reads in the AF code checked (READ)
| Place | Use of the F-number | Shipped |
|---|---|---|
| 0x6382f82c | phase plan refused when the F-number is 0 (lens sends no data) | always on |
| 0x635ce1e6 | phase-only plan refused above F6.3 | plan is off anyway |
| 0x6381a678 | contrast scan: smaller steps from an F-number on (0x64628585) | 0 = off |
| 0x6385898c | phase engine: scales a limit between two F-numbers (0x64616ec7-eca) | 0 = off |
| 0x637ce490 | wider dead band in movies (0x64623aa3) | 0 = off |

- ~~No F-number that switches phase detection off.~~ **Wrong, see the last section.** These 24 places only cover the F-number in the lens info; the real limits read other copies of it.

## 4. Movie modes
| Sensor mode | What | Frames a second | Picture read | Phase rows read |
|---|---|---|---|---|
| 0x03, 0x31 | photo live view, full frame and S35 | 60 | 4.7, 3.8 ms | 0.25, 0.22 ms |
| 0x12, 0x08 | fast photo live view | 120, 240 | 3.3 ms | 0.25 ms |
| 0x05, 0x32 | HD 60p and 30p | 60 | 7.1, 6.8 ms | 0.22, 0.14 ms |
| 0x07, 0x33 | HD 24p | 48 | 7.1, 6.8 ms | 0.22, 0.14 ms |
| 0x46, 0x59 | HD 120p | 120 | 7.1, 6.8 ms | 0.22, 0.14 ms |
| 0x13, 0x4c | 4K 30p, full frame and S35 | 30 | 17.2, 13.7 ms | 0.16, 0.14 ms |
| 0x1f, 0x4d | 4K 24p, full frame and S35 | 24 | 24.6, 13.7 ms | 0.25, 0.14 ms |

- Rows from Sony's sensor table (RAN); milliseconds and rates are my conversion, they fit the known frame rates. "Phase rows read" flag = 1 in all of them (0x63d261e2 run for 47 modes; 0 only in the ten modes without phase rows).
- These are readings the sensor delivers. That AF uses every one of them is not proven.
- The AF job runs by state, not by frame rate: standby 0x207 and recording 0x209 alike (0x637f0a0c). READ
- 120p: the AF calculation takes over the ready phase result instead of computing it again (0x637d8da0 -> 0x637dafc2). READ. AF stays on; only faces and object tracking are off (0x63b2f67e, 0x63934eec).
- S&Q: the only effect found in AF is a longer scan timeout at very slow rates (0x637f3c60). READ

## 5. AF lamp
| Step | Where | |
|---|---|---|
| Allowed? No if set to off, in AF-C or while tracking (**0x637bd372**, bytes 58 b9), in scenes Landscape, Sports, Night Scene | 0x637bd364 | READ |
| Dark? Dark flag, or brightness under 0x880. **Movie states: never dark** (reason 0xe) | 0x637cc104, 0x637cc116-0x637cc128 | READ |
| Only in half-press state 0x211 or 0x24b | 0x637ca36c-0x637ca37a | READ |
| Level 0x46 x 10 = 700 | 0x637ef5ec | READ |

- AF-C: the branch, plus one unknown: does AF-C half-press reach state 0x211? Movies: all three steps need new code, and the red light would be in the film.

## 6. Where it could be better
| Idea | What the owner would notice | Change | Effort, risk |
|---|---|---|---|
| **Phase-only finish in AF-S** | no short back-and-forth at the end when focus is already close | 0x635cde3e: `17 f0 20 07` -> `20 27 00 bf`; 0x635ce2a2: `09 ab 00 20 00 93 0a ab 01 93 0b ab` -> `0b a8 0a a9 09 aa 84 f3 86 f5 0a e0` (calls Sony's limits at 0x63d52db8) | small; focus may be less exact wide open |
| **AF lamp in AF-C** | AF-C finds focus in dark rooms, red light on | 0x637bd372: `58 b9` -> `00 bf` | small; lamp may stay on as long as the button is held |
| Faster AF-C in the dark | more than 15 readings a second, noisier live view | place not found | open |
| Focus with a wider aperture in AF-S | may focus better in the dark, brighter view while focusing | Sony's own service values, no new code (last section) | small; what the lens does is open |
| Movie-type AF in photo live view | unclear | 0x64628539, but it is a saved byte | not advised |

- Phase-only, RAN: stock gives plan 3 in every focus mode. With both changes it gives plan 1 in all modes but AF-A. It still refuses above F6.3, off the phase area, with weak signals, and with lenses that are not class 4. Largest defocus: 53 at F1.4, 108 at F2.8, 217 at F5.6. That plan 1 means "no contrast scan" comes from Sony's log text 'SCANLESS OK!' (GUESS).
- Usable today without any mod: **HD instead of 4K when the subject moves fast**, if point 2 holds on the camera.

## 7. Why not the tuning bytes
- 'CamShadowWriteBackupAll' (0x6392dc80) hands 168 areas to Backup_write_multi. Mine are all in it: ids 0x3005b-0x30060, 0x30062, 0x30063, 0x30145 (checked against 0x64707964 and 0x64707ec8). READ
- It runs from the core's end function 0x635e4150. When that is: not followed; at every power-off is a GUESS. A changed byte could then survive a battery pull.

## 8. Bonus for everyone: Sony's own variable names
- Table 0x646fd400-0x647434a0: records of 16 bytes {name pointer, size, 0, RAM address}. 998 names, mostly lens, iris, flash and power. Rebuild: `light/nameall.py`, list: `light/names_ram.tsv`.

## 9. Not settled
- Who picks the exposure periods in the dark; what makes the core go from phase to contrast scan (0x637e4c1a only sends the signal).
- What the reliability byte measures; which focus mode number is AF-S (2 is a GUESS); if AF-C half-press reaches 0x211.
- If the running core sees a changed instruction at once (a power switch OFF/ON restarts the core, `dev/src/opengate_7m3/README.md`).

Scripts: `/private/tmp/claude-501/s/685656449983/scratchpad/light/` (gate_run.py, gate_stub.py, gate_inplace.py, shadowlist.py, dfe3.py, nameall.py).

## 9b. Added 29 Dec by the AF-limits agent
**What else switches phase detection off in live view and video**, besides F12 (flag +0x19 of the phase record, set at 0x63d15fd8-0x63d15ff6)
| Condition | Where | |
|---|---|---|
| SET+0x1e0 is not 1, or timing +0x100 is not 0 | 0x637f7740; +0x1e0 comes from Linux (handler 0x63be59a4) | READ, RAN; meaning of both open. +0x1e0 is 0 in the virtual camera, which has no lens |
| gain driver byte +3 is 1 or 2 | 0x637f74e8, first test in 0x637f778c | READ; meaning open |
| photo live view with byte 0x642146a5 set (movie-type AF, normally 0 there) | 0x637f778c | READ |

- Above F12 the phase engine skips its whole calculation (0x6384bfec -> 0x6384bff0 -> 0x6384c7ce). READ
- **Raising F12: worth a test, in good light and in steps.** At 0x63d52d70 `41 f6 40 00` ends at F17 (RAN: F16 passes, F18 does not), `41 f6 00 10` at F22. For: depth of focus grows with the F-number, so a rough reading hurts less; newer bodies follow up to F22 (GUESS that it carries over).
  Against: the A7C, with the same sensor, also stops at F11; less light and more blur make the reading weak, and a wrong one drives the lens the wrong way (GUESS).

| Mode | Plain AF, phase detection | Faces, eyes, tracking | Blocked at | Pure software choice? |
|---|---|---|---|---|
| HD 120p / 100p | on, 120 phase readings a second (RAN, sensor) | faces, object tracking off | core 0x63b2f628, 0x63934eec; libObj 0xb4f744-0xb50842 (READ) | **Faces: yes.** The face_120p mod lifts it; its README says checked on the author's camera. Tracking: open |
| S&Q 120 / 100 | on | off (Sony's guide) | same rule (GUESS) | probably |
| 4K + HDMI + card | no block found | face AF, face priority, all tracking off, any frame rate | libObj 0xb3f520 (`swarm/hdmi.md`, READ) | **Looks like it:** the core's face gate has no HDMI test and "HDMI Only" is free. A load limit is possible (GUESS) |
| Digital zoom | not checked | object, face, tracking off | core 0x63bd7348: a ratio against the number 8 at 0x64623cb3 (READ) | **Looks like it.** That this is digital zoom is a GUESS |
| S35 crop | on, phase rows read in all S35 modes (RAN) | no block found | - | - |

- **Low light, plain numbers:** "dark" limit 0x880 = bytes 0x646284f7, 0x646284f8 (x 16) in area 0x646284c6, pointer slot 0x6475bf8c; reliability steps in area 0x6461cae6, slot 0x64758660 (slots checked, RAN). They only move the moment the low-light level switches; if anyone would notice is open.
- **Not found:** windows that get wider by brightness; a brightness limit that switches to contrast AF; the number behind the 4 periods, which would help most (2 periods = 30 readings a second, noisier).
- AF area limits: not reached.

## 10. Checked and corrected by the main session, 29 Dec
| Point | Result | |
|---|---|---|
| **Burst photos: F-number limit** | f x 100 must be below 10 x 115 = 1150 (test 0x63d0e926, the 115 at 0x63d52d76). F8-F11 pass, F13-F22 fail. A failed record gives "no new target" (0x6384c954 returns 4), so focus stays at the first shot. That is Sony's F11 rule | RAN |
| **Live view and video: F-number limit** | aperture code below 0x1730 = F12.07 (0x63d52d70, test 0x638468bc; also used at 0x63d0e99a, 0x63d15f6a) | RAN |
| Changing both | 0x63d52d76 `73 20` -> `e1 20` and 0x63d52d70 `41 f2 30 70` -> `41 f6 00 10`: F13-F22 pass too. If the phase data is good enough there: open | RAN |
| **Who opens the iris in AF-S** | 0x637f2c58 asks for F5.7, in some steps F8, while searching | RAN |
| **Wider by Sony's service values** | function 0x637f54c8 (called at 0x637e5b3a) sets RAM: 0x6460ca66 = 1 (on), 0x6460ca62 widest, 0x6460ca6a narrowest, 0x6460ca4c target. With 0x6460ca6a = 0x1300 the request becomes F2.8 in AF steps 0x13, 0x15, 0x27, 0x31, not in 0xb5 and 0xc9. These addresses are in no save list I could read | RAN |
| One-move AF-S | also works with one byte: private copy of 0x6461ac26 (slot 0x64759028), +0xec = `ff`. That skips every check of Sony's. The two code changes in section 6 keep them | RAN |
| AF lamp in AF-C | 0x637bd372 `58 b9` -> `00 bf`: "not allowed" becomes "allowed" for focus mode 3 | RAN |
| Sensor table in section 4 | same rows on a second run | RAN |
