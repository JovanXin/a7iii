import subprocess,sys,threading,tempfile,time
sys.path.insert(0,'/Users/jovanxin/a7iii-lab/app/page');sys.dont_write_bytecode=True
import test_monitor as t
for n in t.MAKE:t.picture(n)
def run(cmd,watch=0,**cfg):
    t.Handler.cam=t.Camera(t.HERE/'monitor.min.html');t.Handler.cam.cfg.update(cfg)
    s=t.Server(('127.0.0.1',0),t.Handler);threading.Thread(target=s.serve_forever,daemon=True).start()
    p=subprocess.Popen(['nice','-n','10']+[c.replace('URL',f'http://127.0.0.1:{s.server_port}/monitor') for c in cmd]);seen=set()
    while p.poll() is None:
        time.sleep(.4)
        if watch:
            for l in subprocess.run(['pmset','-g','assertions'],capture_output=True,text=True).stdout.split('\n'):
                if 'WebKit' in l or 'WebCore' in l or 'pid %d('%p.pid in l:seen.add(' '.join(l.split()[2:])[:150])
    for l in seen:print('SCREEN',l)
    s.shutdown()
print('--- WebKit');run(['./wk','URL','steps.js'],1);run(['./wk','URL','relay.js'],relay=1)
