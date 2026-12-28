from fo2 import *
for f_ in (0,0.25,0.5,0.75,1.0):
    focus.FOLLOW=f_
    print(f_,end=' ')
    for lv in (3,4,6): run(levels=lv,name='levels %d'%lv)
