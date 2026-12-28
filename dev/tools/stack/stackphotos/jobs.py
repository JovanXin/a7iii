"""One job per kind of picture: runs the work, writes the files and says in plain words what came out."""
import os
import shutil
import tempfile
import time

import numpy as np

from . import Problem, __version__
from . import color
from .finish import Finish
from .output import upright

MODES = {                                                    # name: (fewest photos, what the user reads)
    'hdr': (2, 'HDR'),
    'focus': (2, 'Focus stack'),
    'hdrstack': (4, 'HDR focus stack'),
    'nd': (2, 'Long exposure'),
    'trails': (2, 'Star trails'),
    'light': (2, 'Light painting'),
    'gnd': (2, 'Graduated filter'),
    'double': (2, 'Multiple exposure'),
    'motion': (3, 'Motion picture'),
    'best': (3, 'The sharpest'),
    'timelapse': (10, 'Time-lapse'),
    'highres': (4, 'High resolution'),
    'clean': (2, 'Less noise'),
    'vanish': (5, 'Cleared scene'),
    'pano': (2, 'Panorama'),
}
OURS = tuple('_' + m for m in MODES)                         # endings of our own results


def seconds(t, shutter=False):
    """A time as people write it: 2.5 s, 3 min 20 s, and 1/60 s for a shutter."""
    if shutter and 0 < t < 0.3:
        return '1/%d s' % round(1 / t)
    if t < 90:
        return '%g s' % (round(t, 1 if t >= 0.95 else 2) if t < 10 else round(t))
    if t < 5400:
        return '%d min' % round(t / 60) if t > 600 else '%d min %d s' % divmod(round(t), 60)
    return '%.1f h' % (t / 3600)


def span(shots):
    """DSC00012 to DSC00016"""
    return shots[0].stem if len(shots) == 1 else '%s to %s' % (shots[0].stem, shots[-1].stem)


def names(files, most=4):
    return ', '.join(files[:most]) + (' and %d more' % (len(files) - most) if len(files) > most else '')


