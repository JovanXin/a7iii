# Fixing the sensor wobble: state on 27 Dec 2026, about 20:10 (UNFINISHED: stopped by the usage limit)
Task: session "Fix the A7 III sensor wobble". Scripts: `t/wobfix/` (run from `~/a7iii-lab` with `nice -n 15 re_venv/bin/python -B t/wobfix/X.py`).
**No fix is built. No mod, no pack, no virtual camera, nothing on the camera. The cause is NOT proven.** Best candidate setting: Sony's own gain set 1, or set 2 with about a third of the integral.

## Measured (video clips)
- The wobble is a rocking motion: motor 1's side +-62..67 um, motor 2's side 16..20 um the other way, about a point 9 to 10.5 mm from the centre towards motor 2 (fold.py; the tilt reading is about 3.5 ms older than the up/down value of the same packet, corrected).
- It gets slower as it grows, clear in C0001: 24.4/s at 8-12 um up/down, 20.2/s at 25-40 um. Size rises with the place above centre, about 3 um below it (amp.py).
- The same rocking exists in the calm clips as a small, dying swing at 28-30/s, 0.5 to 0.7 um (resid.py).
- Up to about 12/s the motors follow commands equally well in bad and calm sessions (badfit.py). So the gain set is the same there [inferred].
- **Place sensors are right in the bad session:** pictures of C0001 against the packets give scale 0.997 +- .007 and 0.980 +- .010, slopes 0.95 to 1.02 from 500 steps below to 500 above the centre (curve.py). A lost calibration word (lead in wobble.md section 4) is ruled out for C0001. C0002 not run.

## Sony's own wobble detector [code: chip 0xa7f0, answer in 0xc640]
- Watches the REAL sensor place, each direction 1000 times a second. Turning points at least 32 steps (5.9 um) apart, half swings equal within 8 ms, more than 32 in a row = it fires. Then the steadying strength of that direction restarts from 0 and climbs only to a quarter. Full strength returns when the mode or focal length value changes (my reading).
- Settings on page 4: +0x88 on/off (01), +0x8b size (20), +0x8c (08), +0x8d count (20), +0x8e strength left (40), +0x8f (03).
- Packet id 7: +0x38 fired now, +0x3a half swings counted (high byte up/down), +0x3c / +0x3e half swing in ms when it last fired.
- **C0001 and C0002 both carry 21 ms = 23.8/s from before the clip: it had already fired in that power-on.** The four calm clips carry 0. Highest count in the clip: 30 in C0001 (just short), 11 in C0002, at most 3 in the calm ones (detector.py). Strength was full in the clips (id 6 +0x3a/+0x3c = 0x7a00).
- Use: a quick marker for "this power-on wobbles". Its cut to a quarter costs steadying, so it is not a fix.

## Linear model with rocking (body.py, compare.py) [calculated, small swings only]
Three motors with Sony's exact filters on one rigid body. Growth of the rocking swing in 1/s, minus = dies out:
| Turning radius, motor strength | Set 2 (now) | Set 2, integral x 0.35 | Set 1 |
|---|---|---|---|
| 25 mm, x 1.0 | 31.9/s, -7 | 28.9/s, -82 | 28.4/s, -138 |
| 25 mm, x 0.7 | 28.1/s, **+12** | -40 | -69 |
| 25 mm, x 0.5 | 24.8/s, **+22** | -19 | -38 |
| 28 mm, x 1.0 | 29.7/s, **+7** | -50 | -86 |
| 28 mm, x 0.5 | 22.8/s, **+26** | -9 | -24 |
| 32 mm, x 0.5 | none found at the wobble | 0 | -12 |
- So set 2 leaves the rocking almost no reserve, and both gentler settings calm it at every radius and strength tried (integral x 0.35 is neutral in the worst case).
- **Not shown by this:** bursts, size, one-sidedness; the turning radius is a guess; the ringing end near 160/s was searched but the search did not find that swing for set 2, so it is NOT checked (hand estimate: set 1 lowers that reserve from about 2.3 to 1.7 times).
- What would cut the strength by about half in one power-on, above centre only, is OPEN. Candidates: a motor at its limit (power limiter, or the 0.199 limit of 0x853c; gravity alone needs about 0.12 to 0.13), friction at one ball, a weak motor 1. Plain ball stiffness would make the swing faster, not slower.

## Corrections to other files
- `wobble.md`, `gains.py`, `margin.py`: 1.0 in the loop = **4096 packet steps = 750 um**, not 341 steps = 62.5 um. Integral clip of set 2 = 28 / 26 / 37 um. The "drive needed is at the limit" line there falls away.
- Output stage: full scale +-2047 counts = +-0.5, limit +-1983 = +-0.484; word 02b is a minimum pulse on both half bridges, no extra force.
- `force.py` is NOT usable: it finds only 28-31k for left/right in calm clips too, where the fit gives 53k.

## Route of a change [code reading only, nothing run]
- Page 5 +0x7f = 0x11 forces set 1 at the chip's next step, in every mode including the exposure. One byte, and page 5 is proven to reach the real chip.
- New bytes on page 19 alone are only loaded when the set number changes (0x9486 compares with 0x12145); page 19 has not been shown to reach the chip.
- Motion Log fast also changes pages 4 and 5: a mod must not run against it.

## Left to do, in order
1. Time simulation in C (26,367 turns/s, clip, limits, gravity, friction): does it show 20-24/s, one side only, bursts? Test the motor limit first.
2. Compare set 2, set 2 with less integral, set 1: overshoot 10-30/s, slow following, ringing near 160/s, effort, strength +-30 %.
3. Follow how page 5 +0x7f is sent and put back (`dev/src/motion_log_fast/motion_fast.h`, `t/gyro_fast/sender.py`, `h8sim.py`).
4. Only if one clearly passes: default-OFF mod, tests, virtual camera, pack. It changes motor values, so the owner decides first (risks: buzzing, warmth, a sensor that does not hold its place).
5. Loose lead: packet words +0x76/+0x78 stand still at 11/848 in all four packets of both bad clips and follow the place in the others. The code that writes them was not found.
