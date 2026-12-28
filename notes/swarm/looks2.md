# looks2: Film Sims 3D + Recipe Lab, ours against theirs, and the restart hunt
(newest state on top)

## RESULT, 25 Dec 00:25

| mod / file | same bytes as theirs | our patch | reason | risk on the real camera |
|---|---|---|---|---|
| FilmSims3D.mod (158,844 B, f7e604d1) | yes | none | the proven fault is in the loader, not in the mod; our own extras never ran on a camera and stay out | low with the cured loader; OFF under the author's core.bin: medium (restart possible) |
| RecipeLab.mod (10,348 B, 9896e093) | yes | none | same | same |
| core.bin of our loader | no (own loader) | the cure below; joined build 2a5b58e8 = mine (cebb94d4) + the coordinator's switch_mod | proven fault: a processor runs the old jump with new bytes behind it | medium: never ran on a real kernel or camera, only in Unicorn |

**The fault.** The loader's hook is a jump with its address behind it. The jump comes from the instruction cache (may be old), the address from the data cache (always new). Whoever arrives while the place is
written, or at OFF even later until the old line is gone, jumps to Sony's bytes as an address: im.elf dies, the camera restarts. Both the author's core.bin (3795031f) and our old one (34028a28) have it.
Recipe Lab (+0) and Film Sims 3D (+0x14) sit in EventManager::push, which every thread runs all the time; our Shot Lab (+0x24) and Pre-Capture (+0x40) too.
**The cure** (core.c, mlv2_sys.h; MIT base, no GPL code). Only one aligned word, the first, changes while threads can reach the place; in between it is a short jump (b.w) over a 16-byte bridge in the unused hole of a library.
- ON: short jump, flush on every processor | wait until no thread stands behind it (PC from /proc/self/task/N/stat) | nops and address, flush | final jump, flush.
- OFF: short jump, flush | Sony's bytes behind it, flush | Sony's first word, flush. No waiting.
- Stores and first flush stay on one processor, then the others flush: the new words leave the data cache of the processor that wrote them first.
- 2-byte aligned places (Mods Tab Look 06ad59fe, one of Pre-Capture 06d35b22): two stores back to back (2 + 4 bytes), no flush in between. Wrong only if the line is thrown out exactly between the two.
- A thread inside the 12 bytes: at OFF always right. At ON it is waited for; asleep behind the first word: the short jump stays (does the same); asleep right between the first two instructions: nothing is written, press again.
- A thread inside the mod's code: the memory stays for good, and the next ON no longer reads the file over it (old loaders do).

**Numbers** (broken moments = another thread arriving at that moment can go wrong; dev/port/looks2/tests/hook_race.py, 2 processors, all 28 mods of the master pack, 14 have hooks)
| | author's core.bin | our old loader | cured (cebb94d4 and joined 2a5b58e8) |
|---|---|---|---|
| Recipe Lab ON / OFF / after OFF | 17 of 18 / 17 of 17 / broken | 10 of 11 / 10 of 10 / broken | 0 / 0 / fine |
| Film Sims 3D | 17 of 18 / 17 of 17 / broken | 10 of 11 / 10 of 10 / broken | 0 / 0 / fine |
| Shot Lab (3 places) | 51 of 52 / 51 of 51 / broken | 30 of 31 / 30 of 30 / broken | 0 / 0 / fine |
| Pre-Capture (5 places) | 85 of 86 / 85 of 85 / broken | 51 of 52 / 51 of 51 / broken | 5 of 172 / 5 of 122 / fine (only the 2-byte place) |
| all 14 mods with hooks | 11 mods run, all break (the other three are not in the fallback pack) | 620 | 20, all at the two 2-byte places |
Sony's real push() run with every picture of the place (off_race.py): our old loader 74 pictures kill the program, cured 0 of 512. Author's core.bin with this script: not finished.
Loader's own test: test_big.py 39 ok, 0 failed on both cured builds (with my new part 9: hook through the menu, second ON, new file, damaged file); our old loader fails 4 of part 9.

