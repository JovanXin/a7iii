# How raw video on the A7 III would work, in plain words

28 December 2026. **So far this has only run in a simulated camera. No raw picture has come out of the real one yet.**
For the technical version, see `RAW_VIDEO_README.md` in this folder.

## What raw video is
Normally the camera turns what the sensor saw into a finished picture: it shrinks it, sets the colours, cuts it down to 8 bits (256 brightness steps per colour) and compresses it hard. What was thrown away can't come back.

Raw video saves each frame before most of that happens. You choose white balance and develop the picture later on the computer, with much finer brightness steps, so skies and shadows can take stronger grading. The price is size: about 170 megabytes every second instead of about 12.

## What we found
The A7 III has no raw video setting. But its main chip has a second exit for the picture, placed before the shrinking and colour steps. Sony uses it for photos, including photos taken while a movie records.

For every movie frame, the camera fills in a small form that says what to do with it. The mod ticks "raw wanted" on that form and adds a place in memory to put it. Sony's own software then does the rest. Your normal clip keeps recording at the same time.

## How a frame gets to the card
1. The sensor takes a frame, 24 times a second.
2. The chip makes the normal picture for your clip and a raw copy of the same frame.
3. The raw copy waits in memory for a moment.
4. Both memory cards save frames at the same time, because one card is too slow alone.
5. On the Mac, a tool puts the frames back in order and makes files for an editor such as DaVinci Resolve. For 4K, that tool still has to be written.

## What should be possible
- **Best bet:** Super 35 4K at 24 frames a second in a wide 2.4:1 shape (3840 x 1600), saved to both cards.
- **Full frame:** a bigger 6K picture, but only a few seconds at a time in the normal raw format. A half-size raw format could allow long takes, but nobody can open it yet and we don't know how good it looks.
- **Full HD:** easily fits on one card.

These are calculations based on card speeds other people measured with photos.

## What could still go wrong
- The raw frames may not look right, or may be packed differently from Sony's raw photos.
- Your cards may be slower than hoped when both save at once.
- The real camera may skip frames or get too hot.

## What happens next
1. **RAW Test on your camera:** it measures your two cards and saves five single raw pictures. This tells us if the idea holds up.
2. **RAW Film:** the real recorder, started and stopped with the red button. It's being built now.
3. **A first two-second film,** then longer ones.

Mods sit only in the camera's temporary memory. Taking the battery out removes them.
