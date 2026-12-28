# Cinema HUD: red recording frame and crop guides

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

Draws on the screen only. Nothing of it is in the clips.

## How to use it

1. MENU, tab **MODS**, open **Cinema HUD**.
2. Choose what you want:

| Line | Choices, **bold** = at the start |
|---|---|
| Red Frame | Off, Thin, **Medium**, Thick: a red frame while the camera records |
| Frame Blink | **Off**, On |
| Social Guide | **Off**, 1:1, 4:5, 9:16: a yellow frame that shows the crop |
| Guide Area | **Auto**, 16:9 video, Open Gate 3:2: what the crop is measured from; Auto notices Open Gate by itself |

3. **Mod Status: ON**.

With the mod **Fn Tiles** the guides and a grid can also be changed from the Fn menu.

If the page says **ERR** after ON, the camera will never call the drawing, so nothing would appear. Press Enter on its line in the list once to
clear it. The reason is in `/tmp_bt/mods/cinema_hud.log`.

## What was tested

Frame and guides are the author's work and were checked on his camera. New since then, and **never tried on a real camera**: the red frame goes away when the
recording stops (before, it could stay until something else redrew the screen; public issue #12), also with Frame Blink, and the ERR. 28 simulated tests;
what was seen in the virtual camera is in `notes/mod_fixes.md`.

Build: `build_cinema_hud.py`, tests: `test_cinema_hud_unicorn.py`.
