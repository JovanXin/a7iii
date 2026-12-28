"""After every (re)load of a pack: from the snapshot "loaded" to a camera with a memory card.  mkcard.py CAMERA
makes  mk_off (all mods OFF, movie XAVC S 4K 24p, no card), card2_M (card in slot 2, dial on M, 1/250, JPEG) and card2_after (one photo on the card).
The card file is t/soak/card_CAMERA.qcow2: the card2_* snapshots need it, never delete it on its own."""
import sys, os, time
sys.path.insert(0, '/Users/jovanxin/a7iii-lab/tools')
RUN = sys.argv[1]; sys.argv = ['mkcard.py']
from soak import Cam
D = '/Users/jovanxin/a7iii-lab/t/soak/card/mk_'; P = lambda *a: print(time.strftime('%H:%M:%S'), *a, flush=True)
c = Cam(RUN, 'mkcard', quiet=True)
c.load('loaded'); c.wait(2)
for m, r in c.mods().items():
    if r['enabled']: c.switch(m, False); P('OFF:', m)
c.page(2, 1, 2); c.key('ret', 120, 1.2); c.key('up', 110, 0.6); c.key('ret', 120, 1.5); c.pic(D + '1_format.png')
c.live(); c.key('s', 400, 1.5); P('mk_off', c.save('mk_off').strip() or 'saved')
c.hmp('cont'); c.card_in(); t = c.gt(); c.wait(6)
for _ in range(20):                                            # "Preparing Image Database File" comes and goes
    k = c.kind(c.settle())
    if k == 'live': break
    c.key('ret', 120, 1.5)
P('card in, screen', k, f'{c.gt() - t:.1f} camera s'); c.pic(D + '2_card.png')
c.page(5, 6, 0); c.key('ret', 120, 1.2); c.settle(); c.key('ret', 120, 1.2); c.settle(); c.pic(D + '3_slot.png')
c.key('down', 110, 0.6); c.key('ret', 120, 1.5); c.settle(); c.pic(D + '4_slot2.png')
for _ in range(4):
    if c.kind(c.settle()) == 'live': break
    c.key('m', 120, 1.2)
c.live(); c.key('8', 120, 3.0); c.keys('s:500 wait:1.5'); c.wait(2); c.pic(D + '5_M.png')
P('card2_M', c.kind(c.pic()), c.save('card2_M').strip() or 'saved'); t = c.gt()
c.key('s+spc', 400, 0.1); c.wait(26); c.live(); c.pic(D + '6_photo.png')
print(c.sh('ls -la /mnt/*/DCIM/100MSDCF /media/*/DCIM/100MSDCF 2>/dev/null; grep -E "mmcblk" /proc/mounts', 20, must=False)[-600:])
P('card2_after', f'{c.gt() - t:.0f} camera s after the shot', c.save('card2_after').strip() or 'saved', c.health()); c.hmp('stop')
