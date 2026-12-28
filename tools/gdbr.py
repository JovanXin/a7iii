"""Tiny GDB-remote client for the virtual camera (QEMU gdbstub)."""
import socket, struct, time
class Gdb:
    def __init__(s, port, t=20):
        for _ in range(100):
            try: s.k=socket.create_connection(("127.0.0.1",port),timeout=t); break
            except OSError: time.sleep(0.1)
        s.b=b""; s.k.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1); s.cmd("qSupported:hwbreak+;swbreak+;vContSupported+"); s.last=s.cmd("?")
    def _rx(s, t=None):
        s.k.settimeout(t)
        while True:
            i=s.b.find(b"$")
            if i>=0:
                j=s.b.find(b"#",i)
                if j>=0 and len(s.b)>=j+3:
                    p=s.b[i+1:j]; s.b=s.b[j+3:]; s.k.sendall(b"+"); return p.decode("latin1")
            d=s.k.recv(65536)
            if not d: raise EOFError
            s.b+=d
    def _tx(s,p): s.k.sendall(b"$"+p.encode()+b"#%02x"%(sum(p.encode())&255))
    def cmd(s,p,t=20): s._tx(p); return s._rx(t)
    def regs(s,thread=None):
        if thread: s.cmd("Hg"+thread)
        r=bytes.fromhex(s.cmd("g").replace("x","0")); v=list(struct.unpack_from("<16I",r,0)); return v
    def mem(s,a,n):
        r=s.cmd("m%x,%x"%(a,n)); return b"" if r.startswith("E") else bytes.fromhex(r)
    def u32(s,a): b=s.mem(a,4); return struct.unpack("<I",b)[0] if len(b)==4 else None
    def bp(s,a): return s.cmd("Z0,%x,2"%(a&~1))
    def rmbp(s,a): return s.cmd("z0,%x,2"%(a&~1))
    def watch(s,a,n=4): return s.cmd("Z2,%x,%x"%(a,n))
    def unwatch(s,a,n=4): return s.cmd("z2,%x,%x"%(a,n))
    def step(s,thread): return s.cmd("vCont;s:%s"%thread)
    def cont(s,t):
        """continue; returns stop packet or None when nothing happened for t seconds (then the VM is halted again)"""
        s._tx("vCont;c")
        try: return s._rx(t)
        except (TimeoutError,socket.timeout):
            s.k.sendall(b"\x03"); s._rx(10); return None
    def detach(s): s.cmd("D"); s.k.close()
def thread_of(p):
    for f in p[3:].split(";"):
        if f.startswith("thread:"): return f[7:]
