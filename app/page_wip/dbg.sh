cd /private/tmp/claude-501/s/658422414494/scratchpad/page && python3 dbg.py && cd /Users/jovanxin/a7iii-lab/app/page && python3 - <<'P'
import subprocess,sys,threading,tempfile,os
sys.path.insert(0,'.');sys.dont_write_bytecode=True
import test_monitor as t
subprocess.run([sys.executable,'pack.py'],stdout=subprocess.DEVNULL)
t.Handler.cam=t.Camera(t.HERE/'monitor.min.html')
for n in t.MAKE:t.picture(n)
s=t.Server(('127.0.0.1',0),t.Handler);threading.Thread(target=s.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory(dir='/private/tmp/claude-501/s/658422414494/scratchpad/page') as d:
    subprocess.run(['nice','-n','10','node','dbg.mjs',f'http://127.0.0.1:{s.server_port}',d,os.environ.get('PICS','')])
P
rm -f /Users/jovanxin/a7iii-lab/app/page/dbg.mjs
