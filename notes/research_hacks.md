# Camera-hack research for the A7 III mods (23 Dec 2026)

Web research only. Nothing below was built or run. "Needs" key: **O** overlay, **E** buttons / eye sensor / camera events,
**C** camera commands, **M** photo series + Mac, **P** image-processor or live-view access we do not have yet.

Gaps in the research:
- Reddit could not be searched (every query to the archive tool errored; reddit.com is
  blocked to web search). Owner wishes come from GitHub issues, forums and review sites.
- magiclantern.fm and its wiki refused fetches (403), and the CHDK wiki did too (402). Magic Lantern options below are
  read from the menu strings in its source (GPL-2.0, reference only, nothing copied):
  https://github.com/reticulatedpines/magiclantern_simplified (`src/shoot.c`, `focus.c`, `zebra.c`, `tweaks.c`, `modules/`).
- CHDK is GPL-2.0-or-later. Film Sims 3D and Recipe Lab in our pack are GPL-3.0. Do not copy GPL code into the MIT mods.

## What this camera already has (do not rebuild)
Interval shooting (firmware 3.0, shutter capped at 30 s), exposure bracketing, silent shutter, zebras, focus peaking,
histogram, level, DRO / Auto HDR (JPEG). From general knowledge of the body, not re-checked today: audio level display.
The pack adds false colour, frame guides, Open Gate, 4:2:2 high bitrate, looks and recipes.

## Constraints that shape every idea (from NOTES_FULL.md, virtual camera only)
- A software button press takes no photo (the shutter is wired to the camera core). The mod must switch that wire off and
  send Sony's own lock / start / unlock / stop commands. Recipe recorded; the code version is not written yet.
- Focus steps are refused in AF modes; MF hold is needed and a lens AF/MF switch must be on AF. That the lens moves is unproven.
- We cannot read live-view pixels yet (`src/lv_probe` is a read-only probe for that). Anything that "looks at the
  picture" is **P**.
- The loader takes 12 mods and the pack is full, so the shooting tools belong in one mod (Shot Lab).

## Ranked top 15: worth building for this camera
Ranked by (evidence of demand) x (fits what we can already do).

### 1. Focus bracketing (focus stacking)
- Project: Magic Lantern (ML), CHDK, Samsung NX-KS2, OpenMemories FocusBracket, Sony Bracket Pro, newer Sonys, OM.
- What: one press takes a series with the focus moved between shots; the Mac merges them into one deep-focus picture.
- How others do it: ML: shots in front 0-100, shots behind 0-100, focus steps per picture, step size, step delay, wait for
  "focus done", order normal / reverse, trigger by PLAY or by taking a picture, "copy range from rack focus", flash delay
  0-10 s, MENU aborts. NX500: set Near, set Far, press Stack. Sony's newer bodies: step width 1-10, up to 299 shots.
- Needs: E, C (focus step + shutter), O, M.
- Evidence: "Sony, I'm done waiting" threads; a user ready to switch brands over it; all of the above projects built it.
- Links: https://www.dpreview.com/forums/thread/4377032 ,
  https://community.sony.co.uk/t5/alpha-nex-interchangeable-lens-cameras/focus-stacking-bracketing-for-sony-s/td-p/3692208 ,
  https://github.com/obs1dium/FocusBracket , https://github.com/ottokiksmaler/nx500_nx1_modding ,
  https://helpguide.sony.net/ilc/2420/v1/en/contents/211h_focus_bracket.html

### 2. Long-exposure timer and intervalometer past 30 s
- Project: ML (bulb timer, intervalometer), Sony newer bodies (BULB timer), CHDK overrides.
- What: timed exposures of any length, one or repeated, without a wired remote.
- How: ML bulb timer up to 8 h, started by holding half-press 1 s, screen off / unchanged / last picture during exposure.
  ML intervalometer: interval, start trigger (leave menu / half-press / take a picture), start after X, stop after X shots
  (max 5000). Sony's newer BULB timer: 2-900 s in 1 s steps. Add LCD-off and a countdown.
- Needs: E, C (shutter start/stop), O.
- Evidence: open request in the loader's upstream repo for >30 s interval shooting on the A7 III; a forum user wants
  2-5 min exposures to stop buying remotes.
- Links: https://github.com/ivica00/bionz-x-research/issues/1251 ,
  https://www.alphashooters.com/community/threads/external-intervalometer-for-a7iii.1973/latest ,
  https://helpguide.sony.net/ilc/2530/v1/en/contents/211h_bulb_timer.html

