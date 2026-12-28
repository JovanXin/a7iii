# Expo Lab (Sony A7 III, firmware 4.04)

A small read-out over the live picture that tells you how the exposure sits, for photos and for video. It only reads: no
hooks, nothing is stored in the camera, a battery pull removes it. Default: OFF.

```
EV +0.3   HI 1.2%   LO 0.0%   ROOM 0.4   173°
```

| Shown | Meaning | Colour |
|---|---|---|
| **EV** | The camera's own metered error in stops (its M.M. number): + = brighter than the camera would choose. In 1/3 steps, or 1/2 if your Exposure Step is 0.5. | orange: outside the metering range |
| **HI** | Share of the picture that is blown out | orange above 0 |
| **LO** | Share of the picture with no shadow detail | blue above 0 |
| **ROOM** | Stops you can still open up before the brightest part (0.2 % of the picture or more) blows out | |
| **MID** | Middle brightness: half of the picture is darker than this | |
| **173°** | Shutter angle in movie mode | black on orange: more than 1/3 stop away from 180° |
| `--` | The camera gives no value here | |

## Switch it on

1. MENU, go right to the **MODS** tab, go down to **Expo Lab**, press the centre button.
2. Press the centre button on **Mod Status**: it says ON.
3. Press MENU until the live picture is back. The strip stands at the bottom, above the shutter speed.
4. To switch it off: the same way, **Mod Status** OFF.

## Settings

MODS tab, **Expo Lab**, then down to the line, centre button, up or down, centre button. They work at once.

| Line | Choices (bold = default) |
|---|---|
| Meter | Off, **On** |
| Clipping | Off, **Auto**, Normal, S-Log3. Auto looks at the Picture Profile: S-Log3, S-Log2, HLG and Cine2 get their own clip level. |
| Shutter angle | Off, **On** (movie mode only) |
| Big histogram | **Off**, On. Orange line = clip level, blue line = black, thin line = middle grey. |
| Middle brightness | **Off**, On |
| Position | **Bottom**, Top |
| Size | Small, **Normal**, Large |

## Use it

**S-Log3 video, as bright as possible without blowing out**
1. Mode dial on Movie, exposure mode M, a fixed ISO, your S-Log3 Picture Profile.
2. Set the shutter so that the angle has no orange box (24p: 1/50 = 173°).
3. Open the aperture or take ND off until ROOM is about 0.3 and HI still says 0.0%.
4. If a lamp or the sun is in the picture, HI above 0 is normal: open up until only that blows out.

**S-Log3 video by middle grey**
1. Switch Middle brightness on.
2. Fill the picture with a grey card: MID 41% is Sony's level for middle grey. One stop brighter is about 50%.

**Photos, expose to the right**
1. Watch ROOM and HI while you turn the dials. ROOM 0.3 and HI 0.0% is the end for a JPG.
2. A RAW file holds more than the picture on the screen (often about a stop): HI may show a little.

## Good to know

- **HI, LO, ROOM and MID come from Sony's histogram, so from the picture on the screen.** Creative Style, Picture Profile and
  Live View Display count in. With Live View Display: Setting Effect OFF they do not show your exposure.
- The histogram knows brightness only. A single strong colour (a red LED, a blue stage light) can blow out earlier.
- Clip levels: normal video ends at code 255, S-Log3 at 224 (95 %). Both were measured in clips from this camera, the other
  gammas use Sony's published values. ROOM is given for normal pictures and S-Log3 only, `--` otherwise.
- **Photos with an S-Log3 profile:** the scale is not checked, take HI and ROOM as a hint.
- **Arri Curves on:** set Clipping to Normal, the curve is no longer S-Log3. A Film Sims look also changes the numbers.
- EV is `--` when the camera has no metering value. In M with ISO AUTO Sony shows no M.M. number; this mod shows one (seen in the
  virtual camera). What it is worth there only a real camera can tell: use a fixed ISO to be sure.
- The angle is not shown for S&Q (the camera's frame rate there is not read) and is `--` for 60i and Bulb.
- With Shot Lab on, set Position to Top: Shot Lab's status box uses the same place.
- It disappears in menus, Fn, playback and picture review.
- If HI and LO stay `--`, press DISP until Sony's own histogram shows: then Sony switches the numbers on itself. Please tell
  me if that is needed.

## What was tested, and how

**Nobody has tried this mod on a real camera yet.** Checked on 24 Dec 2026:

- **Simulated** (the finished mod in a processor emulator, on Sony's real 4.04 code): all numbers against values worked out
  separately, every setting, changed firmware is refused. The clip levels come from clips of a real A7 III.
- **Virtual camera** (the real firmware running on a Mac): the button steps, strip at the bottom and at the top, all sizes, frame of
  the big histogram, half press, movie mode with the angle (1/30 at 60p: 719°). Menu, playback and the Fn menu are not covered.
  After OFF the picture is the same as before, pixel for pixel. One repaint costs 1.2 ms at most. Switched on together with twelve other mods of the pack: no fault, a photo reached the card, and after switching all of them off the picture was the same as before.
- **Open:** HI, LO, ROOM, MID and the graph with a real picture (the virtual camera has no histogram, they stay `--` there), the
  meter in A, S and movie, a running recording.
