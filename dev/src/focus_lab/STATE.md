# Focus Lab: state, 24 Dec, about 08:40

## Done
- `focus_lab.c`, `focus_lab_trampoline.S`, `build_focus_lab.py`: builds, 17,432 bytes, 43 relocated words, no hooks;
  FocusLab.mod sha256 4803ebc368b67c36...
- Shared word "who moves the lens" (lab_hub.h): claimed before the first command of every move and every single step, kept
  while AF mode is owed or focus is held, given up by the thread as soon as neither is true, and at OFF. Refused = nothing is
  sent, the box says NOT NOW: SHOT LAB / MULTI SHOT / PRE-CAPTURE IS RUNNING.
- Box places that our other boxes and Sony's movie screen leave free: Low y 341 (305 in photo mode while Pre-Capture is ON,
  whose line is at 340), Bottom y 404 (moved right in movie mode, clear of the recording time), Top y 84. Shot Lab's line is
  at 372.
- `test_focus_lab_unicorn.py`: 22 tests, all pass (real 4.04 libObj and viewUnified2, simulated camera and lens).
- 33 planted faults on this version, 32 noticed. Not noticed: a removed step limit (80), because the 12 s limit always comes
  first.
- Test packs `dev/experimental/t_focus` and `t_focus_shot` (with Shot Lab) hold this build.
- `emu_lens.c`: a stand-in lens for the virtual camera only (never in a pack, never on the real camera). It fills the
  variables a lens's report fills and moves them after each step the core has taken. Build:
  `re_venv/bin/python -m ziglang cc -target arm-linux-musleabi -mcpu=cortex_a5 -static -Os -s -o emu_lens emu_lens.c`.

## AF limiter: left out, because the camera would accept it and do nothing
Static reading of the camera core (av-cam.bin, 4.04), both mechanisms:
1. **AF Range Limit** (0x7678 on/off, 0x652a near/far; settings +0x638, +0x63c, +0x63d).
   - The settings have one reader, 0x6383dcbc, inside 0x6383f7cc. That is called from one place, 0x637c901e, and only when the
     focus system type at 0x6420fcfc is 2 (0x637c8fea). The type comes from 0x63807460: on an E-mount body it is 2 only when
     what is attached sets one of two flags in its own data (+0x9a bits 0 and 1), otherwise 1. I take those for the adapters
     with a focus sensor of their own (LA-EA2, LA-EA4); that name is my reading, the condition is not.
   - Even there the ends do not move when the lens number is 0xffff (0x6383fc36), and 65535 is what Sony's cameras write for
     every E-mount lens in a photo's data.
   - The two ends have one reader, 0x6383fca0, called once (0x63839102): it copies them into the record of results. No code
     compares a focus target with them. Who reads that record later was not followed.
2. **Focus Range Limiter** (0x7716; settings +0x100, "range kind" 6 at +0x9c of the block 0x643079d0): 108 places write that
   block's fields, none reads +0x98 to +0xa8.
Nothing was built and neither command is sent. Whether libObj would store the setting for good was not looked at.

## Trap focus: design note only (static reading, not tried)
The camera shoots by itself when the subject comes into focus. Taking photos by command belongs to Shot Lab.
- Three sources say "in focus": the camera's message 0x850c (NOTIFY_AF_LOCK_STATUS), parameter 0x951f: 0x4b cleared, 0x4c in
  focus, 0x4d not in focus, 0x4e searching, 0x4f continuous; the core's byte uc_AfInFocus at PA 0x0431232d; the UI model's
  information 0xd4, value 0x560.
