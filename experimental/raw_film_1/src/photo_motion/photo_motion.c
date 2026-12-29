/* SPDX-License-Identifier: GPL-3.0-only */
/* photo_motion.c -> PhotoMotion.mod ("Photo Motion"). Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, no hooks, no settings page.
 * GPL-3.0-only: the reading of the packets and the writing of files come from Motion Log (../motion_log), and it is built with
 * helper files of Abet Llacer (../cinema_common, from github.com/abetllacer/a7iii-mods-private).
 *
 * Around every photo it keeps what the stabiliser chip sends to the camera anyway: the four packets of 128 bytes per picture,
 * unchanged, from 1 s before the photo to 0.3 s after it, and with each of them the camera's own words about the photo. Later
 * it writes them to the card: MOTION/Phhmmss.PHM. photo_motion_read.py on the Mac says what the sensor did.
 *
 * IT ONLY READS. Every view of the camera core's memory is made read-only (open flag, mmap protection), so a write would be a
 * fault and not a change. It writes to its own memory, its log and its own files.
 *
 * Addresses: av-cam.bin 4.04 minus 0x60000000; found in the program, notes/drafts/gyro_rate.md sections 1, 5 and 5b.
 * The card: never during a movie, never while a photo is taken, and not before 3 s + 1 s per photo + the length of the
 * longest exposure have gone by since the last one (Sony writes the photos first). A photo that begins while the file is
 * being written stops the writing; everything is written again later, under a new name.
 *
 * Log: /tmp_bt/mods/photo_motion.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../mod_common/mod_off_kept.h"

#define PM_NAME  "Photo Motion"
#define PM_LOG   "/tmp_bt/mods/photo_motion.log"
#define PM_MAGIC 0x314d4850u               /* "PHM1", also the first word of the file */

enum { A_THREAD, A_DETACH, A_OPEN, A_WRITE, A_CLOSE, A_MKDIR, A_DRIVES, A_CODE, D_FSYS = A_CODE, A_N };
extern const uint32_t pm_api[A_N] __attribute__((visibility("hidden")));
static const uint32_t STOCK[A_CODE] = {    /* FNV-1a of the first 12 bytes of each function, 4.04 (motion_log/motion_stock.h) */
    0x8b856d0fu, 0x53001a10u, 0x10bced9bu, 0x56d29098u, 0xa711e3a7u, 0xe6a35509u, 0xfea3466cu
};
#define CALL(i, type) ((type)(uintptr_t)pm_api[i])

