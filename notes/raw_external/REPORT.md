# Raw video out of the A7 III over a cable: HDMI and USB-C

28 Dec 2026, firmware 4.04. **Nothing here has run on the camera.**
Marks: [CODE] read in Sony's program by this session / [CODE-O] read by another session or agent, not re-checked / [SIM] Sony's code run in a simulator, register settings only, never real pixels / [CALC] calculated / [OTHERS] claimed or measured by others / [OPEN] not known.

## Answer
1. **HDMI: possible on paper, not proven. Worth one cheap check, no purchase yet.** Sony's display code can send a 4K picture unscaled and without colour change at 24, 25 and 30p [SIM]. Four things that can still change bytes are open (below).
2. **New: uncompressed raw could leave without any copying.** It uses 2 bytes per pixel, like the display's plain format, and the display accepts a 3840 x 2160 window inside a wider raw picture [SIM].
3. **USB-C: the link has room, but the camera side is not being worked on.** A safety check stopped that work; this session did none. Public result on a sister camera: 213 MB/s, 2K only [OTHERS].
4. **Cards stay the first route.** They need no extra box and the raw sessions are furthest there.

## Comparison
Card limits [OTHERS, photo bursts]: slot 1 148 MB/s, slot 2 68, both 216. HDMI limits [CALC]: 16,588,800 bytes a frame if every byte survives ("full"), 14,515,200 with 7 bits per byte ("safe"). USB: 213 MB/s shown on the ZV-E10 [OTHERS], about 400 to 450 for a good 5 Gbps link in general [OTHERS].
All rates and "fits" are [CALC]; 24p = 23.976, 30p = 29.97.

| Raw mode | Bytes a frame | 24p / 30p MB/s | Cards | HDMI | USB-C (size only) |
|---|---|---|---|---|---|
| HD 2016x1136, normal compressed | 2.29 MB | 55 / 69 (60p 137) | slot 1 | fits, safe | fits |
| HD, uncompressed | 4.58 MB | 110 / 137 | slot 1, 30p tight | fits; no copying | fits |
| Super 35 4K 4352x2176, half size | 4.73 MB | 114 / 142 | slot 1, 30p tight; no decoder yet | fits, safe | fits |
| Super 35 4K, normal compressed, whole height | 9.47 MB | 227 / 284 | short clips only | fits, safe; needs fast repacking | just above 213 |
| Super 35 4K, normal compressed, 2:1 crop | 8.36 MB | 200 / 250 | both cards, 24p | fits, safe; needs fast repacking | 24p at the edge |
| **Super 35 4K, uncompressed, 3840x2160 window** | 16.59 MB | 398 / 497 | no | **fits exactly, full; no copying** | no |
| 4K 30p mode 5472x2828, half size | 7.74 MB | - / 232 | short clips | fits, safe | above 213 |
| 4K 30p mode, normal compressed | 15.47 MB | - / 464 | no | full only | no |
| Full frame 6208x3392, half size | 10.53 MB | 252 / - | short clips | fits, safe | above 213 |
| Full frame, normal compressed | 21.06 MB | 505 / - | no | no | no |

| | Cards | HDMI | USB-C |
|---|---|---|---|
| Missing | proof of film speed on the real camera; decoder for half size | four open points below; a lossless capture box; keeping Sony's picture and menus off the output | everything on the camera side |
| Risk | full buffer, dropped frames | bytes silently changed; added memory load; box may convert | not assessed; work stopped |
| Order | 1 | 2 | not pursued |

## HDMI, step by step
### What looks good
- **Size: 1:1.** With the progressive setting both scaler halves are at exactly 1.0 with zero offset, 2160 lines, at 24, 25 and 30p [SIM]. Sony's own code picks that setting when source and output are both progressive [CODE, my reading of the flags]. The other setting scales vertically and would destroy data [SIM].
- **Colour: a neutral setting exists** (type 2: gains 1.0, everything else 0) [SIM]. Sony's selection code uses it for most colour spaces when a flag I read as the normal range is set [CODE; flag meaning OPEN]. Types 0, 1, 3 and 4 change values.
- **Window:** the display takes any of the raw widths tested (4352, 5472, 6208) as line length. A start column that is a multiple of 64 gives clean settings; 254 changes the trimming but not the scaling [SIM].
- **Timing** equals the standard 4K 24p format [CODE-O].

### What can still change bytes
1. **HDMI chip clips 0x00 to 0x01 and 0xFF to 0xFE** [CODE-O]. Its converter is in the path with coefficients Sony never writes, assumed neutral [OPEN].
2. **Colour-detail filter** (4:2:2 handling) in the display block: registers seen, effect unknown [OPEN]. It would hit every second byte.
3. **Unity filter and range limiter:** the scaler's filter at 1.0 looks neutral from its values, not proven. The limiter registers were not written in these runs, so their start values count [OPEN].
4. **Overlays** (menus, focus boxes) are mixed in later. Not traced. Clean HDMI output must be on, and the mixer must be proven to pass the picture unchanged [OPEN].

Also open: whether Sony's normal 4K output reads plain or compressed pictures. Raw needs the plain setting; the compressed one is lossy. The picture is read as two strips 1984 px wide that overlap by 128 px and are joined in hardware [SIM]; the join must be tested.

