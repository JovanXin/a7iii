"""The commands behind ./add-look.sh"""
import base64
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

from . import cube as cubes
from . import fit, pack, pictures, table
from .talk import Stop, fail, say

TOOL = Path(__file__).resolve().parents[1]
REPO = TOOL.parents[1]
PACKS = REPO / "experimental"
OUT = "looks_pack"
PREFERRED = ("master_pack", "final_update", "final_update_v2")      # the order of ./load-mod.sh: our own pack, then the usual one
SPARE = (29, 33, 34, 3, 7, 8, 48, 30, 32, 28)                    # extra black-and-white looks and second versions of others

HELP = """Puts your own .cube looks into Film Sims 3D and builds a pack for the camera. Nothing is sent to the camera.

  ./add-look.sh MyLook.cube                          adds a look, named like the file
  ./add-look.sh MyLook.cube "My Look"                ... with this name on the camera (at most 25 letters and digits)
  ./add-look.sh MyLook.cube --replace "GR_Vivid"     ... in the place of this look (name or number from --list)
  ./add-look.sh A.cube "Look A" B.cube "Look B"      several at once; what follows a cube belongs to it
  ./add-look.sh --list                               all 56 places
  ./add-look.sh --restore                            the author's looks back in every place
  ./add-look.sh --restore "My Look"                  ... only in this one

  --slog3 or --rec709   after a cube: what it is made for, if the tool guesses wrong
  --photo FILE          the photo for the comparison picture (otherwise one of your newest from ~/Pictures)
  --base FOLDER         the pack to start from (otherwise the one that ./load-mod.sh loads); alone: moves your looks to that pack
  --out FOLDER          where to write the new pack (otherwise experimental/looks_pack)
"""


class Job:
    def __init__(self, path):
        self.path, self.name, self.replace, self.kind = Path(path).expanduser(), None, None, None


def _arguments(argv):
    jobs, options, words = [], {}, list(argv)

    def value(flag):
        if not words or words[0].startswith("--"):
            raise Stop(f"{flag} needs something after it. ./add-look.sh --help shows examples.")
        return words.pop(0)

    while words:
        word = words.pop(0)
        if word in ("-h", "--help"):
            options["help"] = True
        elif word == "--list":
            options["list"] = True
        elif word == "--restore":
            options["restore"] = []
            while words and not words[0].startswith("--"):
                options["restore"].append(words.pop(0))
        elif word in ("--photo", "--base", "--out", "--state"):
            options[word[2:]] = Path(value(word)).expanduser()
        elif word in ("--replace", "--slog3", "--rec709"):
            if not jobs:
                raise Stop(f"{word} belongs behind a .cube file.")
            if word == "--replace":
                jobs[-1].replace = value(word)
            else:
                jobs[-1].kind = word[2:]
        elif word.startswith("--"):
            raise Stop(f"{word} is not something this tool knows. ./add-look.sh --help shows what there is.")
        elif word.lower().endswith(".cube") or not jobs:
            jobs.append(Job(word))
        elif jobs[-1].name is None:
            jobs[-1].name = word
        else:
            raise Stop(f"\"{word}\" is one word too many. A name with spaces needs quotation marks: \"My Look\"")
    if jobs and ("list" in options or "restore" in options):
        raise Stop("add looks, list them or restore them: one at a time, please.")
    return jobs, options


class Own:
    """Your looks: small files in my_looks/, put into every new pack."""

    def __init__(self, folder):
        self.folder, self.file = Path(folder), Path(folder) / "looks.json"
        data = json.loads(self.file.read_text()) if self.file.is_file() else {"base": None, "looks": {}}
        self.base, self.looks = data["base"], {int(k): v for k, v in data["looks"].items()}

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        new = self.file.with_suffix(".new")
        new.write_text(json.dumps({"base": self.base, "looks": {str(k): self.looks[k] for k in sorted(self.looks)}}, indent=1) + "\n")
        new.replace(self.file)

    def picture(self, place):
        return self.folder / f"{place:02d}.png"

    def place_of(self, name):
        return next((p for p, look in self.looks.items() if _same(look["name"], name)), None)


def _same(a, b):
    plain = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    return plain(a) == plain(b)


