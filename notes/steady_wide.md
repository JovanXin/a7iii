# Steady Wide: a wider sensor limit for live view/video AND photos (agent G, 27 Dec 2026)
Marks: [code] read, [sim] Sony's own code run in a simulator, [vcam] memory copy of the running virtual camera, [clip] seen in this camera's clips, [calc] calculated, [guess].
**State: finished as far as simulation goes. Mod, README and tests are done and pass. NEVER on a camera, and never switched ON in the virtual camera either. In no pack.**
- dev/src/steady_wide/: README.md (settings, table, test steps, risks), steady_wide.c, steady_wide_api.S, build_steady_wide.py, wide_sim.py, two tests. GPL-3.0-only.
- **build/SteadyWide.mod, 4176 bytes, sha256 61c88d767fe939fd763a31e8b6e298048f0ff4b673b428027d06be44309e46c3**, 0 hooks, 2 library addresses (pthread_create, pthread_detach). Default OFF, preset 1.5x / 1.5x.
- It does everything Steady Range does and photos too, so a pack needs only one of them. They refuse each other.
- Results of the last runs: t/steady_wide/out/ (limits_full.txt = per-lens table, chip.txt, photo_room.txt, mod_*.txt, menu_*.txt).

## FOR THE PHOTO RECORDER (photo_motion): two corrections
1. **The lens type is the 32-bit word at PA 0x0431fb50 (page 0x0431f000 + 0xb50), NOT 0x04320150.** [code: 0x638d46f8 + 8, refreshed each pass by 0x63d239b0; vcam: the first reads 4, the second 0]. 4 = normal E-mount rule, 5 = adapted lens, 3 = no limits worked out. To change: photo_motion.c:49 (comment) and :192 (needs the page 0x0431f000 as one more view), test_photo_motion_read.py:27, test_photo_motion_unicorn.py:30 (list of pages), t/photo_motion/sim.py:23, notes/travel.md:4. The lens's own limits at 0x04320136 / 138 are right.
2. **Steady Wide also changes the nine focal lengths behind the table** (0x04702ef0, mm x16: 16 128 560 896 1904 2558 3200 4805 6748). photo_motion_read.py lens_table() uses the fixed MM16; it must take the nine numbers saved with the file (page 0x102, from byte 12), or it will say "NOT what the table gives".

