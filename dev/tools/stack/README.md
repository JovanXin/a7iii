# Finish your photo series on the Mac

`stack-photos.sh` turns a series of photos into one picture: what Olympus and Panasonic cameras do in the camera. The series can come
from Sony's own drive modes, from your hand on the focus ring, or from the Shot Lab mod.

| Mode | You take | You get |
|---|---|---|
| `hdr` | a bracket: 3 to 9 photos, darker and brighter | detail in the bright and the dark parts; double images of moving things removed |
| `focus` | 5 to 150 photos, each focused a little farther | one picture that is sharp from front to back |
| `hdrstack` | darker and brighter photos at every focus position | sharp from front to back, with detail in the bright and the dark parts |
| `nd` | 8 to 64 or more of the same photo | a long exposure in daylight: smooth water, empty squares (Live ND) |
| `trails` | 30 or more long exposures of the night sky | star trails without gaps, sky not brighter than in one photo (Live Composite) |
| `highres` | 8 to 20 photos held in your hands | a picture 1.5 or 2 times larger with finer detail (hand-held high resolution) |
| `clean` | 4 to 16 photos at high ISO | much less noise |
| `vanish` | 5 to 20 photos of one scene from a tripod, some seconds apart | the empty place: people and cars that passed are gone |
| `pano` | 2 to 12 overlapping photos, turning to one side or up and down | one large panorama |
| `light` | photos of a dark place with lamps, a torch, cars, fireworks | all the lights in one picture, the dark parts without extra noise |
| `gnd` | a bracket of a bright sky over dark land | the sky darker and the land as it is, like a graduated grey filter (Live GND) |
| `double` | 2 to 9 photos of anything | the photos laid over each other (multiple exposure) |
| `motion` | a burst of something that crosses the picture | the skater, bird or child several times in one picture |
| `best` | a burst, or photos saved by the Pre-Capture mod | copies of the sharpest few, each from another moment |
| `timelapse` | 100 or more photos, one every few seconds | a video without flicker, ready for DaVinci Resolve |

Your photos are never changed. Results go into a new folder `stacked` beside them. If they are on a memory card or in a folder where nothing
can be saved, the results go into `Pictures/stacked`.

## Use it

1. Copy the photos from the card to the Mac.
2. Open **Terminal**. Type `~/a7iii-mods/stack-photos.sh` and a space, drag the folder into the window, press Return.
3. The tool says which series it found, makes the clear ones and asks about the others. With `--show` it only says what it found.

If you know what you want, name the mode and give it the photos: drag them in, or write the first and the last one:

    ~/a7iii-mods/stack-photos.sh focus ~/Pictures/2026/flower/DSC00012.ARW..DSC00020

The first run sets the tool up (about 250 MB, needs the internet once). All options: `~/a7iii-mods/stack-photos.sh --help`

## Take the photos

For every series: RAW or RAW + JPEG (the RAW is used), and nothing that changes between the photos. Dial on **M**, a fixed ISO and a fixed
white balance are the safe choice. On a tripod: MENU, Camera Settings2, **SteadyShot: Off**.

### HDR

1. Drive mode **Cont. Bracket**, for example *2.0EV 3 Image*. The bracket order (Camera Settings1, Bracket Settings) does not matter.
2. Hold the shutter button down until the bracket is complete. Hand-held is fine.
3. Or Shot Lab, Mode **HDR bracket**.

### Focus stack

1. Tripod, lens on **MF**, aperture about f/5.6 to f/8.
2. Focus on the nearest point that must be sharp. Take a photo, turn the focus ring a little farther, take the next, until the farthest
   point was sharp once. Small steps: the sharp zones must overlap.
3. Or Shot Lab, Mode **Focus stack**, which moves the focus for you. All its directions work, **Both ways** too.

### HDR focus stack

1. Shot Lab, Mode **HDR stack**: it takes the normal, a darker and a brighter photo at every focus position. Tripod, lens on **AF**.
2. By hand: at every focus position a small bracket (**Cont. Bracket**, *3 Image*), always with the same steps.
3. `hdrstack` merges the exposures of each position first and joins the positions then. One lost photo does no harm.

### Long exposure (ND)

1. Tripod. Choose a slow shutter speed, 1/10 s to 1 s, so that moving water is already soft in one photo.
2. Drive mode **Cont. Shooting**. Hold the shutter button (or lock it on a cable release) for 16, 32 or 64 photos.
3. 16 photos equal a 4-stop ND filter, 64 photos 6 stops. Take 64 and choose later: `--stops 4` uses the first 16.