### 3. Smooth water / virtual ND / noise stack
- Project: Sony Smooth Reflection; OM Live ND; Sony MFNR.
- What: many short shots averaged give a long-exposure look and much less noise.
- How: Smooth Reflection themes Night Reflection, Water Flow, Silent, Smoke Haze, Monotone (B&W, sepia, warm, cool, green),
  Custom; "Smoothing" sets the shot count; about 1 s between frames; the shutter again or MENU ends early and still saves.
  OM Live ND: ND2 to ND64 (ND128 on OM-1 II).
- Needs: C, E, O (preset count, progress), M (mean). Frames have gaps, so fast light or motion can show steps.
- Evidence: named first among apps owners want back; a whole Sony Alpha Rumors article asks for it; user asked for Olympus-type
  features. Handheld super-resolution is the same series with alignment on the Mac.
- Links: https://www.sonyalpharumors.com/first-playmemories-app-sony-bring-back-potential-camera-photo-stacking/ ,
  https://dpreview.com/forums/thread/4258603 , https://archive.org/details/sony-playmemories-camera-apps ,
  https://learning.omsystem.com/OM-3/zz_html_manual/en/live_nd_shooting_141.html

### 4. Light trails, star trails, Live Composite
- Project: Sony Light Trail and Star Trail; OM Live Composite.
- What: keeps only new or brighter light, so trails build without the background blowing out.
- How: Light Trail: S or M, set shutter, press to start and again to stop (or hold), max 30 min / 1 h / 3 h / 6 h, live
  composite on screen. Star Trail: themes Bright Night, Dark Night, Custom (3 s or longer advised), number of shots, "Streaks"
  trail length, test shot, output 1080p or 720p MJPEG movie at 30p / 24p. OM: base exposure 1/2 s to 60 s.
- Needs: C, E, O, M (maximum/lighten). A live composite preview on camera would be P.
- Evidence: user's request for Olympus features; two Sony apps existed for it; astro forum requests (see 2).
- Links: https://archive.org/details/sony-playmemories-camera-apps ,
  https://fstoppers.com/gear/what-om-systems-live-view-live-composite-and-live-nd-and-how-use-them-668545

### 5. Wider HDR bracket, sky/ground pair
- Project: ML Advanced Bracket, CHDK, Sony Sky HDR and Digital Filter, Bracket Pro, OM HDR.
- What: more frames and bigger steps than stock, or two or three exposures with their own settings, merged later.
- How: ML: frames auto or 2-12, chosen EV step, order 0/-/-- , 0/-/+/--/++ or 0/+/++, 2 s delay, can also use ISO, or
  bracket flash or aperture; writes Enfuse scripts. Sky HDR: theme Blue Sky / Sunset / Graduated ND / Custom 1-2, set land,
  then sky (own shutter, aperture, ISO, WB), boundary position, angle and softness, one press fires both. Digital Filter:
  2 or 3 areas, adds Reverse GND and Color Stripe. Bracket Pro: 3 frames by aperture (up to 3 steps, 1/3 EV) or shutter
  (up to 5 steps, 1/3 EV), or flash on/off pair.
- Needs: C (shutter/ISO/WB changes + shutter), O, M.
- Evidence: user asked for HDR; Sony shipped three apps; ML users cite HDR bracketing.
- Links: https://archive.org/details/sony-playmemories-camera-apps , https://en.wikipedia.org/wiki/Magic_Lantern_(firmware)

### 6. Touchless shutter (wave at the viewfinder)
- Project: Sony Touchless Shutter; ML LCD-sensor remote (OFF / Near / Away / Wave).
- What: hand over the eye sensor takes the picture, so no shake and no remote.
- How: Sony: finder/monitor on Auto; wave = shot; in bulb, once to start and once to end; also offered in Light Trail and
  Digital Filter. Use it as the start/stop trigger for 1-5.
- Needs: E (eye sensor), C. The sensor also switches LCD/EVF, which the mod must tolerate.
- Evidence: two separate projects; cheap once shutter commands work.
- Links: https://archive.org/details/sony-playmemories-camera-apps

