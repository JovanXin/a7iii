"""Their real a10 binary, ON pressed in Playback, with the maps other mods leave behind. What refuses, what does not?"""
import importlib.util, json, os, pathlib, sys
H = pathlib.Path(os.environ["OG_TESTS"]); sys.path[:0] = [str(H), str(H.parent / "mod_common")]
s = importlib.util.spec_from_file_location("t", H / "test_opengate_7m3_unicorn.py"); t = importlib.util.module_from_spec(s); sys.argv = ["x"]; s.loader.exec_module(t)
A = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(os.environ["BUILD"]); t.MOD = A / "OpenGate7M3.mod"; t.SYMS = json.loads((A / "symbols.json").read_text())
MPR, LEN, HK = 0x50000000, 0xBCA000, 0x817000
one = f"{MPR:08x}-{MPR+LEN:08x} r-xp 00000000 1f:00 9 /usr/lib/libmpr.so\n"
def split(*pages):
    out, at = "", 0
    for p in [*sorted(pages), None]:
        end = LEN if p is None else p
        out += f"{MPR+at:08x}-{MPR+end:08x} r-xp {at:08x} 1f:00 9 /usr/lib/libmpr.so\n"
        if p is not None: out += f"{MPR+p:08x}-{MPR+p+0x1000:08x} rwxp {p:08x} 1f:00 9 /usr/lib/libmpr.so\n"; at = p + 0x1000
    return out
LC = 0x07AF3418 - 0x075EF000 & ~0xFFF
JUMP = bytes.fromhex("dff804f000bf00bf") + (0x0F000001).to_bytes(4, "little") + b"\x00\xbf"
LB = f"{t.LB_BASE:08x}-{t.LB_BASE+0x1000:08x} r-xp 00000000 1f:00 7 /usr/lib/libbackup.so\n{t.LB_BASE+0x1000:08x}-{t.LB_BASE+0x2000:08x} rwxp 00001000 1f:00 7 /usr/lib/libbackup.so\n"
base_svc = t.Cam._svc
def run(name, extra, jump=None, lib=None):
    def svc(self, mu, i, ud):
        n = len(self.fds); base_svc(self, mu, i, ud)
        for fd, f in self.fds.items():
            if f[0] == "/proc/self/maps" and b"libmpr" not in f[1] and not f[2]:
                txt = f[1].decode()
                f[1] = (txt + extra).encode()
    t.Cam._svc = svc
    vm = t.Cam(t.up.stock_image(), stills=False, pb=1, **({"backup": lib} if lib else {})); core = vm.loader()
    if extra: vm.mu.mem_map(MPR, LEN); vm.mu.mem_write(MPR, (pathlib.Path(os.environ["FW_LIB"]) / "libmpr.so").read_bytes()[:LEN])
    if jump: vm.mu.mem_write(t.LB_BASE + t.LB_READ, jump)
    vm.log = b""; st = core.press(); log = vm.log.decode()
    import re
    print(f"{name:58s} page {st:3s} in the camera: {'yes' if bytes(vm.img) != bytes(t.up.stock_image()) else 'NO '}  {' '.join(re.findall(r'mpr=[0-9a-f]+ id=[a-z]+|st=[a-z_0-9]+', log))[:120]}")
run("no libmpr line", "")
run("libmpr whole (no hook at all)", one)
run("libmpr split by Open Gate's own hook (= every real ON)", split(HK))
run("... and by Long Clips", split(HK, LC))
run("libbackup page opened (Rear LCD 60fps ON), jump in place", split(HK), JUMP, "split")
