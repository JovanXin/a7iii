"""Lay out just the parts of Sony's official 4.04 updater that the emulator input builder reads.
usage: fw_tree.py FWTOOL_DIR FIRMWARE.dat OUTDIR   (the .dat is only read)"""
import sys, os, shutil, tarfile, stat
sys.path.insert(0, sys.argv[1])
from fwtool.sony import dat, fdat
from fwtool import archive
from fwtool.archive import ext2, fat, cramfs
src, out = sys.argv[2], sys.argv[3]
os.makedirs(out)
fd = os.path.join(out, "fw.fdat")
def put(path, f):
    dst = os.path.realpath(os.path.join(out, path.lstrip("/")))
    assert dst.startswith(os.path.realpath(out) + os.sep), path
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "xb") as o:
        shutil.copyfileobj(f, o, 1 << 20)
    return dst
WANT_TREE = ("0100_config/", "0110_backup/", "0300_partconf/", "0800_appli/setting/", "0800_appli/lens/", "0800_appli/tmp/")
WANT_IMG = tuple("0700_part_image/dev/nflasha%d" % n for n in (3, 5, 7, 15))
SYS = {"vmlinux.bin", "initrd.img", "av-cam.bin", "sabin/idt_cam.bin"}
with open(src, "rb") as f:
    name, data = fdat.decryptFdat(dat.readDat(f).firmwareData)
    with open(fd, "wb") as o:
        shutil.copyfileobj(data, o, 1 << 20)
try:
    with open(fd, "rb") as f:
        c = fdat.readFdat(f); c.firmware.seek(0)
        t = tarfile.open(fileobj=c.firmware, mode="r:")
        n = 0
        for m in t.getmembers():
            p = m.name.lstrip("./")
            if m.isfile() and (p.startswith(WANT_TREE) or p in WANT_IMG):
                d = put(p, t.extractfile(m)); n += 1
                os.utime(d, (m.mtime, m.mtime))
                if p in WANT_IMG: print(m.size, p)
        print("model %#x version %s, %d files" % (c.model, c.version, n))
finally:
    os.unlink(fd)
img = os.path.join(out, "0700_part_image/dev/nflasha3")
with open(img, "rb") as f:
    for mod, test, read in (("ext2", ext2.isExt2, ext2.readExt2), ("fat", fat.isFat, fat.readFat), ("cramfs", cramfs.isCramfs, cramfs.readCramfs)):
        f.seek(0)
        if test(f):
            print("nflasha3 is", mod); f.seek(0)
            for u in read(f):
                p = u.path.lstrip("/")
                if stat.S_ISREG(u.mode) and p in SYS:
                    u.contents.seek(0); put("0700_part_image/dev/nflasha3_unpacked/" + p, u.contents); print(u.size, p)
            break
for d, _, _ in os.walk(out, topdown=False):                 # fixed folder dates, so the boot disk always gets the same hash
    os.utime(d, (1767225600, 1767225600))