### 7. Rack focus / focus pull A to B
- Project: ML Rack Focus and Follow Focus; CHDK; Sony's own dormant Shot Transition engine in our firmware.
- What: save two focus points and glide between them during a clip.
- How: ML: focus with arrow keys (or LCD sensor), MENU while recording saves a point, SET runs the pull, PLAY also starts
  recording, start delay 0-60 s, step size and delay, direction swap. Ours: store A / B, duration, run / pause / resume
  commands already accepted in the emulator.
- Needs: C, E, O. Unproven that it moves a lens or works while recording (blocked in S&Q).
- Evidence: core ML video feature; user shoots video.
- Links: https://en.wikipedia.org/wiki/Magic_Lantern_(firmware)

### 8. Day-to-night time-lapse (bulb ramping)
- Project: ML bulb ramping and advanced intervalometer; Sony Time-lapse app.
- What: exposure follows the changing light over hours without flicker.
- How: Sony themes Cloudy Sky, Night Sky, Night Scene, Sunset, Sunrise, Miniature, Standard, Custom; interval, shots (max
  990), AE locked or Tracking high / mid / low, "interval priority"; still images and/or movie. Angle Shift adds pan, tilt,
  zoom afterwards. ML keyframes: time, shutter, aperture, ISO, WB, focus, interval, bulb length; post-deflicker writes
  Adobe XMP sidecars from a median brightness.
- Needs: C, O, M (deflicker on Mac). Automatic ramping needs a brightness reading (Sony's meter or histogram value, not yet
  found) or keyframes by clock time, which work today in principle.
- Evidence: Time-lapse was among the most missed apps until Sony added plain interval shooting; AE ramping past 30 s is still absent.
- Links: https://dpreview.com/forums/thread/4258603 , https://archive.org/details/sony-playmemories-camera-apps

### 9. One-button setting toggles and presets
- Project: ML Expo. Presets, arrow-key shortcuts; NX-KS2 key scripts and profiles.
- What: one press flips between two exposure/WB sets (or drive modes), no menu.
- How: ML presets hold ISO, shutter, aperture, Kelvin; arrow shortcut sets: audio gain, ISO/Kelvin, shutter/aperture, LCD
  brightness/saturation. ML "Pics at once" 1-9.
- Needs: E, C, O. Whether a mod can stop Sony from also acting on the key is unchecked.
- Evidence: A7 III owner article asks for single-press toggles and quick drive-mode switching.
- Links: https://fstoppers.com/originals/eight-things-stopping-sony-a7-iii-being-perfect-camera-278341

### 10. Video setting guard: shutter angle and wrong-setting warnings
- Project: ML warnings, Shutter Lock, REC/STBY notify.
- What: shows the shutter as degrees and warns before REC if something is off.
- How: ML warnings for mode dial, quality, WB, AF/MF, via LED / popup / beep; REC notify as red cross-out or text; lock
  shutter in movie mode. Ours: 180-degree check for the current frame rate, WB not Auto, S-Log3 profile, card, mode.
- Needs: O, E, reading settings (and C to fix them with one press).
- Evidence: ML feature; the user shoots S-Log3 video. No A7 III thread found asking for it (weak demand evidence).

### 11. Frame guides, plus the stuck red REC frame
- Project: ML cropmarks (user-drawn bitmaps, photo / play modes), FujiMod aspect guides; our Cinema HUD.
- What: more guides (2.39, 2:1, thirds, safe areas, custom) and no red frame left after REC stops.
- How: add choices to Cinema HUD; issue #12 gives the cause and a camera-tested one-byte repaint fix.
- Needs: O, E.
- Evidence: open issue #12; ML cropmarks are standard video kit.
- Links: https://github.com/abetllacer/a7iii-mods-private/issues/12

### 12. Focus distance, depth of field, hyperfocal, one-press infinity
- Project: ML DOF info, CHDK DOF calculator, dof-math (PMCA).
- What: shows near / far sharp limits and jumps to infinity or hyperfocal.
- How: ML: circle of confusion (29 um full frame), simple or diffraction-aware formula, shown above focus distance. Sony has a
  focus-to-infinity command (accepted in the emulator).
- Needs: O, C, lens position. Position reads as a raw number; metres need per-lens calibration or a distance field not yet found.
- Evidence: three projects built it; Star Trail's guide says turning the ring to the end does not give infinity.
- Links: https://github.com/Bostwickenator/dof-math

