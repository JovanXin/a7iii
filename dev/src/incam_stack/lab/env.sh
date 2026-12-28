export L=/Users/jovanxin/a7iii-lab S=/private/tmp/claude-501/s/658422414494/scratchpad/incam
export BIONZ_ROOT=$L/ext/bionz_alex MLV2_ROOT=$L/ext/prism/tools/native_camera/mlv2 FW_LIB=$L/fw404/lib
export PY=$L/re_venv/bin/python T=$L/tools
E() { $PY -u $T/emu.py -r incam "$@" }
dis() { (cd $L/fw404; $PY $T/re.py ${LIB:-lib/libObj.so} dis $1 $2 | cut -c1-${W:-150}) }
core() { $PY - "$@" <<'PY'
import subprocess,struct,sys
def rd(pa,n):
    o=subprocess.run(["/Users/jovanxin/a7iii-lab/re_venv/bin/python","-u","/Users/jovanxin/a7iii-lab/tools/emu.py","-r","incam","mem",hex(pa),str(n)],capture_output=True,text=True).stdout.split()
    return bytes.fromhex("".join(x for x in o if len(x)==8))
B=0x045ff774; b=rd(B+0x70,0x1e0); w=lambda o:struct.unpack_from("<I",b,o-0x70)[0]
print("core: cap_mode %#x  burst_max %d  drive_speed %d  stop_en %d  file_format %d  motion_shot %d  derived(+1e4) %#x  ISO %#x min %#x max %#x  MSNR_level %d"%(w(0x88),w(0x78),w(0x80),w(0x8c),w(0x70),w(0xcc),w(0x1e4),w(0x228),w(0x22c),w(0x230),w(0x23c)))
PY
}
