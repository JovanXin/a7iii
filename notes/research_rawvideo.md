# RAW video on the A7 III (ILCE-7M3, firmware 4.04): research notes

24 Dec 2026, 18:36 to 20:15. Each fact carries its proof:
[FW] read in the firmware (static) / [VC] ran in the virtual camera / [CALC] calculated / [REC name] from a named record / [WEB] outside source.
Nothing here has run on the real camera.

## Terms
- DFE = the front-end chip between the sensor and the main processor (registers from 0xFC000000, its own DDR3 memory).
- Main chip = the processor with 2 front-end pipelines, AIF0 (0xF3002000) and AIF1 (0xF3102000). Each has 3 read and 3 write memory channels.
- cRAW2 = Sony's lossy compressed RAW, the same data as in an ARW file: 1 byte per pixel, 16-byte blocks [REC 0822].
- DMM = Sony's memory manager; its table is `DmmConfig.bin`. PA = VA - 0x60000000 for av-cam.

## Readout modes [REC SENSOR_WINDOWS_AND_EE_RATE_404.md, measured there in QEMU or read statically]
| Setting | Driver mode | HMAX/VMAX | Frames per second | Read from the sensor (px) -> after the front-end chip |
|---|---|---|---|---|
| Photo live view | 0x03 | 420/2860 | 59.94 | 2016x808 -> 2000x798 |
| Live view, APS-C on | 0x31 | 525/2288 | 59.94 | 1344x564 -> 1312x524 |
| HD 60p / 30p | 0x05 | 455/2640 | 59.94 | 2016x1146 -> 2000x1124 |
| HD 24p | 0x07 | 455/3300 | 47.952 (2 x 23.976) | same |
| HD 120p | 0x46 | 455/1320 | 119.88 | 1248x1146 -> 1242x1124 |
| 4K 30p (1.2x crop) | 0x13 | 440/2730 | 29.97 (2 VMAX) | two stripes 2720 / 2752 x 2852 -> 2714 / 2746 x 2820 |
| 4K 24p, full width | 0x1f | 525/2860 (5720 lines) | 23.976 | two stripes 3168 / 3200 x 3426 -> 3156 / 3164 x 3376 |
| APS-C HD 60/30p, 24p | 0x32, 0x33 | 455/2640, 455/3300 | 59.94, 47.952 | 1952x1112 -> 1920x1080 |
| APS-C HD 120p | 0x59 | 455/1320 | 119.88 | 1216x1112 -> 1208x1080 |
| APS-C 4K 30p / 24p | 0x4c / 0x4d | 455/2640, 455/6600 | 59.94 VMAX / 23.976 | 2176 / 2208 x 2208 -> 2164 / 2188 x 2160 |
| Full-frame still | 0xac, 0xb0 | 1120/4500, 637/4500, 1120/3260 | 14.286, 25.118, 19.72 | 6048x4064 -> 6000x4000 |

HD (2016 = 6048/3) is a 1/3 x 1/3 pick of the full-width 16:9 window.
Live addresses: driver mode word VA 0x640e1498 (PA 0x040e1498); capture parameters VA 0x64326dc4 (+0x30 mode, +0x38 HMAX, +0x3c VMAX).

## Sony's own RAW ring: the super-slow-motion (SHS) code [FW]
- The class `Camera::SuperSlowManagerDfe` is in 4.04 (type name at 0x63f248b3). The variant for the main chip exists only as text without code.
- prepareBuf 0x6394ac68: asks the memory manager for unit 0x344 (0x6396b78c), base in [this+0xb0], size in [this+0xb4]; gets the DFE (0x638e616c, "DFE::acquire"); hands mode, base and size to the DFE (0x63d26328 -> 0x63d25fbe -> 0x637a1c98 "ringBufferWrapper"). Log text: "SHS prepareBuf addr:%08x, 1frame:%d, max:%d, rate:%d".
- per frame 0x6394aa8e: new write index from vt[0x34]; smaller than before = "SHS wrap around"; address = base + index * bytes per frame ([this+0xd8]).
- **Unit 0x344 has one extent, 0x486, and extent 0x486 has NO area and NO size in this camera's memory table** (dmmtab.py ext 486 -> header empty, no rows). So on the A7 III Sony's RAW ring exists as code but has no memory assigned.

