"""Multiple exposure: 2 to 9 photos laid over each other, worked out on plain light as in the camera, not on finished
pictures."""
import numba as nb
import numpy as np

from . import Problem
from .frames import Series
from .output import TURN

BLENDS = {
    'lighten': 'every place shows the brightest of the photos',
    'darken': 'every place shows the darkest of the photos',
    'add': 'the light adds up, as on film',
    'average': 'the light adds up, each photo exposed less so that the brightness stays the same',
    'screen': 'the light adds up, but bright parts do not burn out',
}


@nb.njit(cache=True, parallel=True, fastmath=True)
def _sum(a, b, k):
    for y in nb.prange(a.shape[0]):
        p, q = a[y].reshape(-1), b[y].reshape(-1)
        for x in range(p.size):
            p[x] += k * q[x]


@nb.njit(cache=True, parallel=True, fastmath=True)
def _screen(a, b):
    """a: what is still missing to white."""
    for y in nb.prange(a.shape[0]):
        p, q = a[y].reshape(-1), b[y].reshape(-1)
        for x in range(p.size):
            p[x] *= np.float32(1) - min(q[x], np.float32(1))


@nb.njit(cache=True, parallel=True, fastmath=True)
def _choose(a, b, brightest):
    for y in nb.prange(a.shape[0]):
        p, q = a[y].reshape(-1), b[y].reshape(-1)
        for x in range(p.size):
            p[x] = max(p[x], q[x]) if brightest else min(p[x], q[x])


def double(shots, talk, blend='lighten'):
    """Returns a dict: image (linear), series, burnt (share of the picture that became white by adding)."""
    n = len(shots)
    if not 2 <= n <= 9:
        raise Problem('A multiple exposure takes 2 to 9 photos. You gave %d.' % n)
    turns = [TURN.get(s.orientation, (0, False)) for s in shots]
    if any((k - turns[0][0]) % 2 for k, _ in turns):
        raise Problem('Some photos are upright and some are not. Choose photos of one direction.')
    half = [(k - turns[0][0]) % 4 == 2 for k, _ in turns]                      # held the other way up: turned by 180 degrees
    s = Series(shots)
    s.set_reference(0)
    s.wb = None                                                               # each photo keeps its own white balance
    total, over = None, 0.0
    for i, p in s.each(range(n)):
        talk.step('Laying over each other', i + 1, n)
        v = p.rgb()
        v = np.ascontiguousarray(v[::-1, ::-1]) if half[i] else v
        over = max(over, float((v[::4, ::4].max(2) >= 0.98).mean()))
        if total is None:
            total = 1 - np.minimum(v, 1) if blend == 'screen' else v / np.float32(n) if blend == 'average' else v.copy()
        elif blend == 'screen':
            _screen(total, v)
        elif blend in ('add', 'average'):
            _sum(total, v, np.float32(1 / n if blend == 'average' else 1))
        else:
            _choose(total, v, blend == 'lighten')
        del p, v
    talk.done()
    if blend == 'screen':
        total = np.subtract(1, total, out=total)
    burnt = max(0.0, float((total[::4, ::4].max(2) >= 0.98).mean()) - over)
    return dict(image=total, series=s, burnt=burnt)
