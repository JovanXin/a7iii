import sys, os, random, collections, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cardrescue as c
root = sys.argv[1]; random.seed(5); t = time.time(); res = collections.Counter()
for sub, ext, k, n in (('PRIVATE/M4ROOT/CLIP', '.MP4', 'mp4', 19), ('PRIVATE/M4ROOT/THMBNL', '.JPG', 'jpg', 19), ('DCIM/100MSDCF', '.JPG', 'jpg', 30), ('DCIM/100MSDCF', '.ARW', 'arw', 30), ('PRIVATE/AVCHD/BDMV/STREAM', '.MTS', 'mts', 12)):
    d = os.path.join(root, sub); fs = sorted(f for f in os.listdir(d) if f.upper().endswith(ext) and not f.startswith('._')); t1 = time.time()
    for f in random.sample(fs, min(n, len(fs))):
        w = c.check(os.path.join(d, f), k); res[sub, w or 'ok'] += 1
        if k == 'mp4' and not w: res['pictures checked'] += sum(1 for _ in c.video_samples(c.File(os.path.join(d, f))))
    print(sub, ext, '%.0f s' % (time.time() - t1), flush=True)
for k, v in res.items(): print(v, k)
