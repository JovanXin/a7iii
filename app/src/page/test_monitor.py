#!/usr/bin/env python3
"""test_monitor.py: checks the monitor page against a pretend camera that speaks LINK.md and a pretend Mac app that speaks SETS.md.

  python3 test_monitor.py                 tests monitor.min.html (made fresh by pack.py), about a minute
  python3 test_monitor.py --big           tests the readable monitor.html
  python3 test_monitor.py --pics FOLDER   also saves screenshots
  python3 test_monitor.py --serve [PORT]  only runs the pretend camera, PIN 4711, to try things by hand
  ... --big --serve PORT --refocus FOLDER also has photo sets; "Merge photos" under Focus stack brings a stack with the depth_refocus files of FOLDER

Needs Python 3.9, node 22 and Google Chrome, no packages. Everything stays on 127.0.0.1 with free ports.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
PIN, KEY = '4711', '0123456789abcdef0123456789abcdef'


# ---------- test pictures: a JPEG in which every 8 x 8 block has one exact colour ----------
DC_COUNT = [0, 1, 5, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0]


def _dc_codes():
    codes, code, sym = {}, 0, 0
    for length, n in enumerate(DC_COUNT, 1):
        for _ in range(n):
            codes[sym] = (code, length)
            code, sym = code + 1, sym + 1
        code <<= 1
    return codes


DC = _dc_codes()


def jpeg(w, h, block):
    """block(x, y) gives (r, g, b) for the block whose upper left corner is x, y"""
    def seg(mark, body):
        return bytes([255, mark]) + (len(body) + 2).to_bytes(2, 'big') + bytes(body)
    out = b'\xff\xd8' + seg(0xe0, b'JFIF\0\1\1\0\0\1\0\1\0\0') + seg(0xdb, [0] + [1] * 64)
    out += seg(0xc0, [8, h >> 8, h & 255, w >> 8, w & 255, 3, 1, 0x11, 0, 2, 0x11, 0, 3, 0x11, 0])
    out += seg(0xc4, [0] + DC_COUNT + list(range(12))) + seg(0xc4, [0x10, 1] + [0] * 15 + [0])
    out += seg(0xda, [3, 1, 0, 2, 0, 3, 0, 0, 63, 0])
    bits, last, cache = [], [0, 0, 0], {}
    for y in range(0, h, 8):
        for x in range(0, w, 8):
            c = block(x, y)
            if c not in cache:
                r, g, b = c
                cache[c] = [round(8 * v) for v in (.299 * r + .587 * g + .114 * b - 128,
                                                  -.168736 * r - .331264 * g + .5 * b, .5 * r - .418688 * g - .081312 * b)]
            for i, v in enumerate(cache[c]):
                d = v - last[i]
                last[i] = v
                n = abs(d).bit_length()
                code, length = DC[n]
                bits.append(format(code, f'0{length}b') + (format(d if d > 0 else d + (1 << n) - 1, f'0{n}b') if n else '') + '0')
    s = ''.join(bits)
    s += '1' * (-len(s) % 8)
    return out + int(s, 2).to_bytes(len(s) // 8, 'big').replace(b'\xff', b'\xff\0') + b'\xff\xd9'


AREA = [0, 56, 1024, 576]   # not in the centre, to catch mistakes with the crop
OUT = (255, 0, 255)         # what is not recorded


def bars(cols):
    n = len(cols)
    return lambda x, y: cols[x * n // 1024] if 56 <= y < 632 else OUT


GREYS = [0, 17, 34, 51, 68, 85, 102, 119, 136, 153, 170, 187, 204, 221, 238, 255]
# code values with a known meaning, see test_monitor.mjs
MARKS = [6, 20, 75, 104, 125, 156, 230, 245, 82, 110, 151, 107, 153, 240, 255, 60]
HUES = [(191, 0, 0), (191, 0, 191), (0, 0, 191), (0, 191, 191), (0, 191, 0), (191, 191, 0), (128, 128, 128), (255, 0, 0)]


def edge(x, y):   # left half: sharp steps; right half: the same rise, but soft
    if not 56 <= y < 632:
        return OUT
    if x < 512:
        return (60, 60, 60) if x // 64 % 2 else (140, 140, 140)
    v = 60 + round(80 * abs((x - 512) % 256 - 128) / 128)
    return v, v, v


def corners(x, y):   # four colours, for turning and touching
    if not 56 <= y < 632:
        return OUT
    return ((200, 40, 40), (40, 200, 40), (40, 40, 200), (200, 200, 40))[(x >= 512) + 2 * (y >= 344)]


def checks(contrast):   # squares of 8 dots; contrast(x) says how strong they are: the sharper, the stronger
    def block(x, y):
        v = round(128 + contrast(x) * (1 if (x // 8 + y // 8) % 2 else -1))
        return v, v, v
    return block


# scene for the exposure: 16 bars, half a stop each; full level at 1/25 s, ISO 800
def lit(shutter, iso, dim):
    t = 1 / float(shutter[2:]) if '/' in shutter else float(shutter.rstrip('"'))
    return bars([(v, v, v) for v in (round(255 * min(1, dim * t * 25 * int(iso) / 800 * 2 ** (-i / 2)) ** (1 / 2.2)) for i in range(16))])


def spot(v, there):   # grey, with a square of another grey in the centre
    return lambda x, y: (v, v, v) if not (448 <= x < 576 and 280 <= y < 408) else (there, there, there)


# names with numbers: made when they are asked for
RULE = {'flat': lambda v: lambda x, y: (int(v),) * 3, 'two': lambda a, b: checks(lambda x: int(a) if x < 512 else int(b)),
        'spot': lambda v, there: spot(int(v), int(there)), 'lit': lambda s, i, d: lit(s, i, float(d)),
        # three parts of the scene, sharp at the focus positions -4, 0 and 4
        'zone': lambda p: checks(lambda x: 90 * max(.05, 1 - .3 * abs(int(p) - (-4, 0, 4)[x * 3 // 1024])))}
MAKE = {'greys': bars([(v, v, v) for v in GREYS]), 'marks': bars([(v, v, v) for v in MARKS]), 'hues': bars(HUES), 'edge': edge, 'corners': corners}
PICS = {}


def picture(name):
    if name not in PICS:
        kind, *v = name.split(':')
        PICS[name] = jpeg(1024, 680, RULE[kind](*v) if v else MAKE[name])
    return PICS[name]


# ---------- the pretend camera ----------
def first_state():
    return {
        'camera': 'ILCE-7M3', 'link': 'usb', 'size': [1024, 680], 'area': AREA, 'mode': 'M', 'movie': 1, 'rec': 0, 'rec_s': 0, 'busy': '',
        'battery': 85, 'min': 34, 'shots': 512, 'format': 'XAVC S 4K 25p 100M', 'profile': 'PP8', 'log': 'slog3', 'lens': 'FE 35mm F1.8', 'mm': 35,
        'set': {
            'iso': {'v': '800', 'o': ['AUTO', '800', '1000', '1250', '1600', '2000', '2500', '3200'], 'rw': 1},
            'shutter': {'v': '1/50', 'o': ['30"', '0.5"', '1/25', '1/50', '1/100', '1/200'], 'rw': 1},
            'aperture': {'v': '2.8', 'o': [], 'rw': 2},
            'ev': {'v': '0.0', 'o': ['-1.0', '0.0', '+1.0'], 'rw': 0},
            'wb': {'v': 'AWB', 'o': ['AWB', 'Underwater Auto', '5600K'], 'rw': 1},
            'focus': {'v': 'AF-C', 'o': ['AF-S', 'AF-C', 'MF'], 'rw': 1}},
        'can': ['rec', 'photo', 'af', 'focus', 'touch']}


def png(w, h, value):
    def part(kind, body):
        return len(body).to_bytes(4, 'big') + kind + body + zlib.crc32(kind + body).to_bytes(4, 'big')
    rows = b''.join(b'\0' + bytes(value(x, y) for x in range(w)) for y in range(h))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', w.to_bytes(4, 'big') + h.to_bytes(4, 'big') + bytes([8, 0, 0, 0, 0])) + part(b'IDAT', zlib.compress(rows)) + part(b'IEND', b'')


# a merged focus stack of three parts, near, middle and far, all with fine squares, and the files for "Refocus"
def stack(kind):
    if kind not in PICS:
        side = lambda x: x * 3 // 960
        PICS[kind] = {'jpg': lambda: jpeg(960, 640, lambda x, y: [((200, 70, 60), (90, 20, 20)), ((60, 190, 80), (10, 70, 30)), ((90, 120, 220), (20, 30, 110))][side(x)][(x // 8 + y // 8) % 2]),
                      'png': lambda: png(960, 640, lambda x, y: (0, 128, 255)[side(x)]),
                      'json': lambda: json.dumps({'version': 1, 'width': 960, 'height': 640, 'photo': [v * 3 // 256 for v in range(256)]}).encode()}[kind]()
    return PICS[kind]


class Sets:
    """the Mac app's part of SETS.md: directs pretend photos and merges nothing"""
    def __init__(self, cam):
        self.cam, self.lock, self.v, self.run, self.done, self.log, self.ids, self.told = cam, threading.Condition(), 1, None, [], [], 0, 0
        ev = [['shots', 'Photos', '5', [['3', '3'], ['5', '5'], ['7', '7']]], ['step', 'Apart', '2', [[str(i), f'{i} stops'] for i in range(1, 9)]]]
        self.modes = [
            self.mode('hdr', 'HDR', 'Bright sky and dark land in one picture.', opt=ev),
            self.mode('focus', 'Focus stack', 'Sharp from near to far.', shoot=0, why='Works by USB cable only.'),
            self.mode('pano', 'Panorama', 'Turn a little after every photo.', tap=1, ghost='side'),
            self.mode('double', 'Double exposure', 'Two pictures in one.', tap=1, ghost='over')]

    @staticmethod
    def mode(id, title, text, shoot=1, why='', tap=0, ghost='', opt=()):
        return {'id': id, 'title': title, 'text': text, 'shoot': shoot, 'why': why, 'tap': tap, 'ghost': ghost,
                'opt': [{'k': k, 't': t, 'v': v, 'o': o} for k, t, v, o in opt]}

    def tell(self, **new):
        with self.lock:
            if self.run is not None and new:
                self.run.update(new)
            self.v += 1
            self.lock.notify_all()

    def state(self, after):
        with self.lock:
            self.lock.wait_for(lambda: self.v > after or self.cam.cfg['gone'], 4)
            return {'v': self.v, 'merge': 1, 'why': '', 'local': 1, 'modes': self.modes, 'run': self.run, 'done': self.done}

    def merge(self, me, title, depth=0, opt=()):
        for part in (.3, .7):
            if self.run is not me:
                return
            self.tell(phase='merge', part=part, finish=0, text=f'Lining up, {part:.0%}')
            time.sleep(.25)
        if self.run is not me:
            return
        self.done.insert(0, {'id': me['id'], 'mode': me['mode'], 'title': title, 'time': '22:45', 'n': me['shot'], 'w': 1024, 'h': 680, 'text': f'{title}.jpg, in Pictures/A7 Monitor',
                             'bad': 0, 'film': 0, 'depth': depth, 'refocus': 1 if depth and self.cam.cfg['refocus'] else 0, 'near': self.cam.cfg['near'], 'opt': [{'k': 'strength', 't': 'Strength', 'v': '1.0', 'o': [['0.7', 'Soft'], ['1.0', 'Normal'], ['1.3', 'Strong']]}] + list(opt)})
        self.run = None
        self.tell()

    def shoot(self, me, n):
        time.sleep(.2)
        for i in range(1, n + 1):
            if self.run is not me:
                return
            self.tell(phase='shoot', shot=i, part=i / n / 2, text=f'Photo {i} of {n}, 1/200')
            time.sleep(self.cam.cfg['shot'])
        self.merge(me, 'HDR')

    def do(self, q):
        self.log.append('&'.join(f'{k}={v}' for k, v in q.items()))
        c, r = q['c'], self.run
        if c in ('start', 'again', 'open'):
            if r:
                return {'ok': 0, 'why': 'A set is running already'}
            m = next((m for m in self.modes if m['id'] == q.get('mode')), None)
            old = next((d for d in self.done if str(d['id']) == q.get('id')), None)
            self.ids += 1
            self.run = me = {'id': self.ids, 'mode': (m or old or {}).get('id') if m else (old or {}).get('mode', 'hdr'), 'title': m['title'] if m else old['title'],
                             'phase': 'prepare', 'shot': 0 if c == 'start' else 5, 'of': 0, 'part': -1, 'text': 'Getting ready', 'finish': 0}
            if m and m['tap'] and c == 'start':
                self.tell(phase='wait', shot=1, text='Photo 1: press Next photo', finish=0)
            elif c == 'start':
                self.tell()
                threading.Thread(target=self.shoot, args=(me, int(q['shots'])), daemon=True).start()
            else:
                self.tell()
                threading.Thread(target=self.merge, args=(me, 'Focus stack' if 'from' in q or q.get('mode') == 'focus' else m['title'] if m else old['title'], 1 if q.get('mode') == 'focus' else 0), daemon=True).start()
        elif c == 'next':
            if not r or r['phase'] != 'wait':
                return {'ok': 0, 'why': 'Not now'}
            n = r['shot'] + 1
            self.tell(phase='shoot', text='Photo')
            threading.Timer(.15, lambda: self.run is r and self.tell(phase='wait', shot=n, text=f'Photo {n}: press Next photo', finish=1)).start()
        elif c == 'finish':
            threading.Thread(target=self.merge, args=(r, r['title']), daemon=True).start()
        elif c == 'stop':
            self.run = None
            self.tell()
        return {'ok': 1}


