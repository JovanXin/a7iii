#!/usr/bin/env python3
"""Wi-Fi Sync in the virtual camera (firmware 4.04, no radio): the page over the camera's own 127.0.0.1.
  test_in_camera.py CAMERA [PART...]     parts: tools on photo options over off radio sony soak (all in this order without one)
CAMERA was started by tools/cam.sh with a pack that contains the mod, and tools/mkcard.py has made its snapshots."""
import pathlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zlib

HERE = pathlib.Path(__file__).resolve().parent
LAB = HERE.parents[2]
sys.path.insert(0, str(LAB / "tools"))
CAM = sys.argv[1]
PARTS = sys.argv[2:] or ["tools", "on", "photo", "options", "over", "off", "radio", "sony", "soak"]
sys.argv = sys.argv[:1]
from soak import Cam  # noqa: E402

MOD, PICS = "Wi-Fi Sync", LAB / "emu" / CAM / "pics"
PICS.mkdir(exist_ok=True)
RADIO = pathlib.Path(os.environ.get("RADIO_FILES", "/nonexistent"))
c = Cam(CAM, "wifi", quiet=True)
key = ""


def room():
    """The virtual cameras share one disk that must keep 5,000 MB free, as for tools/heavy.sh."""
    mb = shutil.disk_usage(LAB).free >> 20
    if mb < 5_000:
        print(f"STOP: only {mb} MB free on the disk", flush=True)
        raise SystemExit(3)
    return mb


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def ok(what, cond, more=""):
    say("ok  " if cond else "BAD ", what, "" if cond else more)
    if not cond:
        c.pic(str(PICS / "bad.png"))
        raise SystemExit(1)


def get(*a, t=60, to=""):
    """(status line, bytes, crc, text)"""
    o = c.sh((f"TO={to} " if to else "") + "/tmp_bt/camget " + " ".join(f"'{x}'" for x in a), t)
    m = re.search(r"HTTP/1.1 (\d+)[^|]*\| (\d+) bytes ([0-9a-f]{8}) \S+ s ([A-Z]* ?)\| (.*)", o)
    return (int(m[1]), int(m[2]), m[3], m[5].strip(), m[4].strip()) if m else (0, 0, "", o.strip(), "")


def state():
    r = get("get", "/api/state", key)
    return json.loads(r[3]) if r[0] == 200 else {"error": r}


def until(what, f, secs=40):
    end = c.gt() + secs
    while c.gt() < end:
        v = f()
        if v:
            return v
        c.wait(1)
    ok(what, False, f"not within {secs} s: {f()} {c.logs().get('wifi_sync.log', '')[-300:]}")


def prepare(tag):
    global key
    key = ""
    c.load(tag)
    c.wait(2)
    client = HERE / "build/camget"
    if not client.exists():
        subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "arm-linux-musleabi", "-mcpu=cortex_a5", "-static", "-Os", "-s", "-o", client, HERE / "test_cam_client.c"], check=True)
    c.e.put(str(client), "/tmp_bt/camget")
    c.e.put(str(HERE / "build/WiFiSync.mod"), "/tmp_bt/mods/WiFiSync.mod")     # the loader reads it again at every ON
    c.sh("chmod 755 /tmp_bt/camget; mkdir -p /tmp_bt/wifisync; echo 1 > /tmp_bt/wifisync/only_local; /bin/busybox ifconfig lo 127.0.0.1 up", 20)


def on():
    global key
    r, log = c.switch(MOD, True)
    ok("ON", r["enabled"] and not r["invalid"], str(r) + str(log))
    raw = (HERE / "build/WiFiSync.mod").read_bytes()
    n, = struct.unpack_from("<I", raw, 44)
    here = c.vread(r["addr"] & ~4095, (n >> 12) + 2)[0].tobytes()[r["addr"] & 4095:][:n]
    other = sum(here[i:i + 4] != raw[108 + i:112 + i] for i in range(0, n, 4))
    ok(f"it is this build ({len(raw)} bytes, {other} relocated words differ)", r["size"] == n and other <= 30, f"{r['size']} {n} {other}")
    until("the page is open", lambda: "up 6" in c.logs().get("wifi_sync.log", ""))
    ok("page", get("get", "/")[0] == 200)
    return r


