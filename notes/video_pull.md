# The pull to the centre in video (agent H, 28 Dec 2026, finished)
Marks: [run] Sony's own chip code run in our simulator, [code] read, [clips] measured in the six recordings, [calc] calculated with the checked model, [guess].
Nothing ran on the camera. **No mod was built, and none is worth building for the pull.** This note replaces the paused one of 27 Dec: that one had the filter parts in the wrong order.

## 1. Answer
- **Walking: changing the pull gains nothing.** With no pull at all the quick shake stays the same (2.62 against 2.54 px per picture). The sensor has 0.30 deg of travel and the camera turns by degrees: without the pull it hits the stop, or the axis is switched off.
- **Standing still: the pull is the largest loss,** but only the part of it that grows towards the travel limit. The pull near the centre costs little, Sony's filter cancels most of it.
- **The cure for that is the wider limit, not a gentler pull.** The strength depends on the place as a share of the limit, so a wider limit weakens it by itself (section 3, run on Sony's code). That mod exists (Steady Wide).
- The only setting a mod may change that reaches the pull in video takes 0.1 to 0.35 px off the slow float standing still (1920 wide), nothing off the quick shake, nothing walking.

## 2. Video has its own numbers on the live view path
- In all 4,375 packets with id 8 of the six clips, byte 0x1c is **31**. That byte is the chip's mode [code 0x21da; run: request 31 gives 31 there]. Live view in photo mode uses 01, 02, 11, 12, 20 or 21 [code, camera 0x63874280].
- Mode 31 runs the same routine, filter block and place function as live view, but reads other bytes. Found by changing all 768 bytes of pages 4, 5 and 16 one at a time, with the sensor standing at one place [run]:
| | Live view | Video | Stored value (both the same) |
|---|---|---|---|
| lag and lead filter | page 16 +40..57 | **page 5 +d8..ef** | zero 3.45/s, pole 0.113/s; lead 150/s, 508/s |
| first strength | page 16 +64, 65 | **page 16 +98, 99** | ffd0 = 1.46/s |
| growing pull | page 5 +9a, 9b, 9d, 9e | **page 5 +fd, fe** | 00, 1a |
| size | page 4 +2b | **page 4 +2d** | 6a |
- So a change of the filter on page 16 would do nothing in video. Page 4 +31 bit 5 (the older pull table in pan.md) does not change the pull in video either [run].
- There is no better set of Sony's to switch to. The photo filters belong to the exposure steps and are matched to the weaker photo pull; with video's pull they leave 66 % standing still instead of 50 [calc]. Mode 1b (page 4 +a0, a measuring mode) has no growing pull but follows only 80 %: 57 % left [calc].
- For drafts/gyro_rate.md: the camera's states 0x507, 508, 509, 513 send mode 30 to 33, so they are most likely movie states, not still exposures [guess from the clips].

## 3. How strong and how fast
| Place, share of the limit | 0 | 25 % | 50 % | 75 % | 100 % |
|---|---|---|---|---|---|
| Pull per second [run] | 1.8 | 2.0 | 3.0 | 7.8 | 32 |
The same place of the sensor with a wider limit, in video mode [run]:
| Place in % of Sony's limit | 0 | 25 | 50 | 75 | 96 |
|---|---|---|---|---|---|
| Sony's limit | 1.8 | 2.0 | 3.0 | 7.8 | 25 |
| 1.5x | 1.8 | 1.9 | 2.2 | 3.0 | 4.7 |
| 2x | 1.8 | 1.9 | 2.0 | 2.3 | 2.8 |

The first strength (1.5/s) comes on top and does not change. After a quick turn of 0.27 deg the sensor stands at 71 % of the limit, at 57 % after 0.1 s, 45 % after 0.25 s, 28 % after 0.5 s and in the middle after 1 s. Then it goes 25 to 30 % past the middle for some seconds [calc].

**The recordings confirm these numbers** [clips]. Error of the asked-for place, six clips together, 3,568 moments without a switch-off, start values fitted again each time:
| As read | centre pull 0 / double | growing part 0 / half / x0.8 / x1.25 / double | first strength half / double | no lag filter | photo filters |
|---|---|---|---|---|---|
| **10 %** | 23 / 14 | 110 / 19 / 12 / 11 / 17 | 19 / 23 | 48 | 32 |

Movement left in the picture, model against recording, all six clips: within 1 point up to 5/s, within 4 points at 10/s; for all of C0020 88 against 89 %. Its still 5 s: 43 against 38 %.

## 4. What the pull costs [calc]
Left over, 0.35 to 14/s, standing still (C0020's still 5 s repeated, 42 mm):
| Built up part by part | Shake x0.5 | as recorded | x2 | x3 |
|---|---|---|---|---|
| size and motors only | 12 % | 12 | 12 | 12 |
| + pull in the centre with its filters | 17 | 17 | 17 | 17 |
| + growing pull = Sony | 24 | 50 | 73 | 83 |
Hard stop and switch-off add nothing here. Taking the growing pull away altogether is no cure: at x2 the sensor hits the stop and quick shake rises from 0.43 to 0.68 px per picture.

Walking, the same steps (left over, px per picture):
| | Half size, slow turning out | The five clips as they are |
|---|---|---|
| size and motors only | 12 %, 0.32 | 12 %, 0.52 |
| + pull in the centre with its filters | 16, 0.28 | 52, 0.47 |
| + growing pull | 96, 2.35 | 97, 3.81 |
| + hard stop | 98, 2.60 | 100, 4.70 |
| + switch-off = Sony | 99, 2.54 | 100, 4.35 |
| Sony without the growing pull | 98, 2.63 | 100, 4.47 |
| only the switch-off (no growing pull, no stop) | 98, 2.29 | 101, 3.90 |
So walking, each of the three alone (growing pull, stop, switch-off) is enough to lose nearly everything. Fixing one of them does nothing.

Agent C's claim (half of a 1/s sway and a third of a 2/s sway lost) left out Sony's lag filter. Near the centre it would be 50 and 29 % without that filter; with it 6 and 3 %. The claim does hold further out: at three quarters of the limit 62 and 43 %.

## 5. Settings against each other [calc]
Left over % and quick shake 1.4 to 14/s in px per picture (1920 wide, 60p). Walking = the five moving clips at half size with the slow turning taken out.
| | Still, as recorded | Still x2 | Still x3 | Walking |
|---|---|---|---|---|
| SteadyShot off | 100, 0.72 | 100, 1.45 | 100, 2.17 | 2.97 |
| **Sony** | 50, 0.12 | 73, 0.43 | 83, 0.85 | 2.54 |
| first strength 24 (allowed) | 48, 0.13 | 69, 0.44 | 78, 0.85 | 2.53 |
| first strength 12 (allowed) | 47, 0.14 | 66, 0.44 | 76, 0.85 | 2.53 |
| growing pull x0.25 (page 5, off limits) | 40, 0.10 | 60, 0.39 | 70, 0.81 | 2.53 |
| **limit 2x** | **24, 0.07** | 50, 0.25 | 64, 0.50 | 2.37 |
| limit 0.5 mm | 22, 0.06 | 45, 0.22 | 60, 0.45 | 2.27 |
| limit 2x + first 12 | 18, 0.07 | 47, 0.28 | 58, 0.54 | 2.37 |
| limit 2x + growing x0.25 | 19, 0.06 | 40, 0.21 | 53, 0.46 | 2.31 |

By speed of the shake, left over % at 0.5, 1, 2, 5, 10 a second:
| | Still, as recorded | Still x2 | Walking, half size | At the limit, walking |
|---|---|---|---|---|
| Sony | 71 46 31 18 11 | 89 76 52 29 23 | 100 99 91 84 87 | 24 % of the time |
| gentler pull only (first 12) | 64 45 36 20 12 | 78 68 55 30 24 | 100 99 90 84 87 | 27 |
| wider limit only (2x) | 40 17 13 10 8 | 71 46 31 18 11 | 100 99 87 78 89 | 5 |
| both | 31 10 16 10 7 | 64 45 36 20 12 | 99 99 86 77 90 | 6 |

- **How sure:** the still part rests on 5 s of one clip. So here it is in four pieces of 2.5 s, slow float (0.35 to 1.4/s) in px rms, 1920 wide:
| | 0.5-3 s | 1.3-3.8 s | 2.1-4.6 s | 3-5.5 s |
|---|---|---|---|---|
| SteadyShot off | 2.42 | 1.46 | 1.47 | 3.01 |
| Sony | 0.69 | 0.32 | 0.27 | 1.86 |
| first 12 | 0.34 | 0.18 | 0.18 | 1.56 |
| 2x | 0.49 | 0.27 | 0.22 | 0.56 |
| 2x + first 24 | 0.26 | 0.16 | 0.14 | 0.26 |

With a calm hand Sony already leaves next to nothing, and there the gentler pull is slightly better than the wider limit. As soon as the hand moves more, the wider limit does nearly all of it. The gentler pull hardly changes the quick shake; with the shakier hand it is slightly worse (0.14 against 0.12 px per picture).

- 90 other settings of the filter tried at each limit: at Sony's limit the best is 4 % better overall, at 2x 10 %, nearly all of it slow float.
- Longer lenses, still, Sony / 0.75 mm / 1.0 mm: 85 mm 50 / 29 / 22 %, 135 mm 63 / 48 / 36, 200 mm 74 / 62 / 52. There the limit is the loss even more.
- **What gets worse.** Only slow pans show it, about 1 deg/s, where the switch-off never comes: after the stop the picture runs on 0.18 deg with Sony, 0.41 with first 12, 0.48 at 2x, 0.75 at 2x with first 12. From 3 deg/s on: no difference over 0.05 deg. The jump at the start of a quick pan (25 deg/s): 3.0 px with Sony, 3.1 at 2x, 5.0 at the full 0.5 mm. A wrong rest value of 0.2 deg/s moves the picture by 0.15 deg with Sony, 0.23 with first 12, 0.36 at 2x with first 12.

## 6. Handles
| Handle | May we? | Worth it? |
|---|---|---|
| travel limit (camera side, Steady Wide) | yes | **yes, standing still** |
| first strength in video, page 16 +98, 99 | yes | no, see section 5 |
| **page 5 +fd: takes off a share of the growing pull**, 00 = none, c0 = three quarters: 1.8 / 2.1 / 9.3 per second at 0, 50, 100 % [run] | no, motor page | the best pull handle there is; reported only |
| lag filter in video, page 5 +d8..ef | no, motor page | no |
| override e800, page 5 +26 (Sony's tripod detection, never set in the clips) | no | no, 187/s is far stronger |
| the mode byte the camera sends (0x6430fe2d): live view's mode in video would make page 16 +40..57 count | camera side, but risky: seven other places in the chip ask for the mode and are unread | no, the best filter found gains 4 to 10 % |
| smoothing, page 16 +3c | yes | no, rounding makes it stick at strong values [code] |

## 7. Not known
- The gain of the wider limit in a real clip. All six clips have Sony's limit.
- More than 5 s of standing still, other hands, other lenses.
- The gyro's own slow error. The model takes the logged gyro as the truth, so real slow float is larger than calculated, and a gentler pull lets more of that error through.
- The page bytes are the stored copy in our simulator, not read from this body. The recordings fit them (growing pull to about 20 %).
- Shake above 5/s: the clock between gyro and picture is not known to 2 or 3 ms, so those bands are uncertain. It does not touch the pull.

## 8. What a clip would settle
35 to 50 mm, 60p, fast gyro on, standing still. 20 s with Sony's limit, 20 s with 2x, then the same two again, each with one very slow pan and a stop at the end. Then 20 s walking with each. In the recording: byte 0x1c of packet id 8 = 31, and byte 0x36 of packet id 6 shows the limit in force.
- Two takes never shake alike, so judge each clip against the model fed with that clip's own gyro (vp.py), not against the other clip.
- Expected standing still: movement left falls from somewhere in 20 to 50 % to about 20 to 25 %, at 1/s from about 46 to 17 %, quick shake from about 0.12 to 0.07 px per picture. The calmer the hand, the smaller the gain. The sensor goes beyond 0.30 deg, and the picture runs on a little longer after the slow pan. Walking: about 7 % less quick shake, hardly visible.
- If the gain is under a third of what the model says for that clip, the growing pull is not the loss and section 4 is wrong.
- Free check in any recording made in photo mode: byte 0x1c of packet id 8 should be 01, 02, 11, 12, 20 or 21, not 31.

## 9. Files, t/video_pull/
Use: vp.py (base, agent E's path plus the motors), cases.py (still, walking, clips), proof.py (section 3), videomode.py and modebyte.py (section 2), split.py (4), opts.py, robust.py, grid2.py, lens.py (5), pans2.py, pans3.py (what gets worse), pages.py, order.py (filter order).
widelimit.py (section 3), bands.py (table by speed), float.py (slow float in px).
Right for their own point, though some load the old model: chipcheck.py, table_chip.npy, loopcheck.py (strengths and place function), ratio.py (motor loop), decay.py, decay2.py, edges.py (run back while switched off), page16use.py, calm.py (finds still stretches), steps.py (walking rhythm).
Old, wrong filter order, do not use: pull.c/.py, pullv.c, fit.py, fit2.py, look.py, look2.py, loss.py, options.py, final.py/.txt, moving.py, focal.py, pans.py, still.py, grid.py/.npy, variants.py, fine.py.
