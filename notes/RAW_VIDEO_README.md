# Raw video on the Sony A7 III: start here

For an agent that joins this work. Snapshot of 28 December 2026, 12:00, firmware 4.04 (ILCE-7M3).
This is a map, not a second set of notes. If it disagrees with `notes/raw4k.md`, the notes win: fix this file.

**Goal (owner):** film raw video in normal video recording mode. The red button starts and stops it, Sony's normal clip records at the same time. Super 35 4K and full frame, 24p and 30p. Both memory cards may be used.

**State: no raw picture has ever come out of the real camera.** Everything below is read in Sony's code, simulated or calculated.

| Piece | State |
|---|---|
| Raw output in every frame, normal picture still on | works in the virtual camera (HD and 4K; also while a clip records in HD and full frame 4K) |
| RAW Test mod: five single pictures and card speed | fixed build in `dev/src/raw_test/build`; the pack still holds the older one, see section 5 |
| RAW Film mod: the real recorder | builds, test bench being written, never run anywhere |
| Mac tool for RAW Test files | works on made-up files |
| Mac tool for RAW Film files in 4K | not written |
| Decoder for half-size raw | impossible until real files exist |

Proof marks used here and in the notes: [CODE] read in Sony's program, [SIM] parts of Sony's code in a simulator, [VC] Sony's whole software in the virtual camera, [CALC] arithmetic, [OTHERS] measured or claimed by other people, [OPEN].

## 1. Rules
Read `~/a7iii-lab/BRIEF.md` first. The ones that matter most here:
1. **RAM only.** Never flash. Never write `/setting`, `/etc/ld.so.preload`, `Backup.bin`, `/system`, `/usr` or unknown hardware registers.
2. **The owner does every camera step,** types every `sudo` password and answers the loader's YES. Never touch the real camera or run sudo.
3. **No commits, pushes, posts or issue comments.** Sony's firmware and the virtual camera stay private. Never put the owner's name, email or project in a web request.
4. **Do not work on camera-side USB transfer.** A safety check stopped that job. Do not redo it, reword it or hand it on.
5. **Never say "works on the camera"** for something that only ran in a simulator.
6. Edit only the files of your own task. Three sessions share this work (section 8): ask before you change a mod that is not yours.
7. Virtual cameras only through `tools/cam.sh`, one tool at a time per camera. Leave at least 10 GB of disk free, use `nice -n 10`, and stop only programs you started.
8. To the owner: short, plain words, result first, no addresses.

## 2. How it works
```
sensor -> front end -> main chip -> [raw output W0, own compressor] -> memory -> both cards
                                 -> scaler, colour, 8 bit -> W1 -> Sony's normal clip
```
- The raw output (W0) sits BEFORE Sony's scaler, so raw is larger than the 4K picture. Sony uses it for photos, and for photos taken while a movie records.
- W1 is the finished picture and has 8-bit tones. That is why raw is the way to real 10-bit; no encoder or HDMI setting adds the missing tones.
- Sony keeps 12 frame objects. Each is prepared exactly one frame before the hardware is set up for it. In that gap a mod writes five values into the object, and Sony's own code then sets up the raw output. No code, pointer or register is changed.

### Asking for raw in every frame (for a film)
Frame objects: VA `0x643496BC` + i x `0xEB8`, i = 0..11. Physical address = VA - `0x60000000`.

| Field | Meaning |
|---|---|
| +0x000 | `0x646BDC10` = object in use |
| +0x16c | 0 = prepared, raw not set up yet; afterwards the raw width |
| +0x1b0 | sensor mode |
| +0xe2a (u16) | memory number |
| +0xe2c | address |
| +0xe30 | size, must cover the whole stored picture |
| +0xe34 | kind (section 3) |
| +0xe29 (byte) | **write last:** 1 = raw wanted |

- Write only when the object is in use and +0x16c is 0, at the SECOND look. Written before Sony's preparation it is wiped. Written while Sony reads it, the frame is refused (0x2406), but an address of 0 has already reached the raw output: that is the dangerous case.
- The gap is one frame: 41.7 ms at 24p, 33.4 at 30p, 16.7 at 60p [CODE, CALC]. RAW Film uses only the first 40 % and gives up on that frame if it is late.
- A size one page too small gives 0x2406: that frame is lost, the camera goes on [VC].
- Finished = the object was given back AND Sony's lock object (VA `0x643AB4AC`) named the address. A slot stays busy for 2.4 to 3 frames.
- Path word at PA `0x04339E28`: 2 photo live view, 8 movie standby, 9 recording.

### Single pictures (RAW Test)
Sony's one-shot request record at VA `0x640E4EF8`. It drops the normal picture for that frame, so it is wrong for a film. Details: `raw4k.md`, "27 Dec 23:10" and "28 Dec, 11:20".