- Way it would work: focus where the subject will pass, hold there in MF (this mod's Go button does the same), hold the
  shutter half-way, and let Shot Lab send its photo command at the first change from "not in focus" to "in focus".
- Open question that decides everything: does the core judge focus in MF at all? Nothing seen so far says that it does. Try
  first on the real camera: read PA 0x0431232d in MF with a half press while something moves through the focus.

## Facts for the notes
- Sony's focus-infinity flag (0x769e / request 0x99) is copied every frame (0x637f8a42) to 0x640dae68 +8 and never read:
  feasibility.md block 4 should not count on it. Infinity is reached with checked steps.
- PA 0x045ffce1 is the core's step counter (0x135 = -1, 0x136 = +1). After a focus stack that returns to its start it reads
  the same as before, which would explain the open question in NOTES_FULL.md section 5 ("the counter did not change").
- 0x64700300 = mount of the body (1 E, 2 A), from factory setting 0x1250003.

- Sony's asynchronous send (IssueCommandAsync) answers -1 (`ffff` in the log) when the camera is still busy with the mode
  command before; the new one is queued and carried out (cmdw.py: two completions, UI and core follow). So its answer must
  not be read as a refusal. Shot Lab's `focus_lock()` (shot_lab.c, line 579) returns at any answer other than 0 without
  remembering the AF mode. Its commands lie at least 150 ms apart, so it will hardly ever happen there; noting the mode
  before sending costs nothing.
- Sony repaints parts of the screen on its own, without clearing our place, and calls the hub then as well. A box that is put
  together freshly in the callback leaves the old one standing around it when its size changes (seen in movie mode). Now
  the thread prepares the box and asks for a full repaint; the callback only draws what is prepared.
- The pages that the wheel opens (Drive Mode, ISO) set neither a bit in the view word nor byte +0x11, so our boxes stay on
  them. Compared 475 pages of variables (`t/focus2/x.pkl`): differ in libObj only counters, dirty rectangles and the crash
  log's "event being handled" (0x75e89ec: 0xbba Drive Mode, 0xba7 ISO, 0 on the live view); in viewUnified2 the AF frame
  lists. None is a clean sign, so nothing is built on it.
- The camera's CPU has no divide instruction: helper programs must be compiled with `-mcpu=cortex_a5` (a `udiv` stops the
  whole camera with "Illeagle Instruction"). The mods are built that way.

## Virtual camera (place 4, name `focus2`, 24 Dec, 07:47 to 08:38; script `t/focus2/fl.py`, results `*.out`, pictures `*.png`)
Final version unless noted. 0 restarts, 0 watchdog lines, 0 kernel messages from the mod. The one stop was my own helper (see
CPU above).
- Settings page: 8 items, every option chosen and read back (first version of the day; the page is the same).
- Box with numbers at all three places in P, A, S, M and Movie, one above Shot Lab's box; no old box left behind in 15 movie
  pictures while the distance came and went (the version before the last change of a message).
- Gone in MENU, Fn and playback, back afterwards; half press and photo with the mod ON (same).
- No lens: SET LENS SWITCH TO AF, nothing sent. Lens rule taken out: two steps really sent, LENS DID NOT MOVE, AF mode back.
- Stand-in lens: infinity in 8 steps (sizes 7 7 7 4 4 2 1 1), exactly on the mark; half press keeps the hold; second press:
  AF mode back in Sony's UI. Photo and movie mode. Hyperfocal without an aperture: refused, nothing sent.
- Shot Lab ON with Mode "Focus pull": works in P, refused in movie mode without a command, works again back in P.
- OFF through the menu in the middle of a move: AF mode back, thread gone, 10 checked segments of the Sony libraries the same
  as before ON.
- AF mode given back: all eight values (0x138, 0x139, 0x13a, 0x13b, 0x13c, 0x13d, 0x408, 0xb47) come back in Sony's UI as the
  kinds 1 to 8 they stand for, and each kind was noted correctly before the next move.
- ON in one go for 95 s of the camera's time (6 minutes on the clock), movie mode, then photo mode, twice to infinity and
  back, lens reporting all the time: no fault, no restart. Ended there because others waited for the place.

## Open
- Everything a lens decides (list in README.md). No real camera, no real lens so far.
- Hyperfocal with a moving lens ran only in the simulated tests: the virtual camera has no aperture value.
