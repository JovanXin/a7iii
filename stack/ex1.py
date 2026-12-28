import sys; sys.path.insert(0,'/Users/jovanxin/a7iii-mods/tools/stack')
from stackphotos import exif
for p in sys.argv[1:]:
    s=exif.read(p); print({k:v for k,v in s.__dict__.items() if k!='tags'}); print({k:[hex(t) for t in v] for k,v in s.tags.items()})
