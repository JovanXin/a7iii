# Community sweep (abetllacer/a7iii-mods-private, forks, related), 24/25 Dec 2026

Status: COMPLETE. Read only. Nothing run, nothing posted, no code copied. No file of ours takes new code from this job.
13 issue numbers (12 issues + PR #9, closed unmerged), no Discussions, 4 forks, 1 release (final-update-v2 + OG a10 hotfix). Repo GPL-3.0.
Malware comment: not quoted, nothing run. The owner's 19 Dec comment on #7 (names threatfox.abuse.ch) reads as the answer to it: "use only tools and instructions linked in this repository".

## Most useful first
1. #13 (klauckter, 23 Dec, camera-tested by him, GPL-3.0): "HDMI 4K Info+Face": info + face tracking on HDMI monitor in XAVC S 4K. 3 patch sites (viewUnified2 +0x2d2b3c 76 B, +0x2d2b8a 4 B, libObj +0xb49448 2 B), stock check, 0 hooks. None of our sources touch these sites (grep). Not in our pack. Our 48-mod loader has room; theirs (12 full) not. Untested by him: AF during REC, heat, long takes, other frame rates. Zip (source + .mod) attached to the issue; not downloaded.
2. amjadnab/a7iii-encoder-mods (GPL-3.0-only + Arcane Lantern section-7 credit terms, camera-verified by author, one PAL body): 4K 150M/300M 8-bit, HD 194M, all-I, short GOP, 100p 300M, 1080p 10-bit 4:2:2 at PAL 25/50p. 4K 10-bit 4:2:2 is BROKEN there (corrupt frames; also Vithastudios A7R III). Check: our Pro 422 4K 200M 24p/30p is 4K 4:2:2 -- theirs corrupts at 25p 125-300M, while yanispap's 14 min OG + 422 200M 24p take was clean in 12 samples. LOOK AT FRAMES, do not trust ffmpeg error count.
3. Loader: add battery / SD card / Fn-setup / power-switch notes (below).

## 1. Faults
| Fault | Mode / mod | How often | Theirs | Ours |
|---|---|---|---|---|
| Red REC frame stays after REC stop; Frame Blink sticks too (#12, #8) | movie, Cinema HUD | 1 report + owner sees it | next build 2027 | fixed in ours (mod_fixes 6; simulated/virtual camera only; uses full_repaint) |
| Open Gate black strip/banding after power OFF/ON, recorded into clip (#10, README 4) | Open Gate | 1 report + owner; every standby | fixed in v2 by Playback + half-press (camera-tested; reporter confirms) | same workaround, ours is built on v2 |
| Film Sims 3D ERR 25 region_busy (#3) | cold boot | 1 user, repeated; again after first fix (16 bits) | limits raised (15 soft / 20 hard / 9 avg) | fixed (our source has the raised limits; mod_fixes 4) |
| Film Sims 3D + Arri / Recipe Lab: restart, "Active" after refusal (#4) | colour mods | 1 report + owner sees intermittent restarts | open | fixed in ours (mod_fixes 2), but the restart itself never reproduced |
| Film Sims 3D + Cinema HUD: instant restart (#3 comment) | HUD on over film sim | 1 | GPU callback race fix ecd5e5c | cannot tell (we build on the fixed source; no camera run) |
| Random restart in menus (#2); random restarts with Film Sims 3D | MENU | 1 + owner | open | cannot tell |
| One restart pressing Guides tile with OG desqueeze (README 5) | Fn Tiles + OG | once | not reproduced | cannot tell |
| 6K records 10-bit 4:2:2 ~109M even with Pro 422 off; stock 8-bit 50M impossible (#8) | 6K | by design | open | ours too (our README says so) |
| 6K needs power OFF, 5 s, ON after enabling; never with 4K (#8) | 6K | by design | - | refusals fixed (mod_fixes 1, 11); power-cycle step: keep in README |
| Pro 422 clips glitch in in-camera playback (README 5) | Pro 422 | always | known | ours too |
| Open Gate squeezed in EVF/HDMI ("LCD only"); False Color LCD only (README 5) | OG, FC | always | known | ours too (not changed by us) |
| Loader never starts, Asia-region body, NTSC, after 4.01->4.04 + PMCA tweak (#7) | load | 1 user, 3 runs, Win + mac | unsolved | cannot tell (same camera-side starter; our Mac loader reports it honestly) |
| --run says SUCCESS though receipt never read (1-byte read always rejected) (#7) | load | always | fix promised | fixed in ours (load-mod.sh reads and judges the receipt) |
| ERR "[Errno None] Other error" = Sony firmware-updater Mac driver holds USB (#6) | load, macOS | 1 | solved by removing driver | fixed in ours (check_driver gives unload commands) |
| Red frame / mods survive power switch (standby) | all | by design | documented | ours too; our texts say battery out |
| Repo: missing core.bin/ModsTabLook/libJit sources, hard-coded paths, credits (#11, #9, #1) | build | - | partly | n/a to camera; see licence section |

## 2. Requests (very small sample: about one user each)
| Request | Who | Status for us |
|---|---|---|
| Red REC frame | #2, #8 | have |
| 6K 24p | #8 | have |
| ...6K at stock 8-bit 50M | #8 | new; feasibility unchecked (owner says unsupported now) |
| Lighter two-mod pack | #8 | have (lab_pack.sh LAB_DROP) |
| Settings survive battery change / auto load | #2, #8 | SD boot: theirs offline only; breaks our RAM-only rule. Arcane Lantern has a start-up loader (writes flash): not for us |
| Reload without laptop | #2 | theirs: Android APK; our app: check (not examined) |
| Film Sims 3D, Full Touch Menu, HUD | #2 | have |
| Battery % for third-party NP-FZ100 | #5 | feasibility 17: HARD, no number reaches UI. Lead: prism #1549 (ModelPower battery telemetry, closed) |
| AF frame colour | #5 | not have; unchecked (research_hacks 14) |
| HDMI info + face tracking in 4K | #13 | new and feasible (done by user) |
| Build from source, licence, releases | #11, #9 | n/a |

## 3. Loader (load-mod.sh + tools/loader/a7m3_loader.py, read only)
Already there: Bluetooth off, Mass Storage, Auto mode, service mode left over, Sony driver, other program holding camera, data cable/no hub, full battery-out reset, MENU once, tab 7, receipt verdicts.
Missing, suggested texts:
a. Before asking YES: "Charge the battery to at least half. A battery that dies or is pulled clears the mods." (no battery text at all now)
b. Before asking YES: "Take both memory cards out for the load, put them back after." (their Android installer requires it; #7 reporter did; precaution, not proven needed)
c. After INSTALLED: "Fn tiles: MENU -> Camera Settings 2 -> Function Menu Set: Drive Mode, Flash Mode, Wireless Flash each in a slot."
d. After INSTALLED: "Switching off is only standby. With Open Gate on: after OFF/ON press Playback once, half-press, then record." and "6K: after switching it on, power OFF, wait 5 s, ON."
e. NOT INSTALLED "did not start": add "Run ./load-mod.sh logs now, before taking the battery out; the logs are lost after." (only if the camera still answers; current text sends straight to RESET)
f. ERR 25 in logs: already explained.

## 4. Forks and related projects
Forks of theirs: mercy719 (android-mod-installer: one-tap OTG installer; arrivederci 3-stage branches, already in ext/), DCMiner-80 (build tooling + CI = closed PR #9, nothing for camera), hemarton and brownfury (nothing).
New for us:
- amjadnab/a7iii-encoder-mods (see top 2). GPL-3.0-only + s7. Applied over service mode, not as .mod; porting = new mod patching the same av-cam record bytes. It also has a flash option: never.
  https://github.com/amjadnab/a7iii-encoder-mods
- ArcaneLantern/a7iii-open-gate-test (GPL-3.0-only + s7, pushed 25 Dec): tries recording 3456x2304 / 3840x2560 (needs libmpr size tables 0x94f884/0x94f890, width compare 0x7bbf12). NOT working: hangs "Recovering data" (v18); v19 unrun. Full-frame-height live picture only partly refreshed. So "validated open gate" = the squeezed 1.185x kind; true 3:2 size is not proven by anyone. Note: a picture-check "no restart" bit of theirs survived battery pulls.
  https://github.com/ArcaneLantern/a7iii-open-gate-test
- AlphaPrism-dev/prism-research mods (MIT): BitrateBoost (HD 24-60p 50->100M 8-bit), DcvSoft (half movie sharpening), MovieNR (already in dev/src, not in lab recipe), LVQ+ (better PC-remote live view JPEG), Remote Keypad (press camera buttons from USB; useful for A7 Monitor app), FocusBracket (a7C, built never run), Fuji stills looks on 7M3 (stills only, camera). Arrivederci full matrix: simulated. ISO AUTO min shutter: ZV-E10 only.
  https://github.com/AlphaPrism-dev/prism-research/tree/main/mods
- RichardXXQY/A7C-LookLab (MIT, a7C, camera-verified by author): .cube/.dcp -> looks converter with safety gates, looks from SD card, 6-axis live tune. Idea for own looks. Its autoload writes /setting and ld.so.preload: never.
  https://github.com/RichardXXQY/A7C-LookLab
- Vithastudios/sony-a7r3-4k10bit (MIT): 4K 10-bit not viable (stride); record limit 13 h works (we have Long Clips).
- 3376135811-prog/A7R3-BionzX-cRAW-Research (MIT): claims 2656x1536 12-bit cRAW video path possible on A7R III, static only. Relevant to RAW Probe.
- PrintStructor/sony-cxd90014-swd-recovery (MIT): SWD unbrick notes (A7 II, A7R II, a5000). Recovery reference.
- lucouto/sony-a7iii (no licence): Mac tool to free the camera's USB. ma1co PMCA/Tweaks: MIT.
Nothing found with mods for a9 or RX100.

## 5. If our pack or app is ever shared (LICENSE = plain GPL-3.0 added 23 Dec)
1. Give the whole pack under GPL-3.0 with the licence text included, and add no terms that limit what others may do with it.
2. Ship (or link next to the download) the complete source of exactly what you ship, including our build and pack scripts, so it can be rebuilt; no Sony firmware or libraries.
3. Keep every copyright and credit notice (abetllacer; the MIT notices of ivica00/prism-research and ma1co; Arcane Lantern's line and link if anything of theirs or amjadnab's goes in).
4. Say clearly that you changed their work, what you changed and when, and that it comes with no warranty.
5. The same applies to the app if it contains or derives from their code or ships their pack inside; a separate app that only talks to the camera and copies none of it is not automatically covered (not examined; not legal advice). Private use needs none of this.
core.bin / ModsTabLook.mod / libJit.so: confirm source (prism tools/native_camera, MIT) before redistributing.

## Looked at again, 26 Dec 21:00
- `main` unchanged (b7ace77, 23 Dec 08:28). Issues #10 (Open Gate strip after OFF/ON: solved by Final Update v2, reporter agrees), #12 (red frame: the author tests the reporter's counter method for the 2027 release), #13 (HDMI 4K Info+Face: "will look into integrating this in 2027") closed on 25 Dec.
- Branch `android-v0.4.0-hardware-validated`: `android/` = app "A7 III MODS Android 0.2 safety alpha": loads their pack from an Android phone with a USB-C cable (service mode, same commands 0x4002/0x400F/0x4010/0x4011/0x4012, reads every piece back before it starts it). Commits of 10 Dec. Its README says experimental; the branch name says hardware validated.
