# Recipe Lab: 77 colour recipes made of Sony's own settings

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

A recipe sets the camera's own Creative Style, white balance, D-Range Optimizer and Picture Effect.

**These are real camera settings, so they stay when the battery is out.** OFF does not bring *your* old settings back: it sets the factory look (Standard 0/0/0, Auto
white balance, Picture Effect Off, DRO Auto). Note your own settings before the first use.

## How to use it

1. MENU, tab **MODS**: **Film Sims 3D** must be OFF (one colour mod at a time).
2. Switch **Recipe Lab** ON. The menu closes and a banner shows the name of the recipe.
3. While the banner is up:

| Button | What it does |
|---|---|
| Left, Right | one recipe back, one on |
| Up, Down | the brand before, the next brand |
| Centre | keeps this recipe and gives the buttons back to the camera |
| MENU | the same, and opens the menu |

4. After **10 seconds** without an arrow the banner goes by itself and the buttons belong to the camera again. The recipe stays.
5. To choose again: MODS, Recipe Lab OFF, then ON.

If a look of Film Sims 3D is on, it refuses: banner `[RECIPE LAB] OFF - FILM SIMS 3D ON`, page **ERR**, nothing changed. Switch the look OFF, press once to clear
the ERR, press again to switch it on. While a mod reads ERR its page does not open: Enter on its line in the list is the next press.

Log: `/tmp_bt/mods/recipe_lab.log`.

## What was tested

The recipes are voxivoid's work (GPL-3.0) and were checked on the author's camera. New since then, and **never tried on a real camera**: refusing under a look,
true ERR and ON, the lock after 10 seconds, no banner pieces left on the screen. Simulated tests with the mod's own machine code; what was seen in the
virtual camera is in `notes/mod_fixes.md`.

Build: `build_recipe_lab.py` (`--no-install` keeps it out of `components/`), tests: `test_recipe_lab_unicorn.py`.
