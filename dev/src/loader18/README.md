# Why the pack stays at 16 mods (24 Dec 2026)
Decided: 16 mods with the author's own `core.bin`. Nothing was patched, loaded or run for this; it comes from reading the file's machine code and the source, and from one comparison build that was not kept here.

**Our copy of the source does not belong to the loader in the packs.**
- Loader in every pack: 10,684 bytes, sha256 `3795031f...`, memory version 4 (its start code looks for 4 and writes 4).
- `ext/prism/tools/native_camera/mlv2/core.c`: memory version 6. Unchanged, with the flags of `build_macos.sh` (clang 22), it gives 22,336 bytes, sha256 `cd03b70d...`, and has features the pack's loader lacks (`radio_close`, `tgt_*`, `oril_id`). So it is not only the compiler, and a new `MAX_MODS` there would make a different loader.

**Where numbers 17 and 18 would land in version 4** (offsets in the loader's one memory block)
| Table | Room for 16 | What 17 and 18 would overwrite |
|---|---|---|
| Menu entries, 40 bytes each | 0x204 to 0x483 | 0x484: the two settings-page entries |
| Pointers to the menu entries | 0x4e0 to 0x51f | 0x520: the pointers to those settings pages |
| Mod records, 0x644 bytes each | 0x528 to 0x6967 | 0x6968: the list new mods are read into |
| Order of the list, 2 bytes each | 0x13a98 to 0x13ab7 | 0x13ab8: the "inside a folder" mark |

As it is, the loader stops reading at 16: a 17th file is left out without a message. `build_lab_pack.py` and `load-mod.sh` refuse 17.

**What 18 would take: about 80 places in the machine code** (counted by reading)
- 10 compares with 16 (`notes/feasibility.md` says five), one fixed 16 and two range checks (0x50a, 0x1c30).
- 37 addresses behind the records, 5 of the folder mark, 4 for block size and version. It needs its own version number, or a version 4 loader takes the moved block for its own.
- 21 accesses to the settings pages (function 0x6ca) need newly written code: the new place is out of their reach.
- `mod_common/mod_off_kept.h` and `core_sim.py` expect version 4 with 16 records and would have to follow.

**Cleanest way, if it ever matters:** find the older version 4 source (our copy of the repo has one commit only) and its compiler, rebuild `3795031f...` byte for byte, then change the constant. Every way gives a loader that has not run on a real camera; the author's has.
