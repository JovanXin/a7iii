sony=open('/Users/jovanxin/a7iii-lab/app/sony/sony.js',encoding='utf8').read()
p='monitor.html';s=open(p,encoding='utf8').read()
def r(a,b,n=1):
    global s
    c=s.count(a); assert c==n,(c,a[:90]); s=s.replace(a,b)
r("// ---------- 13. The demo camera ----------\n",sony.rstrip('\n')+"\n// ---------- end of 9 ----------\n\n// ---------- 13. The demo camera ----------\n")
r("let demo=null,key=","let demo=null,sony=null,key=")
# the door always belongs to the real server, also while Sony's remote control answers everything else
r("await(demo?demo(path,o):fetch(path,","await(demo?demo(path,o):sony&&!path.includes('login')?sony(path,o):fetch(path,")
r("    const j=await r.json(),first=!v;j.set=j.set||{};","    const j=await r.json();\n    if(j.relay&&!sony){sony=sonyCamera();return}   // the camera itself serves this page: see section \"The camera serves this page itself\"\n    const first=!v;j.set=j.set||{};")
r(" if(errs[0]!=null&&errs[1]!=null||errs[2]!=null&&!everPic){"," if(errs[0]!=null&&errs[1]!=null&&(st||errs[2]!=null)||errs[2]!=null&&!everPic){")
r(""" if(why)return WHY[why]||WHY.busy;
 if(everPic)return['The picture stands still','No new picture for a moment. Move closer to the camera if this happens often.'];
 return['Looking for the camera',''];
""",""" const[h,p]=why?WHY[why]||WHY.busy:everPic?['The picture stands still','No new picture for a moment. Move closer to the camera if this happens often.']:['Looking for the camera',''];
 return[h,st&&st.why||p];   // the other end often knows better what to do
""")
# over Sony's remote control nobody tells when a picture was taken, so no delay is claimed
r("txt(I.ms,live&&delay?","txt(I.ms,live&&delay&&(demo||!sony)?")
open(p,'w',encoding='utf8').write(s)

p='test_monitor.py';s=open(p,encoding='utf8').read()
r("'ignore': 0, 'free': 0}","'ignore': 0, 'free': 0, 'relay': 0}\n        self.iso = '800'")
r("            after = int(parse_qs(u.query).get('after', ['0'])[0])\n","            if u.path.startswith('/api/sony/'):\n                return self.sony()\n            if cam.cfg['relay']:\n                return self.send(200, {'relay': 1}) if u.path.endswith('/state') else self.send(204, X_Why='off')\n            after = int(parse_qs(u.query).get('after', ['0'])[0])\n")
r("        cam.log.append(body)\n        self.send(200, cam.do(q))\n","        if self.path.startswith('/api/sony/'):\n            return self.sony(json.loads(body))\n        cam.log.append(body)\n        self.send(200, cam.do(q))\n")
r("    def do_POST(self):\n","""    def sony(self, q=None):
        \"\"\"relay 1: the page comes from the camera itself, and only Sony's own remote control answers, passed through; 2: it is switched off\"\"\"
        cam, port = self.cam, self.path.split('/')[3]
        if cam.cfg['relay'] == 1 and port == '60152':   # Sony's stream: 136 bytes of head, JPEG, padding
            self.send_response(200)
            self.send_header('Connection', 'close')
            self.end_headers()
            while cam.cfg['relay'] == 1 and cam.key_ok:
                p = picture(cam.cfg['pic'])
                self.wfile.write(b'\\xff\\1' + bytes(6) + b'\\x24\\x35\\x68\\x79' + len(p).to_bytes(3, 'big') + b'\\3' + bytes(120) + p + bytes(3))
                self.wfile.flush()
                time.sleep(1 / cam.cfg['fps'])
            return self.drop()
        if cam.cfg['relay'] != 1 or port != '10000' or not q:
            return self.send(502)
        m, p, v = q['method'], q['params'], cam.v
        cam.log += [] if m in ('getEvent', 'getVersions', 'getAvailableApiList') else [m + json.dumps(p)]
        apis = ['getEvent', 'startLiveview', 'stopLiveview', 'setIsoSpeedRate', 'startMovieRec', 'stopMovieRec']
        if m == 'getEvent':
            with cam.lock:
                cam.lock.wait_for(lambda: not p[0] or cam.v != v or cam.cfg['relay'] != 1, 3)
            return self.send(200, {'id': 1, 'result': [
                {'type': 'availableApiList', 'names': apis}, {'type': 'cameraStatus', 'cameraStatus': 'MovieRecording' if cam.state['rec'] else 'IDLE'}, {'type': 'shootMode', 'currentShootMode': 'movie'},
                {'type': 'isoSpeedRate', 'currentIsoSpeedRate': cam.iso, 'isoSpeedRateCandidates': ['AUTO', '800', '1600']}]})
        if m == 'setIsoSpeedRate':
            cam.iso = p[0]
        if m in ('startMovieRec', 'stopMovieRec'):
            cam.state['rec'] = int(m == 'startMovieRec')
        self.send(200, {'id': 1, 'result': {'getVersions': [['1.0', '1.1']], 'getAvailableApiList': [apis], 'startLiveview': ['http://192.168.122.1:60152/liveview?x=1']}.get(m, [0])})
        cam.bump()

    def do_POST(self):
""")
open(p,'w',encoding='utf8').write(s)

