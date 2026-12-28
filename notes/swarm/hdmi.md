# hdmi: shooting info + face tracking on an HDMI monitor in 4K (issue 13, klauckter, GPL-3.0)
State 25 Dec, early: DONE. Mod built and simulated, never run on a real camera. Newest on top; the working notes are below.

| Mod | Same bytes as theirs | Our patch | Reason | Risk on the real camera |
|---|---|---|---|---|
| HDMI 4K Info (`dev/port/hdmi/build/Hdmi4kInfo.mod`, 1940 B, sha256 b1b27ab2...) | No: written anew; theirs is only in a zip that nobody opened | hook 1, viewUnified2 +0x2d2b7c, 12 B (his sites 1 and 2) | shooting info stays on the monitor in 4K, card + HDMI | low to medium |
| same, switch "Face tracking" (Off as it comes) | No | hook 2, libObj +0xb49448, 12 B (his site 3) | Sony's rule "4K to the card + HDMI: faces and tracking off" does not count | medium at 24p, high at 25p/30p, with Open Gate or Pro 422 Advanced |

Files: `dev/port/hdmi/` (hdmi_4k_info.c, hdmi_4k_info_trampoline.S, build, two tests, README.md). GPL-3.0-only, credit to klauckter (issue 13). No code of
his is in it: only the idea and the three addresses, from the text of the issue. Code FROM THE REPOSITORY compiled in: cinema_common/cinema_sys.h and cinema_aeabi.S
(Abet Llacer, GPL-3.0, byte-identical to ext/upstream_main/src/cinema_common).

