# Raw video on the Sony A7 III: start here

For an agent that joins this work. Updated 28 December 2026, 19:10, firmware 4.04 (ILCE-7M3).
This is a map, not a second set of notes. If it disagrees with `notes/raw4k.md`, the notes win: fix this file. Plain version for the owner: `notes/how_raw_video_works.md`.

**Goal (owner):** film raw video in normal video recording mode. The red button starts and stops it, Sony's normal clip records at the same time. Super 35 4K and full frame, 24p and 30p. Both memory cards may be used.

**State, 28 Dec, 19:10: RAW FILM HAS RUN ON THE OWNER'S REAL CAMERA [CAM].** Three films by the red button, 1,005 raw frames, none lost, the normal clips beside them undamaged. Build 8, pack `raw_film_1`, clip at 60M in slot 1:

| Film (`~/a7iii-lab/films/`, read only) | Frames | Lost | Fewest free slots |
|---|---|---|---|
| 1: Super 35 4K 24p, half size | 182 (7.6 s) | 0 | 21 of 54 |
| 2: the same, normal format (kind 2) | 50 (2.05 s) | 0 | 0 of 27, ended itself |
| 3: Super 35 4K 24p, half size | 773 (32.2 s) | 0 | 23 of 54 |

- **The cards gave 120 MB/s in the films, 113.5 are needed: 6 % in hand.** RAW Test's 152 (slot 1 about 80, slot 2 72) holds only for large writes: every write call costs about 10 ms on top. Build 10 therefore writes up to 22 MB per call: about 133 MB/s [SIM].
- **Build 10 is the next one for the camera: pack `~/a7iii-mods/experimental/raw_film_2`** (28 Dec, 19:08; RawFilm.mod 7723953e). Checked by two sessions in simulators and the virtual camera; not loaded into the camera yet. Same source in `dev/src/raw_film_next` (frozen) and `dev/src/raw_film`.
- Not run on the camera: 30p, full frame, HD, films over 32 s, heat over minutes.

| Piece | State |
|---|---|
| Raw output in every frame, normal picture still on | works in the virtual camera (HD and 4K; also while a clip records in HD and full frame 4K) |
| RAW Test mod: five single pictures and card speed | **worked on the real camera, 28 Dec**, pack `~/a7iii-mods/experimental/raw_test_2` |
| RAW Film build 8 | **worked on the real camera, 28 Dec**, pack `~/a7iii-mods/experimental/raw_film_1`. Its source is in the pack, `src/raw_film` |
| RAW Film build 10 | `dev/src/raw_film_next`: larger writes, trial picture, clean end when Sony refuses. Tested in simulators and the virtual camera. **Pack `raw_film_2`, waiting for the owner** |
| RAW Film with 200 MB more memory, and a film that ends with the clip's last picture | `dev/src/raw_film_m`, for later. 30p whole 38 to 44 s, 2:1 no limit [SIM]. Conditions: `raw4k.md`, "NEXT BUILD" |
| Mac tool for RAW Test files | works on the real files (kinds 2 and 0) |
| Mac tool for RAW Film files in 4K | `tools/rawvideo/rawfilm.py`, also half size; reads the real films |
| Decoder for half-size raw | done: `tools/rawvideo/half.py` + `half.c`. 0 contradictions in all 955 real half-size film frames |

Proof marks used here and in the notes: [CAM] the owner's camera, [CODE] read in Sony's program, [SIM] parts of Sony's code in a simulator, [VC] Sony's whole software in the virtual camera, [CALC] arithmetic, [OTHERS] measured or claimed by other people, [OPEN].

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
- The gap is one frame: 41.7 ms at 24p, 33.4 at 30p, 16.7 at 60p [CODE, CALC]. RAW Film gives up on a frame if it is late, and stays 5 ms and 30 % of a frame away from Sony's set-up. **Never make that distance smaller:** a mark that appears during the set-up would crash the camera software [CODE].
- A size one page too small gives 0x2406: that frame is lost, the camera goes on [VC].
- **A refusal shows only in byte +0xe70 = 1** of the frame object. Each one costs about 5 frames of the clip, and at the 12th without 21 good frames in between Sony's software stops the camera. Open Gate 3:2 causes refusals: it must be OFF. Build 8 does not check for refusals; build 9 on ends the film at the first one [CODE, SIM].
- Finished = the object was given back AND Sony's lock object (VA `0x643AB4AC`) named the address. A slot stays busy for 2.4 to 3 frames.
- Path word at PA `0x04339E28`: 2 photo live view, 8 movie standby, 9 recording.

### Single pictures (RAW Test)
Sony's one-shot request record at VA `0x640E4EF8`. It drops the normal picture for that frame, so it is wrong for a film. Details: `raw4k.md`, "27 Dec 23:10" and "28 Dec, 11:20".

