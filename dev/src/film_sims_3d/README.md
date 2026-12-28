# Film Sims 3D: 56 colour looks in photos and video

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

The look is calculated by the camera's own colour hardware, so it is in the live picture, in JPEGs and in the video.

## How to use it

1. MENU, tab **MODS**: **Arri Curves** and **Recipe Lab** must be OFF (one colour mod at a time).
2. Switch **Film Sims 3D** ON. The menu closes and a banner shows the name of the look.
3. While the banner is up:

| Button | What it does |
|---|---|
| Left, Right | one look back, one on |
| Up, Down | five looks back, five on |
| Centre | keeps this look and gives the buttons back to the camera |
| MENU | the same, and opens the menu |

4. After **10 seconds** without an arrow the banner goes by itself and the buttons belong to the camera again. The look stays.
5. To choose again: MODS, Film Sims 3D OFF, then ON. OFF takes the look out.

A **Picture Effect** chosen in Sony's menu comes first: the look steps aside (`[3D LUT] OFF - PICTURE EFFECT ON`) and returns when the effect is off.

## If it does not start

The banner says why, the page says **ERR**, and nothing was changed. The first button you press clears the banner. In MODS press once to clear the ERR, then
again to switch it on. While a mod reads ERR its page does not open: Enter on its line in the list is the next press.

- `[3D LUT] OFF - ARRI / S-LOG3 EXT ON` or `RECIPE LAB ON`: switch that one OFF first (S-Log3 Ext changes the same curve table as Arri Curves).
- `[3D LUT] NOT INSTALLED (ERR 25)`: the place in memory it needs is not empty. Usually the battery was out too briefly. Power
  switch OFF, battery out, switch ON for 5 seconds, switch OFF, wait 10 seconds, battery in, load the mods again.

Log: `/tmp_bt/mods/film_sims_3d.log`.

## What was tested

The looks are nolan2628's work (GPL-3.0) and were checked on the author's camera. New since then, and **never tried on a real camera**: the check for the other
colour mods, stepping aside for a Picture Effect, true ERR and ON, the lock after 10 seconds, no banner pieces left on the screen. Simulated tests with the
mod's own machine code; what was seen in the virtual camera is in `notes/mod_fixes.md`.

Build: `build_film_sims_3d.py` (`--no-install` keeps it out of `components/`), tests: `test_film_sims_3d_unicorn.py`.