How sure is what
- Camera-tested by klauckter, as he writes: his own build, 4K 24p XAVC S, internal recording, one monitor. Not tested by him: focus while recording, long takes, heat, other rates.
- Simulated by us (Unicorn, Sony's 4.04 code): test_hdmi_4k_info_unicorn.py 49 checks with each loader (theirs = core.bin 3795031f of final_update_v2; ours = loader_big),
  test_loader.py 34 checks (17 per loader: the real file from folder scan to OFF). Refused with ERR on one foreign byte in either library; all bytes back after OFF;
  all other rules answer as before; 113 other .mod files and 336 source files: no shared place. By hand: Face Track 120p writes in the same Sony function,
  at +0xb4f744..+0xb50844, clear of ours. Not simulated: picture, focus, load, heat, timing. The virtual camera was not used.
- Only read: which part of the camera the rule protects; that 0x1070ee6 is "4K Output Sel." (if that is wrong, the mod does nothing: safe).

What happens at...
- 25p, 30p: Sony's rule has no frame rate in it, so it is the same limit. The mod leaves them alone unless "24p, 25p, 30p" is chosen. PAL cameras have no 24p and need that choice.
- Open Gate 24p: for this code it is normal 4K 24p, so the mod acts. Extra load on sensor readout and memory: not provable offline. Do not combine yet.
- Pro 422 Advanced 200M: same, the encoder load comes on top. Do not combine yet.
- HDMI at 1080p or 2160p: neither place looks at it. Whether Sony's switch 0xc0a0 does (feature 0x17f, 404 conditions) is not decoded.
- "HDMI Only": untouched, stays a clean picture. HD, photo, proxy: untouched.
- Cable pulled while recording: Sony then runs exitConcurrentHdmiMode, which the mod does not change (info 1, face 7 is Sony's own state there). Read, not simulated in a running clip.

What only the camera can show (steps in README.md): live picture behind the info; recording goes on when the cable is pulled; faces really sharp while recording; 20 minutes without
heat stop or dropped frames; then 25p/30p. Weak point: Sony asks the focus rule only at certain moments, so after ON, OFF or a new frame rate the cable must be pulled and plugged in again.

Not done on purpose: the zip `hdmi_4k_info_face.zip` (user-attachments, issue 13) was not downloaded: an archive from an account without any other repository, in a place where another
comment spread malware. That is the owner's decision. So his 76 new bytes at +0x2d2b3c are unknown and not compared.

## Working notes
- Source text: ONLY inside hdmi_4k_info_face.zip attached to issue 13 (klauckter has no repo, no gist). NOT downloaded: an archive
  from an unverified account is the owner's decision. Work goes on from the issue text (3 sites, offsets, sizes) + our own fw404.
- viewUnified2 +0x2d2b10 = CmnViewDisplayDeviceControl::enterConcurrentHdmiMode(bool), +0x2d2a88 = exitConcurrentHdmiMode(),
  +0x2d29f8 = enterConcurrentHdmiUsbMode(). "Concurrent" = HDMI Info. Display OFF (setting 0x1070a47 = 0; 1 = On) and line-out type 4.
  Helpers: 0x2d190c HDMI there (0x1070b63==1), 0x2d193c HDMI Info. Display On, 0x2d125c line-out type == 4, 0x2d1444 video path,
  0x2d196c info layer on HDMI = 1, 0x2d1a0c = 0 (model/DISPLAY 0x13, 0x12006010), 0x2d1a5c face frame to 7 (LCD+EVF+HDMI), 0x2d19bc to 3 (@M00B 0x78, 0x36f).
  enter: video path, info 0, face 3.  exit: video path, info 1, face 7.  USB variant (Sony's own): concurrent path WITH info 1, face 3.
- (WRONG WAY ROUND, see CORRECTION below) libObj +0xb49448 sits in Sony's exclusion rule function +0xb3f520(this, target param, target value, cause param, cause value, out):
  target 0xc0a0 = 0x23da (face/tracking gets the resource) is blocked while 0xc0a1 = 0x23de. cmp r2,r1 -> cmp r1,#0 = never matches.
  0xc0a1 = 4K HDMI output mode; its other values block: 0x23db 4K size, 0x23dd MOVIE_REC_OUTPUT body / body+line, 0x23df MOVIE_PROXY_MODE on.
- CORRECTION, read from Sony's own function run in Unicorn: +0xb3f520(this, CAUSE param, cause value, FORCED param, its value now, out{1, forced value}).
  Ladder on 0xc0a1 (4K state): MOVIE_SIZE 4K_2160 -> 23db; EE_TYPE movie -> 23dc; MOVIE_REC_OUTPUT BODY or BODY_LINE (= records to card) -> 23dd;
  0xc0a0 = 0x23da -> 23de; MOVIE_PROXY_MODE on/streaming -> 23df. 23de and 23df force FACE_AF, FACE_AE, FACE_PRIORITY_TRACKING,
  OBJECT_TRACKING and all AF-area tracking modes to OFF. No frame-rate condition in the ladder: 24p, 25p, 30p are the same rule.
  "HDMI Only" (MOVIE_REC_OUTPUT_LINE) never reaches 23dd, so Sony allows faces there.
- 0xc0a0 is switched by ObjCam +0xa98ea4 through feature 0x17f of the inhibit table (404 blocking factors, not decoded).
- Face frame mask @M00B 0x36f: panel 1, EVF 2, line-out 4 (log text at libObj +0xd8e469..). 3 = panel+EVF, 7 = all.
- One 12-byte hook at viewUnified2 +0x2d2b7c (cmp.w r8 / bne / mov / bl info-off) covers sites 1 and 2; +0xb49448 (cmp/bne.w/movw/cmp) fits a 12-byte hook too.
- Settings: 0x01070a47 HDMI Info. Display (1 On, 0 Off), 0x01070ee6 4K Output Sel. (0 = card + HDMI as normal, 1..3 = HDMI Only), 0x01070b63 HDMI there,
  0x01070c9c == 6 XAVC S 4K, 0x01070c9a 3 = 24p, 2 = 30p (25p on PAL not known). Sony's own test for "4K now": CmnViewBigModelUtil::isNot4kMode() viewUnified2 +0x3bace4.
- av-cam's own gate for face detection (GetPrcRequest 0x63b2f628) asks for category and high-speed number only; nothing about HDMI found there (read, not run).
- Plan: 2 loader hooks, viewUnified2 +0x2d2b7c (ref 0x1463eb7c) and libObj +0xb49448 (ref 0x06e09448); default OFF; option 24p only / all rates.
- FOUND IN MY OWN FIRST BUILD (not handed over): hook 2 read the frame rate with Bkup_Read. That is Backup_read in libbackup.so = a synchronous message to
  another task (queue 0x3e014d) that blocks the caller. Sony's rule function (+0xb3f520..) and the code around its callers never do that; 538 other places in
  libObj do. Risk: hang or delay on the settings thread. Hook 2 must not read settings; hook 1 may (UI thread, Sony's helper 0x2d193c reads there itself).
- Bkup_Read answers 0 for good (converter +0x15ac48: -4..-1 become error codes, all else 0). rule_c0a0 scan finished: no rule forces 0xc0a0 itself.
- Second build (hook 2 reads own memory only): simulated test green with their loader (core.bin 3795031f, the one in final_update_v2) and ours. The stock byte
  check sits in the loader's toggle(), not in enable_loaded(): own test_loader.py runs the whole loader with the real .mod file.
- Jump scan: a halfword scan claimed a jump from +0xb4940a into the middle of place 2. Not real: that is the second half of the b.w at +0xb49408. Following the control flow
  (388745 instructions, 106 jump tables) finds no jump into the middle of either place.
- Final build: Face tracking Off as it comes; hook 2 acts only on the one question 0xc0a0 -> 0xc0a1; the log says why hook 1 held back (h4_last).
- For the coordinator, licences: dev/src/long_clips, motion_log and wifi_sync say "MIT License" but compile cinema_common files that are byte-identical to the repository's (Abet Llacer,
  GPL-3.0). expo_lab, focus_lab, frame_lab, incam_stack, pre_capture, raw_probe, shot_lab use them too and name no licence. Not changed by me (not my folder).
- For other helpers: mod_common/core_sim.py enable()/press() starts behind the loader's stock byte check, so a test with it cannot show a refusal. test_loader.py here runs the check.
