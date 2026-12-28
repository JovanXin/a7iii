# A7 Monitor (Mac)

Connects a Sony A7 III to the monitor page in a window; phones and tablets in the same network can open the page too.
The camera is not changed. The page/server interface is `../LINK.md`.

    ./build.sh                 # builds "build/A7 Monitor.app" (copies ../page/monitor.html when it exists)
    python3 test_app.py        # all tests without a camera, under a minute (groups: server pin usb wifi mod)
    open "build/A7 Monitor.app"

## First try
- **USB:** camera MENU, 5th tab (Setup), USB Connection: PC Remote. If greyed out: MENU, Network tab, Ctrl w/ Smartphone: Off.
  Plug in, switch on, pick Connection, USB cable.
- **Camera's Wi-Fi:** MENU, Network tab, Ctrl w/ Smartphone: On. On the Mac join DIRECT-xxxx:ILCE-7M3 with the password the
  camera shows. Pick Connection, Camera's Wi-Fi. Allow "local network" if macOS asks.
- **Phones:** Phones menu, Allow Phones and Tablets; open the address (or scan the QR code) and type the PIN.
- Photos taken over USB are saved to `~/Pictures/A7 Monitor`.

## Headless (tests)
    "build/A7 Monitor.app/Contents/MacOS/A7 Monitor" --headless --port 0 --link demo|fake-usb|wifi=http://127.0.0.1:PORT|mod=HOST:UDPPORT
Also `--lan`, `--pin-for-all`, `--lock-seconds N`, `--snapshot out.png`. It prints `PORT n PIN p`; closing stdin quits.

## Not proven on a real camera
USB and Wi-Fi are tested only against pretend cameras. Button codes (record, shutter, half press, focus) and the names of
white balance, focus mode, drive and exposure mode codes come from references, not from an A7 III.

## Protocol sources
`ext/prism` (MIT, (c) 2026 ivica00) and libgphoto2's public descriptions.
