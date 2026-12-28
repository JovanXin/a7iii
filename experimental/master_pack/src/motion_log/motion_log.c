/* motion_log.c -> MotionLog.mod ("Motion Log"). Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2 with a settings page,
 * no hooks. GPL-3.0-only, because it is built with helper files of Abet Llacer (../cinema_common, from github.com/abetllacer/a7iii-mods-private).
 *
 * While a movie is being recorded it keeps the numbers of the camera's own stabiliser, and after the recording it saves
 * them on the memory card: MOTION/C0012.MLG for the clip C0012.MP4. On a computer motion_gyroflow.py turns that file into
 * a .gcsv for Gyroflow.
 *
 * Where the numbers come from (all only read, /dev/mem, addresses of av-cam.bin 4.04 minus 0x60000000):
 *   pictures  The camera core keeps the last 16 pictures for its tracking autofocus, 20 bytes each at 0x6460efb2, the
 *             number of the newest at 0x6460efaa (written once per picture by 0x63877dc0): turning speed yaw, pitch, roll,
 *             focal length, place of the stabilised sensor x, y, pictures per second.
 *   packet    The last answer of the stabiliser chip, 128 bytes at 0x640bdb30 (yaw 0x2a, pitch 0x2c, roll 0x5c, high byte
 *             first). Kept whenever it changes, for the first 30 s or so: shows whether it comes more often than pictures.
 *   packets   The stabiliser chip answers with four packets of 128 bytes in turn (0x640bd9b0, ..a30, ..ab0, ..b30; the last
 *             one is the one above). With "Test data" on, all four are kept as they are for the first 25 s of a clip, to find
 *             out what else is in them.
 *   sensor    A 6-axis motion sensor that this firmware can read (0x6439cf0c, switched on by byte 0xc6). Whether an A7 III
 *             has it is not known; its numbers are kept like those of the packet if the byte is set.
 * Nothing is written to the camera's memory. The numbers stay in RAM while the movie runs; the card is touched only
 * 1.5 s after it stopped, with Sony's own file functions (libInfraFsys.so).
 *
 * Log: /tmp_bt/mods/motion_log.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/cinema_geom.h"
#include "../cinema_common/cinema_draw.h"
#include "../cinema_common/lab_hub.h"
#include "../mod_common/mod_shown.h"

#define ML_LOG          "/tmp_bt/mods/motion_log.log"
#define ML_MAGIC        0x31474c4du        /* "MLG1", also the first word of the file */
#define LAB_SLOT_MOTION 7u                 /* free place in the drawing hub (lab_hub.h; 6 is WiFi Sync) */

enum { CFG_SHOW, CFG_TEST, CFG_N };
enum { A_GE_INST, A_CANVAS, A_SCISSOR, A_BEGIN, A_END, A_FILLRECT, A_THREAD, A_DETACH, A_IS_REC, A_OPEN, A_WRITE, A_CLOSE,
       A_MKDIR, A_FIRST, A_NEXT, A_DRIVES, A_CODE, D_FSYS = A_CODE, D_PAINT_N, D_UI_PIPE, A_N };
extern const uint32_t ml_api[A_N] __attribute__((visibility("hidden")));
static const uint32_t STOCK[A_CODE] = {     /* FNV-1a of the first 12 bytes of every function above, 4.04 */
#include "motion_stock.h"
};

/* ---------------- the camera core's memory ---------------- */
#define PA_RING_PAGE    0x0460e000u        /* 7 pages: newest number, 16 pictures, scale of the numbers */
#define RING_BYTES      0x7000u
#define OFF_NEWEST      0xfaau
#define OFF_RING        0xfb2u
#define OFF_SCALE       0x6d1eu
#define PA_PACKET_PAGE  0x040bd000u
#define OFF_PACKET      0xb30u
#define OFF_PACKETS     0x9b0u
#define PA_SENSOR_PAGE  0x0439c000u
#define OFF_SENSOR      0xf0cu
#define PA_CODE_PAGE    0x03877000u        /* only looked at once, to be sure that this is the camera core of 4.04 */

