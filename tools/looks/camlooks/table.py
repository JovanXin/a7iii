"""The table of 56 looks inside FilmSims3D.mod: read it, replace looks, put every checksum right.

The mod itself (GPL-3.0) is not part of this folder. The tool reads the copy in your own pack and only ever changes
looks: 2604 bytes each, plus the checksums over them.
"""
import hashlib
import re
import struct
import zlib
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from .talk import Stop

# The files this tool knows byte for byte, one per line in known_mods.txt. The table inside is found by its magic word, so
# another build only needs its line there (and the tests run on it).
KNOWN = dict(line.split(None, 1) for line in (Path(__file__).parents[1] / "known_mods.txt").read_text().splitlines()
             if line and not line.startswith("#"))
NAME = "FilmSims3D.mod"
MAGIC, COUNT, SIZE, HEAD = b"ZPLOOK01", 56, 2604, 24
ENTRY = struct.Struct("<32s64s12sIII9h9h8h8h4B405I96I96I9B9B2sI")
assert ENTRY.size == SIZE
KNOTS_START = (0, 32, 64, 128, 256, 512, 1024, 2048, 4096)
KNOTS_SPAN = (32, 32, 64, 128, 256, 512, 1024, 2048, 4096)
FULL = 65500                                   # highest curve value in every look
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789()[]/-+_ "
NAME_MAX = 25                                  # what the camera's line has room for


def _slots():
    """Where each of the 5 x 9 x 9 table points sits: eight memory banks, by even and odd position on each axis."""
    order, n = np.zeros((5, 9, 9), int), 0
    for bank in range(8):
        for y in range(bank >> 2, 5, 2):
            for b in range(bank >> 1 & 1, 9, 2):
                for r in range(bank & 1, 9, 2):
                    order[y, b, r] = n
                    n += 1
    return order


SLOTS = _slots()


def knots(spacing):
    """Input positions of the 96 curve points (the curve starts at 0,0)."""
    at = []
    for start, span, e in zip(KNOTS_START, KNOTS_SPAN, spacing):
        at += [min(start + (span >> e) * (k + 1), 8191) for k in range(1 << e)]
    return np.array(at, float)


@dataclass
class Look:
    ident: str
    name: str
    short: str
    word: int
    mask: int
    flags: int
    photo_matrix: np.ndarray       # 3 x 3, 1024 = 1.0
    live_matrix: np.ndarray
    photo_colour: np.ndarray       # 8 numbers, see model.py
    live_colour: np.ndarray
    blend: tuple
    delta: np.ndarray              # [5 brightness, 9 blue, 9 red, 3 (brightness, blue, red)], -64..63
    photo_curve: np.ndarray        # 96 points, 0..65500
    live_curve: np.ndarray
    photo_spacing: tuple
    live_spacing: tuple
    tail: bytes

    @classmethod
    def unpack(cls, raw):
        v = ENTRY.unpack(raw)
        if zlib.crc32(raw[:-4]) != v[-1]:
            raise Stop("a look in the table does not match its own checksum")
        text = [s.split(b"\0")[0].decode("ascii") for s in v[:3]]
        words = np.array(v[44:449], dtype=np.uint32)[SLOTS]
        delta = np.stack([(words >> 16) & 127, (words >> 8) & 127, words & 127], -1).astype(int)
        return cls(*text, *v[3:6], np.array(v[6:15]).reshape(3, 3), np.array(v[15:24]).reshape(3, 3),
                   np.array(v[24:32]), np.array(v[32:40]), v[40:44], np.where(delta > 63, delta - 128, delta),
                   np.array(v[449:545]), np.array(v[545:641]), v[641:650], v[650:659], v[659])

    def pack(self):
        d = np.asarray(self.delta)
        checks = ((d.shape == (5, 9, 9, 3) and d.min() >= -64 and d.max() <= 63, "table"),
                  (all(abs(m).max() <= 32767 for m in (self.photo_matrix, self.live_matrix)), "matrix"),
                  (all((c[:4] >= -256).all() and (c[:4] <= 255).all() and (c[4:] >= 0).all() and (c[4:] <= 255).all()
                       for c in (self.photo_colour, self.live_colour)), "colour numbers"),
                  (all(len(c) == 96 and c[0] >= 0 and c[-1] <= FULL and (np.diff(c) >= 0).all()
                       for c in (self.photo_curve, self.live_curve)), "curve"),
                  (all(sum(1 << e for e in s) == 96 for s in (self.photo_spacing, self.live_spacing)), "curve spacing"))
        for ok, what in checks:
            if not ok:
                raise ValueError(f"{self.name}: the {what} is outside what the camera takes")
        words = np.zeros(405, dtype=np.uint32)
        words[SLOTS] = ((d[..., 0] & 127) << 16 | (d[..., 1] & 127) << 8 | d[..., 2] & 127).astype(np.uint32)
        ints = lambda a: [int(x) for x in np.asarray(a).ravel()]
        body = ENTRY.pack(self.ident.encode("ascii"), self.name.encode("ascii"), self.short.encode("ascii"), self.word, self.mask,
                          self.flags, *ints(self.photo_matrix), *ints(self.live_matrix), *ints(self.photo_colour),
                          *ints(self.live_colour), *self.blend, *ints(words), *ints(self.photo_curve), *ints(self.live_curve),
                          *self.photo_spacing, *self.live_spacing, self.tail, 0)[:-4]
        return body + struct.pack("<I", zlib.crc32(body))

    def renamed(self, ident, name, **parts):
        return replace(self, ident=ident[:31], name=name, short=re.sub("[^A-Za-z0-9]", "", name)[:11], **parts)


