# hdog: Open Gate 3:2 in XAVC S HD 1080p (24/30/60/120p) on firmware 4.04

| Mod | Same bytes as theirs | Our patch | Reason | Risk on the real camera |
|---|---|---|---|---|
| Open Gate a10 (4K 24p) | yes, untouched | none | camera-tested by them | theirs |
| HD OpenGate Probe (new, `dev/port/hd_opengate/build/HdProbe.mod`, off by default) | new mod | only reads and logs | settles the open points of HD Open Gate | low: /dev/mem read-only, RAM only, no hooks, one thread. Never run on a camera, nor in the virtual camera |
| HD Open Gate itself | does not exist | plan only (`hd24_plan.tsv`, 80 places) | see below | would be high today |

## State, 24 Dec 23:55 (finished; a successor can start here)
- **Result: HD Open Gate is worked out on paper for 24p, not built.** Way: keep Sony's HD codes and make their own window 204 lines taller (1136 -> 1340 used lines), as R726 does for 4K. 80 places with address, original and planned value: `dev/port/hd_opengate/hd24_plan.tsv`.
  24p (and 25p/50p on PAL) needs no new timing; 30p/60p needs a shorter read-back period (about 869 instead of 910, a number Sony uses nowhere: nearest are 836 and 880); 120p has 1320 line slots for 1350 lines.
- **Built: a read-only probe**, 14 simulator tests, README with camera steps and a table of what each log line decides. Its four log names must be added to the list of the fetch tool (`FETCH_LOG_PATHS`).
- **Why no writing mod:** 30p/60p share every picture-path place with 24p, 120p shares 24 of 28 line counts and the sensor column, so the mod must follow each change of Record Setting; scaler order in record 12 is concluded, not seen; autofocus and stabiliser in HD are open.
- **Separate mod next to a10: possible.** One shared byte, `0x035d6432`. While HD had it changed, a10 refuses by itself (`refused_mixed`, nothing written; read in its source, not run).
- **25p:** 4K full 3:2 no, HD yes on paper. Section "25p" below.
- Next, in this order: probe in the virtual camera (place 4), probe on the real camera, then a writing mod for HD 24p only that refuses any other Record Setting.
- Code from GPL sources: `hd_probe.c` includes upstream's `cinema_sys.h` and `cinema_settings.h` (GPL-3.0-only); `hd_probe_trampoline.S`, the generator, build and test are ours, modelled on our `raw_probe`.
- Changed outside my folder: nothing.

## Log of findings (older entries first; corrections are marked)
- 24 Dec, start: reading the 4K 24p Open Gate source and README. Nothing found yet.
- 24 Dec, sources read: prism `docs/avcam-map-a7m3/SENSOR_WINDOWS_AND_EE_RATE_404.md` (local, static + QEMU, not camera) and bionz-x-research
  `docs/opengate-7m3/*`, `docs/evidence/0813/0814/0825` (public, read over the web into the scratch folder).
  First lead: driver code **0x44** = sensor column 5 = front-end record **28 = 2016x1350 -> 2000x1332 (3:2, full height, 1/3 x 1/3)**.
  Stock HD uses codes 0x05 (60/30p, H455/V2640), 0x07 (24p, H455/V3300), 0x46 (120p, H455/V1320), all column 17, records 12 and 6/1 (16:9).
  On the a6400 the same code 0x44 ("M10") was the HD Open Gate route: half of the picture black without its helper bytes, clean with them.
- a6400 precedent (camera-tested by the prism people on an ILCE-6400, evidence E0895): HD Open Gate = send drive code 0x44 instead of
  0x05/0x07 (15 places), 4 timing words for the mode's row, one byte "SyncRCCalc bypass", plus the file tag. No front-end record changed.
  Sources: prism `docs/avcam-map/og-isp-hd-3to2-caller-spec.md`, `og-patch-specs-plan.md`, `mods/opengate_v3/`. Next: find the same places in 4.04.
