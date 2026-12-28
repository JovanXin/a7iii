#!/usr/bin/env python3
"""The finished page served by the finished Mac app, opened in a hidden Chrome: python3 mac_page.py [demo|fake-usb]"""
import os, pathlib, subprocess, sys, tempfile
H = pathlib.Path(__file__).resolve().parent; bad = 0
for link in sys.argv[1:] or ["demo", "fake-usb"]:
    a = subprocess.Popen([str(H.parent / "mac/build/A7 Monitor.app/Contents/MacOS/A7 Monitor"), "--headless", "--port", "0", "--link", link], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    line = a.stdout.readline().split(); T = tempfile.mkdtemp(prefix="macpage")
    r = subprocess.run(["node", str(H / "chrome_side.mjs"), "http://127.0.0.1:" + line[1], T, f"{T}/{link}.png"], capture_output=True, text=True, timeout=70)
    print("====", link); print(r.stdout + r.stderr[-400:]); print("picture:", f"{T}/{link}.png"); bad |= r.returncode
    a.stdin.close(); a.wait(6)
sys.exit(bad)
