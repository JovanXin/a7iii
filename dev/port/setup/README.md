# tools/setup: what the Mac app A7 Mods asks about the mods
`setup.py` reads the packs in `experimental/`, keeps the owner's setup in `my/`, makes the pack `experimental/my_pack` ("My setup") and writes the script that loads a pack in Terminal. It never talks to the camera and never needs a password.
Call it from the mods folder: `.venv/bin/python -B -I tools/setup/setup.py --mods . COMMAND` (`/usr/bin/python3` works too). The answer is one JSON object: `"ok": true` with the data, or `"ok": false` with `error` and `steps`. The exit code is 0 or 1.
- To look: `overview`, `mods [PACK]`, `setup`, `looks`, `tests`. PACK is `master`, `my`, `v2`, `master-old` or `usual`.
- My setup: `save-setup` takes the setup as JSON on stdin, `build` makes the pack. `my/setup.json` holds only what differs from the big pack.
- Own looks: `add-look FILE.cube NAME [--slot 1-56] [--kind rec709|slog3]`, `remove-look PLACE`. The looks tool in `tools/looks` does the work.
- Marks for tests on the camera: `save-test MOD works|partly|broken|none [NOTE]`.
- Loading: `load-command PACK OUT` and `logs-command OUT` only write a script, they run nothing. The app opens it in Terminal, where `sudo` asks for the password; macOS 27 does not let a program that an app starts with macOS's password window at the camera's USB connection. The loader's report goes to OUT, the script's number to `OUT.pid` and its end to `OUT.exit`. Without the app, `./load-mod.sh my` in Terminal loads My setup.
- `mods.json` holds the words about each mod and whether its program ran on a real camera. Names, options and starting values always come from the pack.
- Tests: `.venv/bin/python -B tools/setup/test_setup.py`. They work in temporary folders only, with a simulated camera, and take about a minute.