### Memory
- **Only through Sony's memory manager** (`mcmn_dmm_alloc`, `_getextent`, `_getunithandle`, `_free`). Never write to a fixed address, never read or write 0x80000000 and above with the processor.
- Ask only for a unit the list shows as free: a taken one blocks for up to 10 s, and other parts of the camera wait too. List: `/proc/udm/dmm_units`, fetched with ONE large read (small reads give an incomplete list).
- Movie standby: the 1 GB raw area is empty. Unit 0x5056e = 48 MB, 14 at once = 672 MB.
- **While a clip records in HD: 526 MB of it is taken** and 0x5056e cannot be had. Free then: unit 0x36e (200 MB) and the second places of 0x36f and 0x371 (100 MB each) = 400 MB = 42 Super 35 frames, 1.75 s at 24p.
- Hold nothing while the mod is only armed. Reserve after the path word is 9, give everything back when the clip stops.

### Saving
- `Fsys_WriteDirectFile(path, time, bytes, {address, size}[], count)` in libInfraFsys.so writes straight from that memory. At most 8 pieces and 0x20000000 bytes per call. Path `X:/NAME` or `/dev/mmcb/NAME` (mmcb = slot 1, mmca = slot 2).
- Call `Fsys_Flush` afterwards: Sony keeps the directory in memory for a while, and without it files are missing after a freeze.

## 3. Formats, sizes and what fits
| Kind | Bytes per pixel | Can the Mac read it? |
|---|---|---|
| 0 | 2, uncompressed | yes in our tool; position of the bits in the word not seen on real data |
| **2** | 1, Sony's normal compressed raw | should: same tone curve as ARW files; the packing is assumed |
| 1, 4 | 0.5, "half size" | **no decoder exists**, quality unknown |
| 3 | 0.75 | no |

| Mode (sensor mode) | Stored | Visible | Columns stored twice |
|---|---|---|---|
| Super 35 4K (0x4c, 0x4d) | 4352 x 2176 | 3840 x 2160 | 488 |
| Full frame 4K 24p (0x1f) | 6208 x 3392 | 6000 x 3376 | 184 |
| Full frame setting, 4K 30p (0x13) | 5472 x 2828 | 5012 x 2820 | 448 |
| HD (0x05 at 60p) | 2016 x 1136 | 2000 x 1124 | 0 |

In 4K the chip works in two halves that both store a strip of the middle. The Mac tool finds the strip and joins them.

**Rates, MB/s [CALC].** Cards [OTHERS, photo bursts]: slot 1 about 148, slot 2 about 68. Both together (216) has not been measured by anybody. Sony's own clip needs about 12.5 on top.

| Picture | Kind 2 | Half size |
|---|---|---|
| **Super 35 24p, 2.4:1 (1600 lines)** | **167, should run on** | 83, slot 1 alone |
| Super 35 24p, 2:1 (1920 lines) | 200, tight | 100, slot 1 alone |
| Super 35 24p, whole height | 227, short clips | 114 |
| Super 35 30p, 2.4:1 | 209, too tight with a clip | 104, slot 1 alone |
| Full frame 24p, 2.4:1 (2500 lines) | 372, seconds | 186, should run on |
| Full frame 24p, whole height | 505, seconds | 252, about 15 s |
| HD 24p / 60p | 55 / 137, slot 1 alone | |

Clip lengths in the notes assume 672 MB or 1 GB of buffer. Along with a clip only about 400 MB is free, so they get shorter.

**First target: Super 35 4K, 24p, 2.4:1, kind 2, both cards.**

## 4. Getting there, in order
1. **Finish the RAW Test pack** (section 5).
2. **The owner runs RAW Test.** Part 1 is card speed only, no raw picture. Part 2 takes one still scene in all five kinds. Steps: `dev/src/raw_test/README.md`.
3. **Read the files on the Mac:**
   ```bash
   ~/a7iii-lab/re_venv/bin/python ~/a7iii-lab/tools/raw4k/rawtest.py ~/Desktop/rawtest --out ~/Desktop/rawtest_pictures
   ```
   This decides the rest: is kind 2 a clean picture? How wide is the double strip really? How fast are the owner's cards, one and both?
4. **Finish RAW Film** (`dev/src/raw_film`): test bench, then the virtual camera, then a README with numbered steps. Set the picture size and format from step 3.
5. **Write the Mac tool for its 4K files.** File layout: `raw4k.md`, "RAW Film, the mod that is being built". In short: bare frames in `X:/RF0001/F0000000.RAW`, the number is the first frame in the file, `INFO.TXT` on each card; sort the files of both cards by number, a missing number is a lost frame. `tools/raw4k/rawtest.py` already decodes and joins 4K halves. HD needs no new tool: `tools/rawvideo/rawvideo.py frames OUT FILE --width 2016 --height 1136 --packing craw2 --fps 23.976`.
6. **First film on the camera:** the 2 s test film in standby, then with the red button, then longer. Check for lost frames, heat and an undamaged normal clip.
7. **Half-size decoder,** from the kind 1 and kind 2 pictures of the same scene. It opens full frame and one-card filming.

If kind 2 is not a clean picture, stop at step 3 and work that out first.

