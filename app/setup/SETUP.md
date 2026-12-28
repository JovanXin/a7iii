# A7 Mods: the Mac app that loads the mods and sets them up (contract between app and backend)
Owner, 25 Dec 2026: "Make it easy to use / able to map buttons and stuff to mod related settings (eg styles, luts, etc)" and "an app to help load all this and setup this".
The owner is no programmer: exact button steps, plain words, nothing to type in a Terminal.

Two parts, one interface:
- **Backend** `setup.py` + `mods.json` + tests, written in `dev/port/setup/`, installed to `<mods>/tools/setup/`. Python 3 standard library only (the looks tool is called as a program of its own).
- **App** `A7 Mods.app`, native SwiftUI, sources `app/setup/mac/`, built with `swiftc` like `app/mac/build.sh` does for A7 Monitor (no Xcode project), ad-hoc signed, installed to `<mods>/app/A7 Mods.app`.
`<mods>` = `/Users/jovanxin/a7iii-mods`. The app finds it two folders above itself, else `~/a7iii-mods`, else it asks. Never write into `<mods>` while building or testing: use a copy (stage) or stand-ins.

## 1. Calling the backend
`<mods>/.venv/bin/python -B -I <mods>/tools/setup/setup.py --mods <mods> COMMAND [arguments]` (falls back to `/usr/bin/python3` when `.venv` is missing).
Prints exactly one JSON object on stdout. `"ok": true`, or `"ok": false` with `"error"` (one plain sentence) and `"steps"` (list, may be empty). Exit code 0 or 1. Anything else goes to stderr. No command ever talks to the camera or needs a password; `load-command` and `logs-command` only hand over the text of a script.

| Command | Answer (besides ok) |
|---|---|
| `overview` | `packs`: list of PACK, `my`: {`exists`, `stale` (setup changed since the pack was made), `made` (ISO time or null)}, `python_ok`, `looks_ok` (looks tool set up), `problems`: [text] |
| `mods` | `groups`: [{`id`,`name`}], `mods`: list of MOD, in the order of the camera's MODS pages |
| `setup` | `setup`: SETUP (the saved one, or the default) |
| `save-setup` (SETUP as JSON on stdin) | `setup` as saved (cleaned), `warnings`: [text] |
| `build` | makes `experimental/my_pack` from the saved setup: `pack`: PACK, `changes`: [text] |
| `looks` | `looks`: list of LOOK (all 56 places), `own`: number of own looks |
| `add-look FILE NAME [--slot N] [--kind rec709\|slog3]` | `look`: LOOK, `kind`, `fit` (text: how close the camera comes), `preview` (path of the picture), `said`: [text] |
| `remove-look SLOT` | `look`: the author's look that is back |
| `tests` | `tests`: {mod id: {`state`: "works"\|"broken"\|"partly", `note`, `when`}}, `camera`: {`last_load`: {`when`,`pack`,`state`} or null} |
| `save-test ID STATE [NOTE]` | same as `tests`; STATE `none` removes it |
| `load-command PACK_ID OUT` | `script`: text of the shell script that Terminal runs (section 3), `out`: OUT |
| `logs-command OUT` | the same for reading the logs |