## Memory table (`DmmConfig.bin`, text inside: "ilc8g-astra 2020/10/06") [FW]
- Main memory, RAW area 0x12: PA 0x80000000, 1024 MB: 48 MB x 21 or 24 MB x 42 or 12 MB x 84 (units 0x5056e / 0x50505 / 0x50504).
- Area 0x45a: base 0x0, 512 MB, separate flag. Only four units live in it: 0x320 = 10 x 49,254,912 B, 0x31e = 2 halves of it (24,627,456 B), 0x31f = 4 quarters (12,313,728 B), 0x324 = 24 MB. 6048 x 4072 x 2 B = 49,254,912 B exactly [CALC], so this is the front-end chip's own memory with ten uncompressed 16-bit full frames.

## Photo live view: where the RAW picture goes [VC, 24 Dec 18:44, stock firmware, camera "raw", no pack]
Read-only register dump of the main chip's pipelines while live view ran (driver mode 0x3, HMAX 420, VMAX 2860):
- AIF0 write channel W1 (0xF3002400): word0 0x00000802, **destination [+0x20] = 0xFF000000**, 0x7E0 = 2016 bytes per line, [+0x2C] = 0x31D = 798 lines.
- Developer block RC0 read channel R0 (0xF3881200): word0 0x00010802, **source [+0x20] = 0xFF010000**, the same 2016 bytes x 798 lines.
- 2000 x 798 px is what the front-end chip delivers in this mode, 2016 = 2000 rounded up to a multiple of 48: so it is 1 byte per pixel (compressed RAW, "ENC4").
- 0xFF000000 / 0xFF010000 is no DRAM address (DRAM is 0x0..0xBFFFFFFF): Sony calls it "iib" (dest 3 in 0x6377d870), the direct line between two blocks inside the chip.
- All write channels of AIF1 and AIF0 W0 are zero. RC0's own output W0 goes to 0x14E90000 (live-view YC buffers, area 0x4EC), 0x400 bytes x 0x2AC lines.
=> In photo live view a full compressed RAW picture passes INSIDE the main chip, line by line, and is never stored in the memory.
- Channel registers, decoded from the code that fills them (0x639d8e4c, 0x639d8f14, 0x639d8ff4) [FW]: +0x00 control (bit 0 enable, bit 11 = direct line instead of memory, bits 16-19 = line number), +0x04 bit 31 = running, +0x20 start address (0xFF000000 for a direct line), +0x24 bytes per line, +0x28/+0x2C step and count (lines - 1), +0x30..+0x44 further loops.
- **The only RAW picture that reaches a memory in live view is Sony's "miniRAW"** [FW]: 16 bits per pixel (size = width x 2 x height in 0x63b514f4), memory unit 0x80020500 = 0.367 MB in the on-chip SRAM (area 0xFE000000), two halves used in turn (base in 0x645cb0d8, base + half in 0x645cb318, register 0xF30317C0). 0.18 MB per picture = at most about 96,000 pixels. Used for exposure / DRO, far too small for video.
- The RAW memory manager (0x638f2bd0, `RawMemManager_MemBuffer.cpp`) works for stills only and picks per picture: main memory units 0x5056e / 0x50505 / 0x50504, or, when the front-end chip has its own memory (0x638e34c8), units 0x320 / 0x31e / 0x31f in that chip's memory.