def pin():
    """The PIN as the user reads it: from the mod's memory (the box draws the same text)."""
    r = c.mods()[MOD]
    b = c.vread(r["addr"] & ~4095, (r["size"] + 20480 >> 12) + 2)[0].tobytes()      # the program and what it keeps behind it
    m = re.search(rb"127\.0\.0\.1:8765  PIN (\d{4,8})\0", b)
    return m[1].decode() if m else ""


def login():
    global key
    p = until("the box shows a PIN", pin)
    ok("wrong PIN refused", get("post", "/api/login", "pin=00000000")[0] == 403)
    r = get("post", "/api/login", "pin=" + p)
    ok("PIN taken", r[0] == 200, str(r))
    key = json.loads(r[3])["key"]
    ok("without it nothing", get("get", "/api/list?from=0")[0] == 401)


def photos():
    j = json.loads(get("get", "/api/list?from=0", key)[3])
    return {f"{n}.{'JPG' if k == 0 else 'ARW'}": (f"{i}-{w:x}-{z:x}", z) for i, d, n, k, z, w, v in j["items"]}


def compare(name, item):
    r = get("get", "/api/file/" + item[0], key, t=120)
    ok(f"{name}: {item[1]} bytes arrive", r[0] == 200 and r[1] == item[1], str(r))
    q = json.loads(get("get", "/api/crc/" + item[0], key)[3])
    ok("the server's checksum is that of the bytes", q["crc"] == r[2], str(q) + r[2])
    mine = card_files()[name]
    ok("exactly what is on the card", (len(mine), f"{zlib.crc32(mine):08x}") == (r[1], r[2]), f"{len(mine)} {zlib.crc32(mine):08x} {r}")


def card_files():
    """The photos on the memory card, read from the card's image on the Mac (the camera's Linux does not show the card)."""
    out = PICS / "card"
    shutil.rmtree(out, ignore_errors=True)
    subprocess.run([sys.executable, LAB / "t/soak/cardread.py", LAB / f"t/soak/card_{CAM}.qcow2", out], check=True, capture_output=True)
    d = {p.name: p.read_bytes() for p in out.rglob("DSC*")}
    shutil.rmtree(out, ignore_errors=True)
    return d


def part_tools():
    prepare("card2_after")
    for x in ("/bin/busybox sh -c 'echo SH_WORKS'", "/bin/busybox udhcpc --help 2>&1 | /bin/busybox tail -n 12",
              "/usr/bin/wpa_supplicant -v 2>&1 | /bin/busybox tail -n 3", "/usr/sbin/dhcpd --version 2>&1 | /bin/busybox tail -n 3", "/bin/busybox grep -E 'mmc|ms_|nflash' /proc/mounts",
              "ls /usr/kmod | /bin/busybox tail -n 60", "/bin/busybox cat /proc/modules | /bin/busybox tail -n 20"):
        say(x[:60], "->", c.sh(x, 25).strip()[:1500])
    # the files that the mod writes for Sony's programs (from a simulated run, invented names), read by the real programs; there is no radio here
    if len(list(RADIO.glob("*"))) == 4:
        c.sh("mkdir -p /tmp_bt/t", 20)
        for f in RADIO.glob("*"):
            c.e.put(str(f), "/tmp_bt/t/" + f.name)
        for x in ("/usr/bin/wpa_supplicant -Dnl80211 -iwlan0 -c/tmp_bt/t/wpa_saved.conf -dd 2>&1 | /bin/busybox tail -n 40",
                  "/usr/bin/wpa_supplicant -Dnl80211 -iwlan0 -c/tmp_bt/t/wpa_own.conf -dd 2>&1 | /bin/busybox tail -n 40",
                  ": > /tmp_bt/t/leases; /usr/sbin/dhcpd -t -cf /tmp_bt/t/dhcpd.conf -lf /tmp_bt/t/leases 2>&1 | /bin/busybox tail -n 12; echo rc=$?",
                  "/bin/busybox timeout 8 /bin/busybox udhcpc -f -ilo -t1 -T1 -A1 -n -s/bin/true 2>&1 | /bin/busybox tail -n 8",
                  "chmod 700 /tmp_bt/t/dhcp.sh; interface=lo ip=127.0.0.1 subnet=255.0.0.0 /tmp_bt/t/dhcp.sh bound; echo rc=$?; /bin/busybox ifconfig lo | /bin/busybox tail -n 3"):
            say(x[:90], "->", c.sh(x, 40).strip()[:2600])


