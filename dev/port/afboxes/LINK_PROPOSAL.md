# Proposal for app/LINK.md: the camera's own focus frames

Not joined. Where it comes from and how sure each part is: `notes/swarm/afboxes.md`.

## 1. State: two new optional fields (after `af`)

- `boxes` (optional): the focus frames, faces and eyes that the camera's autofocus works with, `[[x,y,w,h,kind,state],...]`, at most 28.
  - x, y (upper left corner), w, h: thousandths of the **recorded picture**, not of the JPEG. On the JPEG: `X = area.x + x * area.w / 1000`, `Y = area.y + y * area.h / 1000`.
  - kind: 0 focus area, 1 face, 2 eye, 3 tracked object. state: 0 seen, but not in focus (grey), 1 in focus (green), 2 the focus is searching or did not find anything.
  - The face that the autofocus takes comes first. For an eye the camera only knows the middle; the size of that box is ours.
  - No `boxes` = this link does not know them. `[]` = nothing to draw now (nothing found, or a menu or playback is open).
- `af_raw` (optional, only for finding errors): three numbers of the camera's core, `[still, movie, how]`. Do not show them.
- `af` stays as it is. From the mod it is only `""`, `search` or `ok`: it cannot yet tell "searching" from "not found".

The sentence "The camera sends no positions of its focus boxes, neither by cable codes nor over Wi-Fi" becomes:
"Sony sends no positions of its focus boxes, neither by cable nor over Wi-Fi. Only our mod in the camera can read them: `boxes`."

## 2. Straight from the camera: `relay`

`GET /api/cam/state` answers at once, `after` is not used:

    {"relay":1,"af":"ok","boxes":[[469,234,156,281,1,0],[505,334,22,33,2,1]],"af_raw":[4,0,0]}

An older mod, or a camera whose core is not the one of firmware 4.04, answers `{"relay":1}` as before.

What the page has to change: today it stops asking after the first `relay` (`if(j.relay&&!sony){sony=sonyCamera();return}`). It should go on
- only if the first answer had `boxes`,
- one question at a time, the next one 150 ms after the answer; every 2 s while `boxes` has been empty for 10 s; not at all while the page is hidden,
- and put `boxes` into the state that `sonyCamera()` makes. `af` keeps coming from Sony's own answer when there is one.

The boxes do not travel with the picture, so they can be a few pictures early or late. Remove them when no answer has come for 0.7 s.

Not included: the grey frame of the chosen focus area while nothing is in focus (the camera draws that one elsewhere).
Different from `X-Faces`: those are found by the app in the JPEG and count in thousandths of the JPEG. With `boxes` there, leave `X-Faces` out.

## 3. The cable

There are no focus frames in the block in front of a live picture. Sony's USB driver writes 8 bytes: where the JPEG begins and how long it is. It never writes the rest.
`8 zero bytes` and the answer 0x200F = no picture at the moment. *Save Focus Data* therefore only serves as a check: from byte 8 on, the block should be the same in every picture.
By cable there is only `af` (0xD213).
