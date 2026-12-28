# How fast can the A7 III's motion data be recorded? (firmware 4.04, read only, 26 Dec 2026)

Addresses 0x63…/0x64… are those of `fw404/av-cam.bin` (virtual; physical = minus 0x60000000). Addresses with five digits marked "chip" are those of the stabiliser chip's own program (section 3). **[code]** = read in Sony's code, **[log]** = seen in the two real logs C0001 and C0002 (both 1080p59.94), **[open]** = not proven. Nothing here was tried on a camera, and nothing was sent to the chip.

## 0. In short
| Where | Turning speed up/down + left/right | Tilt | Sensor place (real) | How |
|---|---|---|---|---|
| Video, any fps (24/25/30/50/60/100/120p) | 60/s (+ a second, finer reading 3 ms earlier) | 60/s | 240/s | reading only, as Motion Log does |
| Photo mode, live view and half press | the same | the same | the same | reading only |
| **Photo mode, around each release** | **500/s** (fine, up to ±22 °/s) | 60/s | 240/s, and 500/s inside the fast record | reading only: the chip adds the record by itself |
| Video, faster | 250 or 500/s would be possible (up to 1000/s with a shorter record) | lost, or only an older 60/s copy | 240/s, and 500/s inside the record | needs a settings command to the stabiliser chip: **not built** (section 6) |
| Inside the chip | 2000/s | 2000/s | - | never leaves the chip at that rate |

(60 = 59.94; with the camera set to PAL 50, and 200 instead of 240.)

