import os,pty,sys,time,select,re
cmd=[os.path.expanduser('~/a7iii-mods/stack-photos.sh'),os.path.expanduser('~/a7iii-lab/stack/syn/set1_raw'),'--out',os.path.expanduser('~/a7iii-lab/stack/out/pty1')]
answers=['\n','9\n','1\n','\n']; pid,fd=pty.fork()
if pid==0: os.execv(cmd[0],cmd)
buf=''; seen=0
while True:
    try: d=os.read(fd,4096).decode('utf-8','replace')
    except OSError: break
    if not d: break
    buf+=d
    asks=len(re.findall(r'(?:= no\) |Number: )',buf))
    if asks>seen and answers: os.write(fd,answers.pop(0).encode()); seen=asks
text=re.sub(r'\r\x1b\[K[^\r\n]*(?=\r)','',buf); text=re.sub(r'\r\x1b\[K','',text)
print(text)
print('exit',os.waitstatus_to_exitcode(os.waitpid(pid,0)[1]))
