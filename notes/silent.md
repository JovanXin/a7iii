# Silent photos and stabilisation (agent I, 28 Dec 2026, finished)

Marks: [code] read in firmware 4.04 or the chip listing. [both] Sony's camera code and the chip's code run against each other in simulation. [calculated] from the clips' gyro. [inference].
Nothing ran on a camera. No mod was built. Files: `t/silent/` and this note.

## 1. Answer
- **Agent A's finding is right:** a silent photo in single shooting never gets the chip's exposing step (step 4). The same goes for self-timer and one-press brackets. It is exposed on the live view path: 0.30° limit, strong pull. [both]
- **Silent with continuous shooting does get step 4**, from the first photo on. So do mechanical and first curtain in every drive mode. [both]
- Calm hand, 1/32 s, one clip: a silent single photo is left with about 1.6 to 3 times the blur of a mechanical one. In four clips with more sensor wobble the gap was small. At 1/125 s and faster it is under half a pixel. [calculated]
- While the camera turns faster than about 4 deg/s no shutter type helps much: the pan detector has usually switched an axis off.
- One byte would put silent single photos on the photo path. Simulated, not built (section 6).

## 2. Why silent single photos have no step 4 [both]
`cam.py` runs the unmodified routines from av-cam.bin (release 0x6387e72c, set-up 0x6387e8dc, start 0x6387e4e8, end 0x6387e58c). `model.py` runs the chip's release steps. Assumed: the times between the events and the shutter's own line; that the end of the sequence only lowers the lines and clears the guard is from reading.

| Silent photo | Release | Set-up | Start | End |
|---|---|---|---|---|
| single | line A up (kind 2) | kind becomes 3, lines not touched | "A up", **already up, nothing changes** | A down |
| continuous | line C up (kind 3) | nothing | A up: the chip sees it, step 4 | A down |

- The chip takes the first line that rises as the release and waits for a second one as the exposure. With A first it waits for C, which never comes.
- 70 silent single photos with random timings (release to set-up 0 to 120 ms, set-up to start 0 to 90 ms, 1 to 125 ms exposure, messages every 1 to 17 ms, hardware line pulsing or not): **step 4 in none.**
- With SteadyShot off Sony leaves kind 2 alone and raises C, so step 4 comes. The fault is only in the SteadyShot ON branch.

**For the recorder's times**
- The camera's "exposing" word (0x046810e9 = 1 with 0x046810e6 = 0) turns on **9 ms before** a silent exposure begins: 0x63917ccc raises the line, waits 9000 µs, then starts the exposure. [code]
- It turns off right after the READ_START handshake (0x63917e4c, then 0x63917e9c), so most likely when the 36 ms readout STARTS. [inference]
- So the picture was probably exposed from "on + 9 ms" to "off + 36 ms", each row for the shutter time.

## 3. What each photo gets [both]
| Photo | Steps | In the exposure | Between press and exposure |
|---|---|---|---|
| mechanical, single | 1,2,3,4,5,6,7,0 | photo path | held still |
| first curtain, single | 1,3,4,5,0 | photo path | held still |
| both, continuous, each photo | with step 4 | photo path | live view goes on |
| both, one-press bracket or 3-photo self-timer | with step 4 | photo path | first photo held still |
| silent single, self-timer, bracket | 1,3,0 | **live view path** | live view goes on |
| silent continuous, each photo | 1,3,4,7 | photo path | live view goes on |

- First curtain bursts depend on an assumed shutter line pulse after each photo. When I left it out after the first photo, the chip lost count and photos 2 and 3 got no step 4.
- Readout mode [code]: silent uses 0x4e full frame (35.8 ms), 0x4f APS-C (32.8 ms) in every drive mode; RAW compression plays no part. Possibly 0x50 (62.9 ms) in a branch that looks like long exposure.
- The photo path has its own filters (page 16 +d0..ff) and sizes (page 4 +2c 6e, +2e 6b; live view 6a). By the stored values it follows about 5 % more up/down and 1 % more left/right than live view.

## 4. Blur left [calculated]
Movement in the exposure in 24 MP pixels, middle value, the clip's own sensor wobble included. Silent: mean of five rows, each exposed for the shutter time. Last column: line falls after the readout / at its start (likelier).

**Calm hand, under 1.5 deg/s** (C0020, 42 mm)
| Shutter | SteadyShot off | Mechanical or first curtain | Silent single now | Silent on the photo path |
|---|---|---|---|---|
| 1/125 | 0.9 | 0.3 | 0.7 | 0.3 / 0.6 |
| 1/60 | 1.9 | 0.5 | 1.5 | 0.5 / 1.3 |
| 1/32 | 3.4 | 0.9 | 2.8 | 1.0 / 2.1 |
| 1/16 | 7.2 | 1.9 | 5.6 | 1.9 / 3.2 |
| 1/8 | 13.6 | 3.6 | 11.3 | 3.7 / 5.2 |
| 1/4 | 25 | 7.1 | 23 | 7.1 / 9.4 |
| 1/2 | 48 | 14 | 46 | 14 / 22 |

