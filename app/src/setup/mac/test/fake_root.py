#!/usr/bin/python3
"""Stand-in for macOS's password window and the loader behind it (A7MODS_ROOT_RUNNER). It gets COMMAND and PROMPT, never runs COMMAND, and writes
a report as the real loader does (test/loader/*.jsonl were recorded from it on its simulated camera). FAKE_ROOT names a file: {"how": "success", "pace": 1, "password": 0.5}"""
import json, os, sys, time
from pathlib import Path

command, prompt = sys.argv[1:]
plan = json.loads(Path(os.environ["FAKE_ROOT"]).read_text())
how, pace = plan.get("how", "success"), plan.get("pace", 1)
with open(plan["calls"], "a") as f: f.write(json.dumps({"command": command, "prompt": prompt, "pid": os.getpid(), "group": os.getpgrp()}) + "\n")
time.sleep(plan.get("password", 0.5))      # the owner types
if how == "cancel": sys.exit(1)
if how == "cancel-text": sys.exit("0:112: execution error: User canceled. (-128)")
if how == "wrong": sys.exit("0:112: execution error: The administrator user name or password was incorrect. (-60007)")
if how == "silent": sys.exit()
if how == "strange": sys.exit("0:112: execution error: An error of type -10810 has occurred. (-10810)")

out = command.rsplit("> '", 1)[1].rsplit(".exit'", 1)[0]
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
