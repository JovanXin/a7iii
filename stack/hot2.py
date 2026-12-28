# the new tests with the repair (default) or without it (hot2.py off)
import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import numpy as np, synth, test_light, test_trails
from stackphotos import light, trails
if 'off' in sys.argv: light.always_hot=trails.always_hot=lambda p,w: np.zeros((0,2),int)
for t in (test_light,test_trails):
    try: t.main()
    except AssertionError as e: print('  -> test fails')