/* ---------------- the camera core's memory: views, all read-only ---------------- */
enum { V_RING, V_PACKET, V_FLAG, V_SEQ, V_CAP, V_EXPO, V_PATH, V_REC, V_SET, V_TAB, V_LIMIT, V_LENS, V_MODES, V_TABLE, V_K, V_N };
static const struct { uint32_t pa, bytes; } VIEW[V_N] = {
    { 0x0460e000u, 0x2000u },   /* +0xb80 the usual kind; +0xfaa number of the newest picture; +0x115e real places read during this exposure */
    { 0x040bd000u, 0x1000u },   /* +0x9b0 the four packets */
    { 0x04681000u, 0x1000u },   /* +0x66 flags sent to the chip: 0x10 mechanical, 0x50 first curtain, 0x52 silent; +0xc8 kind sent, +0xe5 this photo is silent, +0xe6 and +0xe9: 1 1 = prepared, 0 1 = exposing, 0 0 = none */
    { 0x0432f000u, 0x1000u },   /* +0x384 number of the release, +0x3a8 number of the photo in it */
    { 0x04685000u, 0x1000u },   /* +0xbba release running, 1 over a whole burst */
    { 0x04310000u, 0x1000u },   /* +0x2d8 exposure time: 0x1000 = 1 s, 0x100 more for each stop shorter; +0x30c kind before the exposure: 1 centres, 2 holds, 3 goes on; +0x227 the kind at the press, +0x228 after the set-up (notes/silent.md) */
    { 0x04339000u, 0x1000u },   /* +0xe28 camera path: 2 photo live view, 8 movie standby, 9 recording */
    { 0x04312000u, 0x1000u },   /* +0x2ad Sony's b1_Movie_Rec */
    { 0x0467e000u, 0x3000u },   /* the camera's copies of the chip's settings, and of what it sent last */
    { 0x046fb000u, 0x1000u },   /* +0x9f4 where the copies are, +0xa50 where the sent ones are, one word per page */
    { 0x04613000u, 0x1000u },   /* how far the sensor may go, um: +0xfae live view and video, +0xfb8 Sony's lens table, +0xfba exposure; +0xfbe focal length x 16 */
    { 0x0431f000u, 0x2000u },   /* +0xb50 type of lens (32 bits): 4 usual, 5 adapted, 3 no limits worked out (notes/steady_wide.md); +0x1136, +0x1138 the lens's own limits */
    { 0x04617000u, 0x1000u },   /* +0x126 settings item 0x030099: +0xc0 readout modes, +0xd0 is the sensor centred in them */
    { 0x04702000u, 0x1000u },   /* +0xee4 Sony's lens table, 9 bytes x 10 um: the limit in the exposure. Another mod may change it (notes/travel.md) */
    { 0x04614000u, 0x1000u },   /* +0xa9e settings item 0xf0024; +0xaba K, 1340 = 0.30 degrees: the limit in live view and video. Steady Range changes it */
};
/* What is kept of the settings: 256 bytes each. The chip's own stop for the sensor: page 4 +0x35, +0x7e..0x85, +0x91 (notes/travel.md). */
#define N_SET 12u
static const struct { uint16_t page; uint8_t sent, view; uint32_t at; } SETTING[N_SET] = {
    { 4, 0, V_SET, 0x857u }, { 4, 1, V_SET, 0x957u }, { 5, 0, V_SET, 0x1f57u }, { 5, 1, V_SET, 0x1a57u },
    { 6, 0, V_SET, 0x2157u }, { 6, 1, V_SET, 0x1b57u }, { 16, 0, V_SET, 0xb57u }, { 16, 1, V_SET, 0x2657u },
    { 0x100, 0, V_RING, 0xb2cu }, { 0x101, 0, V_MODES, 0x126u },      /* no pages of the chip: the camera's items 0x170000 and 0x030099, */
    { 0x102, 0, V_TABLE, 0xee4u }, { 0x103, 0, V_K, 0xa9eu },         /* Sony's lens table with its focal lengths behind it, and item 0xf0024 with K */
};
static const uint8_t WRITER[16] = { 0x25, 0x4b, 0x00, 0x22, 0xf0, 0xb5, 0x7b, 0x44, 0x85, 0xb0, 0x24, 0x4d, 0x19, 0x88, 0x01, 0xa8 };

/* ---------------- the file: struct head, N_SET x (struct page, 256 bytes), then the slots ---------------- */
struct slot {                              /* 192 bytes: a packet and what the camera said at that look */
    uint32_t t;                            /* microseconds */
    uint8_t which, ring;                   /* packet 0..3 (id 5..8), 4 = no packet, only the words changed */
    uint8_t prepared, exposing, silent, capturing, rec, looked_late;
    uint16_t places, expo;
    uint8_t kind, kind_sent;               /* behaviour before the exposure, and what the chip was told */
    uint16_t state;                        /* av-cam 0x6460ef30, the display side's mode: 0x507.. in a still release */
    uint32_t seq, count, path;
    uint16_t um_live, um_table, um_expo, focal, um_lens[2];
    uint32_t lens;
    uint16_t k;                            /* the two numbers behind the limits, as they stood at this look */
    uint8_t table[9];
    uint8_t kind_press, kind_setup, kind_usual, told, zero;       /* kind_setup 0xff = not changed; told = the flags sent to the chip */
    uint32_t w[32];
};
_Static_assert(sizeof(struct slot) == 192, "file layout");
struct head {                              /* 64 bytes */
    uint32_t magic, bytes, version, n_set, n_slot, slot_bytes, clock, t_saved, photos, torn, full, looks, gap, t_begin, t_over, file;
};
_Static_assert(sizeof(struct head) == 64, "file layout");
struct page { uint32_t page, sent, at, listed; };

