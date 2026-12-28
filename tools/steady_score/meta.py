# SPDX-License-Identifier: MIT
"""Reads what steady_score needs out of a Sony JPEG or ARW: shutter time, focal length, aperture, ISO, lens, time taken, shutter type,
SteadyShot on or off, and where the picture data sits. Nothing is ever written. Own code; the tag numbers are public facts."""
import struct
from datetime import datetime
from pathlib import Path

SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}
FMT = {1: "B", 3: "H", 4: "I", 6: "b", 8: "h", 9: "i", 11: "f", 12: "d", 13: "I"}
_ENC = {(b * b * b) % 249: b for b in range(249)}                       # Sony stores some blocks with every byte cubed modulo 249
PLAIN = bytes(_ENC.get(i, i) for i in range(256))


class Tiff:
    """A TIFF structure inside `data`, whose offsets count from `base`."""
    def __init__(self, data, base=0):
        self.d, self.base = data, base
        self.e = {b"II": "<", b"MM": ">"}.get(bytes(data[base:base + 2]))
        if not self.e:
            raise ValueError("not a TIFF structure")

    def u32(self, at):
        return struct.unpack_from(self.e + "I", self.d, self.base + at)[0]

    def ifd(self, at):
        """{tag: (type, count, offset of the value)} and the offset of the next list."""
        out, p = {}, self.base + at
        if at <= 0 or p + 2 > len(self.d):
            return out, 0
        n = struct.unpack_from(self.e + "H", self.d, p)[0]
        if n > 500 or p + 2 + 12 * n > len(self.d):
            return out, 0
        for i in range(n):
            tag, typ, cnt = struct.unpack_from(self.e + "HHI", self.d, p + 2 + 12 * i)
            size = SIZE.get(typ, 1) * cnt
            here = at + 2 + 12 * i + 8
            out[tag] = (typ, cnt, here if size <= 4 else self.u32(here))
        q = p + 2 + 12 * n
        return out, (struct.unpack_from(self.e + "I", self.d, q)[0] if q + 4 <= len(self.d) else 0)

    def raw(self, entry):
        typ, cnt, off = entry
        return bytes(self.d[self.base + off:self.base + off + SIZE.get(typ, 1) * cnt])

    def val(self, entry):
        """One number, a list of numbers, or a text."""
        typ, cnt, off = entry
        b = self.raw(entry)
        if typ == 2:
            return b.split(b"\0")[0].decode("latin-1").strip()
        if typ in (5, 10):
            f = "I" if typ == 5 else "i"
            v = struct.unpack(self.e + f * (2 * cnt), b[:8 * cnt])
            r = [v[2 * i] / v[2 * i + 1] if v[2 * i + 1] else 0.0 for i in range(cnt)]
        elif typ in FMT:
            r = list(struct.unpack(self.e + FMT[typ] * cnt, b[:SIZE[typ] * cnt]))
        else:
            return b
        return r[0] if cnt == 1 else r


def _exif_at(data):
    """Where the TIFF structure of a JPEG starts."""
    p = 2
    while p + 4 <= len(data) and data[p] == 0xFF:
        m, n = data[p + 1], struct.unpack_from(">H", data, p + 2)[0]
        if m == 0xE1 and data[p + 4:p + 10] == b"Exif\0\0":
            return p + 10
        if m == 0xDA:
            break
        p += 2 + n
    return None


def read(path, head=None):
    """Everything known about one picture as a dict; missing things are None. head: how many bytes to read (None = all of it)."""
    path = Path(path)
    with open(path, "rb") as f:
        data = f.read() if head is None else f.read(head)
    m = dict(path=path, kind="arw" if path.suffix.lower() == ".arw" else "jpg", model=None, lens=None, focal=None, time=None, fnum=None,
             iso=None, taken=None, shutter=None, steady=None, efcs=None, drive=None, comp=None, width=None, height=None, orient=1, af=None)
    base = 0 if m["kind"] == "arw" else _exif_at(data)
    if base is None:
        return m
    try:
        t = Tiff(data, base)
    except ValueError:
        return m
    i0, _ = t.ifd(t.u32(4))
    g = lambda d, k: t.val(d[k]) if k in d else None
    m["model"], m["orient"] = g(i0, 0x110), g(i0, 0x112) or 1
    m["_tiff"], m["_ifd0"] = t, i0
    if 0x8769 not in i0:
        return m
    ex, _ = t.ifd(t.val(i0[0x8769]))
    m.update(time=g(ex, 0x829A), fnum=g(ex, 0x829D), iso=g(ex, 0x8827), focal=g(ex, 0x920A), lens=g(ex, 0xA434), comp=g(ex, 0x9204),
             width=g(ex, 0xA002), height=g(ex, 0xA003))
    if isinstance(m["iso"], list):
        m["iso"] = m["iso"][0]
    d = g(ex, 0x9003)
    sub = g(ex, 0x9291)
    if d:
        try:
            m["taken"] = datetime.strptime(d, "%Y:%m:%d %H:%M:%S").timestamp() + (float("0." + sub) if sub and str(sub).isdigit() else 0.0)
        except ValueError:
            pass
    if 0x927C in ex:
        off = ex[0x927C][2]
        if data[base + off:base + off + 9] == b"SONY DSC ":
            off += 12
        mk, _ = t.ifd(off)
        m["_maker"] = mk
        st = g(mk, 0xB026)
        m["steady"] = {0: "off", 1: "on"}.get(st)
        ef = g(mk, 0x201A)
        m["efcs"] = {0: "off", 1: "on"}.get(ef)
        if 0x9050 in mk:
            b = t.raw(mk[0x9050]).translate(PLAIN)
            m["_9050"] = b
            if len(b) > 0x4A:
                s = struct.unpack_from("<3H", b, 0x26)
                m["shutter"] = "electronic (silent)" if s == (0, 0, 0) else "mechanical"
                m["_shutter3"] = s
    return m


def preview(m):
    """The JPEG inside an ARW (1616 x 1080 on this camera), as bytes."""
    t, d = m.get("_tiff"), m.get("_ifd0") or {}
    if t and 0x0201 in d and 0x0202 in d:
        a, n = t.val(d[0x0201]), t.val(d[0x0202])
        return bytes(t.d[t.base + a:t.base + a + n])
    return None
