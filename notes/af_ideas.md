# Autofocus on the A7 III: how it works and what could be made better (fw 4.04)
29 Dec 2026. Exploration only: no mod built or changed, nothing run on the real camera.
**READ** = seen in the firmware code (address). **RAN** = Sony's own code run in a simulator on the Mac, without a real lens. **GUESS** = my inference. Only a camera log can prove that something works on the camera.

## Short answer
- **There is a lot to gain, mostly in video.** Many "missing" features are in the code already and only lack a menu entry.
- **Best five:** (1) own hold time and pull speed in video, (2) focus limits near and far, (3) a focus map, (4) own hold times for AF-C photos, (5) focus that keeps working in bursts from F13 to F22.
- **Build first: number 1.** Its first step is one byte in RAM. It switches on a "Locked on" setting that Sony left in the video code but not in the menu.
- **Focus breathing:** on the Mac afterwards yes, live in the camera maybe. With your Tamron it brings little: it breathes 3 % at 75 mm and 0.4 % at 28 mm.
- **Animals in video:** maybe, but the most work of all. **Birds, insects, cars:** no.

## 1. How autofocus works in this camera
### Video
1. **Look.** With every live picture the camera starts its finders: faces (up to 8), the eyes of the main face, and one chosen object. Or animals instead of people, never both.
2. **Aim.** One function (0x638429a0) draws the possible focus windows: the focus area, the face, the tracked object. In video the face window moves onto the eyes when the face is at least 7.5 % of the picture wide.
3. **Choose.** Video has its own chooser (0x63d12f9c): the face with its eyes first, the tracked object as backup when the face is gone. READ. One switch on that path is not settled; the byte 0x642c3e2e shows the choice on the camera (6 = face, 7 = object).
4. **Measure.** Up to 693 phase points say how far off the focus is. While the camera holds a subject it only looks at points close to it in depth.
5. **Follow.** While it holds the subject, focus goes straight to the newest measurement, in about 0.1 to 0.2 s. The speed setting does nothing here. There is **no prediction** in video: focus is always late by the age of the measurement (READ, RAN).
6. **Let go.** The hold ends at once when another face or object is chosen. When the face is lost, focus stays as long as something at that distance can still be measured (hair, shoulders), and after that 0.3 s (Responsive) or 0.8 s (Standard) longer. RAN. Then the nearest thing wins, or the background if nothing else is there.
7. **Pull.** Only after letting go does focus glide to the new target. This is where AF Drive Speed works.
8. **Hunt.** With no usable measurement the camera falls back to contrast AF, and that is the visible pumping: subject lost, very dark, aperture above about F12.

| Speed step in the code | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|
| Half way / 90 % of a pull (RAN, s) | 1.6 / 5.3 | 1.3 / 4.1 | 0.9 / 2.9 | 0.5 / 1.5 | 0.29 / 0.80 | 0.21 / 0.53 | 0.14 / 0.29 |
| In the menu | Slow | | | | Normal | | Fast |

Your own clips fit this: 9 quick moves in 30 s of C0002.MP4 are "follow", the three slow ones are pulls at the Normal step (file read only; the setting used that day is not known).

### Photos
- **AF-S:** a phase measurement brings the lens near the subject, then a short contrast scan finds the peak. That scan is the small back-and-forth you see. While searching, the camera asks for an aperture of F5.7, in some steps F8 (RAN).
- **AF-C:** phase only, no scan, measured with every live picture. Order of choice: face, eyes, tracked object, focus area. READ
- **Photos do predict.** AF-C puts a straight line through up to 16 past measurements (650 ms) and aims at the moment of the next exposure, also between burst frames. READ
- **Bursts:** every photo gives a new measurement. From F13 on it is thrown away, and focus stays where the first photo had it. RAN