#define SLOTS     12288u                   /* 51 s at 240 packets per second */
#define TOP_BYTES (sizeof(struct head) + N_SET * (sizeof(struct page) + 256u))       /* the file up to the slots; put together behind them */
#define MEM_BYTES ((SLOTS * sizeof(struct slot) + TOP_BYTES + 4095u) & ~4095u)
#define BEFORE_US 1000000u
#define AFTER_US  300000u
#define STUCK_US  40000000u                /* "prepared" or "release running" for so long without any change: not believed any more */
#define BULB_US   900000000u               /* the same for "exposing" */
#define MAX_FILES 100u
#define CHUNK     32768u

struct words { uint8_t kind, prepared, exposing, silent, capturing, rec, table[9]; uint16_t places, expo, k; uint32_t seq, count, path; };
struct pm_state {
    uint32_t magic, on, worker, saved;
    uint32_t view[V_N], mem;
    uint32_t sum[4], tail[4];
    uint32_t n, first, series, end;        /* slots written so far / of this series: first one, is there one, one behind the last wanted */
    uint32_t t_begin, t_over, t_expo, t_change, longest, photos, full, torn, looks, gap, t_look, files, tries, stale;
    struct words was;
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct pm_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct pm_state) <= 256, "must fit --bss 256 (build_photo_motion.py)");

/* The compiler asks for this one when it copies a struct. */
__attribute__((used, visibility("hidden"))) void *memcpy(void *to, const void *from, unsigned n)
{
    volatile uint8_t *d = to;
    const uint8_t *q = from;
    while (n--) *d++ = *q++;
    return to;
}

static inline uint32_t rd32(uint32_t a) { return *(const volatile uint32_t *)(uintptr_t)a; }
static inline uint32_t rd16(uint32_t a) { return *(const volatile uint16_t *)(uintptr_t)a; }
static inline uint8_t rd8(uint32_t a) { return *(const volatile uint8_t *)(uintptr_t)a; }

static uint32_t now_us(int clock)
{
    long ts[2] = { 0, 0 };
    cs_sc3(CS_NR_CLOCKGET, clock, (long)ts, 0);
    return clock ? (uint32_t)ts[0] * 1000000u + (uint32_t)ts[1] / 1000u : (uint32_t)ts[0];
}

static uint32_t view(uint32_t pa, uint32_t bytes)      /* cached, like the core's own (no O_SYNC) */
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, (long)bytes, 1 /* PROT_READ */, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) ? 0u : (uint32_t)m;
}
static void unview(volatile uint32_t *at, uint32_t bytes)
{
    if (*at) cs_sc3(CS_NR_MUNMAP, (long)*at, (long)bytes, 0);
    *at = 0u;
}

/* ---------------- one look ---------------- */
static void read_words(struct words *q)
{
    volatile uint32_t *v = S->view;
    q->kind = (uint8_t)rd32(v[V_EXPO] + 0x30cu);
    q->silent = rd8(v[V_FLAG] + 0xe5u);
    q->prepared = rd8(v[V_FLAG] + 0xe6u);
    q->exposing = rd8(v[V_FLAG] + 0xe9u);
    q->capturing = rd8(v[V_CAP] + 0xbbau);
    q->rec = rd8(v[V_REC] + 0x2adu);
    q->places = (uint16_t)rd16(v[V_RING] + 0x115eu);
    q->expo = (uint16_t)rd16(v[V_EXPO] + 0x2d8u);
    q->seq = rd32(v[V_SEQ] + 0x384u);
    q->count = rd32(v[V_SEQ] + 0x3a8u);
    q->path = rd32(v[V_PATH] + 0xe28u);
    q->k = (uint16_t)rd16(v[V_K] + 0xabau);
    for (uint32_t i = 0; i < 9u; i++) q->table[i] = rd8(v[V_TABLE] + 0xee4u + i);
}
static int filming(const struct words *q) { return q->path == 9u || q->rec == 1u; }

static struct slot *slot_at(uint32_t n) { return (struct slot *)(uintptr_t)(S->mem + (n % SLOTS) * sizeof(struct slot)); }

