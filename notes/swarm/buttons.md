# buttons: a mod for each free button (C1, C2, C3, Trash) that steps looks, recipes, curves, overlays and mods
(newest state on top; source: dev/src/button_keys)

## State 25 Dec, 13:08: built and tested in simulation, never on a real or virtual camera
| File in build/ | Bytes | sha256 | BKF1 at | log |
|---|---|---|---|---|
| ButtonC1.mod | 15,892 | fba08efeb68f4289 | 0x3254 | button_c1.log |
| ButtonC2.mod | 15,892 | 4840741ccefa8a2f | 0x3254 | button_c2.log |
| ButtonC3.mod | 15,888 | 44b6c0fe0c01c780 | 0x3250 | button_c3.log |
| ButtonTrash.mod | 15,968 | 67207890fb229857 | 0x3280 | button_trash.log |

`dev/src/button_keys/`: button_keys.c, .h, _trampoline.S, _prints.h (generated), build_button_keys.py, camera_sim.py (the simulated camera), test_button_keys_unicorn.py,
README.md (for the user), build/{ButtonC1,ButtonC2,ButtonC3,ButtonTrash}.mod.

**What a press does.** Short = next one or on, held 0.6 s = off and back on as it was. The answer stands for 1.5 s at the top of the picture ("C1 LOOK 17/56: PRO NEG STD").

**List of choices** (number = value in option byte 0 with our loader = start value; line on the page):
0 Off | 1 Favourite looks | 2 Film look next | 3 Recipe next | 4 False Color | 5 Guides | 6 Film look back | 7 Recipe brand | 8 Curve (S-Log3) | 9 Grid | 10 Frame Lab | 11 Expo Lab |
12 Focus Lab | 13 Shot Lab mode | 14 Pre-Capture | 15 Multi Shot
An SMNU item holds six lines at most, so the radio list is three items: 0-5 "This button does", 6-11 and 12-15 "Needs new loader". With our loader it is one list on three pages (6/6/5 rows
with "< Back"). The author's loader knows no radio list: it shows three lines, each with its own byte; there only item 0 (0-5) counts, that is why the four main actions and Guides are in it.

**For the setup tool** (all three were tested on all four files):
- On right after loading: byte 8 of the file |= 8. In no checksum.
- What the button does: one byte, number 0-15, at (place of the LAST "SMNU" in the file) + 13; that is file size - 411. Then the menu checksum: FNV-1a (h = 0x811C9DC5; h = (h ^ byte) *
  0x01000193) over "SMNU" up to size - 4, written little endian into the last 4 bytes.
- Favourites: the 28 bytes from "BKF1" (once per file, on a 4-byte boundary, inside the code): "BKF1", count 0-12, version 1, 0, 0, twelve places of Film Sims 3D (1-56), eight zeros.
  The FNV in the header at +48 is over the code (file[68 : 68 + size at +44]) and DOES cover it: compute it again, the same FNV-1a. A forgotten checksum = ERR at ON, nothing runs.
  Places 0 or > 56 are skipped; count 0, count > 12 or another version = "NO FAVOURITE LOOKS SET".
- A start value without flag 8 does nothing at all (the list marks "Off"). Flag 8 with choice 0: the mod runs and says "CHOOSE WHAT IT DOES IN MODS".
- `camera_sim.py`, class Mod (`setup`, `seal`) does exactly this and can be copied.

**Custom Key ("Not set")**. Sony's own reader is viewUnified2 +0x2efe28 (photo number, movie number); the mod calls it at every press. "Not set" = 0; the movie value 0xa2 = as for photos.
| Button | Sony calls it | photo | movie |
|---|---|---|---|
| C1 | Custom Button 1 | 0x1070c71 | 0x107199c |
| C2 | Custom Button 2 | 0x1070c72 | 0x107199f |
| C3 | Custom Button 3 | 0x10713c6 | 0x107199e |
| Trash | Custom Button 4 | 0x1071742 | 0x107199b |
The virtual camera has C1 0x0b, C2 0x05, C3 0x04, trash 0xac, all four movie values 0xa2: none is Not set. For a run there the four photo values have to be 0, otherwise the box only says
"SONY MENU: SET CUSTOM BUTTON 1 TO NOT SET". For C3 the 0 is known from Sony's event table only.

