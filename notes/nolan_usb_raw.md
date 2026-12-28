# Nolan's RAW recording over USB on the ZV-E10, and what carries over to the A7 III

Read 27 Dec 2026, 19:33 to 19:38. Source: github.com/nolan2628/ZVE10-Plugin, commit 7214ac9c (25 Dec 2026), GPL-3.0.
**Facts only, in our own words: never copy his code into our MIT mods.** Nothing here was tried by us on a camera.
Marks: [HIS] his docs or code say so / [FW] seen in our 4.04 firmware / [CALC] calculated / [OPEN] not known.
RAW on the A7 III is being worked on by the session "A7III 10-bit 4K and raw video paths" (t/raw10). This note is input for it.

## What he really records [HIS]
| Mode | Pixels | Compressed (Sony's cRAW, 1 byte per px) | Uncompressed (12 bit in 16-bit words) |
|---|---|---|---|
| HD 30p | 2016 x 1134 | 2,286,144 B a frame | 4,572,288 B a frame |
| 3:2 "open gate", 24p or 30p (sensor mode 10, 3x3 binning, 1996 x 1332) | 2016 x 1336 | 2,693,376 B | 5,386,752 B |
- 30 pictures a second, his notes say zero lost. **It is 2K, not 4K**: "4.9K 30" and recording to an SSD are marked as work in progress in his README.
- Optional packing to true 12 bit in the camera (2 px in 3 bytes). Sound goes along as 48 kHz stereo.
- SD card recording is off while it runs. PC side: a Windows program or Python (pyusb), then CinemaDNG + WAV.

## How the picture gets out of the camera [HIS]
- PC Remote mode (PTP, driver `usbg_stillimage.ko`, USB id 054C:0D97), 5 Gbit/s, bulk endpoints 0x81 / 0x02 with the largest burst.
- No driver of his own (no FunctionFS on the camera). In the camera's main program he takes over three function pointers of `libptp.so` (get buffer, receive, send), answers his own PTP commands 0x9F01 to 0x9F09 and passes everything else on to Sony.
- **Best speed 213 MB/s. The brake is copying**: the processor copies each frame from the ring into Sony's USB buffer (one core about 160 MB/s, three threads 213). The driver can also send from a physical address (his notes on `usbg_sen.ko`, flag bit 1), which would save the copy; he does not use that.
- A length that is a multiple of 1024 makes the driver add an empty packet, so he avoids such lengths.

## Where the RAW comes from [HIS]
- The main chip's memory write channel **W0 (0xF3002380)**, switched on beside Sony's own W1 while a movie records. Source: HEAD0 (0xF3000478 bit 0) through the block RdcW0 (0xF3010400 on: compressor on, or passed by).
- Ring: the channel wraps by itself (start 0x20, bytes per line 0x24, lines - 1 at 0x2C, slots - 1 at 0x34, jump back 0x38). The slot in work is read from the current address at +0x10.
- Needed besides: clock bits in 0xF3000118 and 0xF3000178 before touching 0xF3010xxx, source select 0xF3000C04 / 0xF3000C10, and **a higher bus priority for W0 (0xF2804114 = 0x40000470)**. Without that he lost frames: the input buffer overflowed and Sony rebuilt the pipeline (error 0x20a).
- He keeps the switch alive from a routine that runs about 200 times a second on Sony's camera core, and saves and restores every register.
- Memory for the ring: Sony's memory units 0x307 / 0x308 (100 MiB at 0x24000000), else 0x288 (50 MiB), 0x3C2 (28 MiB), 0x3C8 (15 MiB), plus small ones.

## The same parts on the A7 III
- `usbg_stillimage.ko` is there with the same functions (data mmap, data write, physical buffer), and `usbg_sen.ko` too; no FunctionFS [FW]. `libptp.so` is not in our unpacked folders yet [OPEN].
- The camera core has the same base address and the same classes: RdcW0 (vt 0x646b9748), CamAif (0x646b9538), CamHead (0x646b9600), Iif (0x646b9880) [FW]. The channel block at 0xF3002000 has the same layout (research_rawvideo.md) [FW]. His function addresses are NOT ours.
- W0 is unused in live view on our camera, as on his [virtual camera, 24 Dec].
- What reaches the main chip here (research_rawvideo.md): HD 2000 x 1124 at 16 bit, up to 60/s. 4K 24p 2 x 3936 bytes x 2376 lines, 4K 30p 2 x 4096 bytes, on two pipelines. Read as 16 bit that is 3936 / 4096 px across, already made smaller by the front-end chip [CALC, bit depth inferred from the line length].

## Data rates for our camera, MB/s [CALC]
| Mode | cRAW, 8 bit | 12 bit packed | 16 bit |
|---|---|---|---|
| HD 24p | 54 | 81 | 108 |
| HD 30p | 67 | 101 | 135 |
| HD 60p | 135 | 202 | 270 |
| 4K 24p, 3936 x 2376 | 224 | 336 | 448 |
| 4K 30p, 4096 x 2376 | 292 | 437 | 583 |
- His best is 213. So HD fits, cRAW up to 60p with room to spare. **4K 24p in cRAW is just above it**: only with sending straight from the ring, and never tried by anyone we know of.

## Not known [OPEN]
- Does W0 run beside W1 in our movie modes, and on both pipelines at once for 4K? Memory load and heat?
- Does our PC Remote mode run at 5 Gbit/s, and does it let a movie record?
- The virtual camera can check the switching logic, not the real bus load or the USB speed.
