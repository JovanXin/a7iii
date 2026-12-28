# Frame Lab: state at the pause (24 Dec, about 00:30). Delete this file when the mod is finished.

## Done
- `frame_geom.h`, `frame_lab.c`, `frame_lab_trampoline.S`, `build_frame_lab.py`: complete, no hooks, 35 relocated words (pinned),
  `build/FrameLab.mod` 10,792 bytes (sha256 ca15d3ad9d89f59a...). One thread watches the zoom ring (5 looks a second).
- `test_frame_geom.py` (Mac): passes. 50,400 lens cases, 25,920 shape and grid cases, never more than 120 bars, 43 as set at first.
- `test_frame_lab_unicorn.py` (packed mod on the real 4.04 libraries): all 11 checks pass. 9 broken builds were all caught, but
  that run was before Recipe Lab's hook was accepted and before the guard on the thread's sleep: run `mutants.py` again.
- APS-C factor 3936 / 6000 confirmed in the firmware (size table, viewUnified2 +0x7712e4).
- `README.md`: draft. Button steps and the zoom delay are NOT checked on the camera yet; "what is proven how" is missing.
- Packs: `dev/experimental/t_frame` (the mod), `dev/experimental/t_frame_time` (test build: logs callback times of Frame Lab and
  Cinema HUD, display pattern, status word).

## Seen in the virtual camera (only this)
- The pack loads, "Frame Lab OFF >" is on page 2 of 3 of MODS, the centre button opens its page and switches it ON.
- Log: `fl_watch 0000004b`, `fl_on 11100002`: all 29 functions matched, the thread runs, the first settings arrive correctly.
- NOT looked at yet: any drawn line. Pictures a1 to a3 were taken but not viewed. Cinema HUD and False Color are ON in this pack.

## Next, in this order
1. `zsh tools/cam.sh take frame dev/experimental/t_frame`. Keys: `m` leaves the menu; `m`, `right`, `down`, `ret` = Frame Lab's page.
2. Live view with it ON: are the lines there, under Sony's symbols, not getting stronger with each repaint (part repaints)?
   Compare with Sony's own Grid Line (thirds) to prove the picture rectangle.
3. A picture of every option, looked at: some through the menu, the rest with `flt.py frame cfg A B C D E F G H`
   (needs /proc/PID/mem to be writable; else through the menu).
4. Lens: `flt.py frame lens 5561 500` lets Sony's own function (libObj +0x4cbf00) announce 50 mm; then the zoom watch without a key.
   Not tried yet. The port is 5560 + place.
5. Menu, playback, photo with review, half press, Fn, eye sensor (`e`), 16:9 and APS-C settings, every DISP screen
   ("For viewfinder" and "Monitor Off" may need hiding: model "@M006", info 0x0f, parameter 0x12006015, values unknown).
6. Movie mode (key 5, never 4), with Cinema HUD ON; hidden while recording. 5 minutes without a restart. OFF = picture as before.
7. `cam.sh reload frame dev/experimental/t_frame_time`: callback time against Cinema HUD's.
8. Finish the README, delete this file, final report through SubagentHandback.

## For the report
- `lab_hub.h` reads correctly. One weakness: LCD Check (in no pack) writes slot 7 without looking, which would cut off all lab mods.
- Left out: turning with the camera (the UI only listens to the sensor in some settings), thirds and video shapes (Sony / Cinema HUD).

## My test tools (scratch, gone after a reboot)
`/private/tmp/claude-501/s/658422414494/scratchpad/frame/`: `env.sh` (build variables), `f.sh`, `flt.py`, `mk_timing.py`, `mutants.py`, `cam/` (pictures).
