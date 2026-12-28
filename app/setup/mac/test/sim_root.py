#!/usr/bin/python3
"""Stand-in for Terminal that does run the script, in a window of its own (a pseudo-terminal), but as the same user and without a camera: in the copy of the
mods folder that test_app.py makes (RealStage) a stand-in asks for the password in place of sudo, "right" is typed there, and the loader's Python has a
simulated camera in place of USB. Everything else in the script stays as it is. Any other script is refused."""
import json, os, pty, shlex, sys, time
from pathlib import Path

file = Path(sys.argv[1])
plan = json.loads(Path(os.environ["FAKE_ROOT"]).read_text())
stage, script, sudo = Path(plan["stage"]), file.read_text(), shlex.quote(plan["sudo"])
if f"\nif cd {shlex.quote(str(stage))}; then\n" not in script or script.count("/usr/bin/sudo ") != 1 or "--simulated" not in (stage / ".venv/bin/python").read_text(): sys.exit("not a stage")
if os.fork(): os._exit(0)      # that was "open"
file.write_text(script.replace("/usr/bin/sudo ", sudo + " "))
pid, window = pty.fork()
if not pid:
    os.chdir("/")
    os.execve(file, [str(file)], {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(stage), "SIM_ROOT": "1", "SIM_CAMERA": plan.get("camera", "")})
shown = b""
while True:
    try: piece = os.read(window, 4096)
    except OSError: break
    if not piece: break
    shown += piece
    if shown.endswith(b"password: "): time.sleep(plan.get("password", 0.3)); os.write(window, b"right\n")
with open(plan["calls"], "a") as f: f.write(json.dumps({"script": script, "file": str(file), "shown": shown.decode(), "pid": pid}) + "\n")