### People and cars disappear (vanish)

1. Tripod, **M**, fixed ISO and white balance. 5 photos at least, 9 to 20 are better.
2. Leave so much time between the photos that everyone has moved on by more than their own size: some seconds for walkers.
3. Every place shows what it showed in most photos. Whoever stands still in more than half of them stays.

### Panorama (pano)

1. Turn the camera (best about the lens, level), from left to right, right to left, up or down. Upright photos give a taller picture.
2. Each photo shows about a third of the one before. Keep exposure and focus fixed (**M**, **MF**) if you can; steps in exposure
   are evened out.
3. Stay on one spot: when you walk, near things shift against far ones and seams can show.
4. The result keeps the full resolution and is cut to a clean rectangle.

## For apps: `--app`

With `--app` the tool never asks and prints only JSON lines: progress `{"text", "part"}` (part 0 to 1, -1 = unknown), then
`{"done": [files], "show": file, "notes": [...]}`, or `{"error": text}` with exit code 1. Stopped (Ctrl-C, SIGTERM) or failed runs
leave no files. Focus series (`focus`, `hdrstack`) also get `depth.png`, named in `"depth"`: grey, at most 480 pixels, turned like
the picture; the value is the number (from 0, in the order of file time and name) of the photo sharpest there, 255 = unsure. For
`hdrstack` it is the number of the first photo of that focus position.

Beside `depth.png` there are three more files for **refocus**: a web page shows any tapped point sharp and the rest softly blurred.
Nothing is made up: the page only blurs the finished picture, more where the depth is farther from the depth of the tapped point.
They are not listed in `"done"`; their names follow that of `depth.png` (`depth_2.png` goes with `depth_2_refocus.json`).

- `depth_refocus.jpg`: the finished picture, 1600 pixels wide (smaller if the picture is), a few hundred kB.
- `depth_refocus.png`: grey, the same size and direction. 0 = focused as at one end of the series, 255 = as at the other. Places without
  detail take the value of the nearest place with some, so these are guesses of the depth.
- `depth_refocus.json`: `{"version":1,"picture":…,"depth":…,"width":…,"height":…,"photo":[256 numbers]}`; `photo[value]` is the number
  (as in `depth.png`) of the photo focused at that depth value.

To show a tapped point: read `v0` there in the depth picture and blur each pixel with a radius that grows with `|v - v0|`.

### Star trails

1. Tripod, **MF** on a bright star, for example 30 s, f/2.8, ISO 1600.
2. Camera Settings1, **Long Exposure NR: Off**. Otherwise the camera pauses after every photo as long as it exposed.
3. Camera Settings1, **Intvl. Shoot. Func.**: Shooting Interval 32 s, Number of Shots 60 or more. (Sony counts the interval from start to
   start.) Or a locked cable release with Cont. Shooting, or Shot Lab, Mode **Photo series**.
4. The tool closes the short gaps along the path of the stars. Useful options: `--comet` for trails that fade out, `--ground average`
   to keep passing headlights off the land, `--ground PHOTO` to take the land from another photo, for example one from dusk.

### Light painting, car lights, fireworks

1. Tripod, **MF**, a dark place. For example 10 s, f/8, ISO 200. The place itself may stay almost black.
2. Drive mode **Cont. Shooting** with a locked cable release, or the self-timer photo by photo. Draw with the lamp, light one part after
   the other with a torch, wait for the next car or rocket. Photos that went wrong are simply left out later.
3. `light` keeps every light at the brightness it had in its photo. Many photos do not make the dark parts brighter or noisier.

### Graduated filter (GND)

1. Take a bracket as for HDR. One darker photo is enough, too: the land right in the first one, the sky right in the second.
2. `gnd` looks for the line between the bright and the dark side by itself and tells you where it put it, how it is tilted and how many
   stops the sky was darkened.
3. Not right? Say it yourself, for example `gnd --line 40 --angle -3 --stops 2 --edge soft` and then the photos: the line 40 percent from
   the top, the left end a little lower, 2 stops, a soft change. `--dark bottom`, `left` or `right` darkens another side.

### Time-lapse

1. Tripod, **MF**, a fixed white balance. **M** if the light stays the same; **A** at sunset, so that the exposure follows the light.
2. Camera Settings1, **Intvl. Shoot. Func.**: for example Shooting Interval 5 s, Number of Shots 300. That is 10 s of video. Short intervals
   (2 to 5 s) for clouds and people, long ones (20 s and more) for stars and shadows.
