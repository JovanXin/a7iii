# afboxes: the camera's own focus frames, faces and eyes for the monitor app
(newest state on top; started 24 Dec 2026, 23:25; code: dev/port/afboxes/)

## State
**23:56, 24 Dec: finished, handed to the coordinator. Nothing of it has run on a real camera.**

Result
- The frames can be read without changing anything. `dev/port/afboxes/wifi_sync/` = copy of `dev/src/wifi_sync` whose `GET /api/cam/state` also gives `af`, `boxes`, `af_raw`. dev/src had not changed under it at 23:56: `diff -r` shows only this work.
- The USB block has no frames in it: 8 bytes from Sony's USB driver (JPEG start, JPEG size), the rest is never written by that driver (steps 19 to 21).
- Proposal for the page and LINK.md: `dev/port/afboxes/LINK_PROPOSAL.md`.

Where the values are (core VA; PA = VA - 0x60000000; all fixed places)
| What | Where | Coordinates | Written |
|---|---|---|---|
| green frames, finished list | 0x641ea0c4, 0x128 bytes: surface w,h +0x10/+0x12, count +0x14, 16-byte entries from +0x18 (type 5 = focus lamp, comes first) | the list's own surface | each time Sony draws them; stays stale when nothing is locked |
| focus result | 0x641dd218, 240 bytes (pointer 0x641dffac): AfLockState +1, AfFocusingState +3, MovieAfLockState +0xec | - | with every live picture |
| faces, eyes, tracked object | 0x645ff220, 0x10c bytes: picture number +0, 8 faces from +8 (24 bytes each), eyes +0xfe.., object +0xe8.. | recorded picture: 3:2 = 640x427, 16:9 = 640x360 | every sync (Camera::FC_Sync, 0x63bd87f0) |
| place of the picture on the surface | 0x641de990 x,y,w,h | 640x480 | seen (0,0,640,428) in P 3:2 |

