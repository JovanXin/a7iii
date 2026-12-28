#!/bin/zsh
# fw_unpack.sh : Sony's 4.04 updater (only read, mounted read-only, ejected at the end) -> fw404/ and emu/data/. About 1 minute.
set -e
L=${LAB:-/Users/jovanxin/a7iii-lab}; export LAB=$L; PY=$L/re_venv/bin/python; cd $L; mkdir -p fw/out fw/mnt fw404/lib fw404/lib2 logs
DMG=~/Downloads/Update_ILCE7M3V404.dmg; DAT=fw/mnt/SystemSoftwareUpdater.app/Contents/Resources/FirmwareData_ILCE7M3V404.dat
TRAPEXIT() { hdiutil detach -quiet $L/fw/mnt 2>/dev/null; rm -f $L/fw/out/fw.fdat; }
hdiutil attach -quiet -readonly -nobrowse -noverify -mountpoint $L/fw/mnt $DMG
# 1. the libraries and the camera core
$PY -W ignore -I tools/fw_list.py ext/fwtool $DAT fw/out > fw/members.txt
$PY -W ignore -I tools/fw_pull.py ext/fwtool fw/out/fw.fdat nflasha15 fw404/lib '^/bin/im\.elf$' '^/lib/(libObj|libSysDef|libmpr|libBizFw|libBizFw2|libmprctrl|CautionConfig|CautionRsrcConfig|viewUnified[2-8])\.so$' >/dev/null
$PY -W ignore -I tools/fw_pull.py ext/fwtool fw/out/fw.fdat nflasha15 fw404/lib2 '/lib/libMWF\.so$' '/lib/libosal_uipc\.so$' '/lib/libosal_utm\.so$' >/dev/null
$PY -W ignore -I tools/fw_pull_any.py ext/fwtool fw/out/fw.fdat fw404 '/av-cam\.bin$' >/dev/null
rm -f fw/out/fw.fdat
# 2. the boot disk of the virtual camera
rm -rf fw/up emu/data; $PY -W ignore -I tools/fw_tree.py ext/fwtool $DAT $L/fw/up
export PATH=/opt/homebrew/opt/dosfstools/sbin:/opt/homebrew/bin:$L/re_venv/bin:$PATH
( cd ext/bionz_alex && nice -n 5 $PY -m tools.research.qemu_packaged_inputs --body ilce_7m3 $L/fw/up $L/emu/data > $L/logs/packaged_inputs.log 2>&1 )
rm -rf fw/up; $PY tools/sparsify.py emu/data/emmc.img
shasum -a 256 -c --quiet tools/firmware.sha256 && echo "all $(wc -l < tools/firmware.sha256 | tr -d ' ') firmware files as expected"
# 3. lists made from them
cd fw404; $PY $L/tools/plt.py lib/libObj.so libObj_plt.json; $PY $L/tools/symtab.py; $PY $L/tools/names.py grep . > names.txt; $PY $L/tools/values.py
git -C $L/ext/bionz_alex show HEAD:docs/avcam-map-a7m3/shards/S1B_liro_ipc_commands.json > S1B.json
for l in libObj libSysDef viewUnified2 viewUnified4 libmpr libBizFw CautionConfig; do strings -n 5 lib/$l.so > $l.so.str; done; strings -n 5 av-cam.bin > av-cam.bin.str
echo FIRMWARE_DONE
