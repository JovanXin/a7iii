"""Invented test photos that are built like the files of the camera: a JPEG with a small picture in its Exif block and a larger
one behind the photo (multi-picture index), and an ARW-like file with both pictures in its directories."""
import io
import os
import random
import struct
import time

from PIL import Image, ImageDraw


def picture(seed, w, h, q=85):
    r = random.Random(seed)
    im = Image.new("RGB", (64, 43))
    a, b = [tuple(r.randrange(30, 230) for _ in range(3)) for _ in range(2)]
    px = im.load()
    for y in range(43):
        for x in range(64):
            t = (y / 42 * 0.7 + x / 63 * 0.3)
            px[x, y] = tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))
    im = im.resize((w, h), Image.BICUBIC)
    d = ImageDraw.Draw(im)
    s = w / 160
    for _ in range(3):
        x, y, z = r.randrange(160), r.randrange(40, 107), r.randrange(10, 34)
        d.ellipse([(x - z) * s, (y - z) * s, (x + z) * s, (y + z) * s], fill=tuple(r.randrange(20, 240) for _ in range(3)))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=q)
    return out.getvalue()


def _ifd(base, entries, nxt, tail=b""):
    n = len(entries)
    return struct.pack("<H", n) + b"".join(struct.pack("<HHII", *e) for e in entries) + struct.pack("<I", nxt) + tail


def jpeg(seed, extra=0, small=True, large=True):
    """-> (file, small picture, large picture)"""
    thumb, view = picture(seed, 160, 107, 80), picture(seed, 1616, 1080, 80)
    main = picture(seed, 2400, 1600, 90)
    segs = b""
    if small:
        ifd1 = 8 + 2 + 12 + 4
        data = ifd1 + 2 + 24 + 4
        t = b"II*\0" + struct.pack("<I", 8) + _ifd(0, [(0x112, 3, 1, 1)], ifd1) + _ifd(0, [(0x201, 4, 1, data), (0x202, 4, 1, len(thumb))], 0) + thumb
        segs += b"\xff\xe1" + struct.pack(">H", 2 + 6 + len(t)) + b"Exif\0\0" + t
    body = main[2:] + os.urandom(0)
    if extra:                                                      # make it as large as a real photo: comment blocks
        r = random.Random(seed + 1)
        while extra > 0:
            n = min(extra, 60000)
            segs += b"\xff\xfe" + struct.pack(">H", n + 2) + r.randbytes(n)
            extra -= n
    if large:
        head = 2 + len(segs) if not extra else 0
        mp_len = 8 + 2 + 24 + 4 + 32
        mpf_at = len(b"\xff\xd8") + (len(segs) if small else 0)
        # the index comes right behind the Exif block, as on the camera
        exif_end = 2 + (len(b"\xff\xe1") + struct.unpack(">H", segs[2:4])[0] if small else 0)
        rest = segs[exif_end - 2:]
        segs = segs[:exif_end - 2]
        total_first = exif_end + 4 + 4 + mp_len + len(rest) + len(body)
        base = exif_end + 8
        m = b"II*\0" + struct.pack("<I", 8) + _ifd(0, [(0xb001, 4, 1, 2), (0xb002, 7, 32, 38)], 0)
        m += struct.pack("<IIII", 0xa0030000, total_first, 0, 0) + struct.pack("<IIII", 0x40010002, len(view), total_first - base, 0)
        segs += b"\xff\xe2" + struct.pack(">H", 2 + 4 + len(m)) + b"MPF\0" + m + rest
        return b"\xff\xd8" + segs + body + view, thumb, view
    return b"\xff\xd8" + segs + body, thumb, None


def arw(seed, size=2_000_000):
    thumb, view = picture(seed, 160, 107, 80), picture(seed, 1616, 1080, 80)
    ifd1 = 8 + 2 + 36 + 4
    t_at = ifd1 + 2 + 24 + 4
    v_at = 131234
    f = b"II*\0" + struct.pack("<I", 8) + _ifd(0, [(0x112, 3, 1, 1), (0x201, 4, 1, v_at), (0x202, 4, 1, len(view))], ifd1)
    f += _ifd(0, [(0x201, 4, 1, t_at), (0x202, 4, 1, len(thumb))], 0) + thumb
    f = f.ljust(v_at, b"\0") + view
    return f + random.Random(seed).randbytes(max(0, size - len(f))), thumb, view


def put(card, folder, name, data, when):
    """when = 'YYYY-MM-DD HH:MM:SS' (even seconds: the card knows no odd ones)"""
    d = os.path.join(card, "DCIM", folder)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    with open(p, "wb") as f:
        f.write(data)
    t = time.mktime(time.strptime(when, "%Y-%m-%d %H:%M:%S"))
    os.utime(p, (t, t))
    return p
