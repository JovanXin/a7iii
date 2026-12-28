"""Plain messages and a progress line."""
import sys
import time


class Talk:
    def __init__(self, quiet=False):
        self.quiet = quiet
        self.live = sys.stdout.isatty() and not quiet
        self._open = False
        self._t0 = self._last = 0.0
        self._what, self._from = None, 1

    def say(self, text=''):
        self._clear()
        if not self.quiet:
            print(text, flush=True)

    def _clear(self):
        if self._open:
            sys.stdout.write('\r\033[K')
            self._open = False

    def step(self, what, i, n, unit='photo'):
        """Called when item i of n (from 1) begins."""
        now = time.time()
        if i <= 1 or what != self._what:
            self._t0 = self._last = now
            self._what, self._from = what, i
        if self.quiet:
            return
        left = ''
        if i > self._from + 2 and now - self._t0 > 4:
            s = (now - self._t0) / (i - self._from) * (n - i + 1)
            left = ', about %s left' % ('%d s' % (round(s / 5) * 5 or 5) if s < 90 else '%d min' % round(s / 60))
        text = '   %s: %s %d of %d%s' % (what, unit, i, n, left)
        if self.live:
            sys.stdout.write('\r\033[K' + text)
            sys.stdout.flush()
            self._open = True
        elif i == self._from or i == n or now - self._last > 15:
            print(text, flush=True)
            self._last = now

    def note(self, text):
        """Something the user should know about the result (with --app it goes into "notes")."""
        self.say(text)

    def done(self):
        self._clear()