## Found
**Camera**
- Photo table 0x64702ee4 (PA 0x04702ee4): exactly 48 bytes (9 values x 10 um, 3 empty, 9 focal lengths x16). Sony's settings list starts right behind, at 0x64702f14: never write past 0x64702f13. One reader, 0x638ced96, PC-relative [code].
- In the running virtual camera the 48 bytes stand at that PA, and live 41 um / photo 90 um are what 0.30 degrees and the table give at its 8 mm, so the core takes them from there [vcam]. On the real camera only a neighbouring place is proven (gyro_test3 changed PA 0x046fba0c and the core followed).
- Cap 500 (+0x1a) and K 1340 (+0x1c) are read only by the two limit routines and are one aligned word, PA 0x04614ab8 = 0x053c01f4 [code].
- Live view/video never gets more than 80.5 % of the photo number (+0x26). So video depends on the photo setting.
- The table does nothing for lens ids 0x8135/0x8136 or lenses with the flag 0x6431eeb8+0x0d; there the lens decides [code].
- The other reader in ordinary use, 0x638bf46c, only uses the difference of two stored limits. It is 0 with our table as with Sony's, for every focal length and lens limit tried [code + sim]. So it is not affected. The last one is Sony's service adjustment (step 0x638721c0).
- Units on the way to the chip: um x 256/1000, 16 bits; 1080 um = 276 [sim].
**Chip** [sim, virtual camera's settings]
- Photo limit counts in the exposure (0x118c0), the other in live view and video (0x118be); both pass unchanged from 62 to 1080 um; the circle cuts at the limit within 1 um.
- Room left for turning the sensor (tilt), camera level: 100 % to 750 um, 82 % at 900, 57 % at 1080. **Held upright or upside down: 100 % only to about 510 um, 88 % at 600, 68 % at 750, 23 % at 1080.** It caps the largest turn only. Live view: 100 % to 750 um.
- Pull at the same place, per second, limit 172 / 350 / 500 / 750 um: at 150 um 14 / 3 / 2 / 2; at 300 um - / 14 / 4 / 2.
- A smaller limit comes in 3.9 um per step, a larger one at once.
**Clips** [clip]: packet id 6, byte 0x36 (big-endian, 1/256 mm) is the limit the chip really uses, 0x34 focal x16. tools/ibis_report prints it.
**Photos start where the sensor is.** Single photos are held at their live view place, not centred (silent.md corrects recentre.md). So a wide live view with a narrow photo limit leaves less room. Silent photos one at a time run on the live view limit, so the video setting is the one that counts there [code, silent.md].
**Does that cost sharpness?** [calc, photo_room.py; live view model of video_pull.md, the one still stretch and calm moments of two clips]
- Standing still as recorded, 35 to 135 mm: at most 0.1 px at 1/8 s, up to 0.3 px at 1/2 s. Calm moment in a moving clip, 35 mm, 1/8 s: 1.1 px Sony, 1.4 at 1.5x, 1.6 at 2x, 2.2 at Max.
- The wider PHOTO limit brings nothing up to about 1/8 s held still (Sony's limit is hardly reached). At 1/2 s with twice the shake at 75 mm the limit is reached in 7 % instead of 18 % of the photos.
- Live view on Max with Photos on Sony is the worst pair.

## Design
- Two settings: "Live view and video" Sony / 1.5x / 2x / "Max, 80% of photo"; "Photos" Sony / 1.5x / 2x / Max.
- Photos: never below Sony, at most 10 um above max(Sony, 750), never above 1080. Focal lengths 1 8 35 56 119 159.875 200 300.3125 421.75 mm.
- They change only while all nine values are 750, with 50 ms before and after, so a look-up in progress cannot give a wild number (without the waits it could: 655 mm).
- Video: K 2011 / 2681 / 8041 with cap 750. While ON the cap is never 500 (501 = Sony, same number on the chip), so Steady Range refuses, and this mod refuses while Steady Range is ON.
- Adapted lens: ON is refused; after a lens change while ON a thread (10 times a second) puts Sony's word back until a type 4 lens is on. For at most 0.1 s (0.2 s while a setting is being changed) a type 5 lens could see the wide word; a lens change passes through "no lens" first, where the word is already Sony's.
- A number it does not know: hands off, goes on by itself once it is gone. OFF is refused meanwhile.

## Tested (all simulated, all pass; first two under both loaders)
1. test_steady_wide_unicorn.py: settings, lens changes, 78 refusals, writes that do not hold, foreign numbers, busy thread, look-ups during the writes, Steady Range + Steady Wide in random order.
2. test_steady_wide_menu.py: the file in Sony's real menu code, library addresses moved, settings, damaged file.
3. t/steady_wide/limits_test.py full: 604,758 runs of Sony's first routine, 5,934 of the second.
4. t/steady_wide/chip_test.py: 179 pairs of limits through the chip's own code.
Found and fixed on the way: a half-done write could not be finished by the next OFF; a foreign number stopped the mod for good although the page still said ON.

## Open
- Everything on the real camera; page 4 of the real chip; the unit of the tilt; corners at 750 um; power and warmth; the wobble, which grows with the distance from the centre (wobble_fix.md).
- Next, needs the coordinator's OK (disk): ON, zoom, settings, OFF in the virtual camera, reading PA 0x04613fae / fba.
- Seen in Steady Range, not changed: if its page says ERR and the setting is changed after the reason is gone, it writes its number although the page still says ERR. The next press (OFF) puts Sony's back.
