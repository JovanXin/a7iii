# AF map: finding and holding a subject (faces, eyes, animals, objects), A7 III fw 4.04
28 Dec 2026. Reading only: nothing built, nothing simulated, nothing run on a camera. No change below has been tried.
READ = seen in the code at that address. GUESS = my reading of names or numbers. Core = `fw404/av-cam.bin` (0x635C6000). UI = `libObj.so`.
Table values come from the lab's copy of the settings memory, not from the real camera.

## Result
1. Five finders exist: face, eye, human body, animal (with eye), and "any object" by its look. Nothing for birds, insects or vehicles.
2. **Human body finding is written to stop in movie, by one branch** (0x63b33d86). In stills it holds the place of a lost face.
3. **Object tracking has no movie stop in its start or in the movie AF window.** Only its automatic start from the AF area is off in movie.
   Sony's own command "touch scan" starts tracking at a point.
4. **Animal finding has no movie stop that I found, but the movie AF window never reads its result.** Lifting the UI rule alone is not enough.
5. Many holding numbers are settings tables copied to RAM at start, so a RAM mod can change them.

**Correction of my own earlier claim:** I first said the AF window builder never reads the animal result. That is true only for its movie half.
The stills half does read it (0x63842d2a). I had searched the wrong set of functions.

## 1. The finders
| Finder | What is known | Where | |
|---|---|---|---|
| Face | input 320x240 by default; at most 8 faces kept; positions stored in 640-wide units | 0x63b2bb88, 0x63b1db80 | READ |
| Small faces | under 24 of 640 wide: needs a score of 165 / 120 / 108 (by detector step) instead of being taken as is | 0x63b1dc24; RAM 0x645cc5ff-601 | READ |
| Eye | only the main face; face under 40 of 640 wide = refused; 3 picture sizes (40-79, 80-159, 160 up) | 0x63b26c60, 0x63789470 | READ |
| Face landmarks | all faces | 0x63b2696c | READ |
| Human body (DRT) | started around the main face only, up to 32 bodies, **stills only**; own dictionary drt_dic.bin, 53 KB | 0x63b33d54, 0x637915b2 | READ |
| Animal and its eye (AED) | up to 40 scale steps, up to 3 picture regions per pass; largest program, 1.08 MB | 0x63b39c50, 0x63b3b448 | READ |
| Object | two trackers: "BT" (Bayes) runs with the face finder, "Staple" (shape + colour) with the animal finder | face job 0x63b22478 + BT start 0x63b21908 use ids +0xe8 and +0xea; animal jobs 0x63b21ba4 and 0x63b21ec8 use +0xec and +0xee | READ |
| Motion, background | their own on/off flags; background is off for animals | 0x63bd7514, 0x63bd754c | READ |

- Hardware: small programs in `/usr/sabin/sa_*.bin` run on two accelerator cores, "Core2" and "Core3". File sizes READ; core shares from log text only.
- **People or animals, never both:** 0x63b22ab4 starts either the face job (0x63b22478) or the two animal jobs (0x63b21ba4, 0x63b21ec8). READ
- How often each finder runs: **not settled.** The eye finder gives up a turn when Core3 is busy (0x63789434, READ).

## 2. What switches them off
| Mode | Effect | Where | |
|---|---|---|---|
| Movie | body finder does not start | 0x63b33d86, flag set at 0x63b2280a | READ |
| Movie | tracking from the AF area does not start (flag "t" = 0) | 0x63bd75f6 | READ |
| Movie | animal result not used for the AF window; the eye rule 0x4e1 is blocked | 0x638430f8-0x6384380a; libObj 0xa83f18; movie blocking from `swarm/eye_af_video.md` | READ |
| 4K + HDMI out + recording to card (or proxy) | face AF, face AE, face priority, object tracking and area tracking all OFF; any frame rate | libObj 0xb3f520 (`swarm/hdmi.md`) | READ |
| 120p / 100p, S&Q high rates | face and object tracking off in the UI, face also in the core | face_120p's patch list: libObj 0xb4f744-0xb50842, core 0x63b2f628, 0x63934eec | READ |
| Setting +0xec = 3 | the flags behind gate 0x63dc4746 go off (face; object tracking does not use it); I could not name the setting | 0x63dc4754 | READ |
| Zoom-like ratio test | object, face and tracking off | 0x63bd7348 | READ; "digital zoom" is a GUESS |
APS-C crop: I found no test for it, but did not trace that ratio test to its source. Not settled.

### Animal eye AF in movie: what it would take
| Step | State | |
|---|---|---|
| Core finder and tracker may start | no movie refusal in the parts read; 0x63b21cc4 even sets a value for movie. The "animal" flag has no movie test (0x63dc4880) | READ |
| Setting "target = animal" (+0x870 = 1) must stay on in movie | not settled whether the UI resets it | open |
| Feature 0x4e1 must be free (114 blockers) so +0x878 = 1 | needed for the eye *frame*: 0x63bd8b6c | READ |
| Movie AF window must use the animal | **missing in the core: needs new code** | READ |
- Where: at 0x63843692, before the object is looked at. Copy what stills does at 0x63842eec-0x63842fca: take the animal record with
  0x63812db4, scale it with 0x63d0bc9a and 0x63cf696c, write it to out+0x5c (face window) or out+0x48 (object window), mark it valid with 0x63d0bea8, release it with 0x63812d98.
