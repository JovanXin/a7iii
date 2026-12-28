#!/bin/bash
# Builds the pinned QEMU with the camera boards, entirely inside the scratch folder.
set -euo pipefail
SP=/Users/jovanxin/a7iii-lab
export A6400_QEMU_DIR="$SP/qemu" GIT_TERMINAL_PROMPT=0
export PATH="$SP/re_venv/bin:$PATH"
step() { echo "### $(date +%H:%M:%S) $*  (free: $(df -h /private/tmp | awk 'END{print $4}'))"; }
step pkgconf
"$SP/re_venv/bin/python" -m pkgconf --version >/dev/null 2>&1 || uv pip install -q --python "$SP/re_venv/bin/python" pkgconf
step setup
bash "$SP/ext/bionz_alex/emulators/qemu-a6400/setup-qemu.sh"
cd "$SP/qemu/build"
export PKG_CONFIG="$SP/re_venv/bin/pkgconf"
export PKG_CONFIG_PATH=/opt/homebrew/lib/pkgconfig:/opt/homebrew/share/pkgconfig:/opt/homebrew/opt/pcre2/lib/pkgconfig:/opt/homebrew/opt/gettext/lib/pkgconfig
step configure
../configure --python="$SP/re_venv/bin/python" --target-list=arm-softmmu --disable-werror --disable-docs --disable-debug-info \
  --disable-sdl --disable-cocoa --disable-gtk --disable-slirp --disable-guest-agent --disable-curl --disable-libssh \
  --disable-gnutls --disable-nettle --disable-gcrypt --disable-capstone --disable-opengl --disable-virglrenderer \
  --disable-vde --disable-libusb --disable-usb-redir --disable-spice --disable-vnc --disable-hvf
step compile
nice -n 10 ninja -j4 qemu-system-arm qemu-img qemu-io
step done
ls -la qemu-system-arm qemu-img
./qemu-system-arm -M help | grep sony-
