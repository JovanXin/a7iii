# Encoder Modes

Higher data rates, all-intra, denser I-frames and 1080p 4:2:2 10-bit for the frame rates that Pro 422 Advanced leaves alone.
One line per camera mode, every line starts at **Stock**. The mod is OFF until you switch it on.

**This mod has never run on a real camera.** The values come from amjadnab, who tested them on their own A7 III (firmware 4.04).

| Line | Choices | What they showed on their camera | Card |
|---|---|---|---|
| 4K 25p | 150M, 300M | 297 Mbit/s at 25p; 149 Mbit/s, frame rate not named | 150M: V30, 300M: V60 in slot 1 |
| 4K 25p | 300M all-intra | every frame an I-frame, 297 Mbit/s | V60 in slot 1 |
| 4K 24p, 4K 30p | 150M, 300M (24p also all-intra) | same values, no clip shown at these frame rates | same |
| HD 25p, HD 50p | 422 10-bit 194M | pictures checked frame by frame, 17 Dec (25p with an I-frame every 6th frame, as here) | V30 |
| HD 25p, HD 50p | 422 10-bit 50M | 168 and 288 clean frames, 55 and 58 Mbit/s | any for XAVC S |
| HD 100p | 422 10-bit 200M, 300M | 210 and 292 to 299 Mbit/s; 300M: pictures checked, 17 Dec | 200M: V30, 300M: V60 in slot 1 |
| HD 24p, 25p, 30p, 50p | 194M | "frame-verified clean"; one clip named, 109 Mbit/s | V30 |
| HD 24p, 25p | 194M all-intra | 25p: every frame an I-frame, data rate not named | V30 |
| HD 24p, 25p, 30p | 50M I every 6 | "I every 6", frame rate not named | any for XAVC S |
| HD 50p, HD 100p | I every 2, I every 3 | both shown; closer together the camera aborts the recording | as stock |

Without "422" in the name a choice stays 8-bit 4:2:0, only with more data. For 4K in 4:2:2 10-bit (24p, 30p) use Pro 422 Advanced.
They call the 4K data rates "fine" but do not say that they looked at single frames, and early on they only counted decoder errors, which stay
at 0 on broken pictures. So test the 4K lines first on something with very fine detail (a brick wall, leaves), all-intra above all.

## Use

1. Stop recording. MENU: File Format **XAVC S 4K** with **100M**, or **XAVC S HD** with **50M** (100p: **100M**). 25p, 50p and 100p need PAL.
2. MENU, tab **MODS**: **Pro 422 Advanced**, **6K 24p/30p** and **Open Gate 3:2** must be OFF.
3. Open **Encoder Modes**, choose the lines you want, then **Mod Status: ON**. The page must say ON, not ERR.
4. Record 20 seconds of something unimportant. Check it on the Mac: `~/a7iii-lab/dev/port/encoder/check-clip.sh CLIP.MP4` shows the format, the
   data rate and damaged frames. If it says yuv420p where you chose a 422 line, the mod was not active.
5. When you are done: mod OFF. With the battery out for 10 seconds everything is Sony's again as well.

## If the page says ERR

- **Right after ON:** it refused and changed nothing. Press once to clear the ERR, fix the cause, press again. The cause is nearly always one
  of the three mods in step 2, or a running recording.
- **Right after OFF:** it is still in the camera. The line in the list says what to do: `Encoder: stop recording first`, or
  `Encoder: pull the battery`.

The reason is in `/tmp_bt/mods/encoder_modes.log`: `em_pro422_on`, `em_6k_on`, `em_opengate_on`, `em_rec_refused`, `em_unexpected`.

## With other mods

| Mod | They share | What happens (tested with the real code of both) |
|---|---|---|
| Pro 422 Advanced | 4K 24p, 4K 30p, HD 24p, HD 30p | Pro 422 on: we refuse. We are on with one of these four lines: Pro 422 refuses. Only 4K 25p, HD 25p, 50p, 100p in use: Pro 422 can be switched on after us. Its HD 60p choice with v7h shares nothing with us. |
| 6K 24p/30p | HD 24p, 25p, 30p | 6K on: we refuse. We are on with one of these lines: 6K refuses. With only other lines in use it can be switched on after us. |
| Open Gate 3:2 | 4K 24p, 25p, 30p | Open Gate on: we refuse. We are on with a 4K line: Open Gate refuses. With only HD lines in use it can be switched on after us. |

While one of them is on, a change on our page is not taken over although the page shows it. OFF still works then and leaves their values alone.

## Left out, and why

- **4K 4:2:2 at 25p** (and all their 4K 4:2:2 commands): their clips are damaged. Their command changes the picture size of the 25p row and the
  wrong channel row, so the camera opens the recorder for 8-bit and feeds it 10-bit. A corrected version is possible but nobody has tried it.
- **All-intra at 30p** (30 I-frames a second): not tested. At 50 a second their camera aborts the recording, 33 held.
- **HD 60p and 120p:** Pro 422 Advanced has them.
- **6K 25p:** the picture is tiled. **Everything that writes to the camera's permanent memory:** never.

## Checked how

- Read: every original byte against `av-cam.bin` 4.04. By machine: whole rows equal to what their sources write, except three stated
  differences (HD 24p/25p/30p: 64 bit/s lower, so that Pro 422 and 6K recognise a foreign value; HD 25p 4:2:2 also sets the channel row,
  with the bytes the 6K mod uses there; at 50p they set both themselves). The 194M 4:2:2 values are read from their `flash_bundle`; nothing of it was run.
- Simulated: the mod's own machine code on the real firmware image, 16 tests under both loaders (`run_tests.sh`): every choice, every change,
  OFF, recording, all refusals, every possible failed write, and random use together with Pro 422 and 6K. 11 faults built in on purpose were all noticed (`../mutants.sh`).
- **Not checked:** anything that needs the encoder itself, so picture, data rate, card, heat and long clips. A wrong value could spoil or stop
  a recording, or freeze the camera until the battery is out. Nothing is written to permanent memory.

Build: `build_encoder_modes.py`, values: `gen_em_table.py`. Changed version of amjadnab's work, which is based on Arcane Lantern's work
<https://github.com/ArcaneLantern>. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>. Copyright (C) 2026 amjadnab.
GPL-3.0-only with additional terms: `LICENSE`, `NOTICE`.
