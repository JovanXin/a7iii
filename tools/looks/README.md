# Your own looks in the camera

`add-look.sh` takes a look from DaVinci Resolve (a `.cube` file) and puts it into Film Sims 3D, in the place of one of its 56 looks.
You then have it on the camera like the others: in the live picture, in JPEGs and in recorded video. RAW files stay as they are.

The tool only makes a new pack on your Mac. It never talks to the camera, and your usual packs stay unchanged.

**Not tried on a camera yet.** The new packs were only tested in a simulated A7 III. After the first load, take one photo and
one short clip and look at both on the computer before you rely on a look.

## 1. Make the look in Resolve

Decide first how you will film or take photos with it. That decides what you grade:

| | You grade | On the camera |
|---|---|---|
| **A: photos and normal video** | a JPEG or clip from your A7 III, taken with Creative Style *Standard* and Picture Profile *Off* | Picture Profile *Off* |
| **B: S-Log3** | a clip taken with Picture Profile *PP8* (S-Log3, S-Gamut3.Cine) | Picture Profile *PP8* |

For B, everything from the flat picture to the finished one has to be in the grade, including the conversion to Rec.709. Leave the
clip's data levels in Resolve on *Auto* (right-click the clip, Clip Attributes).

1. Grade the clip on the **Color** page. Only changes that treat the whole picture alike can go into a look: wheels, curves, contrast,
   saturation, colour balance. Windows, sharpening, noise reduction, grain, glow and vignettes are left out.
2. Right-click the clip's small picture on the Color page: **Generate LUT**, **33 Point Cube**. Give the file a clear name; for B with
   `SLog3` in it. (17 and 65 points work as well.)

## 2. Put it into a pack

1. Open **Terminal** and type `cd ~/a7iii-mods`, then Return.
2. Type `./add-look.sh` and a space, and drag the `.cube` file into the window. Add a space and a name in quotation marks, then Return:

       ./add-look.sh ~/Desktop/Evening.cube "Warm Evening"

   The first time it sets itself up, which takes about a minute.
3. The tool says what it takes the file for (A or B above), how close the camera will come, and in which place the look is.
   If it guesses wrong, add `--slog3` or `--rec709` behind the file.
4. A picture opens. In every field of the chart the left half is your cube and the right half is the camera. Below is one of your own
   photos: without the look, with your cube, and as the camera will show it. If the last two look alike, go on.

## 3. Load it

1. Connect the camera as always (USB Connection: *Mass Storage*).
2. Run the command that the tool printed at the end.

The camera forgets its mods when the battery is taken out for a while. Then load the pack again; the looks do not have to be made again.

## 4. Use it on the camera

1. Set the Picture Profile first: *Off* for A, *PP8* for B. The Creative Style does not matter; the look replaces it.
2. MENU, **MODS**, **Film Sims 3D**. The line in the picture shows the look and its number, for example `WARM EVENING (29/56)`.
3. Left and right go one look back or on, up and down five. It starts at 16 or at the look you used last.
4. The centre button keeps the look and closes the line. MENU leaves it.

## Everything else

    ./add-look.sh A.cube "Look A" B.cube "Look B"      several looks at once
    ./add-look.sh A.cube "Look A" --replace "GR_Vivid" in the place of this look (name or number)
    ./add-look.sh --list                               all 56 places, and which are yours
    ./add-look.sh --restore "Look A"                   puts the author's look back in this place
    ./add-look.sh --restore                            ... in all places
    ./add-look.sh --base experimental/final_update_v2  moves your looks to another pack, for example a newer one

Without `--replace` a new look takes the place of an extra black-and-white look or of the second version of another look. The same name
again replaces your earlier look of that name. Your looks and their comparison pictures are in `tools/looks/my_looks/`.

## How close it gets

The camera has a small colour table (405 points; a 33 point cube has 35,937), a brightness curve and a colour matrix. The tool puts the
contrast into the curve and the colours into the rest. It measures the difference in units where 1 is about the smallest one you can see
side by side and 5 is clearly another colour. Averages over evenly spread colours, very strong ones included:

| Look | Photos | Movies |
|---|---|---|
| No change at all | 0.2 | 0.9 |
| Warm | 0.4 | 1.0 |
| Teal and orange | 0.4 | 1.2 |
| Bleach bypass | 0.5 | 0.8 |
| Black and white | 0.7 | 1.6 |
| S-Log3 to Rec.709 with a soft contrast curve | 0.4 | 0.4 |
| Sony's own S-Log3 looks (LC-709, LC-709TypeA) | 0.4 | 0.5 |

Real pictures hold fewer strong colours, so they usually come out closer. Weakest are strong greens and cyans and, with S-Log3, coloured
lamps far brighter than the rest of the picture: a blue neon tube can come out clearly bluer than with the cube. A cube that changes
single colours in a narrow range does not fit into the camera; the tool then says so.

These numbers compare the cube with a calculation of what the camera does. That calculation was checked against 25 pairs of RAW and JPEG
from an A7 III: it meets the camera's own JPEGs to about 0.9 on average. Movies follow Sony's settings in the firmware, not measured clips.

## Good to know

- Use only one of Film Sims 3D, Arri Curves and Recipe Lab at a time, and no Picture Effect. In the author's packs they can restart the
  camera together. In our pack (`lab`) the second one refuses to switch on, and a Picture Effect pauses the look.
- The author of Film Sims 3D advises against using it with 6K.
- A look has fixed colours for daylight. Under warm lamps the camera normally corrects a little by itself (about 3 of the units above);
  with a look on, it does not. White balance works as always.
- D-Range Optimizer and very high ISO (from about 10,000) change the picture on top of the look. Turn D-Range Optimizer off for the
  closest result.
- For A, movies get the colours of your photos as their starting point. Sony's own movie colours differ slightly.
- `./add-look.sh` stops if the pack has a Film Sims 3D it does not know. A new version first needs a line in `known_mods.txt`.

## For the curious

The look table is found by its magic word `ZPLOOK01`; a look is 2604 bytes. Only looks and the three levels of checksums over them change
(each look, the table, the mod), then the checksums of the pack. Everything else stays byte for byte the same.

Tests, in `tools/looks`:

    .venv/bin/python -B -m unittest discover -s tests

With the Python package `unicorn` they also run the mod loader's own check (its ARM code, from your pack) on a changed mod.
`LOOKS_PACKS="folder ..."` in front tests the Film Sims 3D in further packs.

The curve and matrix part builds on `apps/lut-converter` of the prism project (MIT, `LICENSE-lut-converter.txt`). `FilmSims3D.mod` is by
nolan2628 (GPL-3.0) and not part of this folder: the tool changes the copy in your own pack. Keep such packs to yourself, or pass them on
only under that licence.