### 13. 4K HDMI with shooting info and face tracking
- Project: contributor mod in our pack's repo (issue #13), GPL-3.0.
- What: external monitor keeps info and face tracking while recording XAVC S 4K 24p.
- How: one switch; 3 byte patches with stock check; leave HDMI Info. Display Off. Limits: 4:3 info area, face box may sit
  offset, AF while recording and heat not measured, only 24p and one monitor tested.
- Needs: P (library patches, already written by others). Needs a free mod slot.
- Evidence: camera-tested by its author; maintainer welcomed it.
- Links: https://github.com/abetllacer/a7iii-mods-private/issues/13

### 14. Battery reading for third-party NP-FZ100, AF frame colour
- Project: issue #5; Panasonic PTool and Nikon Hacker "third-party battery" patches.
- What: a usable battery number with clone cells; a coloured AF box.
- How: read voltage or level and print it; recolouring Sony's own box is probably a P-level patch.
- Needs: O, reading power data; P for the frame colour. Feasibility unchecked (another project lists battery telemetry as a topic).
- Evidence: issue #5, maintainer interested.
- Links: https://github.com/abetllacer/a7iii-mods-private/issues/5 , https://github.com/ivica00/bionz-x-research/issues/1549

### 15. Waveform, numeric spot meter (and later picture-based triggers)
- Project: ML, CHDK.
- What: brightness graph or a number for a small spot; with pixel access also motion detect, trap focus, vectorscope.
- How: ML waveform small / large / full; spot meter percent, 0-255, RGB or raw EV, centre or focus box; vectorscope with 2x /
  4x scaling for flat profiles.
- Needs: P (live-view pixel read, the lv_probe question). False Color already covers part of this.
- Evidence: video-monitoring staples in ML; no A7 III request found.

## The rest of what was surveyed

