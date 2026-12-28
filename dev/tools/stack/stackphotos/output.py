"""Writes finished pictures: 16-bit or 32-bit TIFF and JPEG, with colour profile and the first photo's shooting data.

Nothing here ever opens an existing file for writing: names that are taken get a number.
"""
import io
import os
import struct

import numpy as np
from PIL import Image

from . import exif


MADE = None                                                  # told about every file as it appears (see app.py)


def made(path):
    if MADE:
        MADE(path)


def free_name(folder, stem, exts):
    """A stem in `folder` for which none of the endings exists yet."""
    n = 1
    while True:
        s = stem if n == 1 else '%s_%d' % (stem, n)
        if not any(os.path.exists(os.path.join(folder, s + e)) for e in exts):
            return os.path.join(folder, s)
        n += 1


TURN = {1: (0, False), 2: (0, True), 3: (2, False), 4: (2, True), 5: (3, True), 6: (3, False), 7: (1, True), 8: (1, False)}


def upright(a, orientation):
    """The picture turned the way the camera was held (a view, no copy)."""
    k, flip = TURN.get(orientation, (0, False))
    a = np.rot90(a, k) if k else a
    return a[:, ::-1] if flip else a


def write_tiff(path, a, icc, shot, note, srgb=False, block=256):
    """a: (h, w, 3) uint16 or float32. Written in strips, so turned or huge pictures need no second copy."""
    h, w = a.shape[:2]
    size = a.dtype.itemsize
    if h * w * 3 * size > 4_200_000_000:
        raise ValueError('picture too large for a TIFF file')
    rows = max(1, min(block, h))
    tmp = path + '.part'
    try:
        with open(tmp, 'xb') as f:
            made(tmp)
            f.write(b'II*\0\0\0\0\0')
            offs, lens = [], []
            for y in range(0, h, rows):
                d = np.ascontiguousarray(a[y:y + rows]).astype(a.dtype.newbyteorder('<'), copy=False)
                offs.append(f.tell())
                f.write(d.data)
                lens.append(d.nbytes)
            if f.tell() & 1:
                f.write(b'\0')
            main, ex, gps = exif.tag_sets(shot, w, h, note, srgb)
            L = lambda *v: (4, len(v), struct.pack('<%dI' % len(v), *v))
            S = lambda *v: (3, len(v), struct.pack('<%dH' % len(v), *v))
            main.update({254: L(0), 256: L(w), 257: L(h), 258: S(*[size * 8] * 3), 259: S(1), 262: S(2), 273: L(*offs),
                         277: S(3), 278: L(rows), 279: L(*lens), 282: (5, 1, struct.pack('<II', 300, 1)),
                         283: (5, 1, struct.pack('<II', 300, 1)), 284: S(1), 296: S(2),
                         339: S(*[3 if a.dtype.kind == 'f' else 1] * 3), 34675: (7, len(icc), icc)})
            at = f.tell()
            f.write(exif.pack_all(main, ex, gps, at))
            f.seek(4)
            f.write(struct.pack('<I', at))
        _put(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _put(tmp, path):
    """Gives the finished file its name, refusing to replace anything."""
    try:
        os.link(tmp, path)
        made(path)
        os.unlink(tmp)
    except FileExistsError:
        raise
    except OSError:                                          # memory cards and many external disks know no second names
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))        # takes the name, or fails if it is taken
        made(path)
        os.replace(tmp, path)


def write_jpeg(path, a, icc, shot, note, quality=95, srgb=True):
    """a: (h, w, 3) uint8."""
    h, w = a.shape[:2]
    if max(h, w) > 65500:
        raise ValueError('picture too large for a JPEG file')
    tmp = path + '.part'
    try:
        im = Image.fromarray(np.ascontiguousarray(a))
        with open(tmp, 'xb') as f:
            made(tmp)
            im.save(f, 'JPEG', quality=quality, subsampling=0, icc_profile=icc, dpi=(300, 300),
                    exif=exif.jpeg_block(shot, w, h, note, srgb))
        _put(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def write_new(path, write):
    """A new file, filled by write(f): it appears under its name only when complete."""
    tmp = path + '.part'
    try:
        with open(tmp, 'xb') as f:
            made(tmp)
            write(f)
        _put(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def write_png(path, a):
    """a: (h, w) uint8."""
    write_new(path, lambda f: Image.fromarray(a).save(f, 'PNG'))


def icc_of(path):
    """The colour profile stored in a JPEG or TIFF, or None."""
    try:
        with Image.open(path) as im:
            return im.info.get('icc_profile')
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
