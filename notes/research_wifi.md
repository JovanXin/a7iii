# Wi-Fi photo sync: what I found (24 Dec 2026, helper "wifi")

Kinds of proof: [static] = read in the 4.04 files, [host] = test on this Mac over 127.0.0.1,
[sim] = the built mod run on the real 4.04 libraries in Unicorn, [cam] = virtual camera.
Nothing here has run on the real camera, and no radio has been tested anywhere.

## Sony's own Wi-Fi on 4.04 [static]
- Chip BCM4339 on SDIO. Load order: wlanIrq, compat, cfg80211, mmc_core, mmcioWrapper, bcmdhd.
- Sony chooses the radio file itself (`get_bcmdhd_insmod_args`, `loadWlanHostDrivers_bcm4339`):
  Backup 0x00A50006 = pattern (1 byte, at most 15), Backup 0x01071563 = power (1 = high).
  High: /usr/share/network/nvram/high/bcm4339_H_NN.txt, else .../low/bcm4339_L_NN.txt.
  Firmware /usr/wlan/bcm/bcm4339.bin. Patterns 1-15 differ by regrev 75-89.
  Preset in the virtual camera (US): pattern 10, power 0 (low).
- The original mod always loads high/bcm4339_H_14.txt. That is NOT what Sony loads on such a body,
  so ours reads both Backup values and loads exactly Sony's file.
- Access point channels (`NsMiscGetGOBandFromBackup`, `NsMiscGetGOFreqFromBackup`,
  `NsMiscRandomSelectFreq` in libNetService): 0x013E0022 = [band 1 = 2.4 GHz / 2 = 5 GHz, channel];
  2.4 GHz lists 0x013E002C-2E and 0x013E002F-31; 5 GHz flags (1 = allowed) 0x013E003A-42 and
  0x013E0043-4B for 36,40,44,48,149,153,157,161,165. US preset: band 1, channel 6; 1/6/11;
  36-48 not allowed. The original's channel 36 therefore contradicts Sony's table.
- Sony's access point address: 192.168.122.1.
- Power pin: ioctl 0xC0104702 on /dev/gpio {0, group, bit, mode}, group 9 bit 18, mode 9 on, 0x11 off;
  100 ms after the last off, 3 ms before and 150 ms after on.
- BusyBox 1.34.1 has udhcpc and udhcpd (no links, so `/bin/busybox udhcpc`). It has no wget, nc, httpd.
- No wpa_cli. wpa_supplicant v2.1-devel. Bluetooth on also uses /tmp_bt (4 MiB tmpfs).

## The original (ext/prism/mods/wifisync, MIT) on the A7 III
- Library fingerprints, six Fsys entries, the capture site and the im.elf sleep section all fit 4.04 [static].
- One thread, one connection at a time; ISP and Bluetooth parts are for other bodies; fixed nvram file and channel 36.

## Design of ours
- See dev/src/wifi_sync/README.md once written.

## Stand 24 Dec, 19:10 (kept as I go)
- `dev/src/wifi_sync/ws_core.c/.h` (photo server), `ws_page.html` (gallery): done. Checked on this Mac over 127.0.0.1:
  `test_core_host.py` 258 checks (lists, previews also with files Sony's firmware wrote in the virtual camera, parts, checksums, ZIP,
  same name with another photo, card out/in, second card, busy camera, PIN and lock, 400 rubbish requests, 60 broken photos, 3,000 and
  12,000 photos), `test_page.py` 26 checks in a hidden Chrome at phone and desktop size.
- Bug found by the browser test and fixed: "Save all new" asked for nothing when the list began with number 0.
- Apple's address checker hangs before main() on this macOS; the tests use guard pages around all buffers and trapping checks instead.
- Port 8765 on this Mac belongs to the pipeline hub: tests use free ports.
- File library 4.04 (`libInfraFsys.so`, static reading): Seek 0x18eec, GetMountDrives 0x17dd0, GetDriveLetter 0x182e4, drive table +0xa99b8
  (record +0x0B letter, +0x954 device name). FindFirst fills name pointer, 64-bit size, FAT date/time, attribute.
- 19:15: `tools/wifi/sync-photos.sh` + `sync_photos.py` done; `test_sync_photos.py` 100 checks over 127.0.0.1 (cut connections, kill -9, server
  restart, damaged piece, camera busy 7 s on one connection, PIN, same name with other content, same photo on both cards, really full disk
  image (HFS+), exFAT without links, 3,000 files stopped and resumed, strange names from a dishonest server refused).
- 19:30: camera part `dev/src/wifi_sync/wifi_sync.c` + trampoline + build script done; `test_wifi_sync_unicorn.py` [sim] 26,311 checks:
  one changed byte in any of 24 functions of Sony's or in im.elf's sleep code = ERR and nothing touched; Sony's driver order and radio file;
  saved network, own network, fallback when the network is missing or goes away; sleep at 9 moments of starting up (driver gone before
  Linux sleeps, at most 3.5 s) and waking; a driver that will not unload; OFF during a transfer; recording / photo / writing = no card
  access; every option; passwords in no log, on no command line, wiped at OFF.
