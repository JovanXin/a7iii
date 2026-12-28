# Notes since the restart (23 Dec 2026, from 22:50). Newer than NOTES_FULL.md; where they differ, this file wins.

## The shutter wire ("spinal reflex")
- The shutter button is wired to the camera core. While the wire is on, the core answers START (0x750a) with event
  0x310085e4 NOTIFY_CAPTURE_FAIL (seen in the emulator). Sony switches the wire off for its own self-timer.
- Switch: command 0x7512, async to object 8, category 0x3100, relay param 1 = running number, 0x9513 and 0x9514 =
  `ParamStd<bool>` (ctor ref 0x063c3ff0, dtor ref 0x063c7360), both false = off, both true = on. The UI is told by event 0x31008508.
- **Reading its state:** Sony's camera object (getter libObj+0x9fc92c, ref 0x06cbc92d, no arguments, safe from any thread:
  523 callers) keeps one byte per contact: +0x98 half press, +0xb8 full press. Only 0xc5b444 writes them, and that runs when
  the core has answered (0xc5b518) or when nothing had to be sent (0xc5b810). Core ids: 0x404a off, 0x404b on.
- Stock bytes of the getter (16): f8b500af104c114b7c44e658336813f0.
- Sony may put the wire back by itself after a capture start (`pvt_CheckSetSpinalReflex` 0x71f308, called at 0x6ec69a):
  still to be watched in the emulator.

