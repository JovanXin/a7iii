# Loader (Mac side): state on 24 Dec 2026

All work on this task is finished and the full report was delivered before the pause. Nothing is running, no virtual camera is held, no edit is half done. Everything below was tested in simulation or in the virtual camera; nothing has run on the real camera.

## Is a second run after -92 safe?
- **Safe: yes, in the virtual camera (real firmware).** After a forced -92 (a test-only guard that waits for the unlucky moment) no thread was stopped or traced (176 of 176 normal), no process was left over, and Sony's menu opened. One session.
- **Does it work: no.** `/tmp_bt` stays mounted, and the starter in every pack then quits without a word. Seen in the virtual camera: receipt and folder unchanged, and the same with the folder removed. I found no USB command that can unmount it.
- With the disk unmounted by hand the loader started, but the author's guard ended in -92 again (one try).
- So there is no automatic retry. The loader tells the user: battery out, power switch ON 5 s, OFF, wait 10 s, load again; after three times in a row stop and keep the folder. Switching off and on is only standby (NOTES_FULL.md line 39, README "Full Cold Reset") and does not clear the memory.
- From a clean start the author's guard worked 14 of 14 times in my session; another agent saw 3 of 5 fail in the same emulator build. The rate on the real camera is unknown.

## Done
- `~/a7iii-mods/load-mod.sh` and `~/a7iii-mods/tools/loader/` (`a7m3_loader.py`, `sim_camera.py`, `test_loader.py`): load, check, logs. Last run: 54 tests OK; 29 of 29 deliberate faults noticed. No file tracked by git changed, pack folders untouched.
- -92 texts: `MLV2_RESULT=-92 freeze` (nothing changed) and `MLV2_RESULT=-N changed=1` (the change went in, clear the memory now).
- Separate guard, off by default, in no pack: `~/a7iii-lab/dev/src/guard/mlv2_guard_skiplevel.c`, `guard_ilce7m3_skiplevel`, `test_guard_skiplevel.py` (8 tests OK, run with `~/a7iii-lab/re_venv/bin/python`). The author's `mlv2_guard.c` and `guard_ilce7m3` (sha256 e495dc1c...) are unchanged. In the virtual camera: one direct install and two whole loads good.

## Correction to my report
The build that installed in about 0.5 s (4 of 4; the author's guard took about 8 s) was not "only the thread skip". It had both changes, the skip and the repeated look, and lacked only the check of the thread's user time.

## Open
- Separate guard: the MODS menu after loading with it was not seen (my key presses missed it), and it has had no long run. Needed only if somebody wants to use it.
- After a load with the author's guard the level sensor's thread polls constantly instead of sleeping (still so after 60 s). Whether the camera's electronic level is affected is unknown.
- Only a real load can show: whether and how fast the receipt can be read, how USB and macOS behave during the install, the sudo step, a real driver conflict, the traces Bluetooth leaves, how often -92 happens, and whether the level still moves (DISP until it shows, tilt the camera, before and after a load).

## To go on
Nothing has to be resumed. Test commands:
- `cd ~/a7iii-mods && .venv/bin/python -B tools/loader/test_loader.py`
- `~/a7iii-lab/re_venv/bin/python -B ~/a7iii-lab/dev/src/guard/test_guard_skiplevel.py`
- Raw logs of the virtual camera session (scratch, may be cleared): `/private/tmp/claude-501/s/658422414494/scratchpad/loader/guard/exp92.log` and `exp92b.log`
