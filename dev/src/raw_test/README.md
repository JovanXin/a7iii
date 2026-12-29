# RAW Test: the first RAW pictures out of 4K movie mode

For the Sony A7 III (ILCE-7M3), firmware 4.04. Lives in the camera's memory only: take the battery out and it is gone.

**It ran on this camera on 28 December 2026 and worked:** five of five RAW pictures came out of the 4K movie mode (Super 35, 24p), and it measured both cards: 80 MB/s in slot 1, 72 in slot 2, 152 with both at once.

You only need it again for new cards, or as a check if RAW Film does something odd. Not tried yet on the camera: full frame 4K and 30p.

## Before you start
- Two memory cards **without anything important on them**: this is a new way of writing to a card. The fast one goes into slot 1, with 1 GB free; 200 MB free on the other.
- Battery at least half full. Tripod or table, lens on, a scene that does not move, with many details and colours (a bookshelf in good light).
- RAW Probe, Pre-Capture and Motion Log OFF.

## Part 1: the card speed only (2 minutes, no RAW picture is taken)
1. File Format **XAVC S 4K**, Record Setting **24p**. Then the mode dial on **P** (photo): switched ON in movie mode, the test starts while the menu is still open and stops with `INTERRUPTED` when you leave it.
2. MENU, tab **MODS**, open **RAW Test**. Pictures: **None**. Card speed test: **Yes**. Mod Status: **ON**. Leave the menu.
3. Mode dial on **Movie**, then hands off. After 3 seconds the box says `CARD SPEED`, then `DONE - 0 PICTURES SAVED`.
4. Mod Status **OFF**.

## Part 2: RAW pictures (5 minutes)
5. In the camera menu set **APS-C/Super 35mm** to **On** (this makes 4K use the middle of the sensor: the size that can work as a film).
6. Dial on **P**. RAW Test: Pictures **All 5 kinds**, Card speed test **No**, Mod Status **ON**. Leave the menu, dial on **Movie**, hands off.
7. The box counts: `HOLD STILL - PICTURE 1 OF 5`, `SAVING 1 OF 5` and so on. The live picture may blink once per picture. At the end: `DONE - 5 PICTURES SAVED`.
8. Set **APS-C/Super 35mm** to **Off** and leave the menu: the same runs again for the full sensor. Then Record Setting **30p**: once more.
9. Mod Status **OFF**. Switch the camera off, take both cards out.

## On the Mac
10. Copy all files that start with `RT` from both cards into one folder, for example `rawtest` on the desktop. Then:

```bash
~/a7iii-lab/re_venv/bin/python ~/a7iii-lab/tools/raw4k/rawtest.py ~/Desktop/rawtest --out ~/Desktop/rawtest_pictures
```

It writes the pictures (PNG to look at, DNG for Lightroom or Resolve) and prints the card speeds and which RAW films they allow. It shows kinds 0, 1, 2 and 4 (1 and 4 are the half-size ones). K3 is left out: that format turned out not to be usable.

## If the box says something else
| Text | What to do |
|---|---|
| **`STOP - TAKE THE BATTERY OUT`** | Take the battery out, before anything else. A picture was started and never finished; the chip may still be writing. Nothing is damaged. Tell me, and keep the files. |
| `INTERRUPTED` | You touched the camera or left the menu during the test. OFF, then from step 6 again. |
| `STOPPED, ERROR 6` | The camera had no memory to spare. Nothing was asked of the chip. |
| `STOPPED, ERROR 7` | The camera was using its RAW part itself. Switch the mod OFF and ON once more. |
| `STOPPED, ERROR 8` | The camera did not take the request within half a second. Everything was put back. |
| `STOPPED, ERROR 10` | A picture came, but not the one we asked for. It was not saved. |
| `STOPPED, ERROR 1` to `5` | Memory card: 1 none, 2 no free file name, 3 does not open, 4 write error or full, 5 closing failed. |
| `ERR` in the list | The mod did not go ON and changed nothing (other firmware, or another mod changed a place it needs). |

If the camera freezes or restarts: battery out for 10 seconds. The mods are gone then until you load them again. Leave RAW Test off after that and tell me what the box said last.

Recording, opening the menu or changing the mode in the middle is safe: the picture that is being taken is finished first, then it stops.

## What it does to the camera
It asks the way Sony's own service software does: it fills in Sony's request form in memory (which memory, how large, which format, "one RAW picture please"). Sony's own code sets up the hardware. The memory comes from Sony's memory manager and is given back. Sony's own function for saving photos writes the files. The mod changes no code and no register, never writes to a file that exists, and deletes only its own speed test files (`RT....S1.TMP`, `S2.TMP`).

## What was tested (all simulated, all passed)
- `test_raw_test_unicorn.py`: the finished file in a simulated camera. One and two cards, wrong or missing answers of every part, stopping at any moment, 150 random runs. Any write outside the request form and its lock ends the test.
- `test_with_sony.py`: the pictures are taken by Sony's real 4.04 camera code, all seven 4K modes, all five formats. The picture always fits exactly into the memory and the file.
- `test_loader.py`: the whole way through the mod loader of the pack and the original one.
- `tools/raw4k/test_rawtest.py`: the Mac tool, with files made from this mod's own reports.

Not proven: everything on a real camera. That includes whether 48 MB are free in 4K, whether the pictures are usable, and the card speeds.

## Build
```
source ~/a7iii-lab/tools/kitenv.sh
$PY dev/src/raw_test/build_raw_test.py
```
Notes: `notes/raw4k.md`.
