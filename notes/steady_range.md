# Steady Range (27 Dec 2026): wider sensor travel for the IBIS

> **CORRECTION 2 (see photo_pull.md; checked in the raw clips and at chip 0x108a):** the live values "6 and 4" are BOTH the photo channel, not video 6 / photo 4. The 4 is a constant in the program while the pan flag is set; it falls to 3 in C0020 after 6.4 s of calm. Photo pull is about 0.12 to 0.3/s, not 1.3/s, so every "half the photo pull" gain in this file is withdrawn (now +0.0..+0.3 stop at 1/8 s, 0 at 1/2 s). No mod.
> **CORRECTION, 27 Dec, later (see travel.md section 2):** with native lenses (types 3, 4) the EXPOSURE limit is Sony's lens table (350 um = 0.61 deg at 33 mm), not K. Steady Range does not widen it. All photo gains below for 1.5x/2x/Max are therefore withdrawn for native lenses. The chip stop is 1.5 mm in our copy, not 1 mm. Against the right limit (t/steady/photo3.py): half the photo pull = +0.5..0.7 stop at 1/8 and 1/4 s, 0..+0.1 at 1/2 s [calculated, one clip].
Source, build, test: `dev/src/steady_range/` (`source tools/kitenv.sh; export RE_PYTHON=$PY`). RAM only, 0 hooks. In pack `~/a7iii-mods/experimental/steady_test` (gyro_test2 + this mod, t/steady/make_pack.py). NOT run in a virtual camera or on the camera.
- Limit = focal mm*16 * K >> 12 (um). K = halfword PA 0x04614aba (settings item 0xf0024 copy at 0x04614a9e, +0x1c), stock 1340 = 0.30 deg. Mod: 2010 (1.5x) or 2680 (2x). The block reads the same in the running virtual cameras.
- Video: 500 um cap (+0x1a) and lens limit stay. PHOTO, second routine (0x638cf278): no 500 um cap, only K, then the chip's own stop (min with 0x113fe and 0x600). That chip stop was read from the virtual camera's settings, not this camera's.
- Logs: C0001 33 mm 938 steps, C0002 28 mm 810 steps = this limit; sensor sits at it 24 % / 39 % of the time.
- Simulated gain from C0001 only: 2x about +0.3 stop at 1/4 to 1/2 s; beyond 2x almost nothing. The model is imperfect.
Settled 27 Dec:
- Memory access: cached mmap page like Pre-Capture (no pread/pwrite). Mod e613785098c2.
- Saving: id 0xf0024 appears only in the load table 0x64702f14, used only by the start-up loader 0x638d1d30; the RAM copy is otherwise listed only in a lookup (0x6387f120) with no direct caller. No save found by static search; not observed on a camera.
- Long-lens photos: 2x sends what Sony itself sends for a lens twice as long (200 mm at 2x = 400 mm stock), so no new kind of request; the chip then applies its own stop. That stop is still unconfirmed for this camera.
- Tests: ON, option, OFF, five refusals, refused OFF, under both loaders (loader_big and upstream core.bin); Sony's second limit routine at 7 focal lengths, video never over 500 um. The first routine was only read, not run.
OPEN: first real test (steps in the pack's README); virtual camera not used (all four places were marked taken).

## 27 Dec evening: Max, and how the chip computes the correction
**Mod:** third option Max = K 8040 (6x): from 16 mm up Sony's 500 um decides in video; photo, second routine: only the chip's stop. 16-bit wrap only above 2086 mm. Preset now 1.5x. SteadyRange.mod a91f4f20062b, tests pass under both loaders, 15 focal lengths. Pack steady_test rebuilt; the two-option pack is in t/bak/steady_test_1227_2opt.
**Chip (program A), 2000 steps/s:** gyro -> signal processor, TWO channels per axis: live view/video (0xff3fe0b0, 0x160) and photo (0xff3fe210, 0x2c0) -> x gain byte (0x11280/82) -> x focal length (0x11400) -> 0x6e4 (which channel, minus its starting place) -> circle limit -> motors.
- 0x1190c = 1 only in release step 4 (exposing): then 0x6e4 takes the photo channel (state 3) and the pull-back strength is frozen (0x1072, 0x45d0).
- Pull-back = settings page 16 (chip 0x13300, item 0x170010): video 0x133b0, photo 0x133b8 (cap, threshold, start); after a pan 0xf800, then 0xfe00, then it relaxes. Page 16 is not the motor gain page. Not touched.
- Live values are in packet id 6: 0x34 focal x16, 0x36 limit, 0x3a/0x3c gain bytes, 0x40/42 video pull, 0x44/46 photo pull (65536 - value). Both clips, all the time: video 6 (= Sony's weakest), photo 4 (stored copy would allow 2; difference not explained).
- Gain bytes 0x7a7a = 0.953 in both clips; stored default 0x80. Item 0x170006 (+0x32/33) has the flag 0x000a like other items; my reading: this body's gyro calibration [inference]. Then 0.953 of the raw gyro is the RIGHT gain, and the measured 0.87..0.96 (+-0.07..0.2) shows no shortfall. So no gain trim.
**Measured (t/steady/fit.py):** below 2 deg/s delay 0 ms, 2-4 deg/s up/down -2 ms (+-2): no lateness seen. Pull-back 2 to 10/s in the fit, more when fast.
**What costs sharpness (t/steady/loss.py, photo.py; one clip, small model, camera was moving, not held still for a photo):** at 1/4 s and longer the limit; at 1/8 s the pull-back. Photo pull taken as 4/6 of 1.8/s [scaled, not measured]. Median gain at 33 mm, 1/8 | 1/4 | 1/2 | 1 s: 2x 0..+0.8 | +1.2 | +0.5..0.9 | +0.1 stop; Max +0..0.8 | +1.2..1.3 | +0.6..1.6 | +0.1..0.7. The older estimate with the VIDEO pull and gain 0.93 gave about +0.2..0.7 at 1/4 to 1/2 s. Truth unknown until photographed.
**Next lead:** photo pull-back in page 16. Needs a real photo burst's packets first (does 0x44/46 change, where does the sensor start), and Sony's settings sender is parked after start (see motion_log_fast/README).
OPEN also: whether the sensor recentres before the exposure (curve at chip 0x10260 exists, 100 steps; when it runs was not settled); first limit routine only read, not run.

## 27 Dec night: the photo pull-back explored (simulation and the six real clips; nothing built, nothing loaded)
**Corrects the section above:** "no shortfall" was too strong. Gyro and wanted place out of the SAME packet (t/steady/same.py), calm clip C0020, below 2 deg/s, against the expected 0.953 x gyro x focal length: up/down 0.94, left/right 0.90 (+-0.02; the step size adds about 3 %), fits 0.91. So 6 to 10 % seems to be missing. Cause unknown. Fast gyro mode does not disturb the stabiliser (same test).
- Video pull-back measured: 2.3 and 1.8/s (+-0.2) in that clip; by distance from the centre 2 to 3/s in the inner 60 %, 4 to 8/s near the limit (t/steady/shape.py).
- Live values in all six clips, all the time, also in pans: video 6, photo 4. No reset seen. Sony's own relax routine (t/steady/relax.py): after a reset the photo value needs about 4 s to come down to 11, 15 s to 4, 30 s to 2.3. It should therefore have moved during the clips; it did not. So the camera's own stored value may differ from our copy [guess].
- Sending: page 16 (camera copy 0x6467eb57, sent 0x64680657). Sony's sender started at page 16 with the list ended after it sends exactly the changed four bytes, and the chip's receiver changes only 0x133b8.. (t/steady/page16.py). SIMULATED. Motor gains are in other pages.
- But raising the cap (0x133b8) may do nothing while the live value stands at 4 and not at the cap.
- Recentring: the curve at 0x10260 runs when 0x1190b = 1, i.e. er6 kind 1 of the release (0x56da.., 0x57d8). Which kind the camera asks for in a normal photo: not settled. Needs a recorded photo.
- t/steady/fastfit.py and pull.py: timing of the packets not solved, their numbers are NOT valid.
