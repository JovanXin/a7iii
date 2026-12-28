"""Copy chosen files out of the ext2 system partition (nflasha15) of the decrypted 4.04 firmware."""
import sys, os, re, tarfile, stat, hashlib, shutil
sys.path.insert(0, sys.argv[1])
from fwtool.sony import fdat
from fwtool.archive import ext2
fd, part, out = sys.argv[2], sys.argv[3], sys.argv[4]
pats = [re.compile(p) for p in sys.argv[5:]]
with open(fd, "rb") as f:
    c = fdat.readFdat(f); c.firmware.seek(0)
    t = tarfile.open(fileobj=c.firmware, mode="r:")
    s = t.extractfile([m for m in t.getmembers() if m.name.endswith("/" + part)][0])
    for u in ext2.readExt2(s):
        if stat.S_ISREG(u.mode) and any(p.search(u.path) for p in pats):
            dst = os.path.join(out, os.path.basename(u.path))
            u.contents.seek(0)
            with open(dst, "wb") as o: shutil.copyfileobj(u.contents, o, 1 << 20)
            print(u.size, hashlib.sha256(open(dst, "rb").read()).hexdigest()[:16], u.path)
