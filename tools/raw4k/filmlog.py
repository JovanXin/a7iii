"""How well did the cards keep up?  filmlog.py INFO.TXT...      reads the INFO.TXT of RAW Film (any build; the lists of jobs and free slots are there since build 10). Reads only."""
import re, sys

def read(path):
    t = open(path, "rb").read().decode("latin1"); one = lambda k, d=None: next(iter(re.findall(rf"(?<![\w]){k}=(\S+)", t)), d)
    i = dict(frames=one("frames"), lost=one("lost"), result=one("result"), frame_bytes=int(one("frame_bytes", 0)), film_ms=int(one("film_ms", 0) or 0), slots=one("slots"), free_min=one("free_min"), mode=one("mode"), kind=one("kind"), cards=[])
    for m in re.finditer(r"card slot=(\d) files=(\d+) kbytes=(\d+) ms=(\d+) ms_max=(\d+) clip_first=(\d+) free_mb=(\d+)(?:\njobs ms@10ms=([\d@,]*))?", t):
        i["cards"].append(dict(slot=int(m[1]), kb=int(m[3]), ms=int(m[4]), ms_max=int(m[5]), clip=int(m[6]), free=int(m[7]), jobs=[tuple(map(int, x.split("@"))) for x in (m[8] or "").split(",") if x]))
    m = re.search(r"timing prepared_late_us=(\d+) over_5ms=(\d+) set_up_late_us=(\d+)", t); i["late"] = [int(x) for x in m.groups()] if m else None; i["left_out"] = one("left_out")
    m = re.search(r"clip pictures before=([\d,]+) at_the_end=([\d,]+)", t); i["clip"] = [[int(x) for x in a.split(",")] for a in m.groups()] if m else None
    m = re.search(r"free slots, fewest in each second=([\d,]*)", t); i["low"] = [int(x) for x in m[1].split(",") if x] if m else []
    return i

def show(path):
    i = read(path); s = i["film_ms"] / 1000; need = (int(i["frames"] or 0) + int(i["lost"] or 0)) * i["frame_bytes"] / 1e6 / s if s else 0
    print(f"{path}\n  {i['frames']} frames, lost {i['lost']}, {s:.1f} s, result {i['result']}, mode {i['mode']}, format {i['kind']}, {i['frame_bytes'] / 1e6:.2f} MB per frame, needs {need:.0f} MB/s; fewest free slots {i['free_min']} of {i['slots']}")
    for c in i["cards"]:
        if not c["ms"]: continue
        l = f"  slot {c['slot']}: {c['kb'] * 1024 / 1e6:.0f} MB at {c['kb'] * 1.024 / c['ms']:.1f} MB/s, longest job {c['ms_max']} ms, met the clip {c['clip']} times"
        if len(c["jobs"]) > 4:
            d = sorted(x for x, _ in c["jobs"]); mid = d[len(d) // 2]; slow = [(ms, at * 10 / 1000) for ms, at in c["jobs"] if ms > 1.5 * mid]; n = len(c["jobs"]); half = [sum(x for x, _ in p) / len(p) for p in (c["jobs"][:n // 2], c["jobs"][n // 2:])]
            l += f"\n          {n} jobs, usual one {mid} ms; first half {half[0]:.0f}, second half {half[1]:.0f} ms on average; slow ones: " + (", ".join(f"{a} ms at {b:.1f} s" for a, b in slow[:12]) or "none") + f"; they cost {sum(a - mid for a, _ in slow) / 10 / max(1, sum(d)) * 1000:.0f} % of the time"
        print(l)
    if i["late"]: print(f"  Sony's own timing (build 11 on): a frame prepared at most {i['late'][0] / 1000:.1f} ms late, {i['late'][1]} times more than 5 ms; set up at most {i['late'][2] / 1000:.1f} ms late; {i['left_out']} frames left out for that")
    if i["clip"]: print("  the clip's pictures by Sony's count: " + ", ".join(f"channel {k}: {a} at the film's first frame, {b} at its end" for k, (a, b) in enumerate(zip(*i["clip"])) if a != b))
    if i["low"]: print("  fewest free slots in each second: " + " ".join(map(str, i["low"])))

if __name__ == "__main__":
    for p in sys.argv[1:] or sys.exit(__doc__): show(p)
