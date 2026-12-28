# encoder (amjadnab/a7iii-encoder-mods), 25 Dec 2026
Status: DONE. Their source is data only, nothing was run: dev/port/encoder/theirs (commit 7a75520, v0.4.1, 20 Dec).

| Mod | Same bytes as theirs | Our patch | Reason | Risk on the real camera |
|---|---|---|---|---|
| Pro 422 Advanced | encoder table: yes, identical in upstream and dev/src; nothing to change | none from this job | the damage of the other 4K 4:2:2 mod has another cause (below) | low; open: very fine detail never tested |
| Encoder Modes (new, ours) | - | new mod, OFF by default, all 8 lines on Stock | the modes amjadnab tested, with checks, lockouts and OFF | medium: never run on a camera; values camera-tested by their author on one PAL body |

Encoder Modes: dev/port/encoder/encoder_modes, build/EncoderModes.mod 5144 bytes, sha256 a8bec0a11350c492cfe38e09b364cd4b2d5014fe6c50b078833b7470cf8d0771. The coordinator's copy in dev/src/encoder_modes had the same .mod and sources at 00:10; README.md and NOTICE changed after that (words only): copy them again.

## Does the reported damage threaten Pro 422 Advanced 4K 24p/30p 200M? No sign of it.
- READ in av-cam.bin (certain): his 4K commands write the wrong rows. The recorder channel is opened as 8-bit 4:2:0, the stream started as 10-bit 4:2:2. Pro 422 Advanced writes both right rows.
- INFERRED (fits everything he saw, not proven): this mismatch is what damages the picture. The codec's own firmware was not read.
- CAMERA, by upstream: 4K 200M clips watched in VLC without fault, 198 to 203 Mbit/s; a 14 min 24p take clean in 12 samples. "0 decoder errors" alone proves nothing: his broken clips had 0 too.
- NOT TESTED by anyone with the right rows: very fine detail (his broken recipe lost 1 to 2 of 15 frames on a slatted wall at any rate, 5 of 14 all-intra). That is the clip to record first.
- Limits: 200,000,000 b/s against a peak of 199,999,488 (512 b/s over, no 3 % margin as in Sony's rows); level 5.1 is no limit; 25 MB/s, so V30 at least, V60 better. A too slow card gives an
  overflow event that stops the recording (read, not run). Buffer sizes of the A7 III not found (a6400: 100 MiB, about 4 s at 200M).
- Owner: `dev/port/encoder/check-clip.sh CLIP.MP4`. The first line must say High 4:2:2 yuv422p10le and about 200 Mbit/s; yuv420p means the mod was not active.

## His modes (all original bytes below checked against fw404/av-cam.bin)
| His file | What | Shown on his camera | Card | Shares rows with | Our mod |
|---|---|---|---|---|---|
| uhd_br150 | 4K 24/25/30p, 8-bit, 150M | C0024 149M, frame rate not named; "fine" | V30 (19 MB/s) | 4K rows: Pro 422, Open Gate | in (24/25/30p) |
| uhd_br300 | 4K 24/25/30p, 8-bit, 300M | C0045 297M, 25p; "fine" | V60 (38 MB/s) | 4K rows: Pro 422, Open Gate | in (24/25/30p) |
| uhd_alli | 4K all-intra, M/N/2N 1/1/2 | C0045 100 % I, 25p, with 300M | V60 | 4K rows: Pro 422, Open Gate | in (24/25p, with 300M); 30p out: 30 I/s untested |
| hd_br194 | HD 24/25/30/50/60p to 194M | "frame-verified clean"; C0020 109M | V30 (24 MB/s) | HD 24/30/60p: Pro 422; 24/25/30/60p: 6K | in (24/25/30/50p); 60p is in Pro 422 |
| hd_alli | HD all-intra | C0047 100 % I, 25p, rate not named | V30 | HD 24/30p: Pro 422; 24/25/30p: 6K | in (24/25p, with 194M); 30p out |
| hd_gop6 | HD 24/25/30p, I every 6 | "I every 6" | as stock | as above | in (50M) |
| hfr_sgop_pal | HD 50p I every 2, 100p I every 3 | C0059, C0057 | as stock | none | in |
| hd_422_pal | HD 25p 4:2:2 10-bit, 50M | C0006 55M, 168 frames clean | as stock | 6K | in, plus channel row 63e38bfc |
| hd50 | HD 50p 4:2:2 10-bit, 50M | C0002 58M, 288 frames clean (stream row only: hd_422_50p) | as stock | none | in |
| hd100 | HD 100p 4:2:2 200M | C0117 210M | V30 (25 MB/s), better V60 | none | in |
| hd100_300m | HD 100p 4:2:2 300M | 292M, 299M (31.7 s); pictures checked 17 Dec | V60 (38 MB/s) | none | in |
| hd_422_30p | HD 30p 4:2:2 | C0001 51M | as stock | Pro 422, 6K | out: Pro 422 has it |
| hd_422_60p | HD 60p 4:2:2 | C0003 56M | as stock | Pro 422, 6K | out: Pro 422 has it |
| hd_422_ntsc | HD 24p 4:2:2 194M, byte 4 = 00 | C0007 114M | V30 | Pro 422, 6K | out: Pro 422 has it with byte 4 = 04 |
| hd_422_120p_v2 | HD 120p 4:2:2 200M | C0007 205M | V30 | Pro 422 | out: same values as Pro 422 |
| uhd_422 | 4K "25p" 4:2:2 300M | DAMAGED | V60 | writes the 30p row: Pro 422, Open Gate | out: wrong rows |
| uhd_422_ntsc | 4K 24p 4:2:2 | DAMAGED | V60 | Pro 422, Open Gate | out: wrong channel row |
| uhd_422_200m | 4K "25p" 4:2:2 200M | DAMAGED | V30 | as uhd_422 | out |
v7h (168 blocks, 0x63934dde to 0x6460bd10, part of Pro 422's HD 60p choice) shares nothing with any of these. Also out: uhd_422_400m/_500m/_br500/_fix (same wrong rows), m3pipe1_25p (6K 25p, picture
tiled three times), all-intra at 50/100p (camera aborts at 50 I-frames/s, 33 hold), every flash_* (writes permanent memory: never).
His flash_bundle (read as text) shows what was combined in the clips whose pictures he checked on 17 Dec: 25p = 4:2:2 + 194M + I every 6, 50p = 4:2:2 + 194M + channel row, 100p = 300M. Those are our 194M 4:2:2 choices.
A right 4K 25p 4:2:2 would be 63e340dd > 7a3302010406 and 63e38a1c > 010201030406 (plus rate). Nobody has tried it: left out.
Bytes (address original>new):
- uhd_br150: 63e3408c 68201700>c6c62300; 63e34094 ae2f0000>86470000; 63e340f0 68201700>c6c62300; 63e340f8 ae2f0000>86470000; 63e3421c 68201700>c6c62300; 63e34224 ae2f0000>86470000
- uhd_br300: 63e3408c 68201700>0c8e4700; 63e34094 ae2f0000>0c8f0000; 63e340f0 68201700>0c8e4700; 63e340f8 ae2f0000>0c8f0000; 63e3421c 68201700>0c8e4700; 63e34224 ae2f0000>0c8f0000
- uhd_alli: 63e34070 03>01; 63e34072 0f>01; 63e34074 1e>02; 63e340d4 03>01; 63e340d6 0c>01; 63e340d8 18>02; 63e34200 03>01; 63e34202 0c>01; 63e34204 18>02
- hd_br194: 63e34474 c1eb0b00>d1402e00; 63e34478 06>08; 63e34480 04>06; 63e344d8 c1eb0b00>d1402e00; 63e344dc 06>08; 63e344e4 04>06; 63e3453c c1eb0b00>d1402e00; 63e34540 06>08; 63e34548 04>06; 63e345a0 c1eb0b00>d1402e00; 63e345a4 06>08; 63e345ac 04>06; 63e34604 c1eb0b00>d1402e00; 63e34608 06>08; 63e34610 04>06
- hd_alli: 63e34520 03>01; 63e34522 0f>01; 63e34524 1e>02; 63e34584 03>01; 63e34586 0c>01; 63e34588 18>02; 63e345e8 03>01; 63e345ea 0c>01; 63e345ec 18>02
- hd_gop6: 63e34522 0f>06; 63e34524 1e>0c; 63e34586 0c>06; 63e34588 18>0c; 63e345ea 0c>06; 63e345ec 18>0c
- hfr_sgop_pal: 63e3432c 02>01; 63e3432e 30>03; 63e34330 60>06; 63e344bc 03>01; 63e344be 18>02; 63e344c0 30>04
- hd_422_pal: 63e3458d 642901000507>7a2902010406
- hd50: 63e344c5 642a01000507>7a2a02010406; 63e38bac 000101030507>010201030406
- hd100: 63e34335 643301000107>7a3302010006; 63e34348 68201700>08af2f00; 63e3434c 07>08; 63e34354 05>06; 63e38b0c 000101020107>010201020006
- hd100_300m: 63e34335 643301000107>7a3302010006; 63e34348 68201700>8c864700; 63e3434c 07>08; 63e34350 ae2f0000>87470000; 63e34354 05>06; 63e38b0c 000101020107>010201020006
- hd_422_30p: 63e34529 642901000507>7a2902010406
- hd_422_60p: 63e34461 642a01000507>7a2a02010406
- hd_422_ntsc: 63e345f1 642901000507>7a2902010006; 63e34604 c1eb0b00>d1402e00; 63e34608 06>08; 63e34610 04>06
- hd_422_120p_v2: 63e342d1 643301000107>7a3302010006; 63e342e4 68201700>08af2f00; 63e342e8 07>08; 63e342f0 05>06; 63e38ae4 000101020107>010201020006
- uhd_422: 63e34079 643301000507>7a3302010006; 63e3408c 68201700>0c8e4700; 63e34090 07>08; 63e34094 ae2f0000>0c8f0000; 63e34098 05>06; 63e39494 000101020507>010201020006; 63e340bc 000f7008>80073804
- uhd_422_ntsc: 63e34209 643301000507>7a3302010006; 63e3421c 68201700>0c8e4700; 63e34220 07>08; 63e34224 ae2f0000>0c8f0000; 63e34228 05>06; 63e3424c 000f7008>80073804; 63e394e4 000101020507>010201020006
Stock check of all 32 helper files (check_theirs.py): 30 parsed, 27 match 4.04 fully; flash_4k500, flash_4k500_ntsc, uhd_422_br500 expect bytes patched before, by design; flash_restore4k and m3pipe1_25p have another layout, not checked.

## Root cause, how it was read
- Stream row 0x63e34054 + k*0x64 (found by 0x639f1e78) and channel row 0x63e389d8 + k*0x28, six format bytes at +0x1c (0x639f45c4, 0x639f44ec). The key (size, frame rate, class) stands BEFORE the id of its own row.
- Search: exact; else the FIRST row with the same tag, width, height; else the same tag and height.
- uhd_422.c turns the 30p stream row (id 2) into 4:2:2 and overwrites the SIZE of the 25p row (0x63e340bc, id 3) with 1920x1080. The 25p search then falls back to id 2. The channel row of 4K 25p (0x63e38a1c) stays 8-bit.
  Its "paired descriptor" 0x63e39494 belongs to id 0x21 (AVCHD 1080i); in uhd_422_ntsc.c 0x63e394e4 is AVCHD id 0x23, the real row 0x63e38a94 is untouched.
- Why his HD modes are clean without the channel row: 0x639f44ec opens every XAVC S channel up to 60p for 3840x2160, HFR (codes 6 to 9) only for 1920x1080. His 120p worked only after he added its channel row.
- Memory: 0x639e6158 gives the channel a fixed frame area (unit 0x36f), stream buffer (0x371), multi buffer (0x370).

## Encoder Modes: how it differs from his bytes (test_03 compares whole rows with his sources)
- HD 24/25/30p: target 1 unit (64 b/s) lower. Pro 422 Advanced and 6K write the same rows and then refuse by themselves. Without it both would take over a half-foreign row (mutant authors_exact_rate).
- HD 25p 4:2:2: also the channel row 63e38bfc, with the bytes 6K writes there. Everything else equal.
- Refuses ON: other firmware, guard byte, 6K, Open Gate (0x63e0d798), Pro 422 (any of 12 rows), an unknown byte in any own row, a recording. OFF leaves rows it never wrote alone.
- Open Gate hashes 0x63e34058+504 and 0x63e389f0+204 (all 4K rows, no HD row): it refuses while one of our 4K lines is in.
- A refused option change stays visible on the page (the loader keeps its own copy), as with Pro 422.
- Tests: run_tests.sh, 16 tests x 2 loaders (theirs and ours) OK, with the real machine code of Pro 422, 6K and Open Gate on the same memory; mutants.sh: 11 built-in faults, all noticed. Not run in the virtual camera (disk below 10 GB).

## Checker
- check-clip.sh: decoder messages and missing frames; colour noise in one half or a colour break at the middle column (his fault); a colour jump in one frame. Brightness jumps are only listed "to look at".
- test-check-clip.sh: 9 clips made here (clean, cut, trimmed; 4 kinds of picture fault, broken bytes, his real broken frame): all right. His fault gives 0 ffmpeg messages. 10 real videos from this Mac: no false alarm. Not tried on an
  original A7 III clip. Needs ffmpeg 5.1 or newer (-fps_mode). Runs at about 26 frames/s in 4K.
- His picture tests/10bit/4k25_10bit_graded.jpg, shown as proof of good 4K 4:2:2, is the fault itself.

## Code taken from others (GPL-3.0-only, credit of Arcane Lantern and amjadnab word for word in every file with their values, NOTICE, README; LICENSE = the GPL text)
All of dev/port/encoder/encoder_modes: values and places from amjadnab, frame from pro_422_advanced.c. check-clip.sh, test-check-clip.sh, check_theirs.py, mutants.sh: written here, no code taken.

## Open
Picture, rate, heat and long clips of Encoder Modes on a real camera; which rate his HD all-intra clip had; 4K 24p/30p with his values (he showed 25p); A7 III buffer sizes.
