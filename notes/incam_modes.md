# In-camera multi-shot modes of the A7 III (ILCE-7M3, 4.04): what the firmware still has

Evidence marks: **[EMU]** seen in the virtual camera running the real firmware, **[SIM]** Sony's own code run alone in Unicorn,
**[CODE]** read in the code only, **[GUESS]** a conclusion that is not verified. Nothing here has run on the real camera.
Addresses "libObj +x" are file offsets of lib/libObj.so (reference base for mods 0x062C0000); core = av-cam.bin, PA = VA - 0x60000000.

## STATE (24 Dec, 11:10): finished, waits for the real camera
- **Final build:** `dev/src/incam_stack/build/MultiShot.mod`, 9,364 bytes, 36 relocated words, BSS 256, sha256 b2317fcb431fccc7..., two hooks (0x06d8e064 capture mode,
  0x06d7c694 ISO level). Build: `. lab/env.sh; nice -n 10 $PY build_incam_stack.py`. 40 simulated tests.
- Against the reviewed 9,300 B build: ISO 50 / 64 / 80 = normal photo (one more line in judge(), one more text). The virtual camera ran 9,364 B with sha256 8570b190...; after
  that only the option's text "12" became "12 experimental" (17 bytes differ: the text and the 4-byte checksum at the end; the code is the same to the byte).
- **4 photos and 4 hand-held night: a finished JPEG on the card. 12 photos: never** (next section). Everything else in README "What was tested".

### 12 photos: exposures yes, picture no [EMU, 24 Dec 10:25 to 11:03]
- 9 tries with the mod (8 with the final code) and 3 with Sony's own setting (0x75d0 with 0x951e = 0x21f and 0x9989 = 0x455, mod OFF), all with the slowed-down emulator:
  every time cap 0x14 level 1, 12 exposures, live view back, two 0x31008599, no 0x37001018, no file. So it is not the mod's doing. The next normal photo gets CAPTURE_FAIL.
- **Where it waits** (step record, core_steps12.txt and core_steps4.txt in scratch): pictures 0 to 2 are developed (step 0x059), picture 3 has step 0x198 but its develop never
  gets its parameters (SetDevelopParam), picture 4 stops at 0x02a. In a good set of 4 the first merge (0+1) runs right after SetDevDetectDevelopParam of picture 3 and before its
  SetDevelopParam, so the merge has to free the buffer. A set of 4 that goes wrong stops at exactly the same place. So a set of 12 has the same fault as a failed set of 4,
  only every time.
- [GUESS] A completion signal gets lost in the emulator (it keeps one pending completion per engine) and with 12 the exposures run on at the same time. Against a limit of the body:
  the core's memory plan has exactly 12 pictures for mode 0x14 [CODE]. Only the real camera can tell.
- To go further: record the steps of a GOOD set of 4 (`STEPS=1 SLOW=nochain camrun.py corelog`), look for the step after 0x18c that is missing in the bad one.

### The merged picture on the card [EMU, 24 Dec 09:53 to 10:13]
- **It is written.** 4 exposures, 3 merge steps (ApolloSA_Main 0+1, +2, +3), JPEG 6000 x 4000, 819,200 bytes, complete, and Sony's own maker note says MultiFrameNR = 1.
  Sony's own multi-shot ISO (mod OFF, sent by the probe) gives the same file.
- **But not every time in the virtual camera:** in about half of the tries (nearly always when the emulator runs at full speed) the first merge step never starts and
  the picture stays unfinished; the next press then gets CAPTURE_FAIL. Sony's own ISO does the same there. The emulator has no model of the merging hardware, it only
  answers "done"; so I put this down to the emulator [GUESS]. `hmp log nochain` (slower emulation) helps, `one-insn-per-tb on` does not. Signs of a finished picture:
  event 0x37001018, six 0x31008599 instead of two.
- **What the core gets** (settings block, 2,524 bytes, compared byte by byte): the mod changes ONE byte, +0x88 capture mode 0 -> 0x14. Sony's own ISO changes five: capture
  mode, DRO off (+0x1e8), long exposure NR off (+0x880, only matters from 1 s on, where the mod takes a normal photo), and flash off (+0x418 1 -> 2, +0x420 5 -> 6,
  message SET_STROBE_MODE[2:0:6]; with a flash that fires the mod takes a normal photo).
