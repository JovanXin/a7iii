"""Rewrite a file with holes where it holds only zeros; same content, less disk."""
import sys, os, hashlib
p = sys.argv[1]; B = 1 << 16; z = bytes(B); h1 = hashlib.sha256(); t = p + ".sparse"
with open(p, "rb") as i, open(t, "wb") as o:
    n = 0
    while (b := i.read(B)):
        h1.update(b)
        if b != z[:len(b)]: o.seek(n); o.write(b)
        n += len(b)
    o.truncate(n)
h2 = hashlib.sha256()
with open(t, "rb") as i:
    while (b := i.read(1 << 20)): h2.update(b)
assert h1.digest() == h2.digest(); os.replace(t, p); print(h1.hexdigest(), os.stat(p).st_blocks * 512 >> 20, "MB on disk")