**Changed against the first plan, and why**
- Looks and recipes: no key goes through Sony's queue. The worker calls the key function of Film Sims 3D (+0x301) / Recipe Lab (+0x2cd) itself, armed for that one call (milliseconds), idx set
  to the place before. So no arrow key can reach Sony, no ENTER is needed, their own banner never shows, and any of the 56 / 76 is one call. Result compared byte for byte with the author's own
  arrow keys: all 56 looks (bank in the kit's memory) and all 76 recipes (requests to Sony).
- Known versions only: FNV over all code of f7e604d1 / 9896e093 except the look data (add-look.sh stays possible). Replaced in the pack = `build_button_keys.py --prints` and build again.
- No card file: favourites are in the mod (BKF1).
- Under the author's loader the five lines work, but only while the driven mod is ON already ("SWITCH FALSE COLOR ON FIRST").

**One place for the box.** `prev_cb` of the lab page (+4, always 0 until now) points to a second copy of that page's own dispatcher at +0x940; it finds a table of nine words at +0x904, one per
button; shared words (who works, whose message shows, last look ...) from +0x960. Nobody else uses prev_cb or +0x900..0x9ff (grep over dev/src and all mods of the 11:44 pack; the 12:53 pack differs only in core.bin).

**Rules it keeps** (each one tested): nothing at all while something lies over the live view, S1/S2/power is down, or the button was held at ON; waits up to 2.5 s for a photo being taken; while
recording only False Color, Guides, Grid and only if their mod is ON; one colour mod at a time (a look or recipe at place 0 does not count); Shot Lab, Pre-Capture, Multi Shot one at a time;
nothing while the owner word of the lab page is set; Focus Lab's Go/Step button and Shot Lab's trash button in Focus pull keep their button (said once); -3 from the loader = again up to 5 times
60 ms apart, then "BUSY: PRESS AGAIN". Mods are switched and set only on Sony's UI thread, from the draw callback. No hooks, no Sony code changed, no file on the card.

**Recipes change the owner's own settings for good** (Recipe Lab does, on every ON): Creative Style, white balance, DRO, Picture Effect. Held button = place 0 = Sony's factory values, not
theirs. So the box says "IS NOW: RECIPE NEXT (CHANGES COLOUR SETTINGS)" before the first press and "RECIPE OFF: FACTORY COLOURS" after holding; the README has its own chapter about it.
Nothing saves the old values.

**A key while Film Sims 3D / Recipe Lab is being switched on.** Their ON sets armed = 1 and skip_first_menu = 1, and Sony's keys come on another thread than the UI thread, so "one call on
the UI thread" does not close it. During their ON (2.6 million instructions for Film Sims) their magic word is 0 and their hook does nothing. From the end of ON to our two writes a real trash
press becomes MENU: the menu opens, nothing else happens, and the next press of the button goes on from there; an arrow key is swallowed. That moment was 103,000 half-words of code (the
checksum over the mod's code came first); now the two words are cleared before the checksum: 829 half-words and the loader's three log lines. Test: a_key_while_it_is_switched_on.

**Tests**: 32, in five parts of 15 to 30 s (`test_button_keys_unicorn.py 1` ... `5`), all pass with core.bin b8666e6b and the pack of 12:53 (0d344e64); also with a pack that holds the four
buttons itself, and when the big test script is started with the author's loader. `--faults`: 49 deliberate faults, all noticed. Line for tools/alltests.sh (tried with its own functions):
`for g in {1..5}; do free; one button_keys_$g button_keys "" test_button_keys_unicorn.py $g & done`
Real in them: libObj + viewUnified2 of 4.04, core.bin b8666e6b and the author's 3795031f, all mods of the pack, av-cam.bin. Played: Linux, Sony's UI loop, button table, settings
memory, "photo is being taken", the MODS page's menu object.

**Only simulated / not known**: everything, until it has been in the virtual camera and on the real one. Looks switched on FROM THE LIVE VIEW: Film Sims 3D puts its hook in while pictures
run (each pointer goes from Sony's function to its own, both valid at any moment), so far only ever done with the menu open; so on the first try switch it on in the MODS page. Expo Lab cannot
start in the simulation (no camera model there): only its refusal was seen. Encoder Modes reads memory the simulation does not have. Wi-Fi Sync, Open Gate, Fn Tiles, Full Touch Menu, Rear LCD, Long Clips and Motion Log need libraries this simulation does not have; their hooks were compared by address only.
Shot Lab and Pre-Capture see a press of C1/C2/C3/trash too: it stops a running series and hides their box until the next half press (their own rule for every button).

**Found on the way, repaired by main in core.bin b8666e6b**: Film Sims 3D and Recipe Lab lost their arrow keys when they were picked on the MODS page with our loader: it closed the menu with
0x15010112, the author's loader with 0x15010102, which both mods wait for. Test: picked_by_hand (their arrow keys work until our first press).

**Pack lines**: `N ButtonC1 button_keys button_c1`, `N ButtonC2 button_keys button_c2`, `N ButtonC3 button_keys button_c3`, `N ButtonTrash button_keys button_trash`. Logs: /tmp_bt/mods/button_c1.log ...
(bk_on <choice>, bk_on_alone = other loader, bk_keys 1f = all buttons found, bk_act <choice><wish><answer>, bk_look/bk_recipe 1xxxx = worked, bk_refused <why>, bk_off).
bk_refused (the log writes hex): 1-12 = number of the Sony function that differs (order of the trampoline), 40 camera core, 41 memory pages, 42 view word, 43 loader not known, 44 place for
the box, 45 thread.

## State 25 Dec, 00:25
Reading done: loader's radio list (row 1 = option 0 = "off", every other row switches the mod on and is shown as its value on the MODS page), Focus Lab's
button polling, Film Sims 3D (f7e604d1) and Recipe Lab (9896e093) key path, False Color / Cinema HUD tile functions, Arri Curves.
Decisions so far:
- Radio list with option 0 = "Off", then the actions; AUTO_CLOSE as for a pick on Sony's own pages (to be seen in the virtual camera).
- Looks and recipes: arm -> one RIGHT/LEFT -> ENTER at once, all inside the worker (done differently since, see above).
- Place for the box: `prev_cb` of the lab page (word +4, always 0, called first by the page's own dispatcher) points to a second copy of the dispatcher at lab page +0x940 with nine places at +0x904: one per button.
