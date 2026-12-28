# Features from other cameras worth building for the A7 III (FW 4.04)

Web research, 23 Dec 2026. Nothing here was built or run for this note.

## How to read it

- **Needs:** O = draw over live view, E = button/camera events, C = camera commands, M = photo series + Mac, L = read
  live-view pixels, T = colour tables, S = sensor/processor change.
- **Score:** value to a hybrid photo/video shooter (1-5) x how doable it sounds (1-5). Both are my judgement.
- **Evidence quality is mostly weak:** maker pages, reviews and a few forum threads. There are no usage surveys, and
  Reddit search was down, so community demand is under-sampled.
- Numbers come from maker pages unless marked. Several were read through a page summariser; re-open the link before
  relying on an exact value. "Not retrieved" means not found, not that it does not exist.

## Three shared unknowns that decide most of the list

1. **Photos by command:** in the virtual camera the mod's own shots fail (CAPTURE_FAIL), probably because the shutter
   wire ("spinal reflex", command 0x7512) is still on. Fix known, unproven (`~/a7iii-mods/wip_shot_lab/NOTES.md`).
2. **Live-view pixels (L):** not in the listed abilities, but the `lv_probe` mod read them on the owner's camera on
   19 Dec (VPH channel 0, buffer 0x1c7c1180..0x1e1cc400, rotating, 2,073,600 B = 1920x1080, hash changing). **The pixel
   format is not settled** (`src/lv_probe/README.md` on branch `experimental/opengate-r726`). One binary dump of a few
   lines would settle it and unlock features 5, 8 and several others. Whether the buffer is before or after picture
   profile / LUT is also unknown.
3. **Focus steps on a real lens:** accepted by the virtual camera; movement of a real lens is unproven.

