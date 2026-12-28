# refocus: tap a finished focus stack, choose what is sharp, blur the rest (page + Mac app)
(newest state on top; everything is in `dev/port/refocus/`, nothing in `app/` or `dev/tools` is changed)

## 25 Dec, 13:25: finished, ready to join
**Tests of the final files:** full page 169 of 169 (143 old checks and 26 new ones), small page 145 of 145, Mac app 213 of 213 (all seven groups),
the iPad app's sources compile with them (`ios/make.sh` in a scratch copy). One run of the full page, with other tests running at the same time,
had the old check "picture without createImageBitmap" black; alone it passed, as in the four runs before. Pictures: `dev/port/refocus/pictures/`.
**To join** (all from `dev/port/refocus/`, same places under `app/`): `page/monitor.html`, `page/pack.py`, `page/test_monitor.mjs`,
`page/test_monitor.py`, `page/README.md`, `mac/Sources/Sets.swift`, `mac/test_app.py`, `SETS.md`, `README.md`. Then `mac/build.sh`.
`page/monitor.min.html` is the same byte for byte: nothing to do for Wi-Fi Sync. `scenes/` (made-up photo series, true lens) is optional.
- Mac app: `done[]` has `refocus` (1 = all three files are there) and `near` (1 / -1 for sets it shot itself, 0 = unknown, kept in `set-*.json`);
  `GET /api/lab/refocus?id=&f=jpg|png|json`, anything else 404.
- With the real app and the real merge tool (9 made-up photos): `merge focus FOLDER`, page in hidden Chrome, real clicks: button, three taps,
  Save gives a JPEG 1600 x 1067. Page also run in WebKit without a window (Safari's engine): opens, saves, closes with the final
  files; its pictures matched Chrome's (46 to 54 dB) when compared before `trim` was added, not compared again since.
- New in the depth clean-up: `trim` (background grows back to the edge of near things, at most 6 dots, only over dots of the same colour and
  only towards the stronger line) and `ramp` no longer smooths across strong edges of colour when there are 7 photos or fewer.
  Against the true lens: 31.4 dB at borders and 33.8 dB whole (12 photos), 32.3 / 34.1 dB (5 photos). At half a photo step around the tapped
  depth nothing changes at all, dot for dot.
- Tried and dropped (scores the same or worse): stricter trust beside strong edges; "belongs to the background from a share of 15 to 50 %
  on" (eats leaves and twigs); growing back without the edge rule (nibbles at cards and balls); colour rule in `ramp` for long series.
- Opening 0.15 s (3:2) to 0.33 s (portrait 1600 x 2400), a picture while dragging 5 to 15 ms, on this Mac.
- The app's own `test_app.py` fails one check when `sets` and `setsusb` run in one go ("RAW+JPEG: 8 files are 4 photos"): it also counts the
  folders of the group before. The same with the unchanged file; put right in my copy.
- `near` counts on the tool's order: value 0 = first photo. True for series that run one way (all the app shoots); for one that starts in the middle
  the tool only moves photo 1, and `near` is 0 (the page finds out itself: right in 11 of 12 made-up series, once "not clear", never wrong).
**Open:** never on a real phone or iPad, never with real photos. Where the tool's depth is wrong (leaves in front of houses or trees that it takes
for far, glow of lamps) things stay sharp that should be soft. At four times the size small hard spots remain in narrow gaps between twigs.

## 25 Dec, 12:50: the view works in the page copy (desktop and phone size, touch, pinch, save, Escape); next: Swift door, checks
- `refocus(d)`: tap = sharp point (ring for 1 s, focus runs there in 0.25 s, at once with Reduce Motion), sliders "Focus" (near to far, for
  keyboard and VoiceOver, shows the number of the photo) and "Blur" ("All sharp" to 100 %), "Save picture" goes through `offer()`, its "Close"
  leads back here, "Done" or Escape closes. The keys of the camera (R, Space) do nothing while it is open.
- While something moves: one quick picture a frame, its quality follows the device; at rest 12 passes, shown when complete.
- Measured in hidden Chrome on this Mac at 1600 x 1067 while dragging: Blur 41 to 60, Focus 41 to 50 pictures a second (29 at the lowest,
  with other jobs running). The coarsest quick picture differs from the fine one by 45 dB, not visible.
- `page/test_monitor.py`: the pretend Mac app offers `refocus`, `near` and `/api/lab/refocus`; `--big --serve PORT --refocus FOLDER` to try by hand.
- State needed from the Mac app in every entry of `done`: `refocus` 1 when the files are there, `near` 1 / -1 / 0.
- How the page copy is made: sources are in `page/monitor.html` itself between the marks `<full>` and `</full>`; edit there from now on.

## 25 Dec, 12:40: the lens works in the page copy, the view (buttons, sliders) and the Mac side are next
- `page/pack.py` drops whole lines between `<full>` and `</full>`; checked: page without them == `app/page/monitor.html`, packed page
  identical byte for byte (138,726 / 54,196 gzip).
- `page/monitor.html`, section 12c: `LENS` (shaders) and `lens(pic, depth, n, near)`: WebGL 2, linear light, RGBA16F.
  Depth clean-up once at opening: trust only dots with their own detail, hand their depth on along colours, stairs of a slanted surface
  smoothed by at most half a stair, no jumps where the picture is smooth. Then: far things collect only dots whose own disc reaches
  them (sharp things give nothing), near things are a veil over everything, the hole behind them is filled from the sides.
- Speed on this Mac at 1600 x 1067, one pass of 48 samples: 12 to 18 ms a picture (measured with other jobs running), a new sharp
  depth 30 ms, the fine picture at rest (12 passes) 195 ms. Opening 80 to 400 ms.
- Which end of the depth picture is near: not in the tool's files. Found out from the pictures: the strong line of an edge lies on the
  near side of a depth jump (the tool's window widens near things). 12 made-up series, both directions: 11 right, 1 "not clear"
  (then nothing counts as near, so nothing can smear over sharp things). For sets the app shot itself the direction is known: pass it on.
- Checked against a rendered true lens (`scenes/scenes.py`, `scenes/truth.py`): 36 dB on the ball, 32 to 37 dB elsewhere, 28 dB at dusk.
- What limits it is the depth picture of the tool: leaves in front of houses that it takes for far stay sharp.
- Base: 143 of 143 page checks pass before my change (packed page and full page).