- **Core's own messages:** print function 0x6396abc0, breakpoint 0x6396abfa (r1 text, r2 length); switches are bytes: [0x647582ac]+0x32 settings, +0xa7 capture manager, +0xb2 signals,
  [0x647563d4]+0x78 processing steps, [0x6475560c]+9 merge engine. Tool: camrun.py corelog (scratch). Only ever set in the virtual camera.

### Reasons for a normal photo, from Sony's own table (tools/inh.py) [CODE]
RAW, RAW+JPEG, all 13 Picture Effects, Picture Profile ON and silent shooting switch Sony's "_NR" ISO off; an "_NR" ISO switches off HDR, DRO (AUTO too), continuous and bracket
drive, long exposure NR and flash. Sony has "_NR" twins only for AUTO and the full stops from ISO 100 up. judge() follows all of this. With Picture Profile 1, Toy Camera and
DRO AUTO the set itself went through in the virtual camera (4 exposures, live view back, one press each), so these are Sony's rules, not seen failures.

### New since then
- **Third choice "4 hand-held night"** = capture mode 8 instead of 0x14 (GetExposureMax 0x638f029c: always 4 for it [CODE]). It writes its JPEG [EMU]: 4 exposures,
  5 composite events (0x31008553). The version before it is kept in my scratch folder (incam_stack_before_night.c, build_/test_before_night.py).
- [SIM] Sony's function gives capture mode 8 for BOTH scenes, 0x103 Hand-held Twilight and 0x104 Anti Motion Blur. So the second one is the same merging with a
  faster shutter: dial on S, 1/250, ISO AUTO. No setting of its own needed.
- [CODE] GetExposureMax: 0x1b is in the same group as 8 and 0x14 (up to 4 exposures).
- [CODE] The image processor's program still has the panorama parts (still_cnt_panoramaSweep.cpp, still_seq_panoramaStitch.cpp and others).
- **Panorama, Sony's own way in** [CODE]: 0x757a (SWING_PANORAMA_SETUP: 0x9610 direction 0x15d..0x160, 0x9611 size 0x161 / 0x162 / 0x163 / 0x433, 0x960e mode 0x158,
  0x960f 0x15b), 0x7502 (EE_NEUTRAL), 0x7500 (EE_START) with 0x9503 = 6. Then Sony's own function fills in cap_mode 7 and JPEG. Prepared: session4.sh.
- **Motion Shot** (several positions of a moving subject in one photo) [CODE]: 0x76c2 with 0x9a77 = 0x524 on / 0x523 off; the image processor has the program
  (Stage_Motionshot.cpp) and switches it off unless cap_mode is 5 (0x638f04c8), Sony's drive mode RAW_BURST (0x63), which the menus of this body do not have.
- **"Trinity shot"** [CODE, not tried]: a set of separate photos with a fixed pause (1, 2, 3, 4, 5, 10, 15 or 30 s), message parameters 0xc142 (mode) and 0xc145 (number),
  capture mode 0x17. The pauses are those of the A7R III's Pixel Shift Multi Shooting, and the menu tables also hold the name "PixelShiftShooting", so it is probably that.
  In this firmware the two functions the image processor calls with the number of the frame do nothing useful: 0x63cec1b4 returns 0 at once, 0x63b9857c only stores the
  number at 0x6469044f, where I found no reader. So a high-resolution shot by moving the sensor is most likely not in this body. Not followed further.
- [SIM] **Movie:** with view type 3 (MOVIE, message parameter 0x9503) Sony's function still fills in capture mode 0. So "only change 0" does not protect the
  movie mode: the hook also asks for 0x9503 == 4 (photo live view), and judge() looks at the movie bit of the screen status word.
- [SIM] **0x1b:** in P/A/S/M at ISO 4000 and higher Sony's function fills in 0x1b instead of 0 IF the word [0x9fc92c() + 0x380] == 1 (test 0xb0b5f8). Which
  value this body has: the constructor writes 0 (0xb08716) and I found no other place that writes this word [CODE]. Confirmed: ISO 6400 with the mod OFF gives
  capture mode 0 in the virtual camera [EMU].