def _writable(folder):
    try:
        os.makedirs(folder, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def folder_for(shot, out, talk):
    """Where the results go: where the user wants them, else beside the photos, but never onto a memory card."""
    if out:
        folder = os.path.abspath(out)
        if not _writable(folder):
            raise Problem('I cannot write into %s. Choose another folder with --out FOLDER.' % folder)
        return folder
    here = os.path.dirname(os.path.abspath(shot.path))
    card = here.startswith('/Volumes/') and '/DCIM' in here.upper()
    folder = os.path.join(here, 'stacked')
    if not card and _writable(folder):
        return folder
    folder = os.path.join(os.path.expanduser('~'), 'Pictures', 'stacked')
    if not _writable(folder):
        raise Problem('I cannot write beside your photos, nor into %s. Choose a folder with --out FOLDER.' % folder)
    talk.note('%s, so the results go into %s' % ('These photos are on a memory card' if card else 'I cannot write beside your photos', folder))
    return folder


def _room(folder, shots, mode, o):
    """Stops early when the disk is too full, rather than after ten minutes of work."""
    mp = shots[0].width * shots[0].height / 1e6 or 24.0
    scale = (o.scale or 2.0) ** 2 if mode == 'highres' else 1.0
    out = mp * scale * (6 + 1) + (mp * 12 if mode in ('hdr', 'hdrstack') and o.deep else 0)           # megabytes
    temp = mp * scale * (9 if scale > 1 else 0) + (mp * 2.2 * len(shots) if mode in ('highres', 'clean', 'hdrstack') else 0)
    if mode == 'timelapse':
        from .timelapse import film_size
        w, h = film_size((shots[0].width or 6000, shots[0].height or 4000), shots[0].orientation, o.size, o.wide)[1]
        out, temp = w * h / 1e6 * 0.55 * len(shots), 0
    if mode == 'vanish':
        temp = min(mp * 6 * len(shots), 1500) + mp * 9
    if mode == 'pano':
        out, temp = mp * 6 * len(shots), mp * 9 * len(shots)
    if mode == 'best':
        out, temp = (o.count or 5) * 1.5 * max(os.path.getsize(s.path) for s in shots) / 1e6, 0
    a, b = shutil.disk_usage(folder), shutil.disk_usage(tempfile.gettempdir())
    need = (out + temp if a.total == b.total else out) + 500
    if a.free / 1e6 < need or b.free / 1e6 < temp + 500:
        raise Problem('The disk is too full: this needs about %.1f GB and only %.1f GB are free.'
                      % ((out + temp + 500) / 1000, min(a.free, b.free) / 1e9))


def _left_out(r):
    if not r.get('lost'):
        return []
    n = len(r['lost'])
    return ['%d photo%s could not be lined up and %s left out: %s' % (n, 's' if n > 1 else '', 'were' if n > 1 else 'was',
                                                                    names(r['lost']))]


def hdr(shots, talk, o):
    from . import hdr as work
    r = work.merge(shots, talk, o.how, o.ghosts)
    s = r['series']
    out = Finish(s.size, s, o.deep)
    talk.say('   Making the finished picture ...')
    work.finish(r, out, o.strength)
    ev = np.sort(r['ev'])
    said = ['The photos span %.1f stops of exposure; what moves was taken from %s.' % (ev[-1] - ev[0], shots[r['ref']].name)
            if o.ghosts else 'The photos span %.1f stops of exposure.' % (ev[-1] - ev[0])]
    if o.deep:
        said.append('The _32bit file holds all the light for your own editing (Lightroom, Photoshop); it looks dark or pale '
                    'until you edit it.')
    return out, said


def focus(shots, talk, o):
    from . import focus as work
    r = work.focus(shots, talk, o.how)
    s = r['series']
    said = []
    used = np.unique(np.concatenate([np.unique(m[::2, ::2]) for m in r['index'][:3]]))
    said.append('Sharp parts came from %d of the %d photos.' % (len(used), len(shots)))
    if r['order'][0] != 0:
        said.append('The first photo has its place in the middle (a series that started in the middle and went both ways).')
    if len(r['bad']):
        bad = [s.shots[i].name for i in r['bad']]
        said.append('Not lined up well, please check the edges: %s' % names(bad))
    if o.app:
        _depth(r, shots, r['order'], o)
    return Finish(s.size, s).whole(r['image']), said


def _depth(r, shots, numbers, o):
    from . import depth
    o.depth = depth.depth_map(r['index'], r['sure'], numbers, shots[0].orientation)
    o.again = depth.refocus_map(r['index'], r['sure'], numbers, shots[0].orientation)


def hdrstack(shots, talk, o):
    from . import hdr as finishing, hdrstack as work
    r = work.merge(shots, talk, o.how, o.ghosts)
    s = r['series']
    out = Finish(s.size, s, o.deep)
    talk.say('   Making the finished picture ...')
    finishing.finish(r, out, o.strength)
    if o.app:
        _depth(r, shots, r['photos'], o)
    used = np.unique(np.concatenate([np.unique(m[::2, ::2]) for m in r['index'][:3]]))
    said = ['%d focus positions with %d exposures each, %.1f stops of range; sharp parts came from %d positions.'
            % (r['positions'], len(r['plan']), np.ptp(r['plan']), len(used))]
    if r['short']:
        said.append('%d position%s a photo; what the others hold was used.' % (r['short'], ' lacks' if r['short'] == 1 else 's lack'))
    if r['order'][0] != 0:
        said.append('The first position has its place in the middle (a series that started in the middle and went both ways).')
    if len(r['bad']):
        said.append('Not lined up well, please check the edges: %s' % names([s.shots[i].name for i in r['bad']]))
    if o.deep:
        said.append('The _32bit file holds all the light for your own editing (Lightroom, Photoshop).')
    return out, said


def nd(shots, talk, o):
    from .merge import average
    said = []
    if o.stops:
        want = int(round(2 ** o.stops))
        if want > len(shots):
            said.append('%g stops need %d photos; with your %d it is %.1f stops.' % (o.stops, want, len(shots), np.log2(len(shots))))
        shots = shots[:max(want, 2)]
    r = average(shots, talk, o.how)
    s = r['series']
    n = r['used']
    light = sum(v.shutter for v in shots) * n / len(shots)
    text = 'like an ND filter of %.1f stops (ND%d)' % (np.log2(n), n)
    said.insert(0, '%d photos of %s together: %s of light, %s.' % (n, seconds(shots[0].shutter, True), seconds(light), text) if light
                else '%d photos together, %s.' % (n, text))
    if r['loose']:
        said.append('Too much moves to check the camera position, so the photos were laid on top of each other as they are. '
                    'That is right for a tripod.')
    return Finish(s.size, s).whole(r['image']), said + _left_out(r)


def clean(shots, talk, o):
    from . import refine
    from .merge import average
    store = refine.Store() if shots[0].kind == 'raw' and o.how != 'off' else None
    try:
        r = average(shots, talk, o.how, ghosts=o.ghosts, store=store)
        s = r['series']
        out = Finish(s.size, s)
        if store and not r['still']:
            refine.refine(r['image'], store, 1, 2, talk, out.put, band=512)
        else:
            out.whole(r['image'])
    finally:
        if store:
            store.close()
    said = []
    if r['kept'] is not None:
        many = float(np.median(r['kept']))
        said.append('Noise is about %.1f times lower than in one photo; what moves was taken from %s.'
                    % (np.sqrt(max(many, 1)), shots[r['ref']].name))
        if many < 0.6 * r['used']:
            said.append('Large parts differ between the photos, so they gained little.')
    return out, said + _left_out(r)


def highres(shots, talk, o):
    from . import highres as work
    r = work.highres(shots, talk, o.scale, Finish)
    said = []
    if r['still']:
        said.append('The camera did not move, so there is nothing to gain in size: this is the normal size with less noise. '
                    'Hold the camera in your hands for this kind of picture.')
    else:
        if r['gain'] >= 1.1:
            said.append('Real detail is at least %.1f times finer than in one photo (measured on your photos, a careful estimate).'
                        % (np.floor(r['gain'] * 10) / 10))
        elif len(shots) >= 8:
            said.append('I could not measure finer detail than in one photo: too few photos, movement or a soft lens. The noise is lower.')
        else:
            said.append('With fewer than 8 photos the gain in detail cannot be measured; 16 to 20 work best.')
        said.append('The picture is %g times larger each way.' % r['scale'])
    return r['out'], said + _left_out(r)


def trails(shots, talk, o):
    from . import trails as work
    r = work.trails(shots, talk, o.fill, o.comet, o.ground)
    s = r['series']
    said = []
    if r['drift']:
        said.append('%d stars followed; they move %.1f pixels from photo to photo.' % (r['drift']['stars'], r['drift']['speed']))
    if r['filled']:
        said.append('Gaps of about %s between the photos were closed along the path of the stars.' % seconds(r['gap']))
    elif o.fill:
        said.append('Gaps were not closed: ' + ('the stars hardly move.' if r['drift'] else 'no moving stars were recognised.'))
    if o.ground is not None:
        said.append('Sky and land were told apart by themselves; check the edge between them.' if r['sky'] is not None else
                    'Sky and land could not be told apart, so the land was treated like the sky.')
    if r['hot']:
        said.append('%d hot pixel%s removed.' % (r['hot'], '' if r['hot'] == 1 else 's'))
    return Finish(s.size, s).whole(r['image']), said


def light(shots, talk, o):
    from . import light as work
    r = work.light(shots, talk)
    s = r['series']
    said = ['About %d percent of the picture was lit in some photos only and comes from those; the rest is the average of all, '
            'with less noise.' % round(100 * r['lit']) if r['lit'] > 0.01 else
            'The lights of all photos are in; everything else is the average of all, with less noise.']
    if r['moved'] > 1.5:
        said.append('The camera moved by about %d pixels between the first and the last photo. A tripod gives a sharper picture.'
                    % round(r['moved']))
    return Finish(s.size, s).whole(r['image']), said


def gnd(shots, talk, o):
    from . import gnd as work
    r = work.merge(shots, talk, o.how, o.ghosts)
    side, line, angle, stops, found = work.settle(r, o.stops, o.dark, o.line, o.angle)
    s = r['series']
    out = Finish(s.size, s)
    talk.say('   Making the finished picture ...')
    work.finish(r, out, side, line, angle, stops, o.edge)
    where = {'top': 'above it', 'bottom': 'below it', 'left': 'to the left of it', 'right': 'to the right of it'}[side]
    said = ['The line runs %s; %s the picture is %g stop%s darker, with a %s edge.'
            % (work.words(side, line, angle), where, stops, '' if stops == 1 else 's', o.edge)]
    if found:
        said.append('I found this line by the brightness. To set it yourself: --dark %s --line %d --angle %d'
                    % (side, round(100 * line), round(angle)))
    if float((r['image'][::8, ::8].max(2) > 0.9 * r['clip']).mean()) > 0.01:
        said.append('Some parts stay white because even the darkest photo lost them. Next time take one that is darker still.')
    return out, said


def double(shots, talk, o):
    from . import double as work
    r = work.double(shots, talk, o.blend)
    s = r['series']
    said = ['Blend "%s": %s.' % (o.blend, work.BLENDS[o.blend])]
    if r['burnt'] > 0.02:
        said.append('Adding up made %d percent of the picture white. Try --blend screen or --blend average.' % round(100 * r['burnt']))
    return Finish(s.size, s).whole(r['image']), said


def motion(shots, talk, o):
    from . import motion as work
    r = work.motion(shots, talk, o.how, o.count, o.everything)
    s = r['series']
    said = ['%s in %d places, from %s. The rest of the picture is %s.' % (
        'Everything that moves is shown' if o.everything else 'The main moving thing is shown', r['places'],
        names([v.stem for v in r['shown']], 12), r['base'].stem)]
    if r['looked'] < len(shots):
        said.append('I looked at %d of the %d photos, evenly spread. For closer steps give me fewer photos.' % (r['looked'], len(shots)))
    if r['overlap']:
        said.append('It covers itself in places; the later photo is on top.%s' % (
            '' if o.count and o.count < 4 else ' With --count %d it shows less often.' % max(2, r['places'] // 2)))
    return Finish(s.size, s).whole(r['image']), said + _left_out(r)


def best(shots, talk, o):
    from . import best as work
    blur, moving = work.rank(shots, talk, o.how)
    got = work.choose(blur, o.count or (3 if len(shots) < 10 else 5))
    px = lambda v: 'sharpest' if v < 0.05 else '+%.1f px' % v if v < 3 else '+%d px' % round(v)
    name = lambda i: '%s (%s)' % (shots[i].stem, px(blur[i]))
    said = ['Copied: %s.' % ', '.join(name(i) for i in got), 'px: how many pixels of blur more than the sharpest photo.']
    rest = [int(i) for i in np.argsort(blur, kind='stable') if i not in got]
    if rest:
        said.append('Next: %s.' % names([name(i) for i in rest], 6))
    said.append('They come from different moments of the series.%s Your photos stay where they are.'
                % (' Something moves in them; its own blur counts, too.' if moving else ''))
    return work.Copies([f for i in got for f in work.family(shots[i].path)]), said


def timelapse(shots, talk, o):
    from . import timelapse as work
    r = work.timelapse(shots, talk, o.folder, o.fps, o.size, o.wide, o.even)
    said = ['%d photos at %g pictures per second: %s of video, %d x %d.' % ((len(shots), o.fps, seconds(len(shots) / o.fps)) + r['size'])]
    if o.even:
        said.append('Flicker: %.3f stops before, %.3f after.' % (r['before'], r['after']))
    said.append('ProRes 422 HQ: drag it into DaVinci Resolve or Final Cut.' if r['tool'] else
                'H.264. For the better ProRes format install ffmpeg (brew install ffmpeg) and run this again.')
    return r['film'], said


def vanish(shots, talk, o):
    from . import vanish as work
    r = work.vanish(shots, talk, o.how, Finish)
    said = ['Taken from %d photos: everywhere what they show most of the time. Something passed over about %d percent of the '
            'picture.' % (r['used'], round(100 * r['changed'])),
            'What stood still in more than half of the photos stays. For that, take the photos further apart in time.']
    return r['out'], said + _left_out(r)


def pano(shots, talk, o):
    from . import pano as work
    r = work.pano(shots, talk, Finish)
    return r['out'], r['said']


JOBS = dict(vanish=vanish, pano=pano, hdr=hdr, focus=focus, hdrstack=hdrstack, nd=nd, clean=clean, highres=highres, trails=trails, light=light, gnd=gnd,
            double=double, motion=motion, best=best, timelapse=timelapse)


def run(mode, shots, talk, o):
    """Makes one picture from one set. Returns the paths of the files written."""
    least, title = MODES[mode]
    raw = [s for s in shots if s.kind == 'raw']
    if raw and len(raw) < len(shots):
        if len(raw) < max(least, len(shots) / 2):
            raise Problem('Please use either only RAW photos or only JPEG photos, not both together.')
        talk.note('Left out, because the others are RAW: %s' % names([s.name for s in shots if s.kind != 'raw']))
        shots = raw
    if len(shots) < least:
        raise Problem('"%s" needs at least %d photos. You gave %d.' % (mode, least, len(shots)))
    for s in shots:
        if s.width and shots[0].width and (s.width, s.height) != (shots[0].width, shots[0].height):
            raise Problem('%s has another size (%d x %d) than %s (%d x %d). Use photos of one size, for example not a mix of '
                          'full frame and APS-C crop.' % (s.name, s.width, s.height, shots[0].name, shots[0].width, shots[0].height))
    folder = folder_for(shots[0], o.out, talk)
    _room(folder, shots, mode, o)
    talk.say('%s from %d photos, %s' % (title, len(shots), span(shots)))
    t = time.time()
    o.folder = folder
    o.depth = o.again = None
    out, said = JOBS[mode](shots, talk, o)
    note = '%s from %d photos (%s), stack-photos %s' % (title, len(shots), span(shots), __version__)
    talk.say('   Saving ...')
    paths = out.save(folder, '%s_%s' % (shots[0].stem, mode), shots[0], note)
    if o.app:
        if o.depth is not None:
            from . import depth
            picture = None
            if o.again is not None:
                picture = upright(out.p8, out.turn or shots[0].orientation)
            icc = color.profile('srgb') if out.raw else out.icc
            path = depth.save(folder, o.depth, o.again, picture, icc)
            talk.depth = talk.depth or path
            o.depth = None
        talk.made(mode, paths)
    for line in said:
        talk.note('   ' + line)
    talk.say('   Done in %s: %s' % (seconds(max(time.time() - t, 1)), paths[0]))
    if paths[1:]:
        talk.say('   ' + ' ' * 8 + 'and %s in the same folder.' % ', '.join(os.path.basename(p) for p in paths[1:]))
    return paths