- Correction: MprMonCtrl::ConPutWriteStill is in libmpr.so +0x857074 = 0x07e46074 in our reference layout (the 0x0799b074 of the original's
  profile belongs to another base). Checked against the symbol table and the 12 stock bytes.
- Status word of what lies over the live view: viewUnified2 +0xa85dd4 (as Frame Lab, Focus Lab). Recording: camera path 9 (PA 0x04339e28).
- Hub place 6 is used by this mod.
- 19:40: all settings now work while the mod is ON (Network restarts the Wi-Fi); page and Mac tool start their list anew when the camera's
  list number (gen) changes. Tests: server 262, page 28 (hidden Chrome), Mac tool 104, camera part 33,909 [sim], the last ones also with the
  machine code of both loaders (22 Dec pack and loader_big): ON, OFF, ERR on the MODS page.
- Recipe Lab ON puts the loader's jump `df f8 04 f0 00 bf 00 bf <address>` in front of EventManager::push (0x06b23f88). A mod that compares
  the first bytes of that function must allow exactly this. The pack file of Recipe Lab has 0xf004f8df there; Frame Lab's source (changed
  20:05 by its owner) accepts the same value now.
- /bin/busybox on the camera is 1.34.1 with udhcpc, ash/sh, ifconfig, sleep; options -f -i -t -T -A -s -x exist [static, its own usage text].
- 20:10, virtual camera (real 4.04 software, no radio chip), `test_in_camera.py`, build 40,920 bytes:
  - test mode over 127.0.0.1: ON, page, wrong PIN refused, photo from the memory card identical to the card's image (819,200 bytes), UDP finder,
    half press, a photo taken during a running transfer (server pauses, the transfer still arrives whole, the new photo appears by itself and is
    identical), every option with Sony's menu keys, box not over menu and playback, OFF in the middle of a transfer (2.6 s with the menu; the other
    side got a broken-off file, 720,896 of 819,200 bytes; no program, file or open port left).
  - without test mode: wlanIrq, compat, cfg80211 and mmc_core load into the real kernel, mmcioWrapper answers -1 (reason: see below); the mod takes
    everything back in 19 ms, says WI-FI DID NOT START, the camera takes photos as before.
  - Sony's wpa_supplicant 2.1-devel reads both settings files that the mod writes (umlauts, spaces; it prints the password as [REMOVED]); dhcpd 4.3.6
    accepts the mod's dhcpd.conf (-t); udhcpc 1.34.1 sends its request through the real kernel's raw sockets; the DHCP script runs in the camera's sh.
  - The camera's Linux does not mount the memory card: Sony's own file functions are the only way to it. `lo` is down by default.
- Bug found there and fixed: after the last byte the server waited 15 s for the confirmations and then forgot to count the photo as sent, also when a slow
  connection was still moving. Now it gives up only when the number of unconfirmed bytes stands still (new server test; it fails with the old rule).
- A snapshot taken while the card is being read cannot be loaded again in this emulator ("Missing section footer for sd-card").
- 20:14, final build 40,920 bytes, sha256 f218cac67429834ed4f48a257f9db2b3d9496ef24c3faaef2840bc0b1309f69f. In the virtual camera this very file ran
  ON, page, PIN, list and OFF in the middle of a transfer (twice). Photo during a transfer, settings, menu/playback and the start without test mode ran
  with the build before it (41,136 bytes; only the waiting rule for slow connections in ws_core.c is different).
- After OFF nothing differed in the code of Sony's libraries, nor in the camera core's tables that mods use. 91 pages of camera-core variables and
  4 words of libObj data (counters, one heap pointer) differed; not compared with a run without the mod.
- NOT done: 5 minutes ON in the virtual camera (longest session, switching on included: 155 s of camera time, no fault), sleep in the virtual camera (simulation only),
  WIFISYNC.TXT read through Sony's file functions (simulation only; photos are read through the same functions in the virtual camera).
- Tests: server 272, page 28, Mac tool 104, camera part 33,909 checks.
- mmcioWrapper's -1 in the virtual camera is explained since 24 Dec, evening: the kernel log says `mmcio_mount failed!`, there is no chip in the virtual camera. Its init (disassembled) returns -1 for every failure and prints one kernel line that
  names the step: "select_chanel failed!" (setting 0x013e000c; ruled out: the virtual camera's Backup.bin has 02 = channel 2, valid),
  "disable_media_access_led failed!", "mmcio_mount failed!", "mmcio_driver_init failed!", "mmcio_request_irq failed", "mmc_add_host failed !",
  "kmalloc failed!". A missing chip fits mount or driver_init, but nobody has read the line. Next camera run: `test_in_camera.py CAMERA radio`, then read
  the kernel log before the camera is given back. If it is another step, the mod may be doing something wrong that would also stop it on the real camera.