**1.5 to 4 deg/s** (C0020, very little C0021)
| Shutter | Off | Mechanical | Silent single now | On the photo path |
|---|---|---|---|---|
| 1/60 | 4.1 | 0.8 | 1.8 | 0.7 / 1.6 |
| 1/32 | 7.3 | 1.4 | 3.6 | 1.3 / 2.7 |
| 1/16 | 16 | 2.7 | 8.2 | 2.6 / 5.0 |
| 1/8 | 33 | 4.8 | 19 | 5.1 / 15 |
| 1/4 | 59 | 12 | 38 | 13 / 36 |
| 1/2 | 125 | 63 | 99 | 77 / 104 |

- Under 2 px at 1/32 s, calm: mechanical 98 %, silent 0 %. At 1.5 to 4 deg/s: 78 % and 2 %.
- **How sure:** the gyro's rest value matters most. 0.3 deg/s off gives mechanical 1.3 to 2.3 and silent 2.1 to 4.0 px at 1/32 s, calm. A follow size of 0.89 or 0.97 in place of 0.93 changes 0.1 px there.
- Check: with the place recorded in the clip in place of the model, the silent column stays within 0.3 px up to 1/16 s and within 3 px beyond.
- The loss is mostly live view's pull, not its limit: the place was at the limit in 2 % of the moments under 4 deg/s.
- **Thin basis:** one calm video clip of 9 s with overlapping windows. No photo, no button press, no shutter shock.
- **C0001 to C0004 show a much smaller gap** (1/32 s: 2.6 against 3.3 px calm, 6.1 against 7.5 at 1.5 to 4 deg/s; off 3.0 and 6.7). They have more wobble, and their gyro record is only 60 a second, too coarse for quick shake. I trust them less, but they are four of the six clips.
- My first script fitted its own pull and size and failed on two clips; the next used live view's filters for the photo path and made mechanical photos worse than none. Both are gone; these figures use agent E's checked path and the photo path's own filters.

## 5. Pan detector
- Rule and times: `pan.md` (off after 1.12° one way, on again at the first reading the other way, no hold time). Framing just before the press leaves it set only while the camera still turns the same way. My measurement of 27 Dec is replaced by that note.
- Photo that starts with left/right switched off [both]: mechanical, first curtain and silent continuous hold that axis still for the whole exposure.
- **Silent single is worse:** the state is not frozen without step 4, so the axis runs back to the centre during the exposure (112 steps in 136 ms, 3.5 px of added movement).

## 6. The fix, designed and simulated, not built
While Silent Shooting is ON (PA 0x045ffa20 = 1) set the default kind, PA 0x0460eb80, from 2 to 3; back to 2 when silent goes off or the mod is OFF.
- 70 random timings: step 4 in all, covering the whole exposure in 67. In 3 it began 1 to 5 ms late (set-up at most 3 ms before the start, messages 17 ms apart). Idle at the end in all.
- 60 releases taken back before the set-up, after it or during the exposure: idle at the end in all.
- 16 rows of silent, mechanical, silent: 47 of 48 exposures covered, idle after each photo.
- Brackets and self-timer reach step 4 too. Silent with flash stands still at the centre without step 4, with or without the fix; whether the camera can fire a flash in silent mode was not checked.
- With SteadyShot off the release code still forces kind 2, so nothing changes there.
- The release routine is the only reader of the byte I found (search over 111 places that load the item's address). Not checked: whether Sony ever saves the item back to the settings.
- **Gain if the line falls at the readout's start: only part of it** (1/32 s: 2.8 to 2.1 px). Worth building only after the recording below.

## 7. Corrections to other notes
- `recentre.md`: the mode table (item 0x030099) does not choose the kind. Kind 1 (centre first) comes only from 0x63bd115c, set in flash code [inference], or from the service byte.
- `recentre.md`: normal single photos are held where they stand (kind 2), not centred. `t/pan/photo_blur.py` also starts centred.
- `recentre.md`: "kind 3 never reaches step 4" came from flags 0x12; the camera sends 0x52, and with that it does.

## 8. What a recording would settle
Photo Motion, 1/2 s, one photo each: mechanical, first curtain, silent single, silent continuous, mechanical continuous.
1. Kind words 0x04310227 / 0x04310228: expected 2/ff, 2/ff, **2/3**, 3/ff, 3/ff.
2. Step 4: expected in all but silent single. If silent single shows it, sections 1 and 2 are wrong.
3. How long "exposing" stays on in a silent photo: shutter time + 9 ms = the line falls at the readout's start; + 45 ms = after it.
4. Ten silent single against ten silent continuous photos at 1/30 s, same subject: is the second series sharper?

## 9. Files, t/silent/
cam.py (camera code), model.py + h8sim.py (chip code), e2e.py (both), matrix.py (all types and drive modes), sweep.py (random timings), pancase.py, cmp2.py (blur), photoblk.py (photo filters), sil.py (older, lines set by hand), panset.py (27 Dec pan measurement), deff.py and small readers.