def part_on():
    prepare("card2_after")
    on()
    login()
    s = until("the photo is found", lambda: (lambda s: s if s.get("total") else None)(state()))
    say("state", s)
    p = photos()
    say("photos", p)
    for n, i in p.items():
        compare(n, i)
    c.live()
    c.wait(1)
    c.pic(str(PICS / "1_live.png"))
    say(c.sh("/tmp_bt/camget find; /bin/busybox grep -l '10000[0]' /proc/[0-9]*/cmdline; cat /tmp_bt/mods/wifi_sync.log; ls -la /tmp_bt/wifisync", 25).strip())
    say("faults:", c.health())


def again():
    """The mod is ON and the PIN given (no snapshot: one that is taken while the card is read cannot be loaded again)."""
    if key:
        return
    prepare("card2_after")
    on()
    login()
    until("the photo is found", lambda: state().get("total"))


def part_photo():
    """Half press and a photo while a transfer runs"""
    again()
    old = photos()
    name, item = sorted(old.items())[0]
    c.live()
    c.key("s", 500, 1.0)
    ok("half press: still there", state().get("total") == len(old))
    c.sh(f"(/tmp_bt/camget slow /api/file/{item[0]} {key} 300 > /tmp_bt/slow.txt 2>&1 &)", 20)
    c.key("s+spc", 400, 0.1)
    busy = 0
    for _ in range(12):
        busy |= state().get("busy", 0)
        if state().get("total", 0) > len(old):
            break
        c.wait(1)
    until("the new photo appears by itself", lambda: state().get("total", 0) > len(old), 90)
    say("the server paused while the photo was taken and written:", bool(busy))
    p = photos()
    for n in sorted(set(p) - set(old)):
        compare(n, p[n])
    until("the slow transfer ends", lambda: "bytes" in c.sh("cat /tmp_bt/slow.txt", 20), 400)
    r = c.sh("cat /tmp_bt/slow.txt", 20)
    q = json.loads(get("get", "/api/crc/" + item[0], key)[3])
    ok("the slow transfer arrived whole although a photo was taken in the middle", q["crc"] in r and f"{item[1]} bytes" in r, r[:200] + str(q))
    c.live()
    c.pic(str(PICS / "2_after_photo.png"))
    ok("no faults", not c.health(), str(c.health()))


def part_options():
    again()
    items = c.mods()[MOD]["items"]
    say([(i["label"], i["opts"]) for i in items])
    for i, it in enumerate(items):
        for v in [*range(1, len(it["opts"])), 0]:
            r, log = c.option(MOD, i, v)
            ok(f"{it['label']}: {it['opts'][v]}", r["vals"][i] == v and r["enabled"] and not r["invalid"], str(r))
            s = state()
            ok("the page knows it", s.get("send") == (v if i == 1 else 0) and s.get("which") == (v if i == 2 else 0), str(s))
            if i == 4:
                c.live()
                c.wait(2)
                c.pic(str(PICS / f"3_box_{v}.png"))
    c.to_mod(MOD)
    c.enter(MOD)
    c.pic(str(PICS / "3_page.png"))
    ok("no faults", not c.health(), str(c.health()))


def part_over():
    again()
    r, _ = c.option(MOD, 4, 1)                                        # box always
    c.live()
    c.wait(2)
    c.pic(str(PICS / "4_live.png"))
    c.open_menu()
    c.pic(str(PICS / "4_menu.png"))
    c.live()
    c.key("p", 200, 2.5)
    c.pic(str(PICS / "4_playback.png"))
    c.live()
    c.wait(2)
    c.pic(str(PICS / "4_live_again.png"))
    ok("no faults", not c.health(), str(c.health()))


