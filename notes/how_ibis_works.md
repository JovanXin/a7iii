# How the stabiliser and the motion data work on your A7 III

27 December 2026, firmware 4.04. IBIS means in-body image stabilisation; Sony calls it SteadyShot.

Each important claim carries a mark:

- **[code]** read in Sony's program
- **[clip]** measured in recordings from your camera
- **[calc]** calculated
- **[guess]** our conclusion, not proven

## 1. What shake does to a picture

When the camera turns, the picture slides across the sensor. How far depends on the angle and the focal length:

**slide = focal length × tan(angle)**

| The camera turns | 24 mm | 50 mm | 200 mm |
|---|---|---|---|
| 0.05° | 0.02 mm (about 4 pixels) | 0.04 mm (7) | 0.17 mm (29) |
| 0.10° | 0.04 mm (7) | 0.09 mm (15) | 0.35 mm (58) |
| 0.30° | 0.13 mm (21) | 0.26 mm (44) | 1.05 mm (175) |

[calc], for a 6000-pixel-wide photo. This is why long lenses are harder: the same hands and the same angle give eight times more slide at 200 mm than at 24 mm.

The stabiliser moves the sensor along with the sliding picture. If it follows perfectly, the picture stands still on the sensor.

## 2. What the camera senses

**Gyroscope (gyro).** It measures how fast the camera turns, in degrees per second. It does not measure the angle. The chip has to add up the speeds to get that, so a small constant error grows with time. The stabiliser chip reads it 2000 times a second [code].

**Gravity sensor.** It feels which way is down, which shows whether the camera is level. It is also shaken by your steps, so it was only good to about ±2° while walking [clip]. It reaches our logs once per picture.

**Sensor position readings.** They tell where the picture sensor really is. The chip also reports where it *wanted* the sensor to be. For slow movement the real place matches the wanted one, at 1.00 to 1.01 times its size. For fast shake it overshoots: 1.1 to 1.3 times at 12 to 16 shakes a second, and up to double at 20 to 30 [clip]. Section 6 says why that matters.

## 3. From gyro to moving sensor

```
gyro: turning speed, 2000 times a second
   |
   v
filter and add up the speeds  ->  angle
   |        (the pull to centre works here)
   v
x calibration number
   v
x focal length                ->  how far the sensor should move
   |
   v
choose the video or the photo path
   |
   v
cut off at the travel limit
   |
   v
motors move the sensor  ->  position readings check it
```

This order was read in the chip's program [code]. Four details matter:

- **Calibration.** Gyros differ a little from one to the next. Your chip multiplies by 0.953, where Sony's stored default is 1.0 [clip]. We think that is the factory setting for your camera [guess].
- **Focal length.** The chip must know it. A wrong focal length gives a wrong correction. For a lens that does not report one, set it by hand in the SteadyShot menu.
- **Delay.** We found 0 to 2 ms, within the measuring error of about 2 ms [clip]. That is too little to matter much.
- **How well it follows.** In your calmest clip the chip asked for 91 % of the movement the lens needs, on both axes. The motors overshoot a little, so the sensor itself made 92 to 96 % at 5 to 8 shakes a second and about 100 % at 8 to 16 [clip]. Our gyro scale can be off by 4 %, so part of the gap may be our own error.

## 4. The travel limit, and why 0.30°

In **live view and video** the camera works out a limit from the focal length: 0.30° of shake [code]. In both first clips the sensor stopped at exactly that place, and sat there 24 % and 39 % of the time [clip]. You were moving in those clips, so this is not typical of holding still.

**Photos have their own, larger limit.** For native lenses it comes from a table by Sony, or from the lens if that allows more: at least 0.6° at 16 to 35 mm, 0.53° at 50 mm, 0.42° at 85 mm and 0.31° at 200 mm. We ran that part of Sony's program in simulation [code]. It has not been seen in a real photo yet.

**The photo limit can be raised too.** The table sits in the camera's memory. With a changed table, a 24 mm lens got 0.75 mm in simulation instead of 0.26 mm, and 35 and 50 mm lenses got the same 0.75 mm [code]. It only helps when the shake is bigger than Sony's limit: walking, or a sudden swing. Standing still with a 35 mm lens it brought nothing [calc].