Stock A7 III facts that shape the specs ([help guide](https://helpguide.sony.net/ilc/1720/v1/en/print.pdf)): interval
shooting 1-60 s, 1-9999 shots, AE Tracking Sens. High/Mid/Low; movie Marker Display has aspect 4:3, 13:9, 14:9, 15:9,
1.66:1, 1.85:1, 2.35:1, safety zone 80/90 %, guideframe; Gamma Disp. Assist; Bright Monitoring (night live view, MF
only); AF drive speed. So Olympus/Nikon "night view" and basic cine markers are skipped.

## Ranked top 15

| # | Feature | Needs | Value x doable | Main risk |
|---|---|---|---|---|
| 1 | Focus transition, A to B | O E C | 5x4 = 20 | real lens; S&Q blocks it |
| 2 | Your own .cube LUT in camera | T | 4x5 = 20 | table format conversion |
| 3 | Focus bracketing / stacking with A-B auto | E C M | 5x4 = 20 | unknowns 1 and 3 |
| 4 | Live Composite / star trails | E C M O | 5x3 = 15 | unknown 1; gaps between frames |
| 5 | Waveform + luminance spot meter | L O | 5x3 = 15 | unknown 2 |
| 6 | Exposure-in-stops false colour (EL Zone style) | T O | 3x5 = 15 | accuracy of bands |
| 7 | Shutter angle readout and 180-degree button | O E C | 3x5 = 15 | finding the shutter / frame-rate getters |
| 8 | Clip lights and goal posts | L O | 4x3 = 12 | unknown 2 |
| 9 | HDR sets and Mac merge | E C M | 4x3 = 12 | unknown 1 (Mac part has none) |
| 10 | Live ND / noise-reduction stacking | E C M | 4x3 = 12 | unknown 1; gaps |
| 11 | Snap focus / focus recall | E C O | 4x3 = 12 | unknowns 3; no distance in metres |
| 12 | Time-lapse exposure ramping | E C M | 4x3 = 12 | unknown 1; command timing |
| 13 | Bulb/Time timer with elapsed readout | O E C | 3x4 = 12 | unknown 1 |
| 14 | Crop frame lines (35/50/75 etc.) | O | 2x5 = 10 | little |
| 15 | Handheld high-res (Mac) | M (C) | 3x3 = 9 | real gain is modest |

## The top 15 in detail

### 1. Focus transition (rack focus)
- **Cameras:** Panasonic GH/S series (Focus Transition); Sony has its own hidden "Shot Transition" engine.
- **For the user:** store focus positions, then the camera pulls between them smoothly while recording.
- **How Panasonic does it** ([S5II manual](https://eww.pavc.panasonic.co.jp/dscoi/DC-S5M2/html/DC-S5M2_DVQP2839_eng/0090.html)):
  Focus Position Setting stores POS1-POS3 (focus by hand, press to store, or touch); Focus Transition Speed SH (fast)
  to SL (slow); Focus Transition Rec starts the move when recording starts, to a chosen position; Focus Transition Wait
  delays the start (10 s / 5 s / Off on the GH5 II per [Panasonic help](https://help.na.panasonic.com/answers/how-to-use-the-focus-transition-function-dc-gh5-dc-gh5s-dc-gh5m2)).
  Record, choose 1/2/3, confirm. Positions clear on power, zoom, focus-mode, record-mode or lens change.
- **Here:** Shot Lab "Focus pull" already drafts it (0.5/1/2/4/8/15 s). Commands 0x7650 mode, 0x7652 store A/B, 0x7656
  exec A/B/pause/resume with a time. Add from Panasonic: start on REC, start delay 0/2/5/10 s, a third point (re-store B
  between legs), on-screen A/B marks. Sony resets A/B if S&Q is on or the AF state or lens drive class is wrong.
- **Evidence:** established maker feature across GH/S bodies. No direct forum demand retrieved.

### 2. Your own .cube LUT in camera
- **Cameras:** Lumix S5II/G9II "REAL TIME LUT"; Sony A7 IV/FX bodies have user LUTs (details not retrieved).
- **For the user:** load the look used in Resolve, see it live, and optionally bake it into video/JPEG.
- **How Panasonic does it** ([Real Time LUT](https://panasonic.com/global/consumer/lumix/lumix-color/real-time-lut.html),
  [S5II workflow](https://panasonic.com/ca/consumer/cameras-camcorders/compact-system-cameras-learn/photo-gallery-by-photographers/lumix-s5ii-special-features/all-onboard-workflow.html)):
  import .cube or .vlt (S5II library of 10 slots, per search summary), apply to photo and video, adjust intensity,
  layer LUTs; a separate option applies the LUT to proxies.
- **Here:** Film Sims 3D already loads 3D tables (56 looks). Build a Mac converter (check `tools/lut/cube_tool.py`
  first) that resamples any .cube to the hardware grid, intensity 10-100 % in 10 % steps, 4-10 named user slots.
  Film Sims 3D is GPL-3.0: keep that code out of MIT mods. The pack's monitor-only route (panel tables) is 3 x 1D plus
  a chroma matrix, so a true monitor-only 3D LUT is not available that way.
- **Evidence:** one hybrid shooter's account of switching systems partly for it
  ([article](https://malaysia.news.yahoo.com/sold-fujifilm-gear-switched-panasonic-070053883.html)); heavy maker promotion.

### 3. Focus bracketing / stacking
- **Cameras:** OM, Canon R, Nikon Z, Fuji X, Sony A7 IV (FW 4.00)/A7R V, Lumix (Post Focus).
- **For the user:** one press shoots a focus series; merge gives front-to-back sharpness.
- **How the makers do it:**
  - OM [stacking](https://learning.omsystem.com/OM-3/zz_html_manual/en/focus_stacking_143.html): 3-15 shots,
    differential 1-10, charge time 0-30 s, in-camera JPEG, cropped 7 % per side. [Bracketing](https://learning.omsystem.com/OM-3/zz_html_manual/en/bracketing_focus_156.html): 3-999 shots, differential 1-10.
  - Canon [manual](https://cam.start.canon/en/C022/manual/html/UG-04_Shooting_0450.html): 2-999 shots; focus increment
    auto-scaled by aperture; exposure smoothing on/off; depth composite on/off; crop depth composite on/off; near to
    far; f/5.6-11 advised.
  - Nikon [Z8](https://onlinemanual.nikonimglib.com/z8/en/psm_focus_shift_shooting_155.html): up to 300 shots, step
    width (5 or less advised), interval in seconds (00 = up to ~5 fps), first-frame exposure lock, focus position
    auto reset, new folder per set.
  - Fuji [X-T5](https://fujifilm-dsc.com/en/manual/x-t5/menu_shooting/shooting_setting): MANUAL = frames, step,
    interval; AUTO = focus near point A and far point B, camera computes frames and step
    ([bracketing page](https://fujifilm-dsc.com/en/manual/x-t6/taking_photo/bracketing/)).
  - Sony [A7R V](https://helpguide.sony.net/ilc/2410/v1/en/contents/211h_focus_bracket.html): step width 1-10, 2-299
    shots, order 0 to + or 0 / - / +; interval Shortest/1/2/3/5/10/15/30 s and exposure smoothing
    ([Sony article](https://www.sony.ca/en/electronics/support/articles/00342633), search excerpt).
- **Here:** Shot Lab has 3/5/9/20/50/150 shots, step 1-7, direction. Worth adding: Fuji/Helicon-style A then B (count
  steps between, fill automatically), exposure lock from frame 1 (stock manual exposure does it), Mac align + merge
  with a crop. A separate file marker per set helps the Mac tool group them.
- **Evidence:** strongest demand found: a Sony community thread calls it the most requested feature
  ([thread](https://community.sony.bg/t5/alpha-nex-interchangeable-lens-cameras/focus-stacking-bracketing-for-sony-s/td-p/3692208)),
  and a [DPReview thread](https://www.dpreview.com/forums/threads/automatic-focus-stacking-with-sony-it-can-be-done-software-inside.4314348/page-4) builds tethered workarounds.

### 4. Live Composite, star trails, interval composite
- **Cameras:** OM, Lumix (Live View Composite), Pentax (Interval Composite, Star Stream).
- **For the user:** only new bright things accumulate (stars, traffic, fireworks, light painting) without blowing out
  the background.
- **How:** OM ([steps](https://learning.omsystem.com/OM-3/zz_html_manual/en/taking_pictures_using_b_livecompo_25.html),
  [settings](https://learning.omsystem.com/OM-3/zz_html_manual/en/bulb_time_comp_settings_150.html)): per-frame 1/2-60 s
  (1/2, 1/1.6, 1/1.3, 1, 1.3, 1.6, 2, 2.5, 3.2, 4, 5, 6, 8, 10, 13, 15, 20, 25, 30, 40, 50, 60); first press takes the
  dark frame, second starts, third stops; screen updates after each frame; max 4/8/15/20/25/30 min, 1-6 h.
  Lumix [G9II](https://eww.pavc.panasonic.co.jp/dscoi/DC-G9M2/html/DC-G9M2_DVQP3010_eng/0054.html): 1/1.6-60 s per frame,
  ISO 100-1600 (50 ext.), shutter delay 8/4/2/1 s/Off, dark frame first, display shows histogram, frame time x count and
  elapsed time, stops at 3 h.
  Pentax [K-1](https://www.manualsdir.com/manuals/849476/ricoh-pentax-k-1.html?page=64): interval 2 s-24 h, mode
  Additive / Average / Bright, save the source frames on/off; Star Stream makes a movie with trails building up.
- **Here:** the camera saves a gapless-as-possible series; the Mac does lighten (plus average, additive and the
  build-up video). Overlay: frame count and elapsed time. To test: Long Exposure NR must be Off (it doubles each
  frame's time), and whether holding the capture command in continuous drive gives back-to-back frames. **No live
  composite preview on screen:** no in-camera compositing engine was found.
- **Evidence:** OM users use it for fireworks and lightning, a few times a year
  ([mu-43](https://www.mu-43.com/threads/computational-features.123413/)); Sony lacking it noted in an old
  [switcher comparison](http://www.ayton.id.au/wp02/?p=6972).

### 5. Waveform and luminance spot meter (vectorscope later)
- **Cameras:** Lumix, Sony A7 IV-era/FX (video signal monitor), cinema cameras, SmallHD.
- **For the user:** exposure read as numbers across the frame or at one point, especially for S-Log3.
- **How Lumix does it** ([G9II](https://eww.pavc.panasonic.co.jp/dscoi/DC-G9M2/html/DC-G9M2_DVQP3010_eng/0087.html)):
  WFM/Vector Scope = Wave / Vector / Off, movable; waveform 0 % = 8-bit 16, 100 % = 235, marks at 109, 100, 50, 0,
  -4 %, dotted lines every 10 %; vectorscope targets R, YL, G, MG, B, CY. Spot meter: movable point, -7 to 109 IRE;
  with V-Log it reads in stops, 0 stop = 42 IRE. Sony's monitor offers waveform, vectorscope or histogram
  ([help](https://helpguide.sony.net/ilc/2240/v1/en/contents/TP1000673432.html)).
- **Here:** needs L. Sample e.g. every 4th-8th pixel at 10 fps on the render hook and draw in one corner; spot = mean
  of a 16x16 box, shown as IRE and stops from S-Log3 grey (41 IRE). The S-Log3 numbers are mine; verify against a
  recorded clip. Vectorscope needs chroma, which the probe has not located.
- **Evidence:** Sony's late FW addition of waveform to FX3/FX30 was noted as overdue
  ([PetaPixel](https://petapixel.com/2024/01/17/sony-is-adding-multiple-new-features-to-the-fx30-fx3-and-fx6)).

### 6. Exposure-in-stops false colour (EL Zone style)
- **Cameras:** SmallHD PageOS, Sigma fp, some cinema monitors.
- **For the user:** each colour is a number of stops from 18 % grey, so "skin is +1" reads directly.
- **How** ([Newsshooter](https://www.newsshooter.com/2023/03/06/el-zone-exposure-system-how-does-it-work-and-how-do-you-use-it/),
  [FD Times](https://www.fdtimes.com/2021/04/25/el-zone-by-ed-lachman-asc/)): 15 zones, mostly 1 stop, with half stops
  around grey; grey stays neutral; white = 6 or more stops over, black = 6 or more under. Sigma path: False Color >
  Style > EL Zone ([FD Times](https://www.fdtimes.com/2023/02/07/sigma-fp-and-fp-l-cameras-get-el-zone)).
- **Here:** the pack's False Color already writes palettes; add one "Stops (S-Log3)" palette with a numbered legend.
  33 knots limit band precision near black. "EL Zone" is a third party's named system: use our own name and colours.
- **Evidence:** adopted by SmallHD ([ASC](https://theasc.com/article/smallhd-pageos-5-update-includes-el-zone/)) and Sigma.

### 7. Shutter angle
- **Cameras:** Sony FX3/FX30 (by firmware) and other newer Sonys, Lumix, cinema cameras.
- **For the user:** think in 180 degrees; after a frame-rate change the motion blur stays right.
- **How:** Sony [Shutter Mode = Angle](https://helpguide.sony.net/ilc/2530/v1/en/contents/241h_shutter_mode.html):
  5.6 to 360 degrees variable; fixed mode goes down to long "frames" (the page prints "64F"); in S/M only; angle and
  speed values stored separately. Lumix angle range 11-357 degrees.
- **Here:** overlay "180 deg" = 360 x fps / shutter denominator; a button sets the nearest stock speed to the chosen
  angle (45/90/172.8/180/270/360) and re-applies when the frame rate changes. Only the camera's 1/3-stop speeds, so
  angles are approximate (24p: 1/50 = 172.8 deg).
- **Evidence:** users got it through a Sony firmware update for FX3/FX30
  ([CineD](https://www.cined.com/sony-fx3-and-fx30-firmware-update-released-adds-shutter-angle-and-more/)).

### 8. Clip lights and goal posts
- **Cameras:** RED.
- **For the user:** one glance tells which colour channel or how much shadow is clipping.
- **How RED does it** ([guide](https://www.red.com/red-101/red-camera-exposure-tools)): three R/G/B dots light when a
  channel clips; two vertical bars beside the histogram show the share of pixels at the noise floor (left) and clipped
  (right); full bar = a quarter of the image; left up to about half is usually fine, right should stay near zero.
- **Here:** needs L; with luma only, build the two bars first (cheapest use of the probe result). These would read the
  processed picture, not raw, so say "video clip", not "sensor clip".
- **Evidence:** long-standing RED tool; no A7 III demand retrieved.

### 9. HDR sets and Mac merge
- **Cameras:** OM HDR; every system's bracketing plus software.
- **For the user:** one press covers a scene's whole range; Mac makes a 32-bit or tone-mapped result.
- **How / here:** stock already brackets to 9 frames, so the first deliverable is a Mac tool that groups bracket sets
  by EXIF and aligns and merges them (no camera risk, usable today). Later: a sequencer for wider sets, e.g. 5/7/9/11
  frames x 1/2/3 EV by stepping shutter speed, deghosting on the Mac.
- **Evidence:** the owner asked for HDR; Sony users list in-camera HDR/multiple-exposure apps as lost
  ([Fstoppers](https://fstoppers.com/originals/eight-things-stopping-sony-a7-iii-being-perfect-camera-278341)).

### 10. Live ND and noise stacking
- **Cameras:** OM (Live ND, Live GND).
- **For the user:** silky water or light smoothing without an ND filter; average of N frames also cuts noise.
- **How OM does it** ([Live ND](https://learning.omsystem.com/OM-3/zz_html_manual/en/live_nd_shooting_141.html)): ND2,
  4, 8, 16, 32, 64 (1-6 EV); fastest shutter 1/60, 1/30, 1/15, 1/8, 1/4, 1/2 s; ISO max 800; preview on/off.
  [Live GND](https://learning.omsystem.com/OM-3/zz_html_manual/en/live_gnd_shooting_142.html): GND2/4/8; Soft/Medium/
  Hard; front dial rotates 15 degrees, rear 1 degree, arrows move; fastest 1/16000, 1/8000, 1/4000; ISO max 3200.
- **Here:** series of 2-64 frames (base shutter x N = effective time), mean on the Mac. GND: draw the adjustable line
  on screen, shoot a 2-frame bracket, blend along that line on the Mac. Gaps between frames show as stutter in moving
  subjects; no in-camera preview.
- **Evidence:** the best-liked OM computational feature in what I found
  ([mu-43](https://www.mu-43.com/threads/computational-features.123413/), [Fstoppers](https://fstoppers.com/gear/how-find-and-use-advanced-computational-features-om-system-cameras-647098)); a
  critic notes real glass does it too.

### 11. Snap focus / focus recall (and hyperfocal aid)
- **Cameras:** Ricoh GR.
- **For the user:** one button jumps focus to a preset distance, so street shots and repeat positions need no AF.
- **How Ricoh does it:** Snap distances 1, 1.5, 2, 2.5, 5 m and infinity
  ([GR III spec sheet](https://www.cliftoncameras.co.uk/uploads/downloads/Product%20Specifications/Ricoh/Ricoh%20GR%20III%20HDF%20Full%20Spec.pdf));
  Full Press Snap: a fast full press shoots at the snap distance
  ([Ricoh](https://www.ricoh-imaging.co.jp/english/products/gr-3/feature/03.html)); depth scale follows aperture.
- **Here:** store 1-3 positions per lens and jump with C1/C2, using Sony's A/B store + exec with a short time, or focus
  steps read back against FOCUS_POS. The camera gives relative positions, not metres, so positions are taught by
  focusing, not typed. A hyperfocal calculator (focal length, aperture) can show "focus about X m".
- **Evidence:** GR users call it a standout feature
  ([thread](https://cameraderie.org/threads/snap-focus-not-just-for-street.8777/)).

### 12. Time-lapse exposure ramping ("holy grail")
- **Cameras:** none does it fully in camera among those checked; Sony's AE tracking is the stock partial answer.
- **For the user:** day-to-night lapses without flicker or exposure jumps.
- **How users do it:** manual exposure stepped in small increments, then smoothed in LRTimelapse
  ([forum](https://forum.lrtimelapse.com/Thread-sony-alpha-auto-ramping), [PetaPixel](https://petapixel.com/2018/08/02/how-to-shoot-and-edit-a-holy-grail-timelapse-at-sunset-or-sunrise)).
  Sony time-lapse movie on newer bodies: interval 1-60 s (1 s steps to 10, then 10 s steps), 24-60p
  ([ILCE-7CR](https://support.d-imaging.sony.co.jp/support/tutorial/ilc/ilce-7cr/en/15.php)).
- **Here:** mod runs the intervals, steps shutter then ISO by 1/3 stop on a schedule (sunset/sunrise, minutes chosen)
  or from the Mac's analysis; Mac deflickers and renders the movie. With L it could ramp from measured brightness.
- **Evidence:** a forum user says Sony's stock method works for cities but not for full day to Milky Way (same search).

### 13. Bulb/Time timer
- **Cameras:** OM (Bulb/Time timer, Live Time).
- **For the user:** press once, exposure ends by itself; big elapsed/remaining clock.
- **How OM does it:** limit 1/2/4/8/15/20/25/30 min; monitor brightness -7 to +7; Live Bulb/Time preview every
  0.5-60 s or Off ([settings](https://learning.omsystem.com/OM-3/zz_html_manual/en/bulb_time_comp_settings_150.html)).
- **Here:** Shot Lab draft (1-30 min). Add countdown, delayed start, repeat count. The Live Bulb preview itself is not
  possible (sensor stays exposing).
- **Evidence:** standard on many bodies; an old [comparison](http://www.ayton.id.au/wp02/?p=6972) names Live Time as missing on Sony.

### 14. Crop frame lines
- **Cameras:** Leica Q3 (35/50/75/90 frame lines on a 28 mm lens).
- **For the user:** compose for a tighter focal length or a later crop while seeing outside the frame.
- **How:** press to cycle; bright lines mark the crop; the saved file stays full
  ([PetaPixel](https://petapixel.com/2025/01/08/the-leica-q3-a-concise-review/), [Stuff](https://www.stuff.tv/review/leica-q3-review/)).
- **Here:** add to Cinema HUD guides: crop = lens focal length / chosen focal length (from lens data or a setting),
  stills and movie. The pack already has aspect and social guides, so only the focal-length lines are new.
- **Evidence:** liked in Leica reviews, some call the long crops a gimmick
  ([Macfilos](https://www.macfilos.com/2023/06/07/digital-zoom-part-ii-the-crop-to-zoom-debate-continues-as-leica-q3-adds-yet-another-telephoto-crop/)).

### 15. Handheld high-res
- **Cameras:** OM (tripod 80 MP and handheld 50 MP RAW, 20 MP sensor), Sony A7R IV/V pixel shift (needs sensor motion).
- **For the user:** more detail and less noise from a burst.
- **How OM does it** ([manual](https://learning.omsystem.com/OM-3/zz_html_manual/en/high_res_shot_140.html)): choose
  tripod or handheld, waiting time, flash charge time; IBIS off on tripod, auto handheld; falls back to one frame if
  merging fails.
- **Here:** shoot 8-16 frames from a series, super-resolve on the Mac (hand movement gives the sub-pixel offsets).
  Tripod pixel shift is not possible: no sensor-shift command found. Full-frame 24 MP gain will be modest.
- **Evidence:** weak: some OM users say they do not use it
  ([Fstoppers](https://fstoppers.com/gear/how-find-and-use-advanced-computational-features-om-system-cameras-647098)).

## Next in line (not in the top 15)

| Feature (camera) | What and how | Needs | Verdict and source |
|---|---|---|---|
| Ghost overlay / multiple exposure (Lumix Sheer Overlay, Pentax) | show a stored frame translucent for matching; merge Additive/Average/Bright | L O M | good second-wave use of L; [Panasonic](https://panasonic.com/ca/consumer/cameras-camcorders/compact-system-cameras-learn/photo-gallery-by-photographers/lumix-s5ii-special-features/all-onboard-workflow.html) |
| Star focus help (OM Starry Sky AF, Pentax Astrophoto Assist) | OM: priority Accuracy/Speed; AF on half press, AF-ON hold or start/stop; release priority on/off. Here: star-size number + focus steps | L O C | niche, valuable; [OM](https://learning.omsystem.com/OM-3/zz_html_manual/en/starry_sky_af_setting_51.html) |
| Night display (Nikon Warm Display Colors) | Mode 1 shooting+menu+playback, Mode 2 menus only; brightness adjust | T | cheap with the panel tables; OSD/EVF unaffected; [Nikon](https://onlinemanual.nikonimglib.com/z70/en/csmd_warm_display_colors_257.html) |
| AF limiter (OM) | Off / On1-3, each a near-far range 0.0-999.9 m; release priority | C | 0x7716 / 0x652a accepted but no reader found; [OM](https://learning.omsystem.com/OM-3/zz_html_manual/en/af_limiter_61.html) |
| Red REC frame, frame markers (Lumix) | 2.39 to 9:16 + custom, colour, mask 25-100 % | O | pack has frame and guides; only an outside-mask opacity option is new |
| Anamorphic desqueeze (Sigma, FX3) | 1.33x-2x on monitor | layout patch | pack did it for Open Gate; general modes need work; [EOSHD wishlist](https://www.eoshd.com/?p=32568) |
| Frame grab from a burst / Post Focus (Lumix) | 4K 30 fps burst while focus sweeps, tap the sharp area, auto or range merge; pre-burst 0.5/1/1.5 s on newer bodies | C M | record a clip while pulling focus (feature 1), extract on Mac; low still resolution; [Panasonic](https://help.na.panasonic.com/answers/how-to-use-the-post-focus-focus-stacking-feature/) |
| Cinemagraph, director's viewfinder (Sigma fp) | pick still frame from a clip, paint motion, export GIF; simulate cine-camera framing | M / O | Mac or frame lines only; [Sigma](https://blog.sigmaphoto.com/2020/creating-cinemagraphs-in-camera-with-the-sigma-fp/) |
| Keystone / fisheye (OM) | front dial horizontal, rear vertical; arrows move crop | M (O) | correct on Mac; no in-camera warp found; [OM](https://learning.omsystem.com/OM-3/zz_html_manual/en/keystone_comp_148.html) |
| Focus map (Sony A7 IV) | warm dots in front of, cool behind the focus zone; none in focus | phase-detect data | much praised, but no depth data available to us; [Sony](https://helpguide.sony.net/ilc/2630/v1/en/contents/focus_map.html) |

## Not worth chasing (needs sensor or processor changes, or data we lack)

- **Stills Pro Capture / pre-release** (OM ProCap up to 20 fps, SH1 120, SH2 50, 70 pre-frames,
  [manual](https://learning.omsystem.com/OM-3/zz_html_manual/en/pro_capture_shooting_115.html); Nikon post-release 1/2/3 s/Max,
  [manual](https://onlinemanual.nikonimglib.com/z70/en/csmd_pre-release_capture_options_248.html)): wildlife shooters want it,
  but it needs a full-size frame ring buffer. Movie pre-record: firmware has "cacherec" states but logs that it is not
  implemented.
- **Breathing compensation:** needs per-lens tables and a live rescale in the processor.
- **Astrotracer** (Pentax, up to 5 min): needs control of the sensor stabiliser; no command found.
- **Synchro scan** (Lumix, fine shutter values against flicker): needs shutter values outside Sony's table; not
  researched in firmware.
- **Tripod pixel shift, 10-bit/60p-type modes, internal RAW:** hardware or sensor modes.
- Camera-made composites saved on the card (focus stack, ND, composite): no engine found; all merging is on the Mac.

## Suggested build order

1. Cheap and independent of the three unknowns: stops palette (6), own LUTs (2), shutter angle (7), crop lines (14),
   Mac merge tools for existing brackets and series (9, 10, 15).
2. Settle unknown 2 (one raw dump), then waveform, spot, clip bars.
3. Settle unknown 1 (spinal reflex off), which unlocks 3, 4, 9, 10, 12, 13.
4. Camera test of focus commands (unknown 3): 1, 3, 11.

## Top 15, one line each

1. Focus transition: store A/B (and a third point), timed pull, start on REC with delay.
2. Own .cube LUT: convert your Resolve look on the Mac and load it as a Film Sims slot with intensity.
3. Focus stacking: focus near, focus far, camera fills the steps; Mac merges.
4. Live Composite / star trails: automatic back-to-back series, lighten-merged on the Mac.
5. Waveform and spot meter: IRE and stops drawn over live view, once the pixel format is known.
6. Stops false colour: one extra False Color palette counting stops from grey, with legend.
7. Shutter angle: show the angle and set the nearest 180 degrees with one button.
8. Clip bars: RED-style shadow and highlight goal posts.
9. HDR: Mac merge of stock brackets now, longer automatic sets later.
10. Live ND: 2-64 frame series averaged on the Mac, with an on-screen GND line.
11. Snap focus: jump to 1-3 taught focus positions from a custom button.
12. Time-lapse ramping: intervals with scheduled 1/3-stop exposure changes, Mac deflicker.
13. Bulb timer: 1-30 min with countdown, delay and repeat.
14. Crop frame lines: 35/50/75 mm boxes for the mounted lens.
15. Handheld high-res: 8-16 frame series super-resolved on the Mac.