static struct slot *add(uint32_t t, uint32_t which, const struct words *q)
{
    volatile struct pm_state *s = S;
    if (s->series && s->n - s->first >= SLOTS) { s->full++; return (struct slot *)0; }
    struct slot *p = slot_at(s->n);
    p->t = t;
    p->which = (uint8_t)which;
    p->ring = (uint8_t)rd16(s->view[V_RING] + 0xfaau);
    p->prepared = q->prepared;
    p->exposing = q->exposing;
    p->silent = q->silent;
    p->capturing = q->capturing;
    p->rec = q->rec;
    p->looked_late = t - s->t_look > 14000u;
    p->places = q->places;
    p->expo = q->expo;
    p->state = (uint16_t)rd16(s->view[V_RING] + 0xf30u);
    p->kind = q->kind;
    p->kind_sent = rd8(s->view[V_FLAG] + 0xc8u);
    p->seq = q->seq;
    p->count = q->count;
    p->um_live = (uint16_t)rd16(s->view[V_LIMIT] + 0xfaeu);
    p->um_table = (uint16_t)rd16(s->view[V_LIMIT] + 0xfb8u);
    p->um_expo = (uint16_t)rd16(s->view[V_LIMIT] + 0xfbau);
    p->focal = (uint16_t)rd16(s->view[V_LIMIT] + 0xfbeu);
    p->um_lens[0] = (uint16_t)rd16(s->view[V_LENS] + 0x1136u);
    p->um_lens[1] = (uint16_t)rd16(s->view[V_LENS] + 0x1138u);
    p->lens = rd32(s->view[V_LENS] + 0xb50u);
    p->path = q->path;
    p->k = q->k;
    p->kind_press = rd8(s->view[V_EXPO] + 0x227u);
    p->kind_setup = rd8(s->view[V_EXPO] + 0x228u);
    p->kind_usual = rd8(s->view[V_RING] + 0xb80u);
    p->told = rd8(s->view[V_FLAG] + 0x66u);
    p->zero = 0u;
    for (int i = 0; i < 9; i++) p->table[i] = q->table[i];
    s->n++;
    return p;
}

#define CHECK 0x0f0fu                      /* all half-words of a packet, exclusive-or, as Sony checks it */

static uint32_t copy(const volatile uint32_t *p, uint32_t w[32], uint32_t *x)
{
    uint32_t sum = 1u;
    *x = 0u;
    for (int i = 0; i < 32; i++) {
        *x ^= w[i] = p[i];
        sum = (sum ^ w[i]) * 0x01000193u;
    }
    return sum;
}

/* The packets that are new since the last look (as in motion_log.c): a half-written one has a wrong check sum; one that passes by
 * chance still has the old last half-word and counts only if it is unchanged 0.2 ms later. Returns 1 if the chip's fast record ran. */
static int packets(uint32_t t, const struct words *q, int keep, int *any)
{
    volatile struct pm_state *s = S;
    int fast = 0;
    for (uint32_t k = 0; k < 4u; k++) {
        const volatile uint32_t *p = (const volatile uint32_t *)(uintptr_t)(s->view[V_PACKET] + 0x9b0u + 128u * k);
        uint32_t w[32], x, sum = copy(p, w, &x);
        if (sum == s->sum[k]) continue;
        if (((x ^ x >> 16) & 0xffffu) != CHECK) { s->torn++; continue; }
        if (w[31] >> 16 == s->tail[k]) {
            for (uint32_t t0 = now_us(1); now_us(1) - t0 < 200u;) { }
            if (copy(p, w, &x) != sum) { s->torn++; continue; }
        }
        s->sum[k] = sum;
        s->tail[k] = w[31] >> 16;
        if (!keep) continue;
        *any = 1;
        fast |= (w[1] & 0xffffu) != 0u;    /* bytes 4 and 5: how many words of the record are in this packet */
        struct slot *to = add(t, k, q);
        for (int i = 0; to && i < 32; i++) to->w[i] = w[i];
    }
    return fast;
}

static int differs(const struct words *q)
{
    const volatile struct words *w = &S->was;
    for (int i = 0; i < 9; i++) if (q->table[i] != w->table[i]) return 1;
    return q->k != w->k || q->kind != w->kind || q->prepared != w->prepared || q->exposing != w->exposing || q->silent != w->silent || q->capturing != w->capturing ||
           q->seq != w->seq || q->count != w->count || q->path != w->path;
}