- [SIM] **The user's ISO is never lost:** the thread's own ISO command can come in right behind a change by the user. The ISO hook notices that and the thread
  sends the user's number again (iso_mine / iso_other / iso_lost).
- [CODE] libMWF: a parameter's value is its first word (ParamStd_Template<int>::GetValue = ldr r0,[r0]); ObjMsg::GetParam gives 0 when it is missing.

### Camera run: what to read
1 exposure and 1 file with the mod OFF; 4 and 12 exposures and 1 file each with ON; OFF: core 0/0, Sony's bytes, 1 exposure; half press, MENU, playback, mode dial,
movie in between; RAW+JPEG; Shot Lab ON; Pre-Capture ON; ISO 6400 with the mod OFF (0x1b?); OFF from playback and in the middle of a set of 12; 5 minutes.
(Power switch: the virtual camera stays black after it, says the tester.)

### Last findings before the pause [CODE]
- Shorter way to Sony's store: `0x06ce4b21()` (libObj 0xa24b20) returns the store itself; SetCapModeForLiro does exactly this and then calls
  0xa39364(store, id, out). The .S uses it instead of 0x9fc92c() + 0x18c4 (the class of 0x9fc92c holds the file format at +0xae8, read by 0xb0c59c).
- No other mod in dev/src or ext names the hook sites or these functions' addresses (grep).
- **Custom white balance measuring** (0x977c CUSTOM_WB_STBY, 0x2b9 = on) goes through Sony's own sequence near libObj 0xa80e00. Not looked at further:
  the mod should take a normal picture while 0x977c == 0x2b9 (add to judge(), add a test).

### Design decided (replaces the older notes below where they differ)
- Name "Multi Shot", `build/MultiShot.mod`, setting `Photos: 4 | 12` as item 0 (twilight / anti motion blur come after it), BSS 512, log /tmp_bt/mods/multi_shot.log.
- **Hooks only change bytes, no system calls.** Capture mode: Sony's function first; if it answered 0, ON, +8 == 0, +0xb == 0 (JPEG) and judge() == 0: +8 = 0x14.
  ISO: if ON and 12 photos chosen and +0xd == 0: +0xd = 1.
- **judge()** = first reason for a normal picture: Shot Lab ON (hub slot 4) > movie > not P/A/S/M > interval shooting > drive not single/self-timer >
  not JPEG > HDR on > flash fires > custom WB measuring > shutter (BULB, too slow, unknown).
- Shutter: S and M from 1 s on = normal; P and A from 0.8 s on = normal, back at 0.5 s or shorter (automatic exposure moves).
- **Thread as a closed loop (50 to 100 ms):** compares the core's cap_mode and NR level (settings page, read only) with the wish and sends 0x75d0 with the user's own
  normal ISO (store 0x9700, whitelist only) when they differ. Only in state 2 (to switch back to normal also in half press states, untested). Arm after
  200 ms, disarm at once, 800 ms between tries, after 4 tries "CAMERA REFUSED"; core armed against the wish: keep trying every 2 s.
- LAB_WHO_MULTI is claimed while the core has 0x14 and the path is 0x13, 0x0b, 0x2a, 0x3f, 0x45 or 0x49; released at path 2, in menu/playback and in OFF.
- OFF: hooks pass through, box off, thread sends the normal ISO until cap_mode != 0x14 and level == 0 (limit 3.5 s), releases the claim, ends; off() waits for it.
- Texts (max 38 characters; y 300, h 26): "4 PHOTOS IN 1", "12 PHOTOS IN 1", "JUST A MOMENT", "OFF WHILE SHOT LAB IS ON", "NORMAL PHOTO: " + "NEEDS JPEG",
  "NEEDS SINGLE SHOOTING", "NEEDS P A S OR M", "TURN HDR OFF", "INTERVAL SHOOTING IS ON", "FLASH IS ON", "NOT WITH BULB", "SHUTTER TOO SLOW",
  "NO SHUTTER SPEED YET", "CAMERA USES ANOTHER MODE", "CAMERA REFUSED".

