# The half-size RAW of the A7 III (CXD90045, firmware 4.04): formats 1 and 4

Worked out on 28 Dec 2026 from the pictures RAW Test took on the real camera (RT0005K1, RT0006K1, RT0006K4, with RT0006K0 as the uncompressed picture of the same scene). Reader: `tools/rawvideo/half.c` and `half.py`, test: `test_half.py`. I found no public description of this format.

## In short
- 16 neighbouring pixels in 8 bytes: half a byte per pixel, always. A line of 4352 pixels has 2176 bytes.
- Ten-bit numbers. **Format 4** is straight: number x 16 = the usual 14-bit scale, black 32. **Format 1** has a curve in front, black 128, and keeps the full 12 bits in the shadows.
- It guesses each pixel from finished neighbours and stores the difference in a code of variable length. When a block gets too long, the camera drops low bits. Spare room is filled with as many of the dropped bits as fit. Where even that does not fit (small bright lamps against the dark), the block holds sixteen plain, coarse numbers instead.
- **Every column of 16 pixels is one chain from line 0 down. There is no restart: a picture saved without its first lines cannot be read.** Lines may only be left out at the bottom.

## One block (one line of one column)
A 64-bit word, little-endian, read from the top bit down. Even lines are R G R G, odd lines G B G B.

| Part | Bits |
|---|---|
| 1 | 1 = a block as described here; 0 = a plain block, see below |
| level Q | `1` = same as the block above; else `0` + 3 bits r: Q = r if r < Q above, else r + 1 |
| mode M | the same way, 0 to 8 |
| 16 differences s, pixel 0 to 15 | Exp-Golomb: z zeros, then z + 1 bits = k + 1; k odd: s = -(k + 1) / 2, k even: s = k / 2 |
| spare bits | the dropped bits of the pixels, highest first: one round over all pixels per bit, in the order 0 15 1 14 2 13 3 12 4 11 5 10 6 9 7 8 |
| rest | zeros |

Above line 0, Q and M count as 0. Line 0 follows the same rules, and the lines above it, which do not exist, count as 512. In the 955 real pictures it holds mode 8 (253,023 blocks), mode 0 (6,654) and plain blocks (83); other modes there are not seen yet. (Until 28 Dec, 17:40 this page said that line 0 always uses mode 8. That was wrong; the other A7 III session found it in the real film.)

## A plain block (first bit 0)
- After the 0 come the highest bits of the sixteen pixels, pixel 0 first: 4 bits each, only pixel 8 has 3. 1 + 15 x 4 + 3 = 64.
- value = the bits, moved up to their place, + 2^(u-1) - 1 + e, with u = 6 missing bits (pixel 8: 7).
- e = 1 when the last bit of the word is 0, else 0; the same e for all sixteen pixels.
- Nothing is guessed. Q and M stay as they were: the block below goes on from the last normal one.
- A word that is completely zero does not occur in 955 real pictures; the reader counts it as broken (empty memory).

## The value of a pixel
- step = (guess >> Q) + s. With "left neighbour" as the guess: step = step of pixel i - 2, plus s.
- N = spare bits this pixel got, R = their value, u = Q - N = bits still missing.
- value = (((step << N) + R) << u) + fill. fill = 0 if u = 0, else 2^(u-1) - 1 + e.
- e = 1 if s < 0, 0 if s > 0. If s = 0: e = 1 when bit 1 of (number of spare bits in the block) is 0, else 0.
- This value, fill included, is also what later lines guess from.

## The guess
Green looks one line up (y - 1), red and blue two lines up (y - 2); a line that does not exist counts as 512. "i + d" = the pixel d columns away.

| Mode | Green | Red and blue |
|---|---|---|
| 0 | mean of i - 1, i + 1 | i = 0, 1: same column; else left neighbour |
| 1 | mean of i - 3, i - 1, i + 1, i + 3 | mean of i - 4, i - 2, i, i + 2 |
| 2 | i + 1 | i + 2 |
| 3 | i + 1 | mean of i, i + 2 |
| 4 | mean of i - 1, i + 1 | same column |
| 5 | i - 1 | mean of i - 2, i |
| 6 | i - 1 | i - 2 |
| 7 | i mod 4 < 2: i - 1; else mean of i - 3, i - 1 | i - 4 |
| 8 | i = 0: column 1; i = 1: column 0; else left neighbour | i = 0, 1: same column; else left neighbour |

