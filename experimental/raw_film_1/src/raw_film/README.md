# RAW Film: films a RAW movie beside your normal clip

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

**This mod has never run on a camera.** The way it takes RAW pictures has: RAW Test used it on this camera on 28 December (five of five pictures were good). New here: a RAW picture from every frame, and saving on both cards all the time. That was tested only in simulated cameras.

Press the red button as usual. Your normal clip records as always, and the RAW film is saved beside it, on both cards at once. Press it again and both end.

## How long it can film
Calculated from the speed RAW Test measured on your two cards (80 MB/s in slot 1, 72 MB/s in slot 2), with your normal clip recording at the same time:

| Video mode | Half size, whole picture (the setting it starts with) | Normal, whole picture | Normal, 2.4 to 1 |
|---|---|---|---|
| **4K 24p, Super 35** | **no limit** | 2 s | 4 s |
| 4K 30p, Super 35 | 30 s (2.4 to 1: no limit) | 1.5 s | 2 s |
| 4K 24p, full frame (really 6K) | 1.5 s | 0.5 s | 0.5 s |
| HD 24p and 30p, full frame | no limit | no limit | no limit |
| HD 60p, full frame | no limit | 25 s or more | no limit |

- **Half size** is the camera's smallest RAW: 10 bit with the finest steps in the shadows, a third of the space of a 12-bit RAW. The Mac tool below turns it into DNG files. Lightroom and Resolve cannot open the camera's files themselves.
- **Normal** is Sony's usual compressed RAW, twice as large and a little cleaner.
- When the cards fall behind, the RAW film ends by itself and everything filmed so far is saved. Your normal clip keeps running.
- Full frame in 4K is too much data for any two of these cards. A fast card in slot 1 (marked V90) would stretch it, and HD full frame has no limit today.
- Record Setting 60M instead of 100M for the normal clip leaves the RAW film more room.
- The RAW film stops when a card has only about 1 GB left, so that your normal clip can go on.

## Before you start
- Two memory cards **without anything important on them**, 5 GB free on each.
- Battery at least half full.
- RAW Test, RAW Probe, Pre-Capture and Motion Log OFF.

## First test: without a clip (3 minutes)
The smallest step beyond what RAW Test has done already.
1. Mode dial on **Movie**. File Format **XAVC S 4K**, Record Setting **24p 60M**, APS-C/Super 35mm **On**.
2. MENU, tab **MODS**, open **RAW Film**. Start: **Test in standby**. Test length: **2 s**. Leave the rest as it is. Mod Status: **ON**. Leave the menu, hands off.
3. The box says `STARTS 3 S AFTER THE MENU`, then counts, then `SAVING`, then for example `47 FRAMES SAVED, LOST 0`.
4. Mod Status **OFF**. If the page shows `ERR` and `SAVING, OFF AGAIN`, wait a moment and press OFF again.

If the box says anything else, stop here, look at the table below and tell me.

## Second test: with the red button (5 minutes)
5. RAW Film: Start **Red button**. Mod Status **ON**. Leave the menu. The box says `READY FOR THE RED BUTTON`.
6. Press the red button and film about 10 seconds. Let a lamp or a bright window be in the picture for a second: that shows where the brightest value lies.
7. Press the red button again. The box says `SAVING`, then for example `236 FRAMES SAVED, LOST 0`.
8. **Wait for SAVED before anything else:** do not turn the mode dial, do not press Play, do not switch the camera off, do not open the card door, do not start the next clip. What is not on a card yet would be lost (up to about 2 seconds of film), and a clip started while it is saving gets no RAW film.
9. Once more with File Format **XAVC S HD**, Record Setting **24p**, APS-C/Super 35mm **Off** (full frame), 10 seconds.
10. Mod Status **OFF**. Switch the camera off, take both cards out.

## On the Mac
11. Copy the folders that start with `RF` from each card into its own folder, for example `slot1` and `slot2` on the desktop. Folders of the same name belong together: each card holds about half of the frames.
12. In the Terminal:

```bash
~/a7iii-lab/re_venv/bin/python ~/a7iii-lab/tools/rawvideo/rawfilm.py ~/Desktop/slot1 ~/Desktop/slot2 --film 1 --out ~/Desktop/film1
```

13. Drop the folder `film1` into DaVinci Resolve: it is one clip of DNG files. It begins a little later than your normal clip (under a second); lined up once, it stays in step with its sound.

## Settings
| Setting | Choices |
|---|---|
| Start | **Red button**, or Test in standby (films once without a clip, 3 seconds after you leave the menu; for another one switch the mod OFF and ON) |
| Picture | **Whole**, 2 to 1, 2.4 to 1 (fewer lines, so it can film longer) |
| RAW format | **Half size**, Normal, Half size plain (the same size, coarser shadows, for comparison) |
| Cards | **Both**, Slot 1, Slot 2 |
| Frames | **Every one**, Every 2nd |
| Test length | for Test in standby: 2, **5**, 10, 20 or 60 seconds |

## If the box says something else
| Text | What to do |
|---|---|
| **`STOP - TAKE THE BATTERY OUT`** | Take the battery out, before anything else. A picture was started and never finished; the chip may still be writing. Nothing is damaged. Tell me, and keep the files. |
| **`CARD STOPPED - BATTERY OUT`** | A card did not answer for 20 seconds. Take the battery out. The files that were finished before are on the cards. |
| `SAVING` for more than a minute | The same: take the battery out. |
| `CARDS TOO SLOW, 90 FRAMES SAVED` | Not a fault: the cards could not keep up. Everything up to there is saved. |
| `CARD FULL, 90 FRAMES SAVED` or `THE CARDS ARE FULL` | Not a fault. About 1 GB per card stays free for your normal clip. |
| `90 FRAMES, CARD ERROR SLOT 1` | That card stopped (too slow, or taken out). The other card's frames are saved; the last file on this card may be missing (up to 512 MB). |
| `DIAL TURNED, 90 FRAMES SAVED` | The dial was turned while it was saving. The frames in the memory are lost, the ones on the cards are good. |
| `TURN THE DIAL TO MOVIE` | The red button also records in P, A, S and M, but the RAW film needs the dial on Movie. |
| `NOT IN THIS VIDEO MODE` | This video mode has no RAW film. Choose one from the table above. |
| `NO FREE MEMORY` or `CAMERA BUSY` | Nothing was started. Leave movie mode, come back, try again. |
| On the mod's page: `ERR`, `SAVING, OFF AGAIN` | It is still saving. Press OFF again after the box says SAVED. |
| On the mod's page: `ERR`, `BATTERY OUT FIRST` | See the two STOP lines above. |
| `ERR` in the list right after ON | The mod did not go ON and changed nothing. |

If the camera freezes: battery out for 10 seconds. RAW files that were finished before are on the cards; the one that was open is lost (up to 512 MB per card, about 6 seconds of film).

## What it does to the camera
For each movie frame it fills in Sony's own request form for "a RAW picture of this frame too", a moment before Sony starts the chip on that frame. Sony's own code sets the chip up and checks the request. The memory comes from Sony's memory manager (248 MB that Sony leaves free in movie mode) and is given back after each film. Sony's own functions write the files, in the way Sony writes a second recording beside a clip, and Sony's clip always goes first at the card. The mod changes no code and no register, and never writes to a file that exists.

## The files
`RF0001/F0000000.RAW` holds bare frames, up to 512 MB; the number is that of its first frame. Its last 4 KB are text: `RAWFILM1`, the numbers of the frames in the order of the file, and the bytes of one frame. `INFO.TXT` holds everything else that is needed to read them.