def part_off():
    global key
    prepare("card2_after")
    c.ref_learn()
    table = [c.u32(x) for x in (0x151E8, 0x151D0)]
    threads = c.threads()
    on()
    ok("im.elf's table points to the mod", [c.u32(x) for x in (0x151E8, 0x151D0)] != table)
    login()
    until("the photo is found", lambda: state().get("total"))
    n, item = sorted(photos().items())[0]
    c.sh(f"(/tmp_bt/camget slow /api/file/{item[0]} {key} 300 > /tmp_bt/slow.txt 2>&1 &)", 20)
    until("a transfer runs", lambda: state().get("left", 9) >= 0)
    t = c.gt()
    r, log = c.switch(MOD, False)
    ok(f"OFF in the middle of a transfer ({c.gt() - t:.1f} s with the menu)", not r["enabled"] and not r["invalid"], str(r))
    c.wait(1)
    ok("nobody answers any more", get("get", "/")[0] == 0)
    o = c.sh("/bin/busybox grep -l '10000[0]' /proc/[0-9]*/cmdline 2>/dev/null; ls /tmp_bt/wifisync", 20)
    ok("no program, no files left", o.split() == ["only_local"], o)
    ok("im.elf's table is as before", [c.u32(x) for x in (0x151E8, 0x151D0)] == table)
    ok("no thread left", c.threads() <= threads, f"{threads} {c.threads()}")
    c.live()
    c.wait(2)
    c.pic(str(PICS / "5_off.png"))
    say("different from before the mod:", c.stock(used=[MOD]) or "nothing")
    until("the slow client has emptied its own buffer", lambda: "bytes" in c.sh("cat /tmp_bt/slow.txt", 20), 200)
    r = re.search(r"(\d+) bytes", c.sh("cat /tmp_bt/slow.txt", 20))
    ok(f"the other side got a broken-off file: {r[1]} of {item[1]} bytes", 0 < int(r[1]) < item[1])
    key = ""
    say(c.logs()["wifi_sync.log"])
    ok("no faults", not c.health(), str(c.health()))


def part_radio():
    """Without the test mode: Sony's drivers and programs on the camera's own kernel, but no radio chip behind them. The mod must notice, take
    everything back, say so on the screen, and the camera must stay usable."""
    global key
    prepare("card2_after")
    c.sh("/bin/busybox rm /tmp_bt/wifisync/only_local", 20)
    before = sorted(x.split()[0] for x in c.sh("cat /proc/modules", 20).splitlines() if x.strip())
    r, log = c.switch(MOD, True)
    ok("ON", r["enabled"] and not r["invalid"], str(r))
    seen = set()

    def ended():
        seen.update(x.split()[0] for x in c.sh("cat /proc/modules", 20).splitlines() if x.strip())
        return "failed" in c.logs().get("wifi_sync.log", "")

    until("it gives up", ended, 150)
    say("drivers that were loaded meanwhile:", sorted(seen - set(before)))
    say(c.logs()["wifi_sync.log"])
    now = sorted(x.split()[0] for x in c.sh("cat /proc/modules", 20).splitlines() if x.strip())
    ok("drivers as before", now == before, f"{before} {now}")
    c.live()
    c.wait(2)
    c.pic(str(PICS / "6_no_radio.png"))
    c.key("s+spc", 400, 0.1)
    c.wait(20)
    r, _ = c.switch(MOD, False)
    ok("OFF", not r["enabled"] and not r["invalid"], str(r))
    ok("drivers as before", sorted(x.split()[0] for x in c.sh("cat /proc/modules", 20).splitlines() if x.strip()) == before)
    ok("no faults", not c.health(), str(c.health()))
    say("photos on the card:", sorted(card_files()))
    key = ""


