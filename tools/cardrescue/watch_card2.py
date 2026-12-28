# Waits for another camera card, makes it read-only at once and reports what is on it. Writes nothing to any card.
# Also reports a card without a readable file system. KIND/PROTO are only changed by the test.
# Only the Mac's own card reader counts. A card inside the camera (USB) is never touched, so a load is never disturbed.
# A card that is pulled out while its files are listed is not a result: keep waiting.
import subprocess, plistlib, time, os, sys, collections, datetime
KNOWN = '5FDE9B23-639F-3E0D-B036-CA02EE1493CA'      # the card that is fine
LAST_NIGHT = '830E0290-DF11-3E8D-825D-080589F3A392'  # the other card at 00:32
KIND, PROTO = os.environ.get('KIND', 'physical'), os.environ.get('PROTO', 'secure digital')
def du(*a): return subprocess.run(['/usr/sbin/diskutil', *a], capture_output=True, timeout=60)
def pl(*a):
    try: return plistlib.loads(du(*a).stdout)
    except Exception: return {}
def report(i):
    mp = i.get('MountPoint') or ''
    print('CARD', i.get('DeviceIdentifier'), i.get('FilesystemType'), i.get('VolumeName'), 'uuid', i.get('VolumeUUID'), '| same as last night:', i.get('VolumeUUID') == LAST_NIGHT, '| writable:', i.get('WritableVolume'), '| lock switch on:', not i.get('WritableMedia', True))
    print('size', i.get('TotalSize'), 'free', i.get('FreeSpace'), 'mounted at', mp or 'nowhere')
    n, big, days = collections.Counter(), 0, collections.Counter()
    for d, ds, fs in os.walk(mp) if mp else []:
        for f in fs:
            try: s = os.stat(os.path.join(d, f))
            except OSError: continue
            n[f.rsplit('.', 1)[-1].upper()] += 1; big += s.st_size; days[datetime.date.fromtimestamp(s.st_mtime).isoformat()] += 1
        if d.count('/') - mp.count('/') < 3: print('  ', d, len(fs), 'files, created', datetime.datetime.fromtimestamp(os.stat(d).st_birthtime).strftime('%Y-%m-%d %H:%M'))
    print('files', dict(n), round(big / 1e9, 2), 'GB; days', dict(sorted(days.items())[-12:]))
end, bare = time.time() + float(sys.argv[1]) * 3600, {}
while time.time() < end:
    for w in pl('list', '-plist', KIND).get('AllDisksAndPartitions', []):
        whole = w['DeviceIdentifier']; good = False; parts = w.get('Partitions') or [w]
        for p in parts:
            i = pl('info', '-plist', p['DeviceIdentifier'])
            if i.get('FilesystemType') not in ('exfat', 'msdos'): continue
            good = True
            if i.get('VolumeUUID') == KNOWN: continue
            mp = i.get('MountPoint') or ''
            if PROTO not in str(i.get('BusProtocol', '')).lower(): continue
            if i.get('WritableVolume') or not mp:
                busy = subprocess.run(['/usr/sbin/lsof', '-t', '-f', '--', mp], capture_output=True, text=True).stdout.split() if mp else []
                if not busy: du('unmount', p['DeviceIdentifier']); du('mount', 'readOnly', p['DeviceIdentifier'])
                i = pl('info', '-plist', p['DeviceIdentifier'])
            report(i)
            time.sleep(1)
            if os.path.ismount(i.get('MountPoint') or '/nowhere') and os.listdir(i['MountPoint']): sys.exit(0)
            print('(the card was pulled out while its files were being listed; waiting for it again)', flush=True)
        if good or PROTO not in str(pl('info', '-plist', whole).get('BusProtocol', '')).lower(): bare.pop(whole, None); continue
        bare[whole] = bare.get(whole, 0) + 1         # no readable file system: seen for some rounds = not just still mounting
        if bare[whole] >= 5:
            print('CARD', whole, 'has no file system the Mac can read; size', w.get('Size'), 'content', w.get('Content'), 'partitions', [(p.get('DeviceIdentifier'), p.get('Content'), p.get('Size')) for p in parts]); sys.exit(0)
    time.sleep(2)
print('no other card was inserted')