3. `timelapse` evens out the brightness from photo to photo and writes `DSC00012_timelapse.mov`: ProRes 422 HQ, 30 pictures per second,
   3840 x 2560. Drag it into DaVinci Resolve. The picture is higher than 16:9, so you can move it up and down there. `--wide` cuts it to
   16:9, `--fps 24` and `--size hd` or `full` change the rest. 300 photos make a file of about 1.5 GB.

### Multiple exposure

1. Take 2 to 9 photos, all level or all upright. For the moon over a town: one photo of the town, one of the moon against the black sky.
2. `double` shows the brightest of every place. Other ways: `--blend add` (the light adds up, as on film), `average`, `screen` (adds up, but
   bright parts do not burn out) and `darken`.

### Motion picture (the skater several times)

1. Tripod, or stand still. Do not follow the subject: the background must stay the same, the subject crosses the picture.
2. **M**, 1/500 s or faster, **MF** on the place where it will pass. Drive mode **Cont. Shooting**, Hi for fast and Lo for slow things.
3. Hold the shutter button until it has left the picture.
4. `motion` shows it as often as it fits without covering itself, the newest on top. `--count 5` sets how often, `--everything` takes all
   things that move and not only the main one.

### The sharpest of a series

1. Take any burst (**Cont. Shooting**), or use the photos that the **Pre-Capture** mod saved: the ones from before you pressed are in the same
   folder, without a gap in the numbers.
2. `best` copies the sharpest 5 into the folder `stacked/DSC00012_best`, RAW and JPEG together. They come from different moments of the series.
   `--count 3` copies 3.
3. It tells how much blurrier each photo is than the sharpest: *+2 px* means about 2 pixels more blur. You see that at 100 %, hardly in a
   print. If something moves in the series, its own blur counts, too.
4. Look at the copies before you delete anything: the tool measures sharpness, not closed eyes or a better pose. It never deletes a photo.

### High resolution and less noise

1. **In your hands, not on a tripod**: the tiny movements are what brings the extra detail. 1/250 s or faster for `highres`.
2. Drive mode **Cont. Shooting: Hi**. Hold the button for 16 to 20 photos, about two seconds. For `clean` 4 to 16 are enough.
3. `highres` measures on your photos how much finer the detail became and tells you. It rather says too little: the more photos, the closer
   it gets to the truth. On a tripod it cannot gain any detail.

## What you get

- `DSC00012_hdr.tif`: 16 bit, for Lightroom and Photoshop, and `DSC00012_hdr.jpg`. Date, lens and settings come from the first photo.
- For `hdr` also `DSC00012_hdr_32bit.tif` with all the light for your own editing. It is large; `--no-32bit` leaves it out.
- The colours are a neutral conversion of the RAW with the camera's white balance, not Sony's Creative Style.
- A second run never replaces the first: it writes `DSC00012_hdr_2.tif`.

## What auto recognises

- **Bracket:** the exposure steps repeat, in any order: Sony's 0 − + and − 0 +, Shot Lab's 0 − + − +. Several brackets in a row are told apart.
- **Focus series:** the sharp zone travels through the picture. Four photos or more.
- **Night series:** ten or more photos of 4 s or longer.
- **Time-lapse:** 20 or more photos at even intervals. If the exposure followed the light, it makes the video; otherwise it asks, because the same
  photos can become `nd` or `clean`.
- **The same photo many times:** could become `clean`, `highres` or `nd`, so it asks.
- **Burst:** a second or less between the photos. It asks: `best`, `motion`, `clean` and others. Two bursts in a row are two series.
- **HDR focus stack:** brackets whose sharp zone moves from one to the next.
- **A photo is missing** (deleted, or lost): the series is still recognised, and it says so.
- **RAW and JPEG mixed:** the RAW is used. A photo of which only the JPEG is left is taken out of a RAW series, and it says so.
- Photos belong together when they show the same scene and are less than about 35 s apart. Is a series cut in the wrong place? Give the
  photos themselves, first and last.

## Limits

- `focus`: thin, pale things right in front of a strong edge can partly vanish. Look at hairs and wires at full size.
- `hdr`: what moved is taken from one photo. Where that one was blown out and no darker photo shows the place, for example in a strip at the
  edge after a hand-held series, the tool fills in the brightness of the surroundings. Detail that no photo has cannot come back.
