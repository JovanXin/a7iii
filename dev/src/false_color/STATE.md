# False Color + night screen: where the work stands (24 Dec 2026, paused on the coordinator's word, go on after 04:13)

## PAUSED 24 Dec, 04:38 (battery 22 %): where it stands
**Written:** `false_color.c` v3.0, `build_false_color.py` (5 settings rows, paths from the environment), `test_false_color_v3.py` (27 tests, new), `README.md` (new part on top,
the author's text below as history), `slog3_views_preview.png`, `reference_v212.mod` (the author's file from his pack, only for the side-by-side test).
In the author's `test_false_color_unicorn.py` only the AVCAM path and the row count (2 -> 5) changed. His originals: `~/a7iii-lab/old/false_color_v212_author/`.
**Tested on build `3edacb4bf97166023bed56f00add2dbf1636bfbadacbe4e908bbf59ea126794b` (15,540 bytes):** author's 64 of 64, mine 27 of 27. Simulated only: no virtual camera run, no real camera.
Build and test: `. ~/a7iii-lab/t/fc/env.sh`, then `$RE_PYTHON build_false_color.py`, `$RE_PYTHON test_false_color_unicorn.py` (12 s), `$RE_PYTHON test_false_color_v3.py` (95 s).
**Pictures** (calculated from the tables the mod writes, looked at): `t/fc/sim/final_slog3.png`, `final_night.png`, `final_legend.png`.
**Next:** 1. read README.md once more from top to bottom. 2. Delete `t/fc/pics` (copies of two photos). 3. Short report to the coordinator.
4. Step 5, only after "plugged in": pack with `build_lab_pack.py experimental/fc_test --replace FalseColor.mod=...`, `cam.sh take fc`, read tables and registers back.
**To tell the coordinator:** the night screen survives the power switch (standby), as the MODS page still says; only Off or the battery ends it. The task said "end cleanly on power off".

## Older notes, from before 04:16 (the sources were still the author's then)
- `build_false_color.py` and the test file still hold the author's own paths (`/Users/lovewaveph/...`), so they do not run in place on this Mac. A copy with only the paths changed, `~/a7iii-lab/t/fc/orig/`, builds byte-identical to the pack's mod (sha256 00bf3ad3...) and passes 64 of 64 tests.
- Environment: RE_PYTHON=~/a7iii-lab/re_venv/bin/python, BIONZ_ROOT=~/a7iii-lab/ext/prism, AVCAM=~/a7iii-lab/fw404/av-cam.bin, FW_LIB=~/a7iii-lab/fw404/lib.
- Virtual camera (read in `qemu*/hw/misc/cxd90014_vph.c`, same file in both trees): it draws the picture and menus straight from memory and never uses the panel tables, so its screen cannot show false colour. It does store register writes: read 0xF344512C.., 0xF3445400/450/4A0 back and render on the Mac. Not tried yet; no camera taken, none queued.
- Panel fields (disassembly): matrix 1 11 bits, matrix 2 10 and 8 bits, tables 33 knots of 11 bits. Sharper bands through matrix 1 x2 are left out: the order matrix 1 -> tables is not proven.
- Mac model `~/a7iii-lab/t/fc/sim/`: `lcdsim.py` (S-Log3, pipe, dE2000), `pick.py`, `opt2.py` (palette search). S-Log3 formula checked: 18 % = 420, 90 % = 598, +6 stops = 93.9 IRE.
- Sony's assist modes boost colour BEFORE the tables (gains 1.3 to 2.6 in the S-Log3 assist).

