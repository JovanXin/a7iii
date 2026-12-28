#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Brings the markers that Marker Button set in the camera into DaVinci Resolve.

  markers.py                      looks at every memory card in the Mac
  markers.py FOLDER ...           a copy of a card, or a folder with the clips (C0003.MP4) and the marker files (C0003.TXT)
  markers.py --out FOLDER ...     where the results go (otherwise Movies/A7 Markers)

It only reads from the card. It writes
  A7 Markers.lua                  for Resolve: Workspace > Scripts > A7 Markers puts all markers on the clips in the Media Pool
  C0003.edl                       the same for one clip on a timeline of its own, if scripts are not possible
Needs nothing but Python 3.9.
"""
import argparse
import os
import pathlib
import re
import struct
import sys

CLIPS = pathlib.PurePath("PRIVATE/M4ROOT/CLIP")
HEAD = "A7 MARKERS 1"
KIND = {"MARK": ("Blue", "Marker"), "GOOD": ("Green", "Good take")}


class Bad(Exception):
    pass


# ---------------- the clip: pictures per second and how many there are (from the index of the MP4 file) ----------------
def boxes(f, at, end):
    while at + 8 <= end:
        f.seek(at)
        size, kind = struct.unpack(">I4s", f.read(8))
        head = 8
        if size == 1:
            size, head = struct.unpack(">Q", f.read(8))[0], 16
        elif size == 0:
            size = end - at
        if size < head or at + size > end:
            raise Bad("broken MP4 file")
        yield kind, at + head, at + size
        at += size


def inside(f, at, end, *path):
    """The parts of that kind, one level after the other."""
    found = [(at, end)]
    for want in path:
        found = [(a, b) for lo, hi in found for kind, a, b in boxes(f, lo, hi) if kind == want]
    return found


def clip_facts(path):
    """(pictures, numerator and denominator of the pictures per second)"""
    with open(path, "rb") as f:
        size = f.seek(0, 2)
        for lo, hi in inside(f, 0, size, b"moov", b"trak"):
            media = inside(f, lo, hi, b"mdia")
            if not media:
                continue
            handler = inside(f, *media[0], b"hdlr")
            f.seek(handler[0][0] + 8)
            if f.read(4) != b"vide":
                continue
            a, _ = inside(f, *media[0], b"mdhd")[0]
            f.seek(a)
            wide = f.read(1) == b"\1"
            f.seek(a + (20 if wide else 12))
            scale, = struct.unpack(">I", f.read(4))
            a, _ = inside(f, *media[0], b"minf", b"stbl", b"stts")[0]
            f.seek(a + 4)
            rows = [struct.unpack(">II", f.read(8)) for _ in range(min(struct.unpack(">I", f.read(4))[0], 100000))]
            count, ticks = sum(n for n, _ in rows), sum(n * d for n, d in rows)
            if not count or not ticks or not scale:
                break
            return count, scale * count, ticks
    raise Bad("no video in this file")


# ---------------- the marker files ----------------
def read_markers(path):
    """{"clip": "C0003", "length": seconds, "marks": [(seconds, "MARK" or "GOOD")]}"""
    try:
        rows = path.read_text("ascii").splitlines()
        assert rows[0] == HEAD and rows[1].startswith("CLIP ") and rows[2].startswith("LENGTH ")
        marks = [r.split() for r in rows[3:]]
        assert marks and all(len(m) == 3 and int(m[0]) == i + 1 and m[2] in KIND for i, m in enumerate(marks))
        out = {"clip": rows[1][5:].strip(), "length": float(rows[2][7:]), "marks": [(float(m[1]), m[2]) for m in marks], "file": path}
        assert re.fullmatch(r"[A-Z0-9_]{1,8}", out["clip"]) and out["length"] > 0
        return out
    except (AssertionError, IndexError, ValueError, UnicodeDecodeError):
        return None


def frames(marks, length, count, fps):
    """The picture of every marker. A slow or quick motion clip (S&Q) is longer or shorter than the time it took to film it."""
    real = count / fps
    stretch = real / length if abs(real - length) > max(1.0, .03 * length) else 1.0
    return [min(count - 1, max(0, round(t * stretch * fps))) for t, _ in marks]


def search(places):
    """[(marker file, the clip or None)]"""
    out, seen = [], set()
    for place in places:
        for folder in (place / "MARKERS", place):
            for txt in sorted(folder.glob("*.TXT")) + sorted(folder.glob("*.txt")):
                m = None if txt.name.startswith("._") or txt.resolve() in seen else read_markers(txt)
                if not m:
                    continue
                seen.add(txt.resolve())
                near = [place / CLIPS, place, folder, place.parent]
                clip = next((p for d in near for p in (d / (m["clip"] + ".MP4"), d / (m["clip"] + ".mp4")) if p.is_file()), None)
                out.append((m, clip))
    return out


def cards():
    return [v for v in sorted(pathlib.Path("/Volumes").iterdir()) if not v.is_symlink() and (v / "MARKERS").is_dir()] if os.path.isdir("/Volumes") else []


# ---------------- what Resolve gets ----------------
LUA = '''-- A7 Markers: puts the markers that were set in the camera (mod Marker Button) on the clips in the Media Pool.
-- In DaVinci Resolve: import the clips, then Workspace > Scripts > A7 Markers. It can run again: markers that are there stay as they are.
local clips = {
%s}

local r = resolve or Resolve()
local project = r:GetProjectManager():GetCurrentProject()
if not project then print("A7 Markers: open a project first") return end

local function all(folder, list)
  for _, c in ipairs(folder:GetClipList() or {}) do list[#list + 1] = c end
  for _, f in ipairs(folder:GetSubFolderList() or {}) do all(f, list) end
  return list
end

local set, there, found = 0, 0, {}
for _, item in ipairs(all(project:GetMediaPool():GetRootFolder(), {})) do
  local file = tostring(item:GetClipProperty("File Name") or ""):upper()
  local count = tonumber(item:GetClipProperty("Frames")) or 0
  for i, c in ipairs(clips) do
    if file == c.name .. ".MP4" and math.abs(count - c.frames) <= 2 then
      found[i] = true
      local have = item:GetMarkers() or {}
      for n, m in ipairs(c.marks) do
        local mine = false
        for _, h in pairs(have) do if h.customData == "a7marker " .. n then mine = true end end
        if mine then there = there + 1
        else
          local at = m[1]
          while have[at] and at < c.frames - 1 do at = at + 1 end
          if item:AddMarker(at, m[2], m[3], "", 1, "a7marker " .. n) then set = set + 1; have[at] = { customData = "" } end
        end
      end
    end
  end
end
print("A7 Markers: " .. set .. " markers set" .. (there > 0 and ", " .. there .. " were there already" or ""))
for i, c in ipairs(clips) do if not found[i] then print("  " .. c.name .. " is not in the Media Pool") end end
'''


def names(marks):
    out, n = [], {"MARK": 0, "GOOD": 0}
    for _, kind in marks:
        n[kind] += 1
        out.append((KIND[kind][0], f"{KIND[kind][1]} {n[kind]}"))
    return out


def lua(jobs):
    rows = ""
    for m, count, at in jobs:
        marks = ", ".join(f'{{ {a}, "{colour}", "{name}" }}' for a, (colour, name) in zip(at, names(m["marks"])))
        rows += f'  {{ name = "{m["clip"]}", frames = {count}, marks = {{ {marks} }} }},\n'
    return LUA % rows


def timecode(frame, fps):
    """Without drop frames, as an EDL with "NON-DROP FRAME" wants it."""
    base = round(fps)
    s, f = divmod(frame, base)
    return f"{1 + s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}:{f:02d}"


def edl(m, at, fps):
    out = [f"TITLE: {m['clip']} markers", "FCM: NON-DROP FRAME", ""]
    for i, (a, (colour, name)) in enumerate(zip(at, names(m["marks"])), 1):
        a, b = timecode(a, fps), timecode(a + 1, fps)
        out += [f"{i:03d}  001      V     C        {a} {b} {a} {b}  ", f" |C:ResolveColor{colour} |M:{name} |D:1", ""]
    return "\n".join(out)


def resolve_folders():
    return [p for p in (pathlib.Path.home() / "Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility",
                        pathlib.Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility")) if p.is_dir() and os.access(p, os.W_OK)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="*", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path.home() / "Movies/A7 Markers")
    a = ap.parse_args(argv)
    places = a.folder or cards()
    found = search(places)
    if not found:
        print("No marker files found." + ("" if a.folder else " Put the memory card into the Mac, or name a folder."))
        return 1
    jobs, rates = [], {}
    for m, clip in found:
        if not clip:
            print(f"{m['clip']}: {len(m['marks'])} markers, but the clip is not here (looked next to {m['file']})")
            continue
        try:
            count, num, den = clip_facts(clip)
        except (Bad, OSError, struct.error, IndexError) as e:
            print(f"{m['clip']}: the clip cannot be read ({e})")
            continue
        fps = num / den
        at = frames(m["marks"], m["length"], count, fps)
        jobs.append((m, count, at))
        rates[len(jobs) - 1] = fps
        good = sum(k == "GOOD" for _, k in m["marks"])
        print(f"{m['clip']}: {len(at)} marker{'s' if len(at) > 1 else ''}" + (f", {good} of them good takes" if good else "") + f" ({count / fps:.0f} s, {fps:.2f} pictures per second)")
    if not jobs:
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    script = a.out / "A7 Markers.lua"
    script.write_text(lua(jobs))
    for i, (m, _, at) in enumerate(jobs):
        (a.out / (m["clip"] + ".edl")).write_text(edl(m, at, rates[i]))
    print(f"\nWritten to {a.out}")
    here = resolve_folders()
    if here:
        (here[0] / script.name).write_text(script.read_text())
        print("DaVinci Resolve has the script already. Import the clips there, then choose Workspace > Scripts > A7 Markers.")
    else:
        print("DaVinci Resolve is not on this computer. Copy \"A7 Markers.lua\" to the computer that has it, into this folder:\n"
              "  Mac      Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility\n"
              "  Windows  %APPDATA%\\Blackmagic Design\\DaVinci Resolve\\Support\\Fusion\\Scripts\\Utility\n"
              "Then import the clips in Resolve and choose Workspace > Scripts > A7 Markers.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