- `gnd`: a mountain or a tree that crosses the line gets darker with the sky, as with a real filter. `hdr` treats every part by itself.
- `light`: the camera must not move. Photos are not lined up in this mode.
- `trails`: gaps are only closed where the stars move evenly. Planes and cars keep their gaps.
- `motion`: two things that touch each other are taken together, shadows come along. It does not work when you follow the subject.
- `best`: if you follow the subject, the sharpness of the whole picture counts, because the two cannot be told apart then.
- JPEG works, but RAW gives more: bright parts can be saved, and colours stay cleaner.

## Time and memory

With RAW photos of 24 MP on a Mac with M4 and 16 GB that was busy with other things at the same time. The memory hardly grows with the
number of photos (measured with twice to ten times as many).

| Mode | Photos | Time | Memory |
|---|---|---|---|
| `hdr` | 9 | 24 s | 1.8 GB |
| `gnd` | 3 | 7 s | 1.8 GB |
| `focus` | 20 | 1 min | 1.5 GB |
| `focus` | 150 | 6 min | 1.5 GB |
| `hdrstack` | 21 | 42 s | 1.6 GB |
| `trails` | 20 | 39 s | 0.9 GB |
| `highres` | 20 | 1 min 42 s | 1.4 GB |
| `clean` | 20 | 1 min 8 s | 1.4 GB |
| `nd` | 20 | 26 s | 1.0 GB |
| `light` | 20 | 22 s | 1.0 GB |
| `motion` | 24 (it never uses more) | 46 s | 2.4 GB |
| `best` | 20 | 32 s | 1.2 GB |
| `timelapse` | 20 | 18 s | 0.8 GB |
| `double` | 9 | 7 s | 1.0 GB |
| `vanish` | 20 (made-up files) | 21 s | 1.5 GB, and 1.5 GB of disk while it works |
| `pano` | 12 (made-up files) | 40 s | 3.1 GB, and 0.8 GB of disk while it works |

## How it was tested

With made-up series whose right answer is known (`tests/`), and by looking at the results. In decibels (dB) more is better, 6 more means half
the error; in stops less is better.

| Mode | Made-up series | Simple method | This tool |
|---|---|---|---|
| `hdr` | 3 photos, −2/0/+2, hand-held | 0.67 stops error (one photo) | 0.14 stops |
| `focus` | 8 photos at low ISO; 20 at high ISO | 38.1 dB; 33.8 dB (sharpest pixel) | 38.4 dB; 36.8 dB |
| `hdrstack` | 7 positions, −2/0/+2 | 0.27 stops error (focus stack of the normal photos) | 0.06 stops; 0.07 with two photos lost |
| `nd` | 16 photos, tripod | 35.0 dB (one photo) | 39.3 dB; 39.5 possible |
| `trails` | 20 photos | 30.9 dB (lighten) | 46.1 dB; hot pixels repaired, nearly invisible even under a star trail |
| `highres` | 8 photos; 20 photos, 2 times larger | 37.9 dB (one photo enlarged) | 41.3 dB; 44.1 dB |
| `clean` | 8 photos, high ISO | 34.4 dB (one photo) | 38.0 dB |
| `light` | 12 photos, moving lamps | 32.2 dB (lighten) | 40.1 dB |
| `gnd` | 3 photos, −2/0/+2, 3 stops | 23.5 dB (one photo darkened) | 35.7 dB; 60 of 60 horizons found |
| `timelapse` | 40 photos | flicker 0.051 to 0.072 stops | 0.0006 to 0.002 stops, measured in the finished video |
| `motion` | 10 to 18 photos, 4 or 5 places shown | 17 to 26 dB (lighten or darken) | 38 to 45 dB, as clean as a single photo |
| `best` | 12 to 14 photos with known blur | | the photo it puts first has 0 to 0.9 px more blur than the sharpest; blur found to about 1 px |
| `double` | 3 photos | 35.7 dB (noise of one photo) | 35.2 to 39.7 dB: nothing added but the photos' own noise |

**Never tried so far:**

- A real series from your camera: bracket, focus series, stars, lamps or burst. There was none to try. Only `clean`, `focus` and `best` have seen
  copies of a few of your photos.
- Compressed RAW files from a camera. Your photos were all uncompressed. Compressed files made up for the test work as well as uncompressed ones.
- The video in DaVinci Resolve, the pictures in Lightroom and Photoshop.

To run the tests, open the folder `a7iii-mods` in Terminal and type `tools/stack/.venv/bin/python tools/stack/tests/run_all.py`. They take about
5 minutes, two at a time, so that you can go on working. A name behind it runs one test (`hdr`), and `-v` shows what they measured.