## Shot Lab (dev/src/shot_lab, copy in ~/a7iii-mods/wip_shot_lab/src)
- `wire(0)` before each of the mod's photos if the wire is on, `wire_back()` at the end of a set. Never while the power switch
  is off, not under the finger (retries from the thread's loop, 5 s at most), left alone if Sony had it off (self-timer).
- A failed capture (0x310085e4) is retried after 0.5 s instead of waiting 4 s.
- 42 relocated words; 44 simulated tests pass (the simulated camera now refuses LOCK/START while the wire is on).

## Research results
- `research_cameras.md`, `research_hacks.md` (web only). Correction to both: the live-view pixel buffer (VPH channel 0) is
  **compressed** (dev/src/lv_probe/README.md, camera run 2), so waveform and pixel spot meter are blocked at that buffer.
  Sony's own histogram and metering values are being checked instead.

## Hidden in-camera modes (found 23:05, nothing tried yet)
- Sony's names in this firmware: CAP_MULTI_SHOT_NR 0x315, MULTI_SHOT_NR_LEVEL_NORMAL/HIGH 0x454/0x455 (parameters 0x9811, 0x9999),
  EXP_MODE_HAND_HELD_TWILIGHT 0x103, EXP_MODE_ANTI_MOTION_BLUR 0x104, SET_SWING_PANORAMA_SETUP 0x757a; the core has
  `[MultiShotNRLevel]`, PanoramaStitch, PanoramaSweepStart. Being checked by an agent -> notes/incam_modes.md, dev/src/incam_stack/.

## First emulator run of the wire fix (23:12): not enough yet
- The mod's 0x7512 off is accepted (0x31007513 + 0x31008508), but Sony's UI answers the event 0x31008508 within ~20 ms by
  sending 0x7512 on/on (from pvt_SetSpinalReflexCmd, libObj+0x710fc2), because its rule pvt_CheckSetSpinalReflex (0x71f308,
  called from 0x711078) says "on" outside self-timer mode. So the rule must say "off" while a set runs.
- Keys in emu.py: `s` = half press only, `spc` = full press.
- Fix (23:25): third hook of Shot Lab at the top of pvt_SetSpinalReflex (libObj+0x711078, ref 0x069d1078, 12 stock bytes
  b0b500af05460c460ef042f9, 31 callers): answers 0 ("not allowed", as Sony's own rule does in self-timer mode) for "on" while a set runs.
- Virtual camera rebuilt: ~/a7iii-lab/REBUILD.md and rebuild.sh; `zsh tools/fresh.sh RUN PORT`.

## 23:17: Shot Lab takes its own photos in the virtual camera
- r2, pack with the third hook: 3-shot stack, one press -> 3 captures (events 0x31008501, 0x31008503, 0x3100850b, 0x31008500 for each),
  wire off once and back on at the end, focus stepped and returned, `sl_end 00000303`, no CAPTURE_FAIL. Trace: t/wire4.txt.
- 23:20 (r2): series of 5 = exactly 5 captures (sl_end 00000b05); half press stops a 20-shot series after the current photo (sl_end 00000e03);
  MENU mid-set ends it after photo 2 (sl_end 00001002), wire back on, next hand press normal. Traces t/sA.txt, t/sB.txt, t/sC.txt.

## Second wave, started 23:30 (user: "you can spawn multiple subagents to test different things ... add different kinds of mods")
| Agent | Job | Files |
|---|---|---|
| a7571f77f24ebe3d5 | Expo Lab (meter, clipping from Sony's histogram, shutter angle) | dev/src/expo_lab |
| a2270c1494367abfe | Focus Lab (distance, DoF, infinity, hyperfocal) | dev/src/focus_lab |
| a5a4df639de5d1197 | Frame Lab (lens crop lines, shapes, grids) | dev/src/frame_lab |
| a5841414bd70cecf8 | own .cube looks into Film Sims 3D | ~/a7iii-mods/tools/looks, add-look.sh |
| ace52f52200393ab7 | tries to break the pack (camera mods13, port 5562) | notes/test_report.md |
Still running from the first wave: a83e1b65d8cf68026 feasibility, ab0cc1eb228afe956 Mac stacker, a8ba06f4c0328d850 loader,
a54f33e804f4b9db3 faults, a48f28bc20b397311 in-camera stacking.
- Loader takes 16 mods / 3 pages (13 proved, t/m13.png). Shared: tools/cam.sh (3 cameras), cinema_common/lab_hub.h, tools/cinema/build_lab_pack.py.
- Planned for me: Shot Lab modes = Focus stack | HDR bracket | Photo series | Pre-capture | Bulb timer | Focus pull;
  "1 per press" becomes a value of Shots; Start by Button | Eye sensor. HDR: command 0x6504 (0x9574 int8 dial steps), read back shutter
  with model "@M00B" info 0x35 (feasibility.md blocks A, 22, 8).
- 23:33: r2 had restarted by itself after the 16-photo series ("cxd4115-wdt: ch0 expired" in emu/r2/qemu.log). Pausing QEMU (12 x 1 s)
  gives the same line, so a stalled Mac can cause it. cam.sh/fresh.sh now start with `-action watchdog=none`. Still owed: a long idle
  run after a series with 0 expiries.
- tools/post.py RUN PORT EVENT... (POST_ADDRS=0x075e88b8,0x063c0a54,0x06b229dd,0x06b23f89) pushes events into Sony's queue; tools/slon.sh.

## 23:34 to 00:15 (24 Dec)
- Long run: 20-photo series to its end = exactly 20 (`sl_end 00001414`), then 5 idle minutes, no restart, 0 watchdog lines. 13-mod pack: menu 1/3-3/3 OK.
- **Virtual camera now**: mode dial works (`~/a7iii-lab/qemu_dial`, patch `patches/qemu_mode_dial.patch`): keys 1 P, 2 Auto, 3 SCN, 5 Movie, 6 MR2,
  7 MR1, 8 M, 9 S, 0 A, never 4 (S&Q stops the core); `=` / `-` turn the EV dial. ISO menu: `right`, then `up`/`down`, `ret`.
  `cam.sh`: max 4 cameras, queue in order (tickets in emu/queue), loads the pack in the older build `~/a7iii-lab/qemu`, saves, goes on in qemu_dial,
  because the loader's guard sometimes refuses there (`FREEZE_STUCK state=R`, -92: it looks once at a busy Sony thread; harmless).
- `tools/slnew.sh NAME`: build Shot Lab, pack `dev/experimental/sl2` (13 mods), start camera NAME, mod ON, snapshot slfix. `tools/slstate.py NAME PORT FIELD..`
  reads (FIELD=VALUE writes) Shot Lab's state; `slrun.py --set cfg=0x.. --set cfg+4=0x..`; `tools/letgo.py PORT` frees a halted camera.
  Tools use the build the camera runs (t/build_NAME). `tools/fnd.py LIB VA` disassembles a function. Never edit a running zsh script in place: rename.
- **Sony's UI values** (read in the emulator, UI thread): exposure mode 1 P, 2 A, 3 S, 4 M, 5+ auto/scene; ISO chosen 0 = AUTO; shutter = numerator/denominator
  of the nominal value (1/250 = 1, 250), BULB numerator 0xffff; EV step 2 = 1/3, 3 = 1/2. More in feasibility.md block B.
- **Photo by event**: push 0x15020012 (infrared remote, SHUTTER) -> Sony takes one complete picture, wire stays on (feasibility.md block 0, 11 of 12;
  0.02 s after live view came back = CAPTURE_FAIL, so wait 0.2-0.3 s).
- **AE lock**: viewUnified2 0x1461845d setAel(0 lock, 1 off); compensation without storing: 0x14638fed (switch 1, step, value). UI thread.
- **Shot Lab version 2** (source dev/src/shot_lab, v1 in old/shot_lab_v1_2314): modes Focus stack | HDR bracket | HDR stack | Photo series | Bulb timer |
  Focus pull; Shots 1 per press|3|5|9|20|No limit; HDR step 1-3 EV; photos by the remote's event, self-timer commands as fallback; exposure held with
  AE lock in stacks and series; HDR by compensation (P/A/S, M with ISO AUTO) or by dial clicks 0x6504 (M, fixed ISO), counted in clicks, read back,
  always put back; a remote may start a set. 55 test functions, all pass (tools/sltest.sh). Virtual camera: HDR not proven yet.
- **Hidden multi-shot NR runs** in the virtual camera (agent, 00:02): ISO "_NR" value to the core -> cap_mode 0x14, one press, 4 exposures, merge, live view back.
- **Author's mods**: six fixed (notes/mod_fixes.md); new faults found by the tester: Film Sims 3D and Recipe Lab never auto-lock (arrows stay taken), banner leftovers.
- **Usage at 00:05**: 5-hour window 65 % (resets 04:10), week 61 %. Agents were told to wrap up. No new agents unless really needed; keep at least a
  quarter of the week for the user's other work.

## 24 Dec 00:18: pre-capture is wanted
- The user: "pre-capture is very different than holding shutter in continous drie". Right: it keeps the photos from BEFORE the full press and
  throws the others away. Never call it the same as continuous drive again. The firmware agent works out the way (feasibility.md, block PC); then it gets built.
- HDR in the virtual camera with the current build: S by compensation 5 of 5 photos (twice), M by the dial 5 of 5 (twice) and once 4 of 5: the shutter
  reading came more than 3 s late, the mod took that for lost clicks, sent them again and landed in BULB (it put the exposure back by itself).
  Fix: wait until the reading has moved and settled; BULB counts as one click past 30 s.
- tools/lab_pack.sh OUT VERSION builds the combined pack from the newest build of every mod (16 = the loader's limit; the in-camera stacking mod takes the place
  of Mods Tab Look as soon as it exists). First try: dev/experimental/lab_try1, 16 mods, 460,800 B, no overlapping hooks.
- Shot Lab: late screen fixed (5 s, then 0.7 s without a change), ERR on the MODS page after a refused ON (sl_life hands over r4), "HDR STACK 3 X 3". 57 tests pass.
- HDR in the virtual camera: S 5/5, M 5/5, 5 x 3 EV in M stops at 1/8000 on the dark side, HDR stack 3 x 3 = 9/9, EV dial at +0.7: bracket runs around it,
  Auto: "HDR NEEDS THE DIAL ON P/A/S/M" at the half press.
