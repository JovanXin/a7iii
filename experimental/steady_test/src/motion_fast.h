/* motion_fast.h: the stabiliser chip's own fast record while a movie runs. Part of motion_log.c, GPL-3.0-only.
 *
 * The chip (its program: BONOBO.BIN in the 4.04 update) takes the gyroscope 2000 times per second. It can put chosen numbers of
 * every such step into a buffer and send them along in the unused places of its four packets per picture (chip 0x6ade, 0x3026,
 * 0x34d6); Sony uses that around every photo, 500 times per second. What is recorded is chosen by bytes of the chip's settings:
 *   page 5 +0x82 how many numbers (1..8), +0x83 0xff = only around a photo, 0x3e = always, numbers from the monitor's list,
 *          +0x84 every how many steps
 *   page 4 +0xf9, +0xfa, +0xfb what the monitor shows: first and second four numbers, and from which list (upper, lower half)
 * Sony's program keeps a copy of all pages and sends whatever differs from what it sent last (0x6386d6fc, four bytes at a time,
 * once per picture). So the mod changes the copy, and Sony's own program tells the chip. The bytes are used by the chip for
 * nothing but recording and sending. THE SAME PAGES HOLD THE GAINS OF THE SENSOR'S MOTORS: only these six bytes, only when they
 * and their neighbours have exactly Sony's values, in the copy and in what was sent. Nothing saves the copy.
 */
#define PA_SET      0x0467e000u            /* two pages with the copies of page 4 and 5 and what was sent of them */
#define SET_BYTES   0x2000u
#define COPY4       0x857u
#define SENT4       0x957u
#define COPY5       0x1f57u
#define SENT5       0x1a57u

static const uint8_t SET4[4] = { 0x00, 0x40, 0xc0, 0x00 };                     /* +0xf8 */
static const uint8_t SET5[8] = { 0x00, 0x00, 0x00, 0xff, 0x08, 0x00, 0x00, 0x00 };   /* +0x80 */
/* 1: up/down, left/right (0x112a8, 0x112aa; the full-range gyroscope), every step.  2: eight numbers every 3rd step, those two
 * first, the fifth and sixth: the fine left/right and the tilt, straight from the converter (0xff3f0008, 0xff3f000a). In both the
 * monitor's second half shows the tilt, which packet 3 carries at 0x16 once per picture. */
static const uint8_t FAST4[3] = { 0x17, 0x02, 0xa1 };                          /* +0xf9, +0xfa, +0xfb */
static const uint8_t FAST5[2][3] = { { 2, 0x3e, 1 }, { 8, 0x3e, 3 } };         /* +0x82, +0x83, +0x84 */

static uint32_t fast_view(void)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", CS_O_RDONLY_CLOEXEC | 2, 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, SET_BYTES, 3, 1, fd, (long)(PA_SET >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) ? 0u : (uint32_t)m;
}

static volatile uint8_t *set_at(uint32_t off) { return (volatile uint8_t *)(uintptr_t)(S->set + off); }

static int same(uint32_t off, const uint8_t *want, int n)
{
    for (int i = 0; i < n; i++) if (set_at(off)[i] != want[i]) return 0;
    return 1;
}

static void set_put(uint32_t off, uint8_t v)
{
    *set_at(off) = v;
    __sync_synchronize();
}

/* Back to Sony's values, the switch first. Only bytes that are ours are touched. */
static void fast_off(void)
{
    volatile struct ml_state *s = S;
    if (!s->fast) return;
    const uint8_t *f = FAST5[s->fast - 1u];
    static const uint8_t ORDER[3] = { 1, 0, 2 };
    uint32_t odd = 0u;
    for (int i = 0; i < 3; i++) {
        int k = ORDER[i];
        if (*set_at(COPY5 + 0x82u + (uint32_t)k) == f[k]) set_put(COPY5 + 0x82u + (uint32_t)k, SET5[2 + k]);
    }
    for (uint32_t k = 0; k < 3u; k++) if (*set_at(COPY4 + 0xf9u + k) == FAST4[k]) set_put(COPY4 + 0xf9u + k, SET4[1 + k]);
    if (!same(COPY4 + 0xf8u, SET4, 4) || !same(COPY5 + 0x80u, SET5, 8)) odd = 1u;
    s->fast = 0u;
    cs_log(ML_LOG, "ml_fast_off", odd);
}

