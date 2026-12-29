# RAW Film: films a RAW movie beside your normal clip

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

**What has run on this camera:** an earlier build filmed three times on 28 December 2026: 1,005 RAW frames, up to 32 seconds in one go, none lost, and the normal clips beside them were fine. **This build has not run on it yet**, only in simulated cameras. New in it, compared with the pack `raw_film_2`: almost twice the memory (30p lasts twice as long), the RAW film ends with the last picture of your clip, films of up to 3 minutes without a clip, and a guard that keeps its distance from Sony's own timing even when the camera is late.

Press the red button as usual. Your normal clip records as always, and the RAW film is saved beside it, on both cards at once. Press it again and both end.

## How long it can film
Calculated with the speed your two cards had in those three films, with your normal clip recording at 60M at the same time:

| Video mode | Half size, whole picture (the setting it starts with) | Half size, 2.4 to 1 | Normal, whole picture |
|---|---|---|---|
| **4K 24p, Super 35** | **no limit** (filmed: 32 s) | no limit | 4 s (filmed: 2 s with less memory) |
| **4K 30p, Super 35** | **about 25 to 40 s** | **no limit** | 2.5 s |
| 4K 24p, full frame (really 6K) | 3 s | 3.5 s | 1 s |
| 4K 30p, full frame (really 5K) | 4 s | 4 s | 1 s |
| HD 24p and 30p, full frame | no limit | no limit | no limit |
| HD 60p, full frame | no limit | no limit | 45 s |

- **Half size** is the camera's smallest RAW: 10 bit with the finest steps in the shadows, a third of the space of a 12-bit RAW. The Mac tool below turns it into DNG files. Lightroom and Resolve cannot open the camera's files themselves.
- **Normal** is Sony's usual compressed RAW, twice as large and a little cleaner.
- **4K 30p, 2 to 1** has no limit.
- **4K 30p, whole picture, for up to 3 minutes:** Start **Test in standby**, Test length **3 min**. No normal clip records then, so your two cards can keep up (slower cards end it sooner; everything filmed until then is saved). It films once, 3 seconds after you leave the menu. Set **Power Save Start Time** in the camera's menu to 5 minutes or more first: nothing is pressed during such a film, and the camera must not go to sleep in the middle of it.
- **Full frame in 4K** is too much data for these two cards. With the setting **Frames: Every 2nd** it has no limit: 12 pictures a second in 24p, 15 in 30p.
- **Your normal clip at 60M**, not 100M: with 100M, whole-picture 4K 30p lasts only about 25 seconds and 2 to 1 about 45.
- When the cards fall behind, the RAW film ends by itself and everything filmed so far is saved. Your normal clip keeps running.
- The RAW film stops when a card has only about 1 GB left, so that your normal clip can go on.
- **A faster card in slot 1** would take the limit off 4K 30p. It needs about 95 MB/s or more in this camera; in published tests of the A7 III, cards marked V90 reached 133 to 148 there, V60 cards 74 to 89. Slot 2 cannot use such cards' extra speed.

## Before you start
- Two memory cards **without anything important on them**, 5 GB free on each.
- Battery at least half full.
- **Open Gate 3:2 OFF.** It makes the picture taller than this mod expects. The mod notices that and does not film.
- RAW Test, RAW Probe, Pre-Capture and Motion Log **OFF first**, then RAW Film ON. They draw their box in the same place.

## First films with this build (5 minutes)
1. Mode dial on **Movie**. File Format **XAVC S 4K**, Record Setting **24p 60M**, APS-C/Super 35mm **On**.
2. MENU, tab **MODS**, page 5, **RAW Film**. Leave all settings as they are. Mod Status **ON**. Leave the menu. The box says `READY FOR THE RED BUTTON`.
3. Press the red button, film 10 seconds, press it again. The box says `SAVING`, then for example `240 FRAMES SAVED, LOST 0`.
4. **Wait for SAVED before anything else:** do not turn the mode dial, do not press Play, do not switch the camera off, do not open the card door, do not start the next clip. What is not on a card yet would be lost (up to about 4 seconds of film), and a clip started while it is saving gets no RAW film.
5. Record Setting **30p 60M**. Film about 45 seconds. It is fine if the box says for example `CARDS TOO SLOW, 1100 FRAMES SAVED`: that shows how long 30p really lasts.
6. RAW Film: Picture **2.4 to 1**. Film 30p again, a whole minute. This one should not end by itself.
7. Mod Status **OFF**. Switch the camera off, take both cards out.