def _find_place(text, mod, own):
    """The number of a place, from a number or a name as --list shows it."""
    if text.strip().isdigit():
        n = int(text)
        if 1 <= n <= table.COUNT:
            return n
        raise Stop(f"there is no place {n}; they go from 1 to {table.COUNT}.")
    mine = own.place_of(text)
    if mine:
        return mine
    hits = [n for n, look in enumerate(mod.looks, 1) if _same(look.name, text)]
    if len(hits) > 1:
        raise Stop(f"\"{text}\" exists more than once: give the number instead, {' or '.join(map(str, hits))}.")
    if not hits:
        close = [f"{n} {look.name}" for n, look in enumerate(mod.looks, 1) if text.lower()[:4] in look.name.lower()]
        raise Stop(f"there is no look called \"{text}\"." + (f" Did you mean {', '.join(close[:4])}?" if close else " ./add-look.sh --list shows all."))
    return hits[0]


def _base(wanted, own):
    """The pack to start from: only one with a FilmSims3D.mod that this tool knows."""
    if wanted is None and own.base and Path(own.base).is_dir():
        wanted = Path(own.base)
    if wanted is not None:
        folder = wanted if wanted.is_dir() else PACKS / wanted.name
        if not folder.is_dir():
            raise Stop(f"there is no pack folder {wanted}")
        base = pack.Base(folder)
        if pack.ours(folder):
            raise Stop(f"{folder} was made by this tool. Give it one of the original packs to start from.")
        table.Mod(base.mod)                                       # stops with the reason if it is an unknown version
        return base
    names = {p.name for p in PACKS.glob("*") if (p / "MLV2.TAR").is_file()}
    for name in (*(n for n in PREFERRED if n in names), *sorted(names - set(PREFERRED) - {OUT}, reverse=True)):
        try:
            base = pack.Base(PACKS / name)
        except Stop:
            continue
        if pack.ours(PACKS / name):
            continue
        if pack.known(base):
            return base
        say(f"Note: {name} has a Film Sims 3D that this tool does not know (known_mods.txt lists those it knows), so another pack is used.")
    raise Stop(f"no pack in {PACKS} has a Film Sims 3D that this tool knows (known_mods.txt lists them).")


# ------------------------------------------------------------------ the commands

