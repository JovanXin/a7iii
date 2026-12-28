# A7 III (4.04): paths to 10-bit 4:2:2 4K and to raw video

Updated 28 Dec 2026, 11:46. **Nothing here has run on a camera yet.** New today: Sony's whole camera software filmed raw in the virtual camera, in HD and in every 4K mode I tried, and both memory cards may now be used.

Proof marks: **[VC]** Sony's whole software running in the virtual camera, **[SIM]** parts of Sony's code in a simulator, **[CODE]** read in Sony's program, **[CALC]** arithmetic, **[REC]** older lab record, not re-checked, **[OTHERS]** measured or claimed by other people, **[S2]** found by the session "A7III IBIS improvement" (notes/raw4k.md), **[S3]** found by the session "A7 III raw video out over cable" (notes/raw_external/REPORT.md).

## Answer
1. **Real 10-bit 4:2:2 4K: record raw and develop it on the Mac.** The camera's finished picture is 8-bit, so no change to the encoder or HDMI can add the missing tones.
2. **Best raw target: 4K Super 35 at 24p, in Sony's normal compressed raw, on both cards.** It gives exactly 3840 x 2160 raw pixels. Wide frames (2:1 and 2.39:1) should fit the cards without a time limit, 16:9 for just under two minutes per clip.
3. **Safest raw target: full HD**, on one card, at 24p and 30p with plenty of room.
4. **The cards decide.** Everything about speed rests on other people's photo bursts. The mod "RAW Test" measures your cards and is ready.

## What the virtual camera showed today
- **Raw in every frame, with the normal picture still on.** HD 60p, 4K full frame at 24p and 30p, Super 35 4K at 24p and 30p: every frame that asked for raw got it, and the normal picture was set up exactly as without raw. The longest film was 150 frames in Super 35 4K 24p, without one error [VC].
- **A cleaner way in.** A mod can ask for raw by writing five values into Sony's record of each frame, right after Sony has prepared it. No Sony code or pointer changes, the raw format can be chosen per frame, and Sony reports when each raw frame is finished [VC].
- **There is enough time.** Sony sets the raw output up exactly one frame after preparing it, by design [CODE, VC]. That is at least 16.7 ms at up to 60 frames per second [CALC].
- **A wrong size does no harm there.** When I reserved too little memory for a picture, Sony's software refused that frame and the camera carried on [VC].
- **Not shown:** the virtual camera writes no picture data and says nothing about memory load, heat or card speed. A debugger did the writing, not a mod.

## Raw size and data rate
| Mode | Stored | Visible | Half size | Normal | Uncompressed |
|---|---|---|---|---|---|
| HD 24p / 30p / 60p | 2016 x 1136 | 2000 x 1124 | 27 / 34 / 69 MB/s | 55 / 69 / 137 | 110 / 137 / 275 |
| 4K Super 35, 24p / 30p | 4352 x 2176 | 3840 x 2160 | 114 / 142 | 227 / 284 | 454 / 568 |
| 4K 30p, full frame setting | 5472 x 2828 | 5012 x 2820 | 232 | 464 | 928 |
| 4K 24p, full frame | 6208 x 3392 | 6000 x 3376 | 252 | 505 | 1010 |

Sizes [VC; HD measured at 60p], rates [CALC]. In 4K the chip works in two halves that both store a strip of the middle, so more is stored than is visible.

**Cards [OTHERS, photo bursts]:** slot 1 about 148 MB/s, slot 2 about 68. Both together would be 216; nobody has measured them writing at the same time.

### 4K Super 35, normal raw, both cards [CALC]
| Frame | 24p | 30p |
|---|---|---|
| 2.39:1 (1607 lines) | 168 MB/s, 22 % spare | 210, 3 % spare |
| 2:1 (1920 lines) | 200, 7 % spare | 250, about 30 s per clip |
| 16:9 (2160 lines) | 225, just under 2 minutes per clip | 282, about 16 s per clip |

Clip lengths count on the whole 1 GB raw memory as a buffer. In 4K standby Sony's own list shows it empty [S2, virtual camera].

