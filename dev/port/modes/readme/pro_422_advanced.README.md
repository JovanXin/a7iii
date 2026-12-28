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

1. Stop recording. MENU, tab **MODS**: **6K 24p/30p** must be OFF (power switch OFF, 5 seconds, ON after you switch it off).
2. Mode dial on Movie. MENU: **NTSC** (PAL is not covered), and pick Sony's Record Setting that belongs to your line:

   | Line | File Format, Record Setting |
   |---|---|
   | 4K 24p, 4K 30p | XAVC S 4K, 24p **100M** or 30p **100M** (not 60M) |
   | HD 24p, HD 30p | XAVC S HD, 24p 50M or 30p 50M |
   | HD 60p | XAVC S HD, 60p 50M |
   | HD 120p | XAVC S HD, 120p 100M |

3. For `194M+v7h` also set MENU, **APS-C/Super 35mm: On** (not Auto). With Off you get the normal full-frame picture without the finer readout.
4. Open **MENU, MODS, Pro 422 Advanced**, choose the lines, then **Mod Status: ON**. The page must say ON, not ERR.
   HD 60p starts on `194M+v7h`: if you only shoot 4K, set **HD 60p: Stock** first and you can skip step 5.
5. If HD 60p is on `194M+v7h`: close the menu, unplug USB, power switch **OFF**, wait 5 seconds, **ON** (battery stays in). The same after you
   change that line to or from `+v7h` or switch the mod OFF. With Open Gate ON: afterwards press Playback once, then half-press the shutter.
6. Record 5 to 10 seconds and look at the file on the computer before a real shoot. A V60 or V90 card in slot 1 is recommended for 150 to 200 Mb/s.
   The camera cannot play these clips; use VLC with hardware decoding off, or DaVinci Resolve. In Premiere switch hardware decoding off.

**With Open Gate 3:2:** use **XAVC S 4K 24p 100M only**, and follow Open Gate's own steps (switch it on from Playback). Never change to 30p or HD
while Open Gate is ON.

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
