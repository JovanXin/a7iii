# Raw video on the A7 III, in plain words

28 December 2026, evening. For the technical version, see `RAW_VIDEO_README.md` in this folder.

**It works. On 28 December your camera filmed raw video three times: 1,005 frames, up to 32 seconds in one go, none lost.** The normal clips recorded beside them were fine.

## What raw video is
Normally the camera turns what the sensor saw into a finished picture: it shrinks it, sets the colours, cuts it down to 8 bits (256 brightness steps per colour) and compresses it hard. What was thrown away can't come back.

Raw video saves each frame before most of that happens. You choose white balance and develop the picture later on the computer, with much finer brightness steps, so skies and shadows can take stronger grading.

The price is size. Super 35 4K at 24p takes about 114 megabytes a second, or 6.8 GB a minute. Your normal clip takes about 8 megabytes a second.

## How it works
The A7 III has no raw video setting. But its main chip has a second exit for the picture, placed before the shrinking and colour steps. Sony uses it for photos, including photos taken while a movie records.

For every movie frame, the camera fills in a small form that says what to do with it. The mod ticks "raw wanted" on that form and adds a place in memory to put it. Sony's own software then does the rest.

1. You press the red button. Your normal clip starts, and the raw film starts with it.
2. The chip makes the normal picture for your clip and a raw copy of the same frame.
3. The raw copy waits in memory for a moment.
4. Both memory cards save frames at the same time, because one card is too slow alone.
5. You press the red button again. Both end, and the mod saves what is still in memory.
6. On the Mac, a tool puts the frames back in order and makes DNG files, which DaVinci Resolve opens as one clip.

## How long you can film
"Half size" is the camera's smallest raw format and the setting the mod starts with. "Normal" is Sony's usual compressed raw, twice as large and a little cleaner.

| Video mode | Half size | Normal |
|---|---|---|
| **4K 24p, Super 35** | **no limit** (filmed: 32 s) | 2 s (filmed: 2 s) |
| 4K 30p, Super 35 | about 15 to 25 s; no limit with a wide 2.4:1 picture; up to 60 s without a normal clip beside it | 1.4 s |
| 4K 24p, full frame | 1.5 s | under 1 s |
| 4K 30p, full-frame setting | 2 s | under 1 s |
| HD 24p and 30p, full frame | no limit | no limit |
| HD 50p and 60p, full frame | wait for the next version (freeze risk) | wait for the next version |

"No limit" means until a card is almost full. Only the two entries marked "filmed" have run on your camera. The rest is calculated from the speed your cards had in those films, for the pack `raw_film_2` and with your normal clip at 60M. The first version (`raw_film_1`) stops sooner at 30p, after about 8 seconds.

Your cards are the limit. At 24p they were only about 6 % faster than needed. A V90 card in slot 1 should take the limit off 4K 30p.

## Filming with it
- Use two cards with nothing important on them, with at least 5 GB free on each.
- Turn **Open Gate 3:2 off** first.
- Set the dial to Movie, 4K 24p 60M, APS-C/Super 35mm on. Switch RAW Film on in the MODS menu and leave the menu.
- Press the red button to start and stop.
- **Wait until the box says SAVED** before you turn the dial, press Play, switch off or open the card door.
- **If the box says to take the battery out, do that before anything else.**

The full steps, and what every message means, are in the README of the pack you load: `~/a7iii-mods/experimental/raw_film_2/README.md`.

## Not known yet
- Films longer than 32 seconds: do the cards keep their speed, and does the camera get too hot?
- 30p, full frame and HD: not filmed in raw on your camera yet.

## What happens next
A new version is built and tested in simulated cameras, but has not run on yours. It writes to the cards in larger pieces, so 30p lasts longer, and it stops cleanly if Sony's software refuses a picture. The first films with it: 10 seconds at 24p, then 30 seconds at 30p.

Mods sit only in the camera's temporary memory. Taking the battery out removes them.
