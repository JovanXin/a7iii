# Follow ratio and the 22/s vibration (agent E, 27 Dec 2026)
Six video clips, SteadyShot on. Nothing ran on the camera, no mod built. Scripts: t/follow/.
[M] measured in the clips, [C] read in the chip's code, [S] simulated or calculated, [G] guess.

## 1. Short answers
- **Shortfall:** the wanted place is 0.91 of what the lens geometry asks for, the same in both axes and flat from 5 to 16 shakes/s (C0020, 667/s gyro) [M+S]. Sony's gain byte asks for 0.953 (0x7a00) [C]. The remaining 0.96 is exactly what a gyro scale of 1/17.1 instead of 1/16.4 would give (0.959), so it may be only our scale. Not settled.
- **The sensor itself does better than the wanted place,** because the motor loop overshoots: real place 0.92 to 0.96 at 5-8/s, 0.99 to 1.01 at 8-12/s, 0.99 to 1.06 at 12-16/s.
- So the real error is at most 4 to 8 % on 5-8/s shake and about nothing above 8/s. If the gyro scale is 1/17.1 it is 0 to 4 % at 5-8/s and an overshoot of 3 to 10 % above.
- **0.94 against 0.90 was not a difference between the axes.** It came from mixing in moments when Sony had the axis switched off for a pan, and from the pull. In the strict test both axes give 0.91.
- **22/s vibration:** the sensor really shakes; neither gyro nor wanted place contains it. Best explanation: the motor loop swinging by itself (section 4).

## 2. Attempts to break the shortfall
| Suspect | Result |
|---|---|
| Step size | 0.1831 um is right, 0.1805 was wrong. Limits of 44, 38, 56 units x 21.33 = 938.5, 810.7, 1194.7 steps; seen 940.6, 812.7, 1195.1. The picture gives 0.0100 and 0.0098 px per step in C0001 over 4 pictures; 0.1831 um predicts 0.0099 (35.6 mm / 1920). Raises the ratio by 1.4 % |
| Gyro scale 16.4 | OPEN, +-4 %. Picture as judge (C0001, no step size or gyro scale needed): ideal = 0.985 (+-0.018) up/down and 1.015 (+-0.028) left/right of geometry at 1/16.4 over 4 pictures. Over 1 picture it reads 1.05 and 1.12, still falling with length, so it may be biased high. C0020's picture is no use as judge (fits 0.67 to 0.91, 0.003 to 0.007 px per step) |
| 60/s gyro | A real trap: it reads fast shake too low and inflates the ratio (C0020 at 12-16/s: 1.06 with 60/s, 0.95 with 667/s; both against 0.953 x geometry). With the same 60/s gyro C0020 (0.96, 0.95 at 5-8/s) equals C0004 (0.96, 0.98). So NOT special to C0020 |
| Pull | Agent C's table (2.6/s centre, 3.7/s half way, 32/s edge) simulated, same estimator: a perfect follower reads 0.94, 0.89 at 3-5/s but 0.97 to 1.02 above 5/s. Pull explains part of the slow loss, not the flat 0.91 |
| Pan switch-off | Real and large, now excluded (section 5) |
| Shift correction | Active only in C0020 (packet id 6, bytes 0x52, 0x54; 0 in the other five). Taking it out changes the ratio by 0.001. Not the cause |
| Focal length | Reported and limit agree (0.30 deg x 42 mm = 219.9 um, limit 218.8). Focus breathing not testable; it would have to be the same 4 % in every clip |
| Gyro noise, interval, clock offset | Same result over 8 to 67 ms; coherence 0.99 above 5/s; wanted place is 1 to 3 ms AHEAD, real place within about 1 ms |
| Turning about the lens axis, packet loss | Cross term 0.02 to 0.13, ratio unchanged; packets numbered by the log's own clock |
| Shake size, time, place in the circle | No clear trend with size or time: no dead zone |

The signal processor's own program is NOT in our dump, so Sony's real filter could not be run. h8sim ran only the multiply (0x1808): exact. The rest is a fitted model.

## 3. Follow ratio and timing by shake speed
C0020, 667/s gyro, against a simulated perfect follower with the pull table, 1.00 = geometry at 1/16.4 [M+S], +- is two standard errors. Overlapping windows, so the true uncertainty is larger.
| Shakes/s | up/down wanted | up/down real | left/right wanted | left/right real |
|---|---|---|---|---|
| 0.8-1.6 | 1.05 (0.11) | 1.04 (0.11) | 1.01 (0.13) | 1.02 (0.12) |
| 1.6-3 | 0.93 (0.05) | 0.94 (0.05) | 0.95 (0.07) | 0.96 (0.08) |
| 3-5 | 0.91 (0.05) | 0.92 (0.05) | 0.93 (0.16) | 0.95 (0.15) |
| 5-8 | 0.88 (0.02) | 0.92 (0.02) | 0.91 (0.04) | 0.96 (0.04) |
| 8-12 | 0.92 (0.02) | 0.99 (0.02) | 0.92 (0.02) | 1.01 (0.02) |
| 12-16 | 0.91 (0.02) | 0.99 (0.03) | 0.91 (0.03) | 1.06 (0.05) |

