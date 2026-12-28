# Test report: breaking the pack in the virtual camera

Real Sony 4.04 firmware in the virtual camera (camera `mods13`), pack `dev/experimental/t_13mods`: the author's own mod files of 22 Dec plus Shot Lab
of 23 Dec 23:14. None of the new fixes of `mod_fixes.md` are in it. Nothing here ran on the real camera.
Driver: `tools/soak.py` (keys, screen, memory, logs), `tools/soak_alone.py` (one mod at a time); keys of every run in `t/soak/*.keys`, pictures beside them.

## Confirmed faults

| # | Seen | What the user notices | Mods | Fix |
|---|---|---|---|---|
| 1 | 24 Dec 00:07 | Page says ON, nothing happens | Pro 422, 6K, Open Gate (every refusal) | show ERR (`mod_show_err`) |
| 2 | 24 Dec 00:00 | Arrows and Enter stay taken from the camera, no automatic lock | Film Sims 3D, Recipe Lab | count the idle time without the keeper thread |
| 3 | 24 Dec 00:04 | Part of the banner stays on the picture after the lock | Film Sims 3D, Recipe Lab | ask Sony for a full repaint, as in the new Cinema HUD |
| 4 | 24 Dec 00:16 | Open Gate says OFF but is still in the camera, also with the dial on P | Open Gate | see below |
| 5 | 24 Dec 07:53 | Says ON, never shows its strip | Expo Lab | done 08:03: Sony's list of screens has 39 places, the mod gave up above 32 (`MAX_LAYERS`, expo_lab.c:55); now 64, and ERR if it is ever longer |
| 6 | 24 Dec 07:52 | Says ON, never shows a line | Frame Lab | done 08:03: the canvas is a `GraphicsContext3DMusashi` (class table ref 0x07513398), the mod expected its parent class 0x07513650 and returned silently in `paint()`; now the right one, and ERR if it is ever another |
| 7 | 24 Dec 08:24, repeated 08:37 | After loading the pack no key reacts any more, the menu stays shut | Loader (`mlv2_guard.c`, `freeze_once()` and `resume()`), no mod | done 24 Dec 09:24: `mlv2_guard_screen.c` leaves Sony's graphics thread and the level thread out of the pause; see "Loader can hang" below |

(Details follow below; this file grows while the tests run.)

## State at the pause (24 Dec 00:33)
- `tools/monkey.py` starts, prepares its snapshot, compares 4548 of 5120 pages of the camera core and switches mods ON. See the last lines of
  `t/soak/monkey/test1.log` for how far the two-minute test came. Its repeat step after a fault has not been seen working yet.
- Power switch: the virtual camera stays black after OFF and ON (16-mod pack; not yet repeated without a pack), so the random keys leave it out.
- Open Gate and 6K both ON with the author's builds: both restored cleanly when OFF in the order Open Gate, 6K; the other order is open.
- 6K ON stayed in place through dial positions Movie, M, A, MR1, Movie, P without a fault.
- Fault 4 in detail: Open Gate ON in P, dial Movie, M, Movie, A, MR1, P, then OFF: page OFF, log `gate stills_views=0 ... st=refused_not_stills`, 0x03e0d798 still
  `600cd20f` (stock `600c620d`). After only Movie and back to P the OFF works. The author saw the same refusal on his camera (test 1b, 20 Dec).
- Open: every mod alone, each dial position, pairs, quick ON/OFF, 16-mod clash test, saving a photo to a card, SilentShutterUnlock and others.
- Camera of the author's pack with snapshots `alloff` and `off4k`: `t/soak/mods13_author.qcow2`.

## Card experiment (24 Dec 04:15 to 04:37): the virtual camera saves photos
- **Why it failed before:** the virtual card sits on controller mmc0, and that is SLOT 2 on this body (repo record 0866, real camera). The camera was set to
  record to slot 1: orange `1 ----`, full press says "No memory card inserted. Slot 1".