def part_sony():
    """Network: Sony remote. The camera gets the address it has while Ctrl w/ Smartphone is on; a small program stands in for Sony's server."""
    prepare("card2_after")
    ap = "192.168.122.1"
    c.sh(f"/bin/busybox rm /tmp_bt/wifisync/only_local; /bin/busybox ifconfig lo:1 {ap} up", 20)
    drivers = lambda: sorted(x.split()[0] for x in c.sh("cat /proc/modules", 20).splitlines() if x.strip())  # noqa: E731
    before = drivers()
    r, log = c.option(MOD, 0, 2)
    ok("Network: Sony remote, while it is OFF", r["vals"][0] == 2 and not r["enabled"], str(r))
    r, log = c.switch(MOD, True)
    ok("ON", r["enabled"] and not r["invalid"] and r["vals"][0] == 2, str(r) + str(log))
    until("the doors are open", lambda: "up 7" in c.logs().get("wifi_sync.log", ""))
    r = get("get", "/monitor", to=ap)
    gz = subprocess.run([sys.executable, "-c", "import page_header,gzip;b=gzip.compress(page_header.MONITOR.read_bytes(),9,mtime=0);import zlib;print(len(b),'%08x'%zlib.crc32(b))"], cwd=HERE, capture_output=True, text=True).stdout.split()
    ok(f"the monitor page, {r[1]} bytes, packed", r[0] == 200 and [str(r[1]), r[2]] == gz, f"{r} {gz}")
    st = json.loads(get("get", "/api/cam/state", to=ap)[3])
    ok("it sends the page to Sony's server", st.get("relay") == 1, str(st))
    ok("focus frames: the camera core is known, and there are none without a lens", st.get("boxes") == [] and st.get("af_raw") == [0, 0, 0] and st.get("af") == "", str(st))
    ok("from another address only with the PIN", get("get", "/api/cam/state")[0] == 401)
    r = get("get", "/api/sony/10000/sony/camera", to=ap)
    ok("Ctrl w/ Smartphone is off: it says so", r[0] == 502 and r[3] == '{"sony":0}', str(r))
    c.sh(f"(TO={ap} /tmp_bt/camget serve 10000 40 > /dev/null 2>&1 &)", 20)
    r = get("get", "/api/sony/10000/dd.xml?a=1", to=ap)
    ok("a question goes through", r[0] == 200 and r[3].startswith(f"SONY[GET /dd.xml?a=1 HTTP/1.1~~Host: {ap}:10000~~Connection: close~~~~]"), str(r))
    r = get("post", "/api/sony/10000/sony/camera", '{"method":"getEvent"}', to=ap)
    ok("a command too, with its text", r[0] == 200 and r[3].endswith('~~~~{"method":"getEvent"}]'), str(r))
    for i in range(30):
        r = get("get", f"/api/sony/10000/{i}", to=ap)
        ok("again", r[0] == 200 and f"GET /{i} " in r[3], str(r))
    c.live()
    c.wait(2)
    c.pic(str(PICS / "7_sony_remote.png"))
    end = c.gt() + 60
    while c.gt() < end:
        ok("a minute later", get("get", "/api/cam/state", to=ap)[0] == 200)
        c.wait(5)
    ok("the radio was never touched", drivers() == before, f"{before} {drivers()}")
    r, _ = c.switch(MOD, False)
    ok("OFF", not r["enabled"] and not r["invalid"], str(r))
    ok("the doors are shut", get("get", "/monitor", to=ap)[0] == 0)
    ok("no faults", not c.health(), str(c.health()))


def part_soak():
    """5 minutes of the camera's time: somebody uses the camera while a computer keeps asking"""
    again()
    end, k = c.gt() + 300, 0
    p = photos()
    while c.gt() < end:
        k += 1
        room()
        ok(f"round {k}", state().get("total", 0) >= len(p), str(state()))
        for n, i in p.items():
            r = get("get", ("/api/thumb/", "/api/view/")[k & 1] + i[0], key)
            ok("small picture", r[0] == 200 and r[1] > 1000, str(r)[:200])
        if k % 3 == 0:
            c.open_menu()
            c.live()
        elif k % 3 == 1:
            c.key("s", 500, 1.0)
        else:
            c.key("p", 200, 2.0)
            c.live()
        c.check(f"round {k}")
    say(f"{k} rounds, {c.logs()['wifi_sync.log']}")
    r, _ = c.switch(MOD, False)
    ok("OFF", not r["enabled"])
    ok("no faults", not c.health(), str(c.health()))


def main():
    for p in PARTS:
        say("====", p, f"({room()} MB free)")
        globals()["part_" + p]()


if __name__ == "__main__":
    main()
