# Steady Range test pack

Your `gyro_test2` pack, unchanged, plus one new mod at the end of the list: **Steady Range**. 33 mods.

**Steady Range has never run on a real camera or in the virtual one.** It was tested in a simulated processor, with the real mod loader.

In live view and video, Sony lets the stabilised sensor correct 0.30 degrees of shake. The mod widens that.
**It does not widen the exposure of photos with native lenses:** those already get about 0.6 degrees from 16 to 35 mm.

| Sensor travel | Shake it can correct |
|---|---|
| 1.5x | 0.45 degrees |
| 2x | 0.60 degrees |
| Max | as far as Sony's other limits allow: 0.5 mm in video |

Expect steadier live view and video with a normal or wide lens. In video, 2x gains nothing above about 48 mm and Max gains nothing above about 95 mm.
Fast pans do not change.

## Load
1. Battery out for 10 seconds, then back in.
2. In Terminal: `~/a7iii-mods/experimental/steady_test/load.sh`

## First test: 35 mm or wider
1. SteadyShot ON in the camera menu.
2. MENU, tab **MODS**: open **Steady Range**, choose Sensor travel **1.5x**, then Mod Status **ON**. It must say ON, not ERR.
3. Move the camera gently by hand and listen. A knock, buzz or jumping picture: battery out, and stop using the mod.
4. Look at a photo of an evenly lit wall, corners included: they must not be darker or softer than with the mod OFF.
5. Fine? Choose **2x** and repeat 3 and 4. Fine again? Then **Max**, and look at the corners most carefully here.
6. Film 20 seconds standing still with the mod OFF and 20 seconds with it ON, same subject. Compare how steady they are, and look at the corners.

Lenses on an adapter: leave the mod OFF for now. For some of them it may widen photos too, and there only the stop in the stabiliser chip
holds the sensor. That stop has not been confirmed on your camera.

OFF puts Sony's number back. So does pulling the battery. ERR after ON means it refused and changed nothing.
If the list says "Steady: pull the battery", do that.
