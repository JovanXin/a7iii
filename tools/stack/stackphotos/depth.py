"""For the app: which photo of a focus series is sharpest where, as a small grey picture; and "refocus": the finished
picture, a depth map and a key, from which a web page can show any chosen depth sharp and the rest softly blurred."""
import json
import os

import cv2
import numpy as np
from PIL import Image

from . import output

SIDE, UNSURE = 480, 255
WIDE, FINE = 1600, 800                                       # refocus: width of the picture; size the depth is judged at


def _places(index, sure, n, side):
    """For every place of a picture with the longer side at most `side`: the position (0..n-1) along the focus that is
    sharpest there, and where this is unsure."""
    h, w = index[0].shape
    s = min(1.0, side / max(h, w))
    size = (max(1, int(round(w * s))), max(1, int(round(h * s))))
    use = [k for k in (1, 2, 3) if k < len(index)] or [0]
    votes = np.zeros((n, size[1], size[0]), np.float32)
    for k in use:
        clear = np.minimum(sure[k], 1).astype(np.float32)
        for i in np.unique(index[k]):
            votes[i] += cv2.resize(np.where(index[k] == i, clear, 0).astype(np.float32), size, interpolation=cv2.INTER_AREA)
    for i in range(n):
        votes[i] = cv2.GaussianBlur(votes[i], (0, 0), 3.0 * max(side / SIDE, 1))
    total = votes.sum(0)
    # the middle of the votes along the focus: neighbours share them, stray votes far away do not pull
    mid = np.minimum((np.cumsum(votes, 0) < 0.5 * total).sum(0), n - 1)
    return mid, total < 0.12 * len(use)


def depth_map(index, sure, numbers, orientation):
    """index, sure: per size of detail, from focus.choose (numbers along the focus). numbers[k]: the number that photo k
    of the focus order gets. Returns uint8, longer side at most SIDE, turned like the finished picture."""
    mid, unsure = _places(index, sure, len(numbers), SIDE)
    out = np.asarray(numbers, np.uint8)[mid]
    out = cv2.medianBlur(out, 5)
    out[unsure] = UNSURE
    return np.ascontiguousarray(output.upright(out, orientation))


def refocus_map(index, sure, numbers, orientation):
    """The depth for refocusing: 0 = where the first position of the focus order is sharp, 255 = the last. A place without
    detail takes the depth of the nearest place with some. Returns (uint8 turned like the picture, 256 photo numbers, one
    for each depth value), or None when no place is sure."""
    n = len(numbers)
    mid, unsure = _places(index, sure, n, FINE)
    if unsure.all():
        return None
    level = np.round(mid * (255.0 / max(n - 1, 1))).astype(np.uint8)
    if unsure.any():
        _, near = cv2.distanceTransformWithLabels(unsure.astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        known = np.zeros(near.max() + 1, np.uint8)
        known[near[~unsure]] = level[~unsure]
        level = known[near]
    level = cv2.medianBlur(level, 5)
    key = [int(numbers[int(round(v * (n - 1) / 255.0))]) for v in range(256)]
    return np.ascontiguousarray(output.upright(level, orientation)), key


def save(folder, a, again=None, picture=None, icc=None):
    """Writes depth.png and, when given, the refocus files beside it: again from refocus_map, picture the finished 8-bit
    picture turned as it is saved. Returns the path of depth.png."""
    base = output.free_name(folder, 'depth', ['.png', '_refocus.jpg', '_refocus.png', '_refocus.json'])
    output.write_png(base + '.png', a)
    if again is not None:
        level, key = again
        h, w = picture.shape[:2]
        s = min(1.0, WIDE / w)
        size = (int(round(w * s)), int(round(h * s)))
        small = cv2.resize(np.ascontiguousarray(picture), size, interpolation=cv2.INTER_AREA)
        output.write_new(base + '_refocus.jpg', lambda f: Image.fromarray(small).save(f, 'JPEG', quality=85, icc_profile=icc))
        output.write_png(base + '_refocus.png', cv2.resize(level, size, interpolation=cv2.INTER_LINEAR))
        name = os.path.basename(base)
        about = dict(version=1, picture=name + '_refocus.jpg', depth=name + '_refocus.png', width=size[0], height=size[1],
                     photo=key)
        output.write_new(base + '_refocus.json', lambda f: f.write(json.dumps(about, separators=(',', ':')).encode()))
    return base + '.png'
