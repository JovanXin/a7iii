"""Plain words for the person at the keyboard."""
import sys


class Stop(Exception):
    """Something the user has to know or fix. The text is shown as it is; nothing was changed."""


def say(text=""):
    print(text, flush=True)


def fail(text):
    print(f"\nStopped: {text}", file=sys.stderr, flush=True)
    return 1
