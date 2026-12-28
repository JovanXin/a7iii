# Expo Lab: state at the pause, 24 Dec 2026, 00:27

## Done
- Mod complete (full scope, no hooks): `build/ExpoLab.mod`, 13,116 bytes, sha256 3d5bab5a573f..., 36 relocated words.
- Drawing improved: larger labels, one common panel, clean % sign, angle right-aligned.
- `expo_gamma.h` holds the real numbers now, read in the firmware: Cine2 7, S-Log2 11, S-Log3 12, HLG1 13, HLG2 14, HLG3 15,
  HLG 16 (switch at libObj +0x496832, agrees with the factory settings of PP1 to PP10); 0x010704fd: 1 = NTSC, 0 = PAL.
- Simulated tests on the real 4.04 libraries: all 15 pass, at most 118 rectangles in one frame.
- Read in the firmware: Sony's histogram model stores the bins whatever its own on/off flag says; live view sends brightness only.
- README.md written except for the part "what is proven how".
- Test pack `dev/experimental/t_expo` = this mod + TimeProbe.mod (test only, never ship it).

## Next
1. `zsh ~/a7iii-lab/tools/cam.sh take expo dev/experimental/t_expo` (my waiting request was stopped, so queue again).
2. Virtual camera, photo and movie (never key 4). Nothing has run there yet. Helper: scratchpad `expo/live.py`; if it is gone, use tools/emu.py.
   - ON: log el_compare 0, el_on 0; EV +2.3 expected in P. Time Probe ON: gamma settings, screen numbers, callback times (Expo Lab
     against Cinema HUD) in /tmp_bt/mods/time_probe.log.
   - Strip visible in P/A/S/M/Auto/SCN/Movie/MR; every option; does it cover Sony's icons; one repaint enough (no leftovers).
   - MENU, Play, Fn and quick review on top; half press and photo while ON; movie standby and recording.
   - Histogram: reply to the switch command, Sony's flag and setting 0x010700ae unchanged. Bins stay 0 there, so write test bins into
     the model's memory to see the numbers and the graph.
   - 5 minutes without a restart; OFF = as before; look at the screenshots; `cam.sh free expo` at once.
3. README: add "what is proven how". Then the report through SubagentHandback, and delete this file.

## For the report
- Corrections to notes/feasibility.md, block 21: `setHistogram` does write the settings store (0x010700ae, playback 0x01070095); the
  struct from info 2 is a copy owned by the list; in movie mode the bins already have the black offset removed.
- S-Log3 clip level measured in the user's clips: code 223 to 224 = 95 %; normal movie 255.
- lab_hub.h: no fault found. No usable direct call for Sony's own text, so the mod has its own box font.
- Only the real camera can settle: live histogram data (other DISP screens, while recording), clip levels in it, load, meter in A/S and movie.
