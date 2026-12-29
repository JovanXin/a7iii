# A7 III (4.04): paths to 10-bit 4:2:2 4K and to raw video

Updated 28 Dec 2026, 19:30. **Your camera has filmed RAW:** three films with the red button, 1,005 frames, the longest 32 seconds, none lost, and the normal clips beside them are fine. A corrected version of the mod "RAW Film" is ready. It has passed every check we can do without the camera, but has not run on it yet.

Proof marks: **[CAM]** your camera, 28 Dec, checked from its files, **[VC]** Sony's whole software in the virtual camera, **[SIM]** parts of Sony's code in a simulator, **[CODE]** read in Sony's program, **[CALC]** arithmetic, **[REC]** older lab record, not re-checked, **[OTHERS]** measured or claimed by other people, **[S2]** found by the session "A7III IBIS improvement" (notes/raw4k.md), **[S3]** found by the session "A7 III raw video out over cable" (notes/raw_external/REPORT.md).

## Answer
1. **Real 10-bit 4:2:2 4K: record raw and develop it on the Mac.** The camera's finished picture is 8-bit, so no change to the encoder or HDMI can add the missing tones.
2. **It works like a normal recording.** Movie mode, the red button starts and stops it, and the normal clip with sound records alongside [CAM].
3. **Best 4K setting: Super 35 at 24p in Sony's half-size raw, on both cards.** The whole 3840 x 2160 picture, filmed for 32 seconds without a loss [CAM], calculated until a card is almost full [CALC].
4. **Full frame: HD raw until a card is almost full.** 4K full frame lasts about two seconds with your cards, even in half size. With every second picture (12 or 15 a second) it has no limit [CALC].

## What your camera showed [CAM]
- **Three RAW films in Super 35 4K 24p beside a normal clip:** 182 frames in half size, 50 in normal raw (the cards were too slow for that, it ended by itself after 2 seconds), 773 in half size. No frame lost. I decoded the three normal clips completely: 1,140 frames, none damaged.
- **The version that made them is withdrawn.** With the mod Open Gate 3:2 on, it would have crashed the camera half a second after the red button. The new version notices that and does not film.
- **Your cards while filming:** 59 MB/s in slot 1 (the clip records there too) and 61 in slot 2, with one frame per write. Each write costs about 12 to 26 ms extra, so the new version writes up to 22 MB at once.
- **Five single raw pictures, one in each of Sony's formats, without an error.** Clean and sharp: no dots from the focus pixels, no stripes.
- **Not shown yet:** the new version, other video modes, films of several minutes, heat.

## Sony's half-size raw
Eight bytes for 16 pixels, 10-bit numbers. I know of no program that reads it, so I worked the format out from your pictures.
- **The reader is exact.** The camera stores the middle of every 4K picture twice, packed differently. Every bit that both copies keep agrees: 955 pictures from your films, not one contradiction.
- **You will hardly see the packing.** In your test picture its error is a sixth of the sensor's own noise. That picture is rather dark and calm; bright scenes full of fine texture are not tested yet.
- **There are two kinds.** The one with a curve is better: it keeps 12-bit steps in the shadows.
- **One rule for the film mod:** lines may only be left out at the bottom, never at the top. The other session has changed that.

Format and proof: notes/raw10/half_size_format.md.

## How long can it film, with your cards and the normal clip alongside [CALC]
Calculated from the speed your cards had in the three real films, clip at 60M. "No limit" = until a card has about 1 GB left.

| Video mode | Half size, whole picture | Half size, 2.4:1 | Normal, whole |
|---|---|---|---|
| **4K Super 35, 24p** | **no limit** (filmed: 32 s) | no limit | 2 s (filmed: 2 s) |
| 4K Super 35, 30p | 15 to 25 s; up to 60 s without a normal clip beside it | no limit | 1.4 s |
| 4K full frame, 24p | 1.5 s | 1.8 s | 0.4 s |
| 4K 30p, full-frame setting (Sony crops it) | 2 s | 2 s | 0.5 s |
| HD full frame, 24p and 30p | no limit | no limit | no limit |
| HD full frame, 50p and 60p | **wait for the next version** (see "Not known yet") | **wait** | **wait** |

