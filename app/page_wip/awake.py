import subprocess,sys,threading,time
sys.path.insert(0,'/Users/jovanxin/a7iii-lab/app/page');sys.dont_write_bytecode=True
import test_monitor as t
t.Handler.cam=t.Camera(t.HERE/'monitor.min.html');t.Handler.cam.key_ok=True
s=t.Server(('127.0.0.1',0),t.Handler);threading.Thread(target=s.serve_forever,daemon=True).start()
def look():return {' '.join(l.split())[:170] for l in subprocess.run(['pmset','-g','assertions'],capture_output=True,text=True).stdout.split('\n') if 'pid ' in l}
key=lambda l:l.split(' ')[1]+' '+l.split('] ')[-1][9:]
base={key(l) for l in look()}
p=subprocess.Popen(['./wk',f'http://127.0.0.1:{s.server_port}/monitor','awake.js']);old=set();t0=time.time()
while p.poll() is None:
    k={key(l) for l in look()}-base
    if k!=old:print(f'{time.time()-t0:.1f} s',sorted(k),flush=True);old=k
    time.sleep(.3)
