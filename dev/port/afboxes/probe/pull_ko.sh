#!/bin/zsh
# the USB still image driver (and the module list) out of Sony's updater -> ko/
cd ${0:a:h}; mkdir -p mnt; trap 'hdiutil detach -quiet "$PWD/mnt"; rmdir mnt' EXIT
hdiutil attach -quiet -readonly -nobrowse -noverify -mountpoint "$PWD/mnt" ~/Downloads/Update_ILCE7M3V404.dmg
/usr/bin/time -l nice -n 10 /Users/jovanxin/a7iii-lab/re_venv/bin/python -W ignore -I pull_ko.py /Users/jovanxin/a7iii-lab/ext/fwtool mnt/SystemSoftwareUpdater.app/Contents/Resources/FirmwareData_ILCE7M3V404.dat "$PWD/ko" 'usbg_stillimage.*\.ko$' 'sicd.*\.ko$' 2>&1 | grep -vE "page|swaps|block|messages|signals|context|instructions|cycles"
