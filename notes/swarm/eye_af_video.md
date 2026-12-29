# Video Eye AF: state (28 Dec 2026, newest on top)
- **29 Dec 2026: the wish moved out of Sony's table.** 0x6461acf7 is in tables that the core's save routine handles at shutdown (0x635e4150 -> 0x63926424; READ, when it runs on the camera is open; found by the af_ideas session). Now two words of our own behind our code: 0x635c65c0 wish, 0x635c65c4 mark. SEEN in the virtual camera: the core may write there; the table's byte stays 0x40; ON, following a face, OFF; the whole 38-mod pack loads. 25 offline tests. Pack `video_eye_2`. A camera on which the first build was ON may have 0x4X in that byte: the log says `ve_tuning_byte` (stock 00000040).
- **Built and packed:** `dev/src/video_eye/` (README, 24 offline tests), pack `~/a7iii-mods/experimental/video_eye_1` = raw_film_2 + VideoEye.mod (38 mods), made by `pack_video_eye.py`. Never on a real camera; the 38-mod pack was not loaded in the virtual one.
- **Place for new core code: 0x635c6500 (PA 0x035c6500).** The header's 0x60d8..0x68d8 is the table of the system's functions. Sony's driver liro fills, saves and restores its first 0x344 bytes (to 0x641c; liro suspend/resume 0x5f4d9360, 0x5f4d90e8). It is NOT empty in the running camera although it is 0 in the file: an earlier plan for 0x6400 was wrong. 0x641c..0x68d8 was all 0 in the running virtual camera. Real camera: not read; the mod refuses if it is not 0.
- **SEEN in the virtual camera, Movie mode:** the movie focus builder (0x638430f8) runs with every picture; faces' source size 640x360; picture area (0,34,640,394) in the 640x428 focus frame; 0x641de990 stays (0,0,640,428), so it is no use for placing marks on video (the picture stands at rows 60..420, see cinema_geom.h). Tuning byte 0x6461acf7 = 0x40.
- **SEEN there with a made-up face** put into Sony's converter (0x638133a8, breakpoint 0x638133e6): window from (232,114,292,214) to (219,147,261,180) round the eye, follows it; box drawn, gone under the menu.
- Not run there (left out, owner's wish): settings, playback, photo while ON, OFF, 5 minutes.
- Open, real camera only: does the eye finder deliver valid eyes in video; hunting; caches; AF lock value 2 = in focus.

# Eye AF in video: what stock 4.04 does (2026-12-28)

Read from `fw404/av-cam.bin`, `libObj.so`, `libSysDef.so` and the lab's `Backup.bin` copies. **Nothing was built, simulated or run on a camera.**

**Result:** movie AF already moves its face window onto the eyes, with no mod. It is coarser than Eye AF in stills.

## Movie path (AF area builder 0x638429a0)
- Request byte +1 (from AF params +0x2b) picks the movie branch, 0x638430f8. The same +0x2b sends the result to the MultiSelectMovie controller (0x63859550).
- The two stills eye windows (+0x70, +0x84; built by 0x638425d8, face/4 x face/8 around one eye) are switched off in this branch.
- The face window (+0x5c) is built, then changed at 0x638434f8..0x63843674:
  - only if the face is at least `e1` wide, in units of 1/640 of the frame;
  - size becomes width x `d1`/128, height x `d2`/128;
  - centre moves to the eyes: front view needs both eyes and uses their midpoint; a turned face moves on one axis only, by either eye. Face state +0x3c == 5 uses one eye if only one is valid.
- Tuning = Backup property 0x30062 (256 bytes), copied at boot to 0x6461ac26. Values in the lab copies: `d1`=0x40 (50 %), `d2`=0x5b (71 %), `e1`=0x30 (48/640 = 7.5 %). All 12 lab copies are the same file; the real camera's values were not read.

## Where the eye points come from
- Face callback data +0x69/+0x6a (valid), +0x74..+0x82 (points), filled at 0x63dab00c from face flags +0x200/+0x201/+0x206.
- 0x63b15280 sets those flags from the face detector's landmarks. No Eye AF mode or movie check in the parts read. Not proved: that the landmark step runs in every movie mode.

## The blocked switch (feature 0x4e1)
- libObj 0xa83f18: 0x4e1 blocked -> INTERNAL_EYE_AF_MODE off -> core 0x4134 -> +0x878. Blocked in every movie mode and while recording.
- The only readers of +0x878 found (0x63bd879e, 0x63bd8b6e) are for **animals** or the animal eye frame. So clearing 0x4e1 is not expected to change human eye focus in video.

## Possible mod (not built)
Sites: `ldrb.w r0,[sl,#0xd1]` 0x6384354c and `ldrb.w sl,[sl,#0xd2]` 0x63843550 (window size), `ldrb.w r3,[sl,#0xe1]` 0x6384352a (minimum face).
Lower `d2` keeps nose and mouth out. Don't cut `d1` much in front view: the centre is between the eyes, so a narrow window lands on the nose bridge. One-eye focus needs more code.
Unknown: how movie AF behaves with a smaller window (few focus points, may hunt). Needs the real camera.
