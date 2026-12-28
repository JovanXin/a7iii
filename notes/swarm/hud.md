# Job hud: Cinema HUD, False Color, Fn Tiles, Arri Curves, Full Touch Menu, Mods Tab Look (and LCD Check) for the master pack
Base = the 12 mods in ext/upstream_main/experimental/final_update_v2/MLV2.TAR (camera-tested by them). Their sources rebuild here byte for byte (Touch Menu and Tab Look excepted: taken as files).

## State, 25 Dec 00:26: finished, handed over
Ready files: `dev/port/hud/mods/`. Five are their files byte for byte, one is patched (Cinema HUD); their own HUD lies beside it as `CinemaHUD_original.mod`. The whole difference: `dev/port/hud/CinemaHUD_issue12.diff`
(29 changed lines) plus our `mod_common/full_repaint.h`. Build: `zsh dev/port/hud/build.sh cinema_hud`. Into a pack: `--replace CinemaHUD.mod=dev/port/hud/mods/CinemaHUD_issue12.mod`.

What was checked, and how far it goes
- Simulated: 27 HUD tests; their untouched file fails the red-frame tests, the patched one passes; with the patch's flag cleared it behaves like theirs again (tests/patch_switch.py).
- Simulated with both real core.bin (theirs 16 places, ours 48): the 12 exact files are read, listed and relocated the same way (tests/load_pack.py); HUD switched OFF/ON/OFF/ON/OFF (tests/both_loaders.py).
- Virtual camera with both loaders (pack48, pack16; HUD patched, the other 11 theirs): no ERR, the four auto-on mods ON, Fn tiles step in Movie, Sony's tiles back in P, health check clean. Fn Tiles OFF/ON: only with ours.
- NOT shown in the virtual camera: that the red stays WITHOUT the patch. The control never ran (all 5 starts since 00:04 failed, the 2 before that worked: overloaded Mac, swap nearly full). So the virtual camera says "no harm", the cure rests on the simulated
  test and on the reporter of issue #12, who writes that the same method worked on his A7 III (his words, mod_fixes.md 6). To run it when the Mac is quiet: `heavy.sh hud zsh dev/port/hud/tests/cam_control.sh`.
- Never on a real camera: the patched HUD.

For everybody using the virtual camera: `serial_hub()` in tools/emu.py allows 0.1 s per send and ends for good at the first slow one ("no answer", "console dead" while the screen lives). `cam.sh free` then says "free" although
the process lives on with up to 2.6 GB: check emu/NAME/pid. Not changed by me (shared tool); a longer time limit around `k.sendall` would do.

| Mod | Same bytes as theirs | Our patch | Reason | Risk on the real camera |
|---|---|---|---|---|
| Cinema HUD | **no**: 8,656 B b31491298d050c3a (theirs e21eaffef816f824 = `CinemaHUD_original.mod`) | `CinemaHUD_issue12.mod`: one full repaint when the red frame ends (29 changed lines, 3 address words more) | issue #12 / #8, seen on real cameras; their own file fails our tests 24 and 25 (simulated screen that keeps old pixels, with Sony's own two functions) | **low**, but new: never run on a real camera by us. One byte, only after both of Sony's functions were compared; else it behaves like theirs. Leave Frame Blink Off at first (On = a full repaint every second while recording) |
| False Color v2.12 | yes 00bf3ad32ca0aa9f | none | no fault found. Our v3 (stops, skin, clip, night screen) is only "nice": left out | low (camera-tested by them) |
| Fn Tiles a12 | yes 3b665e15b9b68531 | none | our change was only the ERR line on the MODS page: left out | low (camera-tested by them) |
| Arri Curves v2 | yes 9996a4d1d4e4f00d | none | our lock against Film Sims 3D: the restart it was made for has another proven cause (looks2.md) | low alone. Together with Film Sims 3D or Recipe Lab not judged here: only one colour mod ON at a time |
| Full Touch Menu | yes 24ec76dc39f1908a | none | we never had a change | low (camera-tested by them) |
| Mods Tab Look | yes d3c6cf786da79235 | none | we never had a change | low (camera-tested by them) |
| LCD Check | in no pack | none | test tool | - |

