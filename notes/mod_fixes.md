# Fixes to the author's own mods

Nothing here has run on the real camera. "Simulated" = the mod's own machine code in Unicorn with real 4.04 firmware bytes, as in the
author's tests. "Virtual camera" = the real firmware running.

Sources: `~/a7iii-lab/dev/src/<mod>/`, finished mods in `<mod>/build/`. The author's packs are unchanged; my test pack with all nine is
`~/a7iii-lab/dev/experimental/fixes_test/` (version `fixes-test-6`).

## Where it stands (24 Dec, 13:00)
**Done:** faults 1 to 12 are fixed in the source, all suites pass, and each was looked at in the virtual camera with the finished builds below (sessions 08:39 to 09:08,
11:44 to 12:39 and 12:49 to 12:56). Raw results: `t/fixes/` (`cam2_a.txt` to `cam2_f.txt`; first session in `t/fixes/first/`); pictures `err_pages.png`, `opengate_err_then_off.png`,
`effect_and_rec_frame.png`.

| # | Fault | Mods | Virtual camera (real firmware, my builds) |
|---|---|---|---|
| 1 | 6K switches on over Open Gate | 6K | **gone:** page ERR, only Open Gate's bytes in, next press OFF with nothing written. Face Track over Open Gate the same |
| 2 | Restart with several colour mods; "Active" after a refusal | Film Sims 3D, Arri Curves, Recipe Lab | **gone:** all four refusals ERR; no byte of the mod that is on changes. The restart itself was never reproduced |
| 3 | Picture Effect in Sony's menu under a look | Film Sims 3D | **gone:** Pop Color takes our tables out (0 of 36 left in use), no hang; after Off the look is back (36 of 36) |
| 4 | ERR 25 with one decayed word | none: the author's current rule already lets it pass | not needed (proved on his mod and mine, simulated) |
| 5 | Open Gate log loses a newline | Open Gate | **gone:** separate lines |
| 6 | Issue #12: red recording frame stays | Cinema HUD | **gone:** 0 red pixels 0.2 s after Sony says "not recording", with Blink in every off phase too ("recording" ended from outside: the virtual recorder never ends) |
| 7 | No automatic lock: arrows and Enter stay taken | Film Sims 3D, Recipe Lab | **gone,** both: locked 10 s after the last arrow, then Right opens Sony's ISO list; Enter and MENU lock at once |
| 8 | Pieces of the banner stay after the lock | Film Sims 3D, Recipe Lab | **gone,** both: after the 10 s, Enter, MENU and OFF not one pixel differs from before the ON (Recipe Lab: only Sony's own icons for the recipe) |
| 9 | Page says ON after a refused ON | Pro 422 Advanced, Face Track 120p, Fn Tiles, Cinema HUD, Open Gate | **gone,** all five: ERR, next press OFF, then ON works (Cinema HUD and Fn Tiles: refusal caused by one changed byte) |
| 10 | Page says OFF after a refused OFF, the mod is still in | Open Gate; same helper in 6K, Pro 422 Advanced, Face Track 120p | **gone:** see the table below. The other three (cause made from outside): ERR with words, next press OFF, bytes stock |
| 11 | 6K switches on over Pro 422 Advanced when that leaves 4K 24p on Stock | 6K | **gone** (ERR, 0 blocks written) |
| 12 | The press that clears 6K's ERR takes Pro 422's HD modes out, Pro 422 still says ON | 6K, Pro 422 Advanced | **gone:** all rows of Pro 422 stay in, and the other way round |

**Fault 10, Open Gate, seconds from the Playback key until it was out by itself** (every time: page `Open Gate: press Playback` ERR before, `Open Gate 3:2` OFF after, all signature bytes stock; ON and OFF again in Playback worked too):

| Way there | Out after | Why then |
|---|---|---|
| ON in P, then Movie, M, Movie, A, MR1, P (the tester's), OFF refused, Playback | 1.0 and 1.2 s | the movie view never gives the photo memory back: the one-second limit |
| ON in P, Movie, OFF refused, Playback | 0.6 s | memory back after 0.46 s, seen at the next look |
| ON in P, Movie, OFF refused, dial to P, Playback | 0.15 s | photo memory there from the start: first drawing |
| ON in P, Movie, OFF refused, dial to P, OFF pressed again | at the press | normal OFF |
| ON in P, a photo taken, Movie, OFF refused, Playback | 0.75 s | memory back after 0.46 s, seen at the next look |

- **A limit of the virtual camera, not of the mod:** after Movie its Playback stays black (after the tester's dial round, or with a photo on the card; then MENU does not open either)
  or does not come back to live view. Exactly the same without Open Gate, all bytes stock (control runs `d1`, `d11` in `cam2_a/c`, `c1` in `cam2_e`, `z2` in `cam2_f`).
- **Still Playback screens:** Sony's loop turns 2 to 5 times a second but draws nothing; a full repaint asked for from outside was taken after 0.66 s at most.
- **Conflict pairs (ten, both ways):** Open Gate/6K, Pro 422/6K, Open Gate/Face Track, Film Sims 3D/Arri, Film Sims 3D/Recipe Lab. B pressed twice while A is on: ERR, OFF; not one byte of A
  changes; A then goes OFF. (The raw log says BAD ten times: my first rule also counted Sony's own working memory and the look's own frame counters.)
  Compared: every page the mods write, except 0x433A000 (Sony's own data moves there; 7 of 6K's 41 places, 4 of Open Gate's 209). For that one the mods' own read-back counts:
  `sixk_off 29` = 41 of 41 back, `units restored=209 ... err=0`.

**Not checked:** anything on the real camera; the end of a real recording (the virtual recorder never ends one, so Sony's answer was changed from outside); an OFF pressed while a recording
runs (simulated only: refused); how long the photo memory takes to come back on the real camera (the code does not depend on it).

Every option of Arri Curves, Cinema HUD, Open Gate and Pro 422 Advanced (21 values) changed while ON, then OFF: all signature bytes are Sony's again. Menu, Playback and Fn menu over the
banner: clean afterwards. No fault signs in any run.

**The finished mods (all built from source and tested again on 24 Dec, 12:03; the same files as in the test pack):**

| Mod (`<folder>/build/`) | Faults fixed | Bytes | sha256 | Simulated tests |
|---|---|---|---|---|
| `sixk_2430/build/Sixk2430.mod` | 1, 10, 11, 12 | 3596 | `11bb65b508cf729f2ea2917658994f0a4616be694f2daf6ffd3fb9afa2e1c722` | 22 of 22 (author 10) |
| `opengate_7m3/build/OpenGate7M3.mod` | 5, 9, 10 | 57004 | `b6791b2878d40095e77fe2db92aac730f64cea3b12db1de920530410c7a292ae` | 90 of 90 (author 70) |
| `pro_422_advanced/build/Pro422Advanced.mod` | 9, 10, 12 | 7260 | `5c39307278b030365e7773fa69ebaaff25054f80a6c83a72c2397dd3cdc90123` | 21 of 21 (author 18) |
| `face_120p/build/Face120p.mod` | 9, 10 | 4184 | `b45bc174453a5f69bd05647ca11579119ab087a6737d41d0269c086f06d0b755` | 8 of 8 (author 3) |
| `film_sims_3d/build/FilmSims3D.mod` | 2, 3, 7, 8 | 160588 | `21d5172207c9d2f7c89eec98a2ad0d930772771d70275a0028ca58e9e587034e` | whole suite passes |
| `recipe_lab/build/RecipeLab.mod` | 2, 7, 8 | 11696 | `7de4d3ad5a1f542ecd310e57f17966f1aa231051edb3790fcc00559c03cca462` | whole suite passes |
| `arri_curves/build/ArriCurves.mod` | 2 | 2648 | `534dd03b41c15fd65cda52e7ecf722cb86af3acc3b1f8fb9eb033c034125fa4c` | 17 of 17 |
| `cinema_hud/build/CinemaHUD.mod` | 6, 9 | 9000 | `8b364bcf05d7a2808ad2546128ac50568bf4f1d730b122a8901344a1c0c515bd` | 28 of 28 (author 24) |
| `fn_tiles/build/FnTiles.mod` | 9 | 24672 | `b8431e49302ba480d805090593395aca6261490318d820b5f71a9ea8a29569b7` | 19 of 19 (author 18) |

Every fault has at least one new test that fails on the author's build. False Color's own two suites (64 and 27 tests, another agent's mod) still pass with the changed test helper.
Names, settings, hook sites and hook counts are the same as before. Before any change the author's unmodified sources were rebuilt here
and came out byte for byte like the nine mods in his pack, so a difference in a new build is my change and nothing else.

## Shared helper: the MODS page tells the truth after a refused ON
- **Cause (all mods):** the loader marks a mod as on, calls it and ignores what it answers. A mod that refused is listed as ON / Active.
- **Change:** `mod_common/mod_shown.h`. A mod that refused sets the "invalid" byte in its own loader record; the loader then prints
  ERR, the next press runs the normal OFF path (which clears it), the press after that tries ON again. The record's address comes
  in r4 and is only used after its name, kind, state and code range match, so another loader version leaves everything as it was.
- **So a retry takes two presses:** the first clears the ERR, the second switches on. One press would need a change in the loader.
- **Test:** `mod_common/core_sim.py` runs the real `core.bin` (hash checked) next to the mod in the mod's own test.

## Shared helper: the MODS page tells the truth after a refused OFF
- **Cause (all mods):** the loader calls the mod's OFF, ignores what it answers and writes OFF.
- **Change:** `mod_common/mod_off_kept.h` (new). A mod that could not take itself out makes the loader's own OFF answer "failed" by adding two
  one-byte entries to the hook list of its own record: the page shows **ERR**, the mod stays listed as on, and **the next press calls the mod's OFF
  again** (one press, not two). The line in the list says in plain words what to do. The record is checked first (name, state, code range,
  the loader's memory block); another loader version leaves everything as it was.
- **Test:** every suite below runs the presses through the real `core.bin`.

## 1. 6K 24p/30p does not refuse when Open Gate is on
- **Cause:** `sixk_2430.c` never looked at Open Gate's area; only Open Gate checked for 6K (ON and OFF).
- **Change:** ON first reads the 4 bytes at 0x63e0d798, the first word Open Gate writes in every mode and the last it restores. Not
  stock: nothing is written, log line `sixk_og_on` with the found bytes, MODS page shows ERR. OFF stays allowed: the two mods
  share no byte, and it is the only way out if both are on.
- **Test:** checks 11 to 16 in `test_sixk_2430_unicorn.py`. The author's mod fails 11, 12, 15, 16; the new one passes, with 0 writes
  on a refusal; the page shows OFF, ERR, OFF, ON, OFF.

## 2. Film Sims 3D with Arri Curves or Recipe Lab; "Active" after ERR 25 (issue #4)
- **Cause:** the lockout promised in the issue is not in the source. Film Sims 3D only looks at a file that Recipe Lab writes while it uses
  a Picture Effect; it never checks Arri Curves (its gamma table at physical 0x03E7D90C) or Recipe Lab (its hook on the event queue).
  After a refusal it still armed the keys, drew its normal banner and stayed listed as Active.
- **Change, Film Sims 3D:** before a look is installed it checks both places. Not stock: nothing is installed, nothing is written, the banner says
  `[3D LUT] OFF - ARRI CURVES ON` (or RECIPE LAB, or both), log line `install_refused` with 31, 32 or 33 (hex 1f, 20, 21), MODS page ERR.
  Every other refusal (ERR 25 and so on) now shows `[3D LUT] NOT INSTALLED (ERR n)` and ERR too. While refused no key is taken from the
  camera; the first press clears the banner.
- **Change, the other direction:** Arri Curves and Recipe Lab refuse their ON the same way while a look is live
  (`mod_common/fs3d_look.h`: the look's own memory says active and the firmware's colour table points into it, both read only).
  A look that ended with the camera's power switch does not count. Arri Curves logs result `62`, Recipe Lab shows
  `[RECIPE LAB] OFF - FILM SIMS 3D ON` and logs `refused_fs3d_look`.
- **Test:** new steps in all three test files, each failing on the author's builds: his Film Sims 3D installs the look over Arri Curves; his Arri
  Curves and Recipe Lab write under a live look; after ERR 25 his page says Active and the Right key is swallowed.
- **Limits:** together with the author's older Arri Curves or Recipe Lab only Film Sims 3D's own check works, at its next ON or look change.
  A refused Recipe Lab no longer blocks Film Sims 3D (it leaves a note in `/tmp_bt/mods/rl_pe`).
- **Whether this was the cause of the reporter's restart is not proven:** his logs are attachments I did not download.

## 3. Picture Effect chosen in Sony's menu under a look
- **Cause:** no code watched Sony's own setting. The chosen effect is the word at 0x645FF860 (0 = off), written by one place in the
  firmware just before it rebuilds the picture pipeline. The pipeline then ran with our gamma directory and our table, and the mod's
  restore could put an older saved pointer over the one the firmware had just set for the effect. (The table loader itself skips a zero
  pointer; the risk is an old or our own table loaded over the effect's.)
- **Change:** the hook in the picture core (`zvp_color_hook.c`) reads that word first on every call. With an effect on it gives the firmware its own
  gamma directory back before the firmware's code runs, never hands out our table, and refreshes the saved values before restoring. 30 calls
  after the effect is off the look returns by itself. The banner says `[3D LUT] OFF - PICTURE EFFECT ON`.
- **Test:** steps PE and PE2 (every effect value, on and off in the middle, look change under an effect). On the author's build the firmware runs with
  our directory 0x64860888 during an effect.
- **Upgrade:** the hook grew from 3226 to 3480 bytes inside its 16 KiB. A camera still holding the author's 3226-byte or 2634-byte version
  (by size and hash) is upgraded in place; any other content is refused as before.

## 4. ERR 25 when one word has decayed (issue #3): no change, on purpose
- **How it works now:** memory that was never used reads 0xAAAAAAAA with flipped bits. The rule refuses a word with more than 20 wrong bits, two
  neighbours with more than 15 each, or more than 576 wrong bits in 64 words. The reporter's word (0x9811c9ce at 0x04864A84, 16 wrong bits,
  neighbours 5 and 5) was refused by an older version with a plain limit of 15.
- **Proof:** new step F4a writes exactly those three words: the author's current mod and mine both install.
- **Why not looser:** a real block of 64 firmware words never passes (it would need 9 of 32 wrong bits per word on average; code and tables have about
  16). One single foreign word passes with about 94 %, so one lone word cannot be told from decay, with this rule or a looser one.
  The estimated false refusal is already about 0.2 % per install.
- **Static check of the window** 0x64850000 to 0x64878000 in av-cam.bin: no reference from code, no pointer in the data. Use through a computed
  address cannot be ruled out by reading.

## 5. Open Gate log loses a newline
- **Cause:** `lb_flush` added the newline with `lb_ch`, which drops characters when the 200-byte line is full.
- **Change:** the last byte is kept free for the newline and always written. Build tag `a7mods-a11`, one line in the mod's README.
- **Test:** `test_a11_full_log_line_keeps_its_newline`: fails on the old build (225-character line with `OG_DSQ` glued on), passes on the new one.

## 6. Issue #12: Cinema HUD's red recording frame stays after REC stop
- **Cause:** the mod stops drawing the frame, but Sony's offscreen buffer keeps old pixels until something repaints them. Blink had the same fault.
- **Change:** when the frame goes away, `hud_step` sets Sony's own count of full repaints still to do (one byte, libObj +0x12f3430) from 0 to 1.
  The redraw request the mod uses for guides would not do here: it is wiped when the running render ends. Both of Sony's functions that use
  the byte are checked first, whole, including their distance to it. I read them in the real 4.04 library myself.
- **Test:** tests 24 to 26, with a screen that keeps old pixels and Sony's own two functions run from their real bytes. The author's build
  keeps the red forever; the new one is clean at most 5 renders after the stop, with exactly one repaint, and one per blink.
- **From the issue (not my test):** the reporter ran the same method on his A7 III on 23 Dec; the frame went away about 1 second after REC
  stop. The author wrote there that he has a version of his own planned: compare before offering this one.

## 7. No automatic lock with the banner (Film Sims 3D, Recipe Lab)
- **Cause:** only the keeper thread counted the 10 s, and with the banner drawn by Sony's GPU code (every 4.04 camera) it is never started.
  The arrows and Enter stayed taken from the camera until another key was pressed.
- **Change:** no thread. The clock is read at the ON and at each arrow press; every frame of the banner and every event through the hook looks
  whether 10 s have passed. So a press after that already belongs to the camera, even if nothing was drawn in between.
- **Test:** step L in both test files, shared checks in `mod_common/banner_lock.py`: frames only, no frame at all, an arrow starts the 10 s again, other
  events do not, the clock's overflow after 49.7 days, a refused ON. The author's builds fail at "locked at 10 s".

## 8. Pieces of the banner stay after the lock (Film Sims 3D, Recipe Lab)
- **Cause:** the same as fault 6: Sony's screen buffer keeps what nobody repaints.
- **Change:** when the banner goes, Sony's count of full repaints is set from 0 to 1. The code of fault 6 moved to `mod_common/full_repaint.h` and
  all three mods use it; it checks Sony's two functions byte for byte first, otherwise it never writes (log `paint_fp`). My new test also found
  that OFF with the banner still up left it there; fixed too.
- **Test:** Enter, MENU, another key, the late press, 10 s, OFF, a refusal: each time exactly one repaint and an empty screen. The author's builds fail
  at Enter.
- **To look at on the real firmware:** whether Sony always draws a frame soon after the swallowed Enter. If not: hand Sony a harmless notice event
  instead of nothing, as Shot Lab does.

## 9. ON on the page after a refusal (Pro 422 Advanced, Face Track 120p, Fn Tiles, Cinema HUD, Open Gate)
- **Change:** `mod_show_err()` on every way an ON can fail; log `shown_err`, in Open Gate's log ` shown=ERR`. Cinema HUD shows it when Sony will
  never call its drawing.
- **Face Track 120p, two more things:** it now checks av-cam before it changes the libraries (the author's build stayed half on), and it
  **refuses while Open Gate is on** (`f120_og_on`). The second is my own addition: Open Gate's power-on repair refuses while Face Track is on.
- **Test:** each suite has a refusal through the real `core.bin`: OFF, ERR, OFF, ON, OFF. All of them fail on the author's builds.
- **Not changed:** Mods Tab Look and Full Touch Menu cannot refuse. False Color belongs to another agent. Pro 422 Bitrate is not in the pack.

## 10. Open Gate says OFF but stays in the camera (the tester's number 4)
Evidence for the fault: `t/soak/og/og.out`, tests 1 and 4, author's build.

**Cause, two parts**
- **The photo check can stay wrong with the dial on P.** It looks for the two screen buffers that menus and icons use in normal memory. Sony lends that
  memory (its resource 0x46) to a live view of the movie kind; while it is lent the check reads 0. So `stills_views=0` means "a movie live view has
  that memory, or it has not come back yet", not "the dial is not on P". The release function gives back only what is held (state 2), not a request still
  waiting (state 1), so a request granted late can keep it: a possible reason after many quick dial turns, unproven.
- **The loader writes OFF after any refused OFF.**

**Why the check itself stays as it is.** Sony also starts a movie-kind live view (type 3) in one still mode (STILL_REC_DUAL), so "the dial is on P" proves
nothing about the memory, and the author saw a restart after a removal in movie mode. Playback always works (author's camera, test 2: dial on Movie,
all 209 values back), so the words for the user are "press Playback", not "turn the dial to P". The author's test 1b does not prove the P case: his
README says it is not known whether the dial was on P.

**What the user sees now (build `a7mods-a12`)**
- OFF refused: page **ERR**, line in the list `Open Gate: press Playback`. Press Playback once: it takes itself out, the page reads **OFF** and the line
  `Open Gate 3:2` again. Pressing Mod Status again in Playback or a photo mode does the same.
- A value that is neither Sony's nor Open Gate's: it is left alone, the rest goes back, line `Open Gate: pull the battery`; no automatic try, a press tries again.
- It finishes by itself only in Playback, after it was opened: the author's own power-on repair already writes there on the real camera; never while shooting
  (a burst could be running), never while recording. While it waits, the power-on repair and LV Desqueeze picks write nothing.
- When Playback opens, the movie view may still be closing. How long that takes on the real camera is not known, so nothing depends on it: it looks for the photo
  views five times a second and writes when they are back, or one second after the entry (Playback alone is enough for the author's own OFF). Nothing waits in
  the drawing thread.
- **A mod only runs when Sony draws, and a still Playback screen is not drawn again:** in the virtual camera 2 drawings at the entry, then none for 4.6 s. The build of
  07:54 counted ten looks and therefore never finished there (first camera session). Now it goes by the clock, and while it waits it asks Sony for one more drawing
  at each look (Sony's own count of full repaints, `mod_common/full_repaint.h`), for 3 seconds at most.
- **If a real camera still reads ERR after Playback with nothing touched:** the next key press or MENU finishes it. The next step would be Sony's own one-shot timer
  (TimerManager::add, libObj +0x8641b2); written and tested in simulation (92 tests), not built in because the virtual camera did not need it:
  `t/fixes/opengate_timer_variant.diff`.
- Log: `off_tick=on`, `shown=ERR name=...`, later `OG_OFF rsn=4 ...`, `units restored=209`, `shown=OFF`.
- **Test:** 16 new tests (`TestRefusedOff`): words and nothing written; the next Playback entry restores all 209; the photo views come back at once, late or never;
  few drawings; the entry seen in the first drawing; asks for a drawing for 3 s at most and never raises Sony's count; other display code is never written; a press in
  between asks again; recording at the entry; record moved; unknown loader; incomplete restore early and late; busy; power-on and a desqueeze pick while
  waiting; ON works afterwards. `random_test.py` found that an entry less than 0.2 s after the last look was missed; fixed, 700 random users since then, 0 bad.

**The same false OFF in 6K, Pro 422 Advanced and Face Track 120p: yes, there too.**
- **Pro 422 Advanced:** its OFF refuses while 6K is on. With 4K 24p on Stock and another mode set, 6K could be switched on over it (fault 11); the OFF of
  Pro 422 was then refused and the page said OFF with its rows still in. Now ERR and `Pro 422: turn 6K off first`.
- **6K:** its OFF refuses when Pro 422's 4K 24p row has changed: ERR and `6K: turn Pro 422 off first`.
- **All three, unknown bytes in the camera core:** ERR and `...: pull the battery`. Face Track puts its libraries back even then.
- After a refused **ON** nothing is held, so OFF stays OFF (wrong in my build of 07:20 where 6K and Pro 422 share places, see 12).
- **Test:** 6K checks 17 to 19, Pro 422 test 20, Face Track tests 7 and 8; all fail on the author's builds.
- **Not needed:** Arri Curves, Fn Tiles, Film Sims 3D, Recipe Lab and Cinema HUD have no OFF that refuses because of a state (only if a memory write fails).

## 11. 6K switches on over Pro 422 Advanced (found while checking fault 10)
- **Cause:** the author's lockout in 6K looks at one row, 4K 24p. Pro 422 Advanced can leave that on Stock and set the others. His own mod file, run here (check 20):
  with only 4K 30p, HD 24p, HD 30p, HD 60p or HD 120p set, 6K's ON answered 0 (done), and Pro 422's OFF was refused afterwards.
- **Change:** ON also reads Pro 422's 4K 30p and HD 120p rows, and refuses when a HD row holds the 10-bit values although 6K itself is not in. Nothing is
  written, log `sixk_p422_on` or `sixk_p422_hd`, page ERR.
- **Test:** check 20 (all five modes); fails on the author's build and on my previous one.

## 12. 6K and Pro 422 Advanced share 15 places (found by the random users below)
- **Cause:** the encoder rows of HD 24p, 30p and 60p are in both mods' tables, at 194M with the same bytes. After a refused ON the page reads ERR and the next press calls OFF.
  6K's OFF then put every 194M row back to stock although it was not in: Pro 422 lost its HD modes and still said ON (when its 4K 24p is on Stock). My own
  words for a refused OFF (fault 10) were fooled the same way: `6K: turn Pro 422 off first` or `Pro 422: turn 6K off first` on a mod that was not in.
- **Change:** 6K's OFF leaves those 15 places alone unless 6K itself is in (its first block, 0x63957624); both mods no longer count them as "still in".
- **Test:** 6K checks 21 and 22 (every value of Pro 422 in every shared place, read from its own table), Pro 422 test 21; both fail on the builds before.

## All of it again, in one command
`~/a7iii-lab/dev/src/mod_common/run_all.sh` builds the nine mods and runs every simulated test (two at a time; `nobuild` = only the tests). New beside it:
- `clash_test.py`: Open Gate, 6K, Pro 422 Advanced and Face Track on ONE simulated memory, each with the real loader, used by a random person (presses in MODS, dial,
  Playback, recording). After every step the bytes are compared with the four MODS lines (OFF, ON, and the words after ERR), a mod that says ON must keep every byte, and conflicting mods
  must never be in together.

  | Builds | Random people | with a wrong line or two conflicting mods in together |
  |---|---|---|
  | the author's | 80 | 80 |
  | mine before faults 10 to 12 | 80 | 11 |
  | mine of 07:20 (before 12) | 60 | 27 |
  | the finished ones | 700 | 0 |

- `opengate_7m3/random_test.py`: Open Gate alone, the same idea with more (list order, power switch, options, a foreign value, photo views that come back late): 700 random
  people with the finished build, 0 wrong.
- `og_standin/`: my stand-in for one test helper of the upstream repo that is not on this Mac (without it Open Gate's suite cannot start).

## Tests that were already failing, and what could not run
- Film Sims 3D (3 places) and Recipe Lab (1 place): the tests still described older versions of the mods (a stricter memory rule, a watch
  thread, no shared drawing hub). They now describe the current source, stricter than before.
- Not run: the upgrade from the 2634-byte hook (that file is not in this copy). Open Gate's suite ran with my stand-in for one
  helper file of the upstream repo that is not on this Mac. Pro 422 Advanced: 187 of 198 blocks compared with the firmware file, 11 exist only
  in a running camera and are stood in. The noise reduction tests need a memory dump of a real camera.
- `components/FilmSims3D.mod` and `components/RecipeLab.mod` (outside `experimental/`) are older than the source; compare with
  `components/experimental/`.

## Paths
The nine mods above read `RE_PYTHON`, `BIONZ_ROOT`, `AVCAM`, `FW_LIB`, `CORE_BIN`, `MOD_PATH`, `SYMS_PATH`, `BUILD_DIR`, `ZVP_BUILTINS`, `RECIPES_JAVA` from the
environment and otherwise use the author's old paths. `--no-install` keeps the Film Sims 3D, Recipe Lab and 6K builds out of `components/` (`run_all.sh` uses it).
My 6K builds before 07:52 had overwritten `dev/components/Sixk2430.mod`; the author's file (sha 462a18e6...) is back there.
Folders that still have fixed paths: false_color, lcd_check, lv_probe, menu_touch_full, movie_nr, pro_422_bitrate, sd_boot, tv_nag.

## For whoever builds the next pack
- `tools/cinema/build_final_pack.py` and `build_opengate_pack.py` pin the old hashes: new pins needed. `build_lab_pack.py --replace` works as it is.
- A tool that patches looks into FilmSims3D.mod must find the look table by its magic, not by a fixed offset: the new build is laid out
  differently.
- Take Film Sims 3D, Arri Curves and Recipe Lab together: the lockout only works in both directions when all three are the new ones.
