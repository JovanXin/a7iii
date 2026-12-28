# Does the sensor go back to the centre before a still exposure? (firmware 4.04)

27 Dec 2026. Marks: **[code]** read in the program, **[sim]** the chip's own code run in the simulator, **[log]** seen in data from this camera, **[guess]**.
Nothing here was tried on the camera. "Stored copy" = the settings bytes of the virtual camera; the real body may hold others.

## Answer
By the code and the stored settings, yes: with SteadyShot on, a normal photo is set up as "kind 1", the wanted place jumps to exactly 0,0 before the exposure, and the exposure starts stabilising from there.
But the only record of a real photo we have from this camera does **not** show it: about 790 steps off centre, still stabilising, just before or during a photo. So it is not proven for this body, and at least one kind of photo does not recentre.

## The three kinds
The camera chooses how the chip behaves from the release until the exposure. [code] for the choice, [sim] for the path.

| Kind | Before the exposure | Exposure starts at | Chosen when |
|---|---|---|---|
| 1 | wanted place = 0,0 at once | centre | SteadyShot on and the readout mode is in the table of settings item 0x030099 (+0xc0 ids, +0xd0 values) |
| 2 | holds the place it had (moves on only until the sensor's own movement turns round) | wherever it was | the default (item 0x170000 +0x54 = 2), from the release until the photo is set up; also SteadyShot off |
| 3 | keeps stabilising as in live view | wherever it is | silent with a readout mode outside the table; also from the release in two camera states whose meaning is open (state 0x6432001c: +0x128 = 2, or +0x128 = 0 with +0x50 = 1 or 0x1a and +0x38 = 2) |

In the stored copy the table holds 0x68 4e 69 4f 0b 35 37 38 50 51, all non-zero. The still modes I found chosen by default (0x0b, 0x35 and their variants) are all in it. Modes 0x0c, 0x17, 0x6f, 0x8c are not.

## Path through one photo [sim]
Start 790 steps off centre up/down, 350 left/right, small 3 Hz shake. **The times of the camera's signals are my assumption** (kind 2 from 20 ms, set-up at 50, exposure 110 to 210, end 290 ms); the chip's reaction to them is simulated. Wanted place up/down, in packet steps (1 step = about 0.18 µm):

| Time, ms | 0 | 20 | 40 | 50 | 80 | 110 | 160 | 200 | 240 | 280 | 320 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| First curtain, kind 1 | -790 | -770 | -762 | **0** | 0 | 0 | -45 | -88 | -186 | -266 | -306 |
| Mechanical, kind 1 | -790 | -770 | -762 | **0** | 0 | 0 | -45 | -88 | -186 | -266 | -306 |
| First curtain, kind 2 | -790 | -770 | -762 | -762 | -762 | -762 | -807 | -850 | -868 | -853 | -811 |
| First curtain, kind 3 | -790 | -768 | -749 | moving | -730 | -737 | -782 | -825 | -849 | -841 | -805 |

- **Half press:** no release step runs; the chip stabilises as in live view. [code]
- **Release to set-up:** kind 2 holds. How long this lasts is open.
- **Set-up to exposure:** kind 1 commands 0,0 in one step, with no ramp. The sensor needs some ms to get there; my 2 ms lag is a guess.
- **Exposure (step 4):** follows the photo channel, continuous from where it was. If the camera does not ask for stabilising in the exposure (message +0x61 bit 0x10 clear) it stays still instead.
- **After (step 5):** goes back to following the live view signal, without a jump.
- **Steps:** first curtain 3, 4, 5. Mechanical 1, 2, 3, 4, 5: this needs a short pulse on the exposure line before the exposure itself (shutter closing [guess]); without it the chip never reaches step 4 [sim].

**Burst, kind 1** [sim]: every photo starts at 0,0. This assumes one more pulse on the line per photo, after the exposure (shutter opening again [guess]): step 5 and that pulse (step 6) still follow the live view signal, then step 7 = 0,0 until the next exposure. Between the simulated photos the sensor went out to about 90 steps and back. Without that extra pulse the chip takes the next exposure for step 6 and the order of the steps slips, so the real camera must send it or work differently; that is not seen yet.

**Silent** [sim]:
- kind 1 and a pulse on the hardware line: like the mechanical one, starts at 0.
- kind 1 and no hardware pulse: 0,0 through the whole photo, so no stabilising. Whether the hardware line pulses in silent mode is **open**.
- kind 3: never centres and never reaches step 4; the photo is taken with the live view stabilising, steps 1, 2, 3 only.

## The real record [log]
Left over in both clips: the last 500/s record of an earlier photo. All entries are step 3. Up/down, every 2 ms:

| | |
|---|---|
| Real camera | -791 -785 -780 -774 -769 -764 |
| Simulated kind 3, panning flag on | -790 -784 -778 -773 -768 -762 |
| Simulated kind 2 | -790 throughout |
| Simulated kind 1 | 0 throughout |

- The simulator reproduces the real numbers within 2 steps. The movement is the slow return for panning (time constant 0.29 s), not a recentring for the exposure.
- A photo with a hardware exposure pulse would leave step 5 or 7 last, not 3. So this fits a **silent photo of kind 3** best [guess]. Other explanations: a cancelled release, or settings on this body that differ from the stored copy. The shutter type of that photo is unknown.

## What hangs on a settings byte (stored copy)
| Byte | Stored | If it differed |
|---|---|---|
| item 0x170005 +0x76 | 0x02 | bits 4 and 5 set: 0,0 is reached along a curve of 50 ms instead of a jump [sim, 0x32]; bit 6 set: left/right goes to another stored place |
| item 0x030099 +0xc0, +0xd0 | table above, all non-zero | a mode with value 0 is not recentred |
| item 0x170000 +0x54 | 0x02 | 1 = centres from the release on; 3 = keeps stabilising |
| item 0x170005 +0x6d | 0x64 | longest time step 6 keeps following the live view (100 interrupts = 50 ms) [code] |

## In practice
- The travel at 33 mm is about 940 steps (0.30°) each way.
- Kind 1: the full 940 each way at the start of the exposure.
- Kind 2 or 3 at 790 off centre: about 150 left on one side (16 %), 0.05° at 33 mm.
- So **if** kind 1 is confirmed, a mod that centres the sensor before a normal photo gains nothing; the gain would be only in photos of kind 3.
- Earlier model, one clip, 33 mm, 1/4 s: blur left about 66 µm starting centred, about 177 µm if the stabiliser had already been working for 0.25 s [calculated].

## What a recording of a real photo should show
Wanted place = packet bytes 0x7a (up/down) and 0x7c (left/right), 240/s. Real place = 0x30, 0x32. In the 500/s record: words 0, 1 = wanted place, words 3 to 5 = the sensors, low 4 bits of word 6 = step. The record starts at byte 0x06 (byte 0x04 = number of words); its second part is in id 5 at 0x3c, id 6 at 0x34, id 7 at 0x4c, id 8 at 0x56 (byte 0x05 = number of words).

| | Kind 1 | Kind 2 | Kind 3 |
|---|---|---|---|
| Words 0, 1 in the last entries before step 4 | 0 and 0 | constant, not 0 | changing |
| First entry of step 4 | within a few steps of 0 | same as the held place | continuous |
| Words 0, 1 in step 7 | 0 and 0 | changing | changing |
| 0x0431030c (kind chosen) | 1 | 2 | 3 |
| 0x046810c8 (kind sent to the chip) | 1 | 0 | 3 if silent |

Read once, to compare the settings (physical addresses): 0x0460eb80 = 02, 0x0467ffcd = 02, 0x046171e6 ten ids `68 4e 69 4f 0b 35 37 38 50 51`, 0x046171f6 ten values `33 33 33 33 22 22 22 22 22 22`.
The sensor must start clearly off centre (move the camera slowly in half press), or 0 proves nothing. Do one photo each: mechanical, first curtain, silent, short burst.

## Open
- Whether this body does kind 1 at all: only a real recording can say.
- The time from set-up to the exposure, and whether the sensor reaches the centre in it (compare 0x30/0x32 with 0x7a/0x7c).
- Whether the hardware line pulses in silent mode, and which readout mode silent uses.
- Which pin of the camera is which line of the chip: matched by the logic on both sides, not traced.
- The two camera states that choose kind 3 from the release on.
- The simulation runs only the release steps and the place function: no travel limit, no real gyro path, made-up shake.

## Files
`t/recentre/`: `h8sim.py` (simulator with more instructions), `model.py` (chip model), `scen.py NAME` (one scenario, writes NAME.csv; tables in NAME.txt), `check_real.py` (against the real record), `got.py`, `strs.py` (search helpers).
