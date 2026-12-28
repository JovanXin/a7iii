# modes (24 Dec, finished): 6K, Face 120p, Pro 422 Advanced/Bitrate, movie NR, SD boot, TV nag, LV probe

## For the master pack: take THEIR three mods unchanged
| Mod | Same bytes as theirs | Our patch | Reason | Risk on the real camera |
|---|---|---|---|---|
| 6K 24p/30p (Sixk2430, 462a18e6) | yes (rebuilt from source = MLV2.TAR) | none by default; optional patch_6k_og | switches on over Open Gate (proven in simulation) | low if only one recording mod is on; medium if both are |
| Face Track 120p (9af3f91d) | yes | none | ours only guards misuse and fixes the ERR page | low; do not combine with Open Gate |
| Pro 422 Advanced (39aac775) | yes | none | same | low for 4K 200M and HD rows they tested; 422 100M rows not camera-tested (their README) |
| Pro 422 Bitrate (130048b3), NoTvNag (52a0210f), LvProbe (7107d8ca) | yes, = their components/ (not in the 12-mod pack) | none | source differs from ours only in path settings | not loaded |
| movie_nr, sd_boot | not rebuilt (no file in their pack) | none | only path settings differ | not loaded |

- Optional guard: dev/port/modes/patch_6k_og/ (sixk_og.patch, components/Sixk2430.mod 2320 B ebf336c4..., GPL-3.0 from their file).
  Their 10 tests + test_og_guard.py pass. Page still says ON after the refusal (their loader ignores the answer). Never on camera.
  Not patched: 6K over Pro 422 with 4K 24p on Stock (needs a bigger patch, ON and OFF).
- Both loaders: their .mods do not touch loader records (only read), not run by me under either loader.

## Guide steps for their unchanged mods (from their README + source; not tried by us on a camera)
- ONE recording mod at a time at first. The MODS page can say ON/OFF although the mod refused: judge by a test clip / log.
- After loading: press MENU once and close it (their step; missing in GUIDE_TAB.md).
- Stuck / "pull the battery": use their Full Cold Reset (battery out, switch ON 5 s, OFF, wait 10 s, battery in). GUIDE_TAB says just "battery out 10 s".
- Pro 422: Movie, NTSC. 4K rows need XAVC S 4K 24p/30p 100M (not 60M); HD 24p/30p need 50M; HD 60p 50M; HD 120p 100M.
  HD 60p is 194M+v7h BY DEFAULT: 4K-only users set HD 60p Stock first, else power OFF 5 s ON (also when removing it). Source agrees (p4a_cycle).
- v7h: APS-C/Super 35mm On (not Auto). Source does not check this; their instruction.
- 6K: Pro 422 and Open Gate OFF (Open Gate off from Playback); if v7h was on, power cycle first; XAVC S HD 24p/30p 50M; ON; power OFF 5 s ON.
  Same after OFF. Never 4K while ON (source header agrees).
- Open Gate + Pro 422: only XAVC S 4K 24p 100M; never switch to 30p/HD while Open Gate is ON. After any power cycle with Open Gate ON:
  Playback once, then half-press. Not together with 6K or Face Track 120p (their Open Gate source refuses both).
- Face 120p: ON, then MENU Face/Eye Prty in AF On, Face Dtct Frame Dsp On; change Record Setting and back if no frame.
- Camera cannot play 4:2:2 clips; VLC / Resolve; Premiere with hardware decoding off (encoder helper: relevant to the "corrupt 4K" report).
Nothing differs where the source contradicts them; where we differed, our text was missing steps (record setting per row, NTSC, APS-C,
Playback repair, cold reset). Corrected copies of OUR READMEs (for our fixed mods): dev/port/modes/readme/.

## Our changes compared (only 3 C files differ; tables and write code are byte-identical to theirs)
| Change of ours | Fault proven how | Verdict |
|---|---|---|
| 6K refuses over Open Gate | simulated, their build fails the test; static | nice/needed only for misuse |
| 6K refuses over Pro 422 rows with 4K 24p Stock, OFF leaves 15 shared rows | simulated | nice, misuse only |
| Face 120p refuses over Open Gate; checks av-cam before writing libs | static; second needs wrong firmware | nice |
| ERR page after refused ON (mod_shown.h, writes 1 byte of loader record) | virtual camera | nice; not worth leaving tested bytes |
| ERR after refused OFF (mod_off_kept.h, edits loader record) | virtual camera, causes made from outside | not worth it for these three |

## Tests
Ours 22/22, 8/8, pro422 all OK; theirs 6K 10/10 and face 3/3 pass on our builds and on their own. Theirs pro422 test: 12 of 18
fail on THEIR OWN build here (camera dumps missing, my stand-ins not enough; not diagnosed) - no verdict from it.