## 1. Photo mode: the same data at the same rate [code]; not yet seen on the real camera [open]
- **Ring (number PA 0x0460efaa, 16 x 20 bytes from 0x0460efb2) and packets (PA 0x040bd9b0 / a30 / ab0 / b30) are filled in photo mode in live view with no button touched, half pressed, and during an exposure.**
- Why: the exchange with the chip is started by the camera's V clock handler 0x639501bc -> 0x6392f3f4 (at 0x63950628..0x6395063c), which sets two timers (8 and 9) that fire four times per V. On the whole way (0x6392f318 -> 0x638d3788 -> 0x638763e8 -> 0x638758d0 start; 0x63875ac8 -> 0x63879174 parser -> 0x63877dc0 ring writer, only for packet id 8) there is **no test of the camera's mode**; the only switch is a service bit ([GOT+0x49f8 block]+0x1f bit 1).
- The camera core depends on it in every mode: its main step HS_Main (0x63951780, four times per V) waits for the chip's flag ("HS_Main: BONOBO flg timeout", 0x63951f80). The request builder 0x63874280 has its own cases for live view / half press (sub modes 1, 2, 0x11, 0x12, 0x20, 0x21) and for the still-exposure states 0x507, 0x508, 0x509, 0x513.
- **Gravity (packet id 6, 0x5a/0x5c/0x5e) comes in photo mode too [code of the chip]:** the chip reads the sensor in every one of its 2000 steps a second (chip 0x10f4a -> 0x8a26) and copies it into the packet once per V (chip 0x2104 -> 0x27f2 -> 0x2bc4 -> 0xa70c). The only condition is a settings bit (chip 0x13218 bit 0, set in the camera's settings) and "not factory mode 0x46"; there is no test for photo or video. Axes of the sensor itself: 0x5a = Z, 0x5c = Y, 0x5e = X (chip 0x8a26); 16384 = 1 g. In both clips, camera held upright: 0x5c about -16100 (the up/down direction), 0x5e -1240 / -1550 (changes when the camera tilts sideways), 0x5a about 0 (changes when it nods) [log]. The sensor looks like ST's LIS2HH12 (id 0x41, set to 800 values/s, 50 Hz filter, ±2 g).
- **What can still differ:** while the camera changes mode, sleeps, or shows pictures (playback, menu over a stopped live view) the V clock can stop or restart, and then nothing new arrives. A mod that waits for calm must **look at the ring number: if it has not moved for 100 ms, treat it as "no motion data" and let the shutter through.** Use gravity only if a^2+b^2+c^2 is near 16384^2.
- Sony's own picture-motion check ("sMod") reads this ring (0x63b166e8 -> 0x638d40e0 -> 0x63d23ca6 -> getters 0x63877e74 / e94 / eb8 / ee8 / ed0). Whether it also runs in photo mode was not traced.

## 2. Who sets the pace: V, not the recorded fps [code], 59.94 proven [log]
- V is a free-running clock (unit 3) with three periods only (0x63931b28, in half microseconds): 0x8257 = 59.94/s, 0x9c40 = 50/s (PAL), 0xa2ec = 47.95/s (true 24p; whether the A7 III's 24p uses it is [open], then it would be 48 instead of 60). It never goes above 59.94: at 100p/120p the picture runs faster, V does not.
- Four exchanges per V (interval = period / 4, 0x64346dc8), always ids 5, 6, 7, 8. The chip answers with "received id + 1", kept within 5..8 (chip 0x23b8): **ids 1 to 4 do not exist.** 128 bytes at 12 MHz take 85 microseconds of the 4.17 ms.

## 3. The chip itself (new: its program was in the update)
- `BONOBO.BIN` (172,144 bytes) in the FAT area of the camera's system disk (`emu/data/emmc.img`, area at 0x2400000). Two programs of 80 KB for a Renesas H8S processor plus tables for a built-in signal processor. Program A (file 0x70) is the one in use: its packet layout, settings and the marks in the real logs all fit it. Disassembler and listing: `t/gyro_rate/h8.py`, `h8_A.txt` (Sony's code: never commit).
- **Fast step: 2000 per second** (chip 0x4e98: timer = 27 MHz / 2000, value at chip 0x10518; interrupt 37, chip 0x10db0). Each step reads up/down and left/right (chip 0x7a20) and tilt (chip 0x42fa).
- **Slow step: 60.00 per second on the chip's own clock** (chip 0x4ea8: 60; interrupt 38, chip 0x10fa0), not in step with V.
- Proof of both from the real logs [log]: the second tilt value (made in the slow step) slides against the pictures by 0.062 and 0.064 pictures per second (60.000 against 59.940 gives 0.060; resampling gives 0.058..0.064); and the fast record's fill marks (section 5) only fit 490..590 records/s with the divider 4 that stands in the record itself, so 2000 steps/s.
- Sensors: up/down and left/right twice, a digital one (1/16.4 °/s per step, the main value) and an analogue, finer one (5.45 times finer, 12 bits, ends at about ±22 °/s); tilt analogue, 12 bits.

## 4. What the packets hold and when it was taken
| Packet, place | What | Taken |
|---|---|---|
| id 8 0x2a, 0x2c | up/down, left/right, digital sensor; the newest of the 2000 values, **not an average** (chip 0x23fe) | when id 8 is sent, at most 0.5 ms old |
| id 8 0x5c | tilt, also a single value | the same |
| id 8 0x0c, 0x0e | the finer, analogue up/down and left/right (chip 0x111f0/0x111f2), **same sign** as 0x2a/0x2c, 5.45 times as fine | 2.9 to 3.0 ms before the main value |
| id 6 0x4a | tilt again, copied by the slow step (chip 0xdbb2) | **anywhere from 0.2 to 1.2 pictures earlier; the moment slides through a whole picture in 16 s** |
| all four 0x30, 0x32 | real sensor place (chip 0x2bb0) | when the packet is sent: 240/s |
| all four 0x7a, 0x7c | wanted sensor place (stops at ±938) | newest value, 240/s |
| id 5 0x3a | sensor turn | about when id 5 is sent |
| id 6 0x5a, 0x5c, 0x5e | gravity | once per V |

- **0x0c/0x0e: Codex is right, my earlier "high-pass filtered" was wrong.** Same turning speed, same sign on both axes, gain +5.45 (up/down) and +5.46 (left/right), 3.00 ms earlier in both clips (an earlier version of the table said "other sign": wrong), no filter to be seen (weight of its own last value -0.02..-0.31), cut at ±2000 steps around a zero error. It is a separately taken value, but in these clips it adds almost nothing: guessed from the 60/s values alone on held-out parts, only 1.2..1.5 steps are left over (0.05..0.09 °/s, noise level). The two moments lie 3 and 13.7 ms apart, so it does not double the rate.
- **0x4a must not be used as a sample at a fixed moment.** Placed at n+0.5, as the first reader did, it changed the tilt by up to 0.6..0.7° (about 10 pixels at the edge of a 1920 picture, 1.8 rms): real jitter. Leaving it out (as the reader does since 23:08) is right; it adds nothing even when placed well.
- Because the values are single readings, shaking faster than 30 Hz (engines, wind on a gimbal) folds down into the 60/s data. Neither clip has any to speak of.

## 5. The chip's own fast record (the "collector" 0x63877370)
- **Where:** in the same four packets. Byte 0x04 = number of 16-bit words from 0x06, byte 0x05 = number of words in a second place (id 5 0x3c, id 6 0x34, id 7 0x4c, id 8 0x56). Order in time: id 5, 6, 7, 8, first place before second. Room: 20 + 20 + 3 + 19 words in the first places, 94 per V in all.
- **One record = 8 words** (chip 0x305a): wanted place up/down, left/right, turn; the three position sensors; then **the fine turning speed up/down and left/right** (chip 0x30a4..0x30d0: 0x111f0 and 0x111f2, value x 16, lowest 4 bits: step of the release for the first, divider / 4 for the second). My earlier reading of the last two as "unknown" was wrong.
- **When:** the chip's settings byte chip 0x13283 is 0xff (camera settings item 0x170005, +0x83) = "by yourself": the record runs **only during a still release** (chip 0x6ade, steps 1 to 5 and 7 of the release: before, during and after the exposure). Divider by exposure time: 500/s up to about 1/6 s, then 250 (to 1/2.8 s), 125 (to 0.7 s), 62.5/s for longer ones. (That 0x1000 means 1 s with 0x100 per stop is my reading of 0x118c4; it fits, because the longest exposure of each step then gives the same 88 records.) It starts when the camera prepares the shutter (0x6387e72c picks one of three signal lines) and ends when that line goes off; see the next part.
- **In video it is off:** both counts are 0 in every packet of both clips [log].
- **It has run on this very camera [log]:** both clips still hold the rest of such a record (28 minutes apart, the same words), all with divider 4. The fullest packets ever (16 words in the second place of id 5, 4 in id 7) come out exactly when a record of 8 words at 500/s is played through the chip's packing (`t/gyro_rate/fill.py`: only 490..590/s fits).
- **In the rest of the record** (eight records, 2 ms apart) up/down turns at -13.2..-14.4 °/s, left/right at only 0.3..0.4 °/s. The wanted place does **not** follow that: up/down it moves 2750 steps/s towards the centre, left/right 3600 steps/s through the centre. (In the clips it goes with the turning speed, about +1000..1400 steps per degree up/down and +500 left/right, with a pull back to the centre; weak fits.) So at that moment the stabiliser was going back to the centre; whether because it took the movement for a pan or because it centres before the exposure is [open]. My earlier "follows it, about 200 steps per degree" had the wrong sign.
- **Nobody uses it in normal life:** the camera's side stores it only when the service tool switches it on (debug block 0x6430f914 +0x95; written by nothing in av-cam.bin). The layout comes from settings item 0x170000 (+0x98..0x9f, chosen by +0xa3 = 0x10). No command configures it.
- For us: **a reader that looks at the four packets 100 times a second gets the whole 500/s record around every photo, by reading only.** [open]: not yet logged on the camera with a photo.

### 5b. What marks the exposure (for Calm Trigger)
Everything here is read from the code [code] unless marked; nothing has been seen on the running camera yet.
- **Step 4 = exposing, only 4** (chip 0x58f8). 1 to 3 = before, 5 to 7 = after, 0 = nothing running. (2 = shutter closing and 6 = shutter opening are guesses.) A step changes only at an edge of one signal line (chip 0x5566..0x5586), looked at every 0.5 ms; no time and no command moves it. The step stands in no other packet field that I found.
- **Which line:** mechanical shutter and electronic first curtain: the hardware exposure line (port 0xff414000 bit 3). Silent: a line the camera's program sets (0x53cc..0x5404). Which moment of the curtains the hardware edges stand for is [open].
- **Steps to expect:** electronic first curtain 3, 4, 5, 7; mechanical 1, (2), 3, 4, 5, 7, in a burst again from 1. Step 6 is never recorded; once the chip has seen its first pulse (0x11922), 1 and 2 are left out too.
- **Trap, silent with SteadyShot on: step 4 never comes, the steps stay at 3 or lower.** The camera (0x6387e8dc) tells the chip "kind 3" but leaves the line up that was chosen before, and the chip then waits for another line that nobody raises. The record still runs: first photo from the preparation to the end of the exposure, later photos of a burst from about 9 ms before the exposure (a timer of 9000 µs, 0x63917c20) to its end. (That the switch 0x638d5080 is "SteadyShot on" is a reading from Sony's order of the names.) Silent with SteadyShot off: 3, then 4 while exposing, also about 9 ms early; 5 and 7 are not recorded.
- **Every photo, Lo and Hi alike:** each photo is a capture of its own and passes the same stages: 0x639017b8 "CaptureReq" -> 0x63901950 -> 0x6387e72c (chooses the line, only for the first photo; the line then stays up until the burst ends), then 0x63961770 -> 0x6387e8dc (exposure time, silent or not), 0x6387e4e8 (start), 0x6387e58c (end). Nothing in them asks for the drive mode.
- **The last entries come late:** the chip keeps up to 8 records and empties them into the next packets whatever the step (chip 0x34d6), so read on for two or three packets after the end.
- **Plain variables in av-cam (PA), written only by the routines above:**

| PA | Meaning |
|---|---|
| 0x046810e6 = 0 and 0x046810e9 = 1 (bytes) | **exposing now**; 1 and 1 = prepared, 0 and 0 = over or none |
| 0x0460f15e (halfword) | how many real-place readings (4.17 ms each) fell into this exposure; starts at 0, stands still from the end until the next photo is prepared |
| 0x0460f136, 0x0460f14a (10 halfwords each), next place 0x046810e8 | the last ten real places up/down, left/right |
| 0x0432f384, 0x0432f3a8 | number of the release (SeqID) and of the photo in it (ExpCnt; goes up when the photo is set up, before its exposure; one down when cancelled) |
| 0x04685bba (byte) | release running, 1 over a whole burst ("Capturing") |
| 0x046810e5 (byte) | this photo is silent |
| 0x043102d8 (halfword) | exposure time code: 0x1000 = 1 s, 0x100 more per stop shorter (my reading) |

  The two flags are set by the camera's program, so they are some ms off the real shutter; how many is [open].
- **The state word 0x6460ef30 is no exposure marker.** It is a mode of the display side (four kinds of still release: 0x507, 0x508, 0x509, 0x513), copied once per V (0x63874280). Whether it leaves these values between the photos of a burst is [open].
- **Units of the 8 words:**
  - Words 6, 7 (up/down, left/right), shifted right by 4 with sign: +5.45 x the main speed, same sign on both axes, 0.0112 °/s per step, ends at ±22 °/s [code: same memory as id 8 0x0c/0x0e; factor and sign: log].
  - Words 0, 1 = the numbers of 0x7a, 0x7c (chip 0xbbda..0xbcd8: halves of the same values). The chip can swap signs here (0x13130 bits 1 and 0); in our copy of the settings the byte is 0x8c = not swapped. Word 2 (turn) is swapped.
  - Words 3, 4 = two up/down sensors: their mean is the real up/down place (2.5 to 4 steps from word 0), half their difference is the turn x 0.365. Word 5 = the real left/right place (15 to 17 steps from word 1, which was moving 7 steps per record). Same units as 0x30/0x32 [log: three entries of the one leftover record; the naming is a conclusion]. 0x30/0x32 follow 0x7a/0x7c with gain +1.00 to +1.01 [log].
- **Rule for a mod:** not silent: add up the entries with step 4, and only trust them if their number x 2 ms (x the divider / 4) fits the exposure time. Silent: take the last entries of the record, as many as the exposure time needs, or the time window of the two flags. If neither fits: the 60/s list.

## 6. Asking the chip for more: described, NOT built
- The request (0x640bdbb0) has a settings command: +0x2d page, +0x2e address, +0x2f 0xff write / 0xfe read, +0x30..0x33 four bytes (chip 0x8eaa). Pages 4 and 5 = chip 0x13100 and 0x13200; others reach the signal processor's own memory.
- **Sony's program uses it live:** once per V 0x6386d6fc compares its copies of the settings pages (table 0x646fb9f4) with what the chip has (table 0x646fba50) and sends any difference. So one changed byte in the camera's working memory ends up in the chip.
- What it would take for video: page 5 copy at 0x6467ff57, byte +0x83 (PA 0x0467ffda) from 0xff to 0x3f = "always on" (250/s, as +0x84 is 8), and +0x84 (PA 0x0467ffdb) from 8 to 4 for 500/s. The packets could carry about 900 records/s of 8 words, or 1000/s of 4 words (kind 6: fine up/down, fine left/right, slow tilt copy, step). The addresses are worked out, not tested.
- What it would cost and risk:
  - The tilt value (id 8 0x5c) is no longer sent in that mode (chip 0x244c) and the record is written over its place: the camera's own list would hold wrong tilt values, and we would lose the 60/s tilt. At full load (1000/s) the record also covers the gravity values and the second tilt value in id 6 (0x34..0x61).
  - The fine sensor ends at ±22 °/s; quick pans go beyond it.
  - The byte itself is only used for packing the packets (all six uses read: chip 0x2446, 0x2a2a, 0x2ff6, 0x34d6, 0x6ade, 0xbcde), not for moving the sensor. But the extra work falls into the chip's 0.5 ms step, always instead of for a fraction of a second, and Sony never runs it that way.
  - **The same path carries the control gains of the sensor's motors. One wrong address or byte could drive the sensor against its stops.** The change itself should be gone after switching off: in the code I have read, nothing saves page 5 to the camera's settings. The other way, changing the stored settings item 0x170005, would be lasting and is ruled out.
- Other ways, all worse: factory modes (+0x06: 0x97, 0xeb, 0xdf, 0x46 ...) move the sensor and save calibration for good; more exchanges per V would need changed program code in the step that the whole camera core waits for.

## 7. What more speed would bring for the video [log]
- Movement in °/s (rms) by band, C0001 up/down: 6.4 (0-5 Hz), 1.6, 1.6 (10-15), 0.25 (15-20), 0.15, 0.15 (25-30 Hz); the others look alike (tilt a little more at the top: 0.4..0.6). Hand-held shake ends at about 15 to 20 Hz.
- What 60/s misses, measured 3 ms away from the main value: about 0.05..0.09 °/s, a few hundredths of a pixel (35 mm, 1920 wide). Halfway between two values it can be somewhat more; that was not measured. Vibration above 30 Hz would fold into every band, so the 0.1..0.15 °/s left at 25-30 Hz also limits how much of it these clips can hold. **A faster recording would not make these two clips visibly calmer.** It would matter with fast vibration (car, motor).
- The 240/s sensor places cannot stand in for a faster turning speed: guessed from them, the error is as large as the signal.

## 8. Reading without losing any
- V is never above 59.94/s, so every packet stays 16.7 ms (PAL 20 ms) in memory, at 24p as at 120p. **100 looks a second from Linux (10 ms) are enough in every mode**; a half-written packet shows in its checksum (xor of all words = 0x0f0f), then look again at the next tick.
- For gaps: the ring keeps 16 pictures (267 ms) of turning speed, tilt and wanted place; Sony's list of the last ten real places (up/down 0x6460f136, left/right 0x6460f14a, next number 0x646810e8) keeps 41 ms.
- C0001 found 924/910/918/929 of 939 packets, C0002 3906 of 3928.

## 9. To check on the camera, reading only
1. PA 0x04346dc8 = 8341 at 59.94 V/s (10000 PAL, 10427 true 24p); PA 0x04346db8 counts 0..3. Once each at 24p, 30p, 120p and in photo mode.
2. Packet log in photo mode with a few photos: bytes 0x04/0x05 of the four packets must become other than 0 around each release, and the records must join up.
3. For 5b: one photo at 1/10 s each with mechanical shutter, electronic first curtain, silent (SteadyShot on and off), then a short Hi burst. Log the four packets, the two flags and 0x0460f15e every 5 ms: which steps come, how many entries have step 4, how far the flags are off.
4. PA 0x0467ffda reads 0xff (and 0x0467ffdb 0x08).

## 10. Tools (`t/gyro_rate/`)
`h8.py`, `h8_A.txt` (the chip's program), `lo.py` (rest of the fast record in the clips), `fill.py` (rate from the fill marks), `drift4a.py`, `drift4b.py` (sliding tilt value), `q3.py`, `hf1.py`..`hf4.py`, `coh.py` (what each value adds), `sg2.py`, `sg3.py` (sign, gain and lead of the fine speed), `sg5.py` (how the wanted place follows the turning), `sg6.py` (units of words 0 to 5).