## Raw paths, ranked
| # | Path | For | Against |
|---|---|---|---|
| 1 | **Internal 4K Super 35, normal raw, both cards** | real 4K, in a format we should be able to read [S2] | needs both cards close to their burst speed |
| 2 | **Internal HD, normal raw, slot 1** | 55 to 69 MB/s at 24p and 30p | HD only; 60p (137) leaves 7 % on one card |
| 3 | Internal 4K Super 35, half size, slot 1 | 114 MB/s at 24p fits one card | nobody can decode this format yet, quality unknown |
| 4 | Internal 4K full frame | at half size about 29 s per clip at 24p and 67 s at 30p, on both cards | same format problem; in normal raw only about 4 s |
| 5 | External over HDMI, uncompressed 4K Super 35 | in a simulator the display passes a 4K picture on without scaling and could read the raw without copying [S3] | four open points that could change the data; needs a capture box that keeps about 400 MB/s unchanged; no pixels tested |
| 6 | External over USB-C | a ZV-E10 project (same chip) claims up to 213 MB/s [OTHERS] | nobody is working on the camera side: a safety check stopped that work |
| 7 | Today, no mod: silent RAW burst | 10 fps, about 89 frames | not video |

**HDMI in detail:** notes/raw_external/REPORT.md. One addition from this session: the middle strip that both halves store is 488 pixels wide in Super 35 [VC], so a plain 3840 window holds only 3352 different columns. The display reads its picture in two strips, each with its own start address [S3], and each strip fits completely inside one raw half. Starting the right strip 2344 pixels after the left one should give all 3840 columns without copying [CALC, not tested].

## 10-bit 4:2:2 4K, ranked
| # | Path | Result | State |
|---|---|---|---|
| 1 | 4K raw, developed on the Mac | real 10-bit 4:2:2 | depends on raw path 1 |
| 2 | Pro 422 mod (the other author's) | 10-bit 4:2:2 file, 200 Mb/s, 4K 24p/30p, 8-bit tones | works on real cameras [OTHERS] |
| 3 | HDMI set to 10 or 12 bit | 10-bit signal, 8-bit tones | Sony's driver only sets 8 bit [CODE] |
| 4 | Raw repacked for the encoder inside the camera | could be real 10-bit | nothing known packs it; the processor would need about 100 ms per 4K frame and has 42 [CALC] |
| 5 | Untested hardware bit (DCE +0x18) | unknown | only appears in Sony's self-tests [REC] |

Why the finished picture is the limit: the encoder accepts 4K with 10-bit 4:2:2 input [SIM], but the picture blocks in front of it store 8 bits per sample. Sony's PXW-Z90 has the same chip and makes its "10-bit 4:2:2" files from the same 8-bit picture [REC E0815, E0824].

## Dead ends
- Sony's left and right cut values for raw: the raw compressor ignores them [CODE].
- The command SET_RAW_EXTERNAL_OUTPUT (0x40BD): it only stores three numbers. I did not search every possible reader [CODE].

## Not known yet
- Whether the real camera keeps filming cleanly with the raw output on (memory load, heat).
- How fast your two cards are together, and whether they hold that speed for minutes.
- Whether the normal raw is packed exactly like an ARW photo. Its tone curve has the same four turning points [S2, checked against our ARW curve].
- Whether a smaller raw window can be set. Then 16:9 at 24p would need 199 MB/s and fit both cards [CALC].
- In HD 24p/30p, and perhaps Super 35 4K 30p, the sensor may read twice as often. A film would then keep every second frame.

## Next steps
1. **On the camera, the owner's step: the mod RAW Test.** It measures both cards and takes one 4K raw picture of each kind. The session "A7III IBIS improvement" has it ready with step-by-step instructions.
2. That session builds the film recorder, using the way in described above, one writer per card.
3. The Mac side for HD is ready: our tool rawvideo.py turns such a film into DNG files. Tested on a made-up film of five frames, every pixel right (t/raw10/mac/test_hd_film.py). The 4K version follows once the recorder's file layout is fixed.

Scripts: t/raw10/coord/vc_*.py, rates.py. All addresses: notes/raw10/coord_findings.md.
