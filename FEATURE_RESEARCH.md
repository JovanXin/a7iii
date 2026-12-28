# A7 III, firmware 4.04: what is built, what else is possible, what is not

24 December 2026. This page replaces the first notes of 22 December.

**None of the new mods has run on a real camera yet.** They were tried in simulated tests and in a virtual camera: Sony's own 4.04 software on a simulated A7 III. That shows menus, buttons, settings, commands and saved files. It cannot show the picture, a lens, the speed or the heat.

## Built

| What you get | Known from | Where | Tried in the virtual camera |
|---|---|---|---|
| Photos from before you pressed | Olympus Pro Capture | Pre-Capture | yes |
| Focus stack: one press, focus moves between the photos | Olympus, newer Sonys | Shot Lab, then `stack-photos.sh focus` | yes, without a lens |
| HDR bracket up to 9 x 2 EV, and an HDR set at every focus position | newer Sonys, Magic Lantern | Shot Lab, then `stack-photos.sh hdr` or `hdrstack` | yes |
| Bulb timer, 1 to 30 minutes | newer Sonys, Olympus Live Time | Shot Lab | yes |
| Focus pull from A to B in a set time | Panasonic Focus Transition | Shot Lab, movie mode | yes, without a lens |
| Photo series with the exposure held | - | Shot Lab | yes |
| 4 photos merged into one cleaner JPEG in the camera | Sony Multi Frame NR | Multi Shot | yes, with 4; with 12 the picture was never finished |
| Distance, depth of field, one button to infinity, single focus steps for stars | Olympus, cine lenses | Focus Lab | yes, with a stand-in lens |
| Frames for 35 to 135 mm, picture shapes, golden ratio and other grids | Leica, Fujifilm | Frame Lab | yes |
| Exposure in stops, blown-out share, shutter angle, big histogram | cinema cameras | Expo Lab | yes, without a light meter |
| S-Log3 in stops, skin only, clipping only; red or very dark screen for the night | EL Zone, Olympus Night Vision | False Color 3.0 | only ON and OFF: its screen cannot show the colours |
| Your own .cube looks | Panasonic Real Time LUT | `add-look.sh`, into Film Sims 3D | no |
| Long exposure in daylight, star trails, hand-held high resolution, light painting, graduated filter, multiple exposure, time-lapse without flicker | Olympus Live ND, Live Composite, High Res Shot, Live GND | `stack-photos.sh` on the Mac | not needed |

## Possible, not built

| Idea | What stands in the way |
|---|---|
| Autofocus on stars | The camera would have to judge the sharpness of a star itself. Focus Lab's infinity button and single steps do the job by hand |
| Trap focus: the camera shoots when something comes into focus | Sony's "in focus" message is known, the rest has to be built and tried with a lens |
| The eye sensor or a remote as trigger | The messages are known; small use |
| Time-lapse from day to night with the exposure following the light | All pieces exist; for now set the dial on A, and `timelapse` on the Mac takes out the flicker |
| Silent shutter in Auto and SCN | A mod exists for this firmware, tried in simulation only |
| Colour matrix, white balance lock, focus ring direction | Sony's commands exist, their effect was never seen |

## Not possible on this camera

| Idea | Why |
|---|---|
| 80-megapixel photos on a tripod | The software has no way to shift the sensor for it |
| 50 to 120 photos per second | The sensor and its reading speed set the limit: about 10 per second |
| Better stabilisation, bird or car detection | Needs another processor or trained software |
| "Focus only between here and there" (AF limiter) | The camera takes the command and then ignores it with E-mount lenses |
| Pre-record for video | Sony's video encoder says itself that it has none |
| True 10-bit video | Pro 422 writes 10-bit files, but the camera's image processing hands over 8-bit pictures |
| Waveform, spot meter on any point | The live picture lies in memory in a compressed form that cannot be read in time |
| More than 16 mods at once | The loader has 16 places; more would overwrite other data |

## What your camera has to show

The first test list is in the guide "Sony A7 III mods: how to use each one", tab "New mods". Everything measured on the way is written into logs: `./load-mod.sh logs` copies them to the Mac.

## For anyone who goes on building

All addresses, test results and dead ends: `~/a7iii-lab/notes/feasibility.md`. Sources and tests of the new mods: `~/a7iii-lab/dev/src/`. Sony's firmware files and the virtual camera stay in `~/a7iii-lab` and must not be published.
