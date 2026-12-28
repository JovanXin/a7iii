#!/usr/bin/env python3
"""rawvideo.py: turn RAW frames of a Sony A7 III into a numbered CinemaDNG sequence that DaVinci Resolve opens as one clip.

  rawvideo.py burst  OUT_FOLDER --fps 10 PHOTO.ARW PHOTO.ARW ...   a silent RAW burst (Sony ARW files, compressed or uncompressed)
  rawvideo.py probe  OUT_FOLDER CLIP.RPB [--fps 23.976]            the frames the mod "RAW Probe" saved
  rawvideo.py frames OUT_FOLDER FILE.BIN --width W --height H --packing craw2|12|14|16 --fps F   bare frames, one after the other
  rawvideo.py info   FILE ...                                      what is in an .ARW, .RPB or .dng file

Wrong colours in a probe clip: try --pattern GRBG, GBRG or BGGR. Slanted or torn: try --width W (the height follows from the data).

Only the Python standard library and numpy. The source files are only read, never changed. In Resolve: Media page, the folder shows
one clip. If Resolve shows single pictures instead, set the Media Storage menu to "Frame Display Mode: Sequence".
"""
import argparse, os, struct, sys
from fractions import Fraction
import numpy as np

BLACK, WHITE = 512, 15360            # A7 III, 14-bit scale: the numbers this body writes into its own ARW files (tags 0x7310 and 0x787f)
MODEL = b"ILCE-7M3"
# XYZ (D65) to camera, x 10000. Checked against the table inside LibRaw by test_rawvideo.py.
COLOR = (7374, -2389, -551, -5435, 13162, 2519, -1006, 1795, 6552)
CURVE_ILCE = (8000, 10400, 12900, 14100)   # the four knees of Sony's tone curve when a file does not carry its own (tag 0x7010)


# ---------------------------------------------------------------------------------------------------- pixel formats
def sony_curve(knees=CURVE_ILCE):
    """Sony's tone curve: 4096 steps in, 14 bits out. Five straight pieces, each twice as steep as the one before."""
    k = [0] + [(v >> 2) & 0xFFF for v in knees] + [4095]
    out = np.zeros(4096, np.uint32)
    for piece in range(5):
        a, b = k[piece], k[piece + 1]
        if b > a:
            out[a + 1:b + 1] = out[a] + np.arange(1, b - a + 1, dtype=np.uint32) * (1 << piece)
    return np.minimum(out, 16383).astype(np.uint16)