- Timing (minus = ahead of the gyro), 5-8, 8-12, 12-16/s: wanted -2.5, -2.0, -1.3 ms up/down and -2.7, -2.2, -1.6 left/right; real -1.4, -0.8, -0.3 and -0.6, 0.0, +0.9.
- 16-21/s: real 1.23 (0.12) and 1.44 (0.16) of 0.953 x geometry, 1.18 and 1.36 times the wanted place: the motor loop amplifies near its own 22/s.
- 0.3-0.8/s: only 5 windows up/down, none usable left/right. No reliable number.
- Other clips have only the 60/s gyro, or pan too much (C0021): t/follow/freq_*.txt, not corrected for the 60/s trap. C0002 and C0003 have almost no clean windows.

## 4. The 22/s vibration
| Clip | real minus wanted, 17-28/s, up/down, left/right (um, standard deviation) |
|---|---|
| C0001, 33 mm | 7.9, 8.1 |
| C0002, 28 mm | 10.2, 8.8 |
| C0003, 33 mm | 2.7, 3.8 |
| C0004, 33 mm | 1.1, 1.9 |
| C0020, 42 mm | 0.8, 1.4 |
| C0021, 29 mm | 3.4, 3.0 |
- In every clip, strong only in the first two (one recording session). It comes in bursts of 0.5 to 3 s (C0001: 1 to 23 um). Centre 21 to 23/s.
- Gyro: C0001 and C0003 have the same 0.10 deg/s at 18-28/s, yet C0001 shakes 2 to 3 times more. Wanted place: 1.2 um in C0001 against 8 um real.
- **The picture shows it** (C0001: correlation -0.74 and +0.61 with real minus wanted, about 0 when shifted by 1 s). So it is no fault of the position reading.
- **Not a sampling artefact:** exposure was 1/60 s. A true 22/s keeps 79 % of its size (0.0079 px per step expected; 0.0088 and 0.0071 found). A folded 218 or 262/s would all but vanish.
- Weak link with gyro (0.09 to 0.18) and accelerometer (0.21 to 0.30 for all three axes, chance 0.11). The two axes swing independently.
- It carries on while an axis is switched off for a pan (6.5 and 4.9 um in C0001).
- Conclusion: a poorly damped motor loop near 22/s [likely, not proven; loop not simulated]. Why the first session is worse is unknown (temperature, posture, lens motor, load) [G].

## 5. Found on the way: Sony switches an axis off while you turn
Flag 0x112bc makes the chip feed zero instead of the gyro [C]; the place then runs back to 0 at about 3.9/s [M]. Share of the time, up/down and left/right:
C0001 15, 46 %; C0002 16, 57; C0003 25, 44; C0004 30, 53; C0020 15, 4; C0021 17, 63.
In the hand-held clips this costs far more than any 5 % of gain. The flag seems not to change while exposing (0x50d4) [C, not confirmed]. Thresholds: page 4 +0xee, +0xef. Page 4 is off limits: reported only.

## 6. Possible fixes
**Gain byte (page 6, item 0x170006 +0x32/33; 0x7a = 0.953).** The chip multiplies the photo output 0xff3fe210 by the same word 0x11280 as live view (0xb250) [C], so it would act on photos. Whether the photo filter in front of it has the same shortfall is NOT known: all clips are video.
Calculated for photos, +5 % (0x7a -> 0x80), C0020 and C0001, shake under 6 deg/s, no vibration included. Range over both gyro scales, 0 or 1.5 ms timing error, centred or already working:
| Exposure | Blur left now | +5 % brings |
|---|---|---|
| 1/8 s | 2 to 14 um | 0.0 to +0.8 stop |
| 1/4 s | 5 to 31 um | +0.15 to +1.0 |
| 1/2 s | 11 to 122 um | -0.14 to +0.6 |
- Upper limits: a photo pixel is 5.9 um, so much of the 1/8 s gain is below what can be seen. The motor and vibration errors come on top.
- The same clips as VIDEO, with the real sensor path scaled by 3 to 10 %: -0.10 to +0.04 stop. Nothing.
- Risk: above 8/s the sensor already does 0.99 to 1.06, so more gain means overshoot there. If the scale is 1/17.1, +8 % makes 1/8 s worse (down to -0.39 stop).
- **Verdict: cause not proven, so no gain change.**

**Vibration.** Removing it completely would bring +0.38 stop at 1/8 s, +0.15 at 1/4, +0.05 at 1/2 in C0001, and about 0 in C0020 and C0004 (video path). The cure would be motor settings on pages 4 and 5: off limits, a wrong value can make the motors swing harder.

## 7. What would settle it
1. **Gyro scale and gain:** Motion Log (667/s version) with video, about 33 mm, focus far away, scene with fine detail, standing still, 20 s at 1/250 s: gentle shake, no panning. Once with SteadyShot ON, once OFF. With it off, the picture against the gyro gives the scale without the sensor in between.
2. **Photo channel:** the log running through a real 1/2 s photo: id 8 (0x2a, 0x2c, 0x30, 0x32, 0x7a, 0x7c) during the exposure. Without it no claim about photos holds.
3. **Vibration:** 20 s on a table with SteadyShot on, at the start and after 10 minutes, then hand-held. If it shows on the table it is the loop itself.

## Files (t/follow/)
data.py (common clock), ode.py, pan.py, hp.py, shift.py, shift2.py (first fits), fair.py (same gyro for all), perfect.py (the strict test), judge.py + pic.py (picture), freq.py, amp.py, vib.py, vib2.py, vib3.py (vibration), stops.py (video), photo.py, photo2.py (photos).

**Correction (27 Dec, second job):** page 4 +0xee is not the pan switch-off threshold, and the switch-off shares in section 5 are too low. The rule is 1.12 degrees turned one way at any speed; see notes/pan.md.
