# AF map: helpers around AF (Focus Map, peaking, limiter, AF Assist, rack focus, stacking), A7 III fw 4.04
28 Dec 2026. Reading only: nothing built, nothing simulated, nothing run on a camera. No change below has been tried.
READ = code followed at that address. RAN = a script decoded a table from the file. GUESS = my reading of names or numbers.
Core = `fw404/av-cam.bin` (0x635C6000, PA = VA - 0x60000000). UI = `libObj.so`.

## Result
| Helper | Pieces in this firmware? | Smallest way in |
|---|---|---|
| 1 Focus Map | **Yes.** 33 x 21 defocus grid of the whole picture, new every AF frame, photo live view and movie. Each frame fills only 247-258 of the 693 points | read only, PA 0x042c60dc |
| 2 Peaking | Free colours and 12 strengths in the chip; the menu uses 3 and 3. Block in AF sits on the UI side | message builder libObj 0x285710; table 0x63e4a064 |
| 3 Own AF limits | **Yes, best find.** Sony's AF (movie and photo) already obeys a limiter that the lens reports. Fake that report | one pointer 0x646fb154, or one BL 0x6386a188 |
| 4 AF Assist | Ring turning is known to the core in any focus mode, if the lens reports it. Nothing uses it in AF-C | read PA 0x046835ba, send 0x6522 / 0x6524 |
| 5 Rack focus | **Yes**, in movie standby and while recording. Straight-line speed | one BL 0x638098b2 |
| 6 Stacking, constant pull | Yes, already in Shot Lab | nothing new needed |

## Corrections of my own and of the brief
- 0x63866ee8 is **not** the ring. It is Sony's single focus step, driven by the focus drive commands. The ring is in section 4.
- 0x63cf8cae is not Sony's limit step (it feeds a calibration sweep). The real clamp is 0x63d0cfa8 inside the movie controller.
- I first took ten grid entries as spare. They are nine extra windows (693-701) and one single window (702).
- I first said the limiter bit comes with every lens status message. It is in the lens information block (pointer at 0x64312cc8, +0x51 bit 5). Only the two limit words come with every status message.
- feasibility.md called Sony's limiter commands likely usable. They do nothing on E-mount (type at 0x6420fcfc must be 2).

## 1. Focus Map
| Fact | Where | |
|---|---|---|
| 8 buffers, 0x58fc bytes each: header 0x98, then 703 entries of 32 bytes, then a trailer | VA 0x642c60dc | READ |
| Header: +4 frame id, +0xd = 1 when phase data are loaded, +0x14 state. Newest full buffer: 0x63857d80 | | READ |
| Entry: +0 status word; **+4 defocus, signed 16 bit**; +8 and +0xc confidence as a fraction; +0x1c = -1 when not measured | 0x63d4fac8, 0x63d4f938, 0x63d0bb32 | READ |
| Valid when (status & 0x30) != 0 and (status & 0x90cf) == 0 | 0x63d0c3ec | READ |
| Index = row x 33 + column, top row first. In 640 x 427: x 32...608 step 18, y 13...413 step 20 | descriptor 0x64716774 | RAN |
| Every job first marks all entries "not measured", then fills at most 412 | 0x63d50192, 0x639d2cd8 | READ |
| Rate: one job per AF frame. The frame rate itself was not measured | 0x63d50116 | READ |

| Layout per frame | Points | Cover |
|---|---|---|
| 1 | 258 | 19 x 11 block |
| 2 and 3 | 252 | 17 x 11 block (3 = face or object) |
| **4 wide** | 247 | every second point, 17 rows: about 79 % of width, 75 % of height |

- Layout is chosen in 0x63859050. **RAM byte 0x64616ecc (shipped 0) != 0 forces the wide layout.** READ. What that does to AF quality: GUESS, so leave it off at first and merge the last frames instead. **Careful: this byte lies in a table that the core saves when it ends** (id 0x30060, 0x64616e26, READ), so it is not RAM only.
- Unit: Sony's focus tolerance is F-number (1/256 steps, never under 2.8) x 12 x 4 / 1024, so 12 units per F-number (0x6385274c, constant 0x646f7b28 = 12.0). READ. **1 unit = 1 micron at the sensor is a GUESS**: 12 microns are two pixels. For colours: |defocus| under 12 x F = sharp.
- That the tolerance and the grid use the same unit, and which sign means "in front", were not proven.
- Not the map: LC_DEPTH_MAP_LOG (0x63811a5c) is a debug log of a two-picture engine. "[IDT]: [DepthMap]" (0x63b46e92) sets a picture transfer block with no caller found. defocus_cluster_* belongs to the tracker, which copies this same grid (0x63d0e312).
- Mod: UI thread reads the newest buffer (check id and +0xd before and after the copy), draws small blocks with `cinema_common/lab_hub.h`. Not on HDMI unless drawn there too (GUESS).

