# raw10: findings of the coordinating session (27 Dec 2026, 19:30 onwards)

State 19:44: the nine-agent swarm (run wf_80d6c357-791) was stopped when the session closed. NO agent finished, NO report exists.
Their scratch files are in t/raw10/<job>/, their transcripts in ~/.claude/projects/-Users-jovanxin-Youtube/daa2189b-.../subagents/workflows/wf_80d6c357-791/.
The usb agent was stopped by a safety filter: that job is NOT to be rerun or reworded (told the owner). USB statements rest on existing records and the public ZV-E10 project, marked "not re-checked".
Do not resume the workflow as it is: it would start all nine again, the usb job included. 5-hour window was 83 % used at 19:44 (resets 06:00 UTC).

Tools made: t/raw10/coord/ck (= chk.py: `ck av ADDR:N`, `ck av bl TARGET`, `ck av lit VALUE`, `ck av b|w ADDR N`, `ck av s REGEX`, any ELF instead of av),
t/raw10/coord/vt.py REGEX (C++ classes, vtables, slots), t/raw10/coord/modes.py (front-end storage format of every mode, runs Sony's lookup).

## Read in the 4.04 machine code by me
1. Front-end DMA (FE-DMAC): dispatcher 0x637ab50c, only three wrappers call it (0x63ce8d0e, 0x63ce8d28, 0x63ce8d34); their callers: 0x639d6fa8, 0x639d70d2, 0x639d7172, 0x637a67d4 (reads one DDR controller word through 0x0103BFF0 = 0xFC03BFF0), 0x63ce60fa.
   Address translation 0x63d5232a = +0x05000000 (0xFC000000 -> 0x01000000), 0x63d52330 the reverse.
   Region test 0x63d5235a(addr): 0xFC000000 + 0x200000 -> class 3; 0x01F60000 + 0xA0000 -> class 2 (internal RAM of the front end); 0x80000000 + 0x40000000 -> class 1 (my reading: the front end's own picture memory, 1 GB window); else 0.
   Method table 0x63e31ad4: class 1 -> 2, class 2 -> 2, class 3 -> 1. Method 1 = main chip's DMA directly (0x639d6d70). Method 2 = front-end DMA channel 2 into a 4 KB buffer at 0x0103F000 (= 0xFC03F000), two halves of 2 KB in turn, main chip's DMA (0x639d6eec) empties it.
   So Sony's routine 0x639d6fe8(1, dst, src, len) can copy front-end picture memory out. Slow by construction (2 KB pieces), speed NOT measured. Callers 0x639d0f0a and 0x639d102c (what they dump: not decoded).
   Consequence for H1: a full-rate copy by this engine is unlikely (no direct main-memory destination seen); it is a safe way to read ONE stored picture.
2. Front-end storage size function 0x637a5b54(format, width): 0 = 2 B/px; 1, 4, 5, 6 = half a byte per px; 2, 7, 9 = 1 B/px; 3 = 12 bit packed (width rounded up to 16); 8 = error.
   Every mode record (lookup 0x637ae764, unit pointers +0x5c.., record: u16 pitch, x, y, w, h, n; u32 format at +0x1c), by running Sony's lookup: 4K 24p (transfer mode 4, 0x68) 6080 x 3437 format 2/9; 4K 30p (0) 5056 x 2855; Super 35 4K (0x3d/0x3e) 3904 x 2219; HD (0x17/0x18) 2080 x 1149 format 0 (16 bit); HD Super 35 (0x26/0x27) 2016 x 1115 format 0; stills 6048 x 4067 and 4032 x 2975 format 2. NO mode uses a 4-bit format.
3. RCRAW_EN (records 0630/0632/0635) is only the small autofocus side path (640 x 480 at most): not a raw video path.
4. SetRawOut 0x6377a428 = slot 17 of every CamCore controller. Two kinds of target by C++ type: CamCore::RdcImage (typeinfo 0x646edae4) and CamCore::TanzOutImage (0x646edadc..; name "TanzOutImage"), base CamCore::Image (0x646e25a4). encType argument 1 -> format 1, 2 -> format 4 ("ENC4"); then width / 3 with format 3 after a check that the width is a multiple of 48.
   It programmes the channel object at this+0x2c through 0x6377d870 -> 0x639da608(handle [obj+0x20], ...). WHICH channel (W0 or W1) is the open point; on the ZV-E10 slot 17 is noted as the W0 route.
5. Class map 4.04 (vtable: slots): CapController 0x646b8ff0, EEController 0x646b91d8, SplitEEController 0x646b9358 (two halves, 4K), SplitEESubController 0x646b93c0, SuperSlowCapController 0x646b94e0 (own slot 17 = 0x6377d1f8), CamAif 0x646b9538 (2 = 0x63ccd006, 3 = 0x63ccd030), CamHead 0x646b9600, CamRdc 0x646b96e8, RdcW0 0x646b9748 (7 = 0x6377dd64, 8 = 0x63cd0502), RdcW1 0x646b9778 (7 = 0x6377dc90, 8 = 0x63cd03ec), IifDec8 0x646b97a8, Iif 0x646b9880.
6. 8-bit sizer 0x63d42b14: flag set -> align64(w) * h bytes, else w * 2 * h: agrees with E0824.

## Outside evidence (not ours, not tried by us)
- notes/nolan_usb_raw.md, github.com/nolan2628/ZVE10-Plugin (GPL-3.0, commit 7214ac9c, 25 Dec 2026): ZV-E10 (same main chip) records Bayer raw during a movie: HEAD0 (0xF3000478 bit 0) -> RdcW0 (0xF3010400, compressor on or bypassed) -> main-chip channel W0 (0xF3002380) -> ring in DRAM, beside Sony's W1; 2016 x 1134 (HD) or 2016 x 1336, 24/30p; needed a higher bus priority (0xF2804114 = 0x40000470). Bytes per frame 1 B/px compressed, 2 B/px as 16-bit words (12-bit data). His header notes silent shutter reads the sensor at 12 bit.
  This is hypothesis H3 running on a sibling body. For the A7 III it is OPEN until shown on 4.04 (first core and, for 4K, second core).

## Corrections to tell the owner
- The front end is NOT shown to sit on PCIe (record 0790 is about link-up and the card reader).
- "Anything already finished is kept" (my message 19:41): nothing had finished.

## HDMI driver (fw404/sys/kmod/hdmi.ko, read by me with the hdmi agent's scratch tools, 27 Dec 19:55)
- 808 register names `addr_XXXX[_bits]`; the numbering is the DesignWare HDMI TX map (0x4001 clock disable bits 0..6, 0x4002 resets, 0x4004 flow control, 0x1018 GCP, 0x1019 AVI, 0x10E3 packet enable, 0x4100.. CSC, 0x0200 TX_INVID0, 0x0801/0803/0804 packetizer). [ASM names; the map itself from memory of the public Linux driver, web check still to do]
- hdmi_core_task_reso: if [r4+0x90] == 2 (RGB): 0x0200[4:0] = 0x01, 0x1019[1:0] = 0, 0x0804 = 0x47. Else: 0x0200[4:0] = 0x16, 0x1019[1:0] = 1 (4:2:2), 0x0804 = 0x0D. Both: 0x0803[1:0] = 0. There is NO 10 or 12-bit branch.
- Stock bytes (.text offsets, ARM code): 0xb718 `16 10 a0 e3` (0x16; public map: 0x14 = 10 bit, 0x12 = 12 bit); 0xb73c `00 10 a0 e3` (0x0803 = 16 bit; 1 = 20, 2 = 24 bit).
- hdmi_core_set_csc_range_clip (0x9bf8): 0x4004[0] = 1 (picture goes through the colour converter), 0x4100[7] = 1, limits 0x411A/B = 0x00FE, 0x411C/D = 0x0001, 0x4101[7:4] = 0 (8 bit), 0x4101[1:0] = 1. So today bytes 0x00 and 0xFF are clipped to 0x01/0xFE on the way out.

## W0 / W1 settled on the A7 III 4.04 binary (27 Dec, coordinating session) [ASM]
- Channel table 0x63e33158 (12 bytes each: block base, channel base, flags), used by 0x639d8e4c & co: port 0,1,2 = 0xF3002200/280/300 (read R0..R2), 3 = 0xF3002380 (W0), 4 = 0xF3002400 (W1), 5 = 0xF3002480 (W2); second half: 6..11 = the same at 0xF3102000.
- CamCore::CamAif = Sony's "channel + optional compressor" object: +0x18 image address, +0x20 port, +0x28 compressor object (CamRdc/RdcW0/RdcW1) or 0. Init 0x63ccd070(obj, base, port, rdc). Configure = 0x6377d870(obj, transfer config, compressor config): transfer type 0 / 1 = memory (type 1 sets field 2), 2 = direct line; compressor config [0] = 0 none, 1..5 = encType; without a compressor object encType != 0 is refused.
- Set-up function around 0x6377fb58 (first half) and 0x6377fcb8 (second half): per half six CamAif at container +0x6c4 (port 0/6 with a decompressor), +0x6f4 (1/7), +0x724 (2/8), **+0x754 (port 3/9 = W0, with its own compressor RdcW0)**, **+0x784 (port 4/10 = W1, with RdcW1)**, +0x7b4 (5/11 = W2, none). Containers are 0x860 bytes, first and second half.
  So W0 with a raw compressor exists and is initialised by Sony in BOTH halves on this camera.

## SetRawOut = W0 (corrects research_rawvideo.md, which says W1) [ASM, read end to end]
- Controllers keep the channel objects at +0x4c R0, +0x50 **W0**, +0x54 **W1**, +0x58 R2, +0x5c R1, +0x60 W2, +0x64 (SplitEE: R0). Bound for CapController 0x63cc9fde/0x63cc9fea, EEController (movie/live view) 0x63ccbb92..98 (not in its mode 0x17), SplitEEController (4K, two halves) 0x6377cc04..0e.
- "Acquire channels" 0x63ccaad4(this, R0, W0, W1, R2, R1, W2, R0b flags): role +0x28 = R0, **role +0x2c = W0** (0x63ccad6c..70), role +0x30 = W1 (0x63ccad88..8c), +0x34 = R2, ... Error 0x2003 if the object is missing, orr 1 if already taken.
- SetRawOut 0x6377a428 (slot 17 of ALL controllers, movie and 4K ones included; SuperSlow has its own) loads [this+0x2c] = W0 every time (0x6377a5fc, 0x6377a65a).
- Used by Sony for every still: Stage_ExpRead.cpp ReadExecuteBase 0x639076b8 builds an RdcImage (ctor 0x6377d3d8) at the caller's memory (p_raw_out_dmm_info: address, size) when mode flag 8 is set; format 0x639186a4 (0, 1 or 2).
- Command 0x40BD SET_RAW_EXTERNAL_OUTPUT on 4.04: handler 0x63be56a8 only stores three values at state +0x908/+0x90C/+0x910 (state from 0x63be5844) and answers; reader found so far: only the echo check 0x63be8be4. Same dead stub as E0739 (a6400).

## Sony's shared frame set-up takes raw out (W0) AND picture out (W1) together [ASM]
- 0x63ccb4f4(this, r1, r2, rawIn, [sp] rawOut, [sp+4] picture out (W1), [sp+8].. others): claims R0 / W0 / W1 / ... from which of them are non-zero (call 0x63ccaad4 at 0x63ccb568), then calls slot 17 SetRawOut for rawOut (0x63ccb5e6) and 0x6377a9cc for the W1 image. Public entry 0x63ccb6c6 (tail call at 0x63ccb736); callers 0x6377a39c, 0x6377ba54 (EEController = movie/live view), 0x63cc9efa, 0x63ccba26, 0x63ccbd9a. Split (4K) pair 0x6377c1b0 (called 0x6377c916) also passes a rawOut and a W1 image for each half (0x6377c30e / 0x6377c314). A class CamCore::SplitRdcImage exists (0x63f24852) = raw image for two halves.
- Slot 16 0x63ccae1c(this, config, image): claims W0 alone (r2 = 1), sets the head's picture window (0x63cca83e copies image+4.., 0x63ccf0c8) and calls SetRawOut. Refused (0xD03) when this+0x70 is set or 0x6377a408(mode) is true. OPEN: does the running movie path pass rawOut = 0 (expected), and does it accept a second claim while running.

## W0 COMPRESSOR SETTINGS: HALF A BYTE PER PIXEL EXISTS [ASM + EMU: Sony's function 0x63ccd17c run by t/raw10/coord/linebytes.py]
- Bytes per line for (encType, width): type 0 = 2 B/px; **type 1 = 0.5 B/px**; type 2 = 1 B/px (cRAW); type 3 = 0.75 B/px; **type 4 = 0.5 B/px**; 5 and up = 1.
- RdcW0 set-up 0x6377dd64 has a register branch for each: types 1 and 4 -> compressor mode 2 (0x63cd0140(base,2)), size (w/4-1, h-1), type 1 with threshold constants, type 4 without; types 2 and 5 -> mode 1, size w*h/32-1, curve constants, 0x28a0; type 3 -> mode 3, size (w/16-1, h-1).
- Text "encType must be ENC4 when RAW is precompressed in the imager" tests for type 1: ENC4 = type 1.
- Sony's stills path returns type 1 for some capture modes (0x639186a4), so it is used on this camera; which modes: see below. The bit layout of ENC4 is NOT decoded here: a decoder for the Mac still has to be made.
- Rates [CALC]: 4K 24p 3936 x 2160: 101.9 MB/s at type 1/4 (203.8 at type 2); 4K 30p 4096 x 2160: 132.6 MB/s (265.1). Slot 1 measured about 148 MB/s.

## Encoder input check, run by me on this camera's vcd_firmware.bin (t/raw10/encoder/emu_val.py, 27 Dec 20:3x) [EMU]
- Input validator 0x80118c98 (kseg0) returns 0 (= accepted) for 3840 x 2160 with format 5 (10-bit 4:2:2, 9600 bytes/line), 4096 x 2160 format 5, 4096 x 4096 format 5, 3936 x 2376 format 4 and 5. Rejected: width 4098 and 6080 (0x3006), format 7 and 8 (0x301e). The H.264 parameter check 0x80118e98 accepts High 4:2:2 (profile 122, 10-bit field = 1) and refuses the next higher bit-depth value (0x304a) and 16 slices (0x3045).
- vcd_firmware_testing.bin has the same check (0x8010e1c0), same answers.
- So the encoder takes real 10-bit 4:2:2 at 4K. What is missing is a producer.

## The movie / live view frame function hands a raw-output pointer to the controllers [ASM, read]
- 0x6393c900 = shared live view + movie frame set-up (15 callers). It calls 0x63779f1c -> EEController 0x6377b7a0 (one half; from 0x6393ce32, 0x6393d0ba, 0x6393d1a6) and 0x63779eac -> SplitEEController 0x6377c334 (4K halves; from 0x6393cf44).
- Argument order of both: r1, r2 = raw IN, r3, stack [0] flag, [4], **[8] = raw OUT (W0) = register r5 of 0x6393c900**, [0xc] = picture out (W1) = r8. So Sony's movie code has a live variable for raw out; where it is non-zero: see below.

## SONY'S MOVIE CODE HAS TWO BUILT-IN RAW OUTPUTS THROUGH W0 [ASM, read by me end to end, 27 Dec 2026, about 19:55]
In 0x6393c900 (live view + movie, one half and 4K halves), before the controller call:
- 0x6393cb3e: if the 16-bit number at ctx+0xbc is not 0xFFFF (0x63d40a04) OR byte ctx+0xe29 != 0, then r5 = raw image (else r5 = 0 = no raw out). r5 goes to the controller as raw OUT = W0.
- Way A (0x6393ca5a..90): memory block record at ctx+0xbc = {u16 id, u8 at +2, ... +8 address, +0xc size}. Image: transfer type 0 (memory), compressor type **1 (half a byte per px) by default**, 2 when byte +0x1d of a settings object is 1.
- Way B (0x6393ca3a..58): flag ctx+0xe29, address ctx+0xe2c, size ctx+0xe30, compressor type ctx+0xe34 (any type). Filled at 0x639353da..0x639353ee from a request record [frame+0x54]: byte +0x1a = raw wanted, +0x18 = picture wanted (0xe28), u16 +0x1e, u32 +0x20 address, u32 +0x24 size, byte +0x60 compressor type. One request at a time (byte +0xa of the object from 0x63adfc40 is set to 1 when taken).
- Image record layout: +0x2c transfer type (0 = memory, 2 = direct line), +0x30 count/kind, +0x34 address, +0x38 size, +0x60 compressor type.

## 4K: Sony's two-half controller writes ONE raw picture from both halves through W0 [ASM, read by me end to end, 27 Dec 2026, about 20:00]
- 0x6377c334 (SplitEEController, called for 4K movies from 0x6393cf44 with raw OUT = r5 of the movie code, [sp+0x298]):
  - 0x6377c5d8..0x6377c6d8: if raw out != 0: rawOut+4 = aligned width(half A) + aligned width(half B); rawOut+8 = height; crop rects copied. [sp+0x34] = aligned width of half A.
  - 0x6377c764..0x6377c7aa: sub-image A = rawOut+0x7c: +4 total width, +0x60 (x offset) = 0, +0x78 = compressor type (rawOut+0x60), +0x84/+0x8c = 0. Goes to 0x63ccb4f4 (half A) as raw out.
  - 0x6377c8e4..0x6377c916 -> 0x6377c1b0 for half B: sub-image B = rawOut+0x10c: +4 total width, +0x60 (x offset) = width of half A, +0x78 = compressor type.
- SetRawOut 0x6377a428 has an explicit branch for these sub-images (dynamic cast at 0x6377a4aa): it calls 0x63ccd1a8(W0, &transfer, type, total width, x offset, own width, height, ..) = start address and line stride for "my half inside the full picture".
- So 4K raw through W0 in both halves is a built-in function of Sony's movie code, not something a mod has to invent. Never seen running; no A7 III menu uses it as far as known.

## What Sony uses it for: "DualRec" = a still taken while a movie records [ASM]
- Strings/files: Stage_DualRec.cpp, DualRecResManager.cpp, SetDualRecParam(), sa_func_DUALREC_BAYER_*, "(DualRec) Can't Get CAM_REG_DRECSTL" (Sequence_Movie.cpp and Sequence_MovieSplit.cpp).
- Trigger: frame types 0x139 and 0x145 (table at 0x639348ba) set ctx+0x30c = 1/2/3; then the memory block no. 6 of the DualRec manager (0x639325dc) is copied to ctx+0xbc (0x63945ce6 HD, 0x63947940 4K), which switches raw out on in 0x6393c900.
- Second user: CS/CS_ExportAPI.cpp, one-shot export of a picture (memory id 0x3a8) or a raw (0x347 / 0x166) of one frame; address/size/type from a RAM record. Trigger not traced.

## 28 Dec 2026, about 11:10: RAW during a film, several frames in a row, HD and 4K [SIM: Sony's 4.04 code on saved memory, simulator t/raw4k/sim.py by the other session; my scripts hd_raw.py, film_raw.py]
- HD full frame = sensor modes 0x05 / 0x07 (frame function 0x63945a28): W0 RAW 2016 x 1136, W1 normal picture 2000 x 1124 (4000 B x 1124, the size seen in HD standby). Modes 0x32 / 0x33: RAW 1952 x 1096, picture 1920 x 1080.
- Way A (memory block at ctx+0xbc), 5 frames in a row, new address each: RAW goes to each new address, the W1 set-up is identical to the same film without RAW, Sony's end routine 0x639354fc gives the block back (number -> 0xFFFF) every time. HD kinds 1 and 2; 4K modes 0x1f kind 1 and 0x13 kind 2 (both halves).
- Hardware writes that differ from the film without RAW, outside W0 and its compressor: HD 5 (0xF2804114 and 0xF2807064 = 0x40000470 priority, 0xF3000118 / 0x178, 0xF3000478 bit 0 = W0 on); 4K 10 (the same for both halves, and 0xF3x00904 field [9:8] 1 -> 2, meaning not looked up). All written by Sony's code.
- The hardware's "picture finished" event does not exist in the simulator: I called Sony's release 0x638e62c0 for what each frame had taken. Without that, no second frame starts, with or without RAW.
- 4K frame function returns 5 in its second step with AND without RAW (exit at 0x63948f96 after it queues follow-up work); HD returns 0.
- Kind 2 needs the settings byte +0x1d = 1 (read at 0x6393ca70), forced in the simulator; default is kind 1.
- CORRECTION to my 27 Dec rates: W0 takes the picture BEFORE the scaler. 4K sizes: 6208 x 3392 (mode 0x1f), 5472 x 2828 (0x13), re-run by me, same as notes/raw4k.md.
- HDMI register names checked in the public Linux driver (dw-hdmi.h / .c): 0x0200 video mapping 0x16 / 0x14 / 0x12 = 4:2:2 at 8 / 10 / 12 bit; 0x0803 = remap 16 / 20 / 24 bit; 0x0804 = 0x0D is the 4:2:2 output. The clip limits 0x411A..D are not in that driver.

## 28 Dec 2026, about 11:20: both cards allowed (owner, 28 Dec), and what of a 4K RAW frame has to be saved
- **Owner, 28 Dec: "We can write to both cards I don't mind."** So the limit is slot 1 + slot 2 = 148 + 68 = 216 MB/s [OTHERS, photo bursts by one tester; both at the same time not measured].
- HD 60p = sensor mode 0x05, standby and recording [REC, virtual camera: notes/research_rawvideo.md]. So 2016 x 1136 is right for HD 60p.
- **Width without the strip that both halves contain** [SIM; reading of the registers mine]: register +0x980 (low half) = where half B starts, in pixel pairs: 0x594 (mode 0x1f), 0x480 (0x13), 0x34c (0x4c). Mode 0x1f also skips 32 pairs in half B (+0x930 = 0x00200000). So half B starts at column 2920 / 2304 / 1688; strip = 184 / 448 / 488 columns; useful width = 6024 / 5024 / 3864 (front end sends 6080 / 5056 / 3904 [REC]).
- **Block +0x900 is the RAW output's own crop window**: +0x930 start (x pairs << 16 | y), +0x934 end; its size is exactly W0's size in all four modes tested; Sony uses a start of 32 pairs in mode 0x1f half B. Written by 0x63783766 from a table (+0x110). NOT tried: a smaller window. Open: whether the block sits in the normal picture's path as well (in mode 0x4c the normal picture's block +0x600 is 2120 wide, not 2176, which speaks against it).
- **Dead end: lcut / rcut.** SetRawOut takes a left and a right cut per half (image +0x84 / +0x8c; text "AIF%d RDC param error. encType[%d] lcut[%d] rcut[%d]"), and with a cut the memory layout comes out seamless (t/raw10/coord/cut.py). But the compressor of W0 (0x6377dd64) ignores both values: only the one of W1 (0x6377df9c) subtracts them. Do not use.

## 28 Dec 2026, 11:15 to 11:40: RAW in every frame, now in the FULL virtual camera (Sony's whole 4.04 software, movie standby) [VC]
Scripts: t/raw10/coord/vc_go.py, vc_menu.py (drive the camera), vc_film.py (way A), vc_c.py (way C), vc_soak.py, vc_time.py + vc_fields.py, vc_steps.py, vc_count.py, vc_cdbg.py. Recordings: t/raw10/coord/vc/.
The virtual camera writes no RAW data and shows no memory load, heat or real speed. The debugger did the writing, not a mod.
- **Sensor modes Sony itself chose:** HD 60p 0x05; 4K 24p full frame 0x1f; 4K 30p full frame 0x13; Super 35 4K 24p **0x4d**, 30p **0x4c**.
- **Way A** (block at +0xbc, kind 1): HD, 0x1f and 0x4d, 12 to 30 frames in a row. RAW output in every frame that asked, controller answers 0, W1 registers identical to the same film without RAW, block given back every time, guest time per frame the same, live picture fine afterwards.
- **Way C, new and better:** AFTER Sony's prepare (0x639345d8) write into the frame object: u16 +0xe2a number, u32 +0xe2c address, u32 +0xe30 size, u8 +0xe34 kind, last u8 +0xe29 = 1.
  - The same fields Sony's one-shot request fills, but the request also switches the normal picture off (0x63935416: +0x5c0, +0x304 = 0). Written afterwards, +0x5c0 stays 1: W1 on and identical.
  - Any kind per frame, no settings byte +0x1d, no pointer or code changed. Prepare itself clears the fields (0x63935364..78), so write after it.
  - Every frame that asked got its RAW, matched by address (8 of 8, in 0x4d 10 of 10): kind 2 in 0x05, 0x1f, 0x13, 0x4c, 0x4d; kind 1 in 0x05, 0x1f, 0x4d. **Soak: 0x4d kind 2, 150 frames in a row**, 149 controller answers, all 0; "RAW finished" 148 times (two frames were still under way at the stop); all frame objects free again.
  - Sony's lock object (table 0x643ab4ac here, 0x63adfc40) gets +0 = 1, +9 = 1, +0xa = 2 and number, address, size for every finished RAW: a ready signal per frame. A mod must clear it when it stops.
- **0x2406 = the memory given is too small** (my mistake: 16 MB for a 21 MB picture, 0x1f kind 2). Every such frame was lost, the camera went on. With 24 MB: 8 of 8.
- One message "EvtDrvnTsk) Send Err" turned up in a RAW run; it comes just as often without RAW (1 and 1 in two runs of about 60 frames): caused by the debugger's stops.
- **Sony's own size note in the frame object** after the RAW set-up: +0x16c / +0x170 joined RAW, +0x184 / +0x188 left, top, +0x18c / +0x190 visible. The joined widths equal my reading of register +0x980, so the strips are settled:

| mode | stored | joined | visible | starts at | strip |
|---|---|---|---|---|---|
| 0x05 HD 60p | 2016 x 1136 (one half) | 2016 x 1136 | 2000 x 1124 | 6, 6 | none |
| 0x4c, 0x4d Super 35 4K | 4352 x 2176 | 3864 x 2176 | **3840 x 2160** | 12, 8 | 488 |
| 0x13 4K 30p | 5472 x 2828 | 5024 x 2828 | 5012 x 2820 | 6, 4 | 448 |
| 0x1f 4K 24p full frame | 6208 x 3392 | 6024 x 3392 | 6000 x 3376 | 12, 8 | 184 |

## 28 Dec 2026, 11:20 to 11:40: how much time a mod has to hand over the memory [CODE + VC]
- **Exactly one frame, by design.** A frame's job runs in steps; step 0 straight after prepare, step 1 = the RAW set-up. Step 1 answers "wait" until the countdown at core state +0x530 (0x640e13c4 + 0x530) is 0 again, that is, until the next frame starts [CODE: HD 0x63945af2, 4K 0x639476c0; only sensor mode 9 is exempt]. Seen in all recordings: countdown 3, 2, 1, 0 in 0x13; prepare to RAW set-up = 1.00 frame periods in 0x05, 0x1f, 0x4d (matched by address).
- In real time that is one readout: 41.7 ms at 24 per second, 33.4 at 30, 20.9 at 47.95, **16.7 at 59.94** [CALC]. HD 120p would leave 8.3 ms. The virtual camera itself runs at 68 ms a frame, so these times are calculated, not measured.
- **What a polling thread sees:** object in use = first word 0x646BDC10; prepared, RAW not set up yet = u32 +0x16c is 0; afterwards +0x16c = the RAW width. The end comes 2.4 (HD) to 3 (4K) frames after prepare. So a piece of memory that was handed over stays tied up for 2.4 to 3 frames.
- In the first step after the set-up the 4K function saves the blocks to its stack, clears them and puts them back (0x63948700..0x63948812): a block written in these microseconds would be lost. Way C's fields are not touched there.
- Correction for readers of t/raw10/coord/vc/time_hd.txt: a "RAW set-up done" right behind a "prepare" belongs to the frame BEFORE.
- Open: frames per second of these jobs on the real camera in HD 24p / 30p and Super 35 4K 30p (the sensor may read twice as often there; then take every second frame).

## 28 Dec 2026, about 11:43: the Mac side for HD RAW [tested on made-up frames only]
- HD is one half, so nothing has to be joined. `tools/rawvideo/rawvideo.py frames OUT FILE --width 2016 --height 1136 --packing craw2 --fps F` already reads bare kind 2 frames. Test t/raw10/mac/test_hd_film.py: 5 frames, one DNG each, right order, every pixel as decoded, tone curve knees 2000 / 3200 / 5700 / 8100 = the ARW curve's.
- Sony's visible area is 2000 x 1124 from (6, 6). `--crop 2000x1124` takes (8, 6), two columns off: harmless.

## 28 Dec 2026, 11:46: raw over HDMI without the double strip [CALC on two sessions' results, not tested]
- Super 35 raw as stored: 4352 columns = two halves of 2176. The right half begins at joined column 1688, so 488 columns are stored twice. A plain 3840 window across the seam holds 3840 - 488 = 3352 different columns.
- The display's line-out reads a 3840 picture as two strips of 1984 columns that overlap by 128. Each strip has its own address, length and gap register: left 0xF34412a0 / 12a4 / 12a8, right 0xF34415a0 / 15a4 / 15a8. Seen in the cable session's dump t/raw_external/s2_size.txt (4096 wide picture, crop 3840: 12a0 and 15a0 move together, 0xe80 bytes apart = 1856 pixels x 2).
- With joined start s = 0 to 24, the left strip (s to s + 1983) lies in the left half and the right strip (s + 1856 to s + 3839) in the right half, for all 25 starts. Stored start of the right strip = s + 2344. At 2 bytes per pixel the right address must be the left one + 0x1250 instead of + 0xe80; line length in memory 0x2200, gap 0x1280.
- Alignment: 2344 is a multiple of 8, not of 64. Whether the display's reader accepts that, and how Sony's code could be made to set the second address, is open.