**Author's core.bin (fallback pack): may this mod be switched while the camera runs?** (from code and comments, no measurement)
| mod | ON | OFF | why |
|---|---|---|---|
| Recipe Lab | ok | **NO** | place in push(), every thread; its OFF posts events right before |
| Film Sims 3D | ok | **NO** | place in push(), every thread |
| Shot Lab (ours) | ok | **NO** | one of three places in push() |
| Pre-Capture (ours) | ok | **NO** | one of five places in push() |
| Wi-Fi Sync (ours) | ok | not while a picture is being written to the card | one place (ConPutWriteStill, 07e46074), run only then |
| Focus Lab (ours) | yes | yes | no hook by the loader |
| Open Gate 3:2 | not while recording | not while recording | menu layout + recorder thread; the mod writes 18 more places in libmpr itself, byte by byte (flush on every processor) |
| Full Touch Menu | yes | yes, no finger on the screen | two functions the touch code calls through the menu thread |
| Fn Tiles, Mods Tab Look | yes | probably | picture lookup and label text; the author writes "UI thread only", I did not prove it |
| Face Track 120p | yes | yes, not while recording | no hook, but writes 22 small places of a settings rule byte by byte, flush on one processor only; one of them (libObj +0xb500fe) spans two cache lines. Same with our loader |
| Pro 422 Advanced, 6K 24p/30p | not while recording | not while recording | data and code of the picture core, no hook; power switch OFF 5 s, then ON, is needed as the author says |
| Cinema HUD, Arri Curves, False Color | yes | yes | no hook: a callback pointer or tables of numbers, no program code |
Way out without OFF: Film Sims 3D / Recipe Lab on their STOCK look, or pull the battery at the end.