/* 1 = a photo is on its way or being taken. keep = 0: only take note of what is there (after ON, after a movie). */
static int look(int keep)
{
    volatile struct pm_state *s = S;
    struct words q;
    uint32_t t = now_us(1);
    int any = 0, change, active;
    if (s->looks++ && t - s->t_look > s->gap && s->series) s->gap = t - s->t_look;
    read_words(&q);
    change = differs(&q);
    int fast = packets(t, &q, keep && !filming(&q), &any);
    if (keep && change && !any) {
        struct slot *p = add(t, 4u, &q);
        for (int i = 0; p && i < 32; i++) p->w[i] = 0u;
    }
    if (change || !s->t_change) s->t_change = t | 1u;
    if (change && keep && q.exposing && !q.prepared && (!s->was.exposing || s->was.prepared || q.count != s->was.count)) { s->photos++; s->t_expo = t; }
    if (s->was.exposing && !s->was.prepared && (!q.exposing || q.prepared || q.count != s->was.count) && t - s->t_expo > s->longest) s->longest = t - s->t_expo;
    s->was = q;
    s->t_look = t;
    active = fast || ((q.exposing || q.prepared || q.capturing) && t - s->t_change < (q.exposing && !q.prepared ? BULB_US : STUCK_US));
    if (!keep || filming(&q)) return active || filming(&q);
    if (active) {
        if (!s->series) {                  /* it begins: find the slot of one second ago */
            uint32_t f = s->n;
            while (f && s->n - f < SLOTS && t - slot_at(f - 1u)->t <= BEFORE_US) f--;
            s->first = f;
            s->series = 1u;
            s->t_begin = t;
            s->full = s->gap = s->torn = 0u;
            s->photos = q.exposing && !q.prepared;
            s->longest = 0u;
            s->t_expo = t;
        }
        s->t_over = t;
    }
    if (s->series && t - s->t_over <= AFTER_US) s->end = s->n;
    return active;
}

/* ---------------- the memory card, with Sony's file functions (as in motion_log.c) ---------------- */
static char card(void)                     /* drive letter of the first memory card, 0 = none */
{
    uint32_t mask = CALL(A_DRIVES, uint32_t (*)(void))();
    char second = 0;
    for (uint32_t i = 0; i < 26u; i++) {
        uint32_t rec = mask >> i & 1u ? rd32(pm_api[D_FSYS] + 4u * i) : 0u;
        if (!rec) continue;
        const volatile char *d = (const volatile char *)(uintptr_t)(rec + 0x954u);
        if (d[0] != '/' || d[1] != 'd' || d[5] != 'm') continue;
        if (d[6] == 'm' && d[7] == 'c' && d[8] != 'b') return (char)('A' + i);
        if ((d[6] == 's' || (d[6] == 'm' && d[7] == 'c')) && !second) second = (char)('A' + i);
    }
    return second;
}

/* Bytes to the file. After every piece another look: a photo that begins now goes first. 1 = written, 0 = refused, -1 = a photo began. */
static int put(int h, const void *from, uint32_t bytes)
{
    const uint8_t *p = from;
    while (bytes) {
        uint32_t n = bytes > CHUNK ? CHUNK : bytes;
        if (CALL(A_WRITE, int (*)(int, const void *, uint32_t))(h, p, n) != (int)n) return 0;
        p += n;
        bytes -= n;
        if (look(1)) return -1;
    }
    return 1;
}

