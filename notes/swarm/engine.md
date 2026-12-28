# engine (stacking tool, dev/tools/stack)
## 00:45 - FINISHED. Full suite: all 19 groups pass (313 s). Nothing open in the queue; scratch files deleted.
## 00:20 (25 Dec) - work done, full suite running (scratchpad/e/all.log)
24 MP raw, computer-made, M4 16 GB (heavily loaded, times vary):
- vanish 12: old 14 s / 1.34 GB / temp 1.73 GB; new 16 s / 1.35 GB / temp 1.44 GB, identical picture.
- vanish 20: 21 s / 1.50 GB / temp 1.47 GB.
- pano 5: 11 s / 2.6 GB (without MallocLargeCache=0; with it lower) / temp 0.68 GB.
- pano 12 (92 MP out): 3.1 GB / temp 0.83 GB / ~35 s, old and new the same, identical picture.
- refocus files written beside depth.png (README). timelapse, auto, cli passed first time.
Changed: stackphotos/{vanish,pano,finish,depth,output,jobs}.py, tests/{test_vanish,test_app,test_pano}.py, README.md.
