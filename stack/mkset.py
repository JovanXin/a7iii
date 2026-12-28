import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-mods/tools/stack/tests'))
from test_cli import series
series('syn/set1_raw',False); series('syn/set1_jpg',True)