- The accelerator load in movie is unknown. The result may be slow or may push other jobs out.

## 3. Object tracking
- What this camera has is the older kind: one tracker by look and colour, plus faces handed in and out. No single "Real-time Tracking" job that mixes eye, face, body and object was found. READ for the parts, GUESS for the label.
- `OBJECT_TRACKING_MODE` (0x97b0) goes to core +0x85d (0x63be4a18). UI values: off 0x2e9, on 0x2ea, on with half-press 0x403. Core value 2 also cancels tracking. READ
- Which of the three the menu offers in movie: **not settled** (67 places in libObj use the setting).
- **Start at a point (READ):** message `TOUCH_SCAN` 0x752c -> libObj sequence 0xa7dec4 -> core message 0x3019 (x, y) -> 0x63928f86 sets +0x86c = 1.
  With +0x86c set, the object flag is on (0x63dc47b2), with no movie test. A disable flag (0x955c) can come with the message.
  An API door exists as well: `ActionExeTouchScan` 0x4a8c44. Whether the UI refuses the message in movie: not settled.
- **Movie does use the tracked object (READ):** 0x63843692-0x63843700 puts its box in the AF window (out+0x48) when it is found and builder input +0x3c is 0.
  **Settled later the same evening (READ): movie AF uses both windows, and it looks like "eyes first, tracked object as backup" already.**
  - 0x6384bc6c: when the movie flag (input +0x23) is set, the windows go to `MultiSelectMovie` slot 7 = 0x63d14078; otherwise to the photo code 0x6384fe8c.
  - 0x63d12f9c picks a type: from the focus area mode; then 6 if the face window +0x5c is valid; then 7 if the object window +0x48 is valid **and byte +0x4e of the tracker record (0x63b57f78) is 0**.
  - 0x63d132f4 (table 0x63d1333a) turns the type into a window: 6 = face +0x5c (moved onto the eyes), 7 = tracked object +0x48, the others = area windows +0x34 / +0x20. The type is kept in one byte, **0x642c3e2e**.
  - **+0x4e = 1 means "the tracked subject has a visible face"**: `FeatureMonFace::Execute` 0x63dab46e runs after each face calculation -> 0x63b2a3b8 takes the face that object tracking is attached to (flag +0x21) and sends its box as event 6 -> BT tracker table 0x64726270, event 6 = 0x63db00c0, stores it at tracker data +0x1c8 -> 0x63da7328 / 0x63b1e3ac -> 0x63dab526 writes the record with +0x4e = 1.
  - So with a visible face the eyes win; when the face is gone the object box takes over. A "face first" patch is probably not needed.
  - The display code agrees: 0x63bd8a24 hides the object frame while +0x4e is 1.
  - **Still open:** the send runs only when byte +0x190 of the face data is set (it comes from controller flag +0xfa, 0x63b22650; I did not find what sets that). If it is off, the object box would win over the face. The byte 0x642c3e2e on the real camera settles it (6 = face, 7 = object).
  - I first wrote here that a tracked object always beats a face. That was wrong: I had guessed +0x4e to be "still locking on".
- **Sony's manual for this body** (https://helpguide.sony.net/ilc/1720/v1/en/contents/TP0001653126.html): Center Lock-on AF is off only in MF, with digital zoom, with animal detection, in 120p/100p movies and in S&Q at 120/100 fps.
  Its hint says the subject can be chosen by touch on the monitor with Touch Operation on. So **tap to track in normal video is probably a setting, not a mod.** Not tried on the camera.
- Touch focus in movie (`TOUCH_SPOT_FOCUS`, refocus point +0x680/+0x682/+0x684) is a separate path. The readers I opened (0x637f601c, 0x637f6234) only pass on a counter and a position; I saw no tracking start there.

### Handing over (READ)
| From -> to | Rule | Where |
|---|---|---|
| face -> object | the detector loses the face, the tracker is still valid | 0x63b1e68c |
| nothing -> object | tracker valid, no entry: a new one is made | 0x63b1e68c |
| object -> face | a detected face takes over after more than 8 frames if it overlaps the tracked box | 0x63b1e8c4, 0x63b1e1ec |
| object -> gone | tracker no longer valid | 0x63b1e68c |
| face -> body | the body holds the place of the lost face until a counter runs out (stills only, no body finder in movie) | 0x63b14938, 0x63b14a8c |
| face -> eye | in movie the face window moves onto the eyes | 0x638434f8-0x63843674 |

## 4. Other subjects: no
- A search of all text in the core for bird, insect, vehicle, car, train and similar gave nothing. The UI knows only "animal" and "object tracking".
- Only human bodies are named (`[DRT] HumanBody Detect num`). `sa_udrt.bin` (114 KB) is a second body-type program; its use is unknown.
- Running our own network: programs load by number (0x63797624, 0x63797688, 0x6379228c, 0x6379316c, 0x63794044, 0x63b307bc), but no description of
  the accelerator's instructions or program format was found. Not realistic now. Swapping only the body dictionary (53 KB) would need its format, also unknown.