## Decided
- Settings page (bytes 0-4): `Palette` Off|Rec709|S-Log3|Atomos|Skin|Night screen; `Legend` Off|On; `S-Log3 shows` Standard|Stops|Skin only|Clip only; `Night color` Red|Normal; `Night brightness` 3 steps. Defaults = the author's behaviour. Night and palettes share one row, so they cannot both be on; the Fn tile's S-Log3 shows the chosen S-Log3 view.
- Fn tile while night is on: `fc_tile_set` refuses, `fc_tile_get` returns 0 (Fn Tiles only knows 0-4).
- Views: 0-3 author's, 4 stops, 5 skin, 6 clip only, 7-9 night red, 10-12 night normal. Chroma zeroed for all except 6 and 10-12.
- Views that keep chroma need: "shown" and OFF decided by comparing the tables (new flag `lut`, also in `fc_sync`), `fc_apply` writing chroma back, `fc_is_ours` over all views, legend only when nothing is pending.
- `fc_cfg`: want = Palette row if it changed, else the current pick; re-apply when the view differs. New state fields at the end of the struct, raise BSS.
- Refused ON: entry stub passes r4, `mod_show_err(rec, "False Color", ...)`, page shows ERR.
- Stops by knot: k0 Sony, k1 floor, k2 -4, k3 -3, k4 -2, k5 -1, k6-7 Sony's grey, k8 +1, k9-10 +2, k11 +3, k12 +4, k13-14 +5, k15-16 clip, k17-32 Sony (menu white stays white, black stays black).
- Candidate colours (0-255, convert with `drive_of`): floor 185,0,215; -4 0,5,95; -3 15,125,255; -2 95,195,235; -1 30,150,118; +1 255,115,220; +2 255,254,190; +3 237,189,0; +4 255,137,0; +5 94,49,9; clip 255,0,0. Model: smallest dE2000 12.3 for exposures 1 stop or more apart. Not looked at yet.
- Skin only: k5-6 orange (dark skin), k7-8 pink (light skin), rest black and white.
- Night factors /256: red 256, 136, 73; normal 136, 73, 39 (calculated for screen gamma 2.2, not measured). Stays on across the power switch, as the page says; battery out ends it.
- Legend for views 4-6: stop numbers 5 4 3 2 1 0 1 2 3 4 5 6 instead of IRE, 14 grey steps.

## Decided on the pictures (24 Dec, 04:30; sheets in `t/fc/sim/v1.png` to `v4.png`, model, not camera)
- **Clip only marks in the GREEN table only: clipped = magenta, crushed = neon green (1023).** Why: marks in all three tables act per channel, so with a picture in colour
  a brown face's shadow side turned blue-violet though it was not crushed, and one lamp showed two warning colours. Green carries 72 % of the brightness, so green-only marks
  follow brightness best: wrongly marked dark pixels in the test scene 734 against 3,778 (assist off), 3,354 against 7,512 (assist on). A dull green looked like plants, so neon.
  What it misses: a lamp that clips in red or blue alone. Clip starts to tint at +5.3 stops, full at +6 (the user's clips end at 94.5 to 95 %, knot 15.1 to 15.2).
- **Skin only is black and white around the bands.** With the picture in colour the tables colour each channel by itself: faces came out violet and red.
- **Night, normal colours: scale the brightness code and go back through mode 0's calibration**, not the table values: plain scaling gave a green cast (19 codes on greys, now 1).

## The original steps (1, 2, 3, 4 and 6 done; 5 waits for "plugged in")
1. Write `t/fc/sim/scene.py` again (its call was cancelled, nothing saved): grey ramp plus scene from `t/fc/pics/bluehole_shore.jpg` with five skin tones, grey and white card, black cloth, warm lamp. Look at stops, skin, clip only and night in display modes 0 and 2.
2. Clip only, still open: red and violet marks (all channels) or marks in the green table only (magenta and green). The assist's colour boost may give false marks; decide on the pictures.
3. Paths from the environment in build and test; then `false_color.c`. In the author's tests only the settings row count (2 -> 5, test_01) should need changing.
4. Own tests: every view, refusals with `core_sim.py` (ERR), OFF, power off and on, option change while ON, night against tile, viewfinder.
5. Pack `experimental/fc_test` (`--replace FalseColor.mod=...`), `cam.sh take fc`, quality bar, registers read back and rendered, `cam.sh free fc`.
6. README (button steps, S-Log3 table, limits, what is proven how, nothing run on the real camera), delete `t/fc/pics`, report of at most 25 lines.
