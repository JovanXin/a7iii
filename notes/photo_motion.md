# Photo Motion: read-only recorder of what the sensor does around each photo (firmware 4.04)
Agent A, 28 Dec 2026. Finished as far as simulation goes. **NOTHING HAS RUN ON A CAMERA or on the virtual camera. In no pack.**
Marks: [code] read in Sony's program, [clip] seen in this camera's real clips, [sim] simulated.

- dev/src/photo_motion/: README.md (what it saves, the owner's test, the pan test, file layout, risks), photo_motion.c, photo_motion_trampoline.S, build_photo_motion.py, photo_motion_read.py (Mac reader), two tests. GPL-3.0-only (parts of Motion Log and cinema_common).
- **build/PhotoMotion.mod, 6084 bytes, sha256 f0374f4231312b8bcbaf6480c186fcc508042ed8a8b1e5d73f2ddac0425ce850** (built twice, same bytes). Default OFF, no hooks, no settings page.
- t/photo_motion/: sim.py (made-up camera; the chip's record is made by the chip's own code), chain.sh (mod tests, both loaders), inputs.py (which memory the chip's record is made from), out/ (files the finished mod wrote in the tests).

## Corrections built in (steady_wide.md, silent.md)
- Lens type is read at PA **0x0431fb50** (4 usual, 5 adapted, 3 none), not 0x04320150. **notes/travel.md:4 still has the old address** (not my file).
- The reader takes the nine focal lengths and the cap from the file, so it names Steady Wide's limits rightly. If the table was changed again before the file was saved, it says that it does not know.
- New with every packet: kind at the press (0x04310227), after the set-up (0x04310228, ff = unchanged), the usual one (0x0460eb80), and the flags sent to the chip (0x04681066: 10 mechanical, 50 first curtain, 52 silent). A slot is 192 bytes now; files of the older build are refused.
- Step 1 of the release does not prove a mechanical shutter, so the reader names the shutter by those flags.

## Also saved, asked for on the way
Limit words 0x04613fae / fb8 / fba / fbe, lens limits 0x04320136 / 138, kind chosen 0x0431030c and sent 0x046810c8, lens table 0x04702ee4 and K 0x04614aba with every packet. Pages 4, 5, 6, 16 (copy and sent), items 0x170000 and 0x030099 (centring), lens table block and item 0xf0024 in every file. The chip's stop is worked out from page 4 (+35, +7e..85, +91).

## For the pan test (pan.md section 6)
Everything needed is in the packets: wanted place 240 a second (500 in the chip's record), pan flags 60 a second (id 8, byte 0x45 bit 1 up/down, 0x3f bit 1 left/right). The reader says per photo which axis was off, how fast the camera turned and how far the wanted place moved in the exposure, and sums it up in the line PAN DETECTOR. No verdict when the place was at its limit or the photo had no step 4 (silent single photos), because then it proves nothing.

## Found
- [clip] The chip packs its fast record about one packet ahead: the newest entry is 6.3 to 6.75 ms older than the packet's own gyroscope value (C0020, C0021). The reader finds the delay itself from the wanted places, else takes off 3.6 ms.
- [sim] When an exposure ends further out than live view's limit, the wanted place jumps back inside at once and the sensor follows some ms later. A reader that uses even one reading after the end counts part of that as straying: mine did (4.0 px instead of 0.9) until 28 Dec. Fixed; test group `ends`, where the old reader fails in 30 of 60 photos. **Whoever measures straying from packets around a photo should leave out everything after the end.** That the real chip jumps back like this is how the made-up camera does it, after chip 0x511c; not seen on a camera.
- [code, sim] In a release the camera leaves out its 80 % rule for the live view word (33 mm, Steady Wide on Max: 604 um before, 750 in the release). The reader keeps the two apart.

## Proven, and how [sim]
- The mod, this build, both loaders, 9 groups each, Unicorn with Sony's real libraries, the camera's memory mapped read-only: basic, both (real SteadyRange.mod), wide (real SteadyWide.mod with its thread), refuse, burst, life, card, noise, long. All good.
- The reader, 11 groups: follow, stray, ends, turn, left, rank, force, pan, gaps, unseen, clips. All good. Numbers in README.md.

## Open
- Everything on a real camera: whether the words change when the notes say, whether step 4 comes, when the curtains really move against it, whether looks every 10 ms are enough on a busy camera.
- Scale of the line "Turning astray"; left over in absolute px (gyroscope scale +-4 %, rest value).
- Risks: one thread, so packets can be missing while a file is written. 51 s in one file. 100 files per ON.
- Overlap: dev/src/ibis_stills (other session) also keeps whole packets around photos, without limits, kind, settings, table, K or series. Do not run it, or Motion Log, in the same test.