### Two ways to carry raw
**A. Direct window, uncompressed.** Each HDMI pixel carries one 16-bit raw value. Clipping then costs at most one step in the low byte, mostly harmless [CALC]; high-byte 0x00 becomes 0x01, which matters only if real values are that dark. Position of the raw bits in the word and the black level: [OPEN]. The stored Super 35 picture is two halves with a repeated middle strip of **488 columns** (stored 4352, joined 3864; Sony's own size note, read in the virtual camera by the 10-bit session; my earlier 448 was wrong). A plain centred window has 3352 different columns, not 3840 [CALC].
**Possible way round it, nothing copied [idea from the 10-bit session; CALC, not tried]:** the display reads two strips, each with its own address, so each can read from its own raw half. Sony's code always starts a strip on a multiple of 64 columns and trims the rest [SIM, s6.py, 14 start columns]. Joined column 24 is the only start from 0 to 24 where the right strip also lands on a multiple of 64: left strip from stored column 0 (trim register 0444 = 001e0018), right strip from stored column 2368 (04a4 = 00000036). Each value is one Sony's code writes itself, but never in this combination. Result: joined columns 24 to 3863, all 3840, with Sony's usual 20-column overlap. The last 12 lie outside Sony's visible area (12 to 3851). Sony's code computes the second address from the first (written at 0x639d8ef8), so a mod would have to change that; not built. Memory load is higher than for compressed raw [OPEN].

**B. Repacked, compressed, 7 bits per byte.** Survives the clip, but every byte must be rewritten. The ZV-E10 project reports about 160 MB/s per core and 213 with three threads for plain copying [OTHERS], so repacking 227 MB/s by processor looks too slow [CALC]. Fine for HD (55 to 69) and half-size Super 35 (114 to 142, tight).
Sending compressed raw without repacking is not safe: if byte values were evenly spread, about 12 % of the 16-byte blocks would contain a clipped byte [CALC].

**Mistake in record E0739:** its packing `0x40 | (b & 0x7F)` loses one bit in every byte. It must be `0x40 + b`, b = 0..127, giving 0x40..0xBF [CALC].

## What a capture box must do
- Take 3840x2160 at 23.976, 25 and 29.97p, 8-bit 4:2:2, and hand over uncompressed 8-bit 4:2:2 (UYVY or YUY2) with no scaling, range change, colour conversion, noise reduction or dropped frames.
- Sustain 398 / 415 / 497 MB/s [CALC]. A 5 Gbps USB box is marginal: Magewell's own table reportedly gives 25 fps for 4096x2160 YUY2 on 5 Gbps and 30 on 10 Gbps [OTHERS, search extract; the page itself failed to load]. Thunderbolt is the safer class.
- Recorders that only store ProRes, DNx or Blackmagic RAW destroy packed data. The [Video Assist](https://www.blackmagicdesign.com/products/blackmagicvideoassist/techspecs) page lists only such formats.
- [UltraStudio 4K Mini](https://www.blackmagicdesign.com/products/ultrastudio/techspecs): lists HDMI 2160p24/25/30, 4:2:2, uncompressed 8-bit 4:2:2, Thunderbolt 3, macOS. The page does not say capture is byte-exact.
- [Magewell USB Capture HDMI 4K Plus](https://www.magewell.com/tech-specs/usb-capture-hdmi-4k-plus): lists YUY2/UYVY and 2160p up to 30, limited by USB bandwidth; 8-bit 4:2:2 is not among its listed inputs, and it has built-in colour conversion.
- **None of the pages read promises unchanged pixels. Test with a known pattern before buying.**

## USB-C: public facts and this Mac only
- 5 Gbps leaves 500 MB/s after encoding; 400 to 450 in practice [OTHERS: [USB 3.0 article](https://wikipedia.com/wiki/USB3), search extract].
- ZV-E10 project [OTHERS, from notes/nolan_usb_raw.md]: 213 MB/s best, 2016 px wide, 24/30p, no lost frames claimed; 4.9K marked unfinished. Copying was the brake, not the cable.
- This Mac (M4 MacBook Pro): three Thunderbolt/USB4 ports, up to 40 Gb/s each [read from the system].
- **The camera is plugged in now and linked at 480 Mb/s, USB 2 speed** (at most 60 MB/s) [read from the system]. Cause unknown: cable or camera mode. Only the Mac's device list was read.
- Mac disk: 1686 MB/s over 6.4 GB, slowest 1 GiB stretch 1442 [measured, test file deleted]. Fast enough. Only 36 GB free: a 24 GB recording would last about 60 s at 398 MB/s [CALC].

## Smallest first camera check (step 1 is built, not yet run on a camera)
**Step 1, no capture box.** Camera on a 4K TV by HDMI, movie mode. A small mod only READS the display and HDMI settings and saves them to the card: colour type, scan type, plain or compressed, filter, limiter, clip. No writing. It settles most open points on settings, and can kill the idea for free. Reading must stay within blocks known to be powered.
Built 28 Dec after the owner's go-ahead: `t/raw_external/hdmi_check` (steps in README.md, pack in pack/). Simulated only: the mod alone, through the real loader, and the finished pack; every wrong read or any write to camera memory fails the test. The driver's status file is /proc/udm/hdmi (seen in the virtual camera). The HDMI page is read only while that file says OUTPUTTING and the mode is 4K; not proven on a camera that this is enough. Steps 2 and 3 are not built.
**Step 2, only if step 1 looks good and a suitable box can be borrowed.** Show one still test picture and compare every byte: all 256 values in both byte positions, single-pixel spikes, alternating columns (filter), a marked strip across the join, a frame counter. Pass = only 0x00 and 0xFF differ, same result over 1000 frames.
**Step 3:** one uncompressed raw window. Only after the raw sessions have a raw picture in memory.

## Limits of this work
- The simulator shows settings only. Some system calls were replaced by "return 0", and the display state was forced; in some other states 25p and 30p pictures were not applied.
- Not run: virtual camera, real camera, any capture box.
- Tools: t/raw_external/ (line.py = picture path; s3.py rates; s4.py colour; s5.py raw windows; disk.py).