PACK = {`id`: "master"\|"my"\|"v2"\|"master-old"\|"usual", `name`, `what` (one sentence), `folder`, `version`, `mods` (number), `real` (number that ran on real A7 IIIs), `simulated`, `intact` (checksums fit), `main` (true for the three on the first page: master, my, v2)}
MOD = {`id` (file name without .mod), `name` (as on the camera), `group`, `page`, `place`, `by` ("abetllacer", "AlphaPrism-dev" or "us"), `tested`: "real" (its author's file, ran on real A7 IIIs) \| "real-elsewhere" (its author ran it, we did not) \| "simulated", `what` (one or two plain sentences), `how`: [steps], `needs`: [camera settings], `not_with`: [ids], `warning` (text or null), `kind`: "switch"\|"action"\|"button", `start_ok` (may be on right after loading), `start` (is on right after loading in the big pack), `options`: [{`id` (number of the item), `label`, `choices`: [text], `default` (number)}]}
SETUP = {`version`:1, `start`: [mod ids that are on right after loading], `options`: {mod id: {"item id": choice}} (only what differs from the pack), `buttons`: {"C1": choice, "C2":…, "C3":…, "Trash":…} (0 = Off), `favourites`: [look places, at most 12, in the owner's order]}
LOOK = {`slot` (1–56), `name`, `own` (true/false), `kind` (null or "rec709"/"slog3"), `preview` (path or null), `cube` (path or null)}

Files of the owner live in `<mods>/my/`: `setup.json`, `tests.json`, `looks/` (copies of the cubes and previews). Written all-or-nothing (temporary file, then rename). They are never deleted without a word.

## 2. My setup = a pack of its own
`experimental/my_pack` is made from `experimental/master_pack` (from `experimental/looks_pack` when own looks are in it) and differs only in: the default choice of options (byte 1 of a menu item, then the table's own checksum), the "on right after loading" flag (8) of mods with `start_ok`, the favourites list inside the button mods, and FilmSims3D.mod with own looks. Same length everywhere; checksums in libJit.so, manifest.json, run_a7m3_ram_test.py and SHA256SUMS as in `<mods>/tools/looks/camlooks/pack.py` (`build()`). After writing, the pack is read back and compared: every byte that differs from the base must be one of those. Mods that record, press the shutter, move the focus or change Sony's tables never get the flag.
A button mod is on right after loading exactly when its choice is not 0.
The mod file format: `dev/src/loader_big/` (header 68 B `<3I` "SMOD", version, flags; name[32]; `<6I` code_size, checksum of the code, bss, on, off, hook_count; hooks 40 B each; code; flag 4: RLC1 table; flag 32: SMNU table `<IBBHI` magic, item_count, bss_cfg_off, flags, cfg_call_off; items of 136 B: opt_count, default_val, 2 reserved, label[24], opts[6][18]; then fnv1a-32 of header and items).

## 3. Loading (only the app does this, only after the owner's click)
- Camera without root: IOKit class `IOUSBHostDevice`, vendor 0x054C, product 0x0C02 = Mass Storage (right one), 0x0C34 = PC Remote, 0x0C01 = Auto, 0x0336 = service mode, anything else = other mode. The app shows it live.
- Why Terminal: macOS 27.3 lets a program at the camera's USB connection (and its raw disk) only when an app that it knows is behind it. A program started with macOS's password window (`osascript … with administrator privileges`) has none, so it is refused, root or not; libusb then says "Other error" (-99). Seen on 26 December 2026. The same loader with `sudo` in a terminal window loads: then the app of that window is responsible for it. For a script opened this way that app is Terminal (asked macOS on 26 December 2026).
- The app writes `script` into its own temporary folder (0700), beside OUT and with the name OUT without `.jsonl` plus `.command`, mode 0700, and opens it: `/usr/bin/open -b com.apple.Terminal FILE`. `sudo` asks for the password in that window; the app never sees it, never asks for it, never stores anything about it. Tests NEVER open Terminal: they use a stand-in program (environment variable `A7MODS_ROOT_RUNNER`) that gets the same FILE.
- The script removes its own file first and stops when the file is gone already. So the app can give up waiting (half a minute) by removing it, and nothing starts behind the owner's back. Then it writes its process number to OUT.pid, says what it is for, and runs `cd <mods>` and `echo YES | /usr/bin/sudo -p … /bin/sh -c '… exec .venv/bin/python -B tools/loader/a7m3_loader.py load <folder> --json > OUT 2>&1'`. "YES" stands for the owner's click under the checklist. At the end it writes OUT.exit and says that the window can be closed.
- What the app reads from it: no OUT.pid and the file still there = Terminal did not open; OUT.pid and nothing in OUT = the password is being typed; OUT.exit with nothing in OUT = 130 stopped before the password (nothing happened), 1 `sudo` said no, anything else the loader did not start; the process is gone without OUT.exit = the window was closed (nothing in OUT: nothing happened; something in OUT but no result: UNKNOWN).
- A window that is closed during a load does not cut it in half: the loader ignores SIGHUP, the script lives on until it has written OUT.exit. Terminal asks first ("Do you want to terminate running processes in this window?"), then sends SIGHUP to everything in the window. Tried with the real Terminal, without a password and with the simulated camera: `mac/test_app.py terminal`.
- OUT holds one JSON object per line: `{"type":"say","text":…}`, `{"type":"progress","text":…,"share":0…1 or null,"done":bool}`, `{"type":"result","state":"INSTALLED"|"NOT INSTALLED"|"UNKNOWN"|"STOPPED"|"LOGS"|"NO LOGS","why":…,"detail":…,"steps":[…],"notes":[…]}`. Lines that are no JSON are shown as text. The app reads the file while it grows and ends when OUT.exit is there.
- While Terminal waits for the password, the app says what to do there and has a button that brings the window to the front. macOS may ask once whether "Terminal" may access files on a removable volume: that is the camera, so Allow.
- While loading: the app can't be closed (it asks), keeps the Mac awake, never stops the loader. Opened again, it goes on watching.
- The camera's disks (media name "DSC", protocol USB) may show up when cards are in: the app says "Take both cards out" and unmounts them with `diskutil unmountDisk` first, so nothing is lost.

## 4. Pages of the app
Window about 980 × 680, sidebar with six entries, light and dark, SF symbols, system font, one accent colour; no slogans, no decoration without a job.
1. **Load.** Three packs as cards (Big pack, My setup, The author's 12), each with "12 ran on real cameras, 16 only in the simulator" in its own numbers. Then the checklist in fixed order, each step with a circle (done = filled with a check, active = strong ring, later = muted), live where the app can see it: battery half full; mods already in the camera? battery out for 10 seconds first; both cards out; Bluetooth off; MENU → Setup → USB Connection → Mass Storage; cable in (live: "Your A7 III is connected" / "The camera is on PC Remote; change it to Mass Storage"). One button "Load into the camera". Then progress, then the result in one sentence with the steps that follow (MENU once, last tab MODS).
2. **Mods.** List in groups with search; per mod: what it does, badge "Ran on real cameras" or "Only simulated so far", how to use it, needs, doesn't go with; "On right after loading" (only where allowed) and its options. Changes go into My setup; a bar says "My setup changed: Make the pack".
3. **Buttons.** C1, C2, C3 and Trash in a simple drawing of the camera's back and top (drawn in SwiftUI, no picture file); per button a menu with its actions; a note with the one step needed on the camera (that button "Not set" in Sony's Custom Key menu).
4. **Looks.** Drop a .cube file here; name, what it is for (normal picture or S-Log3), place; preview picture; list of all 56 with own ones first; star = favourite for the buttons (at most 12, order by dragging).
5. **Test.** One row per mod: Works / Partly / Doesn't work, and a note. Order = the safe order (their 12 first, then ours from the ones that only draw to the ones that press the shutter). Saved in `my/tests.json`.
6. **Help.** Battery-out reset in steps, three rules (one recording mod at a time; Film Sims 3D and Recipe Lab stay on until the battery comes out when the old loader is in; no switching while recording), Get the logs (needs the password, in Terminal as well), Open the folder, the guide.
Words: camera menu names exactly as on the camera. Never "Pre-Capture" for continuous shooting or the other way round. Say "only simulated" wherever it is so.
