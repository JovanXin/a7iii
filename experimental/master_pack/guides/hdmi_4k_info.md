# HDMI 4K Info

With a monitor on the HDMI socket and 4K recorded to the card, Sony shows shooting info and the face frame on the camera only, and switches face and tracking focus off. With this mod ON the shooting info stays on the monitor. A second switch, **Face tracking**, also keeps face detection and tracking on and draws the face frame on the monitor.

**It has not run on a real camera yet.** The idea and the three places in Sony's code come from klauckter, who reports that their own version works on their A7 III in 4K 24p with one monitor. This is a new build, so that test does not cover it. Ours is tested on a computer with Sony's own code.

## Use

1. MENU > Setup > HDMI Settings > **HDMI Info. Display: Off**, and leave it Off. MENU > Setup > **4K Output Sel.: Memory Card+HDMI**, the normal value.
2. Pull the HDMI cable.
3. MENU, **MODS**, **HDMI 4K Info**, centre button, **Mod Status: ON**. On the same page:
   - **Frame rates**: **24p only** or 24p, 25p, 30p. A camera set to PAL has no 24p: take the second one.
   - **Face tracking**: **Off** or On.
4. Plug the HDMI cable in. After every change of the frame rate, of Face tracking or of Mod Status, pull it and plug it in again: Sony only asks its focus rule at such moments.

## First test

Use a clip that does not matter. Stop at the first step that goes wrong, switch the mod OFF and send the log `/tmp_bt/mods/hdmi_4k_info.log`.

1. 4K 24p, Face tracking **Off**, cable in. Is the info on the monitor, and is there still a live picture behind it? Record 1 minute and play the clip on the computer.
2. Record something unimportant, pull the cable, wait 5 seconds, plug it in again. Do this once with the mod OFF and once with it ON: the camera should behave the same.
3. Face tracking **On**, cable out and in. Does the face frame follow a face before and while recording? Is the face really sharp in the clip when the person walks towards the camera? Compare with the cable pulled.
4. Record 20 minutes. Look for a heat warning, a stop, or jumps in the clip.
5. Only then 25p or 30p, with the same four steps.

## Good to know

- **Why Sony switches faces off:** its rule is the same one it uses for proxy recording. In both cases the camera makes one more picture stream while it records 4K. Which part of the camera runs short is not known, so with Face tracking On look for dropped frames, slow focus and heat.
- Do not combine it with Open Gate or Pro 422 Advanced before the first test has passed. Both put more load on the camera, and nobody has tried them together.
- HD movies, photos, proxy recording and **HDMI Only** stay exactly as Sony made them.
- As klauckter reports for their version: the info fills a 4:3 area, the face frame can sit slightly beside the face, and the camera's own screen shows only shooting data while the monitor is connected.
- Lives in the camera's memory only. After OFF, or with the battery out, everything is as before.
- If the page says **ERR**, the camera's code was not what the mod expects (other firmware, or another mod in the same place). Nothing was changed then.

## How it works

Two hooks, 12 bytes each, set and taken back by the mod loader after it has compared Sony's bytes:

- `viewUnified2.so` +0x2d2b7c, near the end of `enterConcurrentHdmiMode`: info layer on HDMI stays on and, with Face tracking On, the face frame goes to all three screens. Only in 4K movie, with 4K Output Sel. at its normal value and an allowed frame rate. Sony's own HDMI + USB mode joins this picture path and the info layer in the same way.
- `libObj.so` +0xb49448, one line of Sony's exclusion rules: "4K to the card and HDMI in use: faces and tracking off". It does not count while Face tracking is On and the frame rate is allowed. This hook reads the mod's own memory only.

Log, written at ON and OFF: `h4_views` = how often Sony set the monitor up, `h4_given` = how often the mod changed it, `h4_rules` / `h4_lifted` = the same for the focus rule. `h4_last` is the state at the last time, eight digits: `00010000` = 4K, 24p, normal output. Fourth digit 0 = not 24p; sixth digit 1 to 3 = HDMI Only; last digit 1 = not 4K.

Tests: `test_hdmi_4k_info_unicorn.py` (Sony's functions with the hooks, all other rules unchanged, places of every other mod) and `test_loader.py` (the real file through both loaders).
Build: `BIONZ_ROOT=... MLV2_ROOT=... python3 build_hdmi_4k_info.py`.

## Credit and licence

Idea, the three places in the code and the first test on a camera: **klauckter**, "HDMI 4K Info+Face", github.com/abetllacer/a7iii-mods-private, issue 13, GPL-3.0. Written anew from the text of that issue; that source was not opened and none of it is in here. The two helper files `cinema_common/cinema_sys.h` and `cinema_aeabi.S` are Abet Llacer's, unchanged, from the same repository (GPL-3.0). This mod is GPL-3.0-only.