- Timing table of 4.04 (0x63e20f58, 47 rows of 0x18, index = place of the code in 0x63e20978): code **0x44 = row 16 = H420/V2860 = 59.94 Hz**, column 5,
  Sony's own numbers. 0x05 = 455/2640 (59.94), 0x07 = 455/3300 (47.95), 0x46 = 455/1320 (119.88). 420x3575 = 455x3300 = 525x2860 exactly,
  so 24p from code 0x44 needs V 2860 -> 3575 (the a6400 did the same 1820 -> 2275 = x1.25). PAL rows 0x63e213c0.
- The 6K mod (camera-tested by the author) already changes the HD codes: 0x63937d84 `07 20` -> `1f 20` (24p), 0x63937e9a `05 20` -> `13 20` (30p).
- Who picks the HD codes in 4.04 (ModeControl.cpp, dispatch at 0x63933b1c..0x63933b84, also 0x63933d72 and 0x63933df2):
  24p `0x63937cbc` (exits 0x63937d2c, 0x63937d40, 0x63937d84 = `07 20`), 30p `0x63937d90` (0x63937e20, 0x63937e34, 0x63937e9a = `05 20`),
  60p `0x63d42224`, 120p `0x63937ebc` (0x63937edc, 0x63937ef0, 0x63937f0e = `46 20`); shared constant pair 0x63933eb2/0x63933eb4.
- a6400 winner in detail (camera-tested there): 9+3+3 exits -> 0x44, 4 timing words, and the crop: either the "SyncRCCalc" byte or (same thing R726 uses on the A7 III)
  CalcRC aspect `0x635D6432 14 -> 0e` (16:9 case -> 3:2 case); with a 3:2 readout that gives the whole picture. No front-end record touched.
- Functions of 4.04 that switch on the drive code and must accept 0x44: 0x637872c4 (front-end record), 0x63ce01ac (ImgModeDefaultParam), 0x6397dff6,
  0x637ae3ee, 0x637ae7f0, 0x6394b800, 0x6394b9f2, 0x639939e8, 0x63b811b6, 0x63b833d4, 0x63bc23f6, 0x63d84f9c, 0x63d9791e, 0x63d42290 (crop remap 0x44 -> 0x45).
  Do NOT list 0x44: 0x639345d8 (13 1f 4d 89), 0x63966bd6 (1f 4c 4d), 0x639b3740 (32 46 4c), 0x63bd17ac (46 4c 4d). To read next.
- **Code 0x44 on the A7 III is not the good route by itself.** Sony's selector run in Unicorn: 0x44 -> record 28 with the same sub-index 0 as HD (0x05/0x07 -> record 12), so it
  would fit, but record 28 shrinks the picture at once to **1008x1188** (h step 8127/4096, v step 4589/4096), record 12 (HD) keeps 2000x1124 (steps 1.0). So 0x44 = Sony's own
  full-height timing at 59.94 Hz, half the horizontal detail ("route A", soft but nothing invented for 30p/60p).
- **Route B (most likely what the author does; my inference):** keep codes 0x07/0x05/0x46 and make their own window taller, like R726 does for 4K: sensor column 17
  (start 371 -> 65, count 569 -> 671 pairs, step 3), record 12 vertical numbers +204, the HD transfer lists. HD 24p would then need NO timing change: 1358 lines x 910 clocks =
  1,235,780 of 1,501,500 clocks per frame. 30p/60p (1,201,200 clocks) needs the transfer period 910 -> 880 or less. 120p has 1320 line slots: the full 1350 do not fit (= his "about 98 %").
- Transfer lists: 0x637ae764(r1 = transfer mode) returns a record of list pointers (0xc8 bytes): mode 4 -> 0x646eeed4 (4K 24p), 0x17/0x18 -> **0x646ef960 (HD 24/30/60p)**,
  0x3d/0x3e -> 0x646ef5b4 (Super 35 4K, period 880), 0x26/0x27 -> 0x646efa64 (HD Super 35). Pointer places: +0 rcv0, +8 lnk0, +0x18 img0, +0x24 of0, +0x38 mux0, +0x48 trs,
  +0x54 drv?, +0x5c port5, +0x6c port9; the "1" lists (second half of the picture) are empty for HD. Each list = (register, value) pairs, ends with 0.
