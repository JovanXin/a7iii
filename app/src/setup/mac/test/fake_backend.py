"""Stand-in for <mods>/tools/setup/setup.py, for test_app.py: the answers of the contract (app/setup/SETUP.md), kept in <mods>/my/.
Every call goes into <mods>/calls.jsonl. <mods>/fake.json says what goes wrong: {"hang": ["build"], "rubbish": ["mods"], "refuse": {"save-setup": "..."}, "slow": {"build": 2}, ...}"""
import atexit, datetime, json, os, shutil, sys, time
from pathlib import Path

home, command, args = Path(sys.argv[2]), sys.argv[3], sys.argv[4:]
data = Path(os.environ["FAKE_SAMPLES"])
my = home / "my"
my.mkdir(exist_ok=True)


def read(name, other):
    f = my / name
    return json.loads(f.read_text()) if f.exists() else other


def write(name, what):
    (my / (name + ".new")).write_text(json.dumps(what, indent=1))
    (my / (name + ".new")).rename(my / name)


def sample(name): return json.loads((data / f"{name}.json").read_text())


def answer(**more):
    print(json.dumps({"ok": True, **more}))
    sys.exit(0)


def no(error, *steps):
    print(json.dumps({"ok": False, "error": error, "steps": steps}))
    sys.exit(1)


plan = json.loads((home / "fake.json").read_text()) if (home / "fake.json").exists() else {}
given = sys.stdin.read() if command == "save-setup" else ""
with open(home / "calls.jsonl", "a") as f:
    f.write(json.dumps({"command": command, "args": args, "input": json.loads(given) if given else None, "argv0": sys.argv[0], "pid": os.getpid()}) + "\n")
begun = time.time()
atexit.register(lambda: open(home / "times.jsonl", "a").write(json.dumps({"command": command, "begin": begun, "end": time.time()}) + "\n"))
time.sleep(plan.get("slow", {}).get(command, 0))
if command in plan.get("hang", []): time.sleep(600)
if command in plan.get("rubbish", []): print("Segmentation fault\n{\"ok\": tru"); sys.exit(0)
if command in plan.get("empty", []): sys.exit(1)
if command in plan.get("crash", []): raise RuntimeError("stand-in crash")
if command in plan.get("flood", []): sys.stdout.write("x" * (40 << 20)); sys.exit(0)
if command in plan.get("refuse", {}): no(plan["refuse"][command], "Close other programs.", "Try again.")

mods, default = sample("mods"), sample("setup")["default"]
setup, own, pack = read("setup.json", default), {int(k): v for k, v in read("looks.json", {}).items()}, read("pack.json", None)


def packs():
    all = sample("overview")["packs"]
    if pack is None and not plan.get("my_listed", False): all = [p for p in all if p["id"] != "my"]
    for p in all:
        p["folder"] = str(home / "experimental" / p["id"])
        if p["id"] in plan.get("damaged", []): p["intact"] = False
    return all


def tests(): answer(tests=read("tests.json", {}), camera={"last_load": plan.get("last_load")})


def looks():
    all = sample("looks")["looks"]
    for l in all: l.update(name="GR_SoftMono" if l["own"] else l["name"], own=False, kind=None, preview=None, cube=None)
    return [own.get(l["slot"], l) for l in all]


if command == "overview":
    answer(packs=packs(), my={"exists": pack is not None, "stale": pack is not None and pack != [setup, len(own)], "made": "2026-12-25T12:30:00-08:00" if pack else None},
           python_ok=plan.get("python_ok", True), looks_ok=plan.get("looks_ok", True), problems=plan.get("problems", []))
elif command == "mods":
    if plan.get("no_buttons"): mods["mods"] = [m for m in mods["mods"] if m["kind"] != "button"]
    answer(groups=mods["groups"], mods=mods["mods"])
elif command == "setup": answer(setup=setup, default=default, warnings=plan.get("warnings", []))
elif command == "save-setup":
    s, known, warnings = json.loads(given), {m["id"]: m for m in mods["mods"]}, []
    for m in s["start"]:
        if not known[m]["start_ok"]: warnings.append(f"{known[m]['name']} may not be on right after loading.")
    s["start"] = [m for m in s["start"] if known[m]["start_ok"]]
    s["favourites"] = s["favourites"][:12]
    write("setup.json", s)
    answer(setup=s, warnings=warnings + plan.get("warnings", []))
elif command == "build":
    write("pack.json", [setup, len(own)])
    names = {m["id"]: m for m in mods["mods"]}
    changes = [f"{names[m]['name']}: " + ", ".join(f"{names[m]['options'][[o['id'] for o in names[m]['options']].index(int(i))]['label']} is changed" for i in o) for m, o in setup["options"].items()]
    changes += [f"{b}: {names['Button' + b]['options'][0]['choices'][c]}" for b, c in setup["buttons"].items() if c]
    answer(pack=next(p for p in sample("overview")["packs"] if p["id"] == "my"), changes=changes or ["Nothing"])
elif command == "looks": answer(looks=looks(), own=len(own))
elif command == "add-look":
    file, name, more = Path(args[0]), args[1], dict(zip(args[2::2], args[3::2]))
    if not file.exists(): no("The file cannot be read.")
    if "LUT_3D_SIZE" not in file.read_text(): no(f"{file.name} is not a .cube file with a 3D table.", "Export it again as a 3D LUT with 33 points.")
    slot, kind = int(more.get("--slot", next(n for n in range(29, 57) if n not in own))), more.get("--kind", "rec709")
    preview = None
    if (data / "preview.png").exists(): preview = str(my / f"{slot}.png"); shutil.copy(data / "preview.png", preview)
    look = {"slot": slot, "name": name, "own": True, "kind": kind, "preview": preview, "cube": str(my / file.name)}
    own[slot] = look
    write("looks.json", own)
    answer(look=look, kind=kind, fit="very close: average colour error 0.4 in photos and 1.0 in movies (1 is the smallest difference you can see side by side)", preview=preview,
           said=[f"{file.name}: 33 x 33 x 33 colours", "Made for finished pictures (Rec.709)." if kind == "rec709" else "Made for S-Log3.", f"{name}: place {slot} of 56"])
elif command == "remove-look":
    if int(args[0]) not in own: no("There is no look of yours in that place.")
    del own[int(args[0])]
    write("looks.json", own)
    answer(look=next(l for l in looks() if l["slot"] == int(args[0])))
elif command == "tests": tests()
elif command == "save-test":
    all = read("tests.json", {})
    if args[1] == "none": all.pop(args[0], None)
    else: all[args[0]] = {"state": args[1], "note": args[2] if len(args) > 2 else "", "when": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    write("tests.json", all)
    tests()
elif command in ("load-command", "logs-command"):
    if not plan.get("python_ok", True): no("The loader's own Python is missing, so nothing can be loaded yet.", "Open Terminal and paste this line:", f"cd {home} && python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt")
    out = args[-1]
    what = f"load experimental/{args[0]}" if command == "load-command" else "logs"
    answer(command=f"cd {home} && echo YES | /usr/bin/env SUDO_UID=501 SUDO_GID=20 .venv/bin/python -B tools/loader/a7m3_loader.py {what} --json > '{out}' 2>&1; echo $? > '{out}.exit'",
           prompt="A7 Mods puts a pack into your camera's memory. It needs your Mac password to take over the camera's USB connection.", out=out)
else: no(f"Unknown command {command}.")
