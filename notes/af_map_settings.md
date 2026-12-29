# AF map: autofocus settings on the Linux side (menu, orders, lock-outs, tap to track), A7 III fw 4.04
29 Dec 2026. Nothing built, nothing run on a camera.
The agent that did this work lost its connection before writing. The main session wrote this note from its saved results and re-checked the points marked *.
READ = code followed at that address. RAN = Sony's own code run in the simulator. GUESS = my reading.
Menu = `viewUnified2.so`, camera model = `libObj.so` (addresses are file addresses).

## Result
1. **Video has a hidden third sensitivity step, "Locked on".** The menu shows two (Responsive, Standard). Menu, camera model and core all handle the third. READ*. RAM-only way to switch it on: core byte 0x6467cd2c = 3, undo 0. RAN*
2. **Tap to follow in normal video already exists:** turn on [Center Lock-on AF], then tap. No hidden switch blocks it. READ*
3. **An order is not RAM only: the camera saves the value.** When the core confirms it, the camera model stores it itself. READ*. (Corrected 29 Dec; the first version of this note said the opposite.)
4. **Movie mode refuses only a few things:** other focus modes than AF-C and MF, eye AF, the photo-type focus magnifier, touch shutter, tracking by half press. RAN

## 1. Orders a mod can send
`requestModelExecute("@M00B", order, list)` with the value in the list under the id. How to build the list: `feasibility.md`, block on sending an order to the model. READ
| Setting | Order | List id | Core message | Values |
|---|---|---|---|---|
| **Movie AF sensitivity** | 0x87 | 0x3ef | 0x7668 | 0 Responsive, 1 Standard, **2 = Locked on, not in the menu** (libObj 0x46e340*) |
| **Movie AF speed** | 0x9a | 0x45c | 0x76a0 | 2 Fast, 1 Normal, 0 Slow (order of the names GUESS) |
| **Tracking (Center Lock-on AF)** | 0x68 | 0x304 | 0x7616 | 0 on, 1 off* |
| Face priority in AF | 0xca | 0x901, 0x904 | 0x771a | |
| Subject: human or animal | 0xd1 | 0x921 | 0x7728 | |
| Animal eye frame display | 0xd2 | 0x925 | 0x772a | |
| Focus area | 0x16 | 0x153 | 0x7566 | |
| Focus mode | 0xe | 0x127 | 0x7564 | |
| AF speed, photos | 0x17 | 0x159 | 0x756c | |
| AF lamp | 0x19 | 0x159 | | |
| AF in focus magnifier | 0xad | 0x4f1 | 0x76e6 | |
| Aperture drive in AF | 0xd0 | | 0x7726 | |
| Priority in AF-S, AF-C | 0x4c | 0x235, 0x2b6 | | |
Start tracking at a point: `doTrackingOn(x, y)`, viewUnified2 0x39850c, sends 0x752c with 0x468, 0x319, 0x1cc.

## 2. An order also saves (movie sensitivity as the example)
| Step | Function | |
|---|---|---|
| Menu sends | 0x45f730: order 0x87 | READ* |
| Model passes it to the core | 0x4a00c0 -> 0x4ed658, message 0x7668 | READ* |
| **Core confirms: the model takes the value over and saves it** | 0x45c6a0 -> 0x458f20 -> 0x47b81c (set), 0x47b8fa (save) -> 0x3f7dbc -> `Bkup_Write`, item 0x1070a0e | READ* |
| The menu has a save function of its own too | 0x45f77c (0x1070a70 in a memory recall mode) | READ* |
| Read back | 0x45f62c | READ |
- **Same saving handler for:** movie AF speed 0x9a, Center Lock-on AF 0x68, face priority 0xca, human or animal 0xd1. READ*. Focus area and the others: not followed.
- ISO works the same way: `incam_modes.md`, "Permanent settings".
- So a hidden value sent by order would stay after a battery pull, until someone picks a value in the menu. For a value that the menu does have, that is the same as using the menu.
- **RAM-only way for the two movie settings:** core bytes 0x6467cd2c (sensitivity) and 0x6467cc7f (speed), 0 = follow the menu. RAN*, whole path from the byte to the release time: 3 = Locked on (lost subject let go after 1.6 s, something nearer never takes over), the same with every menu setting. In no save list I could read.
- The saved value is sent again by the camera model (libObj 0x48ab00, 0x4bc098). When: not followed. So a mod has to repeat its order after a mode change or a restart. GUESS
- **Undo of an order:** choose the setting in the menu again.
- Movie speed is saved in 0x1070c94.

## 3. Tap to follow in video
| Step | Where | |
|---|---|---|
| The screen asks for the tracking setting: item 0x315 = 0 means on | 0x398458, same item as the menu entry (0x470a56) | READ* |
| On: touch state 1 (or 2 while something is tracked) | 0x5fb9e2 | READ* |
| Tap allowed: state 1 or 2, focus mode is movie AF, feature 0x1cd free, no warning on screen | 0x5fb7f8 | READ* |
| Tap runs `doTrackingOn(x, y)` | 0x6042f8 | READ* |
| Off: the same tap starts spot focus instead | 0x6043c8 | READ |
- The screen's states 1 and 4 both take the tap (RAN). Probably standby and recording (GUESS).
- **What blocks it (0x1cd):** manual focus, 120p, S&Q at the high rates, some HDMI modes. Normal movie modes and recording do not. RAN
- **So the first test needs no mod:** [Center Lock-on AF] on, movie mode, touch the subject, also while recording.

## 4. What movie mode refuses (RAN, Sony's lock-out table)
| Feature | Movie P/A/S/M | Recording | 120p, high S&Q | MF |
|---|---|---|---|---|
| Center Lock-on AF 0x3ab, 0x3ac; tap 0x1cd | ok | ok | refused | refused |
| Tracking by half press 0x422 | refused | | refused | refused |
| Face priority 0x79c | ok | ok | refused | ok |
| Eye AF 0x4e1 | **refused** | refused | | refused |
| Movie sensitivity 0x4cf, 0x4d2, speed 0x4d3 | ok, **"Locked on" too** | ok | ok | ok |
| Focus area 0x3a8 | ok, not in Auto | ok | ok | ok |
| Photo-type magnifier 0x2d7, touch shutter 0x429 | refused | | | |
- Animal as subject: tracking is forced off (Sony's rule evaluator, RAN).
- Keys: a movie key can hold Focus Hold, AF On, AF/MF, Center Lock-on AF, Face Priority, magnifier and peaking. Eye AF, subject and area recall are only in the photo lists. READ

## 5. Not settled
- Whether "Locked on" behaves well in real scenes. The core part ran (`af_check_speed.md` section 3): it lets go after 1.6 s instead of 0.8 s, and a nearer thing never takes over.
- Who sends the saved value again, and when.
- Meaning of the movie screen's states.
Scripts: `/private/tmp/claude-501/s/685656449983/scratchpad/ui/` and `check/pdecls2.py` (prints order, list id and lock-outs per menu class).