def _show_list(mod, own):
    rows = [f"{n:3d}  {own.looks[n]['name'] + '  (yours)' if n in own.looks else look.name}" for n, look in enumerate(mod.looks, 1)]
    third = -(-len(rows) // 3)
    for k in range(third):
        say("".join(f"{r:<38}" for r in rows[k::third]).rstrip())
    if own.looks:
        say("\nIn place of: " + ", ".join(f"{n} {mod.looks[n - 1].name}" for n in sorted(own.looks)))
    else:
        say("\nAll 56 are the author's looks.")
    say("New looks go to these places first, unless you choose others: "
        + ", ".join(f"{n} {mod.looks[n - 1].name}" for n in SPARE if n not in own.looks))


def _examine(job):
    cube = cubes.read(job.path)
    kind, why = cubes.expects(cube)
    say(f"\n{job.path.name}: " + (f"{cube.size} x {cube.size} x {cube.size} colours" if cube.size else "a curve without a colour table")
        + (" with a curve in front" if cube.size and cube.shaper is not None else "")
        + ("" if cube.range == (0, 1) else ", input from {:g} to {:g}".format(*cube.range)))
    if job.kind:
        say(f"  Taken as a look for {'S-Log3 footage' if job.kind == 'slog3' else 'finished pictures'}, as you said.")
    elif kind == "other":
        raise Stop(f"{job.path.name} does not fit this camera: {why}.\n"
                   "  In DaVinci Resolve, put the look on a clip from your A7 III and export a cube from there (right-click the clip, Generate LUT).\n"
                   "  If it was made on footage of this camera and only has a misleading name, add --slog3 or --rec709 behind the file.")
    elif kind is None:
        raise Stop(f"the tool cannot tell what {job.path.name} is made for ({why}).\n"
                   "  Made on an S-Log3 clip: add --slog3 behind the file. Made on a normal clip or photo: add --rec709.")
    else:
        job.kind = kind
        other = "--rec709" if kind == "slog3" else "--slog3"
        say(f"  Made for {'S-Log3 footage' if kind == 'slog3' else 'finished pictures (Rec.709)'}: {why}. If that is wrong, add {other}.")
    grey = np.full(3, 0.46 if job.kind == "rec709" else 0.41)
    level = float(cube.sample(grey).mean())
    if not 0.15 < level < 0.85:
        raise Stop(f"{job.path.name} would make every picture almost {'black' if level < 0.5 else 'white'} (middle grey becomes {level:.0%}). "
                   "That is a conversion between formats, not a look.")
    return cube


def _report(result):
    names = {"photo": "Photos", "profile": "Photos", "live": "Movies"}
    for side, e in result.error.items():
        say(f"  {names[side]}: average colour error {e.mean():.1f}, 95 of 100 colours below {np.percentile(e, 95):.1f}, worst {e.max():.0f}")
    level, words = fit.verdict(result)
    say(f"  That is {words}.")
    weak = [(n, a) for n, a, _ in result.groups if a > (1.5 if level < 2 else 2.5)]
    if weak:
        say("  Weakest: " + ", ".join(f"{n} ({a:.1f})" for n, a in sorted(weak, key=lambda x: -x[1])[:4]))
    if level == 3:
        say("  Look at the picture before you use it. A simpler grade (contrast, colour balance, saturation, split toning) fits;\n"
            "  one that treats single colours in a narrow range, such as a qualifier or a hue curve with a sharp bend, does not.")
    return level


def _free_place(own, taken, mod):
    for n in SPARE:
        if n not in own.looks and n not in taken:
            return n
    raise Stop("the ten places for new looks are used up. Choose one yourself with --replace (--list shows all).")


def _add(jobs, own, base, mod, photo):
    names = {}
    for job in jobs:
        job.name = table.clean_name(job.name or re.sub(r"[_\s]+", " ", job.path.stem))
        if not job.name:
            raise Stop(f"the camera can only show plain letters and digits; give {job.path.name} another name.")
        if any(_same(job.name, other) for other in names):
            raise Stop(f"two looks would both be called \"{job.name}\". Give one of them another name.")
        names[job.name] = job
    chosen = {}
    for job in jobs:
        place = _find_place(job.replace, mod, own) if job.replace else own.place_of(job.name)
        if place in chosen:
            raise Stop(f"\"{job.name}\" and \"{chosen[place].name}\" cannot both go to place {place}.")
        if place:
            chosen[place] = job
        job.place = place
    for job in jobs:
        if not job.place:
            job.place = _free_place(own, chosen, mod)
            chosen[job.place] = job
    read = [_examine(job) for job in jobs]                        # all files are checked before anything is worked out
    if photo is not None and not photo.is_file():
        raise Stop(f"there is no photo {photo}")
    photo = photo or pictures.find_photo()
    say("\nColour error: 1 is the smallest difference you can see side by side, 5 is a clearly different colour.")
    new = {}
    for job, cube in zip(jobs, read):
        old = own.looks.get(job.place, {}).get("name") or mod.looks[job.place - 1].name
        say(f"\n{job.name}: place {job.place} of {table.COUNT}, instead of {old}")
        gamut = cubes.gamut(cube) if job.kind == "slog3" else "S-Gamut3.Cine"
        result = fit.fit(cube, job.kind, gamut)
        level = _report(result)
        look = result.look(job.name, re.sub(r"[^a-z0-9]+", "-", job.name.lower()).strip("-"))
        picture = own.picture(job.place)
        error = pictures.compare(result, job.name, job.place, photo, picture.with_suffix(".new.png"))
        if error is not None:
            say(f"  On your photo {photo.name}: average {error:.1f}")
        new[job.place] = {"name": job.name, "cube": job.path.name, "kind": job.kind, "gamut": gamut, "level": level,
                          "error": {k: [round(float(e.mean()), 2), round(float(np.percentile(e, 95)), 2)] for k, e in result.error.items()},
                          "look": base64.b64encode(look.pack()).decode()}
    return new


def _build(own, base, mod, out):
    for place, entry in own.looks.items():
        mod.looks[place - 1] = table.Look.unpack(base64.b64decode(entry["look"]))
    note = "Own looks: " + (", ".join(f"{p} {e['name']}" for p, e in sorted(own.looks.items())) or "none")
    folder = pack.build(base, mod.build(), out, note)
    back = pack.Base(folder)                                      # read it again and compare every look
    table.verify(back.mod)
    fresh = [back.mod[p:p + table.SIZE] for p in mod.places(back.mod)]
    if fresh != [look.pack() for look in mod.looks]:
        raise ValueError("the finished pack does not hold the looks it should")
    return folder


def _how_to_load(folder):
    loader = REPO / "load-mod.sh"
    if folder == PACKS / OUT and loader.is_file() and re.search(r"\blooks\b", loader.read_text()):
        return "  ./load-mod.sh looks"
    path = folder.relative_to(REPO) if folder.is_relative_to(REPO) else folder
    return (f"  .venv/bin/python -B tools/loader/a7m3_loader.py check {path}\n"
            f"  sudo .venv/bin/python -B tools/loader/a7m3_loader.py load {path}")


def main(argv):
    try:
        return _run(argv)
    except Stop as e:
        return fail(f"{e}\nNothing was changed.")
    except KeyboardInterrupt:
        return fail("you interrupted it. Nothing was changed.")


def _run(argv):
    jobs, options = _arguments(argv)
    if options.get("help") or not (jobs or options.keys() & {"list", "restore", "base"}):
        say(HELP)
        return 0
    own = Own(options.get("state", TOOL / "my_looks"))
    out = options.get("out", PACKS / OUT)
    base = _base(options.get("base"), own)
    mod = table.Mod(base.mod)
    if "list" in options:
        _show_list(mod, own)
        return 0
    if "base" in options:
        own.base = str(base.folder)
    if "restore" in options:
        return _restore(options["restore"], own, base, mod, out)
    if not jobs:
        if not own.looks:
            raise Stop("there are no looks of your own yet that could move to this pack. Add one first.")
        folder = _build(own, base, mod, out)
        own.save()
        say(f"Your {len(own.looks)} looks are now in {folder}  (based on {base.folder.name}).\nLoad it with:\n{_how_to_load(folder)}")
        return 0
    try:
        new = _add(jobs, own, base, mod, options.get("photo"))
        own.looks.update(new)
        folder = _build(own, base, mod, out)
        own.save()
        for place in new:
            own.picture(place).with_suffix(".new.png").replace(own.picture(place))
    finally:
        for left in own.folder.glob("*.new.png"):
            left.unlink()
    kinds = {e["kind"] for e in new.values()}
    say("\n" + ("Pictures" if len(new) > 1 else "Picture") + " with your cube and the camera side by side: "
        + ", ".join(str(own.picture(p)) for p in sorted(new)))
    say(f"New pack: {folder}  (based on {base.folder.name}; all other mods are unchanged)")
    say(f"\nTo use it, connect the camera and load the pack from the folder {REPO}:\n{_how_to_load(folder)}")
    say("On the camera: MENU, MODS, Film Sims 3D; left and right move by one look, up and down by five. "
        + ", ".join(f"{e['name']} is {p}/56" for p, e in sorted(new.items())) + ".")
    if "slog3" in kinds:
        say("Looks for S-Log3 need Picture Profile PP8 on the camera, set before you switch the look on.")
    if "rec709" in kinds:
        say("Looks for finished pictures need Picture Profile Off.")
    if sys.stdout.isatty():
        subprocess.run(["open", *(str(own.picture(p)) for p in sorted(new))], check=False)
    return 0


def _restore(which, own, base, mod, out):
    if not own.looks:
        say("There are no looks of your own; all 56 are the author's.")
        return 0
    places = sorted(own.looks) if not which else []
    for text in which:
        place = _find_place(text, mod, own)
        if place not in own.looks:
            raise Stop(f"place {place} already holds the author's look {mod.looks[place - 1].name}.")
        places.append(place)
    gone = [f"{own.looks[p]['name']} (place {p}, now {mod.looks[p - 1].name} again)" for p in places]
    for p in places:
        del own.looks[p]
    if own.looks:
        folder = _build(own, base, mod, out)
        after = f"New pack: {folder}\nLoad it to have it on the camera:\n{_how_to_load(folder)}"
    else:
        if pack.ours(out):
            shutil.rmtree(out)
        after = "All 56 looks are the author's again. The pack with your looks is removed; load your usual pack: ./load-mod.sh"
    own.save()
    for p in places:
        own.picture(p).unlink(missing_ok=True)
    say("Taken out: " + ", ".join(gone) + "\n" + after)
    say("Your .cube files are untouched. A camera that still has the looks in memory loses them when the battery is taken out.")
    return 0
