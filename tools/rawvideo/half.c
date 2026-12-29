/* half.c: decoder for the "half size" RAW of Sony's CXD90045 (A7 III): formats 1 and 4 of the picture writer behind the sensor.
   Worked out on 28 Dec 2026 from pictures of the real camera; the rules and the proof: notes/raw10/half_size_format.md

   Every line is a row of 64-bit little-endian words, one word = 16 neighbouring pixels, read from the top bit down. Values have 10 bits.
   Each 16-pixel column is coded on its own from line 0 downwards, so a picture can only be read from its first line on. */
#include <stdint.h>
#include <string.h>

enum { MID = 512, TOP = 1023 };
static const uint8_t ENDS[16] = {0, 15, 1, 14, 2, 13, 3, 12, 4, 11, 5, 10, 6, 9, 7, 8};    /* who gets the next spare bit */

static inline int at_most(int j, int odd) { int last = 14 + odd; return j < odd ? odd : j > last ? 2 * last - j : j; }

/* where pixel i of a "slanted" mode looks: g = in the line above (green), r = two lines above (red, blue); second = -99: only one source */
static void sources(int m, int i, int green, int *a, int *b)
{
    int odd = green ? !(i & 1) : i & 1, x = 0, y = -99;
    if (green) switch (m) {
        case 0: case 4: x = -1; y = 1; break;
        case 2: case 3: x = 1; break;
        case 5: case 6: x = -1; break;
        case 7: if (i & 2) { x = -3; y = -1; } else x = -1; break;
    } else switch (m) {
        case 2: x = 2; break;
        case 3: x = 0; y = 2; break;
        case 4: x = 0; break;
        case 5: x = -2; y = 0; break;
        case 6: x = -2; break;
        case 7: x = -4; break;
    }
    *a = at_most(i + x, odd); *b = y == -99 ? *a : at_most(i + y, odd);
}

/* mode 1: the mean of four */
static void four(int i, int green, int j[4])
{
    int k = green ? i - 3 : i - 4, top;
    if (green && i == 15) { j[0] = j[2] = 12; j[1] = j[3] = 14; return; }
    while (k < 0) k += 2;
    top = 14 + (k & 1);
    for (int n = 0; n < 4; n++, k += 2) j[n] = k > top ? 2 * top - k : k;
}

/* returns the number of words that break a rule of the format (0 = a sound picture).
   miss (may be 0): for every pixel how many of its lowest bits were left out by the camera (0 = the pixel is exact) */
long half_decode(const uint8_t *src, int width, int lines, int line_bytes, uint16_t *out, uint8_t *miss_out)
{
    int n = width / 16; long bad = 0;
    int A[2][9][16], B[2][9][16], F[2][16][4]; uint8_t level[4096], mode[4096]; uint16_t none[16];
    if (width % 16 || n > 4096 || line_bytes < n * 8) return -1;
    for (int g = 0; g < 2; g++) for (int i = 0; i < 16; i++) { four(i, g, F[g][i]); for (int m = 0; m < 9; m++) sources(m, i, g, &A[g][m][i], &B[g][m][i]); }
    for (int i = 0; i < 16; i++) none[i] = MID;
    memset(level, 0, sizeof level); memset(mode, 0, sizeof mode);
    for (int y = 0; y < lines; y++) for (int c = 0; c < n; c++) {
        uint64_t v; int used = 0, q, m, code[16], low[16], known[16]; uint16_t *o = out + (size_t)y * width + c * 16;
        const uint16_t *up = y ? o - width : none, *up2 = y > 1 ? o - 2 * width : none;
        memcpy(&v, src + (size_t)y * line_bytes + c * 8, 8);
        #define TAKE(k) (used += (k), t = v >> (64 - (k)), v = (k) < 64 ? v << (k) : 0, (int)t)
        uint64_t t; int nothing = !v;
        if (!TAKE(1)) {                                                         /* a plain block, where the differences are too large for the codes: the highest 4 bits of every pixel, of pixel 8 only 3 */
            int e = !(src[(size_t)y * line_bytes + c * 8] & 1);                 /* the last bit of the word decides the rounding of all 16; level and mode stay as they are */
            bad += nothing;                                                     /* sixteen black pixels never need a plain block: empty memory (none in 955 real pictures) */
            for (int i = 0; i < 16; i++) {
                int k = i == 8 ? 3 : 4, r = 10 - k, x = TAKE(k);
                o[i] = (uint16_t)((x << r) + (1 << (r - 1)) - 1 + e); if (miss_out) miss_out[(size_t)y * width + c * 16 + i] = (uint8_t)r;
            }
            continue;
        }
        q = level[c]; if (!TAKE(1)) { int r = TAKE(3); q = r < q ? r : r + 1; }
        m = mode[c]; if (!TAKE(1)) { int r = TAKE(3); m = r < m ? r : r + 1; }
        level[c] = q; mode[c] = m;
        for (int i = 0; i < 16; i++) {
            int z = v ? __builtin_clzll(v) : 64; if (z > 12 || used + 2 * z + 1 > 64) { bad++; code[i] = 0; v = 0; used = 64; continue; }
            int k = TAKE(2 * z + 1) - 1; code[i] = k & 1 ? -(k + 1) / 2 : k / 2;
        }
        int spare = 64 - used, dither = !((spare >> 1) & 1), left = spare;
        for (int i = 0; i < 16; i++) low[i] = known[i] = 0;
        for (int p = 0; p < q; p++) for (int k = 0; k < 16 && left; k++, left--) { int i = ENDS[k]; low[i] = low[i] << 1 | TAKE(1); known[i]++; }
        if (left && v) bad++;                                                   /* what is left over is always zero */
        int steps[16];
        for (int i = 0; i < 16; i++) {
            int green = (y ^ i) & 1, p, full;
            if (m == 8 || (m == 0 && !green)) {                       /* the left neighbour, in coarse steps; the first pixel of a colour looks up */
                if (i > 1) { p = steps[i - 2]; goto have; }
                full = !green || !y ? up2[i] : i == 0 ? up[1] : m == 8 ? up[0] : (up[0] + up[2]) >> 1;
            } else if (m == 1) { const uint16_t *s = green ? up : up2; const int *j = F[green][i]; full = (s[j[0]] + s[j[1]] + s[j[2]] + s[j[3]] + 2) >> 2; }
            else { const uint16_t *s = green ? up : up2; full = (s[A[green][m][i]] + s[B[green][m][i]]) >> 1; }
            p = full >> q;
        have:
            steps[i] = p + code[i];
            int miss = q - known[i]; if (miss_out) miss_out[(size_t)y * width + c * 16 + i] = (uint8_t)miss;
            int x = (steps[i] * (1 << known[i]) + low[i]) * (1 << miss);
            if (miss) x += (1 << (miss - 1)) - 1 + (code[i] < 0 ? 1 : code[i] > 0 ? 0 : dither);
            if (x < 0 || x > TOP) { bad++; x = x < 0 ? 0 : TOP; }
            o[i] = (uint16_t)x;
        }
        #undef TAKE
    }
    return bad;
}