**A faster card in slot 1** (V90; 133 to 148 MB/s in other people's tests of this camera [OTHERS]) would take the limit off 4K 30p. Slot 2 cannot use the extra speed of such cards.

**Space:** 4K Super 35 24p in half size takes 6.8 GB per minute, HD 24p in normal raw 3.3 GB.

## Raw size and data rate
| Mode | Stored | Visible | Half size | Normal | Uncompressed |
|---|---|---|---|---|---|
| HD 24p / 30p / 60p | 2016 x 1136 | 2000 x 1124 | 27 / 34 / 69 MB/s | 55 / 69 / 137 | 110 / 137 / 275 |
| 4K Super 35, 24p / 30p | 4352 x 2176 | 3840 x 2160 | 114 / 142 | 227 / 284 | 454 / 568 |
| 4K 30p, full-frame setting | 5472 x 2828 | 5012 x 2820 | 232 | 464 | 928 |
| 4K 24p, full frame | 6208 x 3392 | 6000 x 3376 | 252 | 505 | 1010 |

Sizes [CAM for Super 35, VC for the others], rates [CALC]. The normal clip adds 12.5 MB/s in 4K. In 4K the chip works in two halves that both store a strip of the middle, so more is stored than is visible.

## Raw paths, ranked
| # | Path | For | Against |
|---|---|---|---|
| 1 | **Internal 4K Super 35, half size, both cards** | whole picture at 24p with the normal clip; filmed on your camera; readable | 10-bit, slightly lossy |
| 2 | **Internal HD full frame, normal raw** | 24p fits even on one card, 30p on both | HD only; 60p lasts 25 seconds, use half size there |
| 3 | Internal 4K Super 35, normal raw | the finest compressed format | 2 seconds per clip |
| 4 | Internal 4K full frame, half size | the whole sensor | about 2 seconds per clip, or every second picture without a limit |
| 5 | External over HDMI, uncompressed 4K Super 35 | in a simulator the display passes a 4K picture on without scaling and could read the raw without copying [S3] | four open points that could change the data; needs a capture box that keeps about 400 MB/s unchanged; no pixels tested |
| 6 | External over USB-C | a ZV-E10 project (same chip) claims up to 213 MB/s [OTHERS] | nobody is working on the camera side: a safety check stopped that work |
| 7 | Today, no mod: silent RAW burst | 10 fps, about 89 frames | not video |

**HDMI in detail:** notes/raw_external/REPORT.md. In short: the display reads its picture in two strips with their own start addresses, and starting the right strip 2344 pixels after the left one should give all 3840 columns without copying. The cable session checked this with Sony's own display code; it works on paper, no picture has been read [S3].

## 10-bit 4:2:2 4K, ranked
| # | Path | Result | State |
|---|---|---|---|
| 1 | 4K raw, developed on the Mac | real 10-bit 4:2:2 file | filmed with raw path 1 |
| 2 | Pro 422 mod (the other author's) | 10-bit 4:2:2 file, 200 Mb/s, 4K 24p/30p, 8-bit tones | works on real cameras [OTHERS] |
| 3 | HDMI set to 10 or 12 bit | 10-bit signal, 8-bit tones | Sony's driver only sets 8 bit [CODE] |
| 4 | Raw repacked for the encoder inside the camera | could be real 10-bit | nothing known packs it; the processor would need about 100 ms per 4K frame and has 42 [CALC] |
| 5 | Untested hardware bit (DCE +0x18) | unknown | only appears in Sony's self-tests [REC] |

Each raw pixel holds one colour; Resolve works out the other two, as with every raw cinema camera.

Why the finished picture is the limit: the encoder accepts 4K with 10-bit 4:2:2 input [SIM], but the picture blocks in front of it store 8 bits per sample. Sony's PXW-Z90 has the same chip and makes its "10-bit 4:2:2" files from the same 8-bit picture [REC E0815, E0824].

## What the virtual camera showed [VC]
- **Raw in every frame, with the normal picture still on.** HD 60p, 4K full frame at 24p and 30p, Super 35 4K at 24p and 30p. The longest film was 150 frames in Super 35 4K 24p, without one error.
- **Also while a clip records:** HD 60p, twice in a row: both clips and all their sound whole, 1,170 raw frames each, 2 lost, every page of the files right. Super 35 4K the same way without a clip [S2].
- **A clean way in.** The mod writes five values into Sony's record of each frame, right after Sony has prepared it. No Sony code changes. There are at least 16.7 ms for it at up to 60 frames per second.
- **It says nothing about** picture quality, memory load, heat or card speed.

## Not known yet
- How the new version runs on the real camera. New in it are the larger writes to the cards while a clip records; Sony saves every photo in even larger ones [CODE].
- Other video modes than Super 35 4K 24p on the real camera.
- Films of several minutes: heat, and whether the cards keep their speed.
- Whether Sony's own software ever runs late while filming. If it does, a request could come at the wrong moment and freeze the camera (battery out helps, nothing is damaged). Estimate for 4K: once in about 300 hours of filming, if Sony ran that late once an hour [CALC]. **HD 60p leaves far less room:** there 7 ms late is enough, in 4K 24p it takes 32 ms [CALC]. In my simulation, with the Mac stuttering now and then, 9 of 25 HD 60p films had a request within 1 ms of the wrong moment, or in it; 4K had none in 45 films [SIM]. So leave HD 50p and 60p for the next version, which counts from Sony's own rhythm: 0 of 25 [SIM].

## Dead ends
- Sony's left and right cut values for raw: the raw compressor ignores them [CODE].
- The command SET_RAW_EXTERNAL_OUTPUT (0x40BD): it only stores three numbers. I did not search every possible reader [CODE].

## Next steps
1. **Your step:** load the pack `~/a7iii-mods/experimental/raw_film_2` and make the first films; its README has the steps and explains every message. Don't use the older pack `raw_film_1` any more.
2. The Mac side is ready: tools/rawvideo/rawfilm.py takes both cards, joins the halves, fills lost frames and writes a DNG clip for DaVinci Resolve. Tested on all 955 half-size frames of your films.
3. After that: a version with 200 MB more memory. In the film session's model, 30p with the whole picture then lasts about 40 seconds [SIM, S2]. It is still being tested.

Scripts: t/raw10/coord/cliplen.py (clip lengths), vc_*.py, rates.py. All addresses: notes/raw10/coord_findings.md.