| AF-C sensitivity in the menu | 1 Locked on | 2 | 3 Standard | 4 | 5 Responsive |
|---|---|---|---|---|---|
| Keeps the old distance when the subject is gone (s) | 2.0 | 0.8 | 0.4 | 0.2 | 0.1 |
| Ignores something nearer for (s) | 5.0 | 2.0 | 0.8 | 0.3 | 0.1 |

## 2. Newer cameras beside this one
The body to compare with is the **A7C (2020)**: by reviews it has [the same processor as the A7 III](https://www.dpreview.com/reviews/sony-a7c-review), and it still got most of what is missing here. So those things look like software, not hardware (my conclusion, not Sony's).

| On newer cameras | Here today | Possible here? |
|---|---|---|
| 7 pull speeds, 5 sensitivity steps in video ([A7C](https://sony.mediaroom.com/2020-09-14-Sony-Electronics-Introduces-Alpha-7C-Camera-and-Zoom-Lens-the-Worlds-Smallest-and-Lightest-i-Full-frame-Camera-System)) | menu offers 3 and 2; the code already has all 7 and 5 | **yes**, idea 1 |
| Limit the focus range in the body ([Nikon Z8](https://onlinemanual.nikonimglib.com/z8/en/csma_focus_limiter_setting_219.html); Sony's [a99 II](https://helpguide.sony.net/ilc/1630/v1/en/contents/TP0001261832.html), photos only) | no | **yes, also in video**, idea 2 |
| Focus map ([A7 IV](https://alphauniverse.com/stories/sony-announces-33-megapixel-alpha-7-iv-fullframe-camera/)) | no | **yes**, idea 3 |
| AF Assist: turn the ring to take over (A7 IV) | no | maybe, idea 6 |
| Touch Tracking in video (A7C) | there, through Center Lock-on AF and a tap | idea 7 |
| Holding a person who turns away, by body and pose ([A7R V](https://sony.mediaroom.com/2022-10-26-Sony-Electronics-New-Alpha-7R-V-Camera-Delivers-a-New-High-Resolution-Imaging-Experience-with-AI-Based-Autofocus), AI chip) | an older body finder exists, photos only | maybe, idea 8 |
| Eye AF for people in video (A7R IV, A7C) | the code already aims at the eyes; no eye frame is shown | in the works: Video Eye AF |
| Animal eye AF in video (A7 IV) | photos only | maybe, idea 13 |
| Breathing compensation (A7 IV) | no | on the Mac yes, live maybe, idea 12 |
| Birds, insects, cars, trains, planes | no | **no** |
| 60 to 120 focus calculations a second (A9, A1) | not known | **no**, needs a faster sensor |

More features with sources: `af_newer_bodies.md`.

## 3. Ideas, best first
| | Idea | What you would notice | Effort | Risk | Verdict |
|---|---|---|---|---|---|
| **1** | Own hold time and pull speed, video | focus stays with a person 3 s or more after the face is lost (now 0.8 s), a "keep" button, 7 pull speeds, soft start | small | low | **doable** |
| **2** | Focus limits, near and far | focus never jumps to the wall behind or the plant in front, in video and photos | small to medium | low to medium | **doable** |
| **3** | Focus map | coloured blocks on the live picture: in front, sharp, behind | medium | low, reads only | **doable** |
| **4** | Own hold times, AF-C photos | focus stays on your person when someone walks through | small | low | **doable** |
| **5** | Focus from F13 to F22 | bursts keep following in studio light or bright sun; less pumping in video | small | low | maybe, depends on the phase data |
| **6** | Ring takeover | turn the focus ring to take over, let go and AF carries on | small | low | maybe, depends on the lens |
| **7** | Tap something and follow it, video | tap a car, a dog, a hand and focus follows | none, then small | low | **there already**; a mod can save the menu trip |
| **8** | Body finder in video | holds a person seen from behind | small to try | medium | maybe |
| **9** | Rack focus with soft start and stop | A to B pulls that look hand-made | small, Shot Lab has the base | low | **doable** |
| **10** | Wider aperture while AF-S searches | may focus better in the dark at F5.6 to F11 | small | low | maybe |
| **11** | AF lamp in AF-C | AF-C finds focus in dark rooms, red light on | small | low | maybe |
| **12** | Focus breathing correction | the picture no longer "zooms" when focus moves | medium on the Mac, large live | none / high | Mac **doable**, live maybe |
| **13** | Animal eyes in video | eye AF for pets while filming | large | medium | maybe |
| **14** | Less delay when following, video | a walking person is a touch sharper | medium | medium | maybe, later |
| **15** | AF-S without the back-and-forth | focus lands in one move | small | low, less exact focus | maybe |
| **16** | Peaking colours and strengths | any colour, 12 strengths instead of 3 | small | low | **doable** |

### 1. Own hold time and pull speed in video (build this first)
- **Step one, Sony's hidden setting.** The video sensitivity has a third step, "Locked on", that the menu does not show. Byte 0x6467cd2c = 3 switches it on, 0 gives the menu back. In the simulator it lets go after 1.6 s instead of 0.8 s, and a nearer thing never takes over. RAN
- **Do not switch it on with Sony's menu order (0x87):** the camera would store the hidden value in its saved settings. READ (section 6)
- **Own hold.** Byte +0x17 of the AF tuning table, in 0.1 s. Changed to 30, the camera let go after 3.0 s. **RAN**, twice, by two separate scripts. +0x18 is the same while zooming (now: no hold at all), +0x19 and +0x1a the wait before something nearer may take over (now 2 s). READ
- **Keep button.** Byte +0x53 of the second table (0x646239a6): the camera never lets go, not even when another face appears. **RAN**
- **Speed.** Seven steps are in the code: byte 0x6467cc7f = 4 (fastest) to 10 (slowest), or own values in the table at 0x63e4fb30. All five sensitivities: byte 0x6467cd2c = 4 (lets go soonest) to 8 ("Locked on"). While such a byte is not 0, the menu entry has no effect. RAN
- **Soft start.** Byte +0x30 = 2: the first step of a Normal pull drops from 10 to 4 %, and the pull still ends a little sooner. RAN
- **How to do it safely:** never write into the tuning tables themselves, because the core saves them (section 6). Copy the 256 bytes, change the copy, put its address into 0x64759028 (second table: 0x64756d9c). RAN. A clean Video Eye AF needs the same slot, so both mods must share one copy.
- **Only the camera can show:** how it feels, and if the lens is fast enough. **Risk:** with a long hold, focus stays on empty space until the time is over.
- Limit: the speed only matters when focus changes subject. Following a held subject is already as fast as it gets. Details: `af_map_movie.md`, `af_check_speed.md`, `af_map_settings.md`.

### 2. Focus limits, near and far
- Sony's AF, video and photo, already obeys limits that a lens can report. A mod only has to fake that report. The two values sit at 0x6430788c (near) and 0x64307890 (far). READ
- **RAN:** with a near limit set, Sony's video AF stopped exactly at it, waited, and followed again when the subject came back. The faked report also arrives in photo AF.
- Needs five small changes in the lens code (0x638699ac, ..b2, 0x63869bf0, ..f6, 0x63869c14) or one hook. Exact bytes: `af_map_aids.md` section 3. Manual focus is not limited. READ
- **Use:** focus on the nearest point, press; focus on the farthest, press.
- **Only the camera can show:** how it behaves at the limit, and what happens after sleep or a lens change (the limits then fall back to "none" and must be set again). With a zoom lens, set them again after zooming (GUESS).

### 3. Focus map
- The camera already measures a grid of 33 x 21 points over the whole picture, new with every AF picture, in photo and video (0x642c60dc, eight buffers). Each picture fills about 250 of the 693 points, so a few must be combined. READ, layout checked by me.
- The mod only reads and draws, using the drawing code of the other mods.
- **Only the camera can show:** which sign means "in front", how noisy it is, and whether it lines up with the 16:9 picture.

### 4. Own hold times for AF-C photos
- The table in section 1 is plain numbers in the code. Example for Standard: hold 1.5 s and ignore nearer things for 3 s. 0x63e253ac: `90 01 00 00` -> `dc 05 00 00`; 0x63e253b4: `20 03 00 00` -> `b8 0b 00 00`. READ, stock bytes checked.
- Bursts probably use a twin table: 0x63e2513c: `f4 01 00 00` -> `dc 05 00 00`; 0x63e25144: `20 03 00 00` -> `b8 0b 00 00`.
- A subject coming towards you or going away faster than a limit uses the next row, so that row has to change as well (`af_map_stills.md` section 4).
- **Risk:** a wrong first lock is held longer too. **Without a mod:** AF Track Sens 1 already holds longest (2 and 5 s), but accepts less change in distance.

### 5. Focus from F13 to F22
- Two numbers switch phase AF off at small apertures. Bursts, above F11.5: 0x63d52d76 `73 20` -> `e1 20`. Live view and video, above F12: 0x63d52d70 `41 f2 30 70` -> `41 f6 00 10`. The tests RAN: today F13 to F22 fail, with the change they pass.
- **Not known:** if the measurement is still good enough there. Sony's later A7C, A7R IV and A7S III stop at F11 too, so it may really be weak (GUESS). A few burst photos at F16 with and without the change would show it. A careful first step for video ends at F17: `41 f6 40 00`.
- Three other conditions can switch phase AF off as well (`af_map_limits.md` section 9b), so log them first.

### 6. Ring takeover (AF Assist)
- The core knows when the ring turns in any focus mode, if the lens reports it: byte 0x646835ba. In AF-C nothing uses it. READ
- The mod would switch to manual while the ring turns and back about 1 s later, with Sony's own commands 0x6522 and 0x6524. READ
- **Decides it:** does the Tamron report the ring in AF-C? One look at 0x64683094 while turning it answers that.

### 7. Tap something and follow it, in video
- **It is there:** with Center Lock-on AF on, a tap in the movie screen starts the tracking, and no hidden lock stops it in normal video. READ. Sony's guide [allows it too](https://helpguide.sony.net/ilc/1720/v1/en/contents/TP0001653126.html). Video AF takes the tracked object when no face is visible. READ
- Off in 120p, in S&Q at 120/100 fps, in manual focus, with some HDMI outputs, and with animals as the subject.
- What a mod could add: Center Lock-on AF on and off with one button, by Sony's order 0x68. The camera saves that like a change in the menu. READ
- It is the old tracker, not Real-time Tracking; how well it holds is the open question. Try it first (section 5).

### 8. Body finder in video
- Photo mode has a finder for whole people. In video one branch stops it: 0x63b33d86, `5d b9` -> `0b e0`. A found body would join the same list as the faces that feed video AF, and the other switches on that path are not tied to photo mode. READ
- **Not known:** if the picture processor has time for it while filming. That is a camera test with a real chance of stutter, so only after 1 to 3.

### 9. Rack focus
- Shot Lab already stores two focus points and pulls in 1 to 30 s, at constant speed. A curve goes in at one place, 0x638098b2, or by changing the picture counter 0x646f6a70 without touching code. READ
- The Shot Lab version has never run with a real lens. Not in S&Q.

### 10. Wider aperture while AF-S searches
- Sony left service values for this: 0x6460ca66 = 1 (on), 0x6460ca62 widest, 0x6460ca6a narrowest, 0x6460ca4c target. With the narrowest set to 0x1300 the camera asks for F2.8 instead of F5.7 in four of the six AF steps I tried. RAN. No code change, in no save list I could read.
- **Not known:** what the lens does with it, whether it is faster or slower, and if the picture flickers.

### 11. AF lamp in AF-C
- One branch forbids it: 0x637bd372, `58 b9` -> `00 bf`. After that the check says "allowed". RAN
- **Not known:** if AF-C ever asks for the lamp, and if it goes off again while the button is held. In video three places block it, and the red light would be in the film anyway.

### 12. Focus breathing
- **Your Tamron 28-75 breathes little:** [3 % at 75 mm, 0.4 % at 28 mm](https://www.cameralabs.com/?p=28078) in Cameralabs' test. It would be worth more with a [Sigma 50 F1.4 (19 %)](https://www.lenstip.com/648.10-Lens_review-Sigma_A_50_mm_f_1.4_DG_DN_Autofocus_and_focus_breathing.html) or an [FE 85 F1.8 (13 %)](https://www.cameralabs.com/?p=21930).
- **Afterwards on the Mac: doable.** Every clip already stores the focus distance of every picture (RAN on your clips). Missing: a small table per lens, from one tripod clip per focal length with a slow pull through the whole range, and the focal length you used. Cost: about 3 % crop at 75 mm, close to nothing at 28 mm.
- **Live in the camera: maybe.** Sony's crop code takes a new size for every picture in steps of 0.024 % (RAN), at 0x6395f680. Open: if that also moves the AF frames, and if there is time in every picture. The lens itself gives no breathing data that I found.
- Do the Mac version first; it produces the table the live one would need.

### 13. Animal eyes in video
- The animal finder runs, but the video half of the window code never reads its result, and a rule blocks the setting (0x4e1). It needs new code at 0x63843692. READ
- Most work of all, and only worth it if you film pets a lot.

### 14. Less delay when following, video
- Video AF aims at where the subject **was** at the last measurement. A look-ahead of one picture fits at 0x63d0d954. In simulation the delay disappears, but focus overshoots more when the person stops. RAN
- Needs the real delay from a log first.

### 15. AF-S without the back-and-forth
- The one-move version is in the code and switched off. Two changes switch it on and keep Sony's own quality checks: 0x635cde3e and 0x635ce2a2, bytes in `af_map_limits.md` section 6. RAN
- Focus gets less exact, most of all wide open, because the contrast check is gone. It may refuse some lenses.

### 16. Peaking
- The camera's message for peaking takes any colour (3 bytes, libObj 0x285710), and the core has 12 strengths. READ. Peaking during AF is blocked on the menu side; the rule was not found.

**Small extras:** focus between the frames of a bracket (one byte in a private copy) and a focus spot smaller than S (four numbers). Both READ only: `af_map_stills.md` sections 4 and 8.

## 4. No, or not worth it
- **Birds, insects, vehicles:** no trained finder for them in this firmware, and running an own network is not realistic on this hardware. Sony ties [insects and vehicles to its AI chip](https://sony.mediaroom.com/2022-10-26-Sony-Electronics-New-Alpha-7R-V-Camera-Delivers-a-New-High-Resolution-Imaging-Experience-with-AI-Based-Autofocus).
- **More focus calculations per second, less rolling delay:** set by the sensor readout.
- **More phase points:** not the gap; this sensor covers 93 % of the picture, the A7 IV 94 %.
- **"Face first, object as backup":** very likely what Sony's code already does (section 1), so nothing to build.
- **Sony's own limiter command** (0x7678 / 0x652a): does nothing with E-mount lenses. READ
- **"Focus Priority" aperture drive like the A9:** not hidden here. The code only knows Standard and Silent, both in the menu. READ
- **Freeing AF in special modes:** I found no mode that blocks plain AF. Faces and tracking are off in 120p and in 4K with card and HDMI monitor together. READ. The lab already has mods for both: Face Track 120p, and HDMI 4K Info with its Face tracking switch (by its README not yet run on a camera).

## 5. Try these first, no mod needed
1. **Three focus pulls.** Tripod, two objects at different distances, AF area on one, then move the area to the other. Same thing with AF Drive Speed Slow, Normal, Fast. I can read the real speeds from the clips. This shows whether the lens keeps up with the numbers in section 1.
2. **Tap to follow.** MENU -> Camera Settings1 -> Center Lock-on AF -> On, Touch Operation On, normal video (not 120p). Tap an object and move the camera.
3. **Turn away.** Film a person who turns around and back, once with AF Track Sens on Responsive and once on Standard. The clip shows how long focus stays.
4. **Fast subject: film in HD instead of 4K.** The sensor gives 48 to 60 focus readings a second in HD and 24 to 30 in 4K (RAN). That AF uses every one of them is not proven, so compare one scene in both.
5. **More sharp burst photos:** Priority Set in AF-C = AF. Each photo then waits for the lens, at most 8 sensor frames. READ

## 6. One rule for every AF mod: some tables are saved
When the camera core shuts down it writes many of its tables back to the saved settings (0x635e4150 -> 0x63926424; 168 tables plus smaller lists). READ. A mod that changes a byte in such a table is therefore **not** RAM only: the change could survive a battery pull. When exactly this runs on the camera is not proven.

- **Saved, so never write into them:** AF tuning 0x6461ac26, 0x646239a6, 0x6462a0c6 and 0x646284c6, face and body tuning 0x64638698 and 0x645cc530, focus grid layout byte 0x64616ecc.
- **In no save list I could read:** speed byte 0x6467cc7f, sensitivity byte 0x6467cd2c, the speed and hold tables in the code, the lens limits, the service values of idea 10, the pointer slots.
- **Clean way:** private copy plus pointer (idea 1). Undo is one 32-bit write.
- **Sony's menu orders are saved too.** When the core confirms an order, the camera model stores the new value itself (libObj 0x458f20). READ for movie sensitivity and speed, Center Lock-on AF, face priority, human or animal. So only send values by order that the menu also offers.
- **The Video Eye AF mod writes one such byte** (0x6461acf7). It puts the old value back when you leave video. Until it uses a private copy: switch the mod off before the power switch. Hand-over note for that session: `video_eye_saved_byte.md` in the shared notes folder.
- The Movie NR mods and one guard byte of Open Gate write into saved tables as well (0x64341bf8.., 0x6433cd5e). Seen in their sources only, not part of this task.

## 7. Open questions and where the details are
- Real measurement rate, delay and noise; real speed of the lens; whether your camera holds the same tuning bytes as the lab copy.
- The switch that lets eyes win over a tracked object (flag +0xfa); byte 0x642c3e2e on the camera answers it.
- When the save at core end runs.
- In the dark, live view and AF slow down to 15 pictures a second (RAN). The place that decides this was not found.
- Quality of the phase data from F13 to F22; which lenses may use the one-move AF-S.

**A read-only AF log would answer most of this.** Video: 0x642bcc98 to 0x642bce34, 0x642c3da0 to 0x642c4260, 0x642c3e2e, 0x64683094. Photos: 16 records of 0x128 bytes at 0x642bd314 after a burst. Motion Log is the base for it.

The scripts behind the RAN labels are kept in `af_scripts/` in the shared notes folder, beside `af_ideas_handover.md`; the notes still name their old temporary folder.

| Note | Content |
|---|---|
| `af_map_movie.md` | video AF step by step, all tuning bytes, simulations |
| `af_check_speed.md` | speed and sensitivity, exact tables |
| `af_map_stills.md` | AF-S, AF-C, bursts, prediction |
| `af_map_tracking.md` | faces, eyes, bodies, animals, tracked objects |
| `af_map_limits.md` | low light, aperture, movie modes, AF lamp |
| `af_map_settings.md` | menu, orders a mod can send, lock-outs, tap to follow |
| `af_map_aids.md` | focus limits, focus map, ring, rack focus, peaking |
| `af_map_breathing.md` | focus breathing, live and on the Mac |
| `af_newer_bodies.md` | newer Sony cameras, with sources |