How sure
- SEEN in the virtual camera, P mode: pointers, window table, running picture number, place of the picture. All frames empty there: the firmware sees no lens (`F--`, `MF` on its screen, although the simulator is started with a lens option).
- SIMULATED BY US (Sony's own list builder and face converter run in Unicorn on invented focus data): layout, coordinates, which lock states give frames. test_af_boxes.py 5,280 checks, 13 of 13 deliberate breakages caught.
- Join: test_core_host.py 273 checks, test_wifi_sync_unicorn.py 33,922 checks (finished ARM code; core memory mapped read-only, a write would stop the test; unknown core = old answer).
- WRITTEN, NOT RUN: the changed lines of test_in_camera.py (part `sony`); it wants 10,000 MB of free disk, there were 8,700.

Open
1. **Movie mode was never seen.** The first probe's "m_*" files are P mode (key too short). If 0x641de990 still says 640x428 while the recorded part is 16:9, green frames sit too near the middle from top to bottom (up to a sixth of their distance) and no longer meet their face.
   Ready to run when 10,400 MB are free: `zsh tools/heavy.sh afboxes zsh dev/port/afboxes/probe/run_probe.sh movie` -> the four u16 at offset 0xa54 of probe/out/mov_idle_acc.bin are 0x641de990 in movie mode. 640 x about 360 = the reader is right as it is.
2. Real camera only: real frames, faces, eyes; AfLockState 2 against 3 (guess by PTP 0xD213: 2 = AF-S not found, 3 = AF-C searching; both come out as "searching"); that Linux sees current values through /dev/mem; load of 6 questions a second beside Sony's live picture.
3. Not included: the grey frame of the chosen area while nothing is in focus.
4. The page stops asking after the first `relay`: without a change there nobody sees the boxes.

Licence: no line comes from the GPL repository; everything in dev/port/afboxes is our own. `probe/ko/usbg_stillimage.ko` is Sony's file: for reading only, never give it on.
Order in the log below: step numbers. Earlier versions carried clock times that nobody had read from a clock.

## Findings (running log)
- step 1: av-cam.bin holds a debug dump function (0x6374eeb0, console commands of the display driver "VDF") that names every field:
  - `FocusLockFrameInfo` = 15 x RegisteredWindowStruct, stride 0x103e: x[323] u16 +0, y[323] +0x286, width[323] +0x50c, height[323] +0x792, imageType[323] +0xa18,
    windowState[323] +0xc9e, patternType +0xf24, layoutType +0xf26, focusArea u8 +0xf28, enabledFrame u8 +0xf29, small windows (16) +0xf2c.., free window w/h/state/type +0xf92..0xf98.
  - `PIN_YC_FOCUS_INFO` (comes with every live picture, "YC pin"): AfCmd +0, AfLockState +1, AfWindowType +2, AfFocusingState +3, FocalPlanePhaseDetectionLockState +4,
    AfFocusArea +5, AfWindowState[42] +6, smallWindowArea u32 +0x30, smallAfWindowState[9] u16 +0x34, freeWindowNum +0x46, w +0x47, h +0x48, aspect +0x49, validWidth u16 +0x4a,
    validHeight u16 +0x4c, freeWindowCoordinates[16]{x,y u16} +0x50, kegaki x,y +0x90, fixedWindowNum +0x96, fixedWindowLocalNumber[16] u16 +0x98, MainAssist[16] +0xb8,
    AFState[16] +0xc8, AFSystem[16] +0xd8, cameraPosition +0xe8, registeredAfFrameState +0xe9, customMrExecutionState +0xea, customMrRecallCheckboxState +0xeb, MovieAfLockState +0xec.
    (An earlier version of this line had the four bytes from +0xe8 in the wrong order; GetCameraPosition reads +0xe8.)
  - accessors: SubsystemAccessorIf vtable +0xac8 = FocusLockFrameInfo*, +0xab8 = focus info*. Next: their globals.
- step 2: globals (av-cam VA; PA = VA - 0x60000000): SubsystemAccessor object 0x641ddf3c (ctor 0x6374bdbc via init_array 0x6374c78c, GOT+0x847c). Data = +4 = 0x641ddf40.
  - *(0x641dffac) = pointer to PIN_YC_FOCUS_INFO copy (240 bytes, set per picture by 0x63731b90: entry 0x12 of the live picture message; entry 0 = image size info 60 bytes, pointer at 0x641dffb0)
  - *(0x641dffb4) = pointer to FocusLockFrameInfo (set by message from the app processor, 0x6374566c; type byte 1 = set, 0 = clear)
- step 3: faces: message entry 4 of a "face frame pin" message (handler 0x6374128a, mode 1 -> 0x637410a4). Struct: 8 faces, stride 0x18 from +8: x,y,w,h u16 (+0..+6), +0x14 = valid(1), +0x13 = flag;
  count u8 at +0xf7; two extra faces at +0xdc/+0xf4 with enable bytes +0xf8/+0xfa. 0x63740b04 converts to 640x480 and builds the drawing list (0xd8 bytes: 12 rects of 8 bytes + colours).
- step 4: VDF keeps face rectangles for the screen (640x480) in fixed memory: accessor data 0x641ddf40 + 0x1070 + index*0x288 + display*0xd8 (display 0 = 0x641defb0, 1 = 0x641df088);
  rect i (0..11) at +4+8i = x,y,w,h u16, drawn when u32 at +0x70+8i = 1; colours/counts at 0x641df4c0 (0x44 bytes).
- The green "focus lock" frames are drawn by the core itself (VdfSrvcDrawOsd*), from FocusLockFrameInfo (positions, sent once by the app processor) + PIN_YC_FOCUS_INFO (states, every picture).
  Sony's list builder = VdfDrawOsdProcessorBuildMapGenParam::BuildMapGenParam -> next: read it, port it, compare with Unicorn.
- step 5: Free window (eye AF, tracking, flexible spot) = SetCreateInfoFreeWindow 0x6374342c: centre freeWindowCoordinates[n] scaled by validWidth/Height+aspect to 640x480 (0x63cb7a80), size from
  RegisteredWindow +0xf92 (locked: w,h,state,type) or +0xf9a (unlocked), at most 17 frames; list entry: type u32 +0x18+16i, x +0x1c, y +0x1e, w +0x20, h +0x22, flag +0x24; count u32 at +0x14.
- step 6: **KEY**: the finished list of green frames that Sony draws is copied by 0x63762898 (MAPGEN create OSD, called from 0x63cb7544/0x63cb772a with the stack list built by BuildMapGenParam 0x63744090)
  into the FIXED buffer 0x641ea0c4 (0x128 bytes; PA 0x041ea0c4): count u32 +0x14, entries 16 bytes from +0x18: type u32, x u16, y, w, h, flag u8 (screen 640x480).
  Stale when nothing is in focus -> needs the lock state from PIN_YC_FOCUS_INFO as well.
- step 7: lock state: focusInfo[1] (AfLockState 0..4) through table 0x63de9258, 0 -> movie: focusInfo[0xec] through 0x63de926c {0,2,1}; locked = still==1 or (still==0 and movie==1) (0x63748834).
  Current registered window pointer: *(0x641dda58). Face message also has two extra frames: +0xd0 (x,y,w,h, valid +0xdc, enable +0xf8) and +0xe8 (valid +0xf4, enable +0xfa); aspect codes +0xfb/+0xfc/+0xfd.
- step 8: **KEY 2**: PIN_YC_FACE is built every sync by SyncYCOut.cpp (0x639563c0) in the FIXED buffer 0x6435654c (PA 0x0435654c, 0xfe bytes): count u8 +0xf7 (<=8), aspect code +0xfb,
  faces from +8, stride 0x18: x,y,w,h u16 in PICTURE coordinates (width 640; height from table 0x63e673c4 by aspect code 1..3: 427 = 3:2, 360 = 16:9, else 480), then 16 bytes of attributes
  (+0xc..+0x17 of the entry; valid = +0x14); extra frame A +0xd0 (enable +0xf8), extra frame B "trackingdata" +0xe8 (enable +0xfa).
  Source = FC_YC_FACE_INFO written by Camera::FC_Sync (0x63bd87f8, has getAnimalEyeParam) -> next: which bytes say "eye".
- step 9: FC_YC_FACE_INFO "F" (writer 0x63bd87f0; same offsets as PIN_YC_FACE): faces[8] +8 stride 0x18; **eyes of the main face**: +0xfe left valid, +0x100/+0x102 its x,y centre; +0xff right valid,
  +0x104/+0x106 x,y; +0xe8 = object tracking frame x,y,w,h (+0xfa enable, +0xf4 valid, +0xfd aspect); +0xf6 u8 state; +0xf7 count. Animals: same fields through getAnimalEyeParam. Is +0xfe.. copied to 0x6435654c? checking.
- step 10: **KEY 3**: FC_Sync (0x63bd90b8, each sync) works in the FIXED copy F = 0x645ff220 (PA 0x045ff220, 0x10c bytes): faces, eye centres, tracking frame (offsets: the step before). *(0x645ff32c) = SyncModuleDataAll*.
  So four fixed read points: F 0x645ff220 (faces+eyes+tracking, picture space 640x427/360), PIN_YC_FACE 0x6435654c (faces after Sony's range check), green list 0x641ea0c4 (screen 640x480),
  focus info via pointer 0x641dffac, window table via pointer 0x641dffb4 / current entry 0x641dda58.
- next: look at all of them in the virtual camera (no lens, colour bars), then C code + tests.
- step 11: virtual camera (probe/vcam_probe.py, read only): pointers are alive exactly as read from the code: focus info 0x641dd218 (fixed), size info 0x641dd308, FocusLockFrameInfo 0x70b14540/0x70b24540
  (alternates, core VA; PA = VA-0x60000000). No AF there (lens dead): cmd/lock/free = 0, coordinates 0xffff, green list count 0, faces 0; the sync counter 0x646943f7 runs.
- USB: ModelUsbLiveView (libObj vt 0x1251760, code 0x7373de..0x737700) is only a state machine; it does not fill the 1012-byte block.
- step 12: window table seen alive (probe/decode_fl.py): contrast pattern 25 windows 5x5, each 100x70, x,y = CENTRES (118..522, 72..356; middle 320,214), i.e. screen 640x480 with the 3:2 picture at the top
  (640x427, no offset). Free/small windows 14x14. Lock dot = 14,445 20x20 (last list entry when locked: skip it).
  AfWindowState[42] = bitmap, bit k of byte b = window 8b+k in focus; at most 16 green frames + dot.
- core_emu.py: Sony's own conversion 0x63cb10e6 run in Unicorn: display type 0 centres the picture (3:2 +27, 16:9 +60 lines), type >= 3 leaves it; aspect 3 (480x480 in the table 0x63e673be/0x63e673c4) scales x by 4/3.
- step 13: **Picture rectangle on the screen** (Sony's own): accessor data +0xa50 = 0x641de990: x,y,w,h u16 = (0,0,640,428) in P 3:2 -> list coordinates to thousandths: (x-rx)*1000/rw, (y-ry)*1000/rh.
  Faces/eyes/tracking are in picture space already (x/640, y/427 or /360 by aspect code +0xfb/+0xfd).
- Plan for the mod: read-only /dev/mem maps (like raw_probe: PROT_READ, no O_SYNC), check vtable word 0x641ddf3c == 0x646b57b0 and code fingerprints, copy twice until equal, range checks,
  green list only while IsAfLocked (still 1/4, or still 0 and movie 2), freshness by the picture counter at F+0.
- step 14 (SIMULATED BY US, Sony's own BuildMapGenParam 0x63744090 run in Unicorn on made-up focus data): frames appear for AfLockState 1 and 4 and MovieAfLockState 2, list empty for the others. **Corrections:**
  the lock dot is the FIRST entry (type 5; not in movies), not the last; type 1 = window of the pattern, 6 = free window. x,y in the list = upper left corner (the table holds centres).
  The last step 0x63cb454a scales the list from 640x480 to the drawing surface: its size stands in the list at +0x10/+0x12 (type 5 keeps its w,h). So "screen 640x480" is only right when that says 640x480.
- **Correction:** the "movie mode" captures of the first probe (m_*.json) were taken in P: the screenshot movie.png shows P 3:2 24M. The mode did not change. Movie mode is not seen yet.
- step 15 (SIMULATED BY US, Sony's face converter 0x63740b04 run in Unicorn on made-up faces): F's faces are upper left corner + size in PICTURE space: aspect 1 = 640x427, 2 = 640x360 (centred in the 3:2 picture), 3 = 480x480.
  Attribute bytes of a face (F + 0x18*i + ...): +0x17 set = frame (187,187,187), else (85,85,85) = Sony's "white = the autofocus takes this face / grey = only detected"; +0x18 = 1 double frame, 2 another colour;
  +0x19, +0x1a = other colours (registered faces); +0x1b = 1 a bar under the face; +0x1c = 1 draw. No green here: the green face/eye frame can only come from the green list.
- Note: *(0x641dda58) (current window set) is 0 while nothing is locked.
- step 16: reader written: dev/port/afboxes/wifi_sync/af_boxes.c/.h (no writes possible, fixed places only, two equal copies, range checks). test_af_boxes.py: 5,274 checks against Sony's own functions in Unicorn pass
  (SIMULATED BY US). Next: join it to ws_core.c (`cam/state`), wifi_sync.c (two read-only maps), build, tests; then a look at movie mode in the virtual camera; then the USB block.
- USB lead: the block starts with u32 JPEG offset (1012), u32 JPEG size (prism jpeginfo.py + E0818: "SOI at 1,012"). (The constant 0x3f4 at 0x636db758 in av-cam is a FALSE lead: there it is an offset into the address table.) 1012 = 1024 - 12: with the 12-byte PTP container in front the JPEG starts at 1 KB.
- step 17, USB block, path found (ONLY READ): libInfraPtpControl.so 0x3738 catches GetObject(0xFFFFC002) before libInfraRemote sees it (libInfraRemote's GetObject only knows 0xFFFFC001, the stills; my earlier look at
  MrpwObjectManager::GetObject was the wrong place). Its thread 0x31d4 sends a request to the core (0x309c, message 0x2009), receives 60 bytes with address/size (0x314c) and hands them to the USB driver by ioctl 0xC018E605.
  (I concluded here that the 1012 bytes already stand in front of the JPEG in the core's memory. WRONG, see step 19: the USB driver sends them from a buffer of its own.)
- step 18: joined: wifi_sync/ (copy) answers `cam/state` with "af", "boxes", "af_raw"; maps 2 pieces of core memory read-only on the first request (14 pages + 1), checks 6 pieces of Sony's code first, unknown core = old answer {"relay":1}.
  test_wifi_sync_unicorn.py test_focus_frames: 178 checks on the finished ARM code pass (SIMULATED BY US). New test helper core_ram.py (invented memory). Whole suites on the copy: 273 and 33,922 checks pass.
- USB block: the core only returns memory number, size/128 and a flag; the ioctl goes to usbg_stillimage.ko. Pulling that file out of the updater with probe/pull_ko.py (in memory, nothing big on disk) -> probe/ko/.
- step 19: **USB block: it is built in Sony's USB kernel driver** /kmod/usbg_stillimage.ko (nflasha15, 28,016 bytes, sha256 e2d470802864a2fa...; pulled with probe/pull_ko.sh to probe/ko/): sicd_data_ioctl 0x21b4 has the
  "ee picture" path: "ee alloc dmm buf header", "ee ptp header send". Reading it now.
- step 20, **USB block answered (ONLY READ, in the 4.04 driver; the 1012 itself was seen by others on an a6400 emulator, E0818):** usbg_stillimage.ko, sicd_data_ioctl 0x21b4, "ee picture" (ioctl 0xC018E605 from libInfraPtpControl 0x31d4):
  - state 0 (0x24ac/0x2510): usb_sync_alloc_phys_buffer(0xEB, 0x2C3, ...) once per connection: address .bss+8, size .bss+0xc (1024 = 12 + 1012), kernel view .bss+0x14. Never cleared.
  - state 1 (0x270c): writes 20 bytes at its front: USB container (length = JPEG + 1024, type 2, code, number), u32 1024-12 = 1012, u32 JPEG size; sends the whole buffer (0x17d0); state 2 sends the JPEG; state 3 the 12-byte answer
    (0x2001, or 0x200F without a picture) from the same buffer.
  - So the block = {u32 JPEG offset, u32 JPEG size, 1004 bytes nobody writes}. **No focus frames, no other data.** The 1004 bytes are leftovers of that piece of memory, the same in every picture of a connection.
  - The app's Help > Save Focus Data can therefore not find frames there (only the real camera can show what the leftovers are).
- step 21, corrections to step 20 (ONLY READ):
  - The buffer is allocated once when PC Remote connects (PTPT_open_remote 0x3928, ioctl 0xC018E604) and freed when it closes (PTPT_close_remote 0x3c80, ioctl 0xC018E606).
  - 0x2C3 is an entry of Sony's memory map, not a size. The size comes back from usb_sync_alloc_phys_buffer (another module), so 1024 = 12 + 1012 is NOT proven by this driver, only by the a6400 evidence. The first word says where the JPEG begins: use that.
  - Writes to the buffer in the whole driver: three memcpy (20 bytes with a picture, 20 without, 12 for the answer). No clearing here; whether the allocator clears it was not looked at, so the rest can be zeros or leftovers.
  - Without a picture: 8 zero bytes, then the answer 0x200F.
- step 22, could a mod put the boxes into the unused bytes? JUDGEMENT, nothing tried: on paper yes. The driver never touches them, cleans the cache for the whole length before each sending (0x18f8, for a cached buffer), and only the computer reads them.
  Against it: it is a write into memory of Sony's kernel driver, its address is not given to programs (it would have to come from memory map entry 0x2C3), and a wrong address overwrites something else. Our rules allow no such write today.
  Look first: does Wi-Fi work beside the cable? Then the Mac app could take pictures by cable and `boxes` from the mod by Wi-Fi, with no write at all. Only the real camera can tell.