### Magic Lantern, other features
| Feature | How it works, options | Needs / verdict |
|---|---|---|
| Trap focus | MF only; fires when the subject comes into focus; hold-AF or continuous; 1-10 shots | Needs a focus-confirm signal in MF: none known. P |
| Motion detect | exposure change / frame difference / "steady hands"; level 0-30; area S/M/L; delay 0-1 s; 1-9 shots | P |
| Audio remote | clap triggers when sound rises X dB over average | needs audio level access; unchecked |
| Dual ISO | alternate ISO every two sensor lines, up to about 3 EV more range, half resolution in highlights/shadows | sensor register work; not for us |
| HDR video | alternate ISO between frames; flickers | P; not for us |
| Auto ETTR | exposes to the right; slowest shutter, highlight ignore, SNR limits | needs histogram data; then C |
| Magic zoom | zoom box while recording; half-press / focus ring / always; small to full; 1:1-4:1; corner or focus box; split-screen confirm | P (Sony's punch-in is not available in REC; unchecked) |
| Focus peaking styles | strong/balanced/fine bias, 1st/2nd derivative, blinking/fine/alpha, 8 colours, grayscale image | Sony has peaking; custom styles are P |
| Zebras | under and over thresholds, per-channel RGB or RAW, hide while recording | Sony has zebras; raw zebras P |
| False colour | Marshall, SmallHD, 50-55 %, 67-72 %, banding, greenscreen palettes | already in pack |
| Ghost image | overlay a saved frame to line up shots | P or needs decoding a JPEG; useful for stop motion |
| Silent pictures, slit-scan | saves live-view frames as DNG/MLV | Sony has silent shutter; P |
| Audio meters and controls | on-screen meters, gain keys, headphone monitor | Sony shows levels |
| Level indicator | 0.5 degree steps | Sony has one |
| Anamorphic / defish preview | stretch 1.25-2:1 | pack's LV desqueeze is not working; P |
| Bulb ND | hold SET: bulb time computed from ND strength, can measure the ND | cheap add-on to item 2 (C, O). Good small extra |
| Flash/no-flash, MLU tricks, AF micro-adjust | | little use here (mirrorless) |
| Movie tweaks | time limit, auto-restart REC, half-press starts REC, gradual exposure 1 EV per 8-512 frames | restart/half-press REC possible with E+C; limit see Tweak |
| Power saving, clock, temperature, scripting (Lua) | dim/off timers, keep-alive | LCD dimming timer useful for long series |

What ML users call essential (forum snippets, small sample): intervalometer, focus peaking and magic zoom, Dual ISO,
exposure bracketing, bulb timer, motion detect.
https://www.cambridgeincolour.com/forums/post314254-25.htm , https://www.talkphotography.co.uk/threads/magic-lantern.498752/ ,
https://www.canonrumors.com/forum/posts/508438/

### CHDK, Nikon, Fujifilm, Panasonic, Samsung
- **CHDK**: raw files, USB-cable remote (also multi-camera sync), motion/lightning trigger, fast burst, Tv/Av/ISO/focus
  bracketing, shutter from 64 s to 1/10,000 s and beyond, edge overlay (lining up stop motion), zebras, DOF calculator, custom
  OSD, Lua/uBASIC scripts. https://en.wikipedia.org/wiki/CHDK
- **Nikon Hacker**: removes recording time limit, video to about 54-64 Mbps, manual control in live view, clean HDMI and LCD,
  lossless NEF choice, third-party batteries, "star eater" removal.
  https://petapixel.com/2013/04/09/nikon-hack-removes-the-recording-time-limit-on-d3100-d5100-and-d7000 ,
  https://simeonpilgrim.com/blog/2012/11/22/nikon-patch-1-7
- **Fujifilm**: fujihack (USB debugger, record-limit and button-remap patches); FujiMod for X70 (F-Log, HDMI shooting view,
  anamorphic desqueeze 1.25-2.0x, film recipes, aspect ratios, highlight metering). Fujifilm warns on warranty.
  https://github.com/fujihack/fujihack , https://www.fujirumors.com/?p=145703
- **Panasonic GH1/GH2 (PTool)**: higher bitrates (GH2 about 42 Mbps AVCHD, MJPEG about 100), true 24p, no 30-min limit,
  PAL/NTSC and language switch, third-party batteries. https://www.eoshd.com/news/panasonic-gh2-hack-ptools-released/
  Panasonic's own Post Focus: 30 fps 4K burst across up to 49 areas, pick or stack later.
  https://help.na.panasonic.com/answers/how-to-use-the-post-focus-focus-stacking-feature/
- **Samsung NX-KS2**: on-screen menu, shortcut scripts, time-lapse and batch, bitrate/resolution mods, silent shutter, focus
  stacking, profiles, no 30-min limit. https://github.com/ottokiksmaler/nx500_nx1_modding
- **OM Pro Capture**: buffers while half-pressed (up to 70 frames on OM-1 per a quick-start guide). On the A7 III the
  firmware hints that record caching is "not implement", so likely P or impossible.

### Remaining Sony PlayMemories apps
All sales ended (2023) and downloads closed (August 2025). The A7 III never supported apps.
Manual text read from https://archive.org/details/sony-playmemories-camera-apps
| App | What it did | For us |
|---|---|---|
| Multiple Exposure | themes Manual, Easy Silhouette, Sky, Texture, Rotate, Mirror, Soft Filter; blends Add, Weighted Average (adjustable), Lighten, Darken, Screen, Multiply; keep first frame and reshoot seconds | M; a first-shot ghost on screen would be P |
| Motion Shot | burst, detect the moving subject, layer it into one still; fade in/out, layer order, start/end frame, frame count, compensation; up to 100 saved sets | series + M; easy |
| Light Painting | 3 steps: base shot, painted shot within a set paint time, difference extracted; then superimpose on new photos; self-timer 2/10 s | series + M |
| Light Shaft | adds Ray, Star, Flare or Beam light; position, direction, length; saves both | M only, skip |
| Lens Compensation | manual shading, chromatic aberration, distortion per lens profile, import/export, writes lens EXIF | Lightroom/Resolve do it; EXIF for manual lenses could be M |
| Liveview Grading | movie looks (Clear, Vivid, Monochrome, Bold, Coast Side Light, Misty Blue, Velvety Dew, Extreme 180, Surf Trip, Big Air, Snow Tricks...), adjustable | covered by Film Sims / recipes |
| Others | Smart Remote, Portrait Lighting, Picture Effect+, Photo Retouch, My Best Portrait, Stop Motion+, Sound Photo, Catch Light, Cinematic Photo, ID Photo | low value; stop motion is interval + M |

Still missed, by evidence: time-lapse (AE tracking), Smooth Reflection, multiple exposure, and the recording-limit removal.

### OpenMemories and PMCA on 2018+ bodies
- Tweak: removes 30-min limit, unlocks languages and PAL/NTSC, removes the NTSC warning, protection toggle, telnet/adb on
  app cameras. The A7 III cannot install apps ("This device does not support apps"), but users report the Tweak's limit and
  language options working through PMCA-RE service mode, including 4.04; others get "No tweaks available". The official
  camera list stops at 2016 models.
  https://github.com/ma1co/Sony-PMCA-RE/issues/724 , /issues/349 , /issues/598 , https://github.com/ma1co/OpenMemories-Tweak
- It **writes the camera's stored settings**, which breaks our RAM-only rule. Do not build it into the mods; it is the
  user's own decision.
- Other PMCA apps (FocusBracket, BetterManual, TimeLapse, uploaders) do not run on this body.
  https://github.com/ma1co/OpenMemories-AppList

### What A7 III owners ask for or complain about
| Wish | Where | Can we? |
|---|---|---|
| Focus bracketing | forums (see 1) | yes, item 1 |
| Exposures over 30 s in interval shooting; bulb timer | upstream #1251, forum | yes, item 2 |
| Apps back (time-lapse, multiple exposure, smooth reflection) | Fstoppers, DPReview | items 3, 4, 8 |
| Single-press toggles, quick drive mode | Fstoppers | item 9 |
| 30-min limit | DPReview, PMCA issues | exists via Tweak (writes settings) |
| AF frame colour, clone-battery level | issue #5 | item 14 |
| 4K HDMI info + face | issue #13 | item 13 |
| 10-bit, open gate, more video looks | pack README, hack index | pack (sensor data stays 8-bit) |
| Menu, touch menus, screen/EVF, silent 1/32000, slow card format | reviews | touch menu partly in pack; rest no |
| Fewer restarts, reload after battery pull without a laptop | issue #2 | stability work; SD boot writes the camera, not for us |

https://fstoppers.com/originals/eight-things-stopping-sony-a7-iii-being-perfect-camera-278341 ,
https://www.dpreview.com/forums/threads/unlimited-recording-on-a7iii-and-a7r3-request.4401466/ ,
https://camerafirmwarehacks.com/sony/a7-iii

### The pack repo's issues (read 23 Dec; nothing from comments was run)
The maintainer warns of a comment pushing a malicious PowerShell command (domain syslog[.]sbs).
- #13 open: HDMI mod contribution (item 13).
- #12 open: Cinema HUD red frame stays after REC stops; reporter's fix is camera-tested; blink-off case untested.
- #11 open: missing sources on main, hard-coded build paths, no root licence (not a camera bug).
- #10 open: Open Gate banding and black strip after power OFF/ON; reporter says v2 (22 Dec) fixes it. The user runs the 20 Dec pack.
- #8 open: question; 6K cannot record stock 8-bit 4:2:0 (it forces 4:2:2 10-bit, about 109 Mbps).
- #7 open: loader reports SUCCESS but no MODS tab on an Asia-region body; receipt-read bug confirmed, cause of failure unknown.
- #5 open: feature request (item 14).
- Closed but not clearly solved: #4 (restart with Film Sims 3D + Arri + Recipe Lab; later Film Sims + Cinema HUD), #2
  (restarts, maintainer says some remain), #3 (ERR 25 can return on one decayed memory word).

## Top 15, short
1. Focus bracketing (C, E, M)
2. Bulb timer and intervalometer past 30 s (C, E, O)
3. Smooth water / virtual ND / noise stack series (C, M)
4. Light and star trails / Live Composite series (C, M)
5. Wider HDR bracket and sky/ground pair (C, M)
6. Eye-sensor touchless shutter (E, C)
7. Rack focus A to B (C, O; lens movement unproven)
8. Day-to-night time-lapse ramping (C, M; brightness reading not found)
9. One-button setting toggles and presets (E, C)
10. Shutter angle and wrong-setting warnings (O, E)
11. More frame guides and the red-frame fix (O)
12. Depth of field, hyperfocal, infinity (O, C; needs calibration)
13. 4K HDMI info + face, issue #13 (P, already written)
14. Third-party battery level, AF frame colour (O / P, unchecked)
15. Waveform and spot meter, later motion/trap triggers (P)

## Open bugs from the issues
- #12 red REC frame stays on the LCD (fix proposed and camera-tested, not yet in a release).
- #10 Open Gate banding after power cycle (fixed in v2 per reporter; still open).
- #7 loader never starts on one Asia-region body (cause unknown; receipt bug fix promised).
- #4, #2, #3 closed, but restarts with Film Sims 3D and a possible ERR 25 are not shown to be gone.