In video a second limit applies: 0.5 mm of travel [code]. Above about 95 mm it is the smaller of the two, so long lenses get less than 0.30°.

Why 0.30°? Sony does not say, and the code does not settle it. Sony's photo table is largest at 200 mm, where it allows 1.08 mm, or 0.31°. So 0.30° may be the angle that fits at 200 mm [guess]. An earlier version of this text said the chip stops at 1 mm. That was a unit mistake: the setting means **1.5 mm** [code]. The value comes from the settings in our virtual camera and is not confirmed on yours. The largest place the sensor reached in your six clips was 0.24 mm [clip], so they cannot test it.

More travel is not free. The same travel also corrects tilt: above a limit of about 0.76 mm, the chip allows less tilt correction [code].

At 24 mm, 0.30° is only 0.13 mm, and the photo limit is 0.26 mm. Wide lenses therefore leave most of the travel unused.

## 5. The pull to centre

The chip always pulls the sensor gently back to the middle. Without that, two things would go wrong:

- The small gyro errors would add up, and the sensor would drift to one side.
- A deliberate pan would push the sensor to its limit, with no room left for shake.

The cost is that slow shake is partly treated as movement you intended. After a pan the pull is stronger, then it relaxes as you hold still [code].

In numbers, for live view and video: near the middle the pull takes the sensor back at about three times its distance per second. A sensor 0.1 mm off centre starts back at about 0.3 mm per second [clip]. Right at the limit the code makes it about ten times stronger; your clips were too short there to check that.

**Sony also switches an axis off when it thinks you are panning.** The chip then ignores the shake on that axis and lets the sensor slide back to the middle [code]. In most of your clips this was on for about half of the time or more left/right, and for a sixth to two fifths of the time up/down [clip]. In hand-held video this costs far more than any small error in following. By the code the switch does not change while a photo is being exposed, but that is not confirmed.

**In practice:** let the camera settle for a moment after you aim. Sony's guide also warns that SteadyShot may not work at its best just after you switch on or point the camera.

## 6. The sensor's own wobble

In two of your six clips the sensor swung by itself, 21 to 23 times a second [clip]. This is not your hands: the gyro does not show it, and the chip did not ask for it. The picture shows it too, so it is not a fault in the position readings.

- The sensor **turns** back and forth by about 0.06°, around a point some 8 mm from its middle. That is about 1 pixel in the middle of a photo and 3 at the sides.
- It comes in bursts, and only while the sensor sits on one side of its middle.
- Both clips come from the same time the camera was switched on. The other four clips, from two other times, have much less of it.

**Likely cause:** the motor control. A small program in the chip pushes the sensor to its place 26,367 times a second [code]. One of its settings, the one that keeps adding up a leftover error, is strong. Such a control can start to swing when the sensor moves less freely [guess]. A first hand calculation says this setting alone is not enough to explain it, so the cause is still open. Even in calm clips it overshoots fast shake (section 2).

Sony stores four sets of these motor settings. Live view, video and the exposure of a photo use the same set [code]. Whether a gentler one stops the wobble is being tested in simulation; nothing has been tried on the camera. Notes: `sharp32.md`, `wobble.md`.

## 7. Video and photos use different paths

The chip runs two paths side by side [code]:

- **Live view and video** use one path all the time.
- **Photos** use the other while the shutter is open. It has its own pull to centre, and the strength is held still during the exposure.

The photo pull is very gentle: we think it takes away at most about 0.3 of the distance per second, some ten times less than in live view [code, partly a guess]. Its two live numbers stood at 6 and 4 in the clips, and the 4 fell to 3 in the one clip where you held still for more than 6 seconds [clip]. An earlier version of this text called the 6 "video". That was a wrong reading.

We have only measured the video path in action. **What the stabiliser really does during one of your photos has not been recorded yet.**

**Does the sensor go to the centre before a photo?** By the code, yes for a normal photo: the camera orders the sensor straight to the middle, and the exposure starts there [code, tried in simulation]. A centred sensor has equal room on every side. But the camera can also choose to hold the sensor or to keep stabilising. The one photo trace left over in your clips shows the sensor still off centre and moving [clip]. We don't know what kind of photo that was; a silent one fits best [guess]. So this still needs a real recording.

