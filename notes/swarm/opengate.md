# opengate job: finished 24 Dec 23:55 (newest on top)

| Build | Same bytes as theirs | Our patch | Reason | Risk on the real camera |
|---|---|---|---|---|
| **a10** `dev/port/opengate/camera_tested_a10/OpenGate7M3.mod` (3ad4f7f1…) = **load this one first** | **yes** | none | the only build that ever ran on a camera | low, if ON and OFF are only pressed in Playback (rules below) |
| **a10L** `dev/port/opengate/src/opengate_7m3` (d7a12ee0…) = second session, and for real filming | no, 68 source lines on a10 | a refused OFF / ON reads ERR and the next press is an OFF again; ON works with Rear LCD 60fps already on | three proven faults, below | low: same camera places, same order as a10; but these bytes ran only in the simulator |
| a12 `dev/src/opengate_7m3` (inside `experimental/lab4`) = **do not use** | no, 175 source lines | also takes itself out in Playback, other libmpr lookup | the first is only nice, the second was a wrong diagnosis | medium |

**Why a10 first:** if something odd happens in the first session, it is not our change. **Why not a10 for good:** see fault 1, it can lock itself in.

## Proven faults of a10
1. **OFF pressed with MENU opened from movie mode (or while recording): nothing is taken out, the page says OFF.** Camera-tested by them, twice (test 1b, log 20 Dec 15:34). New, found by us in
   the simulator with their real a10 and both real loaders: **if the camera is also switched OFF/ON (before or after that press, no Playback in between), Open Gate can no longer be switched off.** ON is
   refused (`st=refused_mixed`, page says ON), OFF does nothing (page says OFF), 202 of 209 values stay in and clips have the black band. Only a battery pull ends it. Cause: the loader clears the mod's
   memory at every ON (checked in both core.bin), so a10 no longer knows what it holds, and it does not adopt a half reset mode.
2. **A refused ON (wrong Record Setting, movie mode, 6K or Face Track on) reads ON.** Simulated by us and seen in the virtual camera.
3. **Rear LCD 60fps already ON: Open Gate cannot be switched on** (`fmt=ff fps=ff st=refused_setting_unreadable`, page says ON). Virtual camera and simulator. Only our pack has both mods.

## Rules for the guide while the pack holds a10
1. Open Gate ON and OFF only from Playback: press Playback, MENU, MODS. Rear LCD 60fps OFF before Open Gate ON (it may go on afterwards).
2. Trust the picture, not the line: with LV Desqueeze Top the movie picture touches the upper edge of the screen while Open Gate is in; black bars above and below = it is out.
3. Line says OFF, picture still at the top: Playback, MODS, Open Gate ON, then OFF. Still at the top: pull the battery for 10 seconds.
4. After every power switch OFF/ON: press Playback once before recording.
5. Look at it in the first session: OFF with LV Desqueeze Top. Their HANDOFF.md:161 says this was never seen on their camera (simulated by them and by us: all bytes go back).

## Compared with theirs
- **Missing in ours: nothing.** Top / Centred / Off, picks without OFF/ON, repair at Playback entry, power OFF/ON, 3/2 tag, Pro 422 together: same code. The "700 lines" are base (bde4c3d) against their a10; ours (a12) is
  a10 plus 175 changed lines.
- Their a10 sources with OUR build script give their shipped binary byte for byte, so the comparisons below are against what ran on their camera.
- **Places and order, measured, the same in a10 and a10L.** The loader puts in two hooks (libObj 0x06562DA4 layout, libmpr 0x07E06914 file tag). ON checks everything read-only, then stores 212 values: 198 of the mode table, the 7
  sensor list words (0x046F04E0 to 1410), 4 more of the table, the window branch (0x63D7B22E), the two halves of the top site (0x63A6E92A). OFF: the 209 table values backwards, top site, branch; then the loader takes the hooks out.
- **Against the camera's own tasks:** ON and OFF run while no 4K movie view is running; av-cam reads the table when it enters 4K. The camera core puts the 7 sensor words back at power-on; the first drawing after Playback opens
  writes exactly those 7 again (drawing thread, hub slot 6). A pick writes 1 to 3 stores, layout sites only.
