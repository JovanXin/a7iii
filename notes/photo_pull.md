# Photo pull: why it stands at 4, and why there is no mod
27 Dec 2026, firmware 4.04. Read from the chip's program, simulated with Sony's own routines, compared with the clips. Nothing here ran on the camera. Scripts: t/photo_pull/.

## 1. The 4 is Sony's own constant [code + clip]
- Chip 0x100e, 2000 times a second: while an axis's pan flag (0x11208+axis) is set and the gyro's rest value is known (0x11686+axis), it holds that axis's photo strength 0x11420 / 0x11424 at 0xFFFC0000 or stronger (0x108a). 65536 - 0xFFFC = 4. The constant is in the program, not in the settings. 0x11418 / 0x1141c have the same with 0xFFFA (0x46ee) = 6.
- Without the flag it relaxes to the page 16 cap (2), but slowly: above the threshold 0x133bc (FFF7) the rate is 4 (0x1336b). From 4: 3.79 after 1 s, 3.60 after 2 s, 3.15 after 5 s, 2.80 after 8 s. The display cuts to whole numbers, so 4 becomes 3 only after about 6.2 s without a pan flag.
- The pan flag is in the logs: packet id 8, bit 1 of byte 0x45 (up/down) and 0x3f (left/right). It is set all the time in hand-held clips: the longest pause in C0003, C0004 and C0021 was 2.5 s.
- **Proof, C0020 (calm, 7 s without a flag). The value does fall to 3; the earlier "4 in all clips" missed it.** The clip's flags fed to Sony's real routine:

| Change | measured | simulated |
|---|---|---|
| left/right 4 -> 3 | 6.41 s | 6.39 s |
| up/down 4 -> 3 | 6.47 s | 6.46 s |
| left/right back to 4 | 7.41 s | 7.39 s |
| up/down back to 4 | 7.56 s | 7.56 s |

So the camera's cap, threshold and rate behave like our stored copy, and the 2000 calls a second are right. Different settings are NOT needed as an explanation.
- The settings are copied into the working blocks by 0x125a 60 times a second (slow step 0xc640), so a changed page would act at once. 0x125a does not reset the live value, counter or remainder unless 0x11a21 is set.
- While exposing (0x1190c = 1) both strengths are frozen.

## 2. Correction: "6 = video, 4 = photo" was wrong [code; last link inferred]
The signal processor has four blocks with the same layout: first strength +0x04, second +0x14, input +0x64, output +0xac.

| Output | first strength | second strength |
|---|---|---|
| live view 0xff3fe0b0 / 0x160 | 0x11408 / 0c (settles at 48) | 0x11410 / 14, from table 0x1051a: 84 in the centre, 122 half way, 1064 at the limit |
| photo 0xff3fe210 / 0x2c0 | 0x11418 / 1c = the "6" | 0x11420 / 24 = the "4" |

- The chip starts the signal processor once per step (0xc178), so strength / 65536 x 2000 = pull per second. Live view: 2.6/s in the centre. Measured in calm C0020: 2.8 +- 0.3 and 3.7 +- 0.2 where the table gives 3.2 and 4.7. Near the edge the fit is too weak to compare (3.3 against 10.4), and the clips with much panning do not fit.
- **Photo: 6 is about 0.18/s, 4 about 0.12/s, together at most about 0.3/s. Not the 1.3/s used in our earlier estimates.** Those came from scaling live view's pull by 4/6.
- Not proven: what the signal processor does inside. Its program is not in the file.

## 3. What a page 16 change would do [simulated]
Sony's sender and the chip's receiver, only 0x133b8..bd changed (cap FFFF, threshold FFFF): two messages, (16, b8) and (16, bc); in the chip's settings only 0x133b9 and 0x133bd change; sending the stock bytes restores them.

| After a pan | stock | up/down changed | left/right |
|---|---|---|---|
| 0.5 s | 3.89 | 2.54 | 3.89 |
| 1 s | 3.79 | 1.79 | 3.79 |
| 2 s | 3.60 | 1.21 | 3.60 |

- Changing the cap alone does almost nothing (3.67 against 3.79 after 1 s). The threshold matters; the rate bytes need not be touched.
- **These bytes are up/down only. Left/right has its own copy at 0x133c8..cd**, outside the bytes this task allowed.
- The value cannot reach 0 with cap FFFF: it ends at 1.

## 4. What it would bring: too little [calc]
Real shake of C0001's calm parts, 33 mm, Sony's 350 um lens limit (travel.md section 2), BOTH axes changed, strengths simply added (this overstates the effect):

| Second strength 4 -> 1 | 1/8 s | 1/4 s | 1/2 s | 1 s |
|---|---|---|---|---|
| sensor starts centred | +0.09 stop | +0.14 | +0.01 | 0 |
| sensor already at work 0.25 s | +0.25 | -0.05 | -0.01 | 0 |

4 -> 2 gives +0.06 to +0.15 at 1/8 s and -0.03 to +0.09 at 1/4 s. With up/down alone it is less. The model's own error is larger than this. The earlier "+0.5 stop" does not hold.

**So no mod was built.** The change does alter the live value, but it would write to the stabiliser chip's settings for a gain nobody could see.

## 5. Drift
Pull hardly fights gyro drift during an exposure: at 0.3/s it takes away about 14 % of a drift in 1 s, at 0.03/s about 1.5 %. A gentler pull would also keep more of what built up BEFORE the photo.

## 6. Does Sony save page 16? [code, not exhaustive]
- Item 0x170010 is in one list (0x646fb998), read by the loader 0x6386d484 (item -> copy -> sent copy).
- The camera's copy is used by the sender's list, by an address translator (0x6387f120), and by 0x6387cd12, which copies it into a block of data together with other pages. Where that block goes was not traced: it could end up in debug data or in a photo's hidden data.
- No code was found that writes the copy back to the settings. Not every indirect way was followed.

## 7. What would reopen this
A recording of a real photo of 1/2 s or longer, camera still for 3 s first, with packets id 6 (0x40..0x47) and id 8 (0x3f, 0x45, 0x7a, 0x7c) during the exposure:
1. The wanted place must drift back to the centre by clearly more than 0.3 of its distance per second (1/s or more). Then section 2 is wrong and the mod is worth a new look.
2. The photo words must stay still during the exposure, and be 4 or 3 before it.
3. It needs left/right too (0x133c8..cd).
