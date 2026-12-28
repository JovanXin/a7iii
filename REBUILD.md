# Rebuilding the virtual A7 III

`zsh ~/a7iii-lab/rebuild.sh` does everything below, about 10 minutes from nothing. It skips what exists, so after a loss just run it again.
It ends with camera `r1` running (debugger port 5551) and Shot Lab on. Other run: `rebuild.sh r2 5552`. One virtual camera at a time.

Needs: `brew install ninja glib pixman pcre2 gettext python@3.13 dosfstools mtools uv`, 12 GB free disk, internet, and Sony's
`~/Downloads/Update_ILCE7M3V404.dmg`.

| Step | Script | Result | Time |
|---|---|---|---|
| 1 | `setup1.sh` | `re_venv`, `ext/` (three public repos at the pinned versions, only the needed parts, `run.sh` patched), `dev/` | 1 min |
| 2 | `tools/build_qemu.sh` (background) | `qemu/build/qemu-system-arm` | 6 min |
| 3 | `tools/fw_unpack.sh` | `fw404/` and the boot disk `emu/data/`, checked against `tools/firmware.sha256` | 1 min |
| 4 | in `rebuild.sh` | `emu/bin/hostwin_get`, `emu/card0.img` | 10 s |
| 5 | `tools/boot0.sh` | first boot, Sony's questions, power save 30 min -> `emu/ready_photo.qcow2` (snapshot `ready`; clone it, never boot it) | 3 min |
| 6 | `tools/sltest.sh`, `dev/tools/cinema/build_shotlab_pack.py` | `ShotLab.mod`, `dev/experimental/shot_lab/` | 1 min |
| 7 | `tools/fresh.sh RUN PORT` | camera RUN with the pack loaded, Shot Lab on, lens rule cleared, snapshot `slfix` | 1.5 min |

Check at the end:
- `emu/r1/load.txt` has `A7M3_RAM_INSTALLED` and `A7M3_RAM_PERSISTENT_UNCHANGED`; the log printed last has `sl_on 00001100`.
- `t/fresh.png` shows the Shot Lab page with Mod Status ON, and the shooting screen.

Good to know:
- To redo one step, delete its result and run `rebuild.sh` again (a new pack: step 6 by hand, then `fresh.sh`).
- `sltest.sh FOLDER` tests another copy of the sources; that copy needs `cinema_common` beside it.
- Step 5 goes by what the screen shows. The camera closes the menu by itself once, a few seconds after its first boot; the script reopens it.
  If it stops, the camera is still there as `r0`: `emu.py -r r0 shot FILE.png` shows it, `emu.py -r r0 power30` goes on.
- The boot disk is the same to the byte each time (folder dates are fixed), so a wrong hash means something really changed.
- `libMWF.so` is in `fw404/lib2/`, not `lib/`.
- While `fresh.sh` works on a camera, start nothing else on it.
- Everything here except our own scripts contains or comes from Sony's firmware: never into a repo or online.

## Second emulator build with a mode dial (24 Dec)
`~/a7iii-lab/qemu_dial` = the same QEMU source plus `patches/qemu_mode_dial.patch`, built the same way in its own folder. `tools/cam.sh` loads packs in
`~/a7iii-lab/qemu` and then goes on in `qemu_dial` from the saved snapshot. Without it, set CAM_QEMU=~/a7iii-lab/qemu (no mode dial then).

## The pack for the real camera (24 Dec)
Everything is built from `dev/src/`; the finished pack lives in `~/a7iii-mods/experimental/lab_pack/`, with a copy of all our sources in its `src/`.

| Step | Command | Result |
|---|---|---|
| 1 | `zsh tools/lab_pack.sh dev/experimental/lab_final lab-final` | 16 mods, our loader part `dev/src/guard/guard_ilce7m3_screen` (does not freeze the screen) |
| 2 | `LAB_GUARD=author zsh tools/lab_pack.sh dev/experimental/lab_final_old lab-final` | the same 16 mods with the author's loader part, as a fallback |
| 3 | `zsh tools/alltests.sh dev/experimental/lab_final` | all simulated tests of all 16 mods, 3 to 4 minutes; must end with ALL GOOD |
| 4 | `zsh tools/release.sh` | checks both packs and copies them, the sources and the guides to `~/a7iii-mods/experimental/lab_pack` (the old folder goes to `t/bak`) |
| 5 | `~/a7iii-mods/load-mod.sh check` | tests the cable, the USB mode, the Mac's driver and the packs; sends nothing to the camera |

After changing one mod: build and test it in its own folder (its `README.md` or `STATE.md` says how), then steps 1 to 4 again.
`tools/cam.sh take NAME dev/experimental/lab_final` loads the pack into a virtual camera and opens the MODS tab.
The Mac photo tool has its own tests: `cd ~/a7iii-mods; tools/stack/.venv/bin/python tools/stack/tests/run_all.py` (4 to 5 minutes).