- One restart with Open Gate ever (a17, Guides tile, cause never found). a18 took the /dev/mem reads out of the Fn tile handlers, not seen again. Our Cinema HUD and Fn Tiles keep that rule (read places the same as theirs).

## Other mods of ours
- **None needs anything from our version.** Cinema HUD and Frame Lab read table, branch and top site from outside; the bytes are the same with a10. Expo Lab, False Color, live_view, Film Sims 3D, Recipe Lab, Fn Tiles read nothing of it.
- No hook of our 23 built mods overlaps Open Gate's two. Pro 422 Advanced's 36 bytes are compared, never written.

- **For the 6K and Face Track jobs:** a10 refuses to go on over 6K or Face Track, but their own 6K and Face Track do not look for Open Gate (their README: "don't turn 6K on while Open Gate is on"). If those two go
  back to their bytes as well, nothing stops that pair. See mod_fixes.md, fault 1 (virtual camera); our versions of both refuse.

## Our changes judged
| Change | Verdict |
|---|---|
| refused OFF reads ERR, next press is OFF again | needed (fault 1); in a10L, line reads `Open Gate: OFF in Playback` |
| refused ON reads ERR | needed (fault 2); in a10L |
| settings read works with Rear LCD 60fps on (`cinema_common/cinema_settings.h`) | needed in our pack (fault 3); in a10L |
| takes itself out at the next Playback entry | nice; 209 stores from the drawing thread have never run on a camera; out |
| libmpr lookup over split maps | **wrong diagnosis** (RESUME.md line 354): `mpr=00000000 id=bad` is what a10 logs at every normal ON, R726 does not use libmpr. In X3 Long Clips went on after Open Gate, Rear LCD 60fps before it; out |
| log line keeps its newline | cosmetic; out |

## Tests of a10L (all simulated by us)
- Their own test file, unchanged (`test_theirs_a10.py`): 70 of 70. Ours, cut down to the patch: 82 of 82 with our loader (three parts in parallel); the 11 that use the loader also with theirs.
- `same_as_camera_tested.py` = a10L next to their real a10, both with the real loader, the same random person: every store (place, size, value, order), page map, log line, hook and MODS line compared.
  90 people, 45 per loader: 0 differences outside the two meant ones. After a refused OFF, a10L's next OFF writes the same 212 stores as a10's own; in the 17 cases with a power switch a10 stayed stuck, a10L came out.
- `mod_common/clash_test.py` (Open Gate, 6K, Pro 422, Face Track in one memory): 24 people, 12 per loader, 0 wrong lines, never two conflicting mods in.
- Whole run in one go behind heavy.sh, `build_and_test.sh` (result in `last_test_run.txt`): ALL GOOD, both loaders; 60 people per loader next to a10, 30 per loader in the four-mod test.
- `checks/`: order of the stores, a10 after a refused OFF, other mods switched on first, the loader clearing the mod's memory.
- Against our old suite of 91: the 16 tests of a12's own removal in Playback are replaced by 8 for the smaller patch, the newline test and `random_test.py` (a12 only) are gone. The `checks/` scripts need the environment of `build_and_test.sh`.

Everything again in one command: `zsh dev/port/opengate/build_and_test.sh` (heavy.sh for the whole). Not done: a10L in the virtual camera; the helper that writes ERR ran there inside a12 on 24 Dec.
Licence: `src/opengate_7m3`, `camera_tested_a10` (and `dev/src/opengate_7m3`, `cinema_common/cinema_settings.h`) hold code from their GPL-3.0 repository. Ours: `mod_common/mod_shown.h`, `mod_off_kept.h`, `same_as_camera_tested.py`.
To join a10L later: replace `dev/src/opengate_7m3` by `dev/port/opengate/src/opengate_7m3`; `mod_common/run_all.sh` and `alltests.sh` call `random_test.py`, which belongs to a12: put `same_as_camera_tested.py` in its place.
