"""The command line: what the user types and reads."""
import difflib
import os
import signal
import sys
import tempfile
import traceback
from types import SimpleNamespace

from . import Problem
from .talk import Talk

_home = os.path.expanduser('~') + '/'
CALL = os.environ.get('STACK_CALL', 'stack-photos.sh').replace(_home, '~/')          # as the user typed it

HELP = '''Finishes photo series: brackets, focus series, long exposures, star trails, time-lapses and more.

  stack-photos.sh PHOTOS             looks what the photos are, does what is clear and asks about the rest
  stack-photos.sh MODE PHOTOS        does exactly this:

    hdr       bracket: one picture with detail in the bright and in the dark parts
    focus     focus series: one picture that is sharp from front to back
    hdrstack  several exposures at every focus position: sharp from front to back and detail in bright and dark parts
    nd        long exposure from many photos, like with a grey (ND) filter
    trails    night series: star trails without gaps
    highres   8 or more hand-held photos: a larger picture with finer detail
    clean     several photos: one with much less noise
    vanish    5 or more from a tripod: people and cars passing by disappear
    pano      2 to 12 overlapping photos, left to right or up and down: one panorama
    light     light painting, car lights, fireworks: the lights of all photos in one picture
    gnd       bracket: the sky darker and the land as it is, like with a graduated filter
    double    2 to 9 photos laid over each other
    motion    a burst of something that moves: the skater, bird or child in several places of one picture
    best      a burst or a Pre-Capture series: copies of the sharpest few, from different moments
    timelapse photos taken at intervals: a video without flicker (ProRes, for DaVinci Resolve)

PHOTOS is a folder, or the photos themselves. Easiest: type the first part and a space, then drag the folder or the
photos from the Finder into this window. The first and the last photo are enough, too: DSC00012.ARW..DSC00020
Results go into a new folder "stacked" beside the photos. Your photos are never changed.

Options
  --out FOLDER        put the results there
  --no-align          the camera stood still: do not line the photos up
  --yes               do not ask, take the suggestions          --show    only say what the photos are
  hdr, hdrstack:
            --strength 0.5     how far bright and dark parts are brought together (0 to 1.5, normally 1)
            --keep-moving      do not remove double images of things that moved
            --no-32bit         leave out the large file for your own editing
  gnd:      --stops 2          how much darker, 0.5 to 5 stops (normally chosen from your photos)
            --edge soft        how the change looks: soft, medium (normal) or hard
            --line 40          where it runs: 40 percent from the top (normally found by itself)
            --angle 5          turns the line clockwise, in degrees
            --dark bottom      the side that gets darker: top (normal), bottom, left or right
  nd:       --stops 4          strength of the filter: 4 stops take the first 16 photos (normally: all photos)
  trails:   --comet [20]       trails that fade out, 20 photos long (without a number: over the whole series)
            --no-gaps          do not close the gaps between the photos
            --ground average   keep passing lights off the land; or --ground PHOTO: take the land from that photo
  highres:  --scale 1.5        how much larger each way, 1 to 2 (normally chosen from what your photos hold)
  --app     for a Mac app: never asks, prints only JSON lines (progress, then "done" or "error")
  double:   --blend add        lighten (normal), darken, add, average or screen
  motion:   --count 5          how often it shows (normally: as often as it fits without covering itself)
            --everything       all things that move, not only the main one
  best:     --count 3          how many photos to copy (normally 5; 3 from a series of less than 10)
  timelapse:
            --fps 24           pictures per second (normally 30)
            --size hd          length of the longer side: hd 1920, 4k 3840 (normal), full: as large as the photos
            --wide             cut to 16:9 (normally the whole picture, so you can choose the part in your video editor)
            --no-deflicker     leave the brightness as it was photographed
'''

ONLY = {'strength': ('hdr', 'hdrstack'), 'keep-moving': ('hdr', 'hdrstack', 'gnd'), 'no-32bit': ('hdr', 'hdrstack'),
        'stops': ('nd', 'gnd'), 'comet': ('trails',), 'no-gaps': ('trails',), 'ground': ('trails',), 'scale': ('highres',),
        'edge': ('gnd',), 'line': ('gnd',), 'angle': ('gnd',), 'dark': ('gnd',), 'blend': ('double',), 'count': ('motion', 'best'), 'everything': ('motion',),
        'fps': ('timelapse',), 'size': ('timelapse',), 'wide': ('timelapse',), 'no-deflicker': ('timelapse',)}
CHOICES = {'edge': ('soft', 'medium', 'hard'), 'dark': ('top', 'bottom', 'left', 'right'),
           'blend': ('lighten', 'darken', 'add', 'average', 'screen'), 'size': ('hd', '4k', 'full')}


