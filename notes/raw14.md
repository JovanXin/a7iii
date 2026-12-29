# 14-bit raw in movie mode on the A7 III? (28 Dec 2026, firmware 4.04)

Marks: [CODE] read in Sony's program, [CAMERA] measured on files from the real camera, [CALC] arithmetic, [WEB] outside source, [GUESS]. Nothing was simulated or run on the camera for this note.

## Answer
- **Not with any mode Sony ships.** The limit is the sensor's own readout setting: every movie mode is set to 12 or 11 bits, 14 bits exist only in photo modes.
- **On paper the sensor is fast enough** for Super 35 4K 24p at 14 bits, but only with a sensor mode we would have to build ourselves. That means new sensor settings: against the lab rules, so not proposed.
- **It would bring almost nothing.** The noise is larger than the 12-bit step, and the raw kinds that fit the cards throw the extra bits away.
- **Useful by-product: full-frame 4K (24p) and the 1.2x 4K 30p are only 11 bits.** Super 35 4K and HD are 12. Super 35 is the better raw mode on this point.

## 1. Where the limit comes from
Sony's sensor driver has a table with one 32-byte record per sensor mode (47 modes, start 0x63e20398, order as the mode list 0x63e20978). Byte +0x15 holds 14, 12 or 11 [CODE]. That this byte is the bit depth is my reading, backed by four things:
- The sensor's own settings (table 0x646f0320, 19 columns; mode to column at 0x63e20220) fall into the same three groups, in dozens of registers [CODE].
- The sensor is an IMX410 (name in the program [CODE]). A distributor lists 11, 12 and 14 bits for it: [Macnica](https://www.macnica.com/eu/atd-europe/en/products-support/suppliers/sony/sony-imx410cqk-c.html). Another describes 14-bit stills at 19.2 pictures/s and 12-bit 4K video [WEB, search extracts].
- The Super 35 picture RT0006K0: all 9.5 million values are multiples of 4, so 12-bit steps [CAMERA]. The table says 12 for that mode.
- The public project for the a6400 reads the same kind of field as "precision" 11 and 12 (record E8156) [OTHERS].

| Use | Mode | Bits | Time per line | Lines read | Reading one picture |
|---|---|---|---|---|---|
| Photo, full frame | 0x0b 0x37 0x50 | **14** | 15.56 us | 4064 | 63 ms |
| Photo, APS-C | 0x35 0x38 0x51 | **14** | 15.56 | 2976 | 46 ms |
| Silent photo, full frame / APS-C | 0x4e / 0x4f | 12 | 8.85 / 11.11 | 4064 / 2976 | 36 / 33 ms |
| Super 35 4K 30p / 24p | 0x4c / 0x4d | **12** | 6.32 | 2208 | 14 ms |
| HD, all rates | 0x05 0x07 0x46, 0x32 0x33 0x59 | 12 | 6.32 | 1146 / 1112 | 7 ms |
| 4K 24p full frame | 0x1f | **11** | 7.29 | 3426 | 25 ms |
| 4K 30p, 1.2x | 0x13 | **11** | 6.11 | 2852 | 17 ms |
| Photo live view | 0x03 and others | 11 | 5.83 / 7.29 | | |

Bits and line times [CODE]; reading time = lines x line time [CALC], assuming one line per line time. It gives 36 ms for the silent photo, in line with `silent.md`.
Mode 0x2f also says 14, but it is a very small readout (380 lines) that looks like a special-purpose mode [GUESS]. The 0xac to 0xc9 rows (14) hold placeholder timing.

**So: the converter setting in the sensor.** The missing bits never leave the sensor, so nothing later can bring them back.

## 2. What would 14 bits allow?
All 14-bit modes in the table with real picture timing use 15.56 us a line, even the narrower APS-C one, so I take that as the 14-bit speed [CODE for the number; GUESS that it cannot go faster]. From there [CALC]:

| Picture at 14 bits | Reading time | Highest rate |
|---|---|---|
| Super 35 4K, whole height | 34 ms | 29: **24p and 25p yes, 30p just not** |
| Super 35 4K, 2.4:1 | 26 ms | 39: 30p too |
| HD | 18 ms | 56: 24p and 30p yes, 60p no |
| 4K 30p window (1.2x) | 44 ms | 22: no |
| Full frame 4K | 53 ms | 19: no |
| Full frame, 2.4:1 | 40 ms | 25: 24p with nothing to spare |
| Sony's ready-made photo modes | 51 to 70 ms with Sony's pauses | 14 to 20 |

Costs:
- **Rolling shutter 2.5 times worse** in Super 35: 34 ms instead of 14.
- Only photo modes have a ready 14-bit setting. A film mode would need a mixed set of sensor registers, new timing, and matching settings in both image chips. Sony never uses that mix; whether the sensor accepts it is unknown.
- The normal clip and live view hang on the same readout, so a wrong setting would break them too.

## 3. A later step?
Not the cause, but **a second limit behind it**: in 4K, Super 35 included, the front-end chip parks each picture in its own memory in a compressed form of 8 bits per pixel (`research_rawvideo.md`) [CODE]. If that is the same packing as Sony's normal compressed raw, it keeps about 13 bits in the shadows at best [GUESS]. HD is parked uncompressed at 16 bits, so only HD could carry all 14.

## 4. Would it be visible?
Noise in RT0006K0, 14-bit scale, black about 512, small patches compared with their neighbours [CAMERA]. Picture detail is partly counted in, so these are upper values; ISO not known.

| Brightness | Noise (median) |
|---|---|
| about 600, almost black | 9 |
| 800 to 1400 | 22 to 28 |
| 1800 to 2400 | 43 to 51 |

- A 12-bit step of 4 adds a rounding error of 1.15 (4 / sqrt 12). On a noise of 9 that is **0.8 % more noise**; on 35 it is 0.05 %. Invisible. The noise also hides the steps, so no banding from them.
- The quietest patches measured 5: there it would be under 3 %.
- **Where it could show:** lowest ISO, lifting the deepest shadows by many stops. If the noise there is 1 to 1.5 [GUESS, typical for such sensors], rounding alone costs up to about half a stop in the very darkest part. Photon noise hides it above roughly 11 stops below white [CALC, assuming about 6 electrons per step at base ISO]. The slower 14-bit converter may also be a little quieter in itself; not measured.
- Tests of sister cameras by Jim Kasson call 12-bit files noisier but "not striking" after a 4-stop push ([a7R IV](https://blog.kasson.com/a7riv/12-and-14-bit-sony-a7riv-visual-examples-with-acp)) [WEB, search extract; page not read].

**Storage** (owner's cards 152 MB/s together in RAW Test, 115 during the film) [CAMERA], rates at 24p [CALC]:

| Kind | Super 35 whole | Super 35 2.4:1 | HD | Keeps 14 bits? |
|---|---|---|---|---|
| Uncompressed, 16 bits per pixel | 454 MB/s | 334 | 110 | yes |
| Packed to 14 bits (no such kind found) | 397 | 292 | 96 | yes |
| Normal compressed | 227 | 167 | 55 | no, about 13 in the shadows |
| Half size (the one that runs on) | 114 | 79, but must be saved from line 0: 99 | 27 | **no**, 12 at best; its packing error (5) is already over four times the 12-bit rounding error |

So real 14-bit 4K needs about three to four times what the cards took during the film. HD would just about fit, with no room for the normal clip.

## Next step
**No mod.** If the owner wants to see the difference, Sony's own photo modes show it with no risk:
1. Tripod, still scene, lowest ISO, uncompressed RAW, single shot, about 5 stops too dark.
2. One photo with the mechanical shutter (14 bits), one with Silent Shooting (12 bits), same settings.
3. Brighten both by 5 stops on the Mac and compare the shadows.

That is the most 14 bits could bring to a film, before the packing takes some away.

**Better use of the time:** more light or a lower ISO, and staying in Super 35 for raw. A single full-frame 4K picture from the existing RAW Test in kind 0 would confirm the 11 bits: its values should go in steps of 8.

## Not checked
What the photo-only register values do one by one; whether the sensor would take a mixed mode; the noise of 14-bit against 12-bit on this camera.
Scripts were small table readers; `t/silent/modes.py` prints modes and timing, the bit depth is one byte per record as given above.