- **How:** `card_in()` of `tools/soak.py`, wait until "Preparing Image Database File" is gone (about 5 s of camera time), MENU > Setup6 > Rec. Media Settings >
  Prioritize Rec. Media > Slot 2, dial on M (key 8, 1/250), full press `s+spc`. The counter shows 440 (JPEG) or 120 (RAW+JPEG).
- **Results, all with the 16-mod pack loaded and every mod OFF, one run each** (pictures and files: `t/soak/card/`):

| Test | Result | Camera time |
|---|---|---|
| JPEG, single | `DCIM/100MSDCF/DSC00001.JPG`, 6000 x 4000, 819200 B, ILCE-7M3, 1/250 s, ISO 12800 | written after about 20 s |
| RAW+JPEG, single | `DSC00001.JPG` and `DSC00001.ARW` (24546048 B) | about 25 s |
| Continuous Hi, shutter held 1 s | 2 photos, buffer counter 2, EXIF times 1 s apart | about 40 s |
| `WriteStillComp` (libObj +0x8cb0f8) | called when the photo is on the card, from libObj +0x8a154c; the debugger shows it twice at the same moment, not cleared up | |
| Movie 4K 24p 60M | REC and STBY appear, the timer stays at 0:00, no clip file | 14 s of REC |

- **What it cannot show:** the JPEG's pixels are the emulator's own colour bars and the RAW data is nearly constant, so a file does not tell which frame it came
  from. Speed is not real (a real A7 III takes up to 8 to 10 a second).
- Not tried: playback of the photos, a photo with mods ON, P or A, a cold start with the card in.

## 24 Dec, morning: clash test with 16 mods

### Facts read in the running firmware (camera mods13, photo M, half press, Movie, REC, menu, playback, Fn, ISO list, MR1, A, Auto)
- Sony's list of screens (libObj ref 0x075e89f4: count, +0x20 the list, 16 bytes each) has 39 places. Always there: 0 to 5 (ids 52, 151, 154, 152, 153, 155).
  In front: photo 190 at place 6 (`view/STLREC`), Movie also while recording 118 at place 8 (`view/MOVIE_REC_PATCH`), Fn 68 and ISO list 103 at 10, playback 180 at 13,
  menu 175 at 19, MR recall 174 at 22. `view/MOV_REC_PATCH` does not exist (id -1).
- Canvas of the drawing hub: one object, class `GraphicsContext3DMusashi`, the same in photo, Movie, menu and playback; it inherits all eight functions Frame Lab uses.
- One stray pixel at (435, 137) with Frame Lab's lens lines is not in the mod's list: it lies on the link between two rectangles of Sony's own batch routine
  (zero-area triangle), which the emulated graphics chip does not drop completely. Not a mod fault.

### Proven with pack lab_try1 (builds of 00:22)
- MODS tab: 16 names on 3 pages, all readable, all OFF and with 12 ON.
- Control without mods: menu opens in 0.17 to 0.22 s of camera time, photo on the card, playback shows it, picture and thread count (177) the same at the end.
- Together, in pack order (Cinema HUD, Expo Lab, False Color, Film Sims 3D, Fn Tiles, Focus Lab, Frame Lab, Full Touch Menu, Mods Tab Look, Open Gate, Pro 422, Shot Lab): no fault. Menu
  0.15 to 0.19 s, photo saved and played back, P A S M Movie MR1, menu, playback and Fn free of overlays; after OFF code, picture and thread count as before.
- By design, not a leftover: Film Sims 3D keeps its colour hook in the video processor in bypass after OFF (0x04725618), only the battery removes it.

## Loader can hang Sony's display: cause and cure (24 Dec 08:24 to 10:02)
**Seen:** the load says INSTALLED and RESUME result=0, then no key reacts any more, the menu stays shut; no mod ON. Two loads of about five on the morning of 24 Dec. Kept as `t/soak/hang1.qcow2`.
Waiting does not help: dead for 316 s of camera time (`t/soak/recover.out`). Battery out, load again.

