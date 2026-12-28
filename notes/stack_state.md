# Mac stacking tool: state, 24 Dec 2026 (finished)

**Published:** `~/a7iii-mods/tools/stack/` (code, tests, README.md), launcher `~/a7iii-mods/stack-photos.sh`. 13 modes: hdr, focus, hdrstack, nd,
trails, light, gnd, double, motion, best, timelapse, highres, clean, plus auto. Nothing committed.

**Working copy:** `~/a7iii-lab/stack/dev/`, the same files. Change things there, test, then `~/a7iii-lab/stack/publish.sh` (copies changed files only).

**Tests:** `cd ~/a7iii-mods; tools/stack/.venv/bin/python tools/stack/tests/run_all.py [-v] [names]`, about 5 minutes, two at a time.
Random test over all modes: `cd ~/a7iii-lab/stack; . ./env.sh; $PY fuzz1.py FIRST_SEED COUNT` (150 series, 750 runs: no program error).
Full-size series: `$PY full.py burst|focus|stack|night|bracket N`, then `./run1.sh NAME MODE FILES` (time and peak memory into `full_results.txt`).

## Fixed on 24 Dec after the pause at 08:43
- `trails` stopped with an error for about a quarter of all lens/interval combinations (search window with a fractional size). It was in the
  published version until about 09:38.
- `highres`: the "times finer" number was up to 1.59 times too high. Now a careful lower limit: 0 of 36 cases above the truth (0.73 to 1.01 of it).
- `hdr`: dark band beside very bright areas (now a local Laplacian filter instead of exposure fusion), grey strip at the edge of hand-held series.
- `trails`, `light`: hot pixels under a star trail or a light stayed visible; their places are now learned from the whole series.
- `motion`: 24 photos of 24 MP (its maximum) need 2.4 GB; before, 20 needed 2.7 GB.
- A mistyped mode name gets a suggestion.

## Never tried
- A real bracket, focus, star, lamp or burst series from the camera. Compressed ARW written by the camera (made-up ones work).
- Lightroom, Photoshop, DaVinci Resolve with the results.

## Private copies
`stack/real` and `stack/out` are deleted (16 files, compared byte for byte with the originals first). The originals were only read.

## Refused step
One `rm -rf` with a folder name computed by the shell was refused by the safety check and not repeated.
