# Own .cube looks in Film Sims 3D: state on 24 Dec 2026, about 00:30 (paused)

## Done
- Tool `~/a7iii-mods/tools/looks/` (`look.py`, `camlooks/`, `known_mods.txt`, `requirements.*`, `tests/`, `README.md`, MIT notice of lut-converter,
  own `.venv`) and launcher `~/a7iii-mods/add-look.sh`. Several cubes at once, names, `--replace`, `--list`, `--restore`, `--slog3/--rec709`,
  `--photo`, `--base` (alone: moves the looks to another pack), `--out`. State and comparison pictures: `tools/looks/my_looks/` (git-ignored,
  does not exist yet). Default output `experimental/looks_pack` (not created by me).
- Look table found by its magic. Known builds: f7e604d1 (author), d34e9678 (23 Dec), 2ee150b1 (24 Dec 00:09, 160,588 B).
- Tests: `cd ~/a7iii-mods/tools/looks; LOOKS_PACKS="$HOME/a7iii-lab/dev/experimental/fixes_test" .venv/bin/python -B -m unittest discover -s tests`
  : 25 run, 23 pass, 2 skipped there (no unicorn). Those 2 (the loader's own ARM check from core.bin) pass with
  `~/a7iii-lab/re_venv/bin/python -B -m unittest -v tests/test_loader_core.py`. Build 2ee150b1 is in no pack yet; checked by script: rebuilt bit for
  bit, ARM check accepts it with four own looks and refuses one changed byte.
- Error, photos / movies, average (CIEDE2000, against the camera model, not a real camera): identity 0.2/0.9, warm 0.4/1.0, teal-orange 0.4/1.2, bleach
  bypass 0.5/0.8, black and white 0.7/1.6, own S-Log3 grade 0.4/0.4, Sony LC-709 0.4/0.4, LC-709TypeA 0.4/0.5, Cine+709 1.0/1.0. Largest single errors
  (17 to 31) are very bright, purely coloured lamps in S-Log3. Model against 25 RAW+JPEG pairs: 0.86 average.
- Reader and detection run on all 108 cubes that come with Resolve: 4 S-Log3 accepted, 104 for other sources turned down with the reason.
- Test packs, files intact by `a7m3_loader.py check` (no camera connected): `dev/experimental/t_looks_new` (base fixes_test) and `t_looks`
  (base final_update_v2). Places: 17 Warm Evening, 29 Identity, 33 My Bleach Bypass, 34 S-Log3 Grade.

## Not done
Nothing of this has run in a virtual camera yet. My request got place 3 at 00:27:33 and was stopped seconds later, while the pack was still loading:
that says nothing about the pack. My virtual camera is switched off, but **place 3 is still marked as mine** (`emu/slots/3`). It blocks others until
somebody runs `zsh ~/a7iii-lab/tools/cam.sh free looks`.

## Next
1. `zsh ~/a7iii-lab/tools/cam.sh take looks ~/a7iii-lab/dev/experimental/t_looks_new` (background). If Film Sims 3D was rebuilt again: line in
   `known_mods.txt`, tests, and rebuild the pack: `add-look.sh --base PACK --state <scratch>/looks_work/state_new --out .../t_looks_new`.
2. MODS tab, Film Sims 3D (about the 6th entry), starts on 16: right = 17; from 17 down, down, right, right = 29; down = 34; left = 33. Pictures of the
   names, log `/tmp_bt/mods/film_sims_3d.log` without errors, then `<scratch>/looks_work/camcheck.py looks PACK PLACE` (look in the mod's memory,
   the firmware's live settings and the curve directory against the pack; written, not tried yet). Then Movie mode (key 5) and REC (key `r`), same check.
   Never key 4. Give the camera back afterwards. If there is room, the same with `t_looks` (author's build).
3. Compare the guide's words on the centre and MENU buttons with film_sims_3d.c (lines 1405 to 1560) and the camera.
4. `<scratch>/looks_work` holds data from the user's photos and from the firmware and should go at the end. Then the final report.

`<scratch>` = `/private/tmp/claude-501/s/658422414494/scratchpad`

## For the report
- `load-mod.sh` needs the name `looks` for `experimental/looks_pack` (the tool prints `./load-mod.sh looks` once that word is in it, else the long commands).
- A final Film Sims 3D that is not one of the three builds needs its line in `known_mods.txt`; until then the tool skips that pack and says so.
- Movies: seen in a recording by the owner on 7 Dec (E0867) and "camera-verified" in the repo's docs; against it the note "movie mode: open" in E0867
  (another build). The virtual camera shows the hook working during REC, not what the encoder gets. Only a test clip settles it, above all PP8 and Pro 422.
- By the model, the 56 shipped looks differ between photos and movies (about 5 on average), because they multiply Sony's matrix, which is another one in
  movies. Own looks replace the matrix (flags 0) and do not have this. From firmware state and calculation only.
- My slips: one `git grep` over the blobless clone `ext/bionz_alex` (stopped; 16 KB `tmp_pack_IT0NeA` left in its `.git/objects/pack`), and a pack
  unpacked into another agent's scratch folder `base` (my 15 files removed again after comparing them).
- At the pause a command of mine (these notes, a kill of my own queue process, `cam.sh free looks`) was refused by the safety check as a possible
  removal and did not run. I wrote the notes, stopped my own task and quit my own virtual camera instead. `cam.sh free looks` was not sent again,
  because it deletes the slot folder and the check wants a person for that.