- **Front-end record, very regular:** R726 changes 65 fields in records 10 and 26 at the same offsets (60 x +624 rows, 2 x +312, 2 x +156, and the vertical scaler step
  +0x20e 5818 -> 6888, so that the height AFTER that scaler stays the stock one). In record 12 (HD) the same fields are 1136 + a constant, and Sony's own record 28
  (code 0x44, 1350 lines read, 1340 used) shows the numbers for the full height. So record 12 can be raised with Sony's own numbers for everything before the scaler
  and one step value 4096 -> 4832 (= 4096 x 1340/1136); everything after the scaler then stays as in stock HD (1136 lines, 1124 out). [CORRECTED below: only 38 of the 65 fields move, step 4831] To be proven field by field.
- Coordinator, 25 Dec: a10 must stay byte for byte; the HD version becomes a SEPARATE mod, off by default, refuses while a10 is on, undoes everything when off.
  If the evidence is thin, the read-only probe is the better result (owner tests on the real camera soon).
- Correction: the scaler step for HD is **4831**, not 4832. All of Sony's scaled records follow floor(in x 4096 / out) (5818, 4858, 4589, 8127) and R726 does too (6888).
- Sensor side, table 0x646f0320 (229 rows, 0x18 each, value byte of column c at row+4+c). HD = column 17, shared by 24/30/60p AND 120p. Targets for the full height, same seven
  registers R726 changes for 4K: 0x0012 22->26, 0x002c 4->0, 0x002e 17->21 (these three = Sony's own values for code 0x44), 0x0728/9 371->65, 0x072a/b 569->671 (step 3 kept, end 2078 kept).
  Column 19 is empty in all 229 rows: a private copy there would leave 120p on stock column 17 (mode->column words 0x63e202b0 and 0x63e202b8, both 17).
- HD list words at the places R726 changes for 4K are all "used lines + constant" again (rcv0 0x4cd, img0 0x481/0x47c/0x479/0x46f, lnk0 0x4bf/0x4b7, of0 0x47c/0x47a, mux0 0x917d0 = 1146x520,
  of0 0x123bc = 1149x65-1, trs 0x038d0481 = period 910, 1154 lines).
- New question (25p / PAL) from the coordinator: section "25p" below.

## 25p (camera set to PAL): the owner's question

**4K 25p in full 3:2: no, not at full width. HD 25p and 50p: the time is there, more comfortably than at 60p.** Read from the 4.04 image plus two camera results of others; nothing of this was run by us.

- 4.04 has a 25p sibling: drive code 0x89, timing row 27 (50 Hz table 0x63e213c0): sensor 525 x 2740, memory read-back 823 x 1718 per half frame (NTSC row 28: 525 x 2860 and 836 x 1718).
  It uses the same picture lists as 4K 24p (transfer record 0x646ef4ec: same rcv/lnk/img/of/port lists as 0x646eeed4) and only its own transfer list 0x63e16d68.
- R726 = 4061 lines x 726 clocks per frame. A 25p frame is 4.2 % shorter (2,877,000 instead of 3,003,000 clocks): at Sony's own filling (98.3 %) the 4061 lines need a line period of <= 696.
  **Exactly that was tried on a PAL camera: ArcaneLantern's test 24 (P 696, 4061 lines) came out broken; P 707 was broken on the NTSC camera too. 726 is the shortest period seen clean.**
- What does fit at 25p with the proven 726: 3895 lines, picture 3850 of 4016 = **96 % of the height, about 1.565:1** (between 3:2 and 16:10). That is a new step with its own ~209 numbers, not R726 with a PAL switch. Untested by anybody.
- What Open Gate a10 would have to know for PAL (a10 stays untouched, this is only the list): `tv_system()` already recognises 50 Hz; `ntsc_only()` refuses R726 there (`st=refused_ntsc_only`);
  `og_gate_setting()` and `og_read_s4k24()` want format 6 + rate value 3 (which value a PAL body stores for 25p is not known; the header says PAL was never tested);
  the 7 units that exist only for 59.94 Hz have 50 Hz twins: transfer list 0x63e16d84 `03360d6c` and 0x63e16dfc `0d6c0000`, ROM row 27 0x63e21654 `337` / 0x63e21658 `6b6`, runtime row PA 0x04200d10 / 0x04200d14, derived byte PA 0x04201b3c (38).
- HD on PAL: 25p and 50p both use row 18 of the 50 Hz table (525 x 2740 = 1,438,500 clocks). Full height at Sony's own HD period 910 fills 86 % of it (24p NTSC: 82.5 %; 30p/60p NTSC: 103 %, does not fit without a shorter period). 100p has 1370 line slots against 1320 at 120p.
- The real camera would have to show: the rate value a PAL body stores for 25p/50p/100p, and that rows 18/20/27 are the ones in use. The probe mod logs both.

## Corrections and closed points (late 24 Dec)
- **Memory room is no problem for HD** (closes that open point): the movie modes store ONE picture in a fixed 24 MB unit of the front-end chip (0x324 = 25,165,824 B; notes/research_rawvideo.md, read from the firmware and seen in the virtual camera).
  Stock HD = 2080 x 1149 x 2 B = 4.8 MB; full height (1353 lines) = 5.6 MB. (4K R726 fills 24.7 of the 25.2 MB and is camera-tested by them.)
- **Correction, front-end record 12:** NOT all 65 fields of the R726 pattern move. In Sony's records the scaler sits BEFORE block D (+0x3c..) in all 17 single-path records that scale (record 28 = code 0x44 among them) and AFTER it only in the
  four two-path 4K records (2, 10, 20, 26). Record 12 is single-path (12 marker fields, e.g. +0x0f2, +0x134, +0x1f0, +0x294, +0x344, agree). So only the 38 fields that are 1340-based in record 28 get +204, plus the step +0x20e 4096 -> 4831; the other 26 stay stock.
  My first idea "+0x214 marks the scaler position" was wrong (9 stills records break it). Strong inference, not a proof: no unscaled single-path record shows what the hardware does when the step is set.
- **204 is the right number of extra lines:** the picture origin in list img0 (reg fc0a1d14, VA 0x63e1a39c, `006a0101`) is 106; 106 - 204/2 = 4, exactly the origin R726 ends on for 4K (0x144 -> 4). And 1136 + 204 = 1340 = record 28.
- **HD list table is complete:** a scan for line numbers over all lists of a transfer record finds, for 4K 24p, exactly the words R726 changes (50 line words + 2 products + 2 origins; the 12 others sit in a drive table 0x63e15610 that only has rows for 4K 24p and 4K 30p) and nothing R726 leaves alone.
  The same scan on the HD record gives 28 line words + 2 products (0x63e1ddb4 = 1149 x 65 - 1, 0x63e1d6a4 = 1146 x 520) + 1 origin = 31 words.
- **Danger found:** 24 of those 28 words are SHARED with HD 120p (record 0x646efdd4 points to the same rcv/lnk/img/of lists), all of them with HD 30/60p, and sensor column 17 is shared by all HD rates. Raised for 24p only, they would give 30/60/120p a height their timing does not have room for.
  So an HD Open Gate must follow every change of Record Setting (that is what the author's "switches to the matching mode by itself" does) or refuse to stay on. This is the main reason not to ship a writing mod untested.
- Sensor plan checked against R726: both keep the last line where it is (R726 start + count = 2079 before and after; HD start + 3 x count = 2078) and move registers 0x0012 / 0x002c / 0x002e by the same amounts (+4, 4 -> 0, +4).
- a10's behaviour with the shared byte changed was read in its source (og_apply: one segment on target, the others stock -> `st=refused_mixed`), not run.