**Cause (my first explanation, a chip reset, was wrong):** read in Sony's `grm_gles.ko` and `libObj.so`.
- One thread of im.elf (331, `THREAD_INFRA0`) feeds the graphics chip: loop at libObj ref 0x069fa9b0. Without work it waits in the driver: ioctl 0xc004820d through 0x069fa7c0, loop 069fa7d8 to
  069fa7ee, "ask again until there is work". Others wake it with ioctl 0xc004820e (0x069fa820).
- Driver `sugilite_ioctl` +0x648: if no work is marked, it wipes the mark "done" and waits (10,000,000 ticks). A signal ends the wait with the answer "no work" (0). The library asks again at once, and
  this second question wipes the mark. Work handed over between the two is forgotten; the interface thread (376 `Appframework`, libObj ref 0x06a56820) then waits for ever for room in the list.
  Two or more pieces of work in between are not lost (the second one sets a mark that survives); exactly one is.
- `PTRACE_ATTACH` in the loader's `freeze_once()` sends such a signal to every thread, and `resume()` lets go in the reverse order: 376 first, 331 some 45 threads later.

**Proof without any code of the pack** (`t/soak/holdtest.py`, `hold.out`: one single thread is held for 1.5 s as a debugger does it, snapshot from before loading):
thread 331 held: 4 of 4 hang (also without a key: Sony's NO CARD sign blinks); thread 376 held: 0 of 2; another thread (320): 0 of 1.

**Second damage by the author's loader:** thread 398 `psm_dig_level_m` never recovers from the signal: before the load it waits in `osal_rcv_msg_tmo`, after it for good in `msleep` (every load, every pause
test). What the user would notice is not known (by its name the electronic level; the virtual camera has no level sensor). To look at on the real camera: does the level move after a load?

