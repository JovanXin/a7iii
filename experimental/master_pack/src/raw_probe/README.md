# RAW Probe: the first test for RAW video

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

**This is a test tool, not a RAW video mode.** The full RAW picture of a movie never reaches the camera's main memory, so no mod can simply save it. One small RAW picture of every frame does: 384 x 208 pixels in movies (352 x 240 in photo mode), 16 bits. This mod saves a second or two of these small pictures as one file on the memory card. If that works on your camera, three things are proven: a mod can take RAW frames out of a running movie without missing one, it can write to the card, and the way into DaVinci Resolve is right.

It only reads the camera's memory. It changes no setting, no register and none of Sony's code. It writes one new file per clip (`RAWP0001.RPB` and so on) and never touches a file that is already there.

## First, without any mod: the RAW clip your camera can already make

1. Mode **M**, shutter 1/50, fixed ISO. File Format **RAW**, RAW File Type **Compressed**, Drive Mode **Continuous Shooting: Hi+**, Silent Shooting **On**.
2. Hold the shutter button for 3 seconds: about 30 pictures at 10 per second, 6000 x 4000.
3. Copy the photos to the Mac into a folder of their own and make a clip of them (about 30 MB per picture):
   `cd ~/a7iii-lab; re_venv/bin/python tools/rawvideo/rawvideo.py burst ~/Desktop/burst1 --fps 10 --crop 6000x3376 ~/Desktop/photos/*.ARW`
4. In DaVinci Resolve, Media page: the folder `burst1` shows up as one clip. Grade it.

If that is not clearly better than your S-Log footage, the rest is not worth the work.

## The test on your camera

1. Put in a memory card **without anything important on it**: no mod has written to a card before.
2. Mode dial on **Movie**. File Format **XAVC S 4K**, Record Setting **24p**.
3. MENU, tab **MODS**, open **RAW Probe**, **Mod Status: ON**. Leave the menu.
4. Point the camera at something colourful, for example a window with things in front of it, and turn the camera slowly. After 3 seconds the box says `RAW PROBE: TAKING`, then `SAVING - WAIT`, then `SAVED RAWP0001.RPB - 24 FRAMES`.
5. Choose File Format **XAVC S HD**, **60p**, and leave the menu again. A second clip is saved by itself: one for every movie mode you choose, 8 at most.
6. **Mod Status: OFF**. Switch the camera off, take the card out.
7. On the Mac, with the card in the reader:
   `cd ~/a7iii-lab; re_venv/bin/python tools/rawvideo/rawvideo.py probe ~/Desktop/rawtest1 /Volumes/Untitled/RAWP0001.RPB`
   The folder `rawtest1` is a clip for DaVinci Resolve. (`Untitled` is the card's name; yours may have another one.)

If the camera restarts by itself right after `TAKING`: its processor may not read this memory after all. Nothing is damaged and nothing was written to the card yet, but the mods are gone until you install them again. Leave this mod off then; that is a useful result too. (Most of this memory was already read safely on an A7 III by an earlier probe.) If the camera freezes, take the battery out for 10 seconds.

If the colours are wrong, the pixels are in another order than we assume: that is easy to change in the converter. If the picture looks torn or slanted, its size is not the one we expect. Keep the .RPB file in both cases: it holds everything needed to find the right values.

## Settings

| Setting | Choices | What it does |
|---|---|---|
| Frames per clip | 12, **24**, 48 | How many frames are saved. 24 = 1 second in 4K 24p, less than half a second in HD 60p. |
| While recording | **No**, Yes | Yes also takes a clip while you record a movie. It is kept in memory and saved 3 seconds after you stop, never during the recording. |

## What the box says

| Text | Meaning |
|---|---|
| `SAVED RAWP0004.RPB - 11 FRAMES` | Fewer frames than you chose: no new picture came for half a second, or the memory was short. The ones that were saved are fine. |
| `NO RAW PICTURE IN THIS MODE` | The small RAW picture is not where it should be, or it stands still. Nothing was saved. |
| `NO MEMORY CARD` | Put a card in, then switch the mod off and on. |
| `CARD REFUSED - ERROR 3` | The card did not take a new file (locked?). 4 = card full or write error, 5 = closing failed, 6 = what is on the card is not what was sent. |
| `TOO LITTLE MEMORY` | Fewer than 6 frames fit into the camera's free memory. |

Do not press the record button while the box says `SAVING`. If you do, the file simply ends early.

## How it was tested

It has never run on a real camera. In the virtual camera (Sony's real 4.04 software, but no sensor) a helper program played the sensor and wrote numbered test pictures where Sony's software told the hardware to write. The files from the virtual card held exactly these pictures, without a gap, in HD 60p, in 4K 24p, in photo mode and while recording, and the converter turned them into DNGs that LibRaw reads back without a single wrong value. Sony's own recording at the same time was complete.

What only your camera can show: whether the real chip puts a usable picture there, in which colour order, and that your card accepts the file. Details and numbers: `notes/research_rawvideo.md`. Repeat it: `emu_test.py` (virtual camera) and `test_raw_probe_unicorn.py` (simulated camera).