## 5. RAW Test: check before the owner loads it
At 12:00 the pack `~/a7iii-mods/experimental/tests_1228` still held the OLD `RawTest.mod` (sha256 begins `6f7845662e19aefd`, no flush after each picture). Before anybody says "ready":
```bash
cd ~/a7iii-mods/experimental/tests_1228 && shasum -a 256 -c SHA256SUMS && cmp RawTest.mod ~/a7iii-lab/dev/src/raw_test/build/RawTest.mod && echo same
```
`SHA256SUMS` does not list `RawTest.mod` itself, and the loader sends the copy inside `MLV2.TAR`, so check that one too:
```bash
tar -xOf ~/a7iii-mods/experimental/tests_1228/MLV2.TAR RawTest.mod | cmp - ~/a7iii-lab/dev/src/raw_test/build/RawTest.mod && echo same
```
Also needed: all tests in the mod's README passed on that build, and "A7III IBIS improvement", which owns the mod, says it is ready.

**Tell the owner every time:** two cards with nothing important on them. `STOP - TAKE THE BATTERY OUT` on the screen means battery out first, before anything else. **Do not use the 64 GB card "Untitled"** (exFAT) until its scan for lost photos is done.

## 6. Building and testing
```bash
cd ~/a7iii-lab && source tools/kitenv.sh
```
| Job | Command, from `~/a7iii-lab` |
|---|---|
| Build | `$PY dev/src/raw_test/build_raw_test.py`, `$PY dev/src/raw_film/build_raw_film.py` |
| Test the finished mod in a simulated camera | `dev/src/raw_test/test_raw_test_unicorn.py`, `dev/src/raw_film/test_raw_film_unicorn.py` (being written) |
| Test with Sony's real frame code | `dev/src/raw_test/test_with_sony.py` |
| Test through the real loader | `dev/src/raw_test/test_loader.py` |
| Take a virtual camera | `zsh tools/cam.sh take NAME PACK_FOLDER`; `list`; `free NAME` |
| Drive RAW Test in it | `t/raw4k/vc/run.py STEP ...` (place `raw4k`; steps at the top of the file) |
| Film raw in it, with a debugger instead of a mod | `t/raw10/coord/vc_film.py` (place `raw10`) |
| Make a pack | `t/raw4k/make_pack.py OUT` (OUT must not exist) |

**What the virtual camera cannot show:** real pixels (it writes no raw data), card speed, memory load, heat, real timing. It takes about 68 ms per frame, so "every frame got raw" does not prove 24 fps on the real camera.

## 7. Mistakes already made: do not repeat them
- **Rates from the 4K picture size (3936 or 4096 x 2160) are wrong.** Raw is taken before the scaler; use the stored sizes in section 3. Older sections of `raw4k.md` still show the wrong ones.
- **"The 1 GB raw area is free"** is only true in standby.
- **"A thread is always too late"** was wrong: the raw set-up seen 0.25 ms after a preparation belongs to the frame before.
- **Super 35 double strip:** 488 columns, not 448.
- **Sony's left and right cut values** do not shrink the raw picture: the compressor ignores them.
- **Command SET_RAW_EXTERNAL_OUTPUT** only stores three numbers, as far as anybody found.
- **A code hook in the camera core** is plan B only, if the real gap turns out too short.
- Times written in the notes are rough and can run ahead of the clock. Go by the order of the sections and the file dates.

## 8. Who does what
Ask in the session that has the context instead of starting over.

| Session | Owns |
|---|---|
| A7III IBIS improvement | RAW Test, RAW Film, card writing, `notes/raw4k.md` |
| A7III 10-bit 4K and raw video paths | virtual camera proof, memory while recording, HD, 10-bit, `notes/raw10/` |
| A7 III raw video out over cable | HDMI only, `notes/raw_external/REPORT.md`. Possible on paper; needs a 4K screen for its first check and a lossless capture box later |

## 9. Open questions
1. Is kind 2 packed exactly like an ARW file? (RAW Test)
2. How fast are the owner's cards, together and for minutes? (RAW Test, then a long film)
3. Does the real camera film cleanly with the raw output on: memory load, heat, the normal clip?
4. Which memory is free while a 4K clip records, and does a second clip land in the same places? Two fresh lists, not written up by their session yet, show only 320 MB of the raw area taken in 4K (20 MB at 81000000, 240 at 87000000, 60 at 96000000), less than in HD: `t/raw10/coord/vc/units_4k_rec1.txt`, `units_4k_rec2.txt`. Check with that session before building on it.
5. Raw while recording in Super 35: not shown yet at 12:00.
6. Does the sensor read twice as often in HD 24p/30p and Super 35 30p? Then a film keeps every second frame.
7. How is half-size raw packed, and does it look good enough?

## 10. Where the details are
- `notes/raw4k.md`: main notes. Read "Where it stands" first, then the sections of 28 December from the end backwards.
- `notes/raw10/REPORT.md`: all raw and 10-bit paths, ranked. `notes/raw10/coord_findings.md`: every address behind it.
- `dev/src/raw_film/raw_film.c`: the header comment explains the recorder.
- `notes/research_rawvideo.md`: older research (24 Dec). Where it says raw leaves through W1, it is wrong: it is W0.
- `notes/nolan_usb_raw.md`: public ZV-E10 project with the same main chip. Background only.
