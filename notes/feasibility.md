# Feasibility list: new mods for the Sony A7 III, firmware 4.04

Working file, first version 23 Dec 2026 about 23:30. Since midnight every item of the list has a block; what is still open stands at the end.

**How far this is proven.** Static reading of the real 4.04 files by me, unless a line names another source or says **"ran in the virtual camera"** (real firmware, emulated hardware, no lens, no card, no light). Nothing here has run on a real camera. "LIKELY" means: every piece was seen in the firmware, the feature as a whole was not run.

**Address form.** `ref` = reference base + offset in the library (libObj 0x062C0000, viewUnified2 0x1436C000), ready for a mod's relocation. Odd = Thumb. Even = import stub in ARM code. av-cam addresses are VA; PA = VA - 0x60000000. "Stock bytes" are the first 12 bytes in the 4.04 file: check them before use.

**Rules for every builder.** RAM only. Check stock bytes, read back, roll back. Never write 0x6433ccac, 0x635d6106, 0x63957d66, 0x63957fe2, 0x63957624, 0x63689922. Never copy GPL code (the research repo's colour folder and Magic Lantern are GPL). Some of Sony's own setters write the settings store: only use the ones marked "no store write".

## Overview

| # | Feature | Grade | In one line |
|---|---|---|---|
| 0 | Taking a photo from a mod | **proven in the virtual camera** | post the infrared remote's key event 0x15020012; the shutter wire stays on, no hooks |
| 21 | Sony's live histogram as numbers | LIKELY | 128 luminance bins, about 5 per second, one read call; only while the histogram is switched on |
| 22 | Metered exposure error, shutter, aperture, ISO, focus distance | LIKELY | one read call per value, cached by Sony, no side effects |
| 1 | Red recording border | READY, already in the pack | Cinema HUD "Red Frame" |
| 8 | Wide HDR brackets | LIKELY (own bracket) / open (Sony's 9 x 2 or 3 EV) | shutter dial steps by command 0x6504, up to 127 steps in one command, read back with item 22 |
| AE | Holding the exposure over several photos in P/A/S | **lock proven in the virtual camera** | 0x7610, simplest as `setAel(0)`; survives photos |
| FP | Focus pull A to B with a set duration | LIKELY, not run | Sony's own unused "Shot Transition" engine, four requests, see block FP |
| R | Request numbers for `requestModelExecute("@M00B", ...)` | read from the firmware | 206 orders with parameter ids and values, see block R |
| 9 | Day-to-night time-lapse | LIKELY | same steps, driven by the histogram or the metered error |
| 16 | Eye sensor as shutter / trigger | LIKELY | events 0x15070062 near, 0x15070061 clear |
| 13 | Focus distance and depth of field readout | LIKELY | distance in millimetres, info 0x04 |
| 2 | Spot meter in stops / percent | LIKELY as a metering readout, HARD per pixel | Spot metering + exposure error |
| 7 | Own .cube looks in Film Sims 3D | LIKELY | tables located, checksums known, converter exists (MIT) |
| 4 | Focus to infinity | NO by this command (24 Dec, Focus Lab agent): the core stores 0x769e and never reads it; Focus Lab goes to infinity in checked steps instead | command 0x769e |
| 5 | Focus range limiter | LIKELY | commands 0x7716, 0x7678, 0x652a |
| 14 | Trap focus | LIKELY in AF, open in MF | event 0x850c |
| 11 | Mod function on a custom button | LIKELY | swallow the button event |
| 19 | More than 12 mods in one pack | READY, **13 ran in the virtual camera** | the pack's loader holds 16; only our build scripts say 12 |
| 6 | Silent shutter where Sony blocks it | LIKELY for picture modes; no drive mode is blocked | mod exists for 4.04, simulated tests only |
| 20 | Finished mods the pack lacks | mixed | see block 20 |
| 3 | Waveform, parade, vectorscope | HARD | live picture is stored compressed |
| 15 | Lightning / motion trigger | HARD / open | histogram is too slow (5 per second) |
| C | Colour matrix, colour depth, own gamma, lens data for manual lenses, white balance lock, focus ring direction | commands complete in UI library and camera core, effect open | Sony's own commands without a menu entry on this body, see block C |
| 10 | Mirrored / flipped view | open, low value | request 0x9d |
| 12 | **Pre-capture for photos** (block PC) | LIKELY | hold back Sony's own "photo finished" messages, drop the oldest, pass them on at the full press; burst from the half press by START without STOP; read in the firmware, not run |
| 12 | Pre-record for movies | HARD | the encoder says itself that it has no pre-record |
| 17 | Battery and temperature numbers | HARD (warning signs only) | no number reaches the UI |
| 18 | Fine shutter speeds against flicker | HARD; Sony's own flicker function: LIKELY | request 0xb7 |

## PC. Real pre-capture (like Olympus Pro Capture): LIKELY (24 Dec, 04:45; everything here is static reading unless a line says "ran")

**What it does:** half press = the camera shoots continuously and keeps only the last N photos in memory; full press = those photos from BEFORE the press are kept and shooting goes on; letting go = nothing is saved. A normal burst saves everything, so it is no replacement (earlier versions of this file said otherwise; that was wrong).

**Route in one sentence:** hold back Sony's own messages "photo number reserved / photo finished" between the camera object and the recorder, throw away the oldest ones with their memory, and pass the rest on at the full press. The recorder never hears of a dropped photo: no file, no gap in the numbers, no counter to repair.

### 1. Where a photo waits, how many fit, who decides: PROVEN by reading, numbers from the camera's own memory table

Way of a photo: core (exposes, develops) -> camera object `SeqStillCap` (libObj, UI side) -> message pin 4 -> `ObjStillRecorder` (UI side, own thread) -> card -> "write end" back to the camera object. **From core event 0x1006 "photo finished" on, the memory belongs to the UI side**; the core neither writes nor throws away after that.

| Core event (type 4) | Place in `SeqStillCap` | What Sony sends on pin 4 |
|---|---|---|
| 0x101f exposed | 0xa751c0 | command 0x1003, message 0x2008/**0x1001** "exposure capture id" (0x1000 = photo id, 0x101a group, 0x1009 kind). The recorder reserves the file number now and answers 0x2008/0x1007 |
| 0x1003 | 0xa75410 | command 0x1003, 0x2008/**0x1002** "develop capture id" |
| 0x1006 finished | 0xa75b2a | command **0x1002, 0x2008/0x1000 DELIVER**: 0x1000 = photo id, 0x100e = 0 JPEG / 1 RAW / 2 both / 3 several (int at +4), 0x100b JPEG handles, 0x100d RAW handles, 0x100c several, 0x1014 last frame |
| end of the burst | 0xa75e3c | command 0x1003, 0x2008/**0x1004** "grouping end": the recorder gives back numbers that were reserved but not used (0x9d4f6c) |

"Write it now" is decided once per photo in the recorder (0x9d1ab0: line not empty, or test 0x9d98c0 says no -> put in line; else write). Sony empties the line after each written photo.

How many fit (A7 III's own `DmmConfig.bin`, 76,524 bytes, SHA-256 3de50aea..., read with my own parser; it ends exactly at the file's closing text and all three RAW sizes add up to the same 1008 MB):

| Buffer | Size x number |
|---|---|
| RAW uncompressed (kind 0x5056e) | 48 MB x **21** |
| RAW compressed, also the source of every full-frame JPEG (0x50505) | 24 MB x **42** |
| RAW APS-C crop (0x50504) | 12 MB x **84** |
| finished JPEG | OPEN: its kind is not identified. Pieces that would fit (4 to 24 MB) share one 48 MB area, e.g. 6 MB x 8, 12 MB x 4 |

So **RAW compressed: 20 to 30 photos can wait. JPEG: maybe only 4 to 12 finished ones**, the rest of a burst then waits as RAW in the core. Fits Sony's own figures in the help guide (177 JPEG Standard, 163 Extra fine, 89 compressed RAW, 40 uncompressed in one burst). When it is full the core waits for memory ("RawMemMgr Wait ReplaceMem", 0x638eec92, partly read): the burst gets slower, no photo is lost. Live figures on a running camera, read only: `/proc/udm/dmm_units`, `/proc/udm/dmm_info`.

### 2. Hold back and drop the oldest: LIKELY (all pieces are Sony's own code, not run yet)

All four messages go through one import: `MWF::ObjPin::Send(pin, command, ObjMsg*)`, stub libObj 0x103688, **pointer slot libObj 0x126c0d8 (ref 0x0752c0d8)**. Changing that one pointer is the whole hook (a data word: read it, check it points to libMWF +0x28d00 | 1, write, read back; put back = OFF). The stub must touch only calls that return into `SeqStillCap` (lr between ref 0x06d34c2d and 0x06d366ff) with the four messages above, and pass everything else straight on. In all four places **r4 = the sequence object**, so a small assembler stub can hand it over.

While armed, for each message:
1. Copy it (`ObjMsg` copy constructor, stub 0x105008, ref 0x063c5008; it only counts a reference) into the mod's list with command and photo id, return 0.
2. For 0x1001 also do what the recorder's answer does: add 1 to [sequence+0x64] (Sony's 0xa74864). The sequence compares it with the number of announced photos at +0x78 and would never end otherwise.

Drop the oldest photo (when more than N were delivered, or on letting go):
1. Take its three messages out of the list.
2. Free its memory with Sony's own function `FreeWriteStillParam` **0x9d8f98 (ref 0x06c98f99**, first bytes 2de9f04383b002afadf5) with (object, DELIVER message): it walks all JPEG and RAW handles, each once, through `DmmAccess::DmmFree` (stub 0x1053a0). The object is used only for a log handle at +0x69c4: pass Sony's [recorder+0xe4], or walk the handles yourself with the stub.
3. Tell the camera object that the photo is complete: **0xa95b84 (ref 0x06d55b85)** with (list object from 0xb0b3fe(camera), photo id). It only posts a message {4, id} to `CapWaiMgr`, which keeps the list of unfinished photos. Forget it and mode changes wait for ever.
4. Destroy the message copies (stub 0x102838).

Sony does the same thing itself: cap mode 0xe throws the photo away at the same place (0xa75c64: frees four handles with 0xad8880, goes on normally), and a failed DELIVER is answered with 0xa95b84 (0xa75b90).

Full press: pass the list on in the old order (for each 0x1001 first take the 1 off [sequence+0x64] again, the recorder now answers itself), then stop holding. Do it inside the hook, on the camera thread, at the next message of the running burst; before a 0x1004 always empty or drop the list first. Letting go: drop all, pass 0x1004 on.

Second way, if the first one fails: hold inside the recorder (0x9d98c0 answers 0, so photos pile up in Sony's line: list at recorder+0x1e0; copy first 0x9ca230, remove 0x9ca2e0). Then each photo already has a reserved number and an "active" mark, and a drop must be reported with Sony's "pseudo card" ending (message 0x3500/0x10000004 with result 0, photo id, card info and 0x10000012 = 0x100, as at 0x9d1538).

What would prove it: virtual camera with a card, continuous drive, list on: (a) photo events go on while nothing reaches 0x9d1ab0, (b) after drops `dmm_units` shows the memory free again and the burst does not stop, (c) after passing on, the files are on the card with numbers without gaps, (d) after letting go the camera switches modes normally.

### 3. Continuous shooting from the half press, silent: LIKELY (read in the core, not run)

**The core treats the command START like the finger.** Its release module (`Camera::ReleaseLock`, av-cam 0x638dee64 to 0x638e2500 and 0x63d24600 to 0x63d25700) turns the hand's own full press into the internal order 0x4044 (0x638e009a, 0x63d253da), the same number the UI sends for START (0x750a, libObj 0xa74a10), and letting go into 0x4045 = STOP (0x750c). Only a trigger number differs:

| Trigger | START refused when (0x63d25176) | STOP thrown away when (0x63d24ffc) |
|---|---|---|
| 1 = the hand | not refused | |
| 2 = USER, 0x31d / 0x31f (Shot Lab's) | the finger is all the way down | **the finger is all the way down: the burst goes on** |
| 3 = remote, 0x31e / 0x320 | 1, 2, 8, 9 or 0xc is running | |
| 8 = PC, 0xc = IR | no such test | never |
| 9 = touch | 1, 2, 3, 8 or 0xc is running | |

(Trigger numbers read in the STOP converter 0xacd370; START's converter 0xacd434 not looked at, surely the same.) Refused = core events 0x202e and 0x2067, probably the UI's 0x310085e4 "capture fail". Shot Lab gets one photo in continuous drive because it sends STOP at once; without STOP the burst should run on at the speed of the drive mode.

The core keeps the finger's position (key type 1, field +4) even while the shutter wire is switched off (field +0). So the order is:
1. Half press (event 0x15010022), drive on continuous, mod armed: start holding, wire off as in Shot Lab, LOCK (0x7506), START (0x9836 = 0x31d), no STOP.
2. Full press (0x15010032): pass the held photos on, stop holding. The burst goes on by itself.
3. Finger up (0x15010031 or 0x15010021): STOP (0x9837 = 0x31f), UNLOCK, wire on. **A STOP sent while the finger is still down is thrown away, not kept for later:** send it only after the release and repeat it until the burst has ended.
4. Half press let go without a full press: STOP, UNLOCK, drop everything, wire on.

Do not switch the wire on while the finger is down and the burst runs: the core would then start the hand's trigger too (0x63d253cc) and both have to be stopped.

**Speed** (help guide): Hi+ is the fastest but shows no live subject; Hi, Mid and Lo do, so Hi or Mid suits pre-capture. Slower with uncompressed RAW. From memory about 10 / 8 / 6 / 3 photos per second, so 16 held photos are about 2 s at Hi.
**Silent**: the guide's list of what Silent Shooting blocks (flash, Auto HDR, Picture Effect, Picture Profile, Long Exposure NR, front curtain, BULB) does not name continuous drive. Only in P/A/S/M.

What would prove it: virtual camera, Continuous Hi, START, 5 s, STOP, and count the photo events 0x3100850b. Open: AF-C and exposure during such a burst; why START failed with the wire on in Shot Lab's first tests (by this reading the finger must have been down).

### 4. Ring of live view or movie frames; Sony's delete: only if 2 fails, not looked at further

Live view memory on this body is compressed. Leads: bionz_alex `research/zve10/research/firmware/raw_frame_source/`, evidence 0012, 0013; live-view JPEG buffers 0147, 0148.

### Ran in the virtual camera (real firmware, no card)

- Continuous Hi, full press held 5 s: photo events 0x3100850b at 3.17, 6.59, 8.71, 10.25 and 11.78 s. The emulator is far slower than the camera, so this says nothing about speed.
- Without a card the core throws the photo away itself: 0x2008/0x1001 and its answer appear, later 0x1004, never a DELIVER. So hold and drop can only be tested with a virtual card.
- The tester has that running since 24 Dec, 04:37 (`notes/test_report.md`, not repeated by me): the card is slot 2, so MENU > Rec. Media Settings > Prioritize Rec. Media > Slot 2; `card_in()` of `tools/soak.py`, dial on M, 1/250. JPEG and RAW+JPEG get written; Continuous Hi held 1 s gave 2 photos. The pictures are colour bars, so a file does not tell which photo it is: go by the photo id (0x1000).

Only the real camera can show: how many photos fit, the speed with silent shutter, whether focus and exposure follow during the hold, heat and battery drain.

Scripts and listings in `/private/tmp/claude-501/s/658422414494/scratchpad`: `trc.py` (tracer: breakpoints by library offset), `cap1.txt`, `cap2.txt` (0xa74c2c to 0xa76600), `psd.txt` (0x9b8b94), `dmmtab.py`, `dmmcap.py` (memory table), `blobj.py` (callers), `pinsites.py`. Message layout: {body, vtable}, body +4 category, +8 message id, +0xc number of parameters.

### Paused 24 Dec at 22 % battery. Go on here

1. Virtual camera with a card (only after "plugged in"): START without STOP in continuous drive (point 3).
2. The hook on the pointer slot 0x126c0d8: hold, drop, pass on; checks (a) to (d) of point 2, by photo id.
3. `dmm_units` during a burst: which kind a finished JPEG uses and how many fit (open part of point 1).
4. Then blocks SA, 11, 13/4, 8 route C, 9, 14, 6, 20, 3, 15.

## A. Shared building block: reading Sony's own live values (items 2, 8, 9, 13, 21, 22)

Sony's display code asks a "model" for values by number. The model caches what the camera core reported, so a read costs little and changes nothing. UI thread only: call it from the PRH1 `postRender` callback, like Cinema HUD does its recording check. Pattern copied from Sony's own `getFocusDistance` (viewUnified2 +0x3e0c1c) and histogram widget (+0x5146f0):

```c
typedef struct { uint32_t w[5]; } PL;                    /* ParamList, 20 bytes; one Param is 20 bytes too, value at +0x10 */
PL_ctor      = 0x144c9230;  /* void (PL*, 0)                         import stub */
PL_dtor      = 0x144c8b30;  /* void (PL*)                            import stub */
getModelInfo = 0x144c9ff0;  /* int  (const char *model, int id, PL *out, const PL *in or 0); 0 = nothing   import stub */
find_int     = 0x144cd815;  /* Param* (PL*, unsigned id), 0 if absent. Stock bytes 80b5012200afbde88040fdf7 */
find_bool    = 0x144cd755;  /* same, value = byte at +0x10.             Stock bytes 80b5052200afbde88040fef7 */
find_struct  = 0x144cd8c9;  /* same, value = pointer at +0x10.          Stock bytes 80b5062200afbde88040fdf7 */

int read_cam(int info, unsigned par, int *v) {
    PL o; PL_ctor(&o, 0); int ok = 0;
    if (getModelInfo("@M00B", info, &o, 0)) { int *p = find_int(&o, par); if (p) { *v = p[4]; ok = 1; } }
    PL_dtor(&o); return ok;
}
```

Import stubs all start with `..c68fe2` (ARM): check bytes 1 to 3 or skip the check for them. Pass a string that stays in memory ("@M00B" in the mod's own data is fine).

Sending an order to the model (what Sony's menus do) needs heap objects, because the model frees the list: `L = new(0x14)` (stub 0x144c467c), `PL_ctor(L,0)`, for each value `p = new(0x14)`, `int_param(p, value)` (0x144cd7cd, stock f8b50e4600af0121054c0546; bool version 0x144cd70d, stock f8b50e4600af0521054c0546), `PL_add(L, id, p)` (stub 0x144c87b8), then `requestModelExecute("@M00B", action, L)` (stub 0x144c6a58). Do not free L afterwards.

Ready-made getters (no arguments, return the int, UI thread): block B.

## B. Table of ready-made getters and mode values (coordinator's request 1, written 23 Dec, about 23:55)

All in viewUnified2, no arguments unless shown, return the int, UI thread. Stock bytes = first 12. "Model" is the name to use with the read pattern of block A when you prefer to read several values with one call. `STILL` = the still model; get its name with `CmnModelAndTreeId::getInstance()` then `getCurrentStillRecModelId()`, or use Sony's getter, which does that for you.

**Ran in the virtual camera** (called on Sony's UI thread at a `getModelInfo` call; the screen showed P, 1/8000, ISO AUTO, single, no lens): isMovieMode 0, isMovieRecording 0, exposure mode 1, drive 0, shutter 1 / 8000, EV step 2 (= 1/3), compensation 0, AE lock 1 (= off), focus mode 1 (MF), capture status 0. The read pattern of block A works as written too: ISO set 0 (AUTO), Auto range 11 to 32 (= ISO 100 to 12800), ISO in use 11, shutter limits 1/8000 and 30 s, metered error 7 with step code 1 (= +2 1/3 EV), Silent Shooting 1 (= off), burst speed 2 (Hi). STILL model = "@M00F". The bool parameters 0x299, 0x27f, 0x27e were absent from the answer: treat them as optional.

### The five you asked for

| What | Getter: ref, stock bytes | Model, info id, parameter | Values (I ran Sony's own converter code in a CPU emulator) |
|---|---|---|---|
| **Exposure mode** | `getExposureModeActVal` 0x1471b961, 90b587b000af0021381dadf5 | @M00B 0x0f, 0x12c (0x12b = set) | **1 P, 2 A, 3 S, 4 M**, 5 Intelligent Auto, 6 Superior Auto, 9 and up scene modes. Bulb is no mode of its own: it is M with shutter numerator **0xffff** (@M00B 0x35, 0x1b8) |
| **ISO setting** | no getter | @M00B **0x48**: 0x1f1 set, **0x1f4 in force**; Auto range 0x1f5 min, 0x1f6 max | **0 = AUTO**, 1 = ISO 10, then one per 1/3 EV: 8 = 50, 11 = 100, 14 = 200, 17 = 400, 20 = 800, 23 = 1600, 26 = 3200, 29 = 6400, 32 = 12800, 35 = 25600, 38 = 51200, 41 = 102400. 75 = 128000, 76 = 160000, 77 = 204800. 43 to 56 are gain in dB (43 = Auto); 58 and up = multi-frame NR |
| **ISO in use now** (also in AUTO) | no getter | @M00B 0x59: 0x299 bool valid, **0x298** | same numbers; 42 = not known |
| **Drive mode** | `getDriveModeActVal` 0x1473c429, 90b587b000af381d00218cf5 | STILL 0x0c, 0x166 (in force), 0x15e (set); burst speed 0x168, see note | **0 single, 1 continuous, 2 bracket**, 3 remote, 4 speed priority continuous, 5 raw burst, 7 self-timer 10 s, 12 self-timer 5 s, 8 self-timer 2 s, 9 / 14 / 13 continuous self-timer 10 / 5 / 2 s |
| **Silent Shooting** | no getter | STILL **0x6c**: 0x292 set, **0x293 in force**; for interval shooting 0x2e7, 0x2e8 | **1 off, 2 on** |
| **Movie or photo mode** | `WrapperSettingUtil::isMovieMode(0, 0)` 0x1465ac15, 80b500af69f62cea1b380b288cbf0020 | reads Sony's mode setting, no write | 1 = mode dial on Movie or S&Q. The author's Fn Tiles mod calls it with (0, 0) |
| **Recording now** | `isMovieRecording(0, 0)` 0x14659db3 | | 1 = recording (author's mods use it) |

Extra values in STILL 0x0c (settled, first number = set, second = in force): 0x15f / 0x167 burst maximum; 0x160 / **0x168 burst speed: 0 Lo, 1 Mid, 2 Hi, 3 Hi+**; 0x2ac / **0x2ad self-timer: 0 none, 1 = 10 s, 2 = 5 s, 3 or 4 = 2 s**; 0x2c0 / 0x2c1 speed for Bulb burst. The bracket's own step and count are not in this info.

**How Sony tells Bulb**: its shutter table lookup (+0x416a08) returns position 0 when the numerator is 0xffff, otherwise it compares denominator x 100 / numerator with 76 table values. Position 0 = Bulb, 1 = 30 s ... 75 = 1/8000. Limits: 0x1bc / 0x1bd = longest, 0x1ba / 0x1bb = shortest (confirmed by the menu code that greys out speeds).

### Other getters, all read-only

| Function | ref | Stock bytes | Model, info, parameter |
|---|---|---|---|
| getShutterSpeed / getShutterSpeedDenom | 0x1465203d / 0x1465208d | 90b587b000af0021381d77f6 (both) | @M00B 0x35, 0x1b8 / 0x1b9 |
| getEvStep: **1 = 1/4, 2 = 1/3, 3 = 1/2 EV**, 4 = auto (Sony's converter, run in the CPU emulator) | 0x146509bd | 90b587b000af0021381d78f6 | @M00B 0x51, 0x287 |
| getExposureBias / getExposureBiasStep | 0x14638f9d / 0x14639075 | 90b587b000af0021381d90f6 (both) | @M00B 0x33, 0x1ae / 0x1b1 |
| getAel (0 = locked, 1 = off, 2 = spot lock) | 0x146184ad | 90b587b000af0021381db0f6 | @M00B 0x42, 0x1e2 |
| getFocusMode (1 = MF) | 0x1474c9a5 | 90b587b000af0021381d7cf5 | @M00B 0x0e, 0x126 |
| getAutoFocusSetVal / ActVal | 0x1474cab1 / 0x1474cb01 | 90b587b000af0021381d7cf5 (both) | @M00B 0x0e, 0x128 / 0x129 |
| getFocusDistance (mm) | 0x1474cc1d | 90b587b000af0021381d7cf5 | @M00B 0x04, 0x10a |
| getAfAreaMode | 0x1463b711 | 90b587b000af0021381d8df6 | @M00B 0xda, 0x622 |
| getMagnificationRate (zoom) | 0x1465e1ed | 90b587b000af0021381d6bf6 | @M00B 0x07, 0x112 |
| getLensRingTypeVal | 0x1462683d | 90b587b000af0021381da2f6 | @M00B 0xb5, 0x4b5 |
| getObjectTrackingStatus / getFaceTrackingStatus | 0x147043b9 / 0x14704409 | 90b587b000af0021381dc4f5 (both) | @M00B 0x0c, 0x1ce / 0x1cd |
| getHighSensLiveView (Bright Monitoring) | 0x1474910d | 90b587b000af0021381d80f5 | @M00B 0x67, 0x4ce |
| getSteadyShotHigh | 0x1464ae6d | 90b587b000af0021381d7ef6 | @M00B 0xc9, 0x50c |
| getSelfTimerStatus | 0x14602e73 | 90b587b000af381d0021c6f6 | STILL 0x15, 0x14c |
| captureStatus (0 = idle) | 0x1474951d | 90b587b000af381d00217ff5 | STILL 0x5b, 0x260 |
| getIntervalShots / getIntervalRecRunningStatus | 0x14613911 / 0x14613e8d | first bytes 90b587b0 | STILL 0x7c, 0x306 / 0x80, 0x31c |
| getExtStrobeStatus (flash) | 0x14777615 | 90b587b0... | STILL 0x49, 0x22a |
| getPowerType | 0x14771f7d | 90b587b000af0021381d57f5 | @M007 0x00, 0x100 |
| isCameraNotBatteryPowered | 0x14771fcd | 90b587b000af0021381d57f5 | @M007 0x05, 0x110 |
| getUsbPowerSupplyType | 0x14777865 | 90b587b000af0021381d51f5 | @M084 0x01, 0x101 |
| getLineOutType (HDMI) | 0x1475f29d | 90b587b000af0021381d69f5 | @M006 0x06, 0x12006007 |

### Setters that go through the model and write no settings store

setFocusMode(int) 0x1474c905 (stock 2de9f041054600af142077f5, action 0x0e, 0x124), setAel(int) 0x1461845d (2de9f041054600af1420acf6, action 0x39, 0x1e0; **careful: 0 = lock ON, 1 = OFF, 2 = spot lock on**, see block AE), setHighSensLiveView(int) 0x147490b9 (2de9f041054600af14207bf5, action 0x60, 0x4cc), setHistogram(int, bool) 0x14653269, cancelIntervalShooting() 0x14613f79, setYuvMute(bool) 0x14778ec1.

**Do not call** (they write the settings store): setExposureBias, convertBiasValue, setTouchDispVal, RoundValueforChangingEvStep, CamAfMode::setLocalNum, ResetTcPreset, ResetUbPreset.

## 0. Taking a photo from a mod, the simple way: PROVEN IN THE VIRTUAL CAMERA (matters for Shot Lab, brackets, time-lapse, triggers)

**Result of my runs (camera "feas", P mode, no card, Shot Lab loaded but OFF, so no hook of ours was active).** Pushing one event, id **0x15020012**, type 4, with `EventManager::push` gives the complete photo cycle, the same events as a real press: 0x31008501 lock, 0x31008503 capture start, 0x3100850b capture data, 0x31008612 data entry, 0x31008502 unlock, 0x31008500 live view back. No 0x310085e4 (capture fail). The shutter wire stayed on and no command was sent by us.
- **Series**: 11 of 12 posted photos worked. The one failure was posted 0.02 s after 0x31008500: answer 0x310085e4, no photo, and the next post worked again. With 0.3, 0.5, 0.6, 1.0 and 1.5 s after 0x31008500 every photo worked. So: wait for 0x31008500, then about 0.3 s more (make it a setting, the real camera may differ), post again; on 0x310085e4 wait and repeat once.
- `captureStatus()` was 0 again after the series.
- Not shown by this: a real shutter, a card, autofocus, the time per photo on the real camera, Bulb.


Earlier finding: a software press of the shutter button takes no photo, because the finger's press goes straight to the camera core over the "shutter wire" and the UI does nothing. Sony's UI has a second path for its **remotes**, where the UI itself starts the photo while the wire stays on. It is one exported function, no arguments:

| Function (viewUnified2, UI thread, still live view) | ref | Stock bytes | Sends |
|---|---|---|---|
| `CmnViewModelWrpStlRecCapture::sircsCapture()` = shutter button of the **infrared remote** | 0x1474927b | 2de9f041142000af7bf5fce9 | model action 7 with 0x109 = 0 (wire not used) and 0x265 = 0 |
| `...::StartStillCaptureFromBTRemote()` = Bluetooth remote | 0x147495d3 | 2de9f041142000af7bf550e8 | same with 0x265 = 4 |
| `...::StartStillCaptureFromUMRem()` = cable remote | 0x1474956d | 2de9f041142000af7bf582e8 | same with 0x265 = 4 |
| `...::stopCapture(int type)` | 0x147493b5 | 2de9f041054600af14207bf5 | model action 8 |
| `...::captureStatus()` | 0x1474951d | 90b587b000af381d00217ff5 | reads the state (0 = idle) |

What Sony's still view does for the infrared shutter button (+0x1d6e88): if idle, `sircsCapture()`, then at once `stopCapture(0)`. The camera model (libObj ref 0x069e3e6d) then does everything itself: half-press lock 0x7506 with trigger "user" or "remote", start 0x750a with 0x9836 = 0x31e START_TRIGGER_REMOTE (0x31d = user, 0x3fa = PC, 0x5b7 = IR), later unlock and stop. So a mod does not need to switch the wire off (0x7512) and does not need to send the five commands itself.

**Even simpler: post the remote's key event.** The still view turns event **0x15020012** (infrared remote, SHUTTER pressed) into exactly that handler, in every live-view state, and 0x15020022 (the remote's 2SEC button) into the 2-second timer plus photo. Bluetooth remote, shutter pressed: 0x150703b2. So a mod can post 0x15020012 with the same `EventManager::push` that Shot Lab already uses for its repaint notice, and Sony's own handler does the checks, hides open overlays and takes the photo. Posting works from the thread the mod already posts from; no direct call into Sony's display code is needed. (I ran Sony's event tables for the still view in a CPU emulator to get these numbers: event -> trigger 42 -> handler +0x1d6e88.)

Second choice if posting is not wanted: call `sircsCapture(); stopCapture(0);` on the UI thread (not run). "Infrared Remote Ctrl." in Sony's menu may have to be On (I found no such check in the handler, but did not read every helper). Autofocus runs as with a half press, so MF (or AF with focus on the back button) for repeatable series.

## 21. Sony's live histogram as numbers: LIKELY

**What it is.** Model "@M05B" (libObj class `ModelHistogram`, getter ref 0x0687d499, stock 2de9f04184b0044604af0e46). 128 bins, each uint16, **luminance only** in live view. Four blocks of 128 bins exist, but the live path fills only the first; RGB is filled for playback.

**Read** (same calls as Sony's widget, viewUnified2 +0x5146f0):
1. `in` list with parameter 0x101 = int 0 (still/live side); `getModelInfo("@M05B", 1, out, in)`; bool 0x102 = histogram is switched on.
2. `getModelInfo("@M05B", 2, out, 0)`; int 0x103 must be 0 (0x104, 0x105 further states); struct 0x106 = pointer to `uint16_t bins[128]`. 0x107 to 0x109 = the other blocks (playback). Returns 0 while no data is ready. Copy the 256 bytes at once; the pointer is the model's own buffer.

**Switch on**: `CmnViewModelWrpHistogram::setHistogram(int type, bool on)` ref 0x14653269, stock 2de9f041054600af14200e46; type 0 = live, 1 = playback. No store write (it only sends model action 2 with 0x101, 0x102; the model sends message category 0x3200, id 0x201c, with 0x1050 = on and 0x1051 = 200 to object 5).

**Who switches it in stock**: the still view `ViewStlrec` and the movie view `ViewMovieRecPatch` (viewUnified2 +0x5ed5ac) switch it on when DISP = Histogram on the LCD (also "For viewfinder" and the viewfinder's own Histogram layout) and off for every other DISP screen. So with another DISP screen a mod has to switch it on itself, and again after each DISP change or view change: check the flag from step 1 once or twice a second and call setHistogram(0,1) when it is 0. Whether the data flows then with another DISP layout is the first thing to test.

**Rate**: the sender waits one period per picture, 200 by default, read as milliseconds from the surrounding code: about 5 per second.

**Movie**: ViewMovieRecPatch uses the same switch, and Sony's layouts for the recording state include a histogram, so standby and recording should both work (reading, not proven).

**Meaning of the numbers**: taken from the picture sent to the display, so it includes Picture Profile, Creative Style, Film Sims look and exposure simulation ("Live View Display: Setting Effect ON"). In S-Log3 clipping should sit well below the last bin (general knowledge about the curve, not read in the firmware: find the clip bin with an overexposed wall). Sony's bars treat about 6 % of the total in two bins as full height, so divide by the sum of the bins and don't rely on absolute counts. In movie mode Sony's own widget shifts the bins right by 8 of 128 (offset 16 of 256): a hint that movie luminance is in video range (black = 16), stills in full range.

**Uses**: share of clipped and crushed pixels, median and percentiles, an "expose to the right" number, brightness for a time-lapse ramp. Too slow for lightning.

**Risk**: low (read plus one of Sony's own switches). **Size**: small, one or two days with display; 4 or 5 rectangles for a clip bar, up to about 40 for a bar graph (one fillRect costs about 0.14 ms on the author's camera).

**Camera only**: data with DISP other than Histogram; bins during recording at 100/120p and 4K; load on the picture.

**Verified by me in the firmware**: model class, layout, read calls, switch call and its message, the two views that switch it, the live path sending "RGB off", the 200 period constant. Not verified: unit of the period, movie recording, values themselves. **Virtual camera**: `setHistogram(0, 1)` was accepted and the read call answered (0x103 = 2, 0x104 = 3, 0x105 = 2), but the bins stayed 0 for 6 s: there is no picture hardware in the emulator. The data flow is unproven until the real camera runs it.

## 22. Metered exposure and current settings as numbers: LIKELY

All with the read pattern from block A on model "@M00B". The model gets each value by an event from the camera core, which sends it only when it changed.

| Info id | What | Parameters (int) |
|---|---|---|
| 0x2f | **metered exposure error** (the "M.M." number; in P/A/S the difference the camera sees) | 0x19d = 0 when valid, **0x19e error**, 0x19f error with shift, 0x1a0 step size: 0 = 1/4, 1 = 1/3, 2 = 1/2 EV |
| 0x6e | same for the on-screen marker | 0x2f8 state, 0x2f9 error, 0x2fa step |
| 0x33 | exposure compensation set | 0x1ae value, 0x1b1 step size |
| 0x35 | shutter speed | 0x27f valid, 0x1b8 / 0x1b9 = numerator / denominator, longest 0x1bc / 0x1bd, shortest 0x1ba / 0x1bb, 0x1be = shutter angle field |
| 0x34 | aperture | 0x27e valid, 0x1b5 F-number, 0x1b7 / 0x1b6 limits |
| 0x59 | actual ISO | 0x299 valid, 0x298 value (ISO table in block B: 11 = ISO 100, +1 per 1/3 EV) |
| 0x53 | outside exposure range | 0x28a any, 0x328 shutter, 0x329 aperture, 0x401 gain |
| 0x52 | outside metering range | 0x288, 0x289 |
| 0xd1 | position of the spot meter | 0x53b to 0x53f |

**Unit of the error**: steps of the camera's Exposure Step setting (1/3 EV by default, 1/2 EV if set so). Sony's marker scale is +/-15 thirds or +/-10 halves, so +/-5 EV. The camera core can report 1/4 steps too: always read the step size with the value.

**When it exists**: Sony's guide says the M.M. indicator does not show with ISO AUTO in M mode, and flashes outside the metering range.

**Frame rate**: not in this model, but already read by the author's code: `dev/src/cinema_common/cinema_settings.h` (read-only `Backup_read`): 0x01070c9a = 0 for 60p, 2 for 30p, 3 for 24p, 4 for 120p; 0x01070c9c = 1 HD, 6 4K. The author confirmed it on his camera (NTSC) on 16 Dec.

**Already used by others?** Nobody in the author's sources reads the metered value, the histogram or the focus distance. The author's notes list shutter and ISO display functions from static reading only.

**Shutter-angle display**: angle = 360 x frame rate x numerator / denominator. Plain arithmetic from 0x35 and the frame rate.

**Risk**: very low (reading). **Size**: hours. **Camera only**: that each value really updates in movie standby and while recording, and F-number scaling.

**Verified by me**: info ids, parameter ids, the event behind each, the unit of the error (from the widget that draws the marker). Not verified: behaviour in each mode.

## 1. Red recording border: READY, already in the pack

Cinema HUD, "Red Frame: Off / Thin / Medium / Thick" (2, 4, 8 px, default Medium) and "Frame Blink"; source `dev/src/cinema_hud/cinema_hud.c`. The author reports it steady on his camera (17 Dec). Nothing to build. Open: viewfinder and HDMI.

## 8. Wide HDR brackets: LIKELY as our own bracket, Sony's own 9-frame wide bracket open

**Route A, our own bracket (recommended).** M mode, move the shutter by dial steps, take a photo, repeat, go back.
- Command SYNC_SHUT_DRIVE **0x6504**, category 0x3100, object 8, sync; parameter **0x9574 = int8, relative dial steps**; plus the common relay counter as with focus steps. Sony's own code clamps to -128..+127 steps per command (libObj ref 0x0675c5b9), so one command can jump many EV. Builder of the message: ref 0x0675c46d, stock b0b50c468cb04c49002204af. Reply 0x9502 = 0xf000 is OK.
- One step = the camera's Exposure Step (1/3 or 1/2 EV). 3 EV = 9 steps with 1/3.
- **Read back** the shutter with info 0x35 before every photo, compare with the target, and stop if it does not match. The sign (which direction is faster) has to be learned the same way: send +1, read, send -1.
- No command for an absolute shutter time exists in Sony's name list.
- Same family: aperture 0x6502 (ref 0x0675c8ed), manual exposure 0x6506 with 0x9575 (ref 0x0675db79), ISO 0x75d0 (ref 0x06763c8d).
- The photo itself: block 0 (`sircsCapture()`), or the recipe with the shutter wire off from the notes, as in Shot Lab.

**Route B, exposure compensation in P/A/S, for up to +/-5 EV.** `requestModelExecute("@M00B", 0x2e, {0x1ac value, 0x1a9 switch, 0x1af step})`, exactly what Sony's UI sends. Function that sends only this, **no store write**: viewUnified2 ref 0x14638fed, stock 2de9f047054600af14200e46, arguments (switch, step, value). Value in steps, -15..+15 with 1/3 EV. **Do not use** `setExposureBias` (ref 0x14638ee1): it writes the settings store.

**Route C, Sony's bracket with values its menu does not offer.** SET_BRACKET_MODE **0x7522** (builder libObj ref 0x069d4e51): 0x9545 = 0x6a continuous / 0x6b single exposure bracket; 0x9546 step and count; 0x9548 order 0x78 / 0x79; 0x9547 other step; 0x9ad3 self-timer 0x565 off.

| Frames | 0.3 EV | 0.5 | 0.7 | 1.0 | 2.0 | 3.0 |
|---|---|---|---|---|---|---|
| 3 | 0x6f | 0x71 | 0x73 | 0x75 | 0x25c | 0x25d |
| 5 | 0x70 | 0x72 | 0x74 | 0x463 | 0x464 | 0x465 |
| 9 | 0x559 | 0x55a | 0x55b | 0x55c | **0x55d** | **0x55e** |

The converter in libObj accepts all 18 values, and the camera core stores mode, step and count (settings block +0x90 to +0xa0) without a range check that I could find. I did not find the code that turns them into exposures, so whether 9 x 2 EV and 9 x 3 EV really work is **open**: best tested in the virtual camera first.

**Risk**: A and B low (Sony's own commands; restore the start value on every exit path). C medium (unlisted value). **Size**: A two to three days on top of Shot Lab's photo recipe, B less, C an afternoon to test.

**Camera only**: how long the camera needs after a big shutter jump, whether the step command is accepted during the photo cycle.

**Verified by me**: message ids, parameters, the clamp, the value table, the exposure compensation call. Not verified: any effect.

## AE. Holding the exposure over several photos (coordinator's request 3): use 0x7610. Lock proven in the virtual camera, compensation under the lock open

**Answer: SET_AELOCK_MODE 0x7610, not SET_AEL 0x75be.** Simplest form, UI thread, no store write: `CmnViewModelWrpCameraAel::setAel(int)` viewUnified2 ref 0x1461845d, stock 2de9f041054600af1420acf6. **0 = lock on, 1 = off, 2 = spot lock on** (the number order is Sony's, easy to get wrong; I ran the converter libObj +0x46a288: 0 -> 0x2d6, 1 -> 0x2d8, 2 -> 0x2d7). Read the state with `getAel()` ref 0x146184ad, same numbers. As a raw message: category 0x3100, id 0x7610, parameter 0x9795.

Why:
- Every AE lock in Sony's UI goes this way: 48 callers of `setAel` (still view, movie view, panorama), all ending in 0x7610. SET_AEL 0x75be has a converter in libObj (+0xabe11c) but no function that sends it: an unused leftover in this firmware.
- The core keeps the two in different fields (settings block 0x645ff774: 0x7610 at +0x265 through core command 0x40A8 = 0 off, 1 normal, 2 spot; 0x75be at +0x263 through 0x405E).
- It holds over several photos: Sony's guide says to keep the AEL button held "if you want to continue shooting with the fixed exposure", and with "AEL toggle" the same command stays on without a finger. The still view has no "clear after the photo": it clears the lock only in its key handlers and when one of a few states changes (exposure mode among them; +0x1b72cc, +0x1b7410, +0x1e7236, +0x1e7258, +0x1e728a). So switch it on again after the menu or a mode change, and always send 1 at the end.
- When it is refused: feature 0x2d6 of the inhibit list, 27 conditions (0x29d, 0x29e, 0x2af, 0x2bc to 0x2bf, 0x2c1, 0x2c4 to 0x2c6, 0x2cf, 0x2d1 to 0x2d3, 0x2d6 and others). Sony's guide names digital zoom. Exposure compensation 0x759e is not in the inhibit list.

**Ran in the virtual camera**: `setAel(0)` -> the AE lock star shows on the display, ISO AUTO becomes a fixed "ISO 100", `getAel()` = 0 and the core's byte (PA 0x045ff9d9) = 1. Three photos posted with 0x15020012 later the lock was still on, in the UI and in the core. `setAel(1)` cleared it. The send-only compensation call (block 8, route B) with (1, 2, 3) gave `getExposureBias()` = 3, also with the lock on; the lock stayed.

**Bracket by exposure compensation with the lock on: exposure effect not settled.** The virtual camera has no light, its metering sits at the end of the range, so I could not see whether compensation still shifts a locked exposure. Let the mod find out by itself, it costs nothing: lock, read shutter / aperture / ISO (block 22), set +3 steps, wait for the next change, read again. Changed by 1 EV: use lock + compensation. Unchanged: don't lock, let Sony meter each frame (tripod, still scene), or read the metered values once and shoot the bracket in M.

**Limits of compensation from Sony's guide** (matters for the P/A/S bracket): the range -5 to +5 EV holds only while the **exposure compensation dial on the camera stands at 0**, the dial wins over any value set in software; in M it works only with ISO AUTO (it then moves the ISO); not in Intelligent Auto or scene modes; movies only -2 to +2 EV; the live picture shows only -3 to +3 EV, the photo gets the full value. So read info 0x33 (0x1ae) back after the first step and tell the user "set the EV dial to 0" if it did not move.

## 9. Day-to-night time-lapse: LIKELY

One step (1/3 EV) at a time between photos: shutter 0x6504, then ISO 0x75d0, or exposure compensation (route B above). Brightness from the histogram (block 21) or from the metered error (block 22, valid with manual ISO). Smooth it over several frames and allow one step per photo; 1/3 EV steps are visible and get removed in post (LRTimelapse, or Resolve's deflicker). Sony's own interval shooting: 0x76c8 SET_INTERVAL_REC_MODE (0x9a8e = 0x533 on / 0x532 off), 0x76ec with 0x9b12 = 0x59b AE tracking / 0x59a AE lock. Getters `getIntervalRecRunningStatus` ref 0x14613e8d. **Risk** low. **Size**: about two days once 8A works. **Camera only**: steps while Sony's interval shooting runs.

## 16. Eye sensor as a shutter or trigger: LIKELY (event ids found)

Sony's own table of keys and events is in viewUnified2 at VA 0xa23db8 (305 rows of 12 bytes: key code, event base, limit). Key code **0x708b KEY_OTHER_EYE_CONTACT** posts three events, the same way the half press posts three:

| | something near the viewfinder (base + 2) | leaves again (base + 1) |
|---|---|---|
| **first** | **0x15070062** | **0x15070061** |
| second | 0x15070072 | 0x15070071 |
| third | 0x15070192 | 0x15070191 |

They come through the same input path as the buttons, so they should pass `EventManager::push` like any key: event id at +4, type at +8 (4 in every trace I saw). Use one of the three and ignore the others. The base + 2 / base + 1 rule is the one seen for all buttons; for this key it is inferred.

How it works in the core (av-cam 0x6361d654, read by me): pin P0.2 (settings 0x00F90427 = 0, 0x00F90428 = 2) signals, then the sensor's 16-bit value is read over I2C (register 0x44) and compared with a threshold in RAM: 4000 at PA 0x041a5924. Polling period 30 ms (30000 at PA 0x041a5930). Pin state now: PA 0x046cc0b0 (0 = near, 1 = clear); it can be polled if the event does not come.

- **FINDER/MONITOR must be "Monitor (Manual)"**, otherwise the rear screen goes dark when the hand comes near. Whether Sony still polls the sensor in that setting is open.
- **The virtual camera can't test it**: key `e` moves the emulated pin, but the A7 III also asks the I2C sensor, which is not modelled; pin state and event queue did not change in my run (23:33, camera "feas").
- Debounce in the mod: act on "near" that lasts 0.2 s, then wait for "clear".

## Sony's own events a mod can post (new; same table)

Posting an event with `EventManager::push` (press = base + 2, release = base + 1) makes Sony's UI act as if that key or remote had been used. The ones worth knowing:

| Event base | Key name in the firmware | Use |
|---|---|---|
| 0x15020010 | KEY_SIRCS_DSC_SHUTTER_ON | photo by infrared remote, see block 0 |
| 0x15020020 | KEY_SIRCS_DSC_SHUTTER_ON_2SEC | photo after 2 seconds |
| 0x15020030 | KEY_SIRCS_DSC_MOVIE_REC | start / stop recording |
| 0x150201f0 / 0x15020200 | HALF_SHUTTER_UM / SHUTTER_ON_UM | cable remote half press / full press |
| 0x150703a0 / 0x150703b0 | BLUETOOTH_LOWENERGY_HALF_SHUTTER / SHUTTER | Bluetooth remote |
| 0x150800c0 / 0x150800d0 | KEY_REMOTE_S1 / S2 | PC Remote half / full press |
| 0x150800e0 / 0x150800f0 | KEY_REMOTE_SS_MINUS / SS_PLUS | PC Remote shutter speed step |
| 0x15080070 / 0x15080080 | KEY_REMOTE_FNUM_MINUS / PLUS | aperture step |
| 0x15080090 / 0x150800a0 | KEY_REMOTE_ISO_MINUS / PLUS | ISO step |
| 0x15080020 / 0x15080030 | KEY_REMOTE_EXP_COMP_MINUS / PLUS | exposure compensation step |
| 0x15080000 | KEY_REMOTE_AEL | exposure lock |
| 0x15080160 | KEY_REMOTE_AF_MF_HOLD | AF/MF hold |
| 0x15080190 | KEY_REMOTE_FOCUS_MAGNIFIER | focus magnifier |
| 0x150700c0 | KEY_DIGITALLEVEL_ANGLE | the level gauge's angle, posted by the camera (motion or level readout) |
| 0x15050010 / 0x15050020 | KEY_LENS_ATTACH / DETACH | posted by the camera |
| 0x150102e0 + 0x150103a0 | KEY_TACT_CUSTOM (C1) | both are posted for one C1 press |
| 0x150103b0 / 0x150103e0 / 0x15010100 | C2 / C3 / DELETE (C4) | |

The PC Remote events may expect an extra value in the event (number of steps), and may only be handled while a PC Remote session runs: read or try before use. Full list: 305 rows, print them with the table address above.

## 13. Focus distance, depth of field, hyperfocal: LIKELY

Info **0x04** on "@M00B": **0x10a = distance in millimetres** (-1 = infinity), 0x10b near flag, 0x1a1 infinity flag. Ready-made: `getFocusDistance()` ref 0x1474cc1d, stock 90b587b000af0021381d7cf5. F-number: info 0x34; focal length: info 0x8f (0x3ce / 0x3cf = numerator / denominator, 0x455 = 35 mm equivalent). Depth of field and hyperfocal distance are then arithmetic (circle of confusion 0.030 mm full frame, 0.020 APS-C).

Why millimetres: the lens reports a code with 64 steps per factor of two (0x180 = 1 m, 0x700 and above = infinity); the camera core converts it to metres and multiplies by 1000 (av-cam 0x63d171f8, 0x6386a622). One step is about 1.1 %, so far distances are coarse. Sony's own number on screen shows only in MF and DMF and rounds hard.

**Open**: which lenses report a distance; whether the value also updates in AF-S and AF-C; manual lenses without contacts give nothing. **Risk** very low. **Size** a day with display.

## 2. Spot meter: LIKELY as a metering readout, HARD per pixel

With Metering Mode = Spot (spot position can follow the focus point) the exposure error (info 0x2f) is the spot reading against middle grey, in 1/3 EV steps; position in info 0xd1. Show stops, and percent for a chosen curve (S-Log3 middle grey = 41 %). Works only with fixed exposure (M, ISO fixed). Per-pixel luminance is blocked, see block 3.

## 7. Own .cube looks in Film Sims 3D: LIKELY

**Correction:** the pack's repaired FilmSims3D.mod (159,840 bytes, sha 5f0452bb...) has another layout. Find the look block by its magic `ZPLOOK01`, never by the fixed offset 0x2efe given below. Whether the looks are also baked into movies is disputed in the sources (film_sims_3d.c says yes, the Prism plan filmsims-4stage-liro-integration-plan.md calls that route open).

**Where the tables sit.** `FilmSims3D.mod`, 158,844 bytes, sha256 f7e604d1... (from final_update_v2). Look block "ZPLOOK01" at file offset **0x2efe**: 24-byte header (magic, version 1, count 56, entry size 2604, 0), then 56 entries of 2604 bytes. Entry n (from 0) starts at 0x2efe + 24 + n x 2604.

| Offset in entry | Content |
|---|---|
| +0 / +32 / +96 | id (32 bytes), name (64), short name for the banner (12) |
| +112 | mask, 0x0f in all entries (matrix, 8 coefficients, gamma, 3D table) |
| +116 | flags, 2 in all entries (matrix multiply) |
| +120 / +138 | 3x3 matrix for photo / live view, 9 x int16, 1024 = 1.0 |
| +156 / +172 | 8 x int16 colour coefficients for photo / live view |
| +188, +189, +190 | strength luma 32, chroma 32 (= 100 %), mode 1 |
| +192 | 3D table, 405 x uint32 |
| +1812 / +2196 | gamma curves A / B, 96 x uint32, 0 to 65500 |
| +2580 / +2589 | curve spacing, 9 bytes each: 2 2 3 4 4 4 4 3 3 |
| +2600 | **CRC-32 (zlib) of the first 2600 bytes** |

**3D table.** 5 x 9 x 9 points in YCbCr, after matrix and gamma: Y 0, 64, 128, 192, 256; Cb and Cr -128 to 128 in steps of 32. Each word = (dY & 0x7f) << 16 | (dCb & 0x7f) << 8 | (dCr & 0x7f): signed corrections of -64 to +63, not absolute colours. Order in the file is the hardware order: word position = P[81 x y + 9 x cb + cr] with P = the uint16 table at av-cam VA 0x63e6f658 (405 entries).

**What a Mac script has to change**: the entry (or several), its CRC at +2600, then the .mod header checksum at file offset 0x30 (FNV-1a over the code area, 158,656 bytes from file offset 0x6c), then rebuild the pack (tar, its hash in libJit.so) with the pack builder.

**The catch.** The camera can't take a .cube as it is. A look is matrix + one curve + small colour corrections. A normal look cube (Rec.709 in and out) fits; an S-Log3 to Rec.709 cube does not fit the 3D table alone, its contrast has to go into the gamma curve. The research repo has a finished fitter (Python, MIT, `apps/lut-converter`, Tk window or `python -m lut_cli look.cube`), whose table order is byte-identical to the A7 III's: I compared all 405 entries. It reports average colour errors of 0.4 to 0.9 (CIE76) with peaks of 7 to 16 in saturated highlights, against its own model, no camera capture. Its gamma scale (0 to 4095, A6400) has to be converted to 0 to 65535.

**Risk**: low for the camera (same writes as the existing mod). **Size**: one to two days for the script and a checker. **Camera only**: how close the result is to the cube; the author's own notes doubt that looks are written into movies on this body, see open list.

**Verified by me**: offsets, sizes, all 56 CRCs, the header checksum, the table order. 

## 4. Focus to infinity: LIKELY

**Simplest order (block R): request 0x99 {0x456 = 0 off / 1 on}.** The core reads the setting every frame in the focus parameters (av-cam 0x637f8a42); the effect on a lens was not seen.

SET_FOCUS_INFINITY **0x769e**, category 0x3100, object 8, parameter 0x99b4 = 0x495 on / 0x494 off (int) plus relay counter; builder libObj ref 0x06769a31, stock 90b58bb004af044607f11000. Never blocked by the inhibit list (earlier notes). The camera core stores it at settings +0x57c and uses it at 0x637f8a42. Check of success: info 0x04, distance -1 or flag 0x1a1. **Open**: whether it moves the lens by itself or only at the next focus action, and how close "infinity" is for stars (lens infinity marks are rarely exact, so a fine-tune with focus steps 0x650a belongs in the mod). **Risk** low. **Size** hours, best as a Shot Lab entry.

## 5. Focus range limiter: LIKELY

**Orders (block R): 0xc8 {0x8f8} for the limiter, 0x8b {0x3fc = 0 off / 1 on} for the AF range limit, 0x8c {0x3ff near, 0x400 far} for its ends.** Values of 0x8f8 and the unit of near / far: not read.

Two mechanisms: SET_FOCUS_RANGE_LIMITER **0x7716** with 0x9f5e = 0xb4d / 0xb4e (builder ref 0x06774575; which one is "on" is open), state readable in info 0xe7, parameter 0x8fb; and SET_AF_RANGE_LIMIT_MODE **0x7678** with 0x9941 = 0x410 on / 0x40f off (ref 0x0675fe71) plus SYNC_AF_RANGE_LIMIT_DRIVE **0x652a** with 0x994a near / 0x994b far, int8 relative steps (ref 0x0675d2f1). The second looks like the A99 II / A9-style "AF Range Control", where the user moves a near and a far limit. **Open**: whether this body's core acts on either. **Risk** low. **Size** one to two days.

## 14. Trap focus: LIKELY with AF, open in MF

Event **0x850c** AF_LOCK_STATUS, parameter 0x951f: 0x4b clear, 0x4c in focus, 0x4d not in focus, 0x4e moving, 0x4f continuous. In-focus byte in the core: PA 0x0431232d (`uc_AfInFocus`). Phase detection state: info 0xd4, parameter 0x560. A version that works without MF: hold AF off (back button), subject walks in, camera reports 0x4c, the mod takes the photo. In MF the event may never come. **Risk** low.

## 11. Mod function on a custom button: LIKELY

Hook the event push and swallow the button in live view. Ids: C1 0x150102e0 and 0x150103a0, C2 0x150103b0, C3 0x150103e0, C4 / delete 0x15010100, AEL 0x15010140 (press = +2, release = +1). A finished example exists in the research repo (`mods/ilce_7m3/color/banner/a7_picker_common.h`), but it is GPL: don't copy it. The pack's own Recipe Lab and Film Sims already hook the push function, with their own code to look at in `dev/src`. Sony's table posts both C1 ids for one press (0x150102e2 and 0x150103a2), so handle one and swallow both.

## 19. More than 12 mods: READY (build scripts only)

The pack's `core.bin` (10,684 bytes, sha256 3795031f...) already has room for **16 mods on 3 pages** and 4 folders: 16 entries of 40 bytes from context +0x204, and the compare with 16 at five places. The "12" is only in our build scripts (`tools/cinema/build_final_pack.py`, `build_shotlab_pack.py`) and in an older layout. Limits that stay: one mod per folder ON, 16 in total, and memory: `2 x tar + all files <= 4096 KiB`. **Ran in the virtual camera** with 13 mods (another agent's run, picture `~/a7iii-lab/t/m13.png`). Open: 14 to 16.

## 6. Silent shutter where Sony blocks it: LIKELY for picture functions; no drive mode is blocked

`mods/silent_shutter_unlock/ilce_7m3/SilentShutterUnlock.mod` in the research repo (1,352 bytes): hook libObj ref 0x06dff520 (stock 2de9f04104464cf2460000af) and a two-byte change at ref 0x06dae45a (stock 03d0). It frees Picture Profile, Picture Effect, Auto HDR / DRO, multi-frame noise reduction and flash with Silent Shooting. It does **not** touch drive modes, and the menu stays grey (that table is in another library). Simulated tests only. Command: SET_SILENT_SHUTTER_MODE 0x768e with 0x9983 = 0x451 on / 0x450 off; state readable in block B.

**What Sony really blocks** (help guide): flash, Auto HDR, Picture Effect, Picture Profile, Long Exposure NR, electronic front curtain, Bulb, and every dial position except P/A/S/M. Continuous, bracket and self-timer are not on the list, so there is nothing to unlock for drive modes. 0x768e itself is not in the inhibit list: the camera always takes the command.

## 20. Finished A7 III mods the pack lacks (research repo, all simulated tests only unless noted)

| Mod | What | Remark |
|---|---|---|
| RearLcd60fps | rear screen at 60 fps | 948 bytes, returns setting 0x01071489 = 1 to the display code |
| SLog3Ext | extends the S-Log3 curve's top | don't combine with Arri Curves |
| BitrateBoost | higher bit rates | overlaps Pro 422 |
| MovieNR | movie noise reduction off | the pack's author removed such mods after camera tests |
| FilmSimulations | 13 other looks | overlaps Film Sims 3D |
| Cine422 | 4:2:2 variant | overlaps Pro 422 |

Added 24 Dec: **FilmPost.mod**, film grain and halation on JPEGs (research repo `mods/film_sims/film_post_mod/`, build for this body and 4.04, 43,320 bytes, sha 02c0e465...). Simulated tests only, note E0833.

## 3. Waveform, RGB parade, vectorscope: HARD

The live picture is stored compressed in 64-byte blocks (camera runs of LV Probe, 19 Dec, by the pack's author), and no existing mod reads pixels: False Color swaps Sony's LCD tables, Film Sims 3D and Arrivederci change the colour hardware. Missing piece: an uncompressed copy or a decoder. A luminance histogram and clip numbers work without pixels (block 21). On a Mac, PC Remote's live view (1024 x 680 JPEG) can feed any scope.

## 15. Lightning / motion trigger: open, histogram too slow

About 5 histogram values per second can't catch lightning. I looked for a faster brightness value in the metering code and found only one coarse map per photo (see Open).

## R. Request numbers of the camera model (new, 24 Dec)

Every menu item reaches the camera core through `requestModelExecute("@M00B", request, list)` (how to call it: block A). These are the numbers, the ids in the list and the values. All listed parameters are of the int type (`int_param`).

**How found:** I ran the model's own request switch (libObj 0x48cf38, 0x4ca3d8) and its value converters in a CPU emulator for all numbers 0 to 0xff, and read the parameter ids out of the called functions. The four numbers known before (0x0e, 0x2e, 0x39, 0x60) come out right, and two ran in the virtual camera: 0x39 with 0 = lock, 1 = off (block AE) and 0x2e, exposure compensation (block 8). **None of the others has been sent.** Not checked: whether a request also saves its value in the settings store (only checked for 0x2e and 0x39, block B), so read the function before use and restore the old value on exit. "Drive" requests are only taken in the model's state 2, settings also in state 5.

| Request | What | Parameters and values |
|---|---|---|
| 0x2c | shutter dial steps | 0x1a8 = -128 to 127 (same command 0x6504 as block 8, without building a message) |
| 0x2d | aperture | 0x1a7 relative steps; 0x46a absolute value (unit not read); 0x4b4 continuous |
| 0x2f | program shift | 0x1b3 steps, 0x1b4 timeout |
| 0x2e | exposure compensation | 0x1ac value, 0x1a9 switch, 0x1af step |
| 0x39 | exposure lock | 0x1e0 = 0 lock, 1 off, 2 spot lock |
| 0x89 | exposure lock with half press | 0x3f5 = 1 off, 2 on, 3 auto |
| 0x3f | ISO | 0x1ee = 0 auto, 11 = 100, 14 = 200, 17 = 400 (third stops, 1 = ISO 10); reads 0x1ef, 0x1f0, 0x377, 0x378, 0x426 too: copy what Sony sends |
| 0xa5 | Auto ISO minimum shutter | 0x4c0 = 0 to 5 mode, 0x4c3 / 0x4c6 numerator / denominator |
| 0xa7 | shutter type | 0x4cf = 0 auto, 1 mechanical, 2 electronic |
| 0xae | exposure mode for interval shooting | 0x4f7 = 0 / 1 |
| 0x66 | preview | 0x2f2 = 1 aperture, 2 shot result, 3 off |
| 0x60 | Live View Display / Bright Monitoring | 0x2dc, 0x4cc |
| 0x19, 0x51, 0x55, 0xbf | focus drive, continuous drive, hold, single step | 0x162 + 0x161; 0x29a; 0x29e; 0x62e (values not read) |
| 0x99 | focus to infinity | 0x456 = 0 off, 1 on |
| 0xb1 | focus ring direction | 0x504 = 1 normal, 2 reversed |
| 0x86 | APS-C mode | 0x3eb = 0 off, 1 on, 2 auto |
| 0xb7 | flicker reduction | 0x51c = 0 off, 1 on |
| 0x9d | flip | 0x46b = 0 / 1 upside down, 0x46e = 0 / 1 mirrored |
| 0x81 to 0x84 | focus pull | block FP |

The full list (206) is in the scratch files extact4.txt and extact5.txt in /private/tmp/claude-501/s/658422414494/scratchpad; they are temporary, copy them if needed.

## FP. Focus pull A to B with Sony's own engine: LIKELY, not run (new, 24 Dec)

The A7 III firmware holds Sony's complete camcorder function "Shot Transition": store two focus positions, then move from one to the other in a set time. No screen uses it. For Shot Lab's Focus pull this replaces timed focus steps.

| Request | Parameters |
|---|---|
| 0x81 mode | 0x3de = 0 off, 1 store, 2 check, 3 run |
| 0x82 store the current focus | 0x3df = 0 A, 1 B |
| 0x83 try a move | 0x3e0 = 0 to A, 1 to B; 0x3e2 time |
| 0x84 run | 0x3e1 = 0 to A, 1 to B, 2 pause, 3 resume; 0x3e2 time |

- **Order of use:** 0x81 with 1; focus on A, 0x82 with 0; focus on B, 0x82 with 1; 0x81 with 3; 0x84 with target and time; 0x81 with 0 at the end. My reading of the code, not tried.
- **Time:** the core computes ticks = time x 492 / 8192, which fits milliseconds at 60 ticks per second.
- **Commands behind it:** 0x7650 (0x988a = 0x361 to 0x364), 0x7652 (0x98b6), 0x7654 (0x98b7, 0x98b8), 0x7656 (0x98b9, 0x98b8). Answers: 0x98ba / 0x98bb = 0x3c5 position valid, 0x3c6 invalid; status 0x3c7 running, 0x3c8 paused, 0x3c9 clear. Model info id 0x91.
- **Core (av-cam):** state machine 0x638094a8 and 0x638096c2, called every frame from the focus function 0x637f898c. Read only: progress 0 to 0x8000 at PA 0x046f6a6c, elapsed 0x046f6a70, total 0x046f6a74.
- **Condition:** the core only runs it while the 16-bit camera state at PA 0x040e099c is 0x207 or 0x209, and resets the mode otherwise. In still live view I read 0x0202. Probably 0x207 / 0x209 are movie standby and recording: **open**, check first.
- **Test plan:** virtual camera, key 5 (Movie), read PA 0x040e099c, send the requests, watch the progress and the focus position (info 0x1b, 0x15f).
- **Open:** the two states, whether MF is needed, whether the emulated lens follows, smoothness with a real lens. **Risk:** low, Sony's own focus commands. **Size:** one to two days.

## C. Commands in the camera core without a menu entry (new, 24 Dec)

UI converter and core handler exist and the core stores the values where its modules read them. Effect on a picture: not seen for any. Category 0x3100, object 8, build the message like the shutter steps in block 8. Settings block: VA 0x645ff774, copied once per frame to 0x640e0998 (read only).

| Command | Values | Use, and how far read |
|---|---|---|
| 0x7658 white balance lock, no request number | 0x98bf = 0x3cd off, 0x3ce on; block +0x6f4 | same white balance over a bracket, panorama or time-lapse in AWB; read by five places in the core |
| 0x76ca lens data for EXIF, no request number | 0x9a93 = 0x536 off, 0x537 on; 0x9a94 name (text); 0x9a95 / 0x9a96 focal length; 0x9a97 / 0x9a98 aperture; 0x9a99 / 0x9a9a largest aperture (each numerator / denominator) | lens name and data for manual lenses; core 0x63b99290 and 0x637c7d84 use mode, aperture and focal length |
| 0x755e (photo), 0x7560 (movie) SteadyShot focal length, no request number | 0x9a7c = 0x52a from lens, 0x52b manual, 0x9a7e focal length; movie 0x9a85 = 0x52e / 0x52f, 0x9a87 | together with the lens data |
| 0x76f0 focus ring direction, request 0xb1 | 0x9b1b = 0x5a3 normal, 0x5a4 reversed | the A7 III help guide does not mention it; read by the focus module |
| 0x76a8 colour matrix, no request number | 0x99e8 to 0x99f0, switch 0x99f1 = 0x4d8 off, 0x4d9 on | taken into the colour parameters by 0x63afbe48; number format open |
| 0x76aa colour depth, no request number | 0x9a06 to 0x9a0b (R G B C M Y) | same |
| 0x7660 colour correction, request 0x7f | 0x98ed = 0x3d4 off, 0x3d5, 0x3d6 | same |
| 0x76ac own gamma table, no request number | 0x9a18 = 0x4da off, 0x4db on; 0x9a1a table address | no reader of the address found: do not send it, a wrong address could crash the camera core |

## 10, 12, 17, 18 in short

- **10 Mirrored view, open.** Request 0x9d. The core stores both flags (+0x8c8, +0x8c9) and one per-frame function (0x63937910) reads them. Effect unknown.
- **12 Pre-record, HARD.** For movies the encoder answers "cache rec is not implement" (av-cam 0x639f678a); the buffer commands 0x76de / 0x652c belong to other models' high-speed movie. Photos: see block PC, a different thing.
- **17 Battery and temperature numbers, HARD.** Models @M007 and @M084 and the warning icons exist; I found no percent, volt or degree value in the UI.
- **18 Fine shutter speeds, HARD.** No command takes a free shutter time. Sony's flicker function is request 0xb7, its state comes back as 0x9b53 (0x5c7 off, 0x5c8 detecting, 0x5c9 capturing).

## Open

- Every request in block R except 0x2e and 0x39 is unsent; block FP and block C are read, not run.
- Does exposure compensation shift a locked exposure (block AE)? Do Sony's 9 x 2 and 9 x 3 EV brackets expose (block 8)?
- 15: the core holds one coarse 48 x 30 brightness map per photo (VA 0x6463ad0c), all zero in the virtual camera; no map per live-view frame found. No trigger from it.
- 21: the histogram bins stayed 0 in the virtual camera (no light), so their content needs the real camera. 16: the eye sensor can't be tested there either.
- 4, 5, 13, 14: behaviour with a real lens.

- **Star autofocus (block SA), asked for on 24 Dec: not started.** Order after the pause: PC, SA, 11, 13 and 4, 8 route C, 9, 14, then 6, 20, 3, 15.

## What I would build first

1. **Photo by posted event (block 0)** as the base of every series: ran in the virtual camera, needs no hooks.
2. **HDR bracket**: M with shutter steps (request 0x2c), P/A/S with compensation; read the shutter back before each photo. Biggest gain for the owner's HDR and stacking.
3. **Exposure lock in every series** (request 0x39): ran in the virtual camera, few lines. White balance lock (block C) as an extra once tested.
4. **Focus pull (block FP)**: strongest video feature found; one virtual camera test decides it.
5. **Day-to-night time-lapse**: 1, 3 and small shutter steps driven by the metered error.
6. **Exposure numbers** (blocks 21, 22): metered error, clipped and crushed share, shutter angle.
7. **Focus aids** (13, 4, 5): distance, depth of field, hyperfocal, infinity for stars.
8. **Eye-sensor shutter** (16): small once 1 exists, but only testable on the camera.
9. **Own .cube looks** (7): Mac tool, no new camera code.
10. **Lens data for manual lenses, focus ring direction** (block C): small, useful, needs one test each.
11. **AF trap focus** (14), then ready-made mods from block 20.

Not now: waveform and parade (compressed picture), pre-record for movies, battery numbers, flip, lightning trigger, colour matrix and gamma (format open).

## GY. Gyroscope log for video (Gyroflow): LIKELY, rate unknown (24 Dec, 18:32, static reading only; user asked for it)

- **Goal:** while recording, write gyro values into a text file `.gcsv` with the clip's name; Gyroflow reads it (docs.gyroflow.xyz: GCSV Format, "DaVinci Resolve (OpenFX)" plugin). Older Gyroflow docs: about 100 values per second is the minimum, 500 better.
- Sony writes motion data into the clips of the a7C (same processor generation), a7 IV, a7S III and later, with the stabiliser's movement. The a7 III is not on Gyroflow's list: its clips hold none.
- **Source A, 6-axis motion sensor read by the camera core:** `api_get_gyro_act_sens_rsrc` 0x63a8a990 returns x, y, z (int16) from the last sensor read at 0x6439cf0c +0x91..0x96, turned by the 3x3 table at +0xbd..0xc5; accelerometer twin 0x63a8a890.
  Its task 0x63a8a528 gets messages 0 to 6 (init 0x63a8a048, data ready 0x63a8a1d0 ...). Debug bit 1 of +0xc7 prints "[ACTSENS_R_I] gyro x,y,z". A mod can read +0x91..0x96 through a read-only map of PA 0x0439c000. RATE NOT KNOWN YET (message 3).
- **Source B, the stabiliser's service log:** 0x6387fb1c prints a table per axis (0 and 1): KDGyro_AD, KTGyro_AD (raw gyro), Hall_AD (position of the sensor), PWMOUT and 16 more; also "GInv,index,execnt,...,gyro(3)" 0x6388039c. Raw gyro AND sensor position = what Gyroflow needs with the stabiliser ON. Ring and rate not read yet.
- Tracking AF logs "Gyro Data >> (yaw, pit, roll)" with gyro_sync_id per picture (0x63b166ec).
- **Next:** find the period of source A and the ring of source B; then a probe mod that only logs for 10 s on the real camera (the virtual one has no motion sensor).
- **10-bit:** settled by research record E0824 for this body and firmware: every video buffer is 8-bit 4:2:2 (w*h*2, sizer 0x63d42b14); Pro 422's 4:2:2 is real, its 10 bits are only the container. RAW video into memory was only calculated for the a6400 (E0739: 4K 24p, 5 to 7 s), never built.
