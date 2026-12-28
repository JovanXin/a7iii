# Frame Lab

Lines over the live view that help to frame a photo, for the Sony A7 III (ILCE-7M3) with firmware 4.04. RAM only: pulling
the battery removes it. It is OFF until you switch it on. No setting of the camera is changed and no code of Sony's is
patched.

- **Lens lines**: what a 35, 50, 75, 85 or 135 mm lens would see from where you stand, with the number at each frame. Only
  lenses longer than the one on the camera are shown. "APS-C" shows what the camera's own APS-C mode would keep.
- **Picture shapes**: 1:1, 4:5, 5:7, 16:9, 2.39:1 and 9:16, as lines or with the outside darkened.
- **Grids**: golden ratio, diagonals, centre cross, 6 x 4 squares, golden spiral.

## Switch it on

1. Load the pack from the Mac and wait until the camera shows the live view again.
2. Press **MENU**.
3. Turn the control wheel, or press its right side, until the last tab **MODS** is open.
4. Press the lower side of the wheel until **Frame Lab** is marked. Press the **centre button**: its page opens.
5. **Mod Status** is marked. Press the **centre button**: it says ON.
6. Press **MENU** until the live view is back. Frames for 35, 50 and 85 mm are on the picture (with a longer lens only the
   ones that are longer still).

To change something: steps 2 to 4, mark a line, press the centre button, choose, press the centre button.
To switch it off: steps 2 to 5; Mod Status says OFF.

## Settings

| Line | Choices (first setting in bold) |
|---|---|
| Lens lines | Off, **35 50 85**, 50 85 135, 35 50 75 85 135, APS-C, All + APS-C |
| Lens without chip | 20, **24**, 28, 35, 50, 85 mm: used only when the lens does not tell the camera its focal length |
| Picture shape | **1:1**, 4:5, 5:7, 16:9, 2.39:1, 9:16 |
| Show the shape | **Off**, Line only, Outside 25%, 50%, 75% darker, Outside black |
| Turn shape, spiral | **No**, Quarter, Half, Three quarters. A quarter turn makes 5:4 out of 4:5 and so on. Each step moves the end of the spiral to the next corner, clockwise |
| Grid | **Off**, Golden ratio, Diagonals, Centre cross, Fine 6 x 4, Golden spiral |
| Line colour | **White**, Yellow, Red, Green, Cyan, Black |
| Line strength | Faint, Soft, **Medium**, Strong, Thick |

A grid fills the picture shape when one is shown, otherwise the whole picture.

### Three ways to use it
- **Which lens next?** Lens lines "35 50 75 85 135", everything else Off. Zoom out, compose with the frames.
- **Instagram portrait**: Picture shape 4:5, Show the shape "Outside 50%". The photo itself stays 3:2: crop it on the Mac.
- **Spiral**: Grid "Golden spiral", then "Turn shape, spiral" until it ends where your subject is.

## Good to know

- The lines follow the picture in 3:2 and 16:9, on the monitor, in the viewfinder and over HDMI, with APS-C mode and with
  digital zoom (a 24 mm lens zoomed to 1.5x counts as 36 mm).
- Every line has a thin dark edge, so you also see it on bright parts of the picture (black lines have a light edge). With
  nearly everything switched on at once there is no room for all edges, then some lines have none.
- They disappear in the menu, in playback, while a photo just taken is shown, with the focus magnifier and while a video is
  being recorded.
- Movie mode has lens lines and grids. Picture shapes for video, thirds and social media guides are in Cinema HUD; both
  mods can be ON together, Cinema HUD's lines stay on top. The rule of thirds for photos is Sony's own: Grid Line.
- When you turn a zoom ring the frames follow within about a quarter of a second.
- Where frames would be tiny (lenses below 20 mm) a line can run behind a number.
- The lines are only on the screen. They are never in the photo or the video.
- The frames are drawn from the focal length the lens reports, which is rounded: expect the real lens to differ by a few
  percent, more when you focus close.
- The mod does not notice that you hold the camera upright. Use "Turn shape, spiral".

## If something looks wrong

- **ERR** behind the name in the MODS list: the camera's software is not the one this mod knows, or another mod is in the
  way. Nothing was changed. Press the centre button once to clear it.
- Lines at the wrong place: switch the mod OFF and send the log, `/tmp_bt/mods/frame_lab.log` (the pack's `logs` command
  fetches it). `fl_view` holds which screen and picture shape the camera reported and the focal length in 0.1 mm.

## What was tested, and how

**Nobody has tried this mod on a real camera yet.** Checked on 24 Dec 2026:

- **Simulated** (the finished mod in a processor emulator, on Sony's real 4.04 code): every choice of every setting, photo and
  movie, with nearly everything off and nearly everything on; changed firmware is refused. 14 versions broken on purpose were all
  noticed.
- **Virtual camera** (the real firmware running on a Mac): the button steps above; lens lines, all five grids, 4:5 with the outside
  darker, thick black lines, everything at once; dial on M and on Movie. Menu, playback and the Fn menu stay on top and readable.
  After OFF the picture is the same as before, pixel for pixel. Switched on together with twelve other mods of the pack: no fault, a photo reached the card, and after switching all of them off the picture was the same as before.
- **Open**, because the virtual camera cannot show it: frames that follow a zoom ring (it has no lens), how well they match your
  lenses, viewfinder, HDMI, focus magnifier, a running recording.