/* 1 = running. Refuses when anything is not as in Sony's 4.04: then the recording has the usual 60 values per second. */
static int fast_on(uint32_t mode)
{
    volatile struct ml_state *s = S;
    if (mode < 1u || mode > 2u) return 0;
    if (!same(COPY4 + 0xf8u, SET4, 4) || !same(SENT4 + 0xf8u, SET4, 4) || !same(COPY5 + 0x80u, SET5, 8) || !same(SENT5 + 0x80u, SET5, 8)) {
        /* all 24 bytes that were looked at, first one on the left */
        static const uint16_t AT[6] = { COPY4 + 0xf8u, SENT4 + 0xf8u, COPY5 + 0x80u, COPY5 + 0x84u, SENT5 + 0x80u, SENT5 + 0x84u };
        for (int i = 0; i < 6; i++) {
            const volatile uint8_t *b = set_at(AT[i]);
            cs_log(ML_LOG, "ml_fast_refused", (uint32_t)b[0] << 24 | (uint32_t)b[1] << 16 | (uint32_t)b[2] << 8 | b[3]);
        }
        return 0;
    }
    const uint8_t *f = FAST5[mode - 1u];
    s->fast = mode;
    for (uint32_t k = 0; k < 3u; k++) set_put(COPY4 + 0xf9u + k, FAST4[k]);
    set_put(COPY5 + 0x84u, f[2]);
    set_put(COPY5 + 0x82u, f[0]);
    set_put(COPY5 + 0x83u, f[1]);
    if (!same(COPY4 + 0xf9u, FAST4, 3) || !same(COPY5 + 0x82u, f, 3)) { fast_off(); return 0; }
    cs_log(ML_LOG, "ml_fast_on", mode);
    return 1;
}

/* Words of the fast record in packet k: byte 4 = how many from 0x06 on, byte 5 = how many in its second place. */
static const uint8_t ROOM[4][3] = { { 19, 19, 0x3c }, { 20, 23, 0x34 }, { 20, 11, 0x4c }, { 3, 6, 0x56 } };
static uint32_t words(const uint32_t p[32], uint32_t k, uint32_t which)
{
    uint32_t n = ((const uint8_t *)p)[4u + which];
    return n <= ROOM[k][which] ? n : 0u;
}

static uint32_t fast_bytes(uint32_t w[4][32], uint32_t what)
{
    uint32_t n = 0u;
    for (uint32_t k = 0; k < 4u; k++) if (what >> k & 1u) n += 2u + 2u * (words(w[k], k, 0u) + words(w[k], k, 1u)) + (k == 3u ? 2u : 0u);
    return n;
}

static void fast_put(uint8_t *to, uint32_t w[4][32], uint32_t what)
{
    for (uint32_t k = 0; k < 4u; k++) {
        if (!(what >> k & 1u)) continue;
        const uint8_t *q = (const uint8_t *)w[k];
        uint32_t n[2] = { words(w[k], k, 0u), words(w[k], k, 1u) };
        *to++ = (uint8_t)n[0];
        *to++ = (uint8_t)n[1];
        for (uint32_t part = 0; part < 2u; part++) {
            const uint8_t *from = q + (part ? ROOM[k][2] : 6u);
            for (uint32_t i = 0; i < n[part]; i++, from += 2) { *to++ = from[1]; *to++ = from[0]; }
            S->fast_n += n[part];
        }
        if (k == 3u) { *to++ = q[0x17]; *to++ = q[0x16]; }
    }
}
