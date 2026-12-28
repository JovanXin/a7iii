# Face Track 120p: faces in the 120p and 100p modes

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

Sony switches face detection off in HD 120p and 100p. This switches it back on.

## How to use it

1. Stop recording. MENU: XAVC S HD, Record Setting **120p** (PAL: **100p**). Tab **MODS**: **Open Gate 3:2** must be OFF.
2. Switch **Face Track 120p** ON. The page must say ON, not ERR.
3. MENU, Camera Settings1, **Face/Eye AF Set.**: **Face/Eye Prty in AF: On** and **Face Dtct Frame Dsp: On**.
4. If no frame shows up around a face in 120p: change the Record Setting to something else and back once.

## If the page says ERR

- **ERR right after you switched it ON:** it refused and changed nothing. Press once to clear the ERR, fix the cause, press again.
  The usual cause is Open Gate 3:2: switch it OFF first.
- **ERR right after you switched it OFF:** a part is still in the camera. The line in the list says `Face Track: pull the battery`. Do that before you record.

The reason is in `/tmp_bt/mods/face_120p.log`: `f120_og_on` (Open Gate), `f120_rtos_fp` with the number of the place, `shown_err`, `off_shown_err`.

## What was tested

Face detection in 120p is the author's work and was checked on his camera. New since then, and **never tried on a real camera**: it looks at all its places before
it changes the first one, it refuses while Open Gate is on (Open Gate already refused the other way round), and the ERR texts. 8 simulated tests; what was seen
in the virtual camera is in `notes/mod_fixes.md`.

Build: `build_face_120p.py`, tests: `test_face_120p_unicorn.py`.
