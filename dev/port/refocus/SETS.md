# Photo sets: how page, Mac app and stacking tool work together (version 1)

A set = several photos that become one picture (HDR, focus stack, long exposure ...). The Mac app directs the camera and calls the
stacking tool; the page shows it. All texts for the user come from the app, so the page needs no list of its own.

## 1. Page and app
Same door as in LINK.md (PIN, cookie, host check). `404` = this server knows no sets: the page hides the tab "Sets".

`GET /api/lab/state?after=V` waits up to 4 s for something newer than V, then answers:

    {"v":12,                      number of this state
     "merge":1,                   0 = photos are taken and kept, but this device cannot merge them; "why" says it
     "why":"",
     "local":1,                   the page runs on the Mac itself: "open" and "show" work
     "modes":[{"id":"hdr","title":"HDR","text":"Bright sky and dark land in one picture.",
               "shoot":1,         1 = the app can shoot it now, 0 = only from finished photos; "why" says it
               "why":"",
               "tap":0,           1 = you release each photo yourself (double exposure, panorama)
               "ghost":"",        "over" or "side": the page lays the last photo's live picture over the new one, or its right part at the left edge
               "opt":[{"k":"shots","t":"Photos","v":"5","o":[["3","3"],["5","5"],["7","7"]]}, ...]}, ...],
     "run":null or {"id":3,"mode":"hdr","title":"HDR",
               "phase":"prepare" | "shoot" | "wait" | "merge",      wait = waits for "next" or "finish"
               "shot":2,"of":5,   of 0 = open end
               "part":0.4,        0 to 1, -1 = unknown
               "text":"Photo 2 of 5, 1/200",
               "finish":1},       1 = "finish" is possible: end the photos and merge what is there
     "done":[{"id":3,"mode":"hdr","title":"HDR","time":"22:45","n":5,"w":6000,"h":4000,
               "text":"HDR.jpg and HDR.tif, in Pictures/A7 Monitor/2026-12-24 22.45 HDR",
               "bad":0,           1 = did not work; text says why. The photos are kept in any case
               "film":0,          1 = a film, no picture
               "depth":0,         1 = GET depth works: tap to choose from where to where it is sharp
               "refocus":0,       1 = GET refocus works: tap what is sharp, the rest gets soft
               "near":0,          focus sets: 1 = the first photo is focused nearest, -1 = the last one, 0 = nobody knows
               "opt":[...]}, ...]}      options for "again", may be empty; newest first, at most 20

`POST /api/lab/do`, form fields, answer `{"ok":1}` or `{"ok":0,"why":"text for the user"}`:

| Fields | Meaning |
|---|---|
| `c=start&mode=hdr&shots=5&step=2` | shoot and merge; any option left out = its `v` |
| `c=next` | the next photo of a set with `tap` |
| `c=finish` | enough photos: merge them |
| `c=stop` | stop everything; settings go back, photos stay |
| `c=again&id=3&strength=1.3` | merge the same photos again with other options; for focus sets also `from=2&to=7` (photo numbers from 0) |
| `c=open&mode=hdr` | Mac only: asks for photos or a folder and merges them |
| `c=show&id=3` | Mac only: shows the files in the Finder |

`GET /api/lab/picture?id=3&w=1600` = the finished picture as JPEG, longer side at most w. Without w: the full file, as a download.
`GET /api/lab/photo?id=3&i=0&w=320` = photo number i of the set, small.
`GET /api/lab/depth?id=3` = grey PNG, longer side at most 480, same direction as the finished picture: value = number of the photo that is sharpest there, 255 = unsure.
`GET /api/lab/refocus?id=3&f=jpg` (or `png`, `json`) = the small files for "Refocus" beside depth.png: the finished picture, at most 1600 wide;
its depth in the same size, 0 = first place of the focus, 255 = last; and the photo number for each of the 256 depth values.

## 2. App and stacking tool
`stack-photos.sh MODE PHOTOS... --out FOLDER --app [options]`. With `--app` it never asks and prints only JSON, one object per line, sent at once:

    {"text":"Lining up: photo 3 of 9","part":0.33}         part -1 = unknown
    {"done":["/full/path/a.jpg","/full/path/a.tif"],"show":"/full/path/a.jpg","depth":"/full/path/depth.png","notes":["2 photos left out: blurred"]}
    {"error":"plain words for the user"}                   and exit code 1

`show` = the one to look at (for a time-lapse the film). `depth` only for focus sets. The photos are never changed.
Beside `depth.png` it also leaves `depth_refocus.jpg`, `.png` and `.json` (not named in the answer); the app looks for them there.