## Movies: the front-end chip stores every RAW picture in its OWN memory [FW]
- The chip has 23 fixed set-ups ("cores", registered at 0x637a38a0: id + bit mask of used units; table drive mode -> core at 0x63e15cfc, mode number translated by 0x638e2b64). I ran Sony's own translation functions in a CPU simulator for the 12 modes above.
- Bits 21/22 = store units (they write to the chip's memory, set up by 0x637a5b98 "DfeCamAif"), bits 25/26 = transfer units (they read it back).
| Mode | Core | Stores the RAW picture in the front-end chip's memory? |
|---|---|---|
| Photo live view 0x03, 0x31 | 0x37 | no, straight through |
| HD 120p 0x46, 0x59 | 0x39 | no, straight through |
| HD 60/30p 0x05, HD 24p 0x07, APS-C HD 0x32/0x33 | 0x3b | **yes**, one store unit, one read unit |
| 4K 30p 0x13, 4K 24p 0x1f | 0x3d | **yes**, two store units (two halves), one read unit |
| APS-C 4K 0x4c/0x4d | 0x3b | **yes** |
- Packings the store unit knows (0x637a5b54): 0 = 16 bits per pixel, 3 = 12 bits packed (line rounded up to 16 pixels), 2 = 8 bits, 1 = 4 bits, 9 = 8 bits.

### The RAW frame store in movies: size and packing [FW, read from Sony's per-mode tables with Sony's own lookup 0x637ae764 in a CPU simulator]
- Buffer: **one** picture (count = 1 set at 0x63d25dc2), memory unit 0x324 = 25,165,824 B in the front-end chip's own memory, allocated by 0x638e3f78 ("AllocDfeMemForDfe2Pass", used when modes are switched) and handed over per frame by 0x638e3774 ("SetSyncParam"). Address kept in VA 0x647032b8, size in 0x64326d1c.
(The line numbers here are one too high, see the correction under the virtual camera table: 1149, 1115, 2855, 3437, 2219.)

| Mode | Pixels stored (pitch x lines) | Packing | Bytes per picture |
|---|---|---|---|
| HD 60/30p, HD 24p | 2080 x 1150 | **16 bits per pixel, not compressed** | 4,784,000 |
| APS-C HD 60/30/24p | 2016 x 1116 | 16 bits per pixel | 4,499,712 |
| 4K 30p | 5056 x 2856 (halves 2432 + 2624) | 8 bits per pixel, compressed | 14,439,936 |
| 4K 24p | 6080 x 3438 (halves 2816 + 3264) | 8 bits per pixel, compressed | 20,903,040 |
| APS-C 4K 30/24p | 3904 x 2220 | 8 bits per pixel, compressed | 8,666,880 |
| Photo live view, all 120p | nothing stored | - | - |
- The same buffer is overwritten by every frame; there is no ring in normal movies.
- A ring exists only through "ringBufferWrapper" 0x637a1c98 (same function 0x637a4448 with count = size / bytes per picture), called only by the super-slow-motion code.
- Registers of the store and read units [FW, constructors 0x637a4d2c and accessors 0x63ce87d4..0x63ce8984]: same layout as the main chip's channels. Store 0 = 0xFC0A9200, store 1 = 0xFC0A9280, read unit (idx 9) = 0xFC0AC300, second read unit (idx 10) = 0xFC0AC380. Fields: +0x00 control, +0x04 bit 0 start / bit 31 running, **+0x10 address being written right now**, +0x20 start address, +0x24 bytes per line, +0x28/+0x2C, +0x30/+0x34 loops.
- "Is a picture complete?" In Sony's ring the index is computed, not counted: (current write address - base) / bytes per picture (0x63ce5152 -> 0x637a2418 -> reads +0x10); the picture before that index is complete (0x63ce5172 does "index - 1").

## Virtual camera, 24 Dec 18:52 to 19:03 (stock 4.04, no pack, place 4) [VC]
Read with tools that only read (monitor `xp`). Pictures of the screen confirm mode and REC.
| State | Driver mode | Front-end store (own memory of the front-end chip) | Bytes per line x lines | What the main chip gets (direct line, not memory) |
|---|---|---|---|---|
| HD 60p standby **and REC** | 0x05 | store 0 on, start 0, no frame loop | 4160 x 1149 (2080 px x 16 bit) | AIF0 W1 -> 0xFF000000, 4000 B x 1124 lines (2000 px x 16 bit) |
| 4K 24p standby **and REC** | 0x1f | store 0 (2816 B) + store 1 (3264 B), start 0 / 0xB00 | 6080 x 3437 (8 bit per px) | AIF0 W1 + AIF1 W1 -> 0xFF000000 / 0xFF010000, 2 x 3936 B x 2376 lines |
| 4K 30p standby | 0x13 | store 0 (2432 B) + store 1 (2624 B) | 5056 x 2855 (8 bit per px) | 2 x 4096 B x 2376 lines |
| Photo live view | 0x03 | off | - | AIF0 W1 -> 0xFF000000, 2016 B x 798 lines (8 bit per px, compressed) |
- In all of them the store buffer variable says address 0, size 0x1800000 (24 MB), and the frame loop fields (+0x30..+0x3C) are 0: **one picture, overwritten every frame**. While recording nothing changes on this path.
- Scan of all registers 0xF3000000-0xF3FFFFFF while recording (HD 60p, 4K 24p): **no channel points into the big RAW pools** (0x80000000-0xBFFFFFFF) except one old table address 0xAC302800 in the AF statistics block (0xF30311A0, same value in both modes).
- Correction to the table above: the number of lines is the table value itself (register = lines - 1): 1149, 1115 (APS-C HD), 2855 (4K 30p), 3437 (4K 24p), 2219 (APS-C 4K).
- The developer block also reads a frame-sized picture from main memory (RC0/RC1 R1): HD 1984 B x 1124 lines, two buffers 0x18B9C000 / 0x18E69400 (unit 0x297); 4K 3904 B x 2376 lines at 0x1D000000 / 0x1D8DD800 in standby, 0x24000000 (movie codec buffers) while recording. In the emulator it holds video levels (235, 210, 145): a **developed brightness picture** used as reference, not RAW.
- Emulator limits seen: the live address registers (+0x10) stay 0; a clip never gets finished ("writing" bar runs on); with the card inserted while 4K 30p was set, the camera core stopped (black picture).

## Answers

### 1. Is a RAW picture kept in memory before it is developed?
| | Full RAW picture | Where, size, packing | How many | Complete when |
|---|---|---|---|---|
| Photo live view, all 120p | **no** | runs through on a direct line | 0 | - |
| HD, 4K, APS-C (standby and REC) | yes, but in the **front-end chip's own memory** (own address space, not visible to the processor) | address 0 of unit 0x324 (24 MB); HD 16 bit per px, 4K 8 bit compressed (table above) | 1, overwritten every frame | run bit of the store unit (0xFC0A9204 bit 31) drops; Sony's ring code computes the index from the write address (+0x10) |
| Silent or normal RAW photo | yes, in **main memory** (after a first stop in the front-end chip) | RAW pools 0x80000000-0xBFFFFFFF: 6048 x 4024 B = 24,337,152 B, compressed (this is the ARW payload) | up to 42 slots of 24 MB | written to the card as ARW |
| **Small RAW ("miniRAW")**, every mode, every frame | small, 16 bit per px | on-chip memory, unit 0x80020500; two halves (VA 0x645CB0D8 and 0x645CB318 hold the addresses, seen 0xFE413E80 / 0xFE442E80); 384 x 208 = 159,744 B in movies, 352 x 240 = 168,960 B in photo live view | **2, a real ring** | the last line of a half changes; that half then stays whole until the other one is finished (Sony's counters 0x6468E3AF / 0x6468E3B0 change somewhere inside the frame, see below) |
- So the only RAW pictures a mod can read in live view or while recording are the small ones. The big movie RAW is out of reach for reading: it lives behind the front-end chip and only a hardware copy (or a changed destination) would bring it into main memory.
- Sony has debug routines for exactly these areas: `MemAreaMSDebug_MiniRAW` 0x6391a1a8 (its error text says `MemAreaMSDebug_RAW`, 0x63f17239), `MiniRawAfterCap` 0x6390ea2c, and a print of the small picture's channel 0x63b3e368.

### 2. How long is a clip, and does any mode fit on the card? [calculated, script in the scratch folder; pools = 1008 MB]
| Mode | Picture | Data rate as the camera stores it | Frames and seconds in the RAW pools (whole slots) | Same at 8 bit compressed |
|---|---|---|---|---|
| HD 24p | 2080 x 1149, 4.78 MB | 114.6 MB/s | 210 = 8.8 s | 57.3 MB/s, 442 = 18.4 s |
| HD 30p | same | 143.3 MB/s | 210 = 7.0 s | 71.6 MB/s, 14.7 s |
| HD 60p | same | 286.5 MB/s | 210 = 3.5 s | 143.3 MB/s, 7.4 s |
| APS-C HD 24p | 2016 x 1115, 4.50 MB | 107.8 MB/s | 231 = 9.6 s | 53.9 MB/s, 19.6 s |
| 4K 24p (6K wide) | 6080 x 3437, 20.90 MB | 501 MB/s | 42 = 1.8 s | already compressed |
| 4K 30p (1.2x crop) | 5056 x 2855, 14.43 MB | 433 MB/s | 63 = 2.1 s | already compressed |
| APS-C 4K 24p | 3904 x 2219, 8.66 MB | 208 MB/s | 105 = 4.4 s | already compressed |
| APS-C 4K 30p | same | 260 MB/s | 105 = 3.5 s | already compressed |
| Small RAW, 24p | 159,744 B | **3.8 MB/s** | (not needed) | - |
- **Counted at the movie's frame rate.** In HD 24p/30p, APS-C HD and probably APS-C 4K 30p the sensor reads about twice as often (47.95 or 59.94 pictures per second, table at the top). The times above need every second picture to be skipped; if the hardware keeps every readout, the seconds halve and the data rate doubles. Which of the two happens in the store is not settled. 4K 24p and 4K 30p have no such factor.
- Card: slot 1 is UHS-II (Sony's help guide: "Slot 1 ... compatible with UHS-I and UHS-II"; the reader is the O2 Micro 1217:8520 on PCIe, record E0805, `/dev/mmcb`, E0866), slot 2 is UHS-I on the built-in host (`/dev/mmca`). Highest write speeds measured in this body by an outside tester with uncompressed RAW bursts: **148 MB/s in slot 1** (V90 cards 133-148, V60 74-89), **68 MB/s in slot 2** (alikgriffin.com, tests from 2019).
- So by the numbers only the HD-sized modes fit: HD 24p compressed (57 MB/s) in slot 1 with a V60 or V90 card and just about in slot 2; HD 24p uncompressed (115 MB/s) only in slot 1 with a V90 card. 4K never fits: 208 MB/s and up.

### 3. The hardest step, and what Sony's own code already does
- Hardest: getting a **second copy** of the RAW picture into main memory while the developer keeps getting its own. In movies the only full-size RAW output of the main chip (AIF W1) goes to the developer on a direct line; one output has one destination.
- Sony's code has both halves of a solution, unused on this body: (a) `SetRawOut` (slot 17 of every CamCore controller, 0x6377A428) sends the same stream to memory when it gets a memory descriptor instead of a line (that is how photos work); (b) the super-slow-motion code fills a hardware ring: "Buffering" writes N pictures one after the other, "Transfer" plays them back slowly through the normal developer. `SuperSlowCapController::SetRawOut` 0x6377D1F8 programs it for main memory, `ringBufferWrapper` 0x637A1C98 for the front-end memory. Controller number 22 exists in the factory 0x6377A01C; no caller with that constant was found (two callers pass a variable, not settled). Its memory unit 0x344 has no size on this body.
- Safest way to keep a longer run (described only, NOT built, because it redirects hardware writes): in HD 24p ask Sony's own `ringBufferWrapper` for a ring in the front-end memory instead of the one-picture buffer: a unit of the 0x320 kind (10 x 49,254,912 B) instead of 0x324, count = size / 4,779,840 = 10 pictures per unit; or all ten units = 103 pictures = 4.3 s at 23.976 per second, 2.1 s if every readout (47.95 per second) goes into the ring. Live view keeps running because the read unit follows the same ring. The pictures then still have to come out through the direct line afterwards ("Transfer"), so this needs the whole super-slow-motion sequence, not one patched number.
- On controller number 22: factory 0x6377A01C, reached through 0x63CCBDFC -> 0x6377BC60 -> 0x6377D3F8; four direct callers use number 5, the wrappers 0x63CC9DB8 (called at 0x63924238, 0x63930F74, 0x63930FD6 with variables, 0x639310C8 with 10) and 0x63D40EAE (1) never use the constant 22. Not settled whether a variable can hold it.
- What the camera gives today without any mod: **silent RAW burst, 6000 x 4000, 10 pictures per second (Hi+), about 89 compressed or 40 uncompressed RAWs in one go = 8.9 s / 4 s** (speed: Sony's specification page; counts: Sony's help guide page "Cont. Shooting"; the guide says uncompressed is slower). That is a real RAW clip at 10 fps, full frame, 14-bit files with 11-bit steps when compressed. The sensor itself reads such a picture in 1/25 s (mode 0xb0, 25.1 Hz), so 25 per second is the ceiling of the sensor in this mode, not of the software.

## The small RAW picture in detail [FW + VC]
- Memory: 0x63B52E18 asks for unit 0x80020500 ("[IDT]: Can't Get miniRAW Mem"), base 0xFE413E80 after rounding, size 0x5E000 inside the 6 MB on-chip memory 0xFE000000-0xFE5FFFFF; writes the base to register 0xF30317C0, half the size to 0x645CAC00, the two addresses to 0x645CB0D8 / 0x645CB318.
- **Size, settled** [VC]: register 0xF30317C8 and the variables 0x645CA960 and 0x645CAF14 hold height << 16 | width (the register the other way round): **384 x 208 in HD 60p and 4K 24p, 352 x 240 in photo live view**. The two sizes match the bytes per picture in register 0xF30202A4 (0x27000, 0x29400). 16 bits per pixel; the order of the colours is not known, a real picture shows it at a glance.
- **Who writes it** [FW + VC]: memory channel 0xF3020280 of the block at 0xF3020000. Sony's channel table at 0x63E33224 (block, channel, number and direction) lists it as channel 1, WRITE; only +0x200 of that block is a read channel. (That the last digit of the code means read or write is my reading: it fits every channel whose direction is known, among them the two VPH read channels that LV Probe proved on the real camera.) So 0x6468E3B0 (its half goes into 0x645CAE4C and from there into the channel's address 0xF30202A0) is the half for the NEXT picture, 0x6468E3AF the other one. I had it the wrong way round at first.
- **The counters don't say when a picture is finished** [FW + VC]: 0x63B51B06 changes them somewhere inside the frame. Noted next to every saved picture, 0x6468E3B0 was the finished half 52 times and the other one 7 times (59 pictures, virtual camera; the timing of my own helper plays a part there, so the real chip may differ). The probe doesn't use them. It looks at the picture itself: the last line of a half changes = finished; neither last line changed during the copy = the copy is one whole picture.
- **May Linux read this memory on the real camera?** If not, the camera restarts: Sony's Linux turns a failed read into a restart [REC E0647, seen on the a6400]. Evidence that it may: the author's `osdbuf_probe` read 0xFE2A4000-0xFE466000 on an A7 III without trouble [REC `src/lv_probe/README.md` and `HANDOFF_OSD_BLINK.md` in a7iii-mods]. The first half of the ring lies completely inside that range; the second reaches 16,000 bytes past its end in movies, 25,216 in photo live view, still inside the same 6 MB memory. So the risk is small, but not zero. The probe reads this memory before it opens any file on the card.
- Data rate 3.8 MB/s at 24p, 10 MB/s at 60p: any card and even a slow copy keep up. It is a proof of the way (frame out of memory -> card -> Resolve), not footage: 0.08 megapixels.

## Writing to the memory card with Sony's own functions [FW]
- libObj 0xC95848 is Sony's "write a whole file": `Fsys_Open(path, &handle, 7)` = 0, `Fsys_Write(handle, data, bytes)` = bytes written (below 0 = error), `Fsys_Close(handle)` = 0. Mode bits: 1 read, 2 write, 4 create (table 0xD560BC: 0, 1, 1, 6; a memory dump routine at 0x9E4C4E uses 6).
- Path = drive letter + ":/" + name in 8.3 form (record E0237: longer names are refused). Letter = `Fsys_GetDriveLetter("/dev/mmcb")` for slot 1, `"/dev/mmca"` for slot 2.
- Jump table entries in libObj: open 0x1058FC, read 0x1039EC, write 0x10325C, close 0x103F58, letter 0x101DF8.
- Free memory: Linux has only 1 to 5 MB really free (MemTotal 112 MB) and about 20 to 27 MB of file pages nobody uses, "Inactive(file)" [VC]. A clip of 24 small pictures needs 3.8 MB.

## What was built, and how it was checked (24 Dec 2026)
**Converter `tools/rawvideo/rawvideo.py`** (Python + numpy): photos of a silent burst, probe files or plain raw frames -> numbered DNGs (CinemaDNG tags incl. time code and frame rate).
- 13 of 13 tests; 7 of 7 planted faults found (before the switches for colour order and size were added). Running the README's command once by hand showed that options between the folder and the photos were refused: fixed, with a test. `--pattern` and `--width` are there because the colour order of the small RAW isn't known. Independent decoder: LibRaw 0.22.2 through rawpy (in `tools/rawvideo/.decoder`, 6 MB).
- With an ARW made by Sony's own firmware in the virtual camera our decoder gives the same number as LibRaw for every pixel; matrix, black 512, white 15360 and white balance are the file's own.
- Not checked: DaVinci Resolve itself (not installed here).

**Probe `dev/src/raw_probe/` (RawProbe.mod, 10,120 B, no hooks in Sony's code)**: reads the small RAW ring, writes one new file per clip.
- Simulated camera (the finished mod runs as ARM code; the ring is written line by line): 18 of 18 tests: all clip lengths; 24, 30, 60 and 120 pictures per second; slow memory; the thread held up for up to 45 ms anywhere, also right before the copy; Sony's counters wrong or dead; both card slots; existing files untouched; card errors; recording left alone, saved afterwards, started while saving; no ring or a changed size; mode changes; little memory; OFF at 12 moments; 9 changed firmware bytes refused. 6 of 6 planted faults found (one only after a test for it was added).
- The simulated tests found two real flaws before any camera saw them: a copy slower than two frames looked whole, and a thread held up by Linux for longer than a frame could save a mix of two pictures as whole. Both fixed, both have a test now.
- **Virtual camera (real firmware 4.04)**, 19:34 to 19:41, build before the second fix. The emulator leaves the ring empty, so a small helper (`emu_ring.c`, never in a pack) played the hardware: every frame it read the address Sony's firmware had just given the channel and wrote a numbered test picture there.

| Clip | State | Size | Pictures saved | Equal to the test picture, byte for byte |
|---|---|---|---|---|
| RAWP0001 | HD 60p standby | 384 x 208 | 24 | **24**, numbers without a gap |
| RAWP0002 | Photo live view | 352 x 240 | 24 | not a valid check: two helpers ran at once by mistake. 5,718 of 5,760 lines are exact lines of one of the two test pictures, so address, size and line length are right. **Repeated with the final build: 24 of 24 exact** |
| RAWP0003 | **HD 60p while recording** | 384 x 208 | 24 | **24**, numbers without a gap; saved only after the recording had ended |
| RAWP0004 | 4K 24p standby | 384 x 208 | 11 of 24 | **11**, no gap; then no new picture came for half a second and the clip ended early (cause not looked into) |

- Sony's own movie recorded during clip 3 is complete (H.264 1920 x 1080, 30 pictures). Both files are on the same card.
- `rawvideo.py probe` turned clips 1 and 3 into 24 DNGs each; LibRaw read all 48 back exactly.
- ON, OFF, settings page, box and log work; OFF ends the thread and gives the drawing place back.
- `dev/src/raw_probe/emu_test.py WORK_FOLDER` repeats this with one command (HD 60p and photo live view, about 3 minutes, takes and frees the place "raw"). **Final build (sha256 233dc56bba596c7f...), 20:11 to 20:13: HD 60p 24 of 24 and photo live view (352 x 240) 24 of 24 pictures exact and in order, none left out; OFF clean.** Recording and 4K were run with the build before it only; between the two only the copy routine changed.
- **What this proves:** Sony's firmware sets the ring up as described, in standby and while recording; the addresses and sizes the probe uses are the ones the hardware gets; the way ring -> memory -> card -> DNG loses nothing. **What it does not prove:** that Linux may read all of this memory on the real camera (see above), that the real chip fills the ring with a usable picture, its colour order and levels, the real speed of the on-chip memory, and that a real card behaves the same.

## Next steps, in this order
1. Silent RAW burst, no mod needed (converter: `burst`). Shows whether RAW grading in Resolve is worth the rest.
2. RAW Probe on the real camera (`dev/src/raw_probe/README.md`).
3. Only if both are convincing: Sony's ring in the front-end memory (question 3). That redirects hardware writes, so it needs its own plan and the owner's yes.