### Memory
- **Only through Sony's memory manager** (`mcmn_dmm_alloc`, `_getextent`, `_getunithandle`, `_free`). Never write to a fixed address, never read or write 0x80000000 and above with the processor.
- Ask only for a unit the list shows as free: a taken one blocks for up to 10 s, and other parts of the camera wait too. List: `/proc/udm/dmm_units`, fetched with ONE large read (small reads give an incomplete list).
- Movie standby: the 1 GB raw area is empty. Unit 0x5056e = 48 MB, 14 at once = 672 MB.
- **While a clip records in HD: 526 MB of it is taken** and 0x5056e cannot be had. Free then: unit 0x36e (200 MB) and the second places of 0x36f and 0x371 (100 MB each) = 400 MB.
- **RAW Film uses 248 MB:** 0x36e (200 MB at 99c00000) and one 0x5056e (48 MB at 84000000). The second places of 0x36f and 0x371 were free in all three real clips, but no raw picture has been written there on the camera yet.
- Hold nothing while the mod is only armed. Reserve after the path word is 9, give everything back when the clip stops.

### Saving
- `Fsys_WriteDirectFile(path, time, bytes, {address, size}[], count)` in libInfraFsys.so writes straight from that memory. At most 8 pieces and 0x20000000 bytes per call. Path `X:/NAME` or `/dev/mmcb/NAME` (mmcb = slot 1, mmca = slot 2).
- Call `Fsys_Flush` afterwards: Sony keeps the directory in memory for a while, and without it files are missing after a freeze.

## 3. Formats, sizes and what fits
| Kind | Bytes per pixel | Can the Mac read it? |
|---|---|---|
| 0 | 2, uncompressed | yes, clean picture from the real camera |
| **2** | 1, Sony's normal compressed raw | yes, clean picture from the real camera: packed like an ARW file, same tone curve |
| 1, 4 | 0.5, "half size", 10 bit | **yes.** Kind 1 is the better one, above all in the shadows. Packing error about a sixth of the sensor noise in one rather dark test picture; bright scenes, fine texture and movement not tested. **Must be saved from line 0:** each line builds on the ones above, lines may only be left out at the bottom |
| 3 | 1.5, plain 12 bit | no candidate: too big. Sony's size function says 0.75, so give it 1.5 in memory or do not use it |

| Mode (sensor mode) | Stored | Visible | Columns stored twice |
|---|---|---|---|
| Super 35 4K (0x4c, 0x4d) | 4352 x 2176 | 3840 x 2160 | 488 |
| Full frame 4K 24p (0x1f) | 6208 x 3392 | 6000 x 3376 | 184 |
| Full frame setting, 4K 30p (0x13) | 5472 x 2828 | 5012 x 2820 | 448 |
| HD (0x05 at 60p) | 2016 x 1136 | 2000 x 1124 | 0 |

In 4K the chip works in two halves that both store a strip of the middle. The Mac tool finds the strip and joins them.

**Rates, MB/s [CALC].** **The owner's cards: 120 in the real films with build 8 [CAM], about 133 expected with build 10 [SIM].** Half-size numbers for 2.4:1 and 2:1 count from line 0. Sony's own clip needs about 12.5 on top.

| Picture | Kind 2 | Half size |
|---|---|---|
| **Super 35 24p, whole height** | 227, 2 s [CAM] | **114, no limit** (32 s filmed [CAM]) |
| Super 35 24p, 2.4:1 (1600 lines) | 167, a few seconds | 99, no limit |
| Super 35 30p, whole height | 284, 1.4 s | 142, 17 to 26 s |
| Super 35 30p, 2:1 (1920 lines) | 250, short | 134, 41 to 52 s |
| Super 35 30p, 2.4:1 | 209, short | 123, no limit |
| Full frame 24p, whole height | 505, 0.4 s | 252, 1.5 s |
| Full frame setting 30p, whole height | 464, 0.5 s | 232, 2 s |
| HD 24p / 60p (50p and 60p not with build 10: freeze risk, wait for the next build) | 55, no limit / 137, about 25 s | 27 / 69, no limit |

Lengths are for build 10 with the clip at 60M [SIM]; at 100M, 30p whole lasts 11 to 14 s. "No limit" = until a card is nearly full. Build 8 would last about 8 s at 30p. 30p whole height without a limit needs 95 MB/s or more in slot 1, so a V90 card [OTHERS]. Older clip lengths in the notes and in `raw10/REPORT.md` count on faster cards or more memory.

## 4. What to do next, in order
1. **Done, 28 Dec, 19:08: the pack `raw_film_2`** with build 10 (`t/raw4k/make_pack2.py BASE OUT MOD_FOLDER`).
2. **The owner films with it.** Steps: `dev/src/raw_film_next/README.md`. 10 s at 24p, 30 s at 30p whole, a minute at 30p 2.4:1.
3. **Read every INFO.TXT and develop the films** before anything new is built:
   ```bash
   ~/a7iii-lab/re_venv/bin/python ~/a7iii-lab/tools/rawvideo/rawfilm.py SLOT1_FOLDER SLOT2_FOLDER --film 1 --out OUT_FOLDER
   ```
   Check lost frames, card speed, fewest free slots, Sony's memory list, and that the normal clip decodes without a fault.