struct pic { uint32_t t; uint8_t e[20]; };                 /* 24 bytes */
struct raw { uint32_t t; int16_t v[3]; uint16_t tag; };    /* 12 bytes; tag 1 = packet, else sensor (which reading) */
struct dump { uint32_t t, which; uint8_t d[128]; };         /* 136 bytes: one of the four packets, 0..3 */
struct head {                                               /* 128 bytes, then the pictures, the raw numbers, the packets */
    uint32_t magic, bytes, n_pic, n_raw, lost, t_rec, t_first, t_stop, clock, looks, gap;
    uint8_t scale[64], sensor_on, sensor_dbg;
    uint16_t pic_bytes;
    char clip[12];
    uint32_t n_dump;
};
_Static_assert(sizeof(struct pic) == 24 && sizeof(struct raw) == 12 && sizeof(struct head) == 128, "file layout");

/* The camera's Linux has 112 MB in all, so not more than 4.2 MB, taken page by page as it fills. */
#define MAX_PIC   110000u                  /* 76 minutes at 24, 30 minutes at 60 pictures per second */
#define MAX_RAW   60000u                   /* 10 minutes; Sony's kernel wakes a thread at most 100 times per second */
#define MAX_DUMP  6000u
#define FIND_BYTES 4096u                    /* Sony's buffer for one search */
#define AT_RAW    (FIND_BYTES + MAX_PIC * 24u)
#define AT_DUMP   (AT_RAW + MAX_RAW * 12u)
#define MEM_BYTES ((AT_DUMP + MAX_DUMP * 136u + 4095u) & ~4095u)

enum { P_WAIT, P_REC, P_SAVE, P_SAVED, P_EMPTY, P_FAILED };
struct ml_state {
    uint8_t cfg[16];                       /* written by the loader, one byte per setting */
    uint32_t magic, on, worker, gfxeng;
    uint32_t rec, rec_ms, rec_us;          /* UI thread: a movie is being recorded, when it was looked at, when it began */
    uint32_t phase, phase_ms, rate, rate_ms, rate_n;
    uint32_t ring, packet, sensor, mem;
    uint32_t n_pic, n_raw, n_dump, sum[4], lost, last, seen, seen_t, looks, gap, t_last;
    uint32_t known, drawn, files, answer, bad, torn[4];
    struct raw old_p, old_s;
    struct head h;
    char clip[12];
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct ml_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct ml_state) <= 448, "must fit --bss 448 (build_motion_log.py)");
#define CALL(i, type) ((type)(uintptr_t)ml_api[i])

static inline uint32_t rd32(uint32_t a) { return *(const volatile uint32_t *)(uintptr_t)a; }
static uint32_t now_us(int clock)
{
    long ts[2] = { 0, 0 };
    cs_sc3(CS_NR_CLOCKGET, clock, (long)ts, 0);
    return clock ? (uint32_t)ts[0] * 1000000u + (uint32_t)ts[1] / 1000u : (uint32_t)ts[0];
}

/* Read-only view of the camera core's memory, cached like the core's own (cinema_sys.h CS_O_RDONLY_CLOEXEC). */
static uint32_t view(uint32_t pa, uint32_t bytes)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, (long)bytes, 1, 1, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) ? 0u : (uint32_t)m;
}
static void unview(volatile uint32_t *at, uint32_t bytes)
{
    if (*at) cs_sc3(CS_NR_MUNMAP, (long)*at, (long)bytes, 0);
    *at = 0u;
}

static void repaint(void)                  /* see expo_lab.c */
{
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)ml_api[D_PAINT_N];
    uint32_t fd = rd32(ml_api[D_UI_PIPE]);
    if (!*n) *n = 1u;
    __sync_synchronize();
    if (fd >= 3u && fd < 1024u) cs_sc3(CS_NR_WRITE, (long)fd, (long)"x", 1);
}

static void phase(uint32_t p)
{
    S->phase_ms = cs_now_ms();
    S->phase = p;
    repaint();
}

