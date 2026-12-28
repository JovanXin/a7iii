"""Copy chosen files out of any readable partition of the decrypted 4.04 firmware."""
import sys, os, re, tarfile, stat, hashlib, shutil
sys.path.insert(0, sys.argv[1])
from fwtool.sony import fdat
from fwtool import archive
fd, out = sys.argv[2], sys.argv[3]
pats = [re.compile(p) for p in sys.argv[4:]]
with open(fd, "rb") as f:
    c = fdat.readFdat(f); c.firmware.seek(0)
    t = tarfile.open(fileobj=c.firmware, mode="r:")
    for m in t.getmembers():
        if not m.isfile() or "nflasha" not in m.name: continue
        s = t.extractfile(m); kind = archive._findType(s)
        if not kind: continue
        s.seek(0)
        for u in kind(s):
            if stat.S_ISREG(u.mode) and any(p.search(u.path) for p in pats):
                dst = os.path.join(out, os.path.basename(u.path))
                u.contents.seek(0)
                with open(dst, "wb") as o: shutil.copyfileobj(u.contents, o, 1 << 20)
                print(os.path.basename(m.name), u.size, hashlib.sha256(open(dst, "rb").read()).hexdigest()[:16], u.path)