def _number(name, text, lo, hi):
    try:
        v = float(str(text).replace(',', '.').rstrip('%'))
    except ValueError:
        v = None
    if v is None or not lo <= v <= hi:
        raise Problem('--%s needs a number from %g to %g, not "%s".' % (name, lo, hi, text))
    return v


def parse(argv):
    """Returns mode ('auto' when none was named), options and the photo arguments."""
    from .jobs import MODES
    argv = list(argv)
    mode = 'auto'
    if argv and (argv[0].lower() in MODES or argv[0].lower() == 'auto'):
        mode = argv.pop(0).lower()
    elif len(argv) > 1 and argv[0].replace('-', '').isalpha() and not os.path.exists(argv[0]):
        near = difflib.get_close_matches(argv[0].lower(), list(MODES) + ['auto'], 1)
        if near:
            raise Problem('There is no mode "%s". Do you mean "%s"? All modes: %s --help' % (argv[0], near[0], CALL))
    o = SimpleNamespace(out=None, how='auto', yes=False, show=False, strength=1.0, ghosts=True, deep=True, stops=None,
                        comet=None, fill=True, ground=None, scale=None, edge='medium', line=None, angle=None, dark=None,
                        blend='lighten', app=False, fps=30, size='4k', wide=False, even=True, count=None, everything=False)
    rest, i, plain = [], 0, False
    while i < len(argv):
        a = argv[i]
        i += 1
        if a == '--':
            plain = True
            continue
        if plain or not a.startswith('--'):
            rest.append(a)
            continue
        name, eq, given = a[2:].partition('=')

        def need(what):
            nonlocal i
            if eq:
                return given
            if i >= len(argv):
                raise Problem('--%s needs %s after it.' % (name, what))
            i += 1
            return argv[i - 1]
        if name in ONLY and mode not in ONLY[name]:
            raise Problem('--%s belongs to "%s": %s %s --%s ... PHOTOS'
                          % (name, '" and "'.join(ONLY[name]), CALL, ONLY[name][0], name))
        if name == 'out':
            o.out = os.path.expanduser(need('a folder'))
        elif name == 'no-align':
            o.how = 'off'
        elif name == 'app':
            o.app = o.yes = True
        elif name in ('yes', 'show'):
            setattr(o, name, True)
        elif name == 'strength':
            o.strength = max(_number(name, need('a number'), 0, 1.5), 0.05)
        elif name == 'keep-moving':
            o.ghosts = False
        elif name == 'no-32bit':
            o.deep = False
        elif name == 'stops':
            o.stops = _number(name, need('a number'), *((0.5, 5) if mode == 'gnd' else (1, 12)))
        elif name == 'line':
            o.line = _number(name, need('a number'), 0, 100) / 100
        elif name == 'angle':
            o.angle = _number(name, need('a number'), -45, 45)
        elif name in CHOICES:
            v = need('one of ' + ', '.join(CHOICES[name])).lower()
            if v not in CHOICES[name]:
                raise Problem('--%s can be %s or %s, not "%s".' % (name, ', '.join(CHOICES[name][:-1]), CHOICES[name][-1], v))
            setattr(o, name, v)
        elif name == 'scale':
            o.scale = _number(name, need('a number'), 1, 2)
        elif name == 'no-gaps':
            o.fill = False
        elif name == 'fps':
            o.fps = _number(name, need('a number'), 1, 120)
        elif name in ('wide', 'everything'):
            setattr(o, name, True)
        elif name == 'count':
            o.count = int(_number(name, need('a number'), *((2, 24) if mode == 'motion' else (1, 100))))
        elif name == 'no-deflicker':
            o.even = False
        elif name == 'comet':
            o.comet = 0
            if eq or (i < len(argv) and argv[i].isdigit()):
                o.comet = int(_number(name, need('a number'), 2, 10000))
        elif name == 'ground':
            o.ground = need('"average" or a photo')
        else:
            raise Problem('I do not know --%s. All options: %s --help' % (name, CALL))
    if o.ground and o.ground != 'average':
        o.ground = os.path.expanduser(o.ground)
        if not os.path.isfile(o.ground):
            raise Problem('--ground needs "average" or a photo; I cannot find "%s".' % o.ground)
    if o.out and os.path.exists(o.out) and not os.path.isdir(o.out):
        raise Problem('--out needs a folder; "%s" is a file.' % o.out)
    return mode, o, rest


def ask(text):
    """The user's answer, or None when nobody is there to answer."""
    if not sys.stdin.isatty():
        return None
    try:
        return input(text).strip().lower()
    except EOFError:
        return None


