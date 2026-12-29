# 4K compressed RAW at 24p and 30p on the A7 III (4.04)

Started 27 Dec 2026, 19:50, by the session "A7III IBIS improvement". Owner: "find out a way to get 4k compressed raw and 24p or 30p working".
The session "A7III 10-bit 4K and raw video paths" keeps 10-bit 4:2:2, HDMI and the encoder; its findings are in notes/raw10/coord_findings.md.
USB driver work is left out on purpose: a safety filter stopped it in that session, and it is not to be redone or reworded.
Marks: [CODE] read in Sony's program, [SIM] run in a simulator, [CALC] calculated, [OTHERS] measured by someone else, [OPEN].
**On the camera so far: RAW Test and RAW Film (28 Dec, three films, 1,005 RAW frames, none lost; an early build).** Newest section first.

## 28 Dec, 19:10: THE PACK raw_film_2 IS READY (build 10, not on the camera yet)
- `~/a7iii-mods/experimental/raw_film_2` = wobble_test + build 10 (RawFilm.mod 7723953e, raw_film.c 1bc06710, MLV2.TAR d08e78aa). The other session's verdict: safe to load by everything that can be checked without the camera (4,200 random films, 22 of 22 planted mistakes noticed, pack checked).
- Virtual camera with exactly this module [VC]: two S35 4K films, two HD 60p clips by the red button with a RAW film beside them (90 of 90 pictures and 1,170 frames each, all pages right), **Play pressed in the middle of a film** (S35: 73 of 73 frames saved; HD: 19, memory given back, live picture back, next film good), every card ALL GOOD.
- **30p whole picture without a clip beside it (Start: Test in standby, 60 s) runs the full 60 s** in 5 of 5 runs, 7 to 16 of 54 slots free [SIM, cards like the owner's].
- Sources: `dev/src/raw_film` = `dev/src/raw_film_next` = build 10; build 9 in `t/raw4k/old/raw_film_v9`.

## 28 Dec, 18:00: RAW FILM HAS RUN ON THE CAMERA. What its films say, and builds 9 and 10
### The three films [CAM] (`films/2026-12-28_first_raw_film`, `films/2026-12-28_raw_film_32s`, read only; build d540ef98 = version 8, pack raw_film_1, clip at 60M in slot 1)
| Film | Frames | Lost | Fewest free slots | Slot 1 | Slot 2 |
|---|---|---|---|---|---|
| 1: S35 4K 24p, half size | 182 (7.6 s) | 0 | 21 of 54 | 59 MB/s, longest job 777 ms | 54, 1181 ms |
| 2: the same, normal format | 50 (2.05 s) | 0 | 0 of 27, ended itself (result 11) | 63.9 | 68.5 |
| 3: S35 4K 24p, half size | 773 (32.2 s) | 0 | 23 of 54 | 59.2, 788 ms | 61.1, 1452 ms |
- Look at most 19 to 21 ms late, late / wiped / odd 0. The clips beside the films: 1,140 frames decoded by the other session, no fault. All 955 half-size frames read without a contradiction; bright lamps reach the very top (1023 = 16350 in 14 bit).
- Need at 24p: 113.5 MB/s. These cards gave 120, so only 6 % were in hand.
### Every write call costs about 10 ms on top [CAM, from the three films and RAW Test]
- Slot 2: 9 ms + size / 73 MB/s. Slot 1: 11 ms + size / 81 MB/s, and the clip takes its share there. RAW Test (48 MB per call): 80 and 72 MB/s; film 2 (9.5 MB per call) 64 and 68.5; film 3 (4.7 MB per call) 59 and 61.
- Now and then a card stops for 0.2 to 1.1 s by itself, slot 2 longer than slot 1. The memory covers that at 24p.
- **Build 10 therefore writes a job of up to 22 MB in ONE call** (S35 half size 4 frames, full frame half size 2, HD 8). Smaller jobs than before (33 MB) also free the slots sooner. With cards simulated after the films (`real.py`, below): 66 + 67 = 133 MB/s beside a 60M clip.
- The clip waits for at most one call: 0.3 s, with a card's own pause up to 0.65 s; Sony holds 48 MB of the clip = 4.0 s at 100M, 6.7 s at 60M. Cards of 25 to 30 MB/s and a 100M clip: never more than 12 MB of the clip waiting.
### How long, build 10 [SIM with those cards, clip 60M]
S35 4K 24p half size: no limit (fewest free 23 to 25 of 54). **S35 4K 30p half size, final build 10 (1bc06710), three runs each with other card pauses: whole 17 to 26 s, 2:1 41 to 52 s, 2.4:1 no limit (3 minutes tried, fewest free 9 to 14 of 54). With a 100M clip: whole 11 to 14 s, 2:1 21 to 27 s, 2.4:1 no limit.** Normal format S35 24p 2 s, 30p 1.4 s. Full frame 4K 24p half size 1.5 s, 30p 2 s; every 2nd frame no limit (only 5 to 8 of 23 slots free at 24p, 16 of 33 at 30p). HD 60p half size no limit, normal 24 to 27 s. The real build 8 at 30p would have lasted 8 s.
**30p without any limit needs 95 MB/s or more in slot 1** (142 MB/s in all). Published for this camera's slot 1: V90 cards 133 to 148, V60 74 to 89 (alikgriffin.com, best memory cards Sony A7 III) [OTHERS].
### The end of a clip: Sony needs 1.6 to 1.9 s to close it, and the RAW film goes on meanwhile [CAM, SIM]
- The RAW films ran 1.1 to 1.2 s LONGER than their clips although they began up to 0.7 s later (C0013 6.51 s against 7.59 s, C0016 31.04 against 32.24 s): isMovieRecording and the path word say "recording" until the clip is closed.
- Closing = many small calls on the clip's card, and each of them can meet one of our writes (65 ms in build 8, up to 0.3 s in build 10). INFO.TXT: 20 meetings for the 12 blocks (4 MB) of C0013, 56 for the 57 of C0016, so 5 to 9 per closing.
- **So the final build 10 stays off the card after every meeting until Sony has left it alone for 6 ms** (turn(): 20 looks 0.3 ms apart, asleep while Sony holds it). Closing takes this much longer than without a RAW film, other session, 34 closings each: build 9 0.41 s in the middle, 1.04 at most; build 10 before the change 0.40 / 1.39; after it 0.26 / 1.08 [SIM].
- The price: the same rule after each 4 MB piece of the clip costs slot 1 about 2 MB/s, so 30p 2:1 went from 86 to 113 s down to 41 to 52 s. For a later build: look every 0.3 ms how long Sony's call lasts; over 25 ms it is a piece of the clip, then go on at once. (Measuring that with the 10 ms clock does not work: a chain of short calls looks like one long one.)
### Thread levels, the kernel's own ones too [VC, t/raw4k/vc/threads.py]
irq/* 129 (irq/218-mmc0 does the card work), ksoftirqd 128, kipid_wq 130, memmgr 123, bdev_mmca 0 (hardly ever runs). At 1 to 60 only liro message threads (52, 36, 31, 1), i2c, UTIMER, UPM_DFS, all free to move between the four processors. So a thread of ours at 60 that waits busily for 6 ms holds up nothing that the clip or the cards need.
### NEXT BUILD, third part: a guard on Sony's timing (dev/src/raw_film_m, final 83af0084 / c69a41a4, 29 Dec, 00:00)
- **The gap (found by the raw10 session):** builds 8 to 10 count the time for a request from the frame's PREPARATION. If Sony prepares a frame late but sets it up on time, the request can fall into the set-up itself (17,058 instructions in 4K), and the camera software would stop. Needs Sony 32 ms late at 24p, 23 at 30p, 7 at HD 50p/60p; about one freeze in 300 hours of 4K at one such delay an hour [CALC]. How late Sony really gets on the camera has not been measured. **In HD 60p it is far more likely: 9 of 25 simulated films with build 10 had a request within 1 ms of a set-up or in it (raw10 session). So raw_film_2 is not for HD 50p and 60p; its README says so.**
- **The guard** (`period()`, `grid()`, `too_late()`): Sony sets the frames up in a fixed time with the sensor, never too early, sometimes late. A look that finds a frame set up says "it was due before now". Each of the last 24 set-ups, carried on by the frame length, says the same of any other frame, and the earliest of these times (`due`) is the closest. Late frames only give later ones, so they change nothing as long as one of the 24 was on time. `due` lies after the true time by at most one step of the looks: 1.7 ms at 24p, 3.4 at 30p and 60p, up to 10 at 25p and 50p, where every look falls on the same moment of the frame.
- No mark later than due minus a third of a frame (13.9 ms at 24p, 11.1 at 30p, 5.6 at 60p); 20 ms at 25p and while the rate is not sure yet, 13 at 50p. No request before 12 set-ups are known, because the first ones may all have been late: a film starts 0.1 to 0.2 s later for that. The old limit stays as well. If the sensor starts again at another moment, up to 24 frames are left out.
- **It replaces the first form (29d17f3a / 4824cd03)**, which kept an interval lo..hi and began again after 4 late frames in a row. The raw10 session found that it then believed a single late set-up: requests within 2 ms of the next one in 4K when Sony was late 3 to 10 frames in a row. Their one-line cure (no request before 4 are known again) was safe but left out 2 to 4 % of the 4K frames at a jitter of 1.5 ms. The new form has nothing to begin again.
- Frame length: Sony's nominal rates that fit the measurement within 45 ms over all frames counted (773 real frames: 41,713 +- 13 us, nominal 41,708). 24 and 25 a second can be told apart after 27 to 50 frames; until then the shorter one tells when the next set-up comes and the longer one carries the old ones on.
- **Fast test, `t/raw4k/guard/guard.py` with `cam.c`:** the mod's own look() and hand() against a simulated Sony with its own clock, on the Mac: 1,000 films of 10 s in a few seconds, the same result every time. `python3 t/raw4k/guard/guard.py RAW_FILM.C OUT ["old" "new"]...` builds (raw_film_stubs.h beside the source); `OUT KIND FILMS SECONDS JITTER_MS HOLD_UPS ["4K 24p,HD 60p"]`, kinds 0 on time, 1 jitter, 2 single late frames, 3 busy for 3 to 10 frames in a row, 4 sensor starts again, 5 wandering clock, 6 = 1 + 3, 7 sensor starts again up to EARLY=0.5 of a frame too early. Sony may be late from the first frame on (LATER=1: only after half a second).
- Results [SIM], 400 films each, Sony late 3 to 10 frames in a row from the first frame on: nearest request 13.1 ms before a set-up at 24p, 9.2 at 30p, 2.6 at 60p, 5.4 at 50p, 1.5 at 25p (one of 400 films, while the rate was not sure yet); never in a set-up. 4.4 to 4.6 % of the 4K frames have no RAW then. On time: none left out in 4K. HD 50p loses up to 24 frames when the moment of the looks wanders across the set-up (about once in some minutes).
- **If the sensor starts again at another moment without a mark on our frames** [SIM, kinds 4 and 7, 300 films each, one restart per 100 frames]: later than expected: never close, up to 24 frames left out. Earlier: the first new set-up that is seen corrects the time at once; only the one frame that comes too early itself is unprotected, and no rule that looks back can know it. Next set-up up to 0.3 of a frame early: nothing close in 4K; up to 0.5: 2 near ones in about 900 restarts at 30p, none at 24p; up to 0.9: 28 and 41. In HD 60p from 0.5 on 64. No restart in the 1,005 real frames.
- look() goes over the frames twice, first those already set up. INFO.TXT: `timing prepared_late_us= over_5ms= set_up_late_us= known_from=` and `left_out=`; `tools/raw4k/filmlog.py` prints them. Also new: `refused_without_raw=` (frames that Sony refused although they carried no request) and `restarts_max=` (Sony's own counter 0x643548dc; it lies in the last page of the pool, reads only).
- **A trap, fixed:** Sony writes a frame's count first and clears +0x16c about 100 instructions later. A look in between took the frame for one that is set up already: no request for it, and the guard began again from a wrong time. Now such a frame is believed only when the next look still sees it so.
- Bench, group `timing` [SIM], nearest mark before a set-up: 8 % of the frames prepared up to a full frame late: 16.2 ms at 24p, 10.8 at 30p, 20.8 at 25p, 3.8 at 60p, 11.4 at 50p, 3 to 5 % of the frames left out, everything saved is right. Every 4th frame set up late and the next one prepared late: 22.1, 10.6, 22.8. Sony late 3 to 10 frames in a row, from the start on: 14.2, 10.7, 12.1, 3.7, 12.7. All 17 groups good (two expectations changed: the film starts 0.17 s later). Six versions broken on purpose all fail.
- The other session's tests with real threads: `t/raw10/safe/host10/late.sh BUILD 20`: 80 films, 5,344 late frames, no request too close (build 10: 13 in 2,677). `LATESONY=2 kinds.py`: 100 films, 11,108 late frames, several in a row: none in a set-up; none in 4K less than 2 ms before one, 1 in HD 60p less than 1 ms before (build 10 there: 11 in a set-up, 25 a little before it).
- **Build c723e1f4 / e113d56c in the virtual camera [VC, 28 Dec 23:30 to 23:45]:** 4K S35 24p in standby, three films: 73, 74, 74 frames, none lost, none left out, 84,388 + 85,544 + 85,544 pages all right. HD by the red button (second try; at the first the emulated clip hung as it does without the mod): clip whole (120 of 120 video, 185,760 of 185,760 sound samples), 158 RAW frames beside it, 1 lost, 44,240 of 44,240 pages right, card without a fault.
- **Copied frames, fixed in 83af0084 / c69a41a4 [VC, SIM, 29 Dec 00:00]:** that HD clip's log said `prepared_late_us=107428 over_5ms=162`, which was not true. While a clip records in HD, Sony keeps every frame in two further objects, with the same count, set up from the start, half a frame and one frame later (`t/raw4k/vc/watch0`, see also "HD keeps copies of frame objects" above). The guard took each for a set-up of its own: they can only say "later", so no request came too close on their account as long as the others were on time, but they filled the 24 places and the 12 that a film waits for, so the guard knew 8 real frames instead of 24. Fast test with copies (`COPIES=1`), Sony late in a row, 4K 24p: nearest request 4.9 ms before a set-up, now 13.5, the same as without copies. Now a count that is noted already is not noted again. New bench test `timing.test_copies`: with copies the log and the requests must be the same as without; the build before fails it. Whether the real camera makes such copies in 4K is not known; it no longer matters.
- The full set after that [SIM, 29 Dec 00:50]: 16 of 17 groups and seeds 1 to 3 good; random seed 4 failed, with the build before as well. It was the bench: its Sony could set a frame up 2 ms after it had begun to prepare it, before the old mark was cleared, and took that mark for a request. Now `setup()` waits until the frame is prepared. Seed 4 and eight new ones (21 to 28) good.
- **Final build 83af0084 / c69a41a4 in the virtual camera [VC, 29 Dec 11:34 to 12:01]:** 4K S35 24p in standby: 73 frames, none lost, 84,388 of 84,388 pages right. HD 60p by the red button, four tries: 165, 1,410, 86 and 262 RAW frames, lost 0, 1, 0, 0, result 0 every time; the card of the last try was read: 73,360 of 73,360 pages right, `over_5ms=0 prepared_late_us=4473` with `size_ok=752` (so the copies were there, and are no longer counted). The emulated clip hung at its end in all four, so no whole clip with this very build; the build one step before has one (23:45). The hang happens without the mod as well (cliprate.py, 28 Dec: off 2 of 2, on 3 of 4; since then on 8 of 9). Reading `rf_end`: result << 24, lost << 16, saved.
- Virtual camera [VC]: the build before the last changes (00a26a15) wrote an HD 60p clip by the red button whole (30 of 30 video, 1,440 of 1,440 sound samples) with 73 RAW frames beside it, 20,440 of 20,440 pages right, and in 4K S35 standby 73 + 73 frames, none lost, 84,388 of 84,388 pages right each. Build 4824cd03: HD 60p clip by the red button whole, 87 RAW frames beside it, 24,360 of 24,360 pages right; 47, 72 and 65 frames in 4K S35 (the emulator refused frames by itself, see below), every page right.
- Once the emulator's frame count skipped half a step (even to odd). Then no request ever fits and the rule "lost more than saved" ends the film after 1 to 2 s, all saved right (result 7). Same in build 10; never seen on the camera.
- Clips that hang at their end in the virtual camera (path stays 9): `t/raw4k/vc/cliprate.py CARD SNAPSHOT RUNS` films with the mod off and on in turn. 28 Dec: off 2 of 2 hung, on 3 of 4. It is the emulator, not the mod.
- Also new: Test length 3 min. **30p whole picture without a clip: 180 s, at least 51 of 98 slots free** [SIM, cards like the owner's]. Power Save Start Time must be 5 minutes or more for such a film.
- Lengths with the owner's cards, clip 60M [SIM]: S35 30p whole 38 to 44 s (100M: 28), 2:1 no limit (100M: 44), 2.4:1 no limit; S35 24p normal 4.3, 30p normal 2.6; full frame half size 24p 3.0, 30p 4.0; full frame normal 24p 1.0; HD 60p normal 45 s. The README says 25 to 40 s for 30p whole, because the other session's model of the cards gives less.

### A trap in the virtual camera: in 4K Super 35 it refuses frames by itself [VC, 28 Dec, 20:35]
- With the mod OFF and no RAW wanted: 18 of 1,712 frames got Sony's mark for a refusal (+0xe70 = 1, +0xe29 = 0), in twos: one object with the size words still 0, one half set up. With RAW Film on about 1 in 100 as well; three traced requests were complete, right, and 30 to 56 ms early. So a film that ends there with result 8 is no fault of the mod. None in HD. Likely reason: the emulated sensor runs slower than the frame clock, channels are still busy (other session, seen before in an emulator of the ILCE-7C, error 0x2206).
- `t/raw4k/vc/watch1 SECONDS` counts them from inside, `watch0 SECONDS` notes every change of the twelve objects to the microsecond (its busy loop keeps the refusals away), `t/raw4k/mktrace.py raw_film.c` makes a copy of the mod that writes the time of every request into INFO.TXT.
- On a real camera no normal moment is known at which this happens: Sony's restart counter stayed 0 on an ILCE-6400 in 4K 24p (other session).

### NEXT BUILD, second part: the film ends with the clip's last picture (dev/src/raw_film_m, d3697b2c / 66f2975d)
- **Sony's encoder counts the clip's pictures** [CODE, VC]: u32 at PA 0x04143554, 0x041523a4, 0x041611f4, one per channel. Encoder object = 0x64134788 + k * 0xee50 (inside a static object at 0x64134480, constructor 0x63a0bc94, so the same place in every camera with 4.04); at +0xedcc: encode_picture, rel_es, rel_pic, get_es, enc_a_pic, fmc_rx, bso_done, free, reset, overflow (names from the log function 0x639f4950). Starts at 0 with every clip; +0x24bc of the object becomes 1 with the last picture.
- **It stands still about 0.6 s after the stop press, the path word leaves 9 about 2 s later** (`t/raw4k/vc/encwatch.py`, two clean clips; most virtual clips hang at the start, condition 0xbd8, then a stop press is ignored).
- The mod: no new picture for more than 4 x the longest pause + 4 frames and 0.3 s = the clip is over: no more requests, and the clip's card is left to Sony alone until the path word changes (at most 10 s). In the middle of a clip turn() lets only one call of Sony's pass. If the count never moves, all is as in build 10. S&Q (only some of the frames) is covered by the longest pause.
- INFO.TXT gets the three counts at the film's first frame and at its end, and the frame at which the count stopped: enough to line the film up with the clip's sound.
- With both parts, clip 60M, cards like the owner's [SIM]: **S35 30p whole 38 to 44 s, 2:1 no limit (34 to 45 of 98 free), with a 100M clip 28 s.** 10 frames more than the clip at the end (30 to 50 before); closing a clip takes 0.11 to 0.26 s longer than alone. All 16 groups good.

### NEXT BUILD, first part: 200 MB more memory (dev/src/raw_film_m; not in the pack raw_film_2)
- **In all three real clips the second places of 0x36f (ad400000) and 0x371 (b9c00000), 100 MB each, were free,** before the film and at its end; also in the real standby lists of modes 05, 1f, 4d [CAM]. With them RAW Film has 448 instead of 248 MB.
- What the areas are [CODE, common/imola_common_state.cpp and _mem_mgr.cpp in the camera core]: Sony's video chip is called imola. ImolaInit takes 0x36d (encoder bin buffer, 60 MB) and, only for playing, 0x36e (decoder bin buffer, 200 MB, the one RAW Film uses already). ImolaCreateCh (639dc0fc, areas in 639e6158) takes per channel 0x36f frame buffer, 0x371 ES buffer, 0x370 multi buffer; a player's channel 0x372 and 0x373. Two callers: enc/imola_enc_ctrl.cpp (639f4860) and dec/imola_dec_ctrl.cpp (639ea44c).
- A second encoder channel is most likely the one for Proxy Recording (ENC_PROXY, CdSeqCtrlEncProxyIf). Then Sony's list shows the places in use and the mod takes 248 MB as before.
- The channel is opened with movie mode, not per clip: the serial numbers of 36f, 371, 370 are the same before and after two clips.
- Pressing Play while a film is still being saved: the player needs 0x36e, 0x372, 0x373, so it waits until the mod has given its memory back. That is so with build 10 already.
- Length with 448 MB, clip 60M, cards like the owner's [SIM]: S35 30p half size whole 33 to 36 s, 2:1 no limit (18 of 98 free), full frame half size 24p 3.0 s, 30p 4.0 s, S35 24p normal 4.1 s. All 16 test groups and 40 random sets (404 films) good.
- Why not in the first pack (other session, agreed): no RAW picture has ever been written there on the camera, it is the encoder's own area, and one new thing at a time. To do first: read the INFO.TXT of raw_film_2 in 24p, 30p and HD; press Play while saving in the virtual camera; leave turn() at once when b->drop is set.
### When Sony refuses a request (build 9 on) [CODE, SIM]
- **Byte +0xe70 of the frame object = 1 is the only sign of it.** Cleared by the next preparation, still readable after the object was given back. A refusal costs about 5 frames of the clip (the sensor starts again). At the 12th refusal without 21 good frames in between Sony's software stops the camera on purpose. Build 9 ends the film at the first mark (box: STOPPED ... BATTERY OUT); requests of which it saw nothing only count, 6 close together end the film too.
- What gets refused: a picture whose size is not the one Sony expects in this mode (Open Gate 3:2 in 4K 24p full frame), a request that appears between Sony's two looks. A request that appears after the second look and before the end of the set-up would crash the camera software (other session, t/raw10/safe/window2.py). The mod stays 5 ms and 30 % of a frame away from it. That distance must never be made smaller.
- Sony's own note of the picture size in every frame: +0x5e0 width, +0x5e4 height: 2016 x 1136, 1928 x 2176, 2512 x 2828, 3008 x 3392 (4K: the right half). Compared with the mod's table before the first request.
- The first request goes out alone, as a trial; its picture is thrown away.
- The lock object names the RAW picture that is being written: PA 0x043ab4ac + 0x28 x (byte PA 0x0468d490 & 1): +0xa = 2 from the first finished picture on, +0xc number, +0x10 address, written at the SET-UP. A picture is finished 1.0 to 1.2 frame times after its set-up [CAM].
- Held up exactly before the mark: an old picture could get into the film (1 of 160 forced cases). Build 10 looks at the clock once more after the mark (`doubt`).
### Files, cards, loader [CODE, VC]
- One long file per card, at most 512 MB, the last 4 KB are its text. An open file loses only its last block when the power goes. exFAT, 64 GB, fragmented: every page right (VC, build 10: 2 x 29 frames, 33,524 pages each, one call with four pieces; the same again with the final file 7723953e, 18:22; HD 60p clip by the red button with the RAW film beside it in one slot, 18:27: clip 90 of 90 pictures whole and decoded, RAW 1,170 frames, 327,600 of 327,600 pages right).
- One plain unfair lock per card in libInfraFsys (slot 2 = /dev/mmca = 2, slot 1 = /dev/mmcb = 3). Card full = 0x80010003. SetDirectFileArea: only two areas in the whole camera. GetFreeSpace is answered from memory. Sony's clip writes 4 MB at a time, every 0.53 s at 60M.
- Dial turned while saving: Sony's photo mode waits up to 10 s for the memory; build 10 gives it back within 1 s.
- ON again with the same code: the old copy goes on and its data is cleared, so OFF must never let go while a thread runs (dev/src/mod_common/mod_off_kept.h).
- The virtual camera has no RAW hardware: `t/raw4k/vc/fakew0` must run in it, else every picture is empty.
### Tools
`dev/src/raw_film*/test_raw_film_unicorn.py` (16 groups), `t/raw4k/real.py FOLDER mode fps picture format every seconds clip [seed]` (cards like the owner's; RATE1=95 = another card in slot 1), `t/raw4k/make_pack2.py BASE OUT MOD_FOLDER`, `t/raw4k/vc/film.py`, Mac tool `tools/rawvideo/rawfilm.py` (other session).

## Where it stood on 28 Dec, 14:15 (lengths and "never run" are out of date, the facts hold); older sections below are kept as they were written
### Proven on the real camera (RAW Test, owner's files of 28 Dec, `~/Desktop/rawtest`, read only) [CAM]
- **RAW pictures out of the 4K movie mode: five of five good** (Super 35 4K 24p, sensor mode 0x4d, standby, kinds 2, 1, 4, 3, 0). Stored 4352 x 2176, the two halves share 488 pixels, joined 3864 x 2176, as calculated. Test 0005 stopped after two pictures (error 11, not looked into).
- **Cards of the owner:** slot 1 79 to 81 MB/s, slot 2 72, both at once 152. 6 to 15 ms more per file.
- **Sony's memory lists in movie standby** (modes 05, 1f, 4d; t/raw4k/real/lists): used 36b @81000000 20 MB, 370 @82400000 6, 2bc or 321 @87000000 240, 36d @96000000 60, 36f @a7000000 100, 371 @b3800000 100. The virtual camera shows the same division.
- The Mac reads kinds 0, 2 (LibRaw too), 1 and 4 (tools/rawvideo/half.py, format: notes/raw10/half_size_format.md). Kind 1 = 10 bit with a curve, packing error 5.1 against a sensor noise of 35 (14-bit scale). Kind 3 is not usable (12 bit, twice the size Sony's table says).
### RAW Film (dev/src/raw_film, 17388 bytes, no hook, no changed code or register)
- Red button = Sony's clip and the RAW film together. Defaults: kind 1, whole picture, both cards. **Half size is one chain from the first line down: lines may only be left out BELOW the picture (offset 0).**
- **How long, owner's cards, clip running** [SIM, with the measured card times]: Super 35 24p half size whole **no limit**, 30p half size whole 15 to 25 s, 30p half size 2.4:1 no limit; Super 35 normal format 1 to 3 s; full frame 4K (6K wide) half size 1.3 to 1.5 s; HD full frame no limit.
- Memory: only 0x36e (200 MB @99c00000) + one 0x5056e (48 MB @84000000) = 248 MB, taken after the clip runs, given back after the film. Only if 0x96000000 is in use (= the area is divided for movies) and only places Sony's list shows as free. The second places of 36f and 371 stay untouched until a real clip's list proves they are unused; INFO.TXT stores Sony's list before and at the end.
- INFO.TXT also has `sony first_count= count_step=`, `late= wiped= odd= look_ms_max=`, per card `files= kbytes= ms= ms_max=`.
### Facts for every mod
- **The path word stays 8 (movie) while the menu is open**, and no condition of Sony's list changes with the menu. A mod that waits for the live picture has to ask Sony's view status word: pointer in viewUnified2 at 0x14c54c88 (reference base), word & 0x28d040f2 or bytes +0x11, +0x20, +0x23 (as in button_keys). RAW Film uses it for its test film since 14:43; RAW Test does not (switched ON in movie mode it starts in the menu and ends with error 11 when the menu closes).
- **Sony's kernel wakes sleepers only on its 10 ms clock** (/proc/timer_list: resolution 10000000 ns). nanosleep(1 ms) really takes 10 to 20 ms. clock_gettime itself is exact. The first build looked every ms on paper and would have saved nothing: the test bench had the wrong clock.
- **Priorities (round robin):** UI thread 1, and every thread a mod starts inherits that lowest level; object layer 6 to 9; camera core 69 to 159; clip recorder XAVCRegisterAVI 89, HddDcfMMgr 90, XAVCFileCreator 91, XAVCMux 92, AVCodec 117, XAVCWriter 118, MovieRecorder 121. RAW Film raises itself to 60 while it films (syscalls 157, 155, 156) and goes back.
- **Sony's own frame count: u32 at frame object +0x1a0** (24 bits, steps of 2 in modes 05 and 1f). The film numbers its frames by it.
- Order inside the preparation 0x639345d8 (about 1100 instructions, t/raw4k/order.py): mode (31), count +0x1a0 (200), +0x16c = 0 (296), request fields +0xe28..+0xe34 cleared (1039 to 1044), end (1097). No field says "finished". So: request after the count is new AND 0.2 ms later the fields are still empty; check again after writing.
- A request written exactly between Sony's two looks (0x6393ca3a and 0x6393cb48) is refused with 0x2406 and the hardware's address register gets 0. RAW Film stays 5 ms and 30 % of a frame away from the set-up.
- HD keeps copies of frame objects (0x63d41d30 copies the request fields too). A copy never reaches the RAW set-up (t/raw4k/vc/passes.py: 20 frames, 20 set-ups, 40 copies).
- **Clip start and stop (t/raw4k/vc/timeline.py):** the path word 0x04339e28 goes to 9 with the button and back to 8 only when the clip is closed on the card, about 1 s after the stop at best. isMovieRecording() says "yes" just as long. Sony's conditions (bitmap behind libMWF + 0x41cb4): 0x3 and 0xb18 = recording, 0xbd8 = the start is still being worked on.
- **The virtual camera's recorder hangs at random after the stop, without any mod too** (screen STBY, path stays 9 for good): other session 3 of 4 clips, here with RAW Film off 3 of 8. The emulated encoder reports its last picture every time (CODEC_REPORT); afterwards AVCodec and XAVCWriter wait for more, probably the end of the sound. With RAW Film on they stick in the same two places (t/raw4k/vc/hang.py, stacks.py, stackdiff.py). A hang there says nothing about a mod.
- **The virtual camera cannot record 4K Super 35 at all:** the start of the clip never completes (condition 0xbd8 stays on, counter 0:00), with RAW Film off as well (t/raw4k/vc/startonly.py). The RAW film ran beside it for 42 s, 0 frames lost, one file per 7 frames; only the end of such a clip could not be tested there. Super 35 in the virtual camera: `film.py s35:ret+down+ret+down+ret+up+ret`, never `live` afterwards.
- mcmn_dmm_alloc and mcmn_dmm_free share one lock (mcmn_list_lock), alloc holds it for up to 10 s. The release itself is only a message to Sony's manager (0xa7a4 in libInfraMediaCommon, number of the memory).

## Superseded: where it stood on 28 Dec, 11:35
- **Best route to a film we can already read: Super 35 4K in Sony's normal compressed RAW (kind 2), on BOTH cards.** 24p at 2:1 (3840 x 1920) 200 MB/s, 24p at 2.39:1 168, 30p at 2.39:1 209, against about 216 for both cards together [CALC; card speeds OTHERS, photo bursts].
- **Second route: the half-size format (kind 1), whole height, slot 1 alone:** 114 MB/s at 24p, 142 at 30p, against about 148 [CALC, OTHERS]. Needs a decoder, which needs real files. How 4 bits per pixel look is unknown.
- Full frame is really 6K (6208 x 3392): seconds only.
- **Film: write the request into each prepared frame object** (section "28 Dec, 11:35", the corrected lines): RAW and the normal picture together, any kind, no code in the core. **Single pictures:** Sony's own service request (RAW Test).
- **Memory: the whole 1 GB RAW area is empty in 4K standby** (Sony's own list, virtual camera).
- **Memory: only through Sony's memory manager.** Never 0x80000000..0x80ffffff (belongs to others), never by processor access. The drafts below that say "write to 0x80000000" are out of date.
- **Card: Sony's own function Fsys_WriteDirectFile saves straight from that memory**; Sony's own test program even writes both slots at once.
- **First test mod: `dev/src/raw_test`** (RAW Test): one picture of each kind plus the real card speed. In the pack `~/a7iii-mods/experimental/tests_1228`. Tested in simulators only.

## Short answer so far (27 Dec, 19:57; sizes corrected further down)
- **19:57, the best route: the chip has a RAW compressor kind of HALF a byte per pixel ("ENC4", type 1 and type 4)** [CODE, found by both sessions separately; the other one also ran Sony's sizing routine]. Full 16:9: 4K 24p (3936 x 2160) = **101.9 MB/s**, 4K 30p (4096 x 2160) = **132.6 MB/s** [CALC]. Both are under slot 1's 148 MB/s [OTHERS, photo bursts, V90 card]. 2.40:1 = 77 and 105 MB/s. The 1 GB area holds about 215 whole pictures, 9 s, without any card.
- Sony's photo code picks this kind for some photo modes (0x639186a4), so it is used on this body [CODE, theirs].
- **Not known: how ENC4 is packed (no decoder exists), and how good 4 bits per pixel look.** Fallback = type 2, the normal compressed RAW everyone can read, on two cards (next lines).
- **4K 24p fits inside the camera on paper, if both memory cards are written at the same time.** 3936 x 2160 at 1 byte per pixel, 23.976/s = 204 MB/s. Cards in this body: 148 MB/s (slot 1, V90) + 68 MB/s (slot 2) = 216 [CALC + OTHERS]. The idle 1 GB RAW area is a buffer: 20 MB/s too slow still gives 50 s.
- **4K 30p:** 2.40:1 (4096 x 1706) = 209 MB/s fits the same way; 16:9 (4096 x 2160) = 265 MB/s only for clips of about 20 s.
- Slot 1 alone: 4K 24p in 2.40:1 (155 MB/s) for about 2.5 minutes, 16:9 about 18 s.
- All numbers assume that writing a film reaches the speeds measured with photo bursts [OPEN].

## The way
4K standby (Sony does not record) -> main chip, write channel W0 with its RAW compressor, once per picture half -> ring in the idle RAW area at 0x80000000 (1008 MB, about 107 whole pictures) -> only the visible lines go to the cards -> each card's writer takes the next piece when it is free -> a Mac tool joins both cards into CinemaDNG.

## Settled by the other session [CODE, theirs]
- W0 (0xF3002380 and 0xF3102380) with its own compressor (0xF3010400 and 0xF3110400) exists and is set up by Sony in BOTH halves.
- Sony's own `SetRawOut` (0x6377a428, slot 17 of every controller, 4K included) uses W0 and takes a memory address. Sony uses it for every photo.
- 4K 24p reaches the main chip as 2 x 3936 bytes x 2376 lines (2 x 1968 px, 16 bit), 4K 30p as 2 x 4096 bytes x 2376 lines, also in standby [virtual camera].

## To do, in this order
1. Does `SetRawOut` work with the 4K controller (SplitEE, two halves)? Run it in the simulator, read the W0 registers of both halves. Which compressor kinds (encType 1 to 5) exist, and is one smaller than 1 byte per pixel?
2. Ring: how does Sony move W0 to the next address every picture (stills do it per shot)?
3. Cards: Sony's routine for writing straight from memory (`CameraOnDemandSaver`, `fsys_write_phys_direct`), both slots at once.
4. Memory load with W0 on: Nolan needed a higher bus priority on the ZV-E10.
5. First camera test (owner's decision): ONE 4K picture into the idle area, saved as a file. Then ten, then a ring.

## Read by me, 19:52 to 19:57 [CODE]
- `SetRawOut` 0x6377a428(controller, image, ...): width and height come from the pipeline object; image +0x60 = kind (forced to 1 or 4 when compressed), +0x68..+0x78 = notes for the decoder. Then 0x63ccd1a8 (transfer set-up) and 0x6377d870 (writes it to the channel in controller +0x2c = W0).
- 0x63ccd1a8(channel, image address block, kind, width, first pixel, pitch, lines, skipped lines, out): turns pixels into bytes with 0x63ccd17c, then 0x6377d768 fills the loops. **It has a "skipped lines" and a line count argument, so storing only the visible lines looks possible in hardware.** It refuses a buffer that is too small.
- Bytes per line, 0x63ccd17c: kind 0 = 2 per px, 1 = 0.5, 2 = 1, 3 = 0.75, 4 = 0.5.
- RdcW0 set-up 0x6377dd64: kind 1 = compressor mode 2 with a curve of four points (0x0c000400, 0x3ffc1800, 0x14000800, 0x2fff2000); kind 4 = the same mode with the curve values 0; kind 2 and 5 = mode 1 with 0x0c8007d0, 0x1c200fa0, 0x1fa41644, 0x2f2b2742 (first point 2000, like the curve in ARW files, so probably normal compressed RAW); kind 3 = mode 3.
- From the other session: the frame set-up 0x63ccb4f4 takes a RAW output (W0) and the normal picture (W1) in one call; the 4K pair function 0x6377c1b0 passes one RAW output per half; class CamCore::SplitRdcImage; slot 16 (0x63ccae1c) claims W0 alone, then calls SetRawOut.

## Next steps, exact
1. Virtual camera, 4K 24p standby: call Sony's own set-up for W0 on both halves with addresses in 0x80000000.., kind 1, then read 0xF3002380.., 0xF3102380.., 0xF3010400.., 0xF3110400... Shows only that the set-up is accepted, not a picture.
2. Card: find Sony's write from memory (CameraOnDemandSaver), its largest piece, and whether both slots can run at once.
3. ENC4 decoder: needs ONE still scene stored twice, kind 1 and kind 2 (or 0), from the real camera. Plan that test, one picture only.
4. If ENC4 looks bad: kind 2 on two cards.
Usage limit was 97 % at 19:55, reset 23:00 local. Disk 6.8 GB free (a virtual camera needs about 1 GB).

## 27 Dec 23:10: Sony's own one-frame RAW request, and where it lives in memory [CODE, addresses worked out by me]
- **Request record: VA 0x640E4EF8 (PA 0x040E4EF8), static.** +0x18 picture wanted, **+0x1a RAW wanted**, +0x1e u16 memory number, +0x20 address, +0x24 size, +0x60 compressor kind (byte). Read once per frame by 0x639345d8 (movie and live view), through the frame arguments 0x64356128 (+0x54 = pointer to the record; second set at 0x6435606C).
- Condition: lock byte must be 0, and [[args+8]+0x1464] not 0 (0x63d416fa; meaning open).
- **Lock object: VA 0x643AB4AC + 0x28 x (byte at 0x6468D490).** +0xa: 0 = free, 1 = taken by a frame, 2 = finished (0x63adfe20 after a RAW, 0x63adfde0 after a picture); +8 / +9 = done flags; +0xc.. = memory number, address, width, height of the result.
- Sony's own start (0x63adfc5c) gets memory number 0x347 or 0x166, writes address and size into the record, sets +0x1a, frees the lock. Sony's stop (0x63adfce8) clears record +0x15 +0x17 +0x18 +0x1a +0x1c +0x60 and the lock.
- So a mod needs only a few RAM words, no register: write address, size and kind, set +0x1a; lock goes 1 (frame took it), then 2 (picture is in memory).
- All 4 virtual camera places are marked taken (focus, calm, looks, expo; 24 and 26 Dec) but NO emulator runs; their folders hold 4.1 GB. Not ours to free: ask the owner.
- **The request drops the normal picture of that frame** [CODE 0x63935416..26]: when picture or RAW is wanted, frame context +0x5c0 (normal picture out, W1) and +0x304 are set to 0. Fine for ONE test picture (live view skips one frame), wrong for a film.
- **For a film use Sony's other way, "DualRec" (a photo while a movie records):** frame context +0xbc = {u16 memory number (0xFFFF = none), +2 count, +8 address, +0xc size}; kind 1 (half a byte) by default, 2 when a settings byte +0x1d is 1; the normal picture stays on (nothing clears +0x5c0) [CODE 0x6393ca5a, 0x6393cb3e]. It is filled from block 6 of the DualRec manager (0x639325dc) for frame types 0x139 / 0x145 at 0x63945ce6 (HD) and 0x63947940 (4K). OPEN: how a mod fills it for every frame. Other option: the request above with the two store instructions at 0x63935422 and 0x63935426 disabled (code change in RAM, needs care with the instruction cache).
- End of the frame set-up: 0x6393d318 -> 0x6393c43c (notes the RAW result); finished: 0x6393c4aa -> 0x63adfe20 (lock = 2).
- Tools: t/raw4k/d.sh ADDR:N (disassembly), fields.py LO HI offsets (who touches a field), fstart.py ADDR (function start and callers).

### One-picture test, draft of what the mod does (nothing built yet)
4K 24p standby, tripod, still scene. Check: record +0x18/+0x1a = 0, lock +0xa = 0, pointer 0x6435617C = 0x640E4EF8, the RAW area idle (no write channel points at it). Write kind 2, address 0x80000000 + margin, size 3936 x 2376; +0x1a = 1; wait for lock 1 -> set +0x1a = 0; wait for lock 2 (limit 0.5 s) -> free the lock, copy the picture to the card slowly with the normal file routine. Then the same with kind 1. Any wait too long = put everything back and stop. Two files, one scene: enough to check the picture and to work out how kind 1 is packed.
- **Checked against the saved memory of the virtual camera (t/fixes/core_base.npy, 24 Dec, live view, starts at PA 0x03000000; reader t/raw4k/mem.py):** frame arguments +0x54 = 0x640E4EF8 (request record, as worked out) and +0x58 = 0x643AB4AC (lock object); lock free, request empty; the permission field [+8]+0x1464 = 0x640C93A0, not 0, so **a RAW request would be taken there**. [SAVED MEMORY]
- Card: libObj 0x18693c hands physical memory to the card library: mcmn_buf_SetDirectFileArea(total, 0x8000, blocks[{physical, length}], n, &buffer, &length) (PLT 0x1057ac = camera address 0x063C57AC), then Fsys_Write(handle, buffer, length) (0x10325c = 0x063C325C), then mcmn_buf_ClearDirectFileArea (0x100248 = 0x063C0248). So a mod in im.elf can write straight from the RAW memory without copying. [CODE; speed not measured]

## 27 Dec 23:40: Sony's code sets up the RAW output by itself when asked [SIMULATED on saved memory, photo live view]
t/raw4k/raw1.py (Unicorn, Sony's 4.04 core code, saved memory of the virtual camera in PHOTO live view) runs one whole frame twice: normal, and with the request record filled in (+0x1e memory number, +0x20 address 0x80000000, +0x24 size, +0x60 kind 2, +0x1a = 1). No register is written by us. With the request Sony's code:
- takes it (lock 0 -> 1) and sets write channel W0 0xF3002380: address 0x80000000, 2016 bytes a line, 802 lines;
- sets the W0 compressor with its curve (0xF3010400.., 0xF3010414 = 0xC55D ...);
- **sets the memory priority 0xF2804114 = 0x40000470 itself** (the value the ZV-E10 project had to write by hand);
- leaves W1 (0xF3002400, the normal picture) out for that frame, as read in the code.
Not shown: 4K movie mode (the saved memory is photo live view), a real picture, more than one frame.
Tools: t/raw4k/sim.py (simulator), frame.py (one frame), raw1.py KIND (comparison).

## 27 Dec, about 23:05: the same in a 4K MOVIE frame [SIMULATED: Sony's 4K frame function 0x639475f8 + controller 0x6377c334, saved memory of photo live view, sensor mode forced to 0x13]
t/raw4k/raw4k_sim.py. No error, controller returns 0:
- request (way B), kind 1 and 4: W0 half A address X, half B address X + (line of A), both with the right gap; compressor on in both halves; memory priority 0xF2804114 set by Sony; normal picture (W1) OFF for that frame.
- **"photo during a movie" block (way A, ctx+0xbc = {number, 1, address, size}, kind 1 by default): W0 RAW in both halves AND the normal 4K picture W1 (2 x 4096 bytes x 2376 lines) in the same frame.** This is the way to go for a film.
- **CORRECTION: the RAW is taken BEFORE Sony's scaler, so it is larger than 4K.** W0 got 2752 + 2720 = 5472 pixels x 2828 lines while W1 got 4096 x 2376. My rates above (3936 / 4096 x 2160) are for the scaled picture and are WRONG for W0. Real RAW sizes per mode: see next entry.

## 27 Dec, about 23:12: real RAW sizes, rates, and how a mod hands over memory [SIMULATED + CODE]
**RAW size per 4K mode (t/raw4k/geom.py; two halves side by side, they overlap in the middle, so the useful width is smaller):**
| sensor mode | RAW stored | front end sends | normal picture | what it is |
|---|---|---|---|---|
| 0x1f, 0x89 | 6208 x 3392 | 6080 x 3437 | 3936 x 2376 | 4K 24p/25p full frame (6K read-out) |
| 0x13 | 5472 x 2828 | 5056 x 2855 | 4096 x 2376 | 4K 30p (1.2x crop) |
| 0x4c, 0x4d | 4352 x 2176 | 3904 x 2219 | 4160 x 2160 | 4K Super 35 / APS-C [my reading of the sizes] |
| 0x46, 0x59 | 2496 x 1136, 2432 x 1096 | ? | 2320 x 1124, 2240 x 1080 | small modes |
**Rates [CALCULATED] (kind 1 = half a byte per pixel, quality unknown; kind 2 = one byte, Sony's normal compressed RAW). Cards: slot 1 about 148 MB/s (V90), both 216 (others' measurements); buffer 1008 MB:**
| mode | kind 1 | kind 2 |
|---|---|---|
| Super 35 4K 24p | 114 MB/s: slot 1 alone keeps up | 227: 13 s on slot 1, 91 s on both |
| Super 35 4K 30p | 142: slot 1 just keeps up, no reserve | 284: 7 s / 15 s |
| 4K 30p mode (5.5K wide) at 30p | 232: 12 s / 63 s | 464: 3 s / 4 s |
| full frame 24p (6K wide) | 252: 10 s / 28 s | 505: 3 s |
**Hand-over (way A):** frame objects = pool at VA 0x643496B0 {free list, 12 objects, number free}; objects at 0x643496BC + i x 0xEB8; in use = first word 0x646BDC10. Block at +0xBC: {u16 number (anything but 0xFFFF), u8 count = 1, u8 owned = 0, .., +8 address, +0xC size}. Works when written before the preparation, after it, or after step 0 (late.py). At the end of the frame Sony sets the number back to 0xFFFF and calls NO memory release because "owned" is 0 (post.py). So "number is 0xFFFF again" = this picture is finished.

## 27 Dec, about 23:18: all RAW kinds are set up completely in 4K, both halves [SIMULATED, t/raw4k/kinds.py, kinds2.py]
Selector 0xF301000C / 0xF311000C: 0 = uncompressed 16 bit, 1 = normal cRAW (block +0x400), **2 = half size "ENC4" (block +0x500: curve 0x0c000400 0x3ffc1800 0x14000800 0x2fff2000 for kind 1, straight for kind 4; size word = (pixels/4 - 1) << 16 | lines - 1)**, 3 = 6 bit "ENC6" (block +0x600: (pixels/16 - 1) << 16 | lines - 1, so 12 bytes per 16 pixels).
Bytes a line per half in 4K 24p (3104 pixels a half): 6208 / 1552 / 3104 / 2328 for kinds 0 / 1 / 2 / 3. No error in any of them.

## 27 Dec, about 23:30: the clean way to ask for one picture, and to get memory for it [CODE, SIMULATED where said]
- Sony's camera core has a service command for this: event 0x50 = take one RAW of the live picture, parameter = kind 0..5 (handler 0x63d8e7ac: record +0x60 = kind, +0x16 = 1; stop 0x63d8e7c4: +0x17 = 1); event 0x51 = a normal picture. The command's own start (0x63adfc5c) reserves unit 0x347 (48 MB at 0x0A000000 / 0x0D000000) and waits FOREVER if that memory is taken: not used by us in movie mode. We fill in address, size, number and set +0x1a ourselves.
- The frame job for HD and 4K movies is built by 0x63933290: prepare 0x639345d8 (reads the request), frame function, end 0x639354fc. So the request is read in 4K standby too.
- After the picture: lock object +0xa = 2, +9 = 1, and Sony's own note of the size at +0x14: width, height, width, height, visible width, visible height, 0, 0, left, top. 4K 24p: 6208 3392 6208 3392 6196 3388 0 0 6 2. The "message" 0xF007 is only an entry in Sony's event log (0x6396a2dc). No memory call for our number at the end of the frame [SIMULATED, post2.py].
- **CORRECTION: the RAW area 0x80000000 is not simply free.** Memory table (t/raw4k/dmm.py, dmm2.py, dmm3.py AREA DEPTH): the first 16 MB belong to unit 0x289 and piece 0x19; 0x81000000..0x99000000 = photo RAW slots (units 0x5056e 48 MB, 0x50505 24 MB, 0x50504 12 MB) but also units 0x36b, 0x370, 0x393, 0x14b, 0x14c, 0x3c4, 0x3c6, 0x2bc, 0x321, 0x336, 0x342, 0x384, 0x385, 0x388, 0x2bf, 0x3a3; above it units 0x36d..0x373, 0x3a4. Whoever is open at the time owns it.
- **So a mod reserves its memory through Sony's manager, from im.elf:** libInfraMediaCommon `mcmn_dmm_alloc(unit, 0, &handle)` (waits 10 s at most, then an error), `mcmn_dmm_getextent(handle, 0, {address, size})`, `mcmn_dmm_getunithandle(handle)` = the memory number, `mcmn_dmm_free(handle)`. Jump table entries in libObj: 0x106244, 0x105068, -, 0x100ac8 -> camera 0x063C6244, 0x063C5068, 0x063C0AC8. Sony calls them so at libObj 0x1883c4.
- Live list of all reserved memory, plain text: `/proc/udm/dmm_units` (handle, type, status, alloc, open, rdv, serial, relation, address, size, extent).

## 28 Dec, 11:20: saving straight from memory, the lock in detail, and the test mod [CODE, SIMULATED where said]
- **Lock object, corrected:** Sony's "RAW finished" (0x63adfe20) sets +0xa = 2, **+0 = 1** and +9 = 1; "picture finished" (0x63adfde0) +0xa = 2, +0 = 1, +8 = 1. Start (0x63adfc5c) clears +0xa, +8, +9, +0. Stop (0x63adfce8) clears lock +0xa, +8, +9 and record +0x15, +0x17, +0x18, +0x1a, +0x60, +0x1c. +0xFF in +8 or +9 = memory not obtained. A mod that takes one picture does the same.
- **Direct save:** `int Fsys_WriteDirectFile(path, FSYSTIME *, bytes, {address, size} list[], count)`, libInfraFsys.so 0x1cd2d, camera address 0x04C6CD2D (reference base 0x04C50000), 0 = done. This is what saves Sony's photos: opens (mode 6), mcmn_buf_SetDirectFileArea, Fsys_Write, time and exact size, closes. The card controller reads the memory itself.
  - Rules: sum of the pieces - 0x1000 < bytes <= sum; at most 8 pieces; at most 0x20000000 bytes in one call; two direct areas can exist at once (one per slot); that card is locked meanwhile. Path "X:/NAME" or "/dev/mmcb/NAME" (mmcb = slot 1, mmca = slot 2).
  - FSYSTIME = 11 x u16: 0, time, date, time, date, 0xffff, 0, 0xffff, 0, 0xffff, time (FAT form).
  - libObj does not import it: the mod needs a third library in its relocation list (libInfraFsys.so, in reference_layout_ilce7m3.txt).
- **Sony's own test commands in libInfraFsys.so:** IFSYS_WriteDirect 0x16658, _Repeat 0x160b4, **IFSYS_WriteDirect_2slot 0x14aac: two threads write 36.7 MB files to both slots at the same time**, mostly from 0xBA000000 / 0xBCA00000. Speed not known.
- For a film: open once, then per group of frames SetDirectFileArea 0x063C57AC, Fsys_Write 0x063C325C, ClearDirectFileArea 0x063C0248. Not tried.
- **mcmn_dmm_alloc** waits at most 10 s (then 0x80000005) and holds a library-wide lock while it waits: other parts of the camera program that ask for memory wait too. So: ask only for units that are normally free, never in a loop.
- **No processor access to memory at 0x80000000 and above:** nothing shows that it works from im.elf, and a failed access would crash the camera program.
- Simulator, whole 4K movie frame with a request: ends normally after the last step, no errors (t/raw4k/stages.py). Way A: only shown up to the second step (the simulator lacks a part that every normal frame needs too).

### RAW Test (dev/src/raw_test, build/RawTest.mod)
Takes one picture of each kind (2, 1, 4, 3, 0) in movie standby, once per movie mode, saves each as a file, then measures slot 1, slot 2 and both at once. Tests:
- `test_raw_test_unicorn.py` (parts normal, cards, memory, core, stop, refuse, random): simulated camera, every fault; only the request record and the lock may be written to.
- `test_with_sony.py`: the pictures are taken by Sony's real frame code; every kind in all seven 4K modes fits exactly into the reserved memory and the saved file.
- `test_loader.py`: real loader, three libraries.
Not shown by any test: a real picture, card speed, whether the 48 MB can be reserved in 4K standby, how good the half-size format looks.

## 28 Dec, 11:35: which pictures a Mac can read, and what fits on the cards [CODE, SIMULATED, CALC where said]
- **Kind 2 is Sony's ARW compression.** Its curve registers unpack to the knees 2000, 3200, 5700, 8100 and the start values 4000, 7200, 10050, 12075. Those are exactly the numbers that follow from the published ARW curve (slope 2, 1, 1/2 ... per stretch) [CODE + CALC]. So `craw2_codes` in our Mac code should read it. Assumed, not shown: that the 16-byte blocks are packed as in an ARW file.
- **Kind 1 (half size):** its four words read as curve points (1024, 2048), (3072, 5120), (6144, 8192), (16380, 12287) [MY READING, not proven]. The packing of the 4-bit codes is unknown. Needs one still scene saved in kinds 1 and 2: that is what RAW Test does. Fallback idea: let the chip read the picture back itself (it can take kind 1 as input), not looked into.
- **CORRECTION, 11:45: the other session's strip is right, mine was too small.** Sony's own size note in the virtual camera (whole firmware): joined RAW 6024 x 3392 in mode 0x1f, 3864 x 2176 in 0x4d; visible part 6000 x 3376 and exactly 3840 x 2160, both starting at (12, 8). So the strips are 184 and 488 columns.
- **Halves and the strip both of them contain [SIMULATED: what the front end sends minus what is stored; the other session reads slightly different strips out of the registers]:**

| sensor mode | halves | strip (mine) | strip (other session, register +0x980) | useful width |
|---|---|---|---|---|
| 0x1f, 4K 24p full frame | 3104 + 3104 | 128 | 184 | about 6024 to 6080 |
| 0x13, 4K 30p | 2752 + 2720 | 416 | 448 | about 5024 to 5056 |
| 0x4c, 0x4d, Super 35 | 2176 + 2176 | 448 | 488 | about 3864 to 3904 |

  A real picture decides. The Mac tool searches for the strip itself, so both answers work.
- **Rates, Super 35 [CALC], kind 2, both halves stored whole (4352 pixels a line), MB/s:** whole height 2176: 227 at 24p, 284 at 30p. 2:1 (1920 lines): 200 and 250. 2.39:1 (1606 lines): 168 and 209. One card (148) is not enough for any of them. Saving only the wanted lines is easy (pieces of memory), leaving out the doubled columns is not (every line would be its own piece; at most 8 pieces per call).
- HD RAW (2016 x 1136, kind 2): 55 MB/s at 24p, 137 at 60p, slot 1 alone. The other session works on it.
- **Mac tool `tools/raw4k/rawtest.py`** reads RAW Test's files: decodes kinds 2 and 0, finds the strip, joins the halves, writes PNG and DNG, prints the card speeds and which films they allow. Its test makes files with a known picture in modes 0x4c, 0x13, 0x1f, 0x46 and compares every pixel.
- **Film, idea for the ring:** a unit gives 48 MB at a time, 6 places at most. Super 35 kind 2 is 9.5 MB a frame, so 5 frames fit in a piece. How many pieces are free in 4K standby decides how long a slow card moment may last. RAW Test writes that list to the card (`RTnnnnTA.TXT`).

## 28 Dec, 11:35 to 11:50: how a film gets a RAW block into EVERY frame [CODE, SIMULATED where said; timing from the other session's virtual camera]
- **CORRECTED 28 Dec, 11:45. I had written here that an ordinary thread is always too late. That was wrong:** the set-up 0.25 ms after a preparation belongs to the frame BEFORE. Matched by address (other session's recording time_raws35.pkl, analysed again by me): the same object goes from prepared to RAW set-up in 67.2 to 69.8 ms, one whole frame period, in 12 of 12 frames (4K) and 7 of 7 (HD). Virtual camera, whose 4K frame takes 68 ms instead of 41.7. OPEN: is the one-frame distance Sony's design (the other session reads the scheduler) or the virtual camera's slowness?
- **So the simple way is the first choice (found by the other session, repeated by me in t/raw4k/late_e29.py, modes 0x4c, 0x1f, 0x13):** after Sony's preparation write into the frame object +0xe2a number, +0xe2c address, +0xe30 size, +0xe34 kind (0 to 4), and last +0xe29 = 1. RAW comes out in both halves, the normal picture stays on (+0x5c0 = 1), no pointer changed, no service switch needed. Sony's lock object reports "RAW finished" for each frame (their observation).
  - "Prepared, not set up yet" as a thread sees it: first word 0x646BDC10 and u32 +0x16c == 0; after the set-up +0x16c / +0x170 = RAW width and height (their observation).
  - Written before the preparation: wiped. Written between Sony's looks at +0xe29 (0x6393ca3a and 0x6393cb48): refused with 0x2406 and W0's address register gets 0, the same danger as below. After them: no RAW, no harm. So the thread must write early in the window, and skip the frame when it comes late (it knows from the clock when it last looked).
  - The size must cover the whole picture, else 0x2406 and that frame is lost; the camera goes on (their observation).
- The hook further down stays as plan B, in case the real camera's window is too short.
- **Filling free objects ahead cannot work either:** every object goes through 0x63935480 when it is taken (0x639355b8), and that sets all its blocks to "none" (0x63ce0caa on +0x1c .. +0x10c). The free list is last in, first out.
- **Writing at the wrong moment is dangerous** [SIMULATED, t/raw4k/torn.py]: Sony looks at the block twice (0x6393ca5a copies address and size, 0x6393cb3e switches the output on). A block that appears in between gives a RAW image made of old stack contents: Sony refuses it (0x2406, "Extent count must be 1 or 2" or "out > memsize"), but W0's address register has already been written with 0. After the second look: no RAW, no harm.
- **So the block has to be written by code that runs inside the camera core, in the frame job itself.** Two pointers in the core's offset table (base 0x647538b4) are enough, no code byte is changed:
  - **0x6475d8c0 = preparation 0x639345d8|1**, loaded only at 0x639334a4 (job builder 0x63933290, which stores it in the job at +0x34);
  - **0x6475dc54 = end of frame 0x639354fc|1**, loaded only at 0x639334b0 (stored at +0x48).
  Our preparation calls Sony's, then writes address, size and last the number word (0x00010701) for the next free slot. Our end marks the slot "finished", then calls Sony's (which would give the memory back at this point if it were its own, so the hardware is done with it).
  - Callers of the job builder: 0x63933556, 0x639335aa, 0x639335d4, 0x63933c62. OPEN: is a job built for every frame or once per mode? If once, the new pointer only counts after the next mode change.
- **Normal format (kind 2) in way A: byte 0x6433aa5d = 1.** It is byte +0x1d of Sony's service switches (object 0x6433aa40, 48 bytes, all 0; table of pointers to them at 0x64707558). The only reader is 0x6393ca70 [CODE: all 17 places that load the object, t/raw4k/sw1d.py].
- **Precedent for our own code in the core:** Film Sims 3D (nolan2628) runs a routine at PA 0x04864000 through changed vtable pointers; its author ran it on a real A7 III. Empty memory: PA 0x0475f000 to 0x048c6000 (virtual camera; boot fill 0xAAAAAAAA with a few flipped bits on the real one, from 0x0481c000 on). Film Sims 3D uses 0x04860000 to 0x04867fff and checks 0x04850000 to 0x04878000: ours must stay outside, planned PA 0x04890000.
- Pages of the core are mapped without O_SYNC (cached, coherent), as Open Gate and RAW Test do.
- Which other movie frames use the same builder, and whether every one of them may get RAW, is decided by the mode number in the frame object (+0x1b0) and the ring's slot size.

### RAW Film, plan of the mod (nothing built yet)
1. ON in 4K standby: check stock bytes and pointers, reserve N pieces of 48 MB (list /proc/udm/dmm_units first, never ask for one that is taken: the manager would block for 10 s), cut them into slots, write routine and table to PA 0x04890000, check, swap the two pointers.
2. The routine hands out slots; two writer threads (one per card) each take the next group of finished frames: at most 8 pieces per call, one piece = the wanted lines of one frame. Super 35, kind 2: 4352 bytes a line, 16 lines = 17 x 4096 bytes, so lines 128 to 2047 (2:1) start and end on a page.
3. No free slot: that frame gets no RAW and the counter says so; never overwrite a slot that is not saved.
4. OFF: stop handing out, wait until no slot is with a frame, pointers back, save the rest, give the memory back. The routine stays in place (a job may still hold its address).
5. Mac tool: joins the files of both cards in frame order, finds missing frames, writes DNG.

## 28 Dec, 11:50: virtual camera (place raw4k, t/raw4k/vc/run.py)
The pack tests_1228 (35 mods) installs in Sony's real software; movie mode and 4K standby (sensor mode 0x1f) work with the card in. Quick menu scripts: go4k2.py, st4k.py, rt.py; snapshot "mov4k".
- **Sony's real memory list in 4K standby (vc/units_4k.txt, dmm_extents_4k.txt): the whole 1 GB RAW area (extent 0x16, 0x80000000 + 0x40000000) is empty.** Not one reserved unit lies in it. Read the list with ONE large read: small reads give an incomplete list (cat 30 lines, grep none, 64 KB at once 90).
- **RAW Test, Pictures None, card test Yes: works in Sony's real software.** Memory manager gave 48 MB at 0x96000000 (number 0x2de3), Sony's save function returned 0, the file was deleted, the memory given back (0), no faults. The emulated card says nothing about speed (2 ms) and sits in slot 2.

## 28 Dec, 12:00: RAW Film, the mod that is being built (dev/src/raw_film) - design and FILE LAYOUT (fixed)
**Owner's wishes (28 Dec, typed to the session "10-bit 4K and raw video paths"):** in video recording mode, started and stopped with the red button, normal clip recording at the same time; full frame as well as Super 35. Both cards may be used.
### Files (for every Mac tool)
- One folder per film, same number on both cards: `X:/RF0001/`.
- **Frames: `F0000000.RAW`, 7 digits = number of its first frame.** Bare frames one after the other, no header, each `frame_bytes` long; how many = file size / frame_bytes (1 to 8). Frame k of a file has the number first + k. All files of both cards sorted by number = the film. A number nobody has = a lost frame.
- **`INFO.TXT` on each card** (key=value words, one subject per line): `mode= kind= width= height=` stored size, both halves side by side; `line_bytes=`; `offset=` bytes from the start of the picture to the first saved byte; `frame_bytes=`; `joined= visible_width= visible_height= left= top=`. The upper lines are written and flushed BEFORE the first frame, the result (frames, lost, times, speed of each card) at the end. A film without the end lines was cut off, its frames still count.
- offset and frame_bytes are multiples of 4096 (the card is written straight from memory), so the first and last line of a frame may be cut: first whole line = ceil(offset / line_bytes).
### How the mod works
- No hook, no changed code or pointer. ON = armed. It follows Sony's path word (8 = movie standby, 9 = recording): the red button starts and stops Sony's clip and with it the RAW film. (Setting: with the red button, or a timed test film in standby.)
- Looks at Sony's 12 frame objects about every ms (PA 0x043496BC + i x 0xEB8, in use = first word 0x646BDC10). New object with +0x16c == 0 = prepared: at the SECOND look write number, address, size, kind, last +0xe29 = 1. Only while the object is younger than 40 % of a frame, else that frame is lost. A slot exactly as large as the picture is enough, one page less is refused [SIMULATED, t/raw4k/exact.py]. Sony never changes the fields after the set-up [SIMULATED].
- Finished = object given back AND Sony's lock object has named the address. A slot whose request vanished rests before it is used again (the hardware might still write to it).
- One thread owns all slots; one writer thread per card gets groups of up to 5 finished frames (Fsys_WriteDirectFile, one piece per frame). The faster card simply gets more groups.
- Ring full = the film ends by itself, without holes. Stop: no more requests, wait for the last frames, save the rest, clear the lock, give the memory back, INFO.TXT, flush.
- **Memory: unit 0x5056e (48 MB) has 21 places, 14 of them at once in 0x96000000..0xBFFFFFFF = 672 MB** (t/raw4k/units_in.py 12). Super 35 normal format: 70 frames = 2.9 s at 24p.
### What fits [CALC; both cards = 216 MB/s measured by others, the clip itself takes about 12.5]
| Picture | Normal format | Half-size format |
|---|---|---|
| Super 35 4K 24p, 2.4:1 (3840 x 1600) | 167 MB/s, runs on | 83, slot 1 alone |
| Super 35 4K 24p, 2:1 (3840 x 1920) | 200, tight, with the clip too much for long takes | 100, slot 1 alone |
| Super 35 4K 30p, 2.4:1 | 209, tight | 104, slot 1 alone |
| Full frame 24p (6K, 6000 wide), 2.4:1 (2500 lines) | 372: about 4 s, then the memory is full | 186, runs on |
| Full frame 24p, whole height | 505: about 2.3 s | 252: about 15 s |
| Full frame HD 24p / 60p (2000 x 1124) | 55 / 137, slot 1 alone | |

## 28 Dec, 12:00: RAW Test writes its report as it goes
Sony's file system keeps the directory and the end of files in memory for a while (seen in the virtual camera: 5 pictures "saved", their data on the card, no directory entries). New: `Fsys_Flush(handle)` (PLT 0x101624, camera 0x063C1624; it writes the file and all buffers of that card) after every picture. After a freeze the card holds the report up to that picture. All tests repeated and passed; new test "battery out at any moment". The pack tests_1228 has to be rebuilt with it.

## 28 Dec, 12:15: memory WHILE A CLIP RECORDS (other session, virtual camera, HD 60p, t/raw10/coord/vc/units_hd_rec.txt)
- **The 1 GB RAW area is not empty then.** Used: 81000000 20 MB (unit 36b), 82400000 6 MB (370), 87000000 240 MB (2bc), 96000000 60 MB (36d), a7000000 100 MB (36f), b3800000 100 MB (371). So the 48 MB photo slots (5056e) cannot be had: Sony has divided the area another way (blocks 15b > 15c / 15d).
- **In that same division three large pieces stay free** [CALC from Sony's table, t/raw4k/units_in.py 12]: **unit 0x36e = 200 MB at 0x99c00000; the second place of 0x36f = 100 MB at 0xad400000; the second place of 0x371 = 100 MB at 0xb9c00000.** Together 400 MB = 42 frames of Super 35 normal format (1.75 s at 24p), 19 frames of full frame.
- So RAW Film: along with a clip (path 9) ask for 36e, 36f, 371, one each, AFTER the recording stands; in standby (path 8) 14 x 5056e. Never hold memory while only armed: Sony's own reservation at the red button could wait or fail. Before each request look into the list whether the place is free; give everything back as soon as the clip stops.
- OPEN: does Sony use the second places itself (next clip, file split at 4 GB)? Does 36e get used in 4K recording? (lists for 4K follow from the other session)
- The way through +0xe29 works the same while recording (path 9): 8 of 8 frames, normal picture identical, lock object reports each address [virtual camera, other session].
- State of the code: dev/src/raw_film/raw_film.c builds (15324 bytes), assembled from raw_test.c by a one-time script. TO DO: reserve() with a unit list per path and a check per place, test bench, README.