/* ---------------- keeping the numbers (own thread) ---------------- */
static void put_pic(uint32_t i, uint32_t t)
{
    volatile struct ml_state *s = S;
    if (s->n_pic >= MAX_PIC) { s->lost++; return; }
    struct pic *p = (struct pic *)(uintptr_t)(s->mem + FIND_BYTES) + s->n_pic;
    const volatile uint16_t *e = (const volatile uint16_t *)(uintptr_t)(s->ring + OFF_RING + 20u * i);
    p->t = t;
    for (int k = 0; k < 10; k++) ((uint16_t *)p->e)[k] = e[k];
    ((uint8_t *)p->e)[12] = (uint8_t)i;    /* bytes 12 and 13 are free in Sony's list: the number of the picture */
    s->n_pic++;
}

static void put_raw(volatile struct raw *old, uint32_t t, int16_t a, int16_t b, int16_t c, uint16_t tag)
{
    volatile struct ml_state *s = S;
    if ((old->v[0] == a && old->v[1] == b && old->v[2] == c && old->tag == tag) || s->n_raw >= MAX_RAW) return;
    struct raw *r = (struct raw *)(uintptr_t)(s->mem + AT_RAW) + s->n_raw;
    r->t = t;
    old->v[0] = r->v[0] = a;
    old->v[1] = r->v[1] = b;
    old->v[2] = r->v[2] = c;
    old->tag = r->tag = tag;
    s->n_raw++;
}

#define CHECK 0x0f0fu                       /* all half-words of a packet, exclusive-or, as Sony checks it */

/* All four packets as they are, whenever one of them is not what it was. */
static void put_packets(uint32_t t)
{
    volatile struct ml_state *s = S;
    for (uint32_t k = 0; k < 4u && s->n_dump < MAX_DUMP; k++) {
        const volatile uint32_t *p = (const volatile uint32_t *)(uintptr_t)(s->packet + OFF_PACKETS + 128u * k);
        struct dump *d = (struct dump *)(uintptr_t)(s->mem + AT_DUMP) + s->n_dump;
        uint32_t sum = 1u, x = 0u;
        for (int i = 0; i < 32; i++) {
            uint32_t w = p[i];
            ((uint32_t *)d->d)[i] = w;
            sum = (sum ^ w) * 0x01000193u;
            x ^= w;
        }
        if (sum == s->sum[k]) continue;
        if (((x ^ x >> 16) & 0xffffu) != CHECK && s->torn[k]++ < 3u) continue;       /* just being written: look again */
        s->torn[k] = 0u;
        s->sum[k] = sum;
        d->t = t;
        d->which = k;
        s->n_dump++;
    }
}

/* One look. The camera core raises the number first and then fills in the picture, so the newest one is kept a look (and at least 1 ms) later. */
static void look(uint32_t t)
{
    volatile struct ml_state *s = S;
    uint32_t i = *(const volatile uint16_t *)(uintptr_t)(s->ring + OFF_NEWEST);
    if (s->looks++ && t - s->t_last > s->gap) s->gap = t - s->t_last;
    s->t_last = t;
    if (i < 16u) {
        if (i != s->seen) {
            while (s->last != ((i - 1u) & 15u)) {
                s->last = (s->last + 1u) & 15u;
                put_pic(s->last, s->last == s->seen ? s->seen_t : t);
            }
            s->seen = i;
            s->seen_t = t;
        } else if (s->last != i && t - s->seen_t >= 1000u) {
            s->last = i;
            put_pic(i, s->seen_t);
        }
    }
    uint32_t w[32], x = 0u;
    for (int k = 0; k < 32; k++) x ^= w[k] = ((const volatile uint32_t *)(uintptr_t)(s->packet + OFF_PACKET))[k];
    x = ((x ^ x >> 16) & 0xffffu) == CHECK;
    s->bad = x ? 0u : s->bad + 1u;
    const uint8_t *q = (const uint8_t *)w;
    if (x || s->bad > 3u)                  /* wrong once or twice: it was just being written; always: keep it, marked with 4 */
        put_raw(&s->old_p, t, (int16_t)(q[0x2a] << 8 | q[0x2b]), (int16_t)(q[0x2c] << 8 | q[0x2d]), (int16_t)(q[0x5c] << 8 | q[0x5d]), x ? 1u : 5u);
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(s->sensor + OFF_SENSOR);
    if (p[0xc6]) put_raw(&s->old_s, t, (int16_t)(p[0x92] << 8 | p[0x91]), (int16_t)(p[0x94] << 8 | p[0x93]),
                         (int16_t)(p[0x96] << 8 | p[0x95]), (uint16_t)(p[0xb1] << 8 | p[0xb0]) | 2u);
    if (s->cfg[CFG_TEST]) put_packets(t);
}