def command(mode, shots):
    """What to type to run `mode` on these photos."""
    home = os.path.expanduser('~')
    p = os.path.abspath(shots[0].path)
    p = '~' + p[len(home):] if p.startswith(home + '/') else p
    if ' ' in p or "'" in p:
        p = '"%s"' % os.path.abspath(shots[0].path)
        return '%s %s %s..%s"' % (CALL, mode, p[:-1], shots[-1].stem)
    return '%s %s %s..%s' % (CALL, mode, p, shots[-1].stem)


SHORT = {'hdr': 'one picture with detail in the bright and dark parts', 'focus': 'sharp from front to back (if you moved the focus)',
         'hdrstack': 'sharp from front to back and with detail in the bright and dark parts',
         'nd': 'long exposure: everything that moves becomes smooth', 'trails': 'the brightest of every place: star trails, light trails',
         'highres': 'a larger picture with finer detail', 'clean': 'one picture with much less noise',
         'light': 'light painting, car lights, fireworks: all lights in one picture',
         'vanish': 'people and cars passing by disappear', 'pano': 'overlapping photos joined into one panorama',
         'best': 'copies of the sharpest few photos', 'motion': 'what moves shows in several places (a burst of a skater, a bird ...)', 'timelapse': 'a video without flicker'}


def _question(s, talk):
    from . import sets
    talk.say()
    talk.say(sets.title(s) + '.')
    talk.say('What do you want to make of them?')
    for i, m in enumerate(s.ask):
        talk.say('  %d  %-8s %s' % (i + 1, m, SHORT[m]))
    talk.say('  Enter: nothing')
    while True:
        a = ask('Number: ')
        if not a:
            return None
        if a.isdigit() and 1 <= int(a) <= len(s.ask):
            return s.ask[int(a) - 1]
        if a in s.ask:
            return a
        talk.say('Please type a number from 1 to %d, or just Enter.' % len(s.ask))


def _several(n, word):
    return '%d %s%s' % (n, word, '' if n == 1 else 's')


def auto(shots, o, talk):
    """Finds the sets, says what they are, and settles what is made of each. Returns [(mode, shots)]."""
    from . import sets
    found = sets.sort_out(shots, talk)
    real = [s for s in found if s.kind != 'few']
    few = [s for s in found if s.kind == 'few']
    talk.say('%s.' % (_several(len(shots), 'photo') + ', ' + (_several(len(real), 'series').replace('seriess', 'series')
                                                               if real else 'no series')))
    clear = [s for s in real if s.sure and s.mode]
    for s in real:
        talk.say('  %s' % sets.title(s))
        also = [m for m in s.ask if m != s.mode] if s.sure else []
        talk.say('      -> %s' % (s.mode + (' (also possible: %s)' % ', '.join(also) if also else '') if s in clear else
                                 'not sure what you want'))
    single = sum(len(s.shots) == 1 for s in few)
    groups = [s for s in few if len(s.shots) > 1]
    if single or groups:
        talk.say('  Left alone: ' + ' and '.join(([_several(single, 'single photo')] if single else [])
                                                + ([_several(len(groups), 'small group') + ' of similar photos'] if groups else [])))
    if groups and not real:
        talk.say('  To merge a small group into one picture with less noise, for example:')
        talk.say('      ' + command('clean', groups[0].shots))
    if o.show:
        return []
    todo = []
    if len(clear) > 1 and not o.yes and sys.stdin.isatty():
        a = ask('Make these %d pictures now? (Enter = yes, n = no) ' % len(clear))
        clear = [] if a and a.startswith('n') else clear
    todo += [(s.mode, s.shots) for s in clear]
    open_ = [s for s in real if not s.sure and s.ask]
    for s in open_:
        if o.yes:
            todo.append((s.mode, s.shots))
        elif sys.stdin.isatty():
            m = _question(s, talk)
            if m:
                todo.append((m, s.shots))
        else:
            talk.say('For %s type one of these:' % sets.span(s.shots))
            for m in s.ask:
                talk.say('      %-90s (%s)' % (command(m, s.shots), SHORT[m]))
    return todo


def _fits(mode, found, least):
    """The sets of a folder that a named mode is meant for."""
    if mode in ('hdr', 'gnd'):
        return [s.shots for s in found if s.kind == 'bracket']
    if mode == 'hdrstack':
        return [s.shots for s in found if s.kind == 'both']
    if mode in ('best', 'motion'):
        return ([s.shots for s in found if s.kind == 'same' and len(s.shots) >= least]
                or [s.shots for s in found if s.kind == 'few' and len(s.shots) >= least])
    best = {'focus': 'focus', 'trails': 'night', 'light': 'night', 'timelapse': 'lapse'}.get(mode)
    exact = [s.shots for s in found if s.kind == best]
    return exact or [s.shots for s in found if s.kind in ('same', 'focus', 'night', 'lapse', 'few') and len(s.shots) >= max(least, 3)]


