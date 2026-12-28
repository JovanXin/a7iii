# setup_app: the Mac app "A7 Mods" (sources app/setup/mac)
(newest state on top)

## 25 Dec, 13:50: done; works with the real `setup.py`, loader and looks tool (the camera is simulated)
**To install:** `tools/release.sh` (without `NO_SETUP`) takes `build/A7 Mods.app` and the sources; first copy the loader files as `setup_backend.md` says. Until `tools/setup` is in the mods folder the app only says that it is missing.
- `python3 test_app.py`: 60 tests, about 3 minutes, no window on the screen. The class `Real` runs the app in a copy of the mods folder with the real `setup.py`, the lab's pack with the real button mods, the real loader
  (its `--simulated` mode, no USB) and the real looks tool: change the setup, make the pack, load it (the command of `load-command` runs unchanged in /bin/sh, without root), see the result, read the logs, add and take out a look.
- Pictures: `shots/` (24, drawn with the real backend; the release leaves this folder out). `python3 test_app.py pictures [FOLDER] [real]`, `... states FOLDER [dark]` for everything in between (loading, all results, sheets, errors).
- The normal start (without test switches) was tried twice, hidden (`open -g -j`) while the screen was locked: with stand-ins, and with nothing set at all. It found ~/a7iii-mods, no window reached the screen, the mods folder stayed as it was.
- Found and fixed today: quitting with an unsaved change could hang; the app closed and opened again while macOS's password window is still open now waits for it instead of offering a second load; a load that a restart
  of the Mac cut off is shown as "not certain" instead of "loading"; a helper that ends without a report is "not certain" too, not "nothing was sent"; `mods` is read again after `build` (Film Sims 3D with an own look in it
  is "only simulated"); a pack without button mods has a page Buttons that says so; page titles stay readable while a page scrolls; a line for the Terminal has a Copy button.
- **Never tried:** a real camera on USB, macOS's real password window (its script was only compiled with `osacompile`), the two open panels. The USB and disk notifications were tried with a small RAM disk only.
- Two early test runs (about 12:20 and 12:23) put sheets on the real screen while it was locked and off. Since then every test window sits 20000 points away, and the tests check that nothing is on the screen.

## 25 Dec, 13:05: 49 tests pass with the stand-ins (`python3 test_app.py`, about 2.5 minutes); next: the real `setup.py` in a copy
- `test_app.py` has the test classes: Pages, MySetup, LooksAndTests, Camera, Loading, Closing, ModsFolder, BadBackend, Promises.
- Found by the tests and fixed: the app could hang for good when it was quit with an unsaved change from inside a task (now it always answers macOS within 6 seconds); the dark red
  behind "Doesn't work" had too little contrast (2.8, now 3.4); list rows had no role for VoiceOver.
- Samples taken over from `dev/port/setup/samples` again (12:44). The packs installed at 12:41 have 28 mods and **no button mods yet**: the page Buttons says so.

## 25 Dec, 12:35: the app is built and works with the stand-ins; pictures being checked, tests not written yet
- `app/setup/mac/build.sh` makes `build/A7 Mods.app` (no warnings). Sources complete: Env, Types, Backend, Camera, Loading, Model, Style, RootView, six pages, App, Selftest, icon.swift.
- Stand-ins in `app/setup/mac/test/`: `fake_backend.py`, `fake_root.py`, `loader/*.jsonl` (recorded from the real loader's `--json` on its simulated camera), `samples/`.
- `python3 test_app.py pictures` draws the 24 pictures, `test_app.py states DIR` about 40 in-between states (first start, wrong USB mode, loading, results, sheets, warnings).
- Found and fixed: the Looks page pushed the window's content up; **sheets and popovers of a test window were put on the real screen by macOS** (runs of 12:18 to 12:23; the screen was locked and the display off since 07:19, so nobody saw them). Now every window of a test is moved 20000 points away; checked thousands of times while a sheet opened and closed.
- Still to do: the last wording and spacing fixes, tests in `test_app.py`, a run against the real `setup.py` in a copy, final pictures.

## 25 Dec, 11:55: started
Read SETUP.md, the loader (dev/port/release/a7m3_loader.py), the guide drafts. Plan: AppKit start-up with one window and a SwiftUI inside (own window delegate: asks before it closes while loading);
model and views apart; test window off the screen, commands on stdin (A7MODS_SELFTEST=1); own stand-ins for the backend, the root runner and the camera in app/setup/mac/test.