### For the camera run later (tip from the coordinator)
The virtual camera can save photos to a card: `card_in()` of tools/soak.py, Setup6 > Rec. Media Settings > Prioritize Rec. Media > Slot 2
(test_report.md, "Card experiment"). So check whether the merged JPEG is really written, once, and also try it with RAW+JPEG set.

## Result in short (24 Dec 00:20, corrected 11:10)
**Sony's own multi-shot noise reduction runs on this body.** One full press = 4 exposures (level Normal), one merged JPEG on the card, live view comes back.
The menus only hide it. With level High the 12 exposures are taken, but the picture is never finished in the virtual camera (see the top). [EMU]

| Mode | cap_mode | Refused by the core? | Standing |
|---|---|---|---|
| Multi-shot NR, 4 frames | 0x14, level 0 | no | **[EMU] works**: START, 4 x 0x850b (exposure data), 6 x 0x8599 MULTI_NR_PROC (2 = merging never began), one 0x8612 data entry, live view back, 0x37001018, file |
| Multi-shot NR, 12 frames | 0x14, level 1 | no | **[EMU] half**: 12 x 0x850b, live view back, but no merging and no file (12 tries, 3 of them Sony's own setting) |
| Hand-held twilight / anti motion blur | 8 | no | **[EMU] works** when the mod fills in cap_mode 8 in P/A/S/M: 4 exposures, 5 x 0x8553 COMPOSITE_PROC, 0x37001018, JPEG on the card. Sony's own way in (exposure mode 0x103, command 0x7558 param 0x95c8) is accepted and gives cap_mode 8, but the press then stops after CAPTURE_START (45 s, one try). 0x104 not tried |
| Sweep panorama | 7 | no | [EMU] accepted, but a full press in normal live view only locks, nothing starts (one try). Needs live view type 6 (EE_START 0x7500 with 0x9503 = 6) and panorama mode 0x158; not tried. No RAW memory layout for it in the core [CODE], a bad sign |
| HDR (stock menu item) | 9 | no | stock |
| Motion shot | burst 5 | no | [CODE] command 0x76c2 is never inhibited, program shipped; not followed further |
| Super resolution | - | ? | [CODE] setter only |
| Background defocus, 3D sweep, one-shot 3D, big image, RAW dual | 4, 0xa-0x11, 0x16, 0x1d | **yes** | ruled out: "SetCapMode:Invalid CapMode", result 0xf001; their programs are not on the disk |
| Multiple exposure | - | - | no name found anywhere in 4.04 |

What the virtual camera cannot show: whether the merged picture is right (no real pixels), how long the merge takes, how far it corrects camera shake.

## What works together with cap_mode 0x14 (all forced with the normal ISO, as the mod will do it) [EMU]
| State | Result |
|---|---|
| P, ISO 1600 "_NR", 30 s shown, JPEG (Sony's own way) | complete, 4 of 4; 12 of 12 with level High |
| M 1/250, ISO AUTO, DRO AUTO, long exposure NR on, JPEG | complete, 4 of 4 |
| the same + silent shooting on | complete, 4 of 4, and faster (about 1 s apart instead of 2 to 3) |
| M 1/250 + **RAW** or **RAW+JPEG** | **stops after 2 exposures**, both tries; the stock RAW+JPEG picture completes. Sony's own rule: setting RAW turns an "_NR" ISO back to AUTO |
| M 1/250, user has RAW+JPEG, but the core is told JPEG (byte +0xb = 0 in the same command) | complete, 4 of 4, one data entry. Whether Sony's file writer then writes a proper JPEG only the real camera can show |
| P 30 s, ISO AUTO, long exposure NR **on** | **stops** after 1 or 2 exposures (2 tries) |
| P 30 s, ISO 1600, long exposure NR on | stops after CAPTURE_START (1 try) |
| P 30 s, ISO 1600, long exposure NR off | stops after CAPTURE_START (1 try) |
| P 30 s, ISO AUTO, long exposure NR off | once stopped after CAPTURE_START, once complete 4 of 4 |
So shutter times of 1 s and longer are not reliable; not yet known which setting does it (Sony's own way also turns DRO and flash
off: test "P 30 s + LENR off + DRO off + flash off", several tries each). Until then the mod must take a normal picture at 1 s and
longer and on BULB. Turning the dial P -> M -> S keeps cap_mode 0x14 (Sony sends the capture mode again and the changed answer stays).

## The path
1. Sony's UI sends 0x75d0 SET_ISO_SPEED_RATE to the camera object. From the menu it carries only 0x951e (ISO) and the running
   number [EMU]. "_NR" values: AUTO 0x21f, 100 0x220 ... 25600 0x228, 51200 0x3f3 ... 204800 0x3f7, 256000 0x51d ... 819200 0x522.
   Normal: AUTO 0x21, 50 = 0x29, 100 = 0x2c, 1600 = 0x38, 4000 = 0x3c (third stops). Level 0x9989 = 0x454 Normal / 0x455 High.
2. Never inhibited (InhFeatureCheck 0xb2a60c does not list it) [CODE], answer 0 [EMU].
3. libObj 0xabc694 SetISOSpeedRateForLiro makes core command 0x4032 (14 bytes, +0xd = level 0/1); an ISO_x_NR gives the same core
   ISO code as ISO_x [SIM].
4. **Correction of the older version of this file:** an ISO command makes Sony send a new capture mode by itself. libObj 0xa81cac
   lists the commands that do: 0x7520, 0x7522, 0x7532, 0x7540, 0x7558, 0x755c, 0x757a, 0x7592, 0x759c, 0x75d0, 0x75e6, 0x75ea,
   0x75f6, 0x75fe, 0x762e, 0x7672 [CODE]; seen with 0x75d0, 0x7540, 0x7558 and the mode dial [EMU].
5. libObj 0xace064 SetCapModeForLiro makes core command 0x401b (+8 cap_mode, +9 drive speed, +0xa stop enable, +0xb file format
   0 JPEG / 1 RAW / 2 RAW+JPEG, +0xc.. burst max) and picks 0x14 for an "_NR" ISO.
6. Core: GetExposureMax 0x638f029c 4 or 12, RAW memory manager has its own layout for 8 and 0x14 with exactly 12 frames as the
   maximum (0x638f1614), only the last step of the sequence encodes (descriptor 0x30), ApolloStage 0x638fed44 merges [CODE].
- What Sony switches off with an "_NR" ISO: HDR, DRO (AUTO and all levels), continuous and bracket drive modes, long exposure NR,
  flash. High ISO NR stays allowed (features 0x141-0x145 are not in the list) [CODE]; DRO, flash and long exposure NR events seen [EMU].

## Permanent settings (question d)
- After every ISO change the UI takes the reported value over and calls `BackupManager::Bkup_Write` (backup id 0x010700c1 ISO,
  0x0107014e min, 0x0107014c max) at once [CODE: 0x4550c8 -> 0x47b81c -> 0x47b8fa]. An "_NR" ISO sent by a mod would therefore end up in
  the camera's stored settings. **The mod must never send an "_NR" ISO or the level 0x455.**
- Never call viewUnified2 0x29e84c (feature flag + permanent write).

## Design of the mod (first version, see the decided one at the top): two hooks, nothing unusual is ever stored
The UI and the stored settings only see normal values; only the bytes that go to the core are changed.
| Hook | Reference address | 12 stock bytes | Resume word |
|---|---|---|---|
| SetCapModeForLiro, libObj +0xace064 | 0x06d8e064 | 2de9f04f9db000af83460c46 | 0x06d8e071 |
| SetISOSpeedRateForLiro, libObj +0xabc694 | 0x06d7c694 | 2de9f04100af05460c469046 | 0x06d7c6a1 |
- Both are called as f(r0 = message, r1 = command buffer, r2 = running number), no stack arguments, result in r0 (0 = fine, 4 = error)
  (dispatcher 0xaced80). All 12-byte prologues are position independent. Wrapper: keep r1, call the original through the replayed
  prologue, then change the buffer if r0 == 0.
- Capture mode hook: only if +8 == 0 (single picture) and +0xb == 0 (JPEG): +8 = 0x14. All else (HDR 9, burst, bracket, movie 6, Auto/SCN
  0x12, RAW) stays Sony's. ISO hook: +0xd = 1 for 12 frames.
- ON, OFF, changed option: send 0x75d0 once more with the present normal ISO (read from Sony's store: object 0x9fc92c(), store at
  [object + 0x18c4], 0xa39364(store, param, Param*) with 0x9700 ISO _SET / 0x9703 _ACT; mutex inside, any thread). That makes Sony
  send both core commands again. OFF does it with the hooks passing through and waits for the answer before off() returns.
- A watcher (mod thread, or the lab_hub draw callback for UI values) must send it again when the shutter time crosses 1 s or BULB,
  because a shutter change alone does not send a new capture mode. UI values: viewUnified2 getModelInfo "@M00B" 0x35/0x1b8 and 0x1b9
  (shutter numerator / denominator), see shot_lab.c expo_read; more getters in notes/feasibility.md blocks B, 0, AE.
- Messages in lab_hub place 2 (LAB_SLOT_MULTI): "JPEG ONLY" etc. Settings page: Frames 4 | 12; perhaps "With RAW set: Normal photo |
  JPEG stack" (default normal photo); show box on/off.
- After a battery pull nothing remains: no unusual value is stored anywhere (to be checked in the virtual camera by comparing the
  backup items before and after).
- Taking a picture from a mod: event 0x15020012 through EventManager::push takes one complete picture (coordinator, feasibility.md).

## Findings while preparing the mod (24 Dec, 04:15 to 04:31, all [CODE] unless marked)
- **Sony's value store ("CamSetParams")**: object getter libObj 0x9fc92c, store = [object + 0x18c4], read 0xa39364(store, id, out[2]) = 0 when found;
  out = {value, type table}; own mutex, so usable from the hooks and from the mod's thread. A Param is 8 bytes {value, table} (libMWF).
  A command stores its own ids; two tables (0xfcd674 SET, 0xfca274 ACT, index = id - 0x9500) give the SET and ACT ids. Used by the mod: 0x9700 ISO SET,
  0x95ca exposure mode ACT (P 0xf2, A 0xf3, S 0xf4, M 0xf5), 0x9541 drive ACT (0x5e single, 0x64 / 0x65 / 0x562 single with self-timer), 0x9583 file format ACT
  (0xbd JPEG), 0x95d0 HDR ACT (0x11c off), 0x9a90 interval shooting ACT (0x532 off, 0x533 on), 0x956c / 0x956d flash (0xa7 = on), 0x972b (0x22c = will
  fire), 0x9730 (0x23d = will fire), 0x9571 flash mode ACT (0xab = off).
- **Level byte**: [SIM] ISO command without the level parameter is refused (4); Sony's own sequence always adds 0x9989 = 0x454, which gives level 0. So a
  normal ISO command brings the level back to 0 by itself.
- **Shutter speed**: report 0x8531 (core notice 0x2014) goes into Sony's camera model: +0x20c valid, +0x210 numerator, +0x214 denominator (0x44cb18). The
  same fields answer "@M00B" 0x35. Object: Frame Lab's lens_memory() (UI thread); fields then readable from any thread with pread64 on /proc/self/mem.
- **Capture mode overrides**: only one place sends 0xa01a with a cap mode of its own (0xc00a = 0x11, libObj 0xa80f94, an "open" request of another part); the
  override comes after my hook, so it stays Sony's.
- **Core states** (path word PA 0x04339e28): 2 = live view, also with the MENU open [EMU, 23 Shot Lab logs]; half press 0x11 / 0x3b / 0x48; full press goes
  through 0x13, 0x0b, 0x2a, 0x3f, 0x45, 0x49.
- **ISO numbers**: AUTO 0x21, 10..100000 = 0x22..0x4a, 12800..102400 = 0x274..0x277, 128000.. = 0x3fd..0x3ff, 256000.. = 0x50e..0x513. The mod sends only these.
- Shared rule of 04:30: while Shot Lab is ON (main hub slot 4 != 0) the mod takes normal pictures only; LAB_WHO_MULTI is claimed while a press runs.

## Still to do, in this order
1. Probe: add parameter type 'c' (ParamStd<signed char> 0x063c6408 / 0x063c1494) for 0x6504 SYNC_SHUT_DRIVE (0x9574 clicks), because the
   shutter dial is not emulated; and an event push.
2. Long exposures: find the setting that stops them (table above), several tries each; also 1/2 s, 1 s, 2 s.
3. Write the mod: incam_stack.c, incam_stack_trampoline.S, build_incam_stack.py (model: src/shot_lab), test_incam_stack_unicorn.py
   (real 4.04 libraries: stock-byte refusal, ON, OFF, OFF while busy, every option, RAW, long shutter), README.md.
4. Virtual camera with the finished .mod: ON, each option, OFF, menu, playback, half press, photo, silent shooting, self-timer, interval
   shooting, flash setting, mode dial, sleep, 5 minutes; off = as before (core cap_mode 0, level 0).
5. Then: hand-held twilight again (0x103, 0x104, second try), panorama with live view type 6, each yes or no.

## Tools (mine)
- `dev/src/incam_stack/probe/`: CmdProbe.mod, a test tool for the virtual camera only, never for a pack. Lines in /tmp_bt/pc.cmd, answers in
  /tmp_bt/pc.log: `c 75d0 a 951e=i224` (command), `i FEATURE`, `x|y OFFSET ARG..`, `g|h OFFSET COUNT`, `m ADDRESS COUNT`, `w MS`. The `z` line
  (internal message wrapped in 0xa04b) gives answer 4 and does not work.
- `dev/src/incam_stack/lab/`: helper scripts (paths point to the scratch folder, change S in env.sh): `pc.sh 'LINE; LINE'`, `shot.sh FILE SECS
  spc:1500` (one press, picture events only), `tr.sh`, `core` (function in env.sh: the core's cap_mode, format, ISO, level), `poke.py OFFSET NEW
  OLD` (changes bytes of libObj in the running emulator; needs an event while it waits, e.g. a half press). Experiments used: +0xace526
  08d8 -> 00bf (0x14 for every ISO), +0xace528 14 -> 08 / 07, +0xace87e 01 -> 00 and +0xace882 02 -> 00 (format JPEG for the core).
- Build the probe: `. dev/src/incam_stack/lab/env.sh; cd $L/dev/src/incam_stack/probe; nice -n 10 $PY build_probe.py` (2,956 bytes, 24 relocated words, no
  hooks). Pack with only the probe: `cd $L/dev && D=$(tar tf experimental/final_update_v2/MLV2.TAR | grep '\.mod$' | sed 's/^/--drop /' | tr '\n' ' ') &&
  eval $PY tools/cinema/build_lab_pack.py $S/pack_probe --add src/incam_stack/probe/build/CmdProbe.mod $D`, then `cam.sh take incam $S/pack_probe`,
  centre button on the MODS tab (probe ON), MENU to leave.
- Shutter speeds in the emulator: P gives 30 s (no light), M and S 1/250. The scene list of the Fn menu hangs the emulated screen.

## Core settings block (VA 0x645ff774, PA 0x045ff774)
+0x70 file format, +0x78 burst max, +0x80 drive speed, +0x88 cap_mode, +0x8c stop enable, +0xcc motion shot, +0x128/+0x12c panorama
direction/length, +0x228 ISO, +0x22c/+0x230 min/max, +0x23c multi-shot NR level, +0x7f8 super resolution.
Debug fields (shipped 0): 0x6433cc70 +0x32 trace, +0xb8 force this cap mode, +0xb frame number.
+0xb1 bit 0x10 (byte 0x6433cd21, PA 0x0433cd21): no black screen at a photo, live view stops only after a complete picture (both readers in Stage_CaptureInit 0x63911834: 0x63911902, 0x63911974; Pre-Capture "Keep picture" uses it); bit 0x20: exposure read-out (0x63906db8).
Single-exposure switch: exposure control +0x6e0, thresholds backup id 0x30145 +0x46a/+0x46c, both 0 as shipped, never triggers.

## What hides it in the menus
viewUnified2 `FeatureManager::TARGET_SETS_val` (.bss 0xa73174, 478 bytes, filled at start per model, this body 0x31): MULTI_FRAME_NR (0xb5),
VALUES_OF_MFNR_ISO (0xb6), MULTI_FRAME_NR_LEVEL (0xba), ISO menu type (0x42) are all 1 here; most other models have 2 or more.
1 = "not offered" is a [GUESS]. The screen graphics are there: with an "_NR" ISO the UI draws its multi-frame ISO icon [EMU].