static int save(char letter, uint32_t slots)
{
    volatile struct pm_state *s = S;
    uint32_t v = now_us(0), k = v % 86400u, first = s->first % SLOTS, one = SLOTS - first;
    uint8_t *top = (uint8_t *)(uintptr_t)(s->mem + SLOTS * sizeof(struct slot)), *to = top + sizeof(struct head);
    volatile struct head *h = (volatile struct head *)top;
    char path[24] = "D:/MOTION";
    int fd = -1, r;
    h->magic = PM_MAGIC;
    h->bytes = sizeof *h;
    h->version = 1u;
    h->n_set = N_SET;
    h->n_slot = slots;
    h->slot_bytes = sizeof(struct slot);
    h->clock = v;
    h->t_saved = s->t_look;
    h->photos = slots ? s->photos : 0u;
    h->torn = s->torn;
    h->full = s->full;
    h->looks = s->looks;
    h->gap = s->gap;
    h->t_begin = s->t_begin;
    h->t_over = s->t_over;
    h->file = s->files;
    for (uint32_t i = 0; i < N_SET; i++) {
        volatile struct page *b = (volatile struct page *)to;
        const uint32_t from = s->view[SETTING[i].view] + SETTING[i].at;
        b->page = SETTING[i].page;
        b->sent = SETTING[i].sent;
        b->at = 0x60000000u + VIEW[SETTING[i].view].pa + SETTING[i].at;
        b->listed = SETTING[i].page >= 0x100u ? b->at : rd32(s->view[V_TAB] + (SETTING[i].sent ? 0xa50u : 0x9f4u) + 4u * SETTING[i].page);
        to += sizeof *b;
        for (uint32_t j = 0; j < 256u; j++) *to++ = rd8(from + j);
    }
    path[0] = letter;
    CALL(A_MKDIR, int (*)(const char *))(path);        /* an error when it is there already */
    path[9] = '/';
    path[10] = slots ? 'P' : 'S';
    const uint32_t two[3] = { k / 3600u, k / 60u % 60u, k % 60u };
    for (int i = 0; i < 3; i++) { path[11 + 2 * i] = (char)('0' + two[i] / 10u); path[12 + 2 * i] = (char)('0' + two[i] % 10u); }
    const char ext[5] = { '.', 'P', 'H', 'M', 0 };
    for (int i = 0; i < 5; i++) path[17 + i] = ext[i];
    if (CALL(A_OPEN, int (*)(const char *, int *, int))(path, &fd, 6)) return 0;
    r = put(fd, top, TOP_BYTES);
    if (one > slots) one = slots;
    if (r == 1 && one) r = put(fd, slot_at(first), one * sizeof(struct slot));
    if (r == 1 && slots > one) r = put(fd, slot_at(0u), (slots - one) * sizeof(struct slot));
    if (CALL(A_CLOSE, int (*)(int))(fd) && r == 1) r = 0;
    return r;
}

static void series_over(void)
{
    volatile struct pm_state *s = S;
    s->series = s->photos = s->longest = s->tries = 0u;
    s->first = s->end = s->n;
}

/* Is this a moment for the card? */
static int quiet(int active, uint32_t us)
{
    volatile struct pm_state *s = S;
    struct words q = s->was;
    return !active && !filming(&q) && now_us(1) - s->t_over >= us;
}

static void try_save(void)
{
    volatile struct pm_state *s = S;
    char letter = card();
    uint32_t slots = s->series ? s->end - s->first : 0u;
    int r = letter ? save(letter, slots) : 0;
    if (r < 0) { cs_log(PM_LOG, "pm_photo_first", s->n); return; }        /* it is written again later */
    cs_log(PM_LOG, r ? (slots ? "pm_saved" : "pm_settings") : "pm_not_saved", slots);
    if (!r && ++s->tries < 3u) { s->t_over = now_us(1); return; }          /* card out, or full: again a little later */
    if (r) s->files++;
    s->saved = 1u;
    if (slots) series_over();
    s->tries = 0u;
}

