"""Identify each partition image inside the firmware tar and list its files (no writes)."""
import sys, os, tarfile, io, stat
sys.path.insert(0, sys.argv[1])
from fwtool.sony import fdat
from fwtool import archive
fd = sys.argv[2]; want = sys.argv[3:] 
with open(fd, "rb") as f:
    c = fdat.readFdat(f); c.firmware.seek(0)
    t = tarfile.open(fileobj=c.firmware, mode="r:")
    for m in t.getmembers():
        if not m.isfile() or "nflasha" not in m.name: continue
        s = t.extractfile(m)
        head = s.read(64); s.seek(0)
        kind = archive._findType(s)
        print("##", m.name, m.size, head[:16].hex(), getattr(kind, "__name__", None))
        if kind and (not want or any(w in m.name for w in want)):
            s.seek(0)
            n = 0
            for u in kind(s):
                n += 1
                if stat.S_ISREG(u.mode):
                    print(u.size, u.path)
            print("## entries", n)