If the box says anything else, stop there, look at the table below and tell me.

## On the Mac
8. Copy the folders that start with `RF` from each card into its own folder, for example `slot1` and `slot2` on the desktop. Folders of the same name belong together: each card holds about half of the frames.
9. In the Terminal:

```bash
~/a7iii-lab/re_venv/bin/python ~/a7iii-lab/tools/rawvideo/rawfilm.py ~/Desktop/slot1 ~/Desktop/slot2 --film 1 --out ~/Desktop/film1
```

10. Drop the folder `film1` into DaVinci Resolve: it is one clip of DNG files. It begins about a second later than your normal clip and ends a few frames after it; lined up once, it stays in step with its sound.

## Settings
| Setting | Choices |
|---|---|
| Start | **Red button**, or Test in standby (films once without a clip, 3 seconds after you leave the menu; for another one switch the mod OFF and ON) |
| Picture | **Whole**, 2 to 1, 2.4 to 1 (fewer lines, so it can film longer) |
| RAW format | **Half size**, Normal, Half size plain (the same size, coarser shadows, for comparison) |
| Cards | **Both**, Slot 1, Slot 2 |
| Frames | **Every one**, Every 2nd |
| Test length | for Test in standby: 2, **5**, 10, 20 or 60 seconds, or 3 minutes |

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
| `TURN OPEN GATE OFF 3008 X 4016` | Open Gate 3:2 is on. Turn it off, leave the menu, start again. If it is off already: tell me the two numbers. Nothing was started. |
| **`STOPPED, 90 SAVED - BATTERY OUT`** | Sony's software refused a RAW picture. Stop your clip as usual, then take the battery out for 10 seconds. The frames before it are saved. About 5 frames (0.2 s) of your normal clip may be missing or damaged at that place. The mod does nothing more until the battery was out. Tell me, and keep the files. |
| `SLOT 2 FULL, 90 FRAMES SAVED` | That card had no room, and the other one alone is too slow. The 90 frames are saved. |
| `NO FREE MEMORY` or `CAMERA BUSY` | Nothing was started. Leave movie mode, come back, try again. If it comes again, take the battery out for 10 seconds. |
| `90 FRAMES - ERROR 7` | The camera was too busy, so the film ended early. The 90 frames are saved. Try again. With another number: tell me. |
| On the mod's page: `ERR`, `SAVING, OFF AGAIN` | It is still saving. Press OFF again after the box says SAVED. |
| On the mod's page: `ERR`, `BATTERY OUT FIRST` | One of the lines with BATTERY OUT came before. The mod stays as it is until the battery was out for 10 seconds. |
| `ERR` in the list right after ON | The mod did not go ON and changed nothing. |

If the camera freezes: battery out for 10 seconds. RAW files that were finished before are on the cards; the one that was open is lost (up to 512 MB per card, about 9 seconds of film).

## What it does to the camera
For each movie frame it fills in Sony's own request form for "a RAW picture of this frame too", a moment before Sony starts the chip on that frame. Sony's own code sets the chip up and checks the request. Before the first request it compares the size of Sony's picture with its own table. That first request then goes out alone, as a trial; only when Sony has taken it does the mod ask for every frame. If Sony ever refuses one, the film ends there: after 12 refusals close together Sony's software would stop the camera. The memory comes from Sony's memory manager (448 MB that Sony leaves free in movie mode; if another part of the camera uses some of it, the mod takes the rest) and is given back after each film. Sony's own functions write the files, in the way Sony writes a second recording beside a clip, and Sony's clip goes first at the card between any two writes of the RAW film (one write is at most 22 MB, about a third of a second; Sony keeps at least four seconds of the clip in memory). The mod changes no code and no register, and never writes to a file that exists.

## The files
`RF0001/F0000000.RAW` holds bare frames, up to 512 MB; the number is that of its first frame. Its last 4 KB are text: `RAWFILM1`, the numbers of the frames in the order of the file, and the bytes of one frame. `INFO.TXT` holds everything else that is needed to read them.
