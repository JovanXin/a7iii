"""pull_ko.py FWTOOL_DIR FIRMWARE.dat OUT_FOLDER REGEX... : small files out of Sony's 4.04 updater. The .dat is only read, nothing big is
written to disk, and the package is read as a stream: one partition in memory at a time (217 MB at most)."""
import sys, os, re, io, stat, tarfile, hashlib
sys.path.insert(0, sys.argv[1])
from fwtool.sony import dat, fdat
from fwtool import archive
src, out = sys.argv[2], sys.argv[3]; pats = [re.compile(p) for p in sys.argv[4:]]
class Flow:                                                           # the decrypted package, forwards only
    def __init__(s, f): f.seek(0); s.it = f._generateChunks(); s.b = bytearray()
    def read(s, n):
        while len(s.b) < n:
            try: s.b += next(s.it)
            except StopIteration: break
        r = bytes(s.b[:n]); del s.b[:n]; return r
with open(src, 'rb') as f:
    name, data = fdat.decryptFdat(dat.readDat(f).firmwareData); fl = Flow(data)
    head = fdat.FdatHeader.unpack(io.BytesIO(fl.read(fdat.FdatHeader.size))); skip = head.firmwareOffset - fdat.FdatHeader.size
    while skip: skip -= len(fl.read(min(skip, 1 << 20)))
    os.makedirs(out, exist_ok=True); t = tarfile.open(fileobj=fl, mode='r|')
    for m in t:
        if not m.isfile() or 'nflasha' not in m.name: continue
        s = io.BytesIO(t.extractfile(m).read()); kind = archive._findType(s)
        if not kind: continue
        s.seek(0)
        for u in kind(s):
            if stat.S_ISREG(u.mode) and any(p.search(u.path) for p in pats) and u.size < 4_000_000:
                u.contents.seek(0); b = u.contents.read(); open(os.path.join(out, os.path.basename(u.path)), 'wb').write(b)
                print(os.path.basename(m.name), len(b), hashlib.sha256(b).hexdigest()[:16], u.path, flush=True)
        del s
