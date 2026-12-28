# 6K 24p/30p: sharper Full HD

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

Records Full HD from about 6K of sensor lines instead of the usual reduced readout, as H.264 4:2:2 10-bit (the sensor side stays 8-bit).

| Record Setting (XAVC S HD, NTSC) | With the mod ON |
|---|---|
| 24p 50M | full width, about 100 to 112 Mb/s |
| 30p 50M | 1.2x crop, about 100 to 112 Mb/s |
| 60p 50M | the camera's usual readout, up to 194 Mb/s |

## How to use it

1. Stop recording. MENU: File Format **XAVC S HD**, Record Setting **24p 50M** or **30p 50M**.
2. MENU, tab **MODS**: switch **Pro 422 Advanced** and **Open Gate 3:2** OFF.
3. Switch **6K 24p/30p** ON. The page must say ON, not ERR.
4. Power switch **OFF**, wait 5 seconds, **ON**. Leave the battery in.
5. Record.
6. When you are done: mod OFF, then the power switch OFF, 5 seconds, ON once more.

**Never record in XAVC S 4K while it is ON.**

## If the page says ERR

- **ERR right after you switched it ON:** it refused and changed nothing. Press once to clear the ERR, fix the cause, press again.
  The cause is nearly always Open Gate 3:2 or Pro 422 Advanced: switch that one OFF first.
- **ERR right after you switched it OFF:** it is still in the camera. The line in the list says what to do: `6K: turn Pro 422 off first`, or
  `6K: pull the battery`. The next press tries again.

The reason is in `/tmp_bt/mods/sixk_2430.log`: `sixk_og_on` (Open Gate), `sixk_p422_on` or `sixk_p422_hd` (Pro 422), `off_shown_err`.

## What was tested

The recording itself is the author's work and was checked on his camera. New since then, and **never tried on a real camera**: it refuses while Open Gate
or any mode of Pro 422 Advanced is on, and the ERR texts above. 22 simulated tests with the mod's own machine code and the real loader; what was seen
in the virtual camera is in `notes/mod_fixes.md`.

Build: `build_sixk_2430.py` (`--no-install` keeps it out of `components/`), tests: `test_sixk_2430_unicorn.py` (set `MOD_PATH` to `build/Sixk2430.mod`).