## 5. Numbers for holding a subject
All in RAM after start (table A = property 0x60000 at 0x64638698, B = 0x60001 at 0x645cc530, loader 0x63b58b0c). READ, unless marked.
**Not RAM only (READ):** the core writes both tables back to the saved settings when it ends (end function 0x635e4150 -> 0x63926424 -> 0x63b58b68, 8 tables). A changed byte could survive a battery pull.
A mod should put the old value back before the power switch goes off, or change the code that reads the byte instead.
| RAM address | Shipped | Meaning |
|---|---|---|
| 0x64638745, 0x64638746 | 4, 4 | penalty for distance from the centre, across and down |
| 0x64638747 | 8 | reward for face size |
| 0x64638748 / **0x6463874b** | 100 / **0** | penalty for a fast-moving face: stills / **movie (off)** |
| 0x64638749 | 120 | bonus for a registered face |
| 0x6463874a | 15 | speed assumed for a new face |
| 0x64638778 | 8 | frames before a face may take over from the object |
| 0x64638779, 0x6463877a | 0x40, 0x20 | overlap factors 4.0 and 2.0 for that takeover |
| 0x645cc5ff-0x645cc601 | 165, 120, 108 | score a small face needs |
| 0x645cc5f0-0x645cc5f5 | 03 3c 1e aa 80 80 | steadiness of the main face (used 0x63b1d66e); meaning is a GUESS |
| 0x6461ad07 | 0x30 | smallest face (of 640) for moving the movie window onto the eyes |
- Face choice (0x63b1d31c, READ): score = size x 8 - distance from centre x 4 + bonus - speed x weight. A touched face beats every score, then registered faces.
- Tables are copied into a working block (0x63b2beb4), so a change may take effect only at the next detection start. GUESS
- In code, not RAM tables: 8 faces, 24 and 40 of 640 minimum widths. A RAM mod can still patch these instructions.
- **Not found:** one plain "keep a lost face for N frames" number. Only the body-hold counter (0x63b14938) and the 8 frames above.

## 6. Present but off
| Item | State | Where | |
|---|---|---|---|
| Body finder in movie | off by one branch | 0x63b33d86 | READ |
| `ZpdWholeDetection` (phase map over the whole picture, for telling the background) | off = 0 | 0x63ce0558 | value READ, meaning GUESS |
| `AstraRosetta` | off = 0, purpose unknown | table 0x63ce055c, entry 1 | READ |
| Force bit of the body finder (search the frame centre when there is no face) | off = 0 | 0x645cc530+0xac | READ |
| Speed penalty for faces in movie | 0 | 0x6463874b | READ |

## Best three chances
1. **Body finder in movie.** 0x63b33d86: `5d b9` (cbnz) -> `0b e0` (b 0x63b33da0). It should hold focus when a person turns away (GUESS). One halfword, but the
   accelerator load is unknown and the body must be shown to reach the movie AF. The force bit (0x645cc5dc) is a second, separate trial.
2. **Tap a thing in movie and follow it.** First try Sony's own way with no patch: `TOUCH_SCAN` 0x752c with x and y. Only for automatic start from the AF area:
   0x63bd75f6 `31 bb` -> `00 bf`. Movie AF does read the tracked window (section 3); watch byte 0x642c3e2e while testing.
3. **Animal eyes in movie.** Free 0x4e1 and add the new code at 0x63843692 (section 2). Most work, most visible gain for pets.
Cheap extra (but see section 5, that byte is saved): 0x6463874b from 0 to about 30-100, so that a passer-by does not take the focus in movie. The range is a GUESS.

## Not settled
Rate of each finder; controller flag +0xfa (it decides whether eyes win over the tracked box, section 3); what the UI does to 0x97b0, 0x752c and the animal target in movie;
name of setting +0xec; crop and zoom; what the UI's second animal switch (0xc13f, libObj 0xa83e24) does; programs 0x3f, 0x31, 0x08.

### Added later the same evening: would a body found in movie reach the focus? (READ, nothing run)
- The firmware calls it "complemental person" (`[CompFace]`): 0x63b14f10 creates the real one when product switch 8 or 5 is on, otherwise an empty one. No movie test there.
- 0x63b338bc turns the found body into a face entry with an ID in the **same face list** (object +0x478) that feeds the face window of movie AF. No movie test there either.
- The two switches on that path, traced 23:45 (READ): bit 0 of object +0x22f is byte +0xc0 of table 0x60001, shipped as 3, so **on**, the same in every mode.
  Object +0x83 comes from 0x63dc46a4: setting +0x17c must be 1 or 2, setting +0x178 must not be 0xa, then a byte of the mode table (+0x90) decides.
  Those two settings look like focus mode and focus area (GUESS). No movie test there. The mode-table byte in movie is not read.
- Also needed: a body result (+0x3648), which only the finder itself delivers.
- So the start gate 0x63b33d86 is the only movie block seen. Whether the accelerator can carry it in movie: only the camera can show it.
