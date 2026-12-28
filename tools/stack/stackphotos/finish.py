"""Turns merged light into finished files: a 16-bit TIFF, a JPEG and, on request, a 32-bit TIFF."""
import os
import tempfile

import numpy as np

from . import color, output


def big_array(shape, dtype):
    """An array in memory, or in a temporary file that vanishes by itself when it would be large."""
    size = int(np.prod(shape)) * np.dtype(dtype).itemsize
    if size < 200_000_000:
        return np.empty(shape, dtype)
    with tempfile.TemporaryFile(prefix='stack-photos-') as f:
        return np.memmap(f, dtype, 'w+', shape=tuple(shape))


class Finish:
    """Takes finished-size rows of linear light in any order and writes the files at the end."""

    def __init__(self, size, series, deep=False):
        """size: width, height. series: gives the colours (raw photos: a camera matrix; others: their own profile)."""
        self.w, self.h = size
        self.cam, self.icc, self.code = series.cam, series.icc, series.code
        self.p16 = big_array((self.h, self.w, 3), np.uint16)
        # a very wide picture: the 8-bit one stays in memory, so that the temporary files stay below about 1.5 GB
        wide = self.w * self.h * 9 > 1_450_000_000
        self.p8 = (np.empty if wide else big_array)((self.h, self.w, 3), np.uint8)
        self.p32 = big_array((self.h, self.w, 3), np.float32) if deep else None
        self.turn = None                                     # set when the rows already stand the right way up

    @property
    def raw(self):
        return self.cam is not None

    def put(self, y, rows, light=None, gain=1.0, x=0):
        """rows: linear pixels for the 16-bit and 8-bit files. light: other pixels for the 32-bit file (times gain)."""
        e, r = y + len(rows), x + rows.shape[1]
        if self.raw:
            self.p16[y:e, x:r] = color.develop(rows, self.cam, 'p3', 16, row0=y)
            self.p8[y:e, x:r] = color.develop(rows, self.cam, 'srgb', 8, row0=y)
        else:
            self.p16[y:e, x:r] = color.code_only(rows, self._curve(), 16, y)
            self.p8[y:e, x:r] = color.code_only(rows, self._curve(), 8, y)
        if self.p32 is not None:
            light = rows if light is None else light
            self.p32[y:e, x:r] = color.to_wide(light, self.cam if self.raw else np.eye(3), gain)

    def _curve(self):
        if isinstance(self.code, str):                       # 32-bit photos come in as plain light
            self.code = color.table(color.encode)
            self.icc = color.profile('srgb')
        return self.code

    def whole(self, image, rows=512):
        for y in range(0, self.h, rows):
            self.put(y, image[y:y + rows])
        return self

    def save(self, folder, name, shot, note, jpeg=True):
        """Writes NAME.tif, NAME.jpg (and NAME_32bit.tif) into folder. Returns the paths."""
        os.makedirs(folder, exist_ok=True)
        ends = ['.tif'] + (['.jpg'] if jpeg else []) + (['_32bit.tif'] if self.p32 is not None else [])
        base = output.free_name(folder, name, ends)
        turn = self.turn or shot.orientation
        icc16 = color.profile('p3') if self.raw else self.icc
        icc8 = color.profile('srgb') if self.raw else self.icc
        plain = self.raw or not shot.adobe_rgb
        done = []
        output.write_tiff(base + '.tif', output.upright(self.p16, turn), icc16, shot, note)
        done.append(base + '.tif')
        if jpeg:
            output.write_jpeg(base + '.jpg', output.upright(self.p8, turn), icc8, shot, note, srgb=plain)
            done.append(base + '.jpg')
        if self.p32 is not None:
            icc = color.profile('wide') if self.raw else color.linear_profile(self.icc)
            output.write_tiff(base + '_32bit.tif', output.upright(self.p32, turn), icc, shot, note)
            done.append(base + '_32bit.tif')
        return done
