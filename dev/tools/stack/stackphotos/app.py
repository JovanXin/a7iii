"""--app: the tool as the engine of a Mac app. Nothing is asked; only JSON lines are printed, one object each, sent at once.

    {"text": "...", "part": 0.33}                      progress (part -1 = not known yet), at most about 10 a second
    {"done": [...], "show": ..., "depth": ..., "notes": [...]}    or    {"error": "..."} and exit code 1

The work runs in a second process, so that every way out, even a crash of one of the libraries, still ends in exactly one
"done" or "error" line, and that a run that did not finish leaves no files behind. This first process only passes the lines on
and cleans up; it uses nothing but Python itself."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback

from . import Problem
from .talk import Talk

CHILD = 'STACK_APP_CHILD'
STOPPED = 'Stopped. Nothing half-finished was left behind.'
# about how many counted steps each mode goes through, for `part`
PHASES = {'hdr': 3, 'focus': 3, 'hdrstack': 4, 'nd': 2, 'clean': 3, 'trails': 3, 'light': 3, 'gnd': 3, 'double': 1,
          'motion': 4, 'best': 2, 'timelapse': 2, 'highres': 3, 'vanish': 3, 'pano': 4}


# ---- the first process -----------------------------------------------------------------------------------------------

def supervise(argv):
    """Returns the exit code."""
    stopped, proc = [], [None]

    def stop(*_):
        if not stopped:
            stopped.append(time.time())
            if proc[0]:
                try:
                    proc[0].send_signal(signal.SIGTERM)
                except OSError:
                    pass
                signal.alarm(20)

    def kill(*_):
        if proc[0]:
            proc[0].kill()
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, stop)
    signal.signal(signal.SIGALRM, kill)
    heard = [True]

    def send(obj):
        if heard[0]:
            try:
                sys.stdout.write(json.dumps(obj) + '\n')
                sys.stdout.flush()
            except (OSError, ValueError):                    # the app is gone
                heard[0] = False
                stop()
    made, final, temp = [], None, None
    try:
        temp = tempfile.mkdtemp(prefix='stack-app-')         # all temporary files of the work, removed at the end
        env = dict(os.environ, TMPDIR=temp, STACK_LOGDIR=tempfile.gettempdir(), **{CHILD: '1'})
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'stack.py')
        if not stopped:
            proc[0] = subprocess.Popen([sys.executable, script] + list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, env=env)
            if stopped:                                      # the signal came while it started
                proc[0].kill()
            for line in iter(proc[0].stdout.readline, b''):
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if '_made' in obj:
                    made.append(obj['_made'])
                elif 'done' in obj or 'error' in obj:
                    final = obj
                else:
                    send(obj)
            proc[0].wait()
    except OSError as e:
        final = {'error': 'The disk is full. Make room and start again.' if e.errno == 28 else 'The work could not be started (%s).' % e}
    except Exception as e:
        final = {'error': 'Sorry, something went wrong inside the program (%s).' % type(e).__name__}
        kill()
    signal.alarm(0)
    if stopped:
        final = {'error': STOPPED}
    elif final is None:
        code = proc[0].returncode if proc[0] else 0
        final = {'error': 'The work stopped unexpectedly (%s). The memory or the disk may not have sufficed. Your photos are untouched.'
                          % ('signal %d' % -code if code < 0 else 'code %d' % code)}
    if 'done' not in final:
        for p in reversed(made):
            try:
                shutil.rmtree(p) if os.path.isdir(p) else os.unlink(p)
            except OSError:
                pass
    if temp:
        shutil.rmtree(temp, ignore_errors=True)
    send(final)
    return 0 if 'done' in final else 1


# ---- the second process ----------------------------------------------------------------------------------------------

class AppTalk(Talk):
    def __init__(self, fd):
        super().__init__(quiet=True)
        self.fd = fd
        self.part, self.notes, self.files, self.show, self.depth = 0.0, [], [], None, None
        self.lo, self.hi, self.count, self.seen, self.phase, self.sent = 0.0, 0.08, 1, 0, None, 0.0     # first: looking

    def send(self, obj):
        data = (json.dumps(obj) + '\n').encode()
        try:
            while data:
                data = data[os.write(self.fd, data):]
        except OSError:
            raise KeyboardInterrupt

    def _progress(self, text, part):
        now = time.monotonic()
        if now - self.sent >= 0.1:
            self.sent = now
            self.send({'text': text, 'part': part})

    def say(self, text=''):
        if text.strip():
            self._progress(text.strip(), round(self.part, 4) if self.phase else -1)

    def note(self, text):
        self.notes.append(text.strip())

    def job(self, mode, i, n):
        """Job i (from 0) of n begins."""
        self.lo = max(self.part, 0.01)
        self.hi = self.lo + (0.99 - self.lo) / (n - i)
        self.part, self.count, self.seen, self.phase = self.lo, PHASES.get(mode, 3), 0, None

    def step(self, what, i, n, unit='photo'):
        if what != self.phase:
            self.phase, self.seen = what, self.seen + 1
            end = self.lo + 0.93 * (self.hi - self.lo)       # the rest is for saving
            self.a = self.part
            self.b = self.a + max(end - self.a, 0) / max(self.count - self.seen + 1, 1.5)
        self.part = max(self.part, self.a + (self.b - self.a) * min((i - 0.5) / max(n, 1), 1.0))
        self._progress('%s: %s %d of %d' % (what, unit, i, n), round(self.part, 4))

    def made(self, mode, paths):
        self.files += paths
        if self.show is None:
            film = [p for p in paths if p.endswith('.mov')]
            pics = [p for p in paths if p.lower().endswith('.jpg')]
            if paths and os.path.isdir(paths[0]):                # the copies of "best"
                inside = sorted(os.path.join(paths[0], v) for v in os.listdir(paths[0]))
                pics = [p for p in inside if p.lower().endswith('.jpg')] or inside
            self.show = (film or pics or paths)[0]
        self.part = self.hi


def child(argv):
    """Does the work and ends with one "done" or "error" line."""
    from . import cli, output
    fd = os.dup(1)
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)                                          # nothing else may get between the lines
    os.dup2(null, 2)
    talk = AppTalk(fd)
    output.MADE = lambda p: talk.send({'_made': os.path.abspath(p)})
    asked = []

    def stop(*_):
        if not asked:                                        # once; the clean-up is not interrupted again
            asked.append(1)
            raise KeyboardInterrupt
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, stop)
    try:
        talk.send({'text': 'Reading the photos', 'part': -1})
        if any(a in ('-h', '--help') for a in argv):
            raise Problem('--help does not go together with --app.')
        cli._threads()
        cli.work(argv, talk)
        if not talk.files:
            raise Problem(talk.notes[-1] if talk.notes else 'There is nothing I can make of these photos.')
        done = {'done': talk.files, 'show': talk.show, 'notes': talk.notes}
        if talk.depth:
            done['depth'] = talk.depth
        talk.send({'text': 'Done', 'part': 1.0})
        talk.send(done)
        return 0
    except Problem as e:
        error = str(e)
    except KeyboardInterrupt:
        error = STOPPED
    except MemoryError:
        error = 'The memory did not suffice. Close other programs or use fewer photos.'
    except OSError as e:
        error = 'The disk is full. Make room and start again.' if e.errno == 28 else _surprise(e)
    except BaseException as e:
        error = _surprise(e)
    try:
        talk.send({'error': error})
    except KeyboardInterrupt:
        pass
    return 1


def _surprise(e):
    try:
        with tempfile.NamedTemporaryFile('w', prefix='stack-photos-', suffix='.txt', delete=False,
                                         dir=os.environ.get('STACK_LOGDIR')) as f:
            traceback.print_exc(file=f)
        where = ' Details: %s' % f.name
    except OSError:
        where = ''
    return 'Sorry, something went wrong inside the program (%s). Your photos are untouched.%s' % (type(e).__name__, where)
