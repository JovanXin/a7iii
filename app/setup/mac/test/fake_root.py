#!/usr/bin/python3
"""Stand-in for Terminal and the loader behind it (A7MODS_ROOT_RUNNER). It gets the file that Terminal would open, never runs it, and writes what the script
and the real loader would write (test/loader/*.jsonl were recorded from the loader on its simulated camera). FAKE_ROOT names a file with what is to happen:
{"how": "success", "opens": 0, "password": 0.5, "pace": 1}, the times in seconds."""
import json, os, sys, time
from pathlib import Path

file = Path(sys.argv[1])
plan = json.loads(Path(os.environ["FAKE_ROOT"]).read_text())
how, pace, script, mode = plan.get("how", "success"), plan.get("pace", 1), file.read_text(), file.stat().st_mode & 0o777
if how == "noterminal": sys.exit("Unable to find application named 'com.apple.Terminal'")
if os.fork(): os._exit(0)      # that was "open"; the window goes on by itself
os.setsid()
if how == "neveropens": sys.exit()
time.sleep(plan.get("opens", 0))      # Terminal starts
try: file.unlink()
except FileNotFoundError: sys.exit()      # the app does not wait any more
out = str(file.with_suffix(".jsonl"))
Path(out + ".pid").write_text(f"{os.getpid()}\n")
with open(plan["calls"], "a") as f: f.write(json.dumps({"script": script, "file": str(file), "mode": mode, "pid": os.getpid(), "group": os.getpgrp()}) + "\n")
time.sleep(plan.get("password", 0.5))      # the owner types
if how == "cancel": sys.exit()      # the window is closed, and nothing is left of the script
if how in ("ctrl-c", "wrong", "silent", "strange"):
    Path(out + ".exit").write_text({"ctrl-c": "130\n", "wrong": "1\n", "silent": "0\n", "strange": "2\n"}[how])
    sys.exit()

lines = (Path(__file__).parent / "loader" / f"{plan.get('lines', how)}.jsonl").read_text().splitlines(True)
if how == "crash": lines = lines[:9] + ["Traceback (most recent call last):\n", "  File \"a7m3_loader.py\", line 1, in main\n", "MemoryError\n"]
if how == "killed": lines = lines[:9]
with open(out, "w") as f:
    for n, l in enumerate(lines):
        if n == plan.get("quiet_at"): time.sleep(plan["quiet"])
        half = len(l) // 2      # a reader may see half a line
        f.write(l[:half]); f.flush(); time.sleep(0.01 * pace)
        f.write(l[half:]); f.flush(); time.sleep(pace * (0.05 if '"progress"' in l else 0.35))
if how not in ("noexit", "killed"): Path(out + ".exit").write_text({"success": "0\n", "success2": "0\n", "logs": "0\n", "unknown": "3\n"}.get(how, "1\n"))
if how == "killed": os.kill(os.getpid(), 9)