__attribute__((used, visibility("hidden"))) void *pm_worker(void *arg)
{
    volatile struct pm_state *s = S;
    int active = 0;
    (void)arg;
    look(0);
    s->t_over = s->t_look;
    while (s->on) {
        cs_sleep_ms(1);                    /* the kernel makes 10 ms of it (HZ = 100); a packet stays for 16.7 */
        struct words q = s->was;
        int film = filming(&q) || q.path == 8u;
        active = look(!film && s->files < MAX_FILES);
        if (film || s->files >= MAX_FILES) { cs_sleep_ms(80); continue; }
        if (s->series) {
            uint32_t wait = 3u + s->photos;
            if (quiet(active, (wait > 30u ? 30u : wait) * 1000000u + s->longest)) try_save();
        } else if (!s->saved && quiet(active, 3000000u)) try_save();         /* once after ON: the settings alone */
    }
    if (s->series && quiet(look(1), 1500000u)) try_save();                   /* OFF in the menu: what is there is still kept */
    cs_log(PM_LOG, "pm_files", s->files);
    __sync_synchronize();
    s->worker = 0u;
    return (void *)0;
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */
static uint32_t start(void)
{
    volatile struct pm_state *s = S;
    uint32_t th = 0u, code;
    for (uint32_t i = 0; i < A_CODE; i++) {
        const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(pm_api[i] & ~1u);
        uint32_t h = 0x811c9dc5u;
        for (int k = 0; k < 12; k++) h = (h ^ p[k]) * 0x01000193u;
        if (h != STOCK[i]) return 0x100u | i;
    }
    if (!(code = view(0x03877000u, 4096u))) return 0x200u;
    for (uint32_t i = 0; i < 16u; i++) if (rd8(code + 0xdc0u + i) != WRITER[i]) th = 1u;
    unview(&code, 4096u);
    if (th) return 0x201u;                 /* another camera core than 4.04 */
    if (!(code = view(0x035c6000u, 4096u))) return 0x200u;
    th = rd32(code + 4u) != 0x4c49524fu;   /* "ORIL" */
    unview(&code, 4096u);
    if (th) return 0x202u;
    for (uint32_t i = 0; i < V_N; i++) if (!(s->view[i] = view(VIEW[i].pa, VIEW[i].bytes))) return 0x300u | i;
    long m = cs_sc6(CS_NR_MMAP2, 0, (long)MEM_BYTES, 3, 0x4022 /* private, anonymous, no reserve */, -1, 0);
    s->mem = cs_is_err(m) ? 0u : (uint32_t)m;
    if (!s->mem) return 0x3ffu;
    s->magic = PM_MAGIC;
    s->on = s->worker = 1u;
    __sync_synchronize();
    if (CALL(A_THREAD, int (*)(void *, const void *, void *, void *))(&th, (const void *)0, (void *)((uintptr_t)&pm_worker | 1u), (void *)0)) return 0x500u;
    CALL(A_DETACH, int (*)(uint32_t))(th);
    return 0u;
}

static void tidy(void)
{
    volatile struct pm_state *s = S;
    for (uint32_t i = 0; i < V_N; i++) unview(&s->view[i], VIEW[i].bytes);
    unview(&s->mem, MEM_BYTES);
    for (uint32_t i = 0; i < sizeof(struct pm_state) / 4u; i++) ((volatile uint32_t *)s)[i] = 0u;
}

__attribute__((used, visibility("hidden"))) void pm_start(int on, uint32_t rec)
{
    (void)on;
    if (S->magic == PM_MAGIC && S->worker) return;
    tidy();
    uint32_t r = start();
    cs_log(PM_LOG, r ? "pm_refused" : "pm_on", r);
    if (r) { tidy(); mod_show_err(rec, PM_NAME, (uint32_t)(uintptr_t)&pm_start & ~1u); }
}
__attribute__((naked, visibility("default"))) void pm_on(void) { __asm__ volatile("mov r1, r4\n\tb.w pm_start"); }   /* r4 = the loader's record */

__attribute__((used, visibility("hidden"))) void pm_stop(int on, uint32_t rec)
{
    volatile struct pm_state *s = S;
    const uint32_t here = (uint32_t)(uintptr_t)&pm_stop & ~1u;
    (void)on;
    mod_off_again(rec, PM_NAME, here);
    if (s->magic != PM_MAGIC) return;
    s->on = 0u;
    __sync_synchronize();
    for (int i = 0; i < 400 && s->worker; i++) cs_sleep_ms(20);      /* a file that is being written is finished first */
    if (s->worker) {                       /* never take the memory from under a running thread */
        cs_log(PM_LOG, "pm_off_busy", 0u);
        (void)mod_off_kept(rec, PM_NAME, "Photo Motion: press again", here);
        return;
    }
    cs_log(PM_LOG, "pm_off", 0u);
    tidy();
}
__attribute__((naked, visibility("default"))) void pm_off(void) { __asm__ volatile("mov r1, r4\n\tb.w pm_stop"); }
