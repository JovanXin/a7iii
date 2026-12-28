"""Decrypt the official 4.04 .dat (read-only input) to one fdat file, then list what the firmware tar holds."""
import sys, os, shutil, io, tarfile
sys.path.insert(0, sys.argv[1])
from fwtool.sony import dat, fdat
from fwtool.io import FilePart
src, out = sys.argv[2], sys.argv[3]
fd = os.path.join(out, "fw.fdat")
with open(src, "rb") as f:
    d = dat.readDat(f)
    name, data = fdat.decryptFdat(d.firmwareData)
    with open(fd, "wb") as o:
        shutil.copyfileobj(data, o, 1 << 20)
print("crypter", name, os.path.getsize(fd))
with open(fd, "rb") as f:
    c = fdat.readFdat(f)
    print("model %#x region %#x version %s" % (c.model, c.region, c.version))
    c.firmware.seek(0)
    t = tarfile.open(fileobj=c.firmware, mode="r:")
    for m in t.getmembers():
        print(m.name, m.size)
