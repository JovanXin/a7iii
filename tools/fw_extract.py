"""List or extract chosen members of the firmware tar inside the decrypted fdat. No recursion, no exec of content."""
import sys, os, tarfile, hashlib, re
sys.path.insert(0, sys.argv[1])
from fwtool.sony import fdat
fd, mode = sys.argv[2], sys.argv[3]
with open(fd, "rb") as f:
    c = fdat.readFdat(f); c.firmware.seek(0)
    t = tarfile.open(fileobj=c.firmware, mode="r:")
    ms = t.getmembers()
    if mode == "list":
        for m in ms:
            print(m.size, m.name)
    else:
        out, pats = sys.argv[4], [re.compile(p) for p in sys.argv[5:]]
        for m in ms:
            if m.isfile() and any(p.search(m.name) for p in pats):
                p = os.path.join(out, os.path.basename(m.name))
                h = hashlib.sha256()
                with t.extractfile(m) as s, open(p, "wb") as o:
                    while True:
                        b = s.read(1 << 20)
                        if not b: break
                        o.write(b); h.update(b)
                print(m.size, h.hexdigest()[:16], m.name)
