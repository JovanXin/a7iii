#!/usr/bin/python3
"""For "test_app.py terminal": opens the script in the real Terminal (A7MODS_ROOT_RUNNER), in a window behind all others. In place of sudo this file runs
again: it shows the prompt, waits three seconds and goes on without any password, as the same user and with the simulated camera. That one window is closed
at the end, or, as the plan says, while it still waits for the password or in the middle of the load. What it showed goes into the plan's folder."""
import json, os, shlex, signal, subprocess, sys, time
from pathlib import Path

FIND = """on run argv
tell application "Terminal"
repeat with w in windows
try
if (count of tabs of w) is 1 and busy of tab 1 of w and tty of tab 1 of w is (item 1 of argv) then return id of w
end try
end repeat
end tell
end run"""
CLOSE = """on run argv
tell application "Terminal"
set w to first window whose id is ((item 1 of argv) as integer)
set shown to history of tab 1 of w
if (item 2 of argv) is "early" then set clean commands of tab 1 of w to (get processes of tab 1 of w)
close w saving no
return shown
end tell
end run"""      # "early": something runs in it, and Terminal would ask first. The owner clicks Terminate there; this tells Terminal, for this tab alone, not to ask
THERE = """on run argv
tell application "Terminal" to return exists window id ((item 1 of argv) as integer)
end run"""

if len(sys.argv) == 2:      # from the app, with the file, as "open" would get it
    file, plan = Path(sys.argv[1]), Path(os.environ["FAKE_ROOT"])
    stage = json.loads(plan.read_text())["stage"]
    text = file.read_text()
    if f"\nif cd {shlex.quote(stage)}; then\n" not in text or text.count("/usr/bin/sudo ") != 1 or "--simulated" not in Path(stage, ".venv/bin/python").read_text(): sys.exit("not a stage")
    file.write_text(text.replace("/usr/bin/sudo ", f"{shlex.quote(os.path.abspath(__file__))} {shlex.quote(str(plan))} "))
    os.execv("/usr/bin/open", ["open", "-g", "-b", "com.apple.Terminal", str(file)])

folder, prompt, command, me = Path(sys.argv[1]).parent, sys.argv[3], sys.argv[4:], os.getpid()      # in Terminal, called as sudo is
plan, out = json.loads(Path(sys.argv[1]).read_text()), Path(command[-1])
when, over = plan.get("close", ""), lambda: Path(f"{out}.exit").exists()

def osa(text, *more):
    try: d = subprocess.run(["/usr/bin/osascript", "-e", text, *more], capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired: return "NO ANSWER"
    return d.stdout.strip() if d.returncode == 0 else "ERROR " + d.stderr.strip()

tty = os.ttyname(2)
if os.fork() == 0:      # whoever closes the window is not in it
    os.setsid()
    if os.fork(): os._exit(0)
    null = os.open("/dev/null", os.O_RDWR)
    for n in range(3): os.dup2(null, n)
    end, window = time.time() + 120, ""
    while not window and not over() and time.time() < end - 100: time.sleep(0.5); window = osa(FIND, tty)      # Terminal needs a moment to see that something runs in it
    underway = lambda: when == "load" and out.exists() and out.read_text().count('"progress"') > 4
    while when != "password" and not over() and not underway() and time.time() < end: time.sleep(0.1)
    if when == "end": time.sleep(3)      # the shell in the window ends as well
    early = not over(); shown = osa(CLOSE, window, "early" if early else "late"); time.sleep(1.5); there = osa(THERE, window)
    if there != "false" and not over(): os.kill(me, signal.SIGKILL)      # nothing may hang in a window that stays
    (folder / "window.txt").write_text(f"{shown}\n[window {window} closed {'before' if early else 'after'} the end, {'gone' if there == 'false' else 'STILL THERE'}]")
    os._exit(0)

def heard(number, _):
    with open(folder / "signals.txt", "a") as f: f.write(signal.Signals(number).name + " ")
    if when == "password": signal.signal(number, signal.SIG_DFL); os.kill(me, number)      # as sudo does while it waits for the password
for one in signal.SIGHUP, signal.SIGINT, signal.SIGTERM, signal.SIGQUIT: signal.signal(one, heard)
with open("/dev/tty", "r+b", buffering=0) as w:
    w.write(prompt.encode())
    if when == "password": w.read(1); sys.exit(1)      # sudo reads here as well, and nobody types
    time.sleep(3); w.write(b"\n")
for one in signal.SIGHUP, signal.SIGINT, signal.SIGTERM, signal.SIGQUIT: signal.signal(one, signal.SIG_DFL)
os.environ.update(SUDO_UID=str(os.getuid()), SUDO_GID=str(os.getgid()), SIM_ROOT="1", SIM_CAMERA=plan.get("camera", ""), HOME=plan["stage"])
os.execv(command[0], command)
