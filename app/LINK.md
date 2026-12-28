# Link API, version 1: how the A7 Monitor page talks to a camera

One HTML page, two kinds of servers with the same answers:
- **mod**: the server inside the camera (C, one thread, at most 6 connections, port 8765, `dev/src/wifi_sync/ws_core.c`)
- **mac**: the Mac app (Swift), which reaches the camera by USB cable (PC Remote) or over Sony's own Wi-Fi remote function, and has a demo camera

Plain HTTP/1.1, keep-alive, same origin as the page. The page uses at most 4 connections: 2 for live pictures, 1 for the state, 1 for commands.
The page is served at `/monitor` (the Mac app also at `/`). Everything below starts with `/api/`.

## Door
Any `/api/` address may answer `401 {"pin":1}`. Then ask the user for the PIN that stands on the camera's (or the Mac's) screen and send
`POST /api/login` with the body `pin=4711`: `200 {"key":"<32 hex digits>"}` plus a cookie; or `403 {"wrong":1,"wait":30}` (wait = seconds until the next try counts, 0 = at once).
Afterwards the cookie does the rest; the page may also send the header `X-Sync-Key: <key>`.

## Live pictures
`GET /api/cam/live?after=N` (first time N = 0)
- `200`, `Content-Type: image/jpeg`, `Content-Length`, `X-Frame: N2` (number of this picture, higher than N), `X-Time: ms` (the camera's clock when it was taken).
  The answer comes as soon as a picture newer than N exists. Always the newest one: pictures nobody asked for in time are skipped, never queued.
- `X-Faces: x,y,w,h,k;x,y,w,h,k;...` (optional, with 200): faces and eyes found in this picture by the Mac or iPad app itself, not by the camera's autofocus. Parts of the JPEG in thousandths from the upper left corner, k: 0 = face, 1 = eye; the largest face first, its eyes right after it.
- `X-Boxes: x,y,w,h,k,s;...` (optional, with 200): the camera's own focus frames for this moment. Thousandths of the **recorded part** (`area`), from its upper left corner. k: 0 = focus area, 1 = face, 2 = eye, 3 = tracked object; s: 0 = found, not in focus, 1 = in focus, 2 = searching or not found. Empty = nothing to draw. Without the header this link does not know them. A face or eye in it replaces those of `X-Faces`.
- `204` with `X-Why: menu | playback | off | starting | busy`: nothing new within one second, and why. Ask again.
The page keeps two requests on the way (the second one waits for the next picture), so the picture rate does not depend on the way back and forth.

## State
`GET /api/cam/state?after=V` (first time V = 0): answers when something has changed since V, at the latest after 4 seconds.
```json
{"v":17,
 "camera":"ILCE-7M3", "link":"mod",
 "size":[1024,680], "area":[0,52,1024,576],
 "mode":"M", "movie":1,
 "rec":0, "rec_s":0,
 "busy":"",
 "battery":85, "min":34, "shots":512,
 "format":"XAVC S 4K 24p 100M", "profile":"PP8", "log":"slog3",
 "lens":"FE 35mm F1.8", "mm":35,
 "set":{"iso":{"v":"800","o":["AUTO","100","125"],"rw":1},
        "shutter":{"v":"1/50","o":["30\"","1/50","1/8000"],"rw":1},
        "aperture":{"v":"2.8","o":["2.8","3.2"],"rw":1},
        "ev":{"v":"0.0","o":["-5.0","0.0","+5.0"],"rw":0},
        "wb":{"v":"AWB","o":["AWB","Daylight","5600K"],"rw":1},
        "focus":{"v":"AF-C","o":["AF-S","AF-C","MF"],"rw":1},
        "drive":{"v":"Single","o":["Single"],"rw":1},
        "live":{"v":"Balanced","o":["Sharp","Balanced","Fast"],"rw":1}},
 "can":["rec","photo","af","focus","touch"]}
```
- `v` rises with every change. `link`: `mod`, `usb`, `wifi` or `demo`.
- `size` = the JPEG; `area` = x, y, width, height of the part that is really recorded (movies are 16:9 inside a 3:2 picture; may be the whole picture).
- `mode`: P A S M Auto SCN; `movie` = 1 when the dial is on Movie or S&Q. `rec_s` = seconds since the start of the recording, at the moment of the answer.
- `busy`: `""`, `menu`, `playback`, `writing`.
- `battery` percent, `min` minutes and `shots` photos that still fit; a number that is not known is `-1`. Texts that are not known are `""`.
- `log`: how the picture is coded: `""`, `slog2`, `slog3`, `hlg`.
- `set`: only settings that this link knows. `v` = what the camera says it is (never what was only asked for). `rw`: 0 = cannot be changed now, 1 = one of `o` can be chosen,
  2 = only one step up or down (`o` may then be empty). `live` = quality of the live picture.
- `why` (optional): a short text for the user while there is no picture, for example what to switch on in the camera.
- `af` (optional): the camera's own focus result: `""` = nothing to tell, `search`, `ok` = in focus, `fail` = not found. By cable from Sony's code 0xD213. Sony sends no positions of its focus frames, neither by cable nor over Wi-Fi; only our mod in the camera can read them (header `X-Boxes`, and `boxes` under `relay`).
- `can`: only what works in this link and mode. The page hides everything else.
- The page treats all values as text. Exception: shutter times are written `1/50`, `0.5"`, `30"`, `BULB`, so that it can also show them as an angle.

## Commands
`POST /api/cam/do`, body like a web form (`Content-Type: application/x-www-form-urlencoded`), values percent-encoded:

| Body | Meaning |
|---|---|
| `c=rec&on=1` / `on=0` | start / stop the movie recording |
| `c=photo` | take one photo |
| `c=af&on=1` / `on=0` | half press and hold / let go |
| `c=set&n=iso&v=800` | choose a value from the list |
| `c=step&n=iso&by=1` / `-1` | one step up / down |
| `c=focus&by=-3 .. 3` | move the focus: minus = nearer, plus = farther, 1 small, 2 medium, 3 large |
| `c=touch&x=0.42&y=0.61` | focus there; parts of the JPEG's width and height from the upper left corner |

Answer `200 {"ok":1}` or `200 {"ok":0,"why":"short text for the user"}`. `ok` means the camera took the command; whether a value really changed is told by the next state.
Commands are never repeated by themselves. While `rec` is on its way the page shows "starting" / "stopping" until the state says so.

## Straight from the camera: `relay`

The server inside the camera has no picture of its own. With Wi-Fi Sync's *Network: Sony remote* it answers `GET /api/cam/state` with `{"relay":1}` and passes requests on to Sony's own remote server:

- With the camera core of firmware 4.04 the answer also tells where the autofocus is: `{"relay":1,"af":"ok","boxes":[[469,234,156,281,1,0],[505,334,22,33,2,1]],"af_raw":[4,0,0]}`. `boxes` = the numbers of `X-Boxes` as a list, at most 28, the face that the autofocus takes first; for an eye the camera only knows the middle, the size of that box is ours. `af` is `""`, `search` or `ok`. `af_raw` is only for finding errors. The answer comes at once, `after` is not used. `sony/sony.js` asks about six times a second while pictures come, half as often after 10 s without anything to show, and not at all while the page is hidden; it hangs the frames on the next picture, so they can be a few pictures late.
- `/api/sony/PORT/PATH`: only ports 64321, 10000, 60152 and 8080, path and query up to 400 characters, no control characters. It goes unchanged to the address by which the phone reached the camera, and the answer comes back unchanged.
- `502 {"sony":0}`: Sony's server does not answer, so *Ctrl w/ Smartphone* is off in the camera's menu.
- The page then does the rest itself (`sony/sony.js`): it reads the device description, starts the live picture and offers only what `getAvailableApiList` lists.