def craw2_codes(buf, width, height):
    """Sony's compressed RAW, 1 byte per pixel: 16 bytes hold 16 pixels of one colour of one line (11-bit largest, 11-bit smallest,
    where the two sit, then fourteen 7-bit steps). Two such blocks lie side by side: even columns, then odd ones.
    Returns the 11-bit codes (before the tone curve)."""
    if width % 32:
        raise ValueError("the width of compressed RAW is a multiple of 32")
    w = np.frombuffer(buf, "<u4", width * height // 4).reshape(-1, 4).astype(np.uint64)
    lo, hi = w[:, 0] | (w[:, 1] << np.uint64(32)), w[:, 2] | (w[:, 3] << np.uint64(32))
    n = lo.shape[0]
    big, small = (lo & np.uint64(0x7FF)).astype(np.int32), ((lo >> np.uint64(11)) & np.uint64(0x7FF)).astype(np.int32)
    at_big, at_small = ((lo >> np.uint64(22)) & np.uint64(15)).astype(np.int64), ((lo >> np.uint64(26)) & np.uint64(15)).astype(np.int64)
    span, shift = big - small, np.zeros(n, np.int32)
    for s in range(4):
        shift += (span >= (0x80 << s)).astype(np.int32)
    steps = np.empty((n, 14), np.int32)
    for i in range(14):
        bit = 30 + 7 * i
        if bit + 7 <= 64:
            v = lo >> np.uint64(bit)
        elif bit >= 64:
            v = hi >> np.uint64(bit - 64)
        else:
            v = (lo >> np.uint64(bit)) | (hi << np.uint64(64 - bit))
        steps[:, i] = (v & np.uint64(0x7F)).astype(np.int32)
    vals = np.minimum((steps << shift[:, None]) + small[:, None], 0x7FF)
    # the fourteen steps fill the places that are neither the largest nor the smallest. When both point to the same place there are
    # fifteen such places and only fourteen steps: the last one then reads the seven bits behind the block, which are not ours.
    place = np.arange(16)[None, :]
    is_big, is_small = place == at_big[:, None], place == at_small[:, None]
    free = ~(is_big | is_small)
    order = np.minimum(np.cumsum(free, axis=1) - 1, 13)
    px = np.take_along_axis(vals, np.maximum(order, 0), axis=1)
    px = np.where(is_small, small[:, None], px)
    px = np.where(is_big, big[:, None], px)
    px = px.reshape(height, width // 32, 2, 16).transpose(0, 1, 3, 2).reshape(height, width)
    return px.astype(np.uint16)


def craw2_pack(codes):
    """The other way round, for tests: 11-bit codes to compressed RAW."""
    h, w = codes.shape
    g = codes.astype(np.int64).reshape(h, w // 32, 16, 2).transpose(0, 1, 3, 2).reshape(-1, 16)
    n = g.shape[0]
    at_big, at_small = g.argmax(1), g.argmin(1)
    same = at_big == at_small
    at_small = np.where(same, (at_big + 1) % 16, at_small)
    r = np.arange(n)
    big, small = g[r, at_big], g[r, at_small]
    span, shift = big - small, np.zeros(n, np.int64)
    for s in range(4):
        shift += span >= (0x80 << s)
    mask = np.ones((n, 16), bool); mask[r, at_big] = False; mask[r, at_small] = False
    rest = g[mask].reshape(n, 14)
    steps = np.minimum((rest - small[:, None]) >> shift[:, None], 0x7F)
    lo = (big | (small << 11) | (at_big << 22) | (at_small << 26)).astype(np.uint64)
    hi = np.zeros(n, np.uint64)
    for i in range(14):
        bit, v = 30 + 7 * i, steps[:, i].astype(np.uint64)
        if bit < 64:
            lo |= (v << np.uint64(bit))
            if bit + 7 > 64:
                hi |= v >> np.uint64(64 - bit)
        else:
            hi |= v << np.uint64(bit - 64)
    return np.stack([lo, hi], 1).astype("<u8").tobytes()


def unpack_bits(buf, width, height, bits, pitch=None):
    """12- or 14-bit pixels packed tightly, lowest bits first (that is how the camera's memory channels pack them)."""
    pitch = pitch or (width * bits + 7) // 8
    a = np.frombuffer(buf, np.uint8, pitch * height).reshape(height, pitch)
    if bits == 12:
        need = (width + 1) // 2 * 3
        b = a[:, :need].astype(np.uint16) if pitch >= need else np.pad(a, ((0, 0), (0, need - pitch))).astype(np.uint16)
        out = np.empty((height, (width + 1) // 2 * 2), np.uint16)
        out[:, 0::2] = b[:, 0::3] | ((b[:, 1::3] & 15) << 8)
        out[:, 1::2] = (b[:, 1::3] >> 4) | (b[:, 2::3] << 4)
        return out[:, :width]
    if bits == 14:
        groups = (width + 3) // 4
        need = groups * 7
        b = (a[:, :need] if pitch >= need else np.pad(a, ((0, 0), (0, need - pitch)))).reshape(height, groups, 7).astype(np.uint64)
        v = np.zeros((height, groups), np.uint64)
        for i in range(7):
            v |= b[:, :, i] << np.uint64(8 * i)
        return np.stack([(v >> np.uint64(14 * i)) & np.uint64(0x3FFF) for i in range(4)], 2).reshape(height, groups * 4)[:, :width].astype(np.uint16)
    raise ValueError("12 or 14 bits")


def pack12_be(px):
    """12-bit pixels the way a TIFF stores them: highest bits first."""
    h, w = px.shape
    if w % 2:
        px = np.pad(px, ((0, 0), (0, 1))); w += 1
    a, b = px[:, 0::2].astype(np.uint16), px[:, 1::2].astype(np.uint16)
    out = np.empty((h, w // 2 * 3), np.uint8)
    out[:, 0::3], out[:, 1::3], out[:, 2::3] = a >> 4, ((a & 15) << 4) | (b >> 8), b & 255
    return out.tobytes()


# ---------------------------------------------------------------------------------------------------- reading ARW
SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}


def read_ifd(d, off, bo):
    n, = struct.unpack_from(bo + "H", d, off)
    if n > 1000:
        raise ValueError("this is not a TIFF directory")
    tags = {}
    for i in range(n):
        t, ty, cnt = struct.unpack_from(bo + "HHI", d, off + 2 + 12 * i)
        size = SIZES.get(ty, 1) * cnt
        at = off + 10 + 12 * i
        if size > 4:
            at, = struct.unpack_from(bo + "I", d, at)
        tags[t] = (ty, cnt, at)
    nxt, = struct.unpack_from(bo + "I", d, off + 2 + 12 * n)
    return tags, nxt


def values(d, tags, t, bo):
    if t not in tags:
        return None
    ty, cnt, at = tags[t]
    if ty in (1, 7, 2, 6):
        return bytes(d[at:at + cnt])
    if ty in (5, 10):
        v = struct.unpack_from(bo + ("II" if ty == 5 else "ii") * cnt, d, at)
        return [Fraction(v[2 * i], v[2 * i + 1] or 1) for i in range(cnt)]
    return list(struct.unpack_from(bo + {3: "H", 4: "I", 8: "h", 9: "i", 11: "f", 12: "d", 13: "I"}[ty] * cnt, d, at))


def sr2_plain(data, key):
    """Sony hides the white balance and the black level in a block that is XORed with a number sequence made from a key in the file."""
    pad, k = [], key
    for _ in range(4):
        k = (k * 48828125 + 1) & 0xFFFFFFFF
        pad.append(k)
    pad[3] = ((pad[3] << 1) | ((pad[0] ^ pad[2]) >> 31)) & 0xFFFFFFFF
    for i in range(4, 127):
        pad.append((((pad[i - 4] ^ pad[i - 2]) << 1) | ((pad[i - 3] ^ pad[i - 1]) >> 31)) & 0xFFFFFFFF)
    pad.append(0)
    out = bytearray()
    for i in range(len(data) // 4):
        p = 127 + i
        pad[p & 127] = pad[(p + 1) & 127] ^ pad[(p + 65) & 127]
        out += struct.pack(">I", struct.unpack_from(">I", data, 4 * i)[0] ^ pad[p & 127])
    return bytes(out)


class Frame:
    """One RAW picture. codes + table: the numbers to store and what they mean on the 14-bit scale (table None = they are the scale)."""
    def __init__(self, codes, table, black=(BLACK,) * 4, white=WHITE, neutral=None, crop=None, when=None, exposure=None, iso=None, fnumber=None, matrix=COLOR):
        self.codes, self.table, self.black, self.white, self.neutral, self.crop = codes, table, tuple(black), white, neutral, crop
        self.when, self.exposure, self.iso, self.fnumber, self.matrix = when, exposure, iso, fnumber, matrix
        self.pattern = "RGGB"

    def linear(self):
        return self.table[self.codes] if self.table is not None else self.codes


def read_arw(path, header_only=False):
    with open(path, "rb") as f:
        d = f.read()
    bo = {b"II": "<", b"MM": ">"}.get(d[:2])
    if not bo or struct.unpack_from(bo + "H", d, 2)[0] != 42:
        raise ValueError(f"{path}: not an ARW file")
    ifd0, _ = read_ifd(d, struct.unpack_from(bo + "I", d, 4)[0], bo)
    model = (values(d, ifd0, 0x110, bo) or b"").rstrip(b"\0 ")
    raw = None
    for off in values(d, ifd0, 0x14A, bo) or []:
        t, _ = read_ifd(d, off, bo)
        if (values(d, t, 0x106, bo) or [0])[0] == 32803:
            raw = t
    if raw is None:
        raise ValueError(f"{path}: no RAW picture inside")
    g = lambda t, n=0: (values(d, raw, t, bo) or [None])[n]
    w, h, comp, off, cnt, bits = g(0x100), g(0x101), g(0x103), g(0x111), g(0x117), g(0x102)
    if len(values(d, raw, 0x111, bo)) != 1:
        raise ValueError(f"{path}: this kind of RAW (several pieces, lossless) is not from an A7 III")
    black, white, neutral = (BLACK,) * 4, WHITE, None
    priv = ifd0.get(0xC634)
    if priv:
        try:                                               # the hidden block: white balance, black and white level
            at = struct.unpack_from("<I", d, priv[2])[0]
            sr2, _ = read_ifd(d, at, bo)
            s_off, s_len, key = (values(d, sr2, t, bo)[0] if t != 0x7221 else struct.unpack_from("<I", d, sr2[t][2])[0] for t in (0x7200, 0x7201, 0x7221))
            plain = bytes(s_off) + sr2_plain(d[s_off:s_off + s_len], key) if s_off < 1 << 22 else None
            sub, _ = read_ifd(plain, s_off, bo)
            b4, wb, wl = values(plain, sub, 0x7310, bo), values(plain, sub, 0x7313, bo), values(plain, sub, 0x787F, bo)
            if b4 and all(0 < v < 2048 for v in b4): black = tuple(b4)
            if wl and all(4096 <= v < 16384 for v in wl): white = min(wl)
            if wb and all(0 < v < 16384 for v in wb): neutral = (wb[1] / wb[0], 1.0, wb[1] / wb[3])
        except (struct.error, ValueError, IndexError, KeyError, TypeError):
            pass
    ex = {}
    if 0x8769 in ifd0:
        e, _ = read_ifd(d, values(d, ifd0, 0x8769, bo)[0], bo)
        ex = dict(when=values(d, e, 0x9003, bo), exposure=(values(d, e, 0x829A, bo) or [None])[0], iso=(values(d, e, 0x8827, bo) or [None])[0],
                  fnumber=(values(d, e, 0x829D, bo) or [None])[0])
    crop = None
    if 0xC61F in raw and 0xC620 in raw:
        crop = tuple(int(v) for v in values(d, raw, 0xC61F, bo) + values(d, raw, 0xC620, bo))
    info = dict(model=model.decode("latin1"), width=w, height=h, compression=comp, bits=bits, bytes=cnt, black=black, white=white, neutral=neutral, crop=crop, **ex)
    if header_only:
        return info
    if len(d) < off + cnt:
        raise ValueError(f"{path}: the file is cut off")
    if comp == 32767 and cnt == w * h:
        knees = values(d, raw, 0x7010, bo) or CURVE_ILCE
        fr = Frame(craw2_codes(d[off:off + cnt], w, h), sony_curve(knees)[np.arange(2048) << 1], black, white, neutral, crop)
    elif cnt == w * h * 2:
        fr = Frame(np.frombuffer(d, bo + "u2", w * h, off).reshape(h, w).astype(np.uint16), None, black, white, neutral, crop)
    else:
        raise ValueError(f"{path}: unknown packing ({comp}, {cnt} bytes for {w} x {h})")
    fr.when, fr.exposure, fr.iso, fr.fnumber = (ex.get(k) for k in ("when", "exposure", "iso", "fnumber"))
    return fr


# ---------------------------------------------------------------------------------------------------- the probe's own file
RPB_MAGIC = b"RPB1"
RPB_HEAD = "<4s7I"           # magic, bytes of this head, width, height, bytes per frame, packing (0 = 16 bit, 1 = compressed), black, driver mode
RPB_FRAME = "<4s7I"          # "FRM1", number, milliseconds, half, address, bit 0 recording + Sony's counters, twice the half (different: spoiled)


def read_rpb(path):
    with open(path, "rb") as f:
        d = f.read()
    m, hl, w, h, n, packing, black, mode = struct.unpack_from(RPB_HEAD, d, 0)
    if m != RPB_MAGIC or hl < 32 or not (0 < w <= 8192 and 0 < h <= 6144) or n < w * h * (1 if packing else 2):
        raise ValueError(f"{path}: not a RAW Probe file")
    p, out = hl, []
    while p + 32 + n <= len(d):
        fm, no, ms, half, addr, rec, before, after = struct.unpack_from(RPB_FRAME, d, p)
        if fm != b"FRM1":
            raise ValueError(f"{path}: frame {len(out)} is damaged")
        out.append((dict(no=no, ms=ms, half=half, addr=addr, rec=rec & 1, counters=rec >> 8, whole=before == after), d[p + 32:p + 32 + n]))
        p += 32 + n
    return dict(width=w, height=h, bytes=n, packing=packing, black=black, mode=mode, frames=out)


# ---------------------------------------------------------------------------------------------------- writing CinemaDNG
def rat(x, den=10000):
    f = Fraction(x).limit_denominator(den) if not isinstance(x, Fraction) else x
    return f.numerator, f.denominator


def time_code(i, fps):
    """SMPTE 12M time code as eight bytes, the number of the frame counted from 00:00:00:00."""
    n = max(1, round(float(fps)))
    s, f = divmod(i, n)
    f = min(f, 39)
    bcd = lambda v: (v // 10) << 4 | v % 10
    return bytes([bcd(f), bcd(s % 60), bcd(s // 60 % 60), bcd(s // 3600 % 24), 0, 0, 0, 0])


def dng_bytes(fr, i, fps, crop=None, name=b"Sony ILCE-7M3"):
    px = fr.codes
    if crop:
        x, y, w, h = crop
        px = px[y:y + h, x:x + w]
    h, w = px.shape
    if fr.table is not None and len(fr.table) <= 4096:       # keep the camera's own numbers in 12 bits and add the table that explains them
        bits, data = 12, pack12_be(px)
        table = np.concatenate([fr.table, np.full(4096 - len(fr.table), fr.table[-1], np.uint16)]).astype("<u2")
    else:
        bits, data, table = 16, px.astype("<u2").tobytes(), None
    A, L, S, R, U, SR, B = 2, 4, 3, 5, 7, 10, 1
    T = []
    add = lambda t, ty, v: T.append((t, ty, v))
    add(254, L, [0]); add(256, L, [w]); add(257, L, [h]); add(258, S, [bits]); add(259, S, [1]); add(262, S, [32803])
    add(271, A, b"Sony\0"); add(272, A, MODEL + b"\0"); add(273, L, [0]); add(274, S, [1]); add(277, S, [1]); add(278, L, [h]); add(279, L, [len(data)])
    add(284, S, [1]); add(305, A, b"rawvideo.py\0")
    if fr.when: add(306, A, bytes(fr.when).rstrip(b"\0") + b"\0")
    add(33421, S, [2, 2]); add(33422, B, bytes("RGB".index(c) for c in fr.pattern))
    if fr.exposure: add(33434, R, [fr.exposure])
    if fr.fnumber: add(33437, R, [fr.fnumber])
    if fr.iso: add(34855, S, [min(int(fr.iso), 65535)])
    add(50706, B, bytes([1, 4, 0, 0])); add(50707, B, bytes([1, 1, 0, 0])); add(50708, A, name + b"\0")
    add(50710, B, bytes([0, 1, 2])); add(50711, S, [1])
    if table is not None: add(50712, S, table)
    add(50713, S, [2, 2]); add(50714, S, list(fr.black)); add(50717, L, [fr.white])
    add(50721, SR, [Fraction(c, 10000) for c in fr.matrix])
    n = fr.neutral or (0.5, 1.0, 0.65)                       # nothing known: about daylight, set the white balance in Resolve
    add(50728, R, [Fraction(v).limit_denominator(100000) for v in n])
    add(50778, S, [21])                                      # the matrix is for daylight D65
    add(51043, B, time_code(i, fps)); add(51044, SR, [Fraction(fps).limit_denominator(1001)])
    T.sort(key=lambda t: t[0])
    head, body, extra = 8, b"", b""
    at = head + 2 + 12 * len(T) + 4
    rows = []
    for t, ty, v in T:
        if ty in (A, B, U): raw, cnt = bytes(v), len(v)
        elif isinstance(v, np.ndarray): raw, cnt = v.tobytes(), len(v)
        elif ty == S: raw, cnt = struct.pack("<%dH" % len(v), *v), len(v)
        elif ty == L: raw, cnt = struct.pack("<%dI" % len(v), *v), len(v)
        else: raw, cnt = b"".join(struct.pack("<ii" if ty == SR else "<II", f.numerator, f.denominator) for f in v), len(v)
        rows.append([t, ty, cnt, raw])
    for r in rows:
        if len(r[3]) > 4:
            off = at + len(extra)
            extra += r[3] + b"\0" * (-len(r[3]) % 4)
            r[3] = struct.pack("<I", off)
    data_at = (at + len(extra) + 511) // 512 * 512
    for r in rows:
        if r[0] == 273: r[3] = struct.pack("<I", data_at)
        body += struct.pack("<HHI", r[0], r[1], r[2]) + r[3].ljust(4, b"\0")
    out = b"II" + struct.pack("<HI", 42, head) + struct.pack("<H", len(rows)) + body + struct.pack("<I", 0) + extra
    return out.ljust(data_at, b"\0") + data


def parse_fps(s):
    named = {"23.976": Fraction(24000, 1001), "23.98": Fraction(24000, 1001), "29.97": Fraction(30000, 1001), "59.94": Fraction(60000, 1001), "47.95": Fraction(48000, 1001), "119.88": Fraction(120000, 1001)}
    f = named.get(s) or Fraction(s)
    if not 0 < f <= 1000:
        raise argparse.ArgumentTypeError("frames per second")
    return f


def write_clip(out, frames, fps, crop=None, limit_mb=None):
    """frames: an iterable of Frame. One folder = one clip, numbered without a gap."""
    out = os.path.abspath(out)
    if os.path.exists(out) and os.listdir(out):
        raise SystemExit(f"{out} is not empty: give a new folder, one folder is one clip")
    os.makedirs(out, exist_ok=True)
    clip, n, total = os.path.basename(out) or "clip", 0, 0
    for i, fr in enumerate(frames):
        d = dng_bytes(fr, i, fps, crop)
        st = os.statvfs(out)
        if st.f_bavail * st.f_frsize < len(d) + (limit_mb or 2048) * 2 ** 20:
            raise SystemExit(f"stopped after {n} frames: the disk is nearly full")
        with open(os.path.join(out, f"{clip}_{i:06d}.dng"), "wb") as f:
            f.write(d)
        n += 1; total += len(d)
    return n, total


def centre_crop(w, h, want):
    if not want:
        return None
    cw, ch = (int(v) for v in want.lower().split("x"))
    cw, ch = cw // 2 * 2, ch // 2 * 2
    if not (0 < cw <= w and 0 < ch <= h):
        raise SystemExit(f"--crop: at most {w}x{h}")
    return (w - cw) // 4 * 2, (h - ch) // 4 * 2, cw, ch     # even corner: the colour pattern stays the same


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["burst", "probe", "frames", "info"])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--fps", type=parse_fps)
    ap.add_argument("--width", type=int); ap.add_argument("--height", type=int); ap.add_argument("--pitch", type=int, help="bytes per line, when lines are padded")
    ap.add_argument("--packing", choices=["craw2", "12", "14", "16"]); ap.add_argument("--black", type=int); ap.add_argument("--white", type=int)
    ap.add_argument("--pattern", choices=["RGGB", "GRBG", "GBRG", "BGGR"], help="order of the colours, first two of line 1, then of line 2")
    ap.add_argument("--crop", help="keep only the middle, for example 6000x3376 (16:9)")
    ap.add_argument("--min-free-mb", type=int, default=2048, help="stop when less than this would be left on the disk")
    a = ap.parse_intermixed_args(argv)                           # options may stand between the folder and the files
    if a.what == "info":
        for p in a.files:
            if p.lower().endswith(".rpb"):
                r = read_rpb(p); fs = r.pop("frames"); print(p, r, len(fs), "frames", [f[0] for f in fs[:3]])
            else:
                print(p, read_arw(p, True))
        return 0
    out, files = a.files[0], a.files[1:]
    if not files:
        ap.error("give the folder for the clip first, then the RAW files")
    if a.what == "burst":
        files = sorted(files); info = read_arw(files[0], True)
        sizes = {(i["width"], i["height"]) for i in (read_arw(p, True) for p in files)}
        if len(sizes) > 1:
            raise SystemExit("the photos have different sizes: one clip needs one size")
        fps = a.fps or Fraction(10)
        crop = centre_crop(info["width"], info["height"], a.crop) or info["crop"]
        frames = (read_arw(p) for p in files)
    elif a.what == "probe":
        if len(files) != 1: ap.error("one .RPB file")
        r = read_rpb(files[0]); whole = [f for f in r["frames"] if f[0]["whole"]]
        if not whole: raise SystemExit("no complete frame in this file")
        a0, a1 = whole[0][0], whole[-1][0]                       # by the number of the frame: one that was left out still took its time
        guess = Fraction(round(1e6 * (a1["no"] - a0["no"]) / max(1, a1["ms"] - a0["ms"])), 1000) if len(whole) > 1 else Fraction(24)
        w = a.width or r["width"]
        h = a.height or (r["height"] if w == r["width"] else r["bytes"] // (1 if r["packing"] == 1 else 2) // w)
        if w * h * (1 if r["packing"] == 1 else 2) > r["bytes"]: ap.error(f"{w} x {h} is more than the {r['bytes']} bytes of a frame")
        fps, crop, black = a.fps or guess, centre_crop(w, h, a.crop), ((a.black if a.black is not None else r["black"]),) * 4
        if r["packing"] == 1:
            table = sony_curve()[np.arange(2048) << 1]
            frames = (Frame(craw2_codes(b, w, h), table, black) for _, b in whole)
        else:
            frames = (Frame(np.frombuffer(b, "<u2", w * h).reshape(h, w), None, black, a.white or WHITE) for _, b in whole)
        print(f"{len(whole)} of {len(r['frames'])} frames are complete")
    else:
        if not (a.width and a.height and a.packing): ap.error("frames needs --width, --height and --packing")
        w, h, fps = a.width, a.height, a.fps or Fraction(24000, 1001)
        pitch = a.pitch or {"craw2": w, "12": (w * 12 + 7) // 8, "14": (w * 14 + 7) // 8, "16": w * 2}[a.packing]
        n, crop, black = pitch * h, centre_crop(w, h, a.crop), (a.black if a.black is not None else BLACK,) * 4

        def bare():
            for p in files:
                with open(p, "rb") as f:
                    while True:
                        b = f.read(n)
                        if len(b) < n:
                            if b: print(f"{p}: {len(b)} bytes at the end are not a whole frame, left out")
                            break
                        if a.packing == "craw2":
                            yield Frame(craw2_codes(b, w, h), sony_curve()[np.arange(2048) << 1], black, a.white or WHITE)
                        elif a.packing == "16":
                            yield Frame(np.frombuffer(b, "<u2").reshape(h, pitch // 2)[:, :w], None, black, a.white or WHITE)
                        else:
                            yield Frame(unpack_bits(b, w, h, int(a.packing), pitch), None, black, a.white or ((1 << int(a.packing)) - 1))
        frames = bare()
    if a.pattern:
        def ordered(source):
            for fr in source:
                fr.pattern = a.pattern
                yield fr
        frames = ordered(frames)
    n, total = write_clip(out, frames, fps, crop, a.min_free_mb)
    print(f"{n} frames, {float(fps):.3f} per second = {n / float(fps):.2f} s, {total / 1e6:.1f} MB in {os.path.abspath(out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