**New guard: `dev/src/guard/mlv2_guard_screen.c` -> `guard_ilce7m3_screen`** (75,164 B, sha256 acad919da7c1...; the author's `mlv2_guard.c` and `guard_ilce7m3` are unchanged). It leaves out both threads:
331 because of the hang, 398 because it never stops (that alone makes the author's pause 4.1 s long instead of 0.3 to 0.7 s) and never recovers.
How it works: find the only `THREAD_INFRA0` that sits in the driver (`wchan` = `sugilite_ioctl`), pause all others, wait until that thread has slept for 50 ms, compare its program counter (and the
level thread's) with the patched places, write, say how often both ran meanwhile, let go. Not sure which thread it is: as with the author's guard. Never at rest: MLV2_RESULT=-96, nothing changed.
Everything from `readmem()` on, all memory writes included, is the author's text word for word. `test_guard_screen.py`: 13 tests on a simulated Linux with Sony's driver fault in it, both binaries rebuilt
byte for byte.

| Virtual camera | author's guard: hang / runs | new guard: hang / runs |
|---|---|---|
| Pause and release only, MENU pressed all the time (hold 60 ms; series of 7 or 20 pauses) | 4 / 9 series (109 pauses) | 0 / 4 series (80 pauses); its forerunner `gpu` 0 / 5 (40) |
| Real install (guard, request and core of lab_try2), MENU pressed | 0 / 9 | 0 / 7 |
| The same, no key, NO CARD blinks | 0 / 3 | 0 / 2 |
| Complete load (libJit.so, archive, checksum, starter script, install, check), MENU pressed | 0 / 5 | 0 / 5 |
| Level thread afterwards | asleep for good, every time | healthy, every time |
| Pause of the camera's program | 4.1 s | 0.3 to 0.7 s |

So a single load with the author's guard hangs rarely (0 of 17 here; 2 of about 5 on the morning of 24 Dec, in the older emulator build that `cam.sh reload` uses for loading).

The four proofs main asked for:
1. The table. 2. After every install the loader's own `check` says `STATE hooks=v2 v1_build=-1 shim=shim`, and the core then runs with all 16 mods.
3. The graphics thread cannot run into the patched bytes: it sleeps while they are written and ran 0 times in every run; its main loop reaches 231 functions by direct calls, all in libObj.so (`t/soak/reach.py`);
   its calls through pointers, followed live for 40 s of menu drawing (`t/soak/reach_live.out`, 34 of 82 places used, 500+ calls), go to libObj.so, libc and im.elf's jump table to libc, never to
   viewUnified2.so or libtestcmd.so where the loader writes.
4. It is never attached, so there is nothing to let go. A time-out in the middle, a thread that ends, two candidates, a thread that never rests: simulated, clean each time.

## Expo Lab and Frame Lab after the repair (24 Dec 08:43, corrected 09:42)
- Expo Lab 13,284 B (04cd9136031d), Frame Lab 11,264 B with dark edges (f2b66f74597e): simulated tests pass. Broken versions on purpose: Expo Lab 3 of 3 caught, Frame Lab 14 of 14 (09:29: the test for the
  light edge of black lines was missing; added, the mod was right).
- Frame Lab leaves the dark edges out when the list of 120 pieces is full: only with all five lens lines and the spiral at once.
- Expo Lab in the camera (pack t_test1), looked at and right: strip, top, top large, menu, playback, Fn, Movie with angle. After OFF: Sony's blinking NO CARD differs, also the exposure value and AUTO (to be
  compared with a run without mods). 1.2 ms per repaint at most. Not confirmed: half press, Movie large, histogram with data (the emulator has none), REC.

## Clash test with lab_try2 of 24 Dec 10:13 (MLV2.TAR 21007aff, copy `dev/experimental/t_test5`; from 10:17 on)

Loaded with the new guard (INSTALLED, 16 mods). Scripts `t/soak/clash.py`, `three.py`, `tour.py`, `quick50.py`; pictures and raw results beside them. "Stock" = code of Sony's libraries,
their settings that point into a mod, the signature bytes in the camera core and the thread count are as before the first ON.

| Test | Result |
|---|---|
| Without mods, same steps (control) | menu opens in 0.18 to 0.23 s, photo on the card, playback shows it |
| X1: Cinema HUD, Expo Lab, False Color, Film Sims 3D, Fn Tiles, Focus Lab, Frame Lab, Full Touch Menu, Multi Shot, Open Gate, Pre-Capture, Pro 422, Shot Lab ON together, OFF in the same order | no fault: M, half press, photo on the card, playback, menu, Fn, P A S M Movie MR1; menu 0.15 to 0.18 s; after OFF the picture has 0 different pixels, stock |
| Shot Lab + Multi Shot + Pre-Capture, Single Shooting | Shot Lab wins, series 3 of 3; without it Multi Shot says why (DRO on) and Pre-Capture asks for Cont. Shooting; 5 photos on the card, as counted |
| The same, Cont. Shooting and Silent Shooting | "SWITCH SHOT LAB OFF FIRST", then "SWITCH MULTI SHOT OFF FIRST", then Pre-Capture alone: 6/10, let go = NOTHING SAVED, full press = 6 from before + 7 after |
| Frame Lab: lens lines, 6 x 4, 4:5 + spiral, black diagonals, everything, Movie | right, every line has its dark edge (none on some lines with everything ON, as its README says); OFF 0 pixels different |
| Expo Lab: strip, half press, big histogram frame, Movie with 719°, top | right; OFF 0 pixels different |

**Clash 1 (cosmetic, reported 11:05):** Focus Lab (Position Low) + Pre-Capture + Multi Shot ON in a photo mode: Pre-Capture pushes Focus Lab's box to y 305 to 335, where Multi Shot's box (300 to 326)
covers it for 6 s after every touch of the shutter. Fix: in `focus_lab.c` `place()` y = 265 when both slots are used.

**Not a mod fault:** pages of the camera core that stay changed after such a run (0x030e6000, 0x03304004, 0x0333d000, 0x03597018, 0x035bc063 and following, 0x048d4000 and following) are Sony's own trace and log
rings and pages of program code that the camera core loads when needed (contents looked at in the control run).