def fnv1a(data):
    h = 0x811C9DC5
    for b in data:
        h = (h ^ b) * 0x01000193 & 0xFFFFFFFF
    return h


class Mod:
    """The user's FilmSims3D.mod. `looks` is a list of 56; build() gives the file with those looks and right checksums."""

    def __init__(self, raw):
        sha = hashlib.sha256(raw).hexdigest()
        if sha not in KNOWN:
            raise Stop(f"this {NAME} is not the version the tool knows, so it is left alone.\n"
                       f"  found  {sha}\n  known  " + "\n         ".join(f"{k}  ({v})" for k, v in KNOWN.items()))
        self.raw = raw
        self.at = raw.index(MAGIC)
        if raw.count(MAGIC) != 1 or struct.unpack_from("<4I", raw, self.at + 8) != (1, COUNT, SIZE, 0):
            raise Stop(f"the look table in {NAME} is not laid out as expected")
        self.looks = [Look.unpack(raw[p:p + SIZE]) for p in self.places()]
        verify(raw)

    def places(self, raw=None):
        """Where the 56 looks start."""
        at = self.at if raw is None else raw.index(MAGIC)
        return range(at + HEAD, at + HEAD + COUNT * SIZE, SIZE)

    def build(self):
        out = bytearray(self.raw)
        for p, look in zip(self.places(), self.looks):
            out[p:p + SIZE] = look.pack()
        end = self.at + HEAD + COUNT * SIZE
        struct.pack_into("<I", out, end, zlib.crc32(out[self.at:end]))
        start, length = _code(out)
        struct.pack_into("<I", out, 48, fnv1a(out[start:start + length]))
        out = bytes(out)
        verify(out)
        same = lambda a, b: a[:48] + a[52:self.at + HEAD] + a[end + 4:] == b[:48] + b[52:self.at + HEAD] + b[end + 4:]
        if len(out) != len(self.raw) or not same(out, self.raw):
            raise ValueError("something outside the look table changed")
        return out


def _code(raw):
    """Start and length of the part the mod loader checks before it starts the mod."""
    size, hooks = struct.unpack_from("<I", raw, 44)[0], struct.unpack_from("<I", raw, 64)[0]
    return 68 + 40 * hooks, size


def verify(raw):
    """Checks a finished file the way it is checked later: every look, the whole table, the whole mod."""
    at = raw.index(MAGIC)
    end = at + HEAD + COUNT * SIZE
    bad = [n + 1 for n, p in enumerate(range(at + HEAD, end, SIZE))
           if zlib.crc32(raw[p:p + SIZE - 4]) != struct.unpack_from("<I", raw, p + SIZE - 4)[0]]
    if bad:
        raise ValueError(f"wrong checksum in look {bad}")
    if zlib.crc32(raw[at:end]) != struct.unpack_from("<I", raw, end)[0]:
        raise ValueError("wrong checksum over the look table")
    start, length = _code(raw)
    if fnv1a(raw[start:start + length]) != struct.unpack_from("<I", raw, 48)[0]:
        raise ValueError("wrong checksum over the mod")


def clean_name(text):
    """A name the camera's font can show: no accents, at most 25 characters."""
    import unicodedata
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    plain = re.sub(r"\s+", " ", "".join(c if c in LETTERS else " " for c in plain)).strip()
    return plain[:NAME_MAX].strip()