def named(mode, shots, picked, o, talk):
    """The sets for a mode the user named."""
    from . import jobs, sets
    if picked:
        got = sets.patterns(shots) if mode in ('hdr', 'gnd') else None
        if got and len(got[0]) > 1 and not got[1] and not got[2]:
            talk.say('These are %d brackets of %d photos each.' % (len(got[0]), len(got[0][0])))
            return [(mode, s) for s in got[0]]
        return [(mode, shots)]
    if mode in ('vanish', 'pano'):
        return [(mode, shots)]
    if mode == 'double':
        if len(shots) > 9:
            raise Problem('A multiple exposure takes 2 to 9 photos and this folder has %d. Drag just the ones you want into the '
                          'window.' % len(shots))
        return [(mode, shots)]
    fit = _fits(mode, sets.sort_out(shots, talk), jobs.MODES[mode][0])
    if not fit:
        raise Problem('I find no series for "%s" in this folder. If there is one, give me the photos themselves, for example '
                      'the first and the last: DSC00012.ARW..DSC00020' % mode)
    if len(fit) > 1:
        talk.say('%d series for "%s": %s' % (len(fit), mode, jobs.names([sets.span(s) for s in fit])))
        a = None if o.yes else ask('Make all %d pictures? (Enter = yes, n = no) ' % len(fit))
        if a and a.startswith('n'):
            return []
    return [(mode, s) for s in fit]


def work(argv, talk):
    mode, o, rest = parse(argv)
    if not rest:
        raise Problem('Which photos? %s %sFOLDER, or drag the photos into this window. More: %s --help'
                      % (CALL, '' if mode == 'auto' else mode + ' ', CALL))
    from . import exif, jobs, sets
    if o.ground and o.ground != 'average':
        o.ground = exif.read(o.ground)
    paths, picked = sets.gather(rest)
    shots = sets.read_all(paths, talk)
    if mode == 'auto':
        todo = auto(shots, o, talk)
    else:
        todo = named(mode, shots, picked, o, talk)
    if o.show and mode != 'auto':
        for m, s in todo:
            talk.say('%s from %d photos, %s' % (jobs.MODES[m][1], len(s), sets.span(s)))
        return 0
    failed = 0
    for i, (m, s) in enumerate(todo):
        if o.app:
            talk.job(m, i, len(todo))
        talk.say()
        if len(todo) > 1:
            talk.say('Picture %d of %d' % (i + 1, len(todo)))
        try:
            jobs.run(m, s, talk, o)
        except Problem as e:
            if len(todo) == 1:
                raise
            talk.note('Not made: %s' % e)
            failed += 1
    if len(todo) > 1:
        talk.say()
        talk.say('%d of %d pictures made.' % (len(todo) - failed, len(todo)))
    return 1 if failed else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or any(a in ('-h', '--help', 'help') for a in argv[:2]):
        print(HELP.replace('stack-photos.sh', CALL) if len(CALL) < 30 else HELP, end='')
        return 0 if argv else 1
    if '--app' in argv:
        from . import app
        return app.child(argv) if os.environ.get(app.CHILD) else app.supervise(argv)
    talk = Talk()
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        _threads()
        return work(argv, talk)
    except Problem as e:
        talk.done()
        print(e, file=sys.stderr)
    except KeyboardInterrupt:
        talk.done()
        print('Stopped. Nothing half-finished was left behind.', file=sys.stderr)
        return 130
    except MemoryError:
        talk.done()
        print('The memory did not suffice. Close other programs or use fewer photos.', file=sys.stderr)
    except OSError as e:
        talk.done()
        if e.errno == 28:
            print('The disk is full. Make room and start again.', file=sys.stderr)
        else:
            _surprise(e)
    except Exception as e:
        talk.done()
        _surprise(e)
    return 1


def _surprise(e):
    """A fault of the program itself: one sentence for the user, the details in a file."""
    with tempfile.NamedTemporaryFile('w', prefix='stack-photos-', suffix='.txt', delete=False) as f:
        traceback.print_exc(file=f)
    print('Sorry, something went wrong inside the program (%s). Your photos are untouched. Details: %s'
          % (type(e).__name__, f.name), file=sys.stderr)


def _threads():
    """Leaves some of the Mac's cores to the user."""
    import cv2
    import numba
    import numpy
    numpy.seterr(all='ignore')
    n = max(1, min(int(os.environ.get('STACK_THREADS', 0)) or 6, numba.get_num_threads()))
    numba.set_num_threads(n)
    cv2.setNumThreads(n)
