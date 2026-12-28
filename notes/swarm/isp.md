# isp: their "Arrivederci" 3-stage look against Film Sims 3D  (DONE, 25 Dec)

## FOR THE MASTER PACK (25 Dec): NOTHING from the two Arrivederci branches goes in
- A7 III 3-stage port confirmed on a real camera? NO. Only their Unicorn tests; their docs say "pending owner camera test". One commit (9dc07fa, 18 Dec),
  only on feature/arrivederci-live-a7m3, never merged to main. arrivederci-3stage-a7m3 (ffa4d00) is a research document, no code.
  (Arri Curves in final_update_v2 is the older curve-only port, once named Arrivederci.mod; that one is already in.)
- Shares memory with final_update_v2: YES. Film Sims 3D: same key hook 0x06b23f9c, same RAM 0x04860000..0x04867fff, same colour vtables 0x04725618/38,
  same gamma directory 0x047293A0. Recipe Lab reads 0x04860000 to see whether a look is on. Arri Curves writes curve 31 (0x03E7D90C), which their mod
  checks only when it is switched on. False Color: no common address found by grep of its source.
- Separate mod, off by default? Not as built: the key hook clashes with Film Sims 3D (their own matrix: cannot be packed together). Moving the hook would be
  new, untried code. Leave it out.
- Registers: it writes no hardware register itself; the firmware loads them from the changed colour fields. Its matrix / forced table / curve id 31
  contents were never run on a camera, so: left out.

| mod | same bytes as theirs | our patch | reason | risk on the real camera |
|---|---|---|---|---|
| ArrivederciCinema | not included | none | never on a camera, clashes with Film Sims 3D, worse colour by calculation | (would be high) |

## Verdict: leave it. Nothing to port; our add-look.sh already loads own .cube looks (S-Log3 too).

## Measured (dev/port/isp/measure.py; CIEDE2000, average of 5 cubes: S-Log3 to 709 + built-in looks 16,19,23,53,51)
| | mean | 95% | worst |
|---|---|---|---|
| Film Sims 3D, our tool's fit (our camera model) | 1.10 | 2.98 | 11.2 |
| three-stage, by their own model | 2.06 | 5.61 | 19.9 |
| three-stage in our camera model (exact / Standard colour numbers) | 4.38 / 4.72 | 9.2 / 11.0 | 26 / 32 |
| same with the camera matrix put back (they do not) | 3.66 | 7.98 | 20.2 |
Both sides are models. Ours checked on 25 RAW+JPEG pairs (photo side); movie side never measured.

## Why it is worse on the camera (only read + our model)
- Matrix REPLACES the camera matrix (flags = FORCE_LUT_WRITE only, no MATRIX_MUL) but is only S-Gamut3.Cine->709.
- COEF8 not in ch_mask: the camera's own colour numbers stay, fitter assumes plain 709 Y/Cb/Cr.
- Fitter's table is evenly spaced; camera stretches colour near grey (our model, STRETCH 5.7).
- Their knot positions (from EC record 31) agree with ours within about 5 %; LUT permutation identical to our SLOTS.

## Safety (only read)
Writes: tmpfs log + color_engine_owner; PA 0x04860000 (16K) + 0x04864000 (16K); CC vtables 0x04725618 (32 B), 0x04725638 (92 B); EC_DIR 0x047293A0 (288 B);
per frame coord_out +0x0C..0x18 LUT fields, +0x50 matrix, aux+0xAE; libObj gfxeng +0x22C/+0x231; hook EventManager::push+0x14. No /setting, preload, flash, registers: rule 1 kept.
Gaps: no Picture Effect guard (ours has it), no Picture Profile/mode check (photo and every profile), owner file is read by nobody else, OFF waits a fixed 120 ms
(if the colour hook is not being called then, fields may keep the look), recording lock only blocks preset change, not OFF.

## Status of evidence
Their docs (18 Dec): Unicorn 4/4; real camera NOT tested (live view, recorded colour, power-off, long record all open). Not in their main / camera-tested pack.

Code: dev/port/isp/measure.py rewrites the maths of their fit_cube_a7m3.py (GPL-3.0) from reading; uses our tools/looks camlooks. No mod built.
