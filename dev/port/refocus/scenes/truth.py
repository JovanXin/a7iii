#!/usr/bin/env python3
"""truth.py SCENE_FOLDER RESULT.png AT RADIUS KEEP [x,y,w,h ...]: compares a refocused picture with what a real lens would have shown.

AT = sharp depth 0..1, RADIUS = blur radius in dots over the full depth, KEEP = depth on each side that stays sharp.
Prints the difference as PSNR (whole picture, and the strip of 40 dots around the depth borders) and writes RESULT_cmp.png with
crops: result on the left, truth on the right."""
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scenes


def main():
    d, res, at, rad, keep = sys.argv[1], sys.argv[2], *[float(v) for v in sys.argv[3:6]]
    z = np.load(os.path.join(d, 'layers.npz'))
    layers = [tuple(z['%s%d' % (k, i)].astype(np.float32) for k in 'paz') for i in range(len(z.files) // 3)]
    name = os.path.join(d, 'truth_%.3f_%.1f.png' % (at, rad))
    if not os.path.exists(name):
        cv2.imwrite(name, np.uint8(np.round(scenes.to_code(scenes.view(layers, at, rad, keep)) * 255))[..., ::-1])
    a, b = cv2.imread(res), cv2.imread(name)
    dep = None
    for _, c, zz in layers:
        dep = zz if dep is None else np.where(c > .5, zz, dep)
    k = np.ones((9, 9), np.uint8)
    rim = cv2.dilate(np.uint8(cv2.dilate(dep, k) - cv2.erode(dep, k) > .12), np.ones((41, 41), np.uint8)) > 0
    e = ((a.astype(np.float32) - b) ** 2).mean(-1)
    psnr = lambda m: 10 * np.log10(255 ** 2 / max(float(e[m].mean()), 1e-9)) if m.any() else 0
    print('%-28s whole %.1f dB, at depth borders %.1f dB' % (os.path.basename(res), psnr(np.ones_like(rim)), psnr(rim)))
    rows = []
    for c in sys.argv[6:]:
        x, y, w, h = [int(v) for v in c.split(',')]
        f = max(1, int(round(1000 / w)))
        rows.append(np.hstack([cv2.resize(v[y:y + h, x:x + w], (1000, int(1000 * h / w)), interpolation=cv2.INTER_NEAREST if f > 2 else cv2.INTER_AREA) for v in (a, b)]))
    if rows:
        cv2.imwrite(res[:-4] + '_cmp.png', np.vstack(rows))


if __name__ == '__main__':
    main()
