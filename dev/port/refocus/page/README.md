# A7 Monitor: the page

`monitor.html` turns a phone, tablet or computer into a field monitor and remote control for the A7 III. One file, no libraries, nothing from outside.
How it talks to the camera or the Mac app: `../LINK.md`. When the camera serves the page itself, `../sony/sony.js` (pasted into the page, change it there first) translates Sony's own remote control.

## What it can do
- **Exposure:** false colour with its own scales for S-Log3, S-Log2, HLG and normal pictures (chosen by itself), two zebras, waveform, RGB parade, vectorscope, histogram, spot meter (hold a finger; tap the label to pin it).
- **Focus:** peaking in five colours, loupe (double tap, pinch), touch focus, near/far buttons, AF while held.
- **Colour:** S-Log3 and S-Log2 to Rec.709, HLG preview, own .cube files (1D, 3D up to 65), strength, before/after line. Tools measure before the LUT; a switch changes that.
- **Frame:** thirds, cross, safe areas, nine frame shapes, de-squeeze, mirror, upside down.
- **Remote control:** whatever the camera offers at that moment; the rest is hidden or shown with a lock. A value stays yellow until the camera confirms it.
- **Live** (WebGL 2): long exposure, light trails, night view, all in focus, ghost; focus meter, trigger, the last 10 seconds.
- **Sets:** shows and steers the photo sets of the Mac app (`../SETS.md`); a server that knows none answers 404 and the tab is hidden.
- **Refocus** (Sets, only in the full page): tap what is sharp in a merged focus stack and choose how soft the rest gets. A preview at most 1600 pixels wide; the merged picture is not changed. Needs WebGL 2.
- **Faces and the camera's focus result:** only when the server sends them (`X-Faces`, `af` in `../LINK.md`).
- **Save:** stills of the monitor picture, and a preview copy without sound (not the file of the camera).

Keys: R record, Space photo, F false colour, Z zebra, P peaking, L LUT, 1 to 9 choose a LUT, W V H scopes, G guides, X loupe, C clean picture, T tools, ? list.
Added to the address: `?demo` built-in demo camera, `?2d` without the GPU, `?img` without createImageBitmap.

## Pack
`python3 pack.py` writes `monitor.min.html` (comments and indentation out) and prints the size after gzip. Lines from `<full>` to `</full>` are left out: the small page also sits in the camera mod Wi-Fi Sync, where every byte counts, and has no Refocus; `--gz` also writes the .gz file. Goal 45 KB, above 60 KB it fails.

## Test
`python3 test_monitor.py` packs the page and checks it in a hidden Chrome against a pretend camera, in about a minute. `--big` tests the readable file, and Refocus with it, `--pics FOLDER` saves screenshots, `--serve` only runs the pretend camera (PIN 4711) to try things by hand, with `--big --serve PORT --refocus FOLDER` also Refocus with the `depth_refocus` files in FOLDER.
Not covered: a real camera, and a real iPhone, iPad or Android phone.

## To know
- Levels: 0 to 255 in the JPEG is read as 0 to 100 IRE. If black in S-Log3 reads 9 % instead of 3 %, switch Setup, "The picture comes in", to data levels.
- The delay is measured against the quickest picture so far plus half a round trip, because the clocks differ. Over Sony's own remote control none is shown.
- Over plain http there is no Wake Lock; after the first touch a tiny film with a silent sound track keeps the screen on (a muted one does not in Safari's engine). Music from other apps on the phone may stop.

## Where things come from
- Curves and colour: Sony's technical summaries of S-Log2, S-Log3/S-Gamut3.Cine, and ITU-R BT.2100. The LUTs are calculated, not copied.
- Ideas only, no code: value wheel, option wheel and slider of reactbits.dev (MIT with Commons Clause, (c) David Haz); switches and segmented buttons as listed on 21st.dev; enlarging filter and before/after split of cinemahud.html (MIT, (c) 2026 ivica00).
