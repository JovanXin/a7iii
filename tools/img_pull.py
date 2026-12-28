"""img_pull.py OUT_FOLDER PATTERN... : copy files out of the system partition (nflasha15) of the virtual camera's emmc.img, read-only."""
import sys, os, re, stat, io, hashlib, shutil
L = os.path.expanduser('~/a7iii-lab'); sys.path.insert(0, L + '/ext/fwtool')
from fwtool.archive import ext2
START, SIZE = 763363328 + (8 << 20), 314572800      # manifest.json counts from behind the 8 MB of boot area


class Part(io.RawIOBase):
    def __init__(s, path): s.f = open(path, 'rb'); s.p = 0
    def readable(s): return True
    def seekable(s): return True
    def tell(s): return s.p
    def seek(s, o, w=0): s.p = o if w == 0 else s.p + o if w == 1 else SIZE + o; return s.p
    def read(s, n=-1):
        n = SIZE - s.p if n is None or n < 0 else min(n, SIZE - s.p); s.f.seek(START + s.p); b = s.f.read(n); s.p += len(b); return b


out, pats = sys.argv[1], [re.compile(p) for p in sys.argv[2:]]; os.makedirs(out, exist_ok=True)
for u in ext2.readExt2(Part(L + '/emu/data/emmc.img')):
    if stat.S_ISREG(u.mode) and any(p.search(u.path) for p in pats):
        d = os.path.join(out, os.path.basename(u.path)); u.contents.seek(0)
        with open(d, 'wb') as o: shutil.copyfileobj(u.contents, o, 1 << 20)
        print(u.size, hashlib.sha256(open(d, 'rb').read()).hexdigest()[:16], u.path)