One exception: with Silent Shooting and SteadyShot both on, the code suggests the chip never gets its "exposing" signal [code]. We have not tested what that does to the picture.

## 8. The five axes

| Axis | Movement | In our data |
|---|---|---|
| Up/down (pitch) | nodding | turning speed |
| Left/right (yaw) | shaking your head | turning speed |
| Tilt (roll) | the horizon leans | turning speed |
| Sideways shift | camera slides left or right | not measured directly |
| Up/down shift | camera slides up or down | not measured directly |

We also log how far the sensor was moved sideways and up/down, and with Test data on, how far it was turned. That is the *correction*, not a separate measurement of the camera sliding.

The shift axes matter mostly for close-ups. A gyro cannot feel a slide, and we have not traced how Sony estimates it.

## 9. What Motion Log saves

| Rate | What | Status |
|---|---|---|
| 60 a second | turning speed on three axes | works on your camera [clip] |
| 240 a second | real and wanted sensor place, up/down and sideways | works, with Test data on [clip] |
| 500 a second | the chip's own short record around each photo | leftovers seen in your clips; a full one not yet logged |
| 667 a second (nominal) | turning speed on three axes (fast mode) | works on your camera in two clips today [clip] |
| 2000 a second | up/down and left/right only (fast mode) | built and simulated, not yet recorded |

With the camera set to PAL, 60 and 240 become 50 and 200. The rate does not rise at 120 pictures a second [code].

**The fast mode has a history.** The first two tries failed because Sony's settings sender stops working after start-up, so the chip never got our request. The third version restarts it. Clips C0020 and C0021 then held fast values on all three axes; up/down and left/right agreed with Sony's own 60 a second. Our converted files hold about 660 a second. Two things are open: the converter still throws away 7 to 12 % of the fast data, and we have not confirmed that Sony's settings were put back after recording.

**From log to steady video.** The Mac tool turns the log into a file for Gyroflow, a program that steadies video from motion data. Gyroflow does this:

1. Adds up the turning speeds to get the camera's path.
2. Lines that path up in time with the picture.
3. Works out a smoother path.
4. Turns every picture onto the smoother path, and crops the edges.

This differs from IBIS in one important way. **IBIS works while the shutter is open, so it can prevent blur. Gyroflow works afterwards, so it can only line pictures up; blur stays.** But Gyroflow can see the whole clip in advance, and it can use the full crop instead of 0.30°.

In your first clip SteadyShot removed only 10 to 20 % of the shake at 2 to 10 shakes a second, and added the 22-per-second wobble from section 6 [clip]. The Mac version then made shake of 1 to 8 a second 10 to 18 times smaller [clip]. For clips you plan to steady on the Mac, SteadyShot off is probably better. We have not compared the two.

**Do you need more than 60 a second?** Not for calm hand-held clips: that shake ended at about 15 to 20 a second [clip]. Faster data should help with engines, wind and the wobble inside a single picture.

## 10. What limits the number of stops

A stop means you can use twice the shutter time. Every extra stop needs the leftover error halved:

| Error left over | Best possible gain [calc] |
|---|---|
| 5 % | about 4.3 stops |
| 3 % | about 5 stops |
| 0.5 % | about 7.6 stops |

So high ratings need precision, not just travel. The main limits here:

- **Around 1/30 s:** quick shake and the wobble. Within 1/32 s the picture moved a typical 1 pixel in your calm clips and 3 to 5 in the two with the wobble [clip, video]. At best the stabiliser leaves about 1 pixel. Shooting five in a burst and keeping the sharpest is worth 1 to 2 stops [calc].
- **Up to about 1/4 s:** how exactly the sensor follows the shake [calc].
- **1/4 s and slower:** the travel limit [calc].
- **Around 1 s:** hands drift further than any setting here can follow [calc].
- **Always:** subject movement, focus, and sliding at close range.

These come from a simple model fed with one clip in which the camera was moving. They are a guide, not a promise.

## 11. Newer bodies

| Body | Sony's rating |
|---|---|
| A7 III | 5.0 stops |
| A7 V | 7.5 centre, 6.5 edges |
| A7R VI | 8.5 centre, 7.0 edges |