4. Then one new thing at a time: a film of several minutes (card speed, heat), HD, full frame.
5. Only after that the build with 200 MB more memory.

## 5. Before the owner loads anything
- **RAW Film: `raw_film_1` is the only pack that has filmed. RAW Test: `raw_test_2`.** Do not use `tests_1228`: it holds an old RAW Test.
- Check a new pack before anybody says "ready". The loader sends the copy inside `MLV2.TAR`, so compare that one too:
  ```bash
  cd PACK && shasum -a 256 -c SHA256SUMS && tar -xOf MLV2.TAR RawFilm.mod | cmp - BUILD_FOLDER/RawFilm.mod && echo same
  ```
- All tests in the mod's README have passed on that build, and "A7III IBIS improvement", which owns the mod, says it is ready.

**Tell the owner every time:**
- Two cards with nothing important on them, 5 GB free on each.
- Open Gate 3:2 OFF. RAW Test, RAW Probe, Pre-Capture and Motion Log OFF first.
- Wait for SAVED before turning the dial, pressing Play, switching off or opening the card door.
- `STOP - TAKE THE BATTERY OUT` on the screen means battery out first, before anything else.

The 64 GB card "Untitled" (exFAT) may be used again: owner, 28 Dec 2026, no lost photos on it. Formatting or deleting on any card is still the owner's call.

## 6. Building and testing
```bash
cd ~/a7iii-lab && source tools/kitenv.sh
```
| Job | Command, from `~/a7iii-lab` |
|---|---|
| Build | `$PY dev/src/raw_test/build_raw_test.py`, `$PY dev/src/raw_film_next/build_raw_film.py` |
| Test the finished mod in a simulated camera | `dev/src/raw_test/test_raw_test_unicorn.py`, `dev/src/raw_film_next/test_raw_film_unicorn.py` (16 groups) |
| How long a film lasts, with cards like the owner's | `t/raw4k/real.py FOLDER mode fps picture format every seconds clip [seed]` |
| Test with Sony's real frame code | `dev/src/raw_test/test_with_sony.py` |
| Test through the real loader | `dev/src/raw_test/test_loader.py` |
| Take a virtual camera | `zsh tools/cam.sh take NAME PACK_FOLDER`; `list`; `free NAME` |
| Drive RAW Test in it | `t/raw4k/vc/run.py STEP ...` (place `raw4k`; steps at the top of the file) |
| Film raw in it, with a debugger instead of a mod | `t/raw10/coord/vc_film.py` (place `raw10`) |
| Make a RAW Film pack | `t/raw4k/make_pack2.py BASE OUT MOD_FOLDER` |

**What the virtual camera cannot show:** real pixels (it writes no raw data), card speed, memory load, heat, real timing. It takes about 68 ms per frame, so "every frame got raw" does not prove 24 fps on the real camera.

## 7. Mistakes already made: do not repeat them
- **Rates from the 4K picture size (3936 or 4096 x 2160) are wrong.** Raw is taken before the scaler; use the stored sizes in section 3. Older sections of `raw4k.md` still show the wrong ones.
- **Card speed from RAW Test (152 MB/s) is too high for a film:** small writes and Sony's clip take their share.
- **Sony's kernel wakes sleepers only every 10 ms.** A 1 ms sleep really takes 10 to 20 ms.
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
1. Answered: yes, kind 2 is packed like an ARW file, with the same curve.
2. Do the owner's cards keep their speed, and does the camera stay cool, over minutes? The longest film so far is 32 s.
3. Answered for Super 35 4K 24p: the real camera films cleanly with a normal clip alongside. Open for 30p, full frame and HD.
4. Mostly answered: the same places were free in all three real 4K clips (section 2, Memory). Open for 30p and HD.
5. Answered: raw while recording in Super 35 works [CAM].
6. Does the sensor read twice as often in HD 24p/30p and Super 35 30p? Then a film keeps every second frame.
7. Half size: does it look good enough in bright scenes, fine texture and fast movement? The packing is solved, and bright lamps reach full white in the real films [CAM].

## 10. Where the details are
- `notes/raw4k.md`: main notes. Newest section first; start at the top.
- `notes/raw10/REPORT.md`: all raw and 10-bit paths, ranked. `notes/raw10/coord_findings.md`: every address behind it, newest at the end.
- `notes/raw14.md`: why 14-bit raw in movie mode is not worth it. Super 35 4K and HD are 12 bit at the sensor, full-frame 4K 24p only 11.
- `dev/src/raw_film_next/raw_film.c`: the header comment explains the recorder.
- `notes/research_rawvideo.md`: older research (24 Dec). Where it says raw leaves through W1, it is wrong: it is W0.
- `notes/nolan_usb_raw.md`: public ZV-E10 project with the same main chip. Background only.
