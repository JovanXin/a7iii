# metadata only: exposure facts of the user's frames, no picture content
import glob,os,sys
from PIL import Image
from PIL.ExifTags import TAGS
P=os.path.expanduser('~/Pictures/2026/2026-12-22/')
prev=None
for f in sorted(glob.glob(P+'*.JPG')):
    im=Image.open(f); e=im.getexif(); x=e.get_ifd(0x8769)
    g=lambda t: x.get(t)
    print(os.path.basename(f), im.size, 'ori',e.get(274), g(0x9003), g(0x9291), g(0x9011), 't',float(g(0x829a)) if g(0x829a) else None, 'f',g(0x829d),'iso',g(0x8827),'ev',g(0x9204),'fl',g(0x920a),'mode',g(0x8822),'cs',g(0xa001),'exm',g(0xa402),'wb',g(0xa403),g(0xa434), 'raw' if os.path.exists(f[:-3]+'ARW') else '')