static void begin(void)
{
    volatile struct ml_state *s = S;
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(s->ring + OFF_SCALE), *q = (const volatile uint8_t *)(uintptr_t)(s->sensor + OFF_SENSOR);
    volatile struct head *h = &s->h;
    s->n_pic = s->n_raw = s->n_dump = s->sum[0] = s->sum[1] = s->sum[2] = s->sum[3] = s->lost = s->looks = s->gap = s->rate = s->rate_n = s->bad = 0u;
    s->last = s->seen = *(const volatile uint16_t *)(uintptr_t)(s->ring + OFF_NEWEST) & 15u;
    s->old_p.tag = s->old_s.tag = 0u;
    for (int i = 0; i < 64; i++) h->scale[i] = p[i];
    h->sensor_on = q[0xc6];
    h->sensor_dbg = q[0xc7];
    h->clock = now_us(0);
    h->t_first = now_us(1);
    h->t_rec = s->rec_us;
    s->rate_ms = cs_now_ms();
    phase(P_REC);
}

/* ---------------- the memory card, with Sony's file functions ---------------- */
/* Drive letters of the memory cards: slot 1 in [0], slot 2 in [1], 0 = none (the drive table names each drive's device). */
static void cards(char letter[2])
{
    uint32_t mask = CALL(A_DRIVES, uint32_t (*)(void))();
    letter[0] = letter[1] = 0;
    for (uint32_t i = 0; i < 26u; i++) {
        uint32_t rec = mask >> i & 1u ? rd32(ml_api[D_FSYS] + 4u * i) : 0u;
        if (!rec) continue;
        const volatile char *d = (const volatile char *)(uintptr_t)(rec + 0x954u);
        int slot = d[0] == '/' && d[1] == 'd' && d[5] == 'm' && d[6] == 'm' && d[7] == 'c' ? (d[8] == 'b') :
                   d[0] == '/' && d[1] == 'd' && d[5] == 'm' && d[6] == 's' ? 1 : -1;
        if (slot >= 0 && !letter[slot]) letter[slot] = (char)('A' + i);
    }
}

static char *add(char *to, const char *from) { while (*from) *to++ = *from++; *to = 0; return to; }

/* The newest clip of all cards: its name without ".MP4"; returns its date and time, 0 = there is none. */
static uint32_t newest(char name[12], char *card, const char letter[2])
{
    uint32_t best = 0u, at = S->mem;       /* Sony's buffer for one search, 2,112 bytes */
    name[0] = 0;
    for (int c = 0; c < 2; c++) {
        char path[40];
        if (!letter[c]) continue;
        path[0] = letter[c];
        add(path + 1, ":/PRIVATE/M4ROOT/CLIP/*.MP4");
        for (uint32_t i = 0; i < 2112u; i += 4u) *(volatile uint32_t *)(uintptr_t)(at + i) = 0u;
        int rc = CALL(A_FIRST, int (*)(const char *, int, uint32_t))(path, 0x80, at);
        for (int n = 0; !rc && n < 20000; n++) {
            const volatile char *f = (const volatile char *)(uintptr_t)rd32(at);
            uint32_t when = (uint32_t)*(const volatile uint16_t *)(uintptr_t)(at + 0x14u) << 16 | *(const volatile uint16_t *)(uintptr_t)(at + 0x16u);
            if (f && when >= best) {
                int k = 0;
                while (k < 8 && f[k] && f[k] != '.') { name[k] = f[k]; k++; }
                name[k] = 0;
                best = when;
                *card = letter[c];
            }
            rc = CALL(A_NEXT, int (*)(uint32_t))(at);
        }
    }
    return best;
}

static int put(int h, const void *from, uint32_t bytes)
{
    const uint8_t *p = from;
    while (bytes) {
        uint32_t n = bytes > 65536u ? 65536u : bytes;
        int r = CALL(A_WRITE, int (*)(int, const void *, uint32_t))(h, p, n);
        S->answer = (uint32_t)r;
        if (r != (int)n) return 0;
        p += n;
        bytes -= n;
    }
    return 1;
}