- Means of two round down. The mean of four rounds to nearest: (sum + 2) >> 2.
- Only pixels of the same block column count. Modes 0 and 2 to 7: left of the first pixel of that colour, take the first; right of the last, mirror at the last.
- Mode 1: the window of four moves right in steps of 2 until it starts inside the block; to the right it mirrors. Exception: green at i = 15 uses columns 12, 14, 12, 14.

## The numbers on the 14-bit scale
- The camera rounds its 12-bit numbers to the nearest step, a half upwards. The middle of a step therefore lies 2 lower than the step itself (measured: +2.2 to +2.4 in the shadows without that correction).
- Format 4: 16 n - 2.
- Format 1: 4 n up to n = 256 (exact, no rounding), then 8 n - 1026 up to 512, 16 n - 5122 up to 704, 32 n - 16386 above. Knees at 1024, 3072 and 6144: from Sony's set-up of the chip (0x6377dd64: 0x0c000400, 0x3ffc1800 are the knees, 0x14000800, 0x2fff2000 the offsets x 4). Measured up to about 3600; above that it rests on the set-up values.

## Proof
0. **The first real films (28 Dec, 955 pictures of a snowy street with strings of lights).** Doubled strip: 980,853,760 pixels compared, 29,287,592 of them below a plain block, **0 contradictions**, 0 broken words; 35,182 plain blocks (37 per picture on average). The place of each bit in a plain block was read off from 2,568 blocks whose second copy was sound; the rounding rule from 87 blocks with several telling pixels, all in agreement. Scripts: `t/raw10/plain/`. Two sessions found the plain block independently of each other and got the same rule.
1. **The doubled strip, needs no other picture.** In Super 35 4K both halves of the chip store the same 488 middle columns, in blocks shifted by 8 pixels, so the two copies are packed differently. Inner 472 columns, 2176 lines, three pictures: 1,027,072 pixels each, **0 contradictions** between the bits known from either copy. Where both copies are complete they are equal: 455,778 of 455,778 (format 4), 28,358 of 28,358 and 26,569 of 26,569 (format 1). Columns 0, 1, 3, 485, 486 and 487 of the strip differ in the uncompressed picture too: the edge of the sensor half.
2. **Every rule on its own.** 13 rules were broken one at a time in a copy of the reader; the strip test noticed all 13, and so did test 3.
3. **A second program.** `test_half.py` packs made-up pictures in plain Python, written from this page and not from half.c: all nine modes also on line 0, levels 0 to 8, plain blocks, 73,328 pixels, every number as packed.
4. No broken word in any of the three pictures (nor in the 955), and the rest of each word is zero everywhere.
5. Against the uncompressed picture (another frame of the same scene): spread 46.6 (format 4) and 46.4 (format 1). Sony's normal compressed RAW: 47.0. The noise of two separate frames covers all three.

## How good is it
In this rather dark test picture, on the 14-bit scale: noise of the sensor 35; packing error of one copy 5.7 (format 4) and 5.1 (format 1); in the parts below 1024 it is 2.7 and 2.4. Format 4 keeps 73 % of its pixels complete to ten bits, format 1 only 9 % because its shadow steps are four times finer. **Format 1 is the better one**, above all in the shadows. In the real films bright lamps reach the very top number (1023 = 16350) in all colours, and nothing piles up below it.

## Format 3, for completeness
Not three quarters of a byte: plain 12-bit numbers, lowest bits first, 1.5 bytes per pixel. Each half line (2176 pixels, 3264 bytes) is stored as two pieces of 1632 bytes in two rows of 3264 bytes. Proven the same way: 513,536 of 513,536 strip pixels equal. Sony's size function 0x63ccd17c counts 0.75, so the file of RAW Test holds only the upper 1088 lines. Whether the chip wrote the rest behind it or left it out is not known, so no mod should use format 3 with less than 1.5 bytes per pixel of its own memory.
