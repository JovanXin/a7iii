# setup_backend: `setup.py` behind the Mac app A7 Mods
(newest state on top; everything is in `dev/port/setup/`)

## State 25 Dec, 12:50: done, ready for the release
**To install:** `tools/release.sh` takes `setup.py`, `mods.json`, `test_setup.py` and `README.md` from `dev/port/setup`, but the loader from `dev/port/release`. So before the release without
`NO_SETUP`, copy `dev/port/setup/{a7m3_loader.py,test_loader.py,load-mod.sh}` over the ones in `dev/port/release`. They are the same files plus `--json` and `my`; the ones there have not changed meanwhile.
The loader installed at 12:41 has no `--json` yet: with it `overview` calls every pack "not intact" and says that the loader is too old for the app. `sim_camera.py` is the installed one, unchanged.

**Beyond the contract (the app helper uses most of it already):**
- `mods [PACK]`: page and place fit that pack. Without PACK: `my` when it exists and has the same mods as the big pack, else `master`. The answer names the pack in `pack`.
- `test_order` in every MOD (1 = try first). `default` in the answer of `setup`: what the big pack does by itself. `warnings` also in `setup`, `build` and `save-test`.
- `my/setup.json` holds only what the owner changed; everything else follows the pack, also a newer one with more mods.
- `start` and each option's `default` in `mods` are always the big pack's own, also for `my`, so `setup.options` can be compared with them.
- Loader lines: for `check` the states are READY and NOT READY. A report without a `result` line means nobody knows how it ended.
- `my/looks/removed/` keeps the .cube files of looks that were taken out or replaced.

**Who counts as tested:** by a checksum of the program itself, without its start flag, chosen options and favourites. So "real" stays "real" when only the starting values differ, and any other
change of the file makes it "simulated". Big pack: 13 real (11 of the author's 12, plus Rear LCD 60fps and S-Log3 Ext, "real-elsewhere"), 15 simulated, Cinema HUD among them (our repair).
With the four button mods 19 simulated. The pack of 20 December: 11 real, 1 simulated (its Arri Curves has an S-Cinetone curve that was not camera-tested then).

**How it was tested (nothing touched a camera, nothing was written into `~/a7iii-mods`):**
- `test_setup.py`: 52 tests OK in the lab layout, in the installed layout (51, the samples are not installed), with the button helper's real mods (build of 12:43) in the pack, and with the Mac's
  own Python 3.9. One of them runs the real looks tool. The guard at the end compares `~/a7iii-mods` before and after: it also speaks up when a release runs at the same time (it did, 12:41).
- My setup with every option changed: only the wanted bytes differ (a second comparison that does not use setup.py says the same), and the loader's own ARM code (core.bin in Unicorn) reads
  all 32 mods in the order of the app, every option and every "on after loading" as chosen: 32 of 32, for the big pack and for My setup. The mods themselves were not run in that check.
- `a7m3_loader.py check` takes the pack, and it loads in the simulated camera. A really full disk (a 9 MB disk image): plain words, the old pack untouched, nothing left behind.
- `test_loader.py`: 102 tests OK. Without `--json` the loader prints the same bytes as before, and it sends the camera the same commands with and without it. The Ctrl-C test works only in the foreground.

**Open:**
- Nothing of this has met the real camera. The names of Sony's menus come from the READMEs and the guide, they were not compared with the camera.
- The button mods are still being worked on. Their choices are read from the file; if a job starts to behave differently, the four entries in `mods.json` need a look (`how`, from "Looks, recipes" on).
- For the guide, both are missing in `GUIDE_TAB.md`: (1) **Recipe Lab changes real camera settings that stay** (Creative Style, white balance, DRO, Picture Effect), also with the battery out, and OFF sets
  factory values, not the owner's own (`HANDOFF.md` lines 248 and 481). The same holds for a button with "Recipe next" or "Recipe brand": off = recipe 0 = factory. Write the own settings down first.
  (2) Multi Shot also needs **Silent Shooting: Off** (its README and the mod say so).

## State 25 Dec, 11:55: first samples are there
- `samples/*.json` has all eight answers with real data of the master pack (28 mods, built 11:44) and four stand-in button mods.
- The camera sorts the MODS pages by name (both loaders), so `page` and `place` are alphabetical and `mods` comes in that order.
- Button mods are never in `setup.start`: their choice in `buttons` decides (0 = Off). A pack without button mods has no entries with `kind` "button".
- Texts name the mod, never a page number (coordinator).
