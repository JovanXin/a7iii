import sys,os; sys.path.insert(0,os.path.expanduser('~/a7iii-lab/stack/dev/tests'))
import test_focus as t, shutil
d='syn/fo7'
for n,s,full in ((12,12.,20000.),(16,12.,4000.),(16,20.,20000.),(16,20.,4000.),(24,20.,1500.),(8,12.,60000.)):
    shutil.rmtree(d,ignore_errors=True); print('n %d blur %g full %g'%(n,s,full),end=' '); t.quality(d,n,s,full)
shutil.rmtree(d,ignore_errors=True)
