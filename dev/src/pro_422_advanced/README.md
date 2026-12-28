# Pro 422 Advanced: more colour and bit rate, per video mode

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

Records H.264 4:2:2 10-bit (the sensor side stays 8-bit). Each NTSC XAVC S mode has its own line; `Stock` leaves that mode exactly as Sony made it.

| Mode | Choices (Mb/s), **bold** = at the start |
|---|---|
| 4K 24p, 4K 30p | Stock, 422 100M, 422 150M, **422 200M** |
| HD 24p, HD 30p | Stock, 422 100M, **422 194M** |
| HD 60p | Stock, 422 100M, 422 194M, **194M+v7h** (v7h = finer readout) |
| HD 120p | Stock, 422 100M, **422 200M** |

## How to use it

1. Stop recording. MENU, tab **MODS**: **6K 24p/30p** must be OFF. Open Gate 3:2 may be ON.
2. Open **Pro 422 Advanced**, choose the lines you want, then **Mod Status: ON**. The page must say ON, not ERR.
3. If HD 60p is on `194M+v7h`: power switch OFF, wait 5 seconds, ON. The same after you change that line or switch the mod OFF.
4. Record. The camera cannot play these clips; use VLC or DaVinci Resolve.

## If the page says ERR

- **ERR right after you switched it ON:** it refused and changed nothing. Press once to clear the ERR, fix the cause, press again.
  The usual causes: 6K 24p/30p is on, or a clip is being recorded.
- **ERR right after you switched it OFF:** it is still in the camera. The line in the list says what to do: `Pro 422: turn 6K off first`, or
  `Pro 422: pull the battery`. The next press tries again.
- While a mod reads ERR its page does not open: Enter on its line in the list is the next press.

The reason is in `/tmp_bt/mods/pro_422_advanced.log`: `p4a_6k_on`, `p4a_unexpected` with the place in memory, `shown_err`, `off_shown_err`.

## What was tested

The recording is the author's work and was checked on his camera, except the `422 100M` lines. New since then, and **never tried on a real camera**: ERR on the
page instead of a wrong ON or OFF. 21 simulated tests; 187 of 198 table entries were compared with the firmware file, 11 exist only in a running camera. What was
seen in the virtual camera is in `notes/mod_fixes.md`.

Build: `build_pro_422_advanced.py`, tests: `test_pro_422_advanced_unicorn.py`.
