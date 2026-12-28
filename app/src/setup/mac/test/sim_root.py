#!/usr/bin/python3
"""Stand-in for macOS's password window that does run COMMAND, unchanged and in /bin/sh as the window would, but as the same user and without a camera:
in the copy of the mods folder that test_app.py makes (RealStage) the loader's Python has a simulated camera in place of USB. Anything else is refused."""
import json, os, shlex, subprocess, sys, time
from pathlib import Path

command, prompt = sys.argv[1:]
plan = json.loads(Path(os.environ["FAKE_ROOT"]).read_text())
stage = Path(plan["stage"])
if not command.startswith(f"cd {shlex.quote(str(stage))} && ") or "--simulated" not in (stage / ".venv/bin/python").read_text(): sys.exit("not a stage")
with open(plan["calls"], "a") as f: f.write(json.dumps({"command": command, "prompt": prompt, "pid": os.getpid(), "group": os.getpgrp()}) + "\n")
time.sleep(plan.get("password", 0.3))
sys.exit(subprocess.run(["/bin/sh", "-c", command], cwd="/", env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(stage), "SIM_ROOT": "1", "SIM_CAMERA": plan.get("camera", "")}).returncode)
