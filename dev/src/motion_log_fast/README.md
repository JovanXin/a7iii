# Motion Log with the chip's fast gyroscope (27 Dec 2026)

Motion Log (copy of `../motion_log` of 26 Dec 23:13) plus the setting **Gyro speed**: `60/s` (default, writes nothing), `2000/s`, `667/s + tilt`.
**Not run on a real camera, and not in the virtual one (the owner chose to go straight to the camera, 27 Dec).** Pack: `~/a7iii-mods/experimental/gyro_test3`.

**27 Dec, two tries on the camera (gyro_test, gyro_test2): the chip never got the settings.** Sony's sender 0x6386d6fc goes through the pages once
and then stays parked at 22 (place: PA 0x0475128e offset, 0x04751290 page). Since gyro_test3 the mod starts it at page 4 and ends its list
(PA 0x046fba0c, entry 6) before page 6 meanwhile: page 21 has a difference that Sony never sent. Everything is put back at the end; what the
chip could not be told is owed and tried again. The tests run Sony's real sender and the chip's real receiver (`t/gyro_fast/sender.py`).

| Setting | Up/down, left/right | Tilt | Space |
|---|---|---|---|
| 60/s | 60 | 60 | as before |
| 2000/s | 2000 (every step of the chip, full-range gyroscope) | 60 | about 8 minutes of film fit into the memory |
| 667/s + tilt | 667 | 667 | about 7 minutes |

## How
See `motion_fast.h`. While a movie is recorded, six bytes of the camera's copy of the stabiliser chip's settings are changed (page 4 +0xf9..0xfb,
page 5 +0x82..0x84); Sony's own program (0x6386d6fc) sends them to the chip. Record kind 0x3e of the chip takes any numbers its monitor points
to; list 10, place 0x17 is 0x112a8/0x112aa, the full-range gyroscope. This replaces section 6 of `notes/drafts/gyro_rate.md` ("at most 1000/s,
only the fine sensor up to 22 degrees per second"). The chip can only take
every 1st, 2nd, 3rd, 4th ... reading, so 750/s does not exist. 1000/s on all three axes (six numbers, every 2nd step) was tried with the chip's
own code (`t/gyro_fast/run1000.py`): the ring has 64 places, records that run over its end land in 8 spare places behind it (0x111dc..0x111eb,
used by nothing else) but are not sent, so every 11th tilt is lost, and at the 24p clock (47.95) whole pieces are. Eight numbers every
3rd step: nothing lost at 59.94, 50 and 47.95. At 47.95 some packets lose their gravity values; the converter leaves those out.

## Risk
The same pages hold the gains of the sensor's motors. The mod writes only when these bytes and their neighbours are exactly Sony's, in the copy
and in what was sent; it puts them back at the end of every recording and at OFF. Side effects while filming: the tilt in Sony's
own list (tracking autofocus) is wrong, and the chip works a little more in every step, for longer than Sony ever lets it.

## Checked
- `test_motion_log_unicorn.py`: the 77 old checks, with this build.
- `test_fast.py 2000 | swapped | 667 | 667pal | 667film | 667lag | lag | safety` (one case each, seconds): the finished .mod together with the chip's own program
  (`t/gyro_fast/h8sim.py` runs the original H8S code). A 120 Hz vibration: error 3.1 -> 0.05 degrees per second (2000/s), 0.28 (667/s).
- `t/gyro_fast/snap.py`: the bytes are Sony's in a saved state of the running virtual camera (photo mode).
- Real clips C0001, C0002: `motion_gyroflow_fast.py` gives the same file as `motion_gyroflow.py`.

## Open
Virtual camera (ON, menus, 5 minutes; does Sony's program send the bytes); then the real camera: SteadyShot off first, a 10 s clip, listen for
the sensor, look at `/tmp_bt/mods/motion_log.log` for `ml_fast_on`, `ml_fast_words`, `ml_fast_off 0`. How often the digital sensor itself has a
new value is not known.

Mac: `python3 motion_gyroflow_fast.py /Volumes/Untitled/MOTION/C0012.MLG`