class Camera:
    def __init__(self, page):
        self.page, self.lock = page, threading.Condition()
        self.state, self.v, self.log = first_state(), 1, []
        self.key_ok, self.wrong, self.t0, self.rec_at = False, 0, time.time(), 0
        self.now = self.most = self.sent = 0
        self.cfg = {'pic': 'greys', 'fps': 30, 'slow': 0, 'why': '', 'gone': 0, 'cut': 0, 'confirm': .35, 'refuse': '', 'ignore': 0, 'free': 0, 'relay': 0}
        self.cfg.update(faces=None, boxes=None, frames=None, lab=0, shot=.12, dim=.5)   # lab 0: this server knows no photo sets
        self.cfg.update(refocus=0, near=0)   # refocus: 1 = a merged stack brings the files for it, or a folder with such files; near: which end is near
        self.iso, self.foc, self.sets = '800', 0, Sets(self)

    def name(self, n):
        """what is in picture number n: one name, a list that goes round, or something that follows the camera's settings"""
        p, s = self.cfg['pic'], self.state['set']
        if isinstance(p, list):
            p = p[n % len(p)]
        return {'zone': f'zone:{self.foc}', 'lit': f"lit:{s['shutter']['v']}:{s['iso']['v']}:{self.cfg['dim']}", 'num': f'flat:{n * 8 % 248 + 4}'}.get(p, p)

    def number(self):
        return int((time.time() - self.t0) * self.cfg['fps']) + 1

    def bump(self, **new):
        with self.lock:
            self.state.update(new)
            self.v += 1
            self.lock.notify_all()

    def later(self, f):
        if self.cfg['ignore']:
            return
        threading.Timer(self.cfg['confirm'], f).start()

    def do(self, q):
        c, n = q.get('c'), q.get('n')
        if self.cfg['refuse']:
            return {'ok': 0, 'why': self.cfg['refuse']}
        if c == 'rec':
            def rec():
                self.rec_at = time.time()
                self.bump(rec=int(q['on']))
            self.later(rec)
        elif c == 'focus':   # the lens has two ends
            self.foc = max(-6, min(5, self.foc + (1 if int(q['by']) > 0 else -1)))
        elif c == 'photo':
            self.later(lambda: self.bump(shots=self.state['shots'] - 1))
        elif c in ('set', 'step'):
            def change():
                s = self.state['set'][n]
                s['v'] = q['v'] if c == 'set' else {'1': '3.2', '-1': '2.5'}[q['by']]
                self.bump()
            self.later(change)
        return {'ok': 1}


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    cam = None

    def log_message(self, *a):
        pass

    def send(self, code, body=b'', kind='application/json', **head):
        if not isinstance(body, bytes):
            body = json.dumps(body, separators=(',', ':')).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in head.items():
            self.send_header(k.replace('_', '-'), str(v))
        self.end_headers()
        self.wfile.write(body)

    def drop(self):
        self.close_connection = True

    def do_GET(self):
        cam, u = self.cam, urlparse(self.path)
        if u.path in ('/', '/monitor'):
            return self.send(200, cam.page.read_bytes(), 'text/html; charset=utf-8')
        if u.path == '/_log':
            return self.send(200, {'log': cam.log, 'most': cam.most, 'sent': cam.sent, 'number': cam.number(), 'foc': cam.foc, 'lab': cam.sets.log, 'told': cam.sets.told})
        if not u.path.startswith('/api/'):
            return self.send(404)
        if cam.cfg['gone']:
            return self.drop()
        if not cam.key_ok:
            return self.send(401, {'pin': 1})
        with cam.lock:
            cam.now += not u.path.startswith('/api/lab/')   # the Mac app has room for more connections than the camera
            cam.most = max(cam.most, cam.now)
        try:
            if u.path.startswith('/api/lab/'):
                return self.lab(u.path[9:], {k: v[0] for k, v in parse_qs(u.query).items()})
            if u.path.startswith('/api/sony/'):
                return self.sony()
            if cam.cfg['relay']:
                # the camera itself adds where its autofocus is, when it can: frames = [state, boxes]
                more = {} if cam.cfg['frames'] is None else {'af': cam.cfg['frames'][0], 'boxes': cam.cfg['frames'][1], 'af_raw': [0, 0, 0]}
                return self.send(200, {'relay': 1, **more}) if u.path.endswith('/state') else self.send(204, X_Why='off')
            after = int(parse_qs(u.query).get('after', ['0'])[0])
            (self.live if u.path.endswith('/live') else self.tell)(after)
        finally:
            with cam.lock:
                cam.now -= not u.path.startswith('/api/lab/')

    def live(self, after):
        cam, end = self.cam, time.time() + 1
        while True:
            c = cam.cfg
            if c['gone']:
                return self.drop()
            if not c['why']:
                n = after + 1 if c['free'] else cam.number()   # free: as many pictures as the page can take
                if n > after:
                    break
            if time.time() > end:
                return self.send(204, X_Why=c['why'] or 'busy')
            time.sleep(.002)
        body, head = picture(cam.name(n)), {k: c[v] for k, v in (('X_Faces', 'faces'), ('X_Boxes', 'boxes')) if c[v] is not None}
        if c['cut'] or c['slow']:
            self.send_response(200)
            for k, v in (('Content-Type', 'image/jpeg'), ('Content-Length', len(body)), ('X-Frame', n), ('X-Time', int((time.time() - cam.t0) * 1000))):
                self.send_header(k, str(v))
            self.end_headers()
            for i in range(4):
                self.wfile.write(body[i * len(body) // 4:(i + 1) * len(body) // 4])
                self.wfile.flush()
                time.sleep(c['slow'] / 4)
                if c['cut'] and i == 1:
                    return self.drop()
        else:
            self.send(200, body, 'image/jpeg', X_Frame=n, X_Time=int((time.time() - cam.t0) * 1000), **head)
        cam.sent += 1

    def lab(self, what, q):
        cam = self.cam
        cam.sets.told += 1
        if not cam.cfg['lab']:
            return self.send(404)
        if what == 'state':
            return self.send(200, cam.sets.state(int(q.get('after', 0))))
        if what == 'refocus':
            f, there = q.get('f'), cam.cfg['refocus']
            cam.sets.log.append(f'refocus {f}')
            kind = {'jpg': 'image/jpeg', 'png': 'image/png', 'json': 'application/json'}.get(f)
            if not there or not kind:
                return self.send(404)
            return self.send(200, Path(there, 'depth_refocus.' + f).read_bytes() if isinstance(there, str) else stack(f), kind)
        cam.sets.log.append(what + ' ' + q.get('w', 'full'))
        if what == 'depth':   # three parts from near to far, photos 1, 4 and 7; a band where nobody knows
            return self.send(200, png(96, 64, lambda x, y: 255 if 28 <= y < 34 else (1, 4, 7)[x // 32]), 'image/png')
        self.send(200, picture('corners'), 'image/jpeg')

    def tell(self, after):
        cam = self.cam
        with cam.lock:
            cam.lock.wait_for(lambda: cam.v != after or cam.cfg['gone'], 4)
            s = dict(cam.state, v=cam.v, rec_s=int(time.time() - cam.rec_at) if cam.state['rec'] else 0)
        if cam.cfg['gone']:
            return self.drop()
        self.send(200, s)

    def sony(self, q=None):
        """relay 1: the page comes from the camera itself, and only Sony's own remote control answers, passed through; 2: it is switched off"""
        cam, port = self.cam, self.path.split('/')[3]
        if cam.cfg['relay'] == 1 and port == '60152':   # Sony's stream: 136 bytes of head, JPEG, padding
            self.send_response(200)
            self.send_header('Connection', 'close')
            self.end_headers()
            while cam.cfg['relay'] == 1 and cam.key_ok:
                p = picture(cam.name(0))
                self.wfile.write(b'\xff\1' + bytes(6) + b'\x24\x35\x68\x79' + len(p).to_bytes(3, 'big') + b'\3' + bytes(120) + p + bytes(3))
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
        cam, body = self.cam, self.rfile.read(int(self.headers.get('Content-Length', 0))).decode()
        if self.path == '/_t':   # the test turns the knobs of the camera
            new = json.loads(body)
            cam.cfg.update(new.get('cfg', {}))
            if new.get('restart'):
                cam.t0, cam.key_ok = time.time(), not new.get('pin')
            for name, v in new.get('set', {}).items():
                cam.state['set'][name].update(v)
            cam.bump(**new.get('state', {}))
            cam.foc = new.get('foc', cam.foc)
            if new.get('clear'):
                cam.log, cam.sets.log = [], []
            return self.send(200, {'ok': 1})
        if cam.cfg['gone']:
            return self.drop()
        q = {k: v[0] for k, v in parse_qs(body, keep_blank_values=True).items()}
        if self.path == '/api/login':
            if q.get('pin') == PIN:
                cam.key_ok = True
                return self.send(200, {'key': KEY}, Set_Cookie='sync=' + KEY + '; HttpOnly')
            return self.send(403, {'wrong': 1, 'wait': 1})
        if not cam.key_ok:
            return self.send(401, {'pin': 1})
        if self.path.startswith('/api/sony/'):
            return self.sony(json.loads(body))
        if self.path == '/api/lab/do':
            return self.send(200, cam.sets.do(q)) if cam.cfg['lab'] else self.send(404)
        cam.log.append(body)
        self.send(200, cam.do(q))


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, *a):   # the page went away in the middle of an answer
        pass


def main():
    arg = sys.argv[1:]
    page = HERE / ('monitor.html' if '--big' in arg else 'monitor.min.html')
    if '--big' not in arg:
        subprocess.run([sys.executable, str(HERE / 'pack.py')], check=True)
    Handler.cam = Camera(page)
    if '--serve' in arg:
        i = arg.index('--serve') + 1
        if '--refocus' in arg:
            Handler.cam.cfg.update(lab=1, refocus=str(Path(arg[arg.index('--refocus') + 1]).resolve()))
        s = Server(('127.0.0.1', int(arg[i]) if len(arg) > i else 0), Handler)
        print(f'http://127.0.0.1:{s.server_port}/monitor   PIN {PIN}')
        return s.serve_forever()
    for name in MAKE:
        picture(name)
    s = Server(('127.0.0.1', 0), Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    pics = str(Path(arg[arg.index('--pics') + 1]).resolve()) if '--pics' in arg else ''
    with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
        t = time.time()
        code = subprocess.run(['nice', '-n', '10', 'node', str(HERE / 'test_monitor.mjs'), f'http://127.0.0.1:{s.server_port}', tmp, pics]).returncode
    print(f'{time.time() - t:.0f} s')
    sys.exit(code)


if __name__ == '__main__':
    main()