**Open.** (1) Real kernel: mmap over the hole, PCs in /proc, time of a switch (estimate 10-50 ms per look, none at OFF). In the coordinator's virtual camera run look in mod_loader.log: no hook_plain, hook_blind, hook_short; tgl_err 9 = press again.
(2) switch_mod (joined 00:18) lets a second thread switch mods and the loader has no lock: two switches at the same moment could take the same bridge. One busy word around toggle() cures that. Mods' on()/off() were also written for the menu thread.
(3) Real chance per OFF was never measured (guess 0.1 to 10 %). Tiny rest at ON where Sony's first word is two instructions (push +0x14, +0x24, +0x40, 069d1078, 06ad5a7c, 06e09448, 040b5204): guess 1 in 100,000 or rarer.
(4) cinema-update against main and 14 lines of cinema_settings.h: not compared.
**Files.** dev/port/looks2/loader_big (cure, build cebb94d4; the joined dev/src/loader_big is NEWER: do not copy core.c back, only test/test_big.py is still to be joined), tests/hook_race.py, tests/off_race.py.
GPL-3.0 (theirs, unchanged): dev/port/looks2/src/{film_sims_3d,recipe_lab,cinema_common} and components/*.mod.

---- older, newest last ----

## State 24 Dec, about 23:25
Started. Reading both sources.
- 23:27 **First strong suspect (both mods, both versions): the loader's OFF.** core.c `hooks_revert()` -> `patch_code_words()` writes the 12 hook bytes
  back from the end to the front while all threads run. First store kills the address word that the still active `ldr.w pc,[pc,#4]` jumps through.
  Any thread that calls EventManager::push in that moment jumps to 0x4608af02 (Recipe Lab) or 0x4620d136 (Film Sims 3D) = im.elf dead = restart.
  Only these two mods hook EventManager::push, the busiest function (every thread posts events through it). To prove in Unicorn.
- 23:29 **PROVEN (Unicorn, real core.bin of their pack v2 3795031f + real libObj push): `dev/port/looks2/tests/off_race.py`.** That core.bin is worse than the
  source: it writes the 12 hook bytes ONE BYTE AT A TIME, front to back, at ON and at OFF, no thread is stopped. 43 broken moments of 96. At OFF, from
  store 9 on until the cache flush reaches the other processor, every event posted there jumps through a half-written address = im.elf dies = restart.
  Same for OUR Shot Lab (push+0x24) and Pre Capture (push+0x40), and in principle every mod with a loader hook in busy code.
- 23:30 Read, not a cause as far as reading goes: GPU banner (Sony's rectangle batch at libObj +0x80a5f8 flushes itself when full; 256 bytes per rectangle); the
  picture-core hook uses no floating point registers and ~200 bytes of stack; push() holds no lock where both hooks sit (+0, +0x14).
  Open suspects: (b) Recipe Lab calls Sony's settings code from the key thread, (c) kit memory 0x04860000 written by the picture core later, (d) small ones.
- 23:31 **Goal changed by the coordinator:** one master pack on THEIR camera-tested versions. So: base = their source (ext/upstream_main), my part = the smallest
  patch that removes the proven restart cause. Our own extras only if they leave the drawing path alone. Name the build to load first, and why.
- 23:36 Base rebuilt here from their source, unchanged: **byte for byte their pack** (FilmSims3D f7e604d12a7a22e1, RecipeLab 9896e093e3cd3047). Work copy: dev/port/looks2/src.
  Fix idea (keeps the loader's ON as it is): the mod's own OFF puts Sony's 12 bytes back in a safe order BEFORE the loader looks; the loader then finds stock bytes and writes nothing.
- 23:40 **Second change by the coordinator:** also deliver a cured copy of our loader (dev/port/looks2/loader_big), test it with off_race.py for every mod that has a hook, and say which
  mods are safe to switch with the author's core.bin while the camera runs. Design: head of the hook only by ONE aligned 32-bit store, with a short jump (b.w) through a spare
  8-byte place near the library as the step in between; the other 8 bytes only while nobody runs or reads them; flush on both processors + a pause between the steps.
- 23:48 **Design of the cure (our loader), being written in dev/port/looks2/loader_big/core.c:** (a) store and first cacheflush pinned to ONE processor, then the others (the old loop can start on a
  processor that does not hold the new words: if cacheflush really works on the calling processor only, as their comment says, processor 0 can keep the OLD jump after OFF). (b) ON: head -> b.w over a
  "bridge" (16 bytes: ldr.w pc,[pc] + address, in a page put over the no-access hole that ld.so leaves in every library, never over an anonymous one = stack guard/heap) -> all flush ->
  wait until no thread stands inside (field 30 of /proc/self/task/N/stat) -> tail -> flush -> final jump. (c) OFF: head -> b.w -> flush -> Sony's tail -> flush -> Sony's head. (d) the code
  of a mod is not read over itself at the next ON when it is unchanged. No bridge or no block (mods' tests) = the old way. FS3D's hook in the picture core = pointers only (one word each, code read back first): no cure needed.
- 23:54 **Cured loader built (26,232 B) and the general race test works** (dev/port/looks2/tests/hook_race.py CORE.bin MOD...): Recipe Lab + Film Sims 3D: author's core.bin 81 broken moments, our old
  loader 53, cured loader 0, also with a thread standing at every one of Sony's instructions inside the place. Next: all mods, 2/4 processors, --broadcast, then test_big.py.
- 23:57 **Cured loader, build cebb94d4 (26,264 B): 0 broken moments at every 4-byte aligned place of all mods with a hook** (ours 9 mods, theirs 6), 2 and 4 processors, cacheflush local or
  broadcast, a thread standing at every Sony instruction inside (leaving after a few looks, or asleep there for good: then the short jump stays, or, right between the first two instructions, nothing is written: log
  tgl_err 9, press again). Left: the two places that are only 2-byte aligned (ModsTabLook 06ad59fe, Pre Capture 06d35b22): two stores back to back, wrong only if the cache line is thrown out exactly between them.
- 00:05 **Sony's real push() with every picture the cache model allows** (dev/port/looks2/tests/off_race.py CORE.bin): cured loader 0 of 512 pictures break it (Recipe Lab, Film Sims 3D, Shot Lab
  push+0x24, Pre Capture push+0x40; ON, OFF and after OFF); our old loader: 74 kill the program (jump to 4608af02, 4620d136, 47980028, fb7ff7fe = Sony's own bytes read as the address).
  dev/src/loader_big/test/test_big.py with the cured core.bin: 0 failed. To do: mods' own tests with it, second-ON test, virtual camera, old loaders' table.
- 00:12 (coordinator) cebb94d4 is now in dev/src/loader_big too; the old build lies in t/bak/loader_big_old. The mods' own tests and the virtual camera run with the master pack are the coordinator's. Mine: second-ON test, table for the author's loader, report.
- 00:14 **Second ON tested** (part 9 of dev/port/looks2/loader_big/test/test_big.py, needs nothing new; the test file is the only thing that changed, core.bin stays cebb94d4): with the cured loader the code
  of a mod that was OFF is not written again (0 writes, same address, data cleared, damaged or new file: old copy stays whole); our old loader reads the file over the code that a thread may still run (4 FAIL). 39 ok, 0 failed.
- 00:18 **HDMI 4K Info (new in the master pack, two places in two libraries far apart) looked broken with the cured loader ("hook_plain"): the fault was in my test, not in the loader.** Unicorn 2.1.4 with a memory-write hook: a store inside an IT
  block leaves the condition on for the NEXT block, which then skips up to three instructions (minimal proof: scratch it_bug2.py; same core.bin without that hook finds both holes: pages 1394e000 and 074e3000). hook_race.py now clears the IT bits in CPSR
  in its write hook and keeps the lines of every bridge page. Result: cured 0 broken moments, our old loader 48. **core.bin unchanged: cebb94d4.** Whoever writes a Unicorn test with UC_HOOK_MEM_WRITE should know this.