## 2. Peaking
| Fact | Where | |
|---|---|---|
| Message 0x59000e, 16 bytes: display bits 1/2/4, on, level 0-2, magnification, colorimetry 0-6, **3 free colour bytes** | libObj 0x285710, sent at 0x2859b6 | READ |
| Levels other than 0, 1, 2 are turned into 0 | 0x2858ba | READ |
| Core table, 15 rows of 4 bytes (ratio, 0, level, strength): 1x (ratio 0 and 10) 0-2, 2x 3-5, 4x 6-8, 8x 9-11 | 0x63e4a064 | RAN |
| A second engine passes the level byte unchanged; chosen by byte 0x6468b975, 0 in the file, no writer found | 0x6375312c, 0x63a58ab4 | READ; "not in use" is a GUESS |
| No test of AF mode or recording in the core path | 0x63746afc | READ |
| The UI blocks it through inhibit feature 0x287 | 0x289714 | READ; which rule sets it: not followed |

- Finer or stronger steps at 1x: change the three values of the 1x rows in the RAM table. If a higher number is stronger is not known.
- Peaking is made by the display chip, so it is not in the recorded picture (from the path, not tested). HDMI = display bit 4 is a GUESS.
- With AF: log what blocks feature 0x287 first (`InhInfo::GetInhInfo`), or send the 16-byte message oneself. Never write the colour properties in Backup.

## 3. Own AF range limiter
- **Unit and sign match.** Amount = target - position (0x63d0cfba), sent to the lens unscaled (0x63d18c36). Larger = nearer. READ
- **The clamp exists:** 0x63d0cfa8 holds the target between lower and upper limit, fed by 0x63cf335a from the lens status struct 0x64307cc8:

| Offset | Meaning | |
|---|---|---|
| +0xa8 / +0xac | near end / far end of the lens | READ |
| +0xb0 / +0xb4 | near limit / far limit | READ |
| +0xb8 | lens reports limits. Active when +0xb0 < +0xa8 or +0xb4 > +0xac (0x63d1701e, 0x63d1703c) | READ |

- **At the wall:** state stays "out of focus", move is 0. This controller has no search, so it waits and moves again when the subject comes back into the range. READ, feel not known. Clamping at 0x6385d414 is the worse place: end flags and target stay wrong.
- **Photo uses the same struct:** 0x637f80cc each frame, then 0x638045e4 sets the range words 0x64214774 (near) and 0x64214c04 (far) at AF start; about 60 AF functions use them. No second clamp needed. READ
- Manual focus is not limited: only AF code and logs read these fields (all 264 users of the struct scanned). READ

| Hook | How | For and against |
|---|---|---|
| A: pointer word **0x646fb154** (stock 0x63868221) | list of lens tasks, read fresh every lens cycle (0x63867b08). Own function calls the status builder 0x63868220, then sets the three fields, and returns the builder's answer | no Sony instruction changes. Tiny gap after the copy: one AF frame could see stock limits |
| B: BL at **0x6386a188** (stock f4 f7 5e f9, to 0x6385e448) | own function sets the fields in 0x643077dc before the copy | no gap. Changes code, and the core's instruction cache may keep the old one |

- Do not use the next entry 0x646fb15c: the list has run flags per mode (byte CAM+0x198), and that entry is off in mode 1, where the builder runs. READ
- One direct call of the builder (0x63d03592, purpose not followed) skips hook A until the next lens cycle. Hook B catches it too. READ
- Rules for the code: +0xb0 = min(+0xa8, near), +0xb4 = max(+0xac, far), +0xb8 = 1. Do nothing when +0xa8 is -1 (no lens). Forget the limits on a lens change.
- **Zoom lenses:** the same position can be another distance at another focal length (GUESS), so clear or warn when the zoom moves.
- Open: ~60 bytes of free, runnable core memory for the own function.

### Checked by the main session (23:50, own scripts `check/v2_limit.py`, `check/v3_limit_chain.py`)
- **RAN: the wall works in Sony's movie AF.** Subject walks or jumps from 8000 to 12000 with a near limit of 10000: focus stops at exactly 10000, waits, and follows again when the subject returns. Same at the far limit, at Mid and High speed. Without limits it goes to 12000.
- **RAN: the report reaches both AF systems.** Limits in 0x643077dc+0xb0/+0xb4 with the flag set come out as the limits of movie AF (0x63cf335a) and of photo AF (0x637f80cc).
- **READ: photo AF** takes them at AF start only when the flag says so (0x638048a4 -> 0x638048d6); 54 functions use the near word.
- **Hook C, no own core code (RAN):** the status builder has two paths, and both rewrite limits and flag every lens cycle. Change five instructions, then write the two limits as data:

| Address | Stock | New | |
|---|---|---|---|
| 0x638699ac, 0x638699b2, 0x63869bf0, 0x63869bf6 | c4 f8 b0 30, c4 f8 b4 30, c4 f8 b0 20, c4 f8 b4 20 | af f3 00 80 each | stop overwriting the limits |
| 0x63869c14 | c3 f3 40 13 | 4f f0 01 03 | flag always "limits present" |
| data 0x6430788c / 0x64307890 | | near / far limit, 32 bit | first write the lens ends, then change the code |

  Other readers of the limiter flag that I found: photo AF, and blocks that look like logs or picture information (0x637f8244, 0x637c1c54, 0x6385c97c; purpose GUESS).
  After a lens restart (0x6386a130) both limits go back to "none", so the mod must write them again. None of these addresses is in a save list I could read.

## 4. AF Assist and the ring
- Lens message group 7 goes to **0x64683094**: +0 signed ring movement, +2 bit 1 AF/MF switch, bits 4-5 focus hold button (0x6389b4ec, 0x638a8a58, 0x638687da). Movement READ, the names of the bits GUESS.
- 0x638a7cc8 makes flag **0x646835ba** = 1 while the ring turns, with a hold time. Needs lens class 4. Muted for about 0.6 s after the body's own focus steps (0x646835ab). READ
- The core reports each change to the UI as notify 0x2055 (table 0x647399d0, loop 0x63bdf3ac). **No AF mode test there.** READ
- The UI converter drops it unless the mode is MF (0x137) or DMF (0x13d): libObj 0xaca64a. READ
- In the core only DMF uses "ring was touched" (0x63cfa556, 0x63cfa576; status +0x19a). **In AF-C I found no user.** One more reader, 0x638076f0, was not followed.
- **Not known:** does the lens report or obey the ring in AF-C? One look at PA 0x04683094 while turning the ring in AF-C movie answers it.
- Sony's own takeover: `pvt_ExeAFMFChangeOn/Off` send ObjMsg(0x3100, 0x6522 / 0x6524) to object 8 (libObj 0x64b3f8, 0x64b47c). READ. That this is the AF/MF Control key is a GUESS from the names.
- Mod: ring flag 1 in AF-C movie: send 0x6522. No turning for about 1 s: send 0x6524. No core change.
- Fallback when the lens ignores the ring in AF: turn AF/MF Control on by a button, as today.

## 5. Rack focus with a speed curve
- 0x638094a8 runs only in state 0x207 or 0x209 and not in S&Q. READ. The older notes take these as movie standby and movie recording (GUESS). Shot Lab already stores A and B and runs 1-30 s; never run on a real camera with a lens.
- Progress = (frame << 15) / total, handed to the lens at **0x638098b2** (stock 55 f0 7d fc, to 0x6385f1b0). A detour that maps r0 (0-0x8000) gives any curve. READ
- Without changing code: rewrite the frame counter 0x646f6a70 while it runs (total in 0x646f6a74). READ that it is read each frame; smoothness GUESS.
- Needs lens class 4 (0x64312cf8). **Class 4 is set when the lens information says type 1** (+0x22 bits 0-1, 0x638a6992); type 2 gives classes 1, 2, 5. READ. Type 1 = every normal AF lens is a GUESS; the ring report needs class 4 too.
- More than two points: run A to B, store the next target as B, run again. Not checked if the stop between runs shows.

## 6. Focus bracketing and constant-speed pull
- Step sizes 1-8 (0x6430e9f0): 36, 96, 256, 675, 1783, 4702, 12413, 32768; move = size x lens unit / 1024 (0x63866ee8). READ. In defocus units that is half the number: 18, 48, 128, 337... if both formulas use the same lens number (GUESS). Useful for even stack steps.
- Sony refuses these steps in AF modes, so set MF first. Focus stack and HDR stack modes exist in Shot Lab (ran in the virtual camera).
- Constant speed: section 5 as shipped (constant in lens position, not in distance). Continuous drive 0x6516 moves one step per lens cycle, coarser (0x637f898c). READ

## Not settled
- Unit and sign of the defocus numbers; how the grid lies on the 16:9 and crop picture; who reads AfWindowState (0x641dd218: no reader found by address).
- Which rule hides peaking in AF; what the strengths 0-11 look like.
- Free runnable core memory, and if the core sees a changed instruction without a restart (hooks B and 0x638098b2).
- If any lens or the UI reacts to the faked limiter report.

Scripts: scratchpad `aids/` (grid.py, lim.py, blto.py, wr.py, fldall.py).
