# HD Open Gate: plan and probe (Sony A7 III, firmware 4.04)

**Status: never run on a camera.** `HD OpenGate Probe` only reads. There is no mod here that switches HD Open Gate on: the plan is worked out, but a few points can only be settled by a real camera, and a wrong picture height can freeze it (battery out and in brings it back; nothing is stored).

- `build/HdProbe.mod`: the probe. Off by default, no hooks, no settings, draws nothing.
- `hd24_plan.tsv`: all 80 places an HD 24p Open Gate would change, with original and planned value. `gen_hd_plan.py` makes it, and `hd_sites.h`, from Sony's `av-cam.bin`.

## Test on the camera

Open Gate, 6K and Face Track 120p stay OFF. A few minutes.

1. MENU > File Format **XAVC S HD**, Record Setting **24p**.
2. MENU > MODS > **HD OpenGate Probe** > ON (if it is on already: OFF, then ON). Close the menu.
3. Mode dial to **Movie**. Wait **8 seconds** without pressing anything.
4. Record 10 seconds, stop. Wait until the card light is off.
5. Do steps 1 to 4 again with **30p**, **60p** and **120p**, then with File Format **XAVC S 4K**, 24p. On a PAL camera: 25p, 50p, 100p and 4K 25p.
6. Probe OFF. Fetch the logs `/tmp_bt/mods/hd_probe.log`, `hd_probe1.log`, `hd_probe2.log`, `hd_probe3.log` (they are gone after switching the camera off). `--fetch-logs` of the upstream tool only reads names on its own list: add these four to `FETCH_LOG_PATHS`.

If the MODS page says ERR, the probe refused; the reason is in the log.

## What the log decides

| Line | Expected | If not |
|---|---|---|
| `mode` | 24p `0x07`, 30p and 60p `0x05`, 120p `0x46` | the plan is for the wrong records |
| `plan 80/80 stock`, `tables` all `ok` | in every mode, also after power off and on | those places must not be written; the line names the first four |
| `rows 18 / 19 / 20` | `455x2640/910x1154/48`, `455x3300/910x1154/48`, `455x1320/455x1320/24` (PAL: 18 `525x2740/910x1154/42`, 20 `525x1370/525x1370/24`) | the time budget below is wrong |
| `pictures` in 2000 ms | 24p 96, 30p and 60p 120, 120p 240, PAL 100 or 200 (only if `polls` is at least three times that) | the front end works at another pace |
| `store` | `00000000 01800000` (24 MB; full height needs 5.6 MB) | room for the taller picture is not certain |
| `on ... format .. rate ..` | HD `01`, 4K `06`; 60p `00`, 30p `02`, 24p `03`, 120p `04`; unknown for PAL | the values a check of the Record Setting must use |

The log cannot show: how the picture looks, whether autofocus and stabiliser aim at the right place, whether the scaler does what the plan expects.

## The HD modes

| Mode | Drive code, timing row | Sensor and read-back | Front end reads -> gives | Full height? |
|---|---|---|---|---|
| HD 24p | 0x07, 19 | 455 x 3300, 910 x 1154 | 2016 x 1146 -> 2000 x 1124 | fits: 82 % of the time, no new timing |
| HD 30p, 60p | 0x05, 18 | 455 x 2640, 910 x 1154 | same record 12 | needs a line period of about 869 or less instead of 910 |
| HD 25p, 50p (PAL) | 0x05, 18 | 525 x 2740, 910 x 1154 | same record 12 | fits: 86 % of the time, no new timing |
| HD 120p / 100p | 0x46, 20 | 455 x 1320 / 525 x 1370, direct | two halves, records 6 and 1 | 1320 line slots for 1350 lines: about 98 % at most / nearly all |
| Sony's own full height | 0x44, 16 | 420 x 2860, direct | 2016 x 1350 -> **1008** x 1188, record 28 | yes, but half the width: soft |

Read from the firmware; upstream saw the same drive codes and record 12 for HD 30p in QEMU, and our virtual camera showed 1149 lines for HD 60p.

## Why no mod that writes

- The lists are shared: 30p and 60p use all of the places in the picture path, 120p uses 24 of the 28 line counts and the same sensor column. Raised for 24p, they are wrong as soon as the Record Setting changes. The mod has to follow every change, which cannot be tested offline.
- The scaler order in record 12 is concluded from Sony's other records (17 of 17 single-path records that scale), not seen.
- Autofocus, phase detection and stabiliser: no separate place found, neither here nor in Open Gate R726. Whether they stay right in HD is open.
- The file tag (1920 x 1080 -> 1920 x 1280) and the rear screen need the hooks that Open Gate a10 has for 4K.

## Next to Open Gate a10

A separate HD mod can work; a10 stays as it is. The plan shares one byte with R726 (`0x035d6432`, 14 -> 0e). While HD had it changed, a10 would refuse on its own (`st=refused_mixed`, nothing written). The HD mod would refuse while that byte or `0x03e0d9a6` (5818 = a10 off) is not stock.

## What is proven how

- Simulated by us: 14 tests of the finished `.mod` (`test_hd_probe_unicorn.py`): every one of the 80 places is noticed when it differs, nothing is written to the camera's memory, refusal on other firmware, everything unmapped after OFF, log files below 14 KB. Twelve deliberate faults: ten caught, one harmless, one did not compile.
- Control for the plan: the same search on 4K 24p finds exactly the list places that camera-tested R726 changes.
- Not done: virtual camera, real camera.

Licence: GPL-3.0-only (`hd_probe.c` uses `cinema_sys.h` and `cinema_settings.h` of abetllacer/a7iii-mods-private).

Build: `BIONZ_ROOT=.. MLV2_ROOT=.. python build_hd_probe.py`; test: `AVCAM=../fw404/av-cam.bin FW_LIB=../fw404/lib python test_hd_probe_unicorn.py`.