static int save(void)
{
    volatile struct ml_state *s = S;
    struct head h;
    char letter[2], name[12], path[40], card = 0, *p;
    int fd = -1, ok;
    cards(letter);
    uint32_t when = newest(name, &card, letter);
    if (!when || when == s->known) {       /* no new MP4: the time of day instead of a clip's name */
        uint32_t t = s->h.clock % 86400u, v[3] = { t / 3600u, t / 60u % 60u, t % 60u };
        name[0] = 'T';
        for (int i = 0; i < 3; i++) { name[1 + 2 * i] = (char)('0' + v[i] / 10u); name[2 + 2 * i] = (char)('0' + v[i] % 10u); }
        name[7] = 0;
        if (!card) card = letter[0] ? letter[0] : letter[1];
    } else s->known = when;
    if (!card) return 0;
    for (uint32_t i = 0; i < sizeof(h) / 4u; i++) ((uint32_t *)&h)[i] = ((const volatile uint32_t *)&s->h)[i];
    h.magic = ML_MAGIC;
    h.bytes = sizeof(h);
    h.n_pic = s->n_pic;
    h.n_raw = s->n_raw;
    h.lost = s->lost;
    h.t_stop = s->t_last;
    h.looks = s->looks;
    h.gap = s->gap;
    h.pic_bytes = 24u;
    h.n_dump = s->n_dump;
    for (int i = 0; i < 12; i++) h.clip[i] = i < 9 ? name[i] : 0;
    for (int i = 0; i < 12; i++) s->clip[i] = h.clip[i];
    path[0] = card;
    p = add(path + 1, ":/MOTION");
    CALL(A_MKDIR, int (*)(const char *))(path);          /* an error when it is there already */
    *p++ = '/';
    add(add(p, name), ".MLG");
    if (CALL(A_OPEN, int (*)(const char *, int *, int))(path, &fd, 6)) return 0;
    ok = put(fd, &h, sizeof(h)) && put(fd, (const void *)(uintptr_t)(s->mem + FIND_BYTES), h.n_pic * 24u) &&
         put(fd, (const void *)(uintptr_t)(s->mem + AT_RAW), h.n_raw * 12u) &&
         put(fd, (const void *)(uintptr_t)(s->mem + AT_DUMP), h.n_dump * 136u);
    if (CALL(A_CLOSE, int (*)(int))(fd)) ok = 0;
    s->files++;
    return ok;
}

__attribute__((used, visibility("hidden"))) void *ml_worker(void *arg)
{
    volatile struct ml_state *s = S;
    char letter[2], name[12], card = 0;
    (void)arg;
    cs_sleep_ms(300);
    cards(letter);
    s->known = newest(name, &card, letter);
    while (s->on) {
        if (!s->rec) { cs_sleep_ms(40); continue; }
        begin();
        int policy = (int)cs_sc3(157 /* sched_getscheduler */, 0, 0, 0), prio = 0, zero = 0, fast = 0;
        cs_sc3(155 /* sched_getparam */, 0, (long)&prio, 0);
        if (s->cfg[CFG_TEST] && policy >= 0) fast = cs_sc3(156 /* sched_setscheduler */, 0, 5 /* SCHED_IDLE */, (long)&zero) == 0;
        while (s->on && s->rec) {
            uint32_t t = now_us(1);
            look(t);
            uint32_t ms = cs_now_ms();
            if (ms - s->rate_ms >= 1000u) { s->rate = s->n_pic - s->rate_n; s->rate_n = s->n_pic; s->rate_ms = ms; }
            /* Test data, first 4 seconds: look as often as the processor has nothing else to do. This shows how often the
             * stabiliser's packets really come; a sleeping thread sees one every 10 ms (HZ = 100). */
            if (fast && t - s->rec_us < 4000000u) { for (int i = 0; i < 1500; i++) __asm__ volatile("nop"); continue; }
            if (fast) { cs_sc3(156, 0, policy, (long)&prio); fast = 0; }
            cs_sleep_ms(1);
        }
        if (fast) cs_sc3(156, 0, policy, (long)&prio);
        if (!s->on) break;
        phase(P_SAVE);
        for (int i = 0; i < 75 && s->on && !s->rec; i++) cs_sleep_ms(20);     /* Sony finishes the clip first */
        if (!s->on) break;
        cs_log(ML_LOG, "ml_pictures", s->n_pic);
        cs_log(ML_LOG, "ml_raw", s->n_raw);
        int ok = save();
        cs_log(ML_LOG, ok ? "ml_saved" : "ml_not_saved", s->answer);
        phase(!ok ? P_FAILED : s->n_pic ? P_SAVED : P_EMPTY);
        cs_sc3(220 /* madvise */, (long)(s->mem + FIND_BYTES), (long)(MEM_BYTES - FIND_BYTES), 4 /* give the memory back */);
    }
    __sync_synchronize();
    s->worker = 0u;
    return (void *)0;
}

