import os,plistlib,re
pat=re.compile(r'Apple Accounts?|Personal Team|Device Hub|Devices and Simulators|Developer Mode|Automatically manage signing|Signing & Capabilities|Add Apple Account')
seen=set()
for base in ('/Applications/Xcode.app/Contents/PlugIns','/Applications/Xcode.app/Contents/Frameworks','/Applications/Xcode.app/Contents/SharedFrameworks'):
    for d,_,fs in os.walk(base):
        for f in fs:
            if not (f.endswith('.loctable') or (f.endswith('.strings') and 'en' in d.split('/')[-1])): continue
            try: o=plistlib.load(open(os.path.join(d,f),'rb'))
            except Exception: continue
            if f.endswith('.loctable'): o=o.get('en',{})
            for v in o.values() if isinstance(o,dict) else []:
                if isinstance(v,str) and len(v)<110 and pat.search(v) and v not in seen: seen.add(v); print(repr(v), '|', f)
