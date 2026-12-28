"""Does the author's UNCHANGED FnTiles.mod serve a 4th tile that another mod fills into its page (data only)?  Simulation only."""
import sys, struct, hashlib, pathlib
F = pathlib.Path(__import__("os").environ["FNT"])   # folder of their src/fn_tiles with its build/
sys.path.insert(0, str(F)); sys.argv = ["x"]
import test_fn_tiles_unicorn as T
print("mod under test:", hashlib.sha256(T.MOD.read_bytes()).hexdigest()[:16])
POS = 81
W = T.LIST + 4 * POS
c = T.Cam(movie=True); sony_word = c.r32(W); all0 = [c.r32(T.LIST + 4 * i) for i in range(90)]
print("list word 81 before: %08x vptr %08x props %08x" % (sony_word, c.r32(sony_word), c.r32(sony_word + 12)))
c.on(); page = c.page(); D = page + T.DATA_OFF
tail = bytes(c.uc.mem_read(page + 0x1824, 0x2000 - 0x1824)); print("free tail of their page all zero:", not any(tail), len(tail), "bytes")
assert (c.data("magic"), c.data("version"), c.data("state"), c.data("nslot"), c.data("ntile")) == (0x50544E46, 5, 1, 3, 3)
h = [page + 0x1A00]
def al(n): a = h[0]; h[0] = a + n + 3 & ~3; assert h[0] <= page + 0x2000, "tail full"; return a
def props(rows):
    arr = al(12 * len(rows) + 12); obj = al(8)
    for i, r in enumerate(rows + [(0x7FFFFFFF, 1, 0)]):
        for k, v in enumerate(r): c.w32(arr + 12 * i + 4 * k, v & 0xFFFFFFFF)
    c.w32(obj, arr); c.w32(obj + 4, len(rows) - 1); return obj
def node(kids, n, p):
    a = al(40)
    for i in range(10): c.w32(a + 4 * i, 0)
    for i, v in enumerate((c.data("base_vptr"), kids, n, p)): c.w32(a + 4 * i, v)
    return a
names = [e.split(":") for e in ("Exposure Strip", "Shows our strip", "Off", "Strip", "Strip+Mid", "Histogram")]
off_field = D + 4 * 20 + T.SLOT_SIZE * 4 + 4 * 17                     # nopt[4], then str_off[32]
used = [i for i in range(32) if struct.unpack("<H", c.uc.mem_read(off_field + 4 + 2 * i, 2))[0]]
print("strings used by them: 0 to %d of 32" % max(used)); first = max(used) + 1
sid = []
for i, (s,) in enumerate(names):
    a = al(len(s) + 1); c.uc.mem_write(a, s.encode() + b"\0"); sid.append(0x02FE0000 + first + i)
    c.uc.mem_write(off_field + 4 + 2 * (first + i), struct.pack("<H", a - page))
opts = []
for i in range(4):
    t = sid[2 + i]; opts.append(node(0, 0, props([(0, 0, t), (1, 0, 0x020CC000), (6, 0, t), (11, 1, 0), (12, 1, 1), (15, 1, i), (16, 1, i)])))
kids = al(16)
for i, o in enumerate(opts): c.w32(kids + 4 * i, o)
item = node(kids, 4, props([(0, 0, sid[0]), (6, 0, sid[1]), (11, 1, 2), (12, 1, 4), (14, 1, 0x7F3), (32, 1, 0)]))
print("guest data uses 0x%x of 0x600 bytes" % (h[0] - page - 0x1A00))
slot = D + 4 * 20 + T.SLOT_SIZE * 3
for i, v in enumerate((W, item, sony_word, c.r32(sony_word + 12), c.r32(sony_word))): c.w32(slot + 4 * i, v)
c.uc.mem_write(off_field + 3, b"\x04")                                # nopt[3]
c.w32(D + 4 * 8, 4); c.w32(D + 4 * 19, 4)                             # ntile, nslot last
w = c.open_fn(); print("movie: words written by their stub:", [(a - T.LIST) // 4 for a in T.write_addrs(w)], "| 81 is ours:", c.r32(W) == item)
others = [i for i in range(90) if c.r32(T.LIST + 4 * i) != all0[i]]; print("       list words that differ from Sony's:", others)
get, sett = T.F_GET_G, T.F_SET_G                                      # the harness' stand-in for the owner's two functions
print("       grey while its mod is OFF:", c.mgr(0x24, 0x7F3, obj=T.MGR4 if c.r32(T.MGR4) else T.MGR))
mb = c.hub() + 0x100; c.w32(mb + 8 + 24 + 4, sett | 1); c.w32(mb + 8 + 24, get | 1)
print("       grey while its mod is ON: ", c.mgr(0x24, 0x7F3, obj=T.MGR4 if c.r32(T.MGR4) else T.MGR))
c.movie = False; c.open_fn(); print("photo: list as Sony's:", [i for i in range(90) if c.r32(T.LIST + 4 * i) != all0[i]] == [])
c.movie = True; c.open_fn(); print("movie again: 81 is ours:", c.r32(W) == item)
c.off(); print("their OFF: list as Sony's:", [i for i in range(90) if c.r32(T.LIST + 4 * i) != all0[i]] == [])
c.on(); print("their ON again: nslot", c.data("nslot"), "ntile", c.data("ntile"), "-> the guest is gone until its mod adds it again")