Licence: every file in dev/port/hud/src/cinema_hud and cinema_common is their GPL-3.0 code (HUD with our patch); mod_common/full_repaint.h and tests/ are ours.

## Log of the work (oldest first)

- started: files differ in these places only: cinema_hud (.c 36 lines, .S 6, build 11, test 131), false_color (.c 240, build 16, tests), fn_tiles (.c 16, build 9, test 49),
  arri_curves (.c 30, build 11, test 121), cinema_settings.h 14; menu_touch_full and lcd_check differ only in their build scripts (paths), no C differences.
- their unmodified sources (upstream_main/src) rebuilt here with BIONZ root = ext/prism (ext/bionz_alex has no mod_v2.ld): CinemaHUD e21eaffef816f824, FalseColor 00bf3ad32ca0aa9f,
  FnTiles 3b665e15b9b68531, ArriCurves 9996a4d1d4e4f00d = byte for byte the mods in final_update_v2 (camera-tested by them). So the sources are the tested version, every diff line is ours.
  LcdCheck builds (1a670fcb5e864108), it is not in that pack. MenuTouchFull NOT rebuilt: its script wants /opt/homebrew/opt/llvm/bin/clang, missing on this Mac; its .c, .S and test are line for line equal in both trees.
- Our changes, read from the diffs: HUD = full repaint when the red frame ends (issue #12) + ERR page; Fn Tiles = ERR page only; Arri = refuses while a Film Sims look is live + ERR page;
  False Color = v3.0 (S-Log3 views Stops / Skin only / Clip only, Night screen, stops legend, ERR page); cinema_settings.h = accepts rwxp mappings and a hooked Backup_read (Rear LCD 60fps).
- MenuTouchFull in lab_final, lab_next, lab4 = 24ec76dc39f1908a = the camera-tested file: nothing of ours differs there. Port folder dev/port/hud/src = copy of our sources to work on;
  dev/port/hud/tests.sh SRC OUT runs the tests split (part.py), 4 at a time. Next: baseline (theirs on theirs, ours on ours), then judge each change.
- MenuTouchFull rebuilt with llvm@22 gives other bytes (2416f8d2...) than the tested file: keep the author's binary, do not rebuild. arri_curves_tables.h is identical in both trees.
- Fourth Fn tile: mailbox, slots and nopt have 4 places, 3 used; strings 25 of 32 used. Best owner = Expo Lab (exposure strip, movie S-Log3; display only). Frame Lab overlaps Guides/Grid, Focus Lab has
  its own button, Shot Lab has only Focus pull for movies. Plan: 4th slot optional (its checks fail -> only it is skipped), Sony's tile stays while Expo Lab is OFF. Candidates in root A, photo-only,
  never compared by ViewFnMenu: 81 Interval Shooting, 72 Smile Shutter, 17 Aspect Ratio, 14/16 Image Size/Quality.
- CURVES by numbers (tools: scratch curves.py, read out of the two finished .mod files): all four tables identical in theirs (pack v2) and ours. Level = (code-64)/876, straight lines between knots:
  scene 0 / 18 / 90 / 200 / 460 % -> S-Cinetone 1.8 / 40.9 / 84.1 / 99.1 / 109.0 % (Sony's graph 1.5 / 40.5 / 84.1 / 99.1 / 109.1), flat 109 % from about 450 %.
  ARRI Classic -5.5 / 38.9 / 76.5 / 91.6 / 102.7 %, 104.3 % where stock S-Log3 ends (553 %), 105.7 % at the end. Its black is code 16 (video black is 64): scene levels under about 1.3 % lie below
  0 % video. Same in the camera-tested file, only calculated here, not changed.
- Their unmodified tests on OUR builds: Fn Tiles 18/18 OK; False Color 63/64 (the one: counts 2 menu rows, ours has 5); HUD fails only because their simulated camera does not map the page our repaint check
  reads and counts 9 words (ours 12); Arri because ours maps more memory (looks for a Film Sims look first). In our copies of these files only those lines differ.
- cinema_settings.h is used by Open Gate only: not part of this job.
- False Color judged: ours with the new rows at default = camera-tested v2.12 in every write, register, redraw and log line (test_false_color_v3 test_60, 40 seeds x 60 random events, simulated).
- Tile 4 facts: heap used 0x1824 of 0x2000 (a 4-option tile needs about 0x320), Fn list names by position read from viewUnified4 relocations (81 IntervalShooting 0xa72d00, 47 SilentShutter 0xa74924,
  72 SmileShutter 0xa73204, 17 aspect 0xa73ccc, 66 file format 0xa72648; all in CautionConfig .bss). Still to find: class table + property object of the chosen item, is it offered in Function Menu Set, grey in movie?
- Interval Shooting (list place 81, item CC+0xa72d00, props CC+0xa2eab8) and Silent Shooting (47, CC+0xa74924, props CC+0xa41580) are built by the same constructor call (CC 0x674b44) as Wireless
  Flash = plain CmnViewSettingNode (class [7] of fnt_api.S). CC reference base 0x14dfa000. Which one Function Menu Set offers on this body: to be seen in the virtual camera.
- Design: tile 4 = "Exposure" (Expo Lab): Off / Strip / Strip + Mid / Histogram, movie mode only; Sony's tile stays while Expo Lab is OFF in MODS; if tile 4's own checks fail, only it is left out.
- NEW GOAL from the coordinator: their .mod files unchanged (bytes of final_update_v2) are the default for Cinema HUD, False Color, Fn Tiles, Arri Curves, Touch Menu, Tab Look; leave them only for a
  proven fault, smallest patch. Fn shortcut for our mods = separate mod beside theirs or not at all. Check 48-place loader against their Fn Tiles. The 4th-tile-inside-Fn-Tiles plan above is dropped.
- 24 Dec 23:33 times in the lines above were guesses and are removed; from here on they come from the clock.
- 24 Dec 23:36 minimal HUD patch built from THEIR source (dev/port/hud/src/cinema_hud, 29 changed lines with build script and address table; takes code from their GPL-3.0 cinema_hud.c). Tests: 27 of 27
  (these tests do NOT use a loader; the first version of this line said "with both core.bin", which meant nothing: see the next entries). Their own file on the same tests: fails only 24, 25 (red stays), 26 (needs the new code) and the word count in 01.
- 48 places and Fn Tiles: it never looks at the loader's table. It finds False Color and Cinema HUD through the mailbox in the shared drawing page (GraphicsEngine+0x22c, page +0x100). Our loader's menu
  lines carry no setting number and no text number (core.c node_int_prop / node_resid_prop, names by setTextDirect), so they cannot meet Fn Tiles' numbers 0x7f0-0x7f2 / text block 0x2fe / image block 0x66.
  Touch Menu reads Sony's own menu tree and treats MODS as "not a plain setting tree" (tab_pages = 0): no page or place number of the loader in it.
- 24 Dec 23:37 test packs dev/port/hud/pack48 (loader_big + our guard) and pack16 (their loader and guard): their 12 mods, only CinemaHUD.mod differs. Queued in heavy.sh: scratch hud/session1.sh
  (/private/tmp/claude-501/s/073013368586/scratchpad/hud/session1.txt): auto-on, Fn tiles pressed in movie, Sony's tiles in P, red frame with the recording state set from outside, Fn Tiles OFF/ON.
- Fn shortcut for our mods, beside theirs: their Fn Tiles code already handles a 4th place (its page has slot[4], nopt[4], 32 text places with 25 used, the mailbox has tile[4]; loops run to nslot/ntile).
  A mod of ours could fill that place in Fn Tiles' own permanent page (data only: no hook, no address both write), Sony's list entry 81 is then swapped by their tested code and put back by their OFF.
  Conditions to check first: page magic FNTP, version 5, nslot = ntile = 3, state PATCHED, page tail 0x1c00-0x1fff all zero. No free icon of our own (their icon hook knows 21): one of Sony's.
- 24 Dec 23:40 loader check done properly (tests/both_loaders.py, simulated): patched HUD switched OFF/ON/OFF/ON/OFF through the real core.bin of ours (34028a28..., 48 places) and theirs (3795031f..., 16 places);
  red frame gone at the first render after the 4 Hz question, one full repaint. Same result with both.
- 24 Dec 23:40 baseline confirmed from the log: their tests on their builds and our tests on our builds all pass (False Color 64 + our 27, HUD 28, Fn Tiles 19, Arri 17). So nothing we leave out was broken, it is only not needed.
- 24 Dec 23:40 HUD patch, how often it repaints: Frame Blink is Off by default -> one full repaint per REC stop. With Frame Blink On -> one per second DURING a recording (without the patch the frame does not blink at all,
  the old red stays). Never tried on a real camera: leave Frame Blink Off for the first test.
- 24 Dec 23:40 Fn guest tile, simulated on their UNCHANGED FnTiles.mod (tests/guest_tile.py, FNT=folder with their build): another mod can fill the free 4th place as pure data (0x318 bytes in the empty end of their page,
  string places 25-30, no hook, no byte of their code). Their stub then swaps list place 81 too, greys it while the owner mod is OFF, gives all four back in photo mode and at their OFF. After their OFF/ON the
  guest is gone until its mod adds it again. Only read, not tested: place 81 = Interval Shooting (names in the firmware's relocation table; the harness has a filler there), whether the camera lets it into the
  movie Fn menu, the look of the tile. NOT BUILT: it changes the most used, camera-tested path for a convenience.
- 24 Dec 23:47 both real loaders read the 12 exact files of pack48 / pack16 (tests/load_pack.py, simulated with Sony's real 4.04 menu code and libraries): no ERR, 2 pages of 6, same options in both. My six switched ON by
  the loader itself: same address words moved in both (HUD 12 = 1 viewUnified2 + 11 libObj, with the three new ones right; Fn Tiles 23; False Color 8; Touch 29; Tab Look 2; Arri 0).
  Limit: the harness has no running camera. Cinema HUD and Full Touch Menu stop there inside Sony's code; their untouched HUD stops at the same instruction (libObj +0x5e1084), so it is not the patch.
  The patch's check of Sony's two functions passed on the bytes of the real library. First tries of this script showed ERR for most mods: that was the harness without libraries, not a loader fault.
- 24 Dec 23:47 hook-writing fault of looks2.md (restart): only Film Sims 3D and Recipe Lab hook the busy event function. Of my files only Fn Tiles (2), Touch Menu (2) and Tab Look (1) have hooks, none there.
- 24 Dec 23:47 virtual camera: my session waits in heavy.sh behind "iphone" (sleep 900, since 23:35). Disk 4.5 GB free, heavy.sh starts nothing below 5 GB, my own files are 6 MB: somebody else has to make room.
  To run it later: heavy.sh hud zsh scratch session1.sh, or tests/hud_cam.py TAG base tiles red fnoff fnset with a camera called "hud" (pictures go to the folder in OUTD).
- 24 Dec 23:48 their untouched mods beside our 13 (only read): cinema_pr_hub.h, fnt_mbox.h and cinema_geom.h are byte-identical in both trees, so everybody agrees on the shared drawing page.
  Draw places: 0 HUD, 1 Recipe Lab, 2 Film Sims 3D, 3 reserved for Arri, 4 Shot Lab, 5 False Color, 6 Open Gate, 7 our second page (lab_hub.h: Frame, Focus, Multi Shot, RAW Probe, Expo, Pre-Capture, Wi-Fi
  Sync, Motion Log). None twice, as long as their test tools LCD Check (place 7) and LV Probe (place 4) stay out of the pack.
- dev/experimental/master0 (23:36) already carries the exact bytes of all six of my files, HUD unpatched. Touch Menu and Tab Look were the author's bytes in every pack we ever built; Tab Look and Arri Curves were
  missing from lab_final / lab_next only for lack of places in the 16-place loader. To take the HUD repair: --replace CinemaHUD.mod=dev/port/hud/mods/CinemaHUD_issue12.mod in build_lab_pack.py.
- 24 Dec 23:57 VIRTUAL CAMERA, pack48 (loader_big, our guard, their 11 exact mods + patched HUD): loads, no ERR, the four auto-on mods come ON, health check clean. Movie Fn menu: False Color and Guides stand where Drive
  Mode and Flash Mode are, each press steps on; P mode shows Sony's own tiles again (pictures looked at). Red frame: gone 0.05 s after "recording over", 0 red pixels for the 4 s after it.
  OPEN: while "recording" the red count drops to 0 for single snapshots although Frame Blink is Off. Control with their untouched pack v2 queued (session2.sh) to see whether that is the emulator or the patch.
- 24 Dec 23:59 same session: Fn Tiles OFF gives Sony everything back and ON works again under loader_big, no "left over" bits in fnt_off, health check clean. Pictures of the red frame looked at: drawn while
  "recording", clean picture afterwards, guide / icons / legend still there. Next in the same job: pack16 (their loader and guard + patched HUD), then the control with their untouched pack.
- 25 Dec 00:04 VIRTUAL CAMERA, pack16 (their loader and guard, patched HUD): same result as pack48. 12 mods listed, no ERR, same four ON, tiles step, Sony's tiles in P, red frame gone at the first look after "recording
  over", 0 red for 4 s, health check clean. The single-snapshot drops during "recording" are there too (6 in 4 s; 20 with pack48). Place given back. Waiting for the control with their untouched pack.
- 25 Dec 00:08 control run failed for a reason of its own: pack v2 installed, then the virtual camera did not come back from the snapshot (serial timeout in emu.py, busy Mac). NOT a result. cam.sh free said "free", but
  the process was still alive with 2.6 GB: stopped by its number. Whoever sees "the emulator is not running" should check emu/NAME/pid. Second try queued (tests/session3.sh).
  From the logs of pack48/pack16: the patch asked for no repaint while "recording" (no hud_rec / hud_busy / hud_plane change, Blink Off), so the single-snapshot drops are not its doing.
- 25 Dec 00:17 control with pack v2: three starts, three times the emulator's serial console was dead after the snapshot (screen fine: MODS page as with my pack). Not a fault of their pack that I could show, no result.
  Better control, same boot and same file: the patch's own flag paint_ok (HUD state +124) cleared from outside = the author's behaviour. Simulated (tests/patch_switch.py): flag 1 red gone / 1 repaint, flag 0 red
  stays / 0 repaints. The same in the virtual camera is queued (tests/session4.sh, part "ab"). The tests in src/cinema_hud need CORE_BIN=dev/src/loader_big/build/core.bin (plus AVCAM, FW_LIB) to start at all.
- 25 Dec 00:26 "ab" control (session4): first start console dead, second start the emulator hung at 0 % CPU while restoring; no result. Both leftovers were my own processes, ended by number; emu/hud (711 MB) deleted.
  First sight of the same failure with pack48, which had run at 23:52: so it is not their pack. Older logs hold no control either (in t/fixes/first/cam_b.txt Sony still answered "recording", so the red was right to stay).
- tests/part.py and tests.sh of the first plan removed (the 27 tests take half a second). Scripts renamed: cam_both_packs.sh, cam_control.sh; pictures in tests/pics.