The newer figures use the 2024 test standard, so the gap is not a direct comparison. Sony credits better gyros, better calculation, and body and lens working together. It has not published how much each one brings, nor how the calculation changed. We found no engineering detail, and no public hack that makes the A7 III's stabiliser much better.

## 12. What our mod changes

**Steady Range** changes one number: the 0.30° limit for live view and video. The choices are 0.45°, 0.60°, or Max, where Sony's other limits decide. **With native lenses it does not widen the photo exposure**, because that has its own larger limit. It changes nothing in the gyro, calibration, pull or motors. The change is gone when the battery comes out.

Earlier we estimated 0.2 to 1.2 stops at 1/4 s for photos. That compared with 0.30° and is wrong for native lenses. Steady Range has not run on your camera. The risk to look for is dark or soft corners in video, because the sensor moves further from the middle of the lens's picture.

**A gentler pull for photos is not worth it.** We worked it out: at most about a quarter of a stop at 1/8 s, and nothing at 1/2 s [calc]. Sony's photo pull is already very gentle. We did not build it.

## 13. What we still don't know

1. What the photo path does during a real exposure.
2. Whether your camera really centres the sensor before a photo, as the code says.
3. Whether 1.5 mm is really the stop on your camera.
4. Whether 0.953 is your camera's factory calibration.
5. How strong the photo pull really is, measured in a real photo.
6. How Sony estimates the two shift axes.
7. How many stops Steady Range really brings.
8. Why the wobble came in one recording session and not in the others.

One series of real photos with the motion data recorded would answer the first two. Counting sharp photos with the mod on and off would answer the last.

## Appendix: where our notes disagree

- **Fast gyro.** The README in `dev/src/motion_log_fast` says it has not run on a camera. The newer entry in `RESUME.md` (27 Dec, 18:56) and the two recordings show that it has.
- **Changing chip settings.** `gyro_rate.md` section 6 says a changed byte reaches the chip by itself. `RESUME.md` corrects this: the sender has stopped by then.
- **How well SteadyShot follows.** One analysis of the first clip says it removed 10 to 20 % of the shake at 2 to 10 a second. The newest measurement says it follows 90 to 94 % of slow turning. They cover different moments. Most of the difference is Sony switching an axis off while it thinks you pan, and the time at the limit. An earlier version of this text gave 94 % up/down and 90 % left/right; that gap came from the same switching, not from the axes.
- **Gain of Steady Range.** Our estimates of +0.3 to +1.2 stops for photos are withdrawn for native lenses: they used the wrong photo limit.

## Appendix: places in the firmware

| What | Where |
|---|---|
| Travel limit number (1340 = 0.30°) | camera memory 0x04614aba |
| 0.5 mm video limit | camera memory 0x04614ab8 |
| The two limit routines | camera program 0x638cee24, 0x638cf1ca |
| Fast step, 2000 a second | chip 0x10db0 |
| Video and photo path outputs | chip 0xff3fe0b0 / 0xff3fe160, 0xff3fe210 / 0xff3fe2c0 |
| Calibration number, focal length | chip 0x11280, 0x11400 |
| Choice of path, start place | chip 0x6e4 |
| "Exposing" flag | chip 0x1190c |
| Photo pull settings, two stages, up/down | chip 0x133b0, 0x133b8 |
| Live values in the data packets | packet 6, bytes 0x34 to 0x47 |
| Photo limit table | camera program data 0x64702ee4 |
| Axis switched off while panning | chip 0x112bc |
| Motor settings, sets 0 to 3 | chip 0x13496, 0x134a2, 0x134d8, 0x134ae |
| Turning speed; tilt | packet 8, bytes 0x2a and 0x2c; 0x5c |
| Real and wanted sensor place | all packets, bytes 0x30 and 0x32; 0x7a and 0x7c |
| Sensor turn; gravity | packet 5, byte 0x3a; packet 6, bytes 0x5a to 0x5f |

Longer notes: `steady_range.md`, `follow.md`, `travel.md`, `photo_pull.md`, `recentre.md`, `drafts/gyro_rate.md`, `RESUME.md`.
