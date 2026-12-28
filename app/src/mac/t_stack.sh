#!/bin/bash
# For tests: the stacking tool from the lab instead of the installed one.
exec /Users/jovanxin/a7iii-mods/tools/stack/.venv/bin/python "${A7_STACK_DIR:-/Users/jovanxin/a7iii-lab/dev/tools/stack}/stack.py" "$@"