/* ---------------- one line on the screen (Sony's UI thread) ---------------- */
typedef struct { uint8_t r, g, b, a; } col_t;
typedef struct { int16_t x, y, w, h; } rect_t;
static const col_t PAPER = { 0x10, 0x10, 0x14, 0xff }, WHITE = { 0xff, 0xff, 0xff, 0xff };

static void box(void *cv, const col_t *c, int x, int y, int w, int h)
{
    rect_t r = { (int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h };
    CALL(A_FILLRECT, void (*)(void *, const col_t *, const rect_t *))(cv, c, &r);
}
static void text(void *cv, int x, int y, const char *t)
{
    for (; *t; t++, x += 12) {
        const uint8_t *g = cd_glyph(*t);
        for (int c = 0; c < 5; c++) for (int r = 0; r < 7; r++) {
            int n = 0;
            while (r + n < 7 && g[c] >> (r + n) & 1) n++;
            if (n) box(cv, &WHITE, x + 2 * c, y + 2 * r, 2, 2 * n);
            r += n;
        }
    }
}
static char *num(char *to, uint32_t v)
{
    char b[10];
    int n = 0;
    do { b[n++] = (char)('0' + v % 10u); v /= 10u; } while (v && n < 10);
    while (n) *to++ = b[--n];
    *to = 0;
    return to;
}

__attribute__((used, visibility("hidden"))) void ml_draw(void)
{
    volatile struct ml_state *s = S;
    if (s->magic != ML_MAGIC || !s->on) return;
    uint32_t now = cs_now_ms(), ph = s->phase;
    if (now - s->rec_ms >= 100u) {
        uint32_t r = CALL(A_IS_REC, uint32_t (*)(void *))((void *)0) & 0xffu ? 1u : 0u;
        if (r && !s->rec) s->rec_us = now_us(1);
        __sync_synchronize();
        s->rec = r;
        s->rec_ms = now;
    }
    if (!s->cfg[CFG_SHOW] || !ph || (ph >= P_SAVED && now - s->phase_ms > 6000u)) return;
    char line[40], *p = add(line, "MOTION ");
    if (ph == P_REC) { p = num(p, s->rate); add(p, "/S"); }
    else if (ph == P_SAVE) add(p, "SAVING");
    else if (ph == P_EMPTY) add(p, "- NO NUMBERS CAME");
    else if (ph == P_FAILED) add(p, "- NOT SAVED");
    else {
        char c[12];
        for (int i = 0; i < 12; i++) c[i] = s->clip[i];
        p = add(add(p, c), ": ");
        num(p, s->n_pic);
    }
    int n = 0;
    while (line[n]) n++;
    void *cv = CALL(A_CANVAS, void *(*)(void))();
    if (!cv) return;
    int in_scene = *((const volatile uint8_t *)cv + 0x404u) & 1;
    CALL(A_SCISSOR, void (*)(int, int, int, int))(0, 0, 640, 480);
    if (!in_scene) CALL(A_BEGIN, void (*)(const void *))((const void *)0);
    /* Below Sony's remaining minutes; one row lower when a mod is ON that may have its own box there. */
    const volatile struct pr_hub *h = lab_hub_find((uint8_t *)(uintptr_t)s->gfxeng);
    int y = h && (h->slots[LAB_SLOT_FOCUS] || h->slots[LAB_SLOT_EXPO] || h->slots[LAB_SLOT_WIFI]) ? 114 : 84;
    box(cv, &PAPER, 100, y, 12 * n + 10, 22);
    text(cv, 106, y + 4, line);
    if (!in_scene) CALL(A_END, void (*)(void))();
    s->drawn++;
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */
static uint32_t start(void)
{
    static const uint8_t WRITER[16] = { 0x25, 0x4b, 0x00, 0x22, 0xf0, 0xb5, 0x7b, 0x44, 0x85, 0xb0, 0x24, 0x4d, 0x19, 0x88, 0x01, 0xa8 };
    volatile struct ml_state *s = S;
    uint32_t th = 0u, code;
    for (uint32_t i = 0; i < A_CODE; i++) {
        const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(ml_api[i] & ~1u);
        uint32_t h = 0x811c9dc5u;
        for (int k = 0; k < 12; k++) h = (h ^ p[k]) * 0x01000193u;
        if (h != STOCK[i]) return 0x100u | i;
    }
    if (!(code = view(PA_CODE_PAGE, 4096u))) return 0x200u;
    for (uint32_t i = 0; i < 16u; i++) if (((const volatile uint8_t *)(uintptr_t)code)[0xdc0u + i] != WRITER[i]) th = 1u;
    unview(&code, 4096u);
    if (th) return 0x201u;                 /* another camera core than 4.04 */
    s->ring = view(PA_RING_PAGE, RING_BYTES);
    s->packet = view(PA_PACKET_PAGE, 4096u);
    s->sensor = view(PA_SENSOR_PAGE, 4096u);
    long m = cs_sc6(CS_NR_MMAP2, 0, (long)MEM_BYTES, 3, 0x4022 /* private, anonymous, no reserve */, -1, 0);
    s->mem = cs_is_err(m) ? 0u : (uint32_t)m;
    if (!s->ring || !s->packet || !s->sensor || !s->mem) return 0x300u;
    s->gfxeng = CALL(A_GE_INST, uint32_t (*)(void))();
    s->magic = ML_MAGIC;
    s->on = s->worker = 1u;
    __sync_synchronize();
    if (!lab_hub_register((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_MOTION, (uint32_t)(uintptr_t)&ml_draw | 1u)) return 0x400u;
    if (CALL(A_THREAD, int (*)(void *, const void *, void *, void *))(&th, (const void *)0, (void *)((uintptr_t)&ml_worker | 1u), (void *)0)) {
        lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_MOTION);
        return 0x500u;
    }
    CALL(A_DETACH, int (*)(uint32_t))(th);
    return 0u;
}

static void tidy(void)
{
    volatile struct ml_state *s = S;
    s->on = s->worker = s->magic = 0u;
    unview(&s->ring, RING_BYTES);
    unview(&s->packet, 4096u);
    unview(&s->sensor, 4096u);
    unview(&s->mem, MEM_BYTES);
}

__attribute__((used, visibility("hidden"))) void ml_start(int on, uint32_t rec)
{
    (void)on;
    uint32_t r = start();
    cs_log(ML_LOG, r ? "ml_refused" : "ml_on", r);
    if (r) { tidy(); mod_show_err(rec, "Motion Log", (uint32_t)(uintptr_t)&ml_start); }
}

__attribute__((naked, visibility("default"))) void ml_on(void)
{
    __asm__ volatile("mov r1, r4\n\tb.w ml_start");                  /* r4 = the loader's record */
}

__attribute__((used, visibility("default"))) void ml_off(void)
{
    volatile struct ml_state *s = S;
    if (s->magic != ML_MAGIC) return;
    s->on = 0u;
    __sync_synchronize();
    lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_MOTION);
    for (int i = 0; i < 400 && s->worker; i++) cs_sleep_ms(20);      /* a file that is being written is finished first */
    cs_log(ML_LOG, "ml_off", s->worker);
    if (!s->worker) tidy();                                           /* never take the memory from under a running thread */
    repaint();
}

__attribute__((used, visibility("default"))) void ml_cfg(int reason) { (void)reason; }