p='test_monitor.mjs';s=open(p,encoding='utf8').read()
r("// ---------- how it looks: demo camera in all sizes ----------\n","""// ---------- the camera serves the page itself: Sony's remote control, passed through ----------
const pin = async () => {const seen = await until("document.querySelector('#gate form')?.hidden===false&&!document.querySelector('#gate').hidden", 6000); await js("document.querySelector('#pin').value='4711';document.querySelector('.go').click()"); return seen && await until("document.querySelector('#gate').hidden", 4000)};
await cam({cfg: {relay: 2, pic: 'greys'}, restart: 1, pin: 1, clear: 1}); await send('Page.navigate', {url: url + '/monitor'});
ok('camera without a computer: PIN', await pin());
ok('its own explanation is shown when there is no picture', await until("!document.querySelector('#msg').hidden&&/Ctrl w.. ?Smartphone/.test(document.querySelector('#msg p').textContent)", 4000), await text('#msg'));
await shot('09c_sony_off'); await cam({cfg: {relay: 1}});
ok('switched on at the camera: picture comes', await until("A7.count>5&&document.querySelector('#msg').hidden", 8000) && near((await row(16, 0, 0)).flat(), G.flatMap(v => [v, v, v]), 1));
ok('no delay is claimed that nobody measured', !/ms/.test(await text('#info')) && /\\/s/.test(await text('#info')), await js("document.querySelector('#info').innerText.replace(/\\\\n/g,' | ')"));
await click(cell('iso')); await js("[...document.querySelectorAll('.wheel button')].find(b=>b.textContent=='1600').click()");
ok('ISO over this link', await until("A7.st.set.iso.v=='1600'&&!A7.pend.iso", 3000)); await click(cell('iso'));
await click('#rec'); ok('record over this link', await until("!document.querySelector('#frame').hidden", 3000)); await click('#rec'); ok('and stop', await until("document.querySelector('#frame').hidden", 3000), (await log()).log);
await cam({restart: 1, pin: 1}); ok('camera restarted: PIN again, and it works', await pin()); const again = await js('A7.count'); ok('picture again', await until(`A7.count>${again + 5}`, 8000));
await cam({cfg: {relay: 0}, state: {why: ''}});

// ---------- how it looks: demo camera in all sizes ----------
""")
r("await shot('08_menu'); await cam({cfg: {why: ''}});","await shot('08_menu'); await cam({state: {why: 'Turn the mode dial.'}}); ok('words from the other end come first', await until(\"document.querySelector('#msg p').textContent=='Turn the mode dial.'\", 1500)); await cam({cfg: {why: ''}, state: {why: ''}});")
open(p,'w',encoding='utf8').write(s)
