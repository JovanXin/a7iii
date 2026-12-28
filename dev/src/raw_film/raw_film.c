/* raw_film.c - RAW Film for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only, no hooks.
 *
 * Films RAW along with Sony's own clip: ON, then the red button starts and stops both. Or a test film of some seconds in movie standby.
 * Sony's camera core can give a RAW picture of a movie frame next to the normal one (notes/raw4k.md). It keeps twelve frame objects; each
 * is prepared one whole frame before the hardware is set up for it. In that time this mod writes into the object what Sony's own
 * one-shot request leaves there: number, address, size, kind and "RAW wanted". Sony's code then sets up the hardware. The finished frames go from
 * their memory to both cards with the function that saves Sony's photos (Fsys_WriteDirectFile): the main processor never touches them.
 *
 * What it writes in the camera's memory: these five fields of a prepared frame object, and at the end the lock object's marks, as Sony's own
 * stop does. No register, no code. The memory for the frames comes from Sony's memory manager (672 MB in standby, 400 MB along with a clip) and
 * is given back after the film. While the mod only waits for the red button it holds nothing. If a frame does not come back from the hardware, the memory stays reserved: only the battery helps then.
 *
 *   0x643496bc  twelve frame objects, 0xeb8 each, in use = first word 0x646bdc10: +0xbc a photo's memory number, +0x16c RAW width once it is set up,
 *               +0x1b0 sensor mode, +0xe28 / +0xe29 photo / RAW wanted, +0xe2a number, +0xe2c address, +0xe30 size, +0xe34 kind
 *   0x643ab4ac  lock object, 0x28 each, index in 0x6468d490: +0 +8 +9 done, +0xa 2 = a RAW is finished, +0xc its number, +0x10 its address
 *   0x639345d8  prepares a frame   0x6393ca30, 0x6393cb40  look at "RAW wanted"   0x63adfe20  "RAW finished"
 *   kinds: 2 = one byte per pixel (Sony's normal compressed RAW), 1 and 4 = half a byte
 *
 * Files: X:/RF0001/F0000000.RAW (number of its first frame; bare frames, no header) and INFO.TXT on each card, see notes/raw4k.md.
 * Threads: one looks at the frames about every millisecond and owns all memory slots, one for each card saves.
 * Log: /tmp_bt/mods/raw_film.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/lab_hub.h"
#include "../cinema_common/cinema_draw.h"
#include "../mod_common/mod_shown.h"

#define RF_LOG       "/tmp_bt/mods/raw_film.log"
#define RF_MAGIC     0x314d4652u     /* "RFM1" */
#define STILL_MS     3000u
#define DONE_MS      1500u
#define WORK_BYTES   0x14000u        /* the film's tables, then the text with one read of Sony's list */
#define TEXT_MAX     0xf000u
#define MAX_PIECES   14u
#define MAX_SLOTS    168u
#define GROUP        5u              /* frames in one file, at most 8 */
#define OBJECTS      12u
#define OBJ_LEN      0xeb8u
#define IN_USE       0x646bdc10u
#define NO           0xffffu

enum { FINE, E_CARD, E_NAME, E_OPEN, E_WRITE, E_CLOSE, E_MEM, E_BUSY, E_MODE, E_NOT_DONE, E_SIZE, E_FULL, E_THREAD };
enum { CFG_START, CFG_PICTURE, CFG_FORMAT, CFG_CARDS, CFG_FRAMES, CFG_LENGTH };

enum { A_NEW, A_EV_CTOR, A_EV_PUSH, A_EV_MGR, A_PTHREAD_CREATE, A_PTHREAD_DETACH, A_GE_INST, A_POSTRENDER, A_CANVAS, A_SCISSOR,
       A_BEGIN, A_END, A_FILLRECT, A_PAINT_ASK, A_PAINT_DONE, A_PAINT_N, A_OPEN, A_WRITE, A_CLOSE, A_LETTER, A_ALLOC, A_EXTENT, A_FREE, A_FLUSH, A_MKDIR, A_N };
extern const uint32_t rf_api[] __attribute__((visibility("hidden")));
extern const uint32_t rf_vu_api[] __attribute__((visibility("hidden")));
extern const uint32_t rf_fs_api[] __attribute__((visibility("hidden")));

/* The camera core's pages (physical). Only the first one and the pool of frame objects are mapped for writing. */
enum { P_LOCK, P_WHICH, P_PATH, P_MODE, P_PREPARE, P_LOOKS, P_CODE2, P_N };
static const uint32_t PAGE[P_N] = { 0x043ab000u, 0x0468d000u, 0x04339000u, 0x040e1000u, 0x03934000u, 0x0393c000u, 0x03adf000u };
#define POOL_PAGE  0x04349000u
#define POOL_BYTES 0xc000u

struct rf_state {
    uint8_t  cfg[8];                 /* the loader writes the chosen option indices here */
    uint32_t magic, on, worker;
    uint32_t gfxeng;
    uint32_t page[P_N], pool;
    uint32_t ui_rec;                 /* isMovieRecording(), asked on the UI thread */
    uint32_t next_no, last_err;
    uint32_t stuck;                  /* a frame never came back: hands off until the battery was out */
    uint32_t show_until, painted, paint_left, paint_ms, text_ver;
    char     text[44];
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct rf_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct rf_state) <= 512, "rf_state must fit --bss 512 (build_raw_film.py)");

#define NONE (~0u)
static inline uint32_t rd32(uint32_t a) { return *(const volatile uint32_t *)(uintptr_t)a; }
static inline uint32_t rd16(uint32_t a) { return *(const volatile uint16_t *)(uintptr_t)a; }
static inline uint32_t rd8(uint32_t a)  { return *(const volatile uint8_t *)(uintptr_t)a; }
static inline void wr32(uint32_t a, uint32_t v) { *(volatile uint32_t *)(uintptr_t)a = v; }
static inline void wr16(uint32_t a, uint32_t v) { *(volatile uint16_t *)(uintptr_t)a = (uint16_t)v; }
static inline void wr8(uint32_t a, uint32_t v)  { *(volatile uint8_t *)(uintptr_t)a = (uint8_t)v; }

/* The compiler calls this one for "= { 0 }". */
__attribute__((used, visibility("hidden"))) void *memset(void *d, int c, uint32_t n)
{
    volatile uint8_t *p = (volatile uint8_t *)d;
    while (n--) *p++ = (uint8_t)c;
    return d;
}

static uint32_t path_now(void) { return rd32(S->page[P_PATH] + 0xe28u); }                 /* 2 = photo live view, 8 = movie, 9 = recording */
static uint32_t mode_now(void) { return rd32(S->page[P_MODE] + 0x498u); }

/* ---------------- box and log (as in RAW Probe) ---------------- */

static uint32_t t_add(char *t, uint32_t k, const char *a) { while (a && *a && k < 43u) t[k++] = *a++; return k; }
static uint32_t t_num(char *t, uint32_t k, uint32_t n)
{
    char d[10];
    int dn = 0;
    do { d[dn++] = (char)('0' + n % 10u); n /= 10u; } while (n && dn < 10);
    while (dn && k < 43u) t[k++] = d[--dn];
    return k;
}

/* text, number, text, number (NONE = no number); at most 43 characters. ms = how long it stays. */
static void say(uint32_t ms, const char *a, uint32_t n, const char *b, uint32_t m)
{
    volatile struct rf_state *s = S;
    char t[44];
    uint32_t k = t_add(t, 0u, a);
    if (n != NONE) k = t_num(t, k, n);
    k = t_add(t, k, b);
    if (m != NONE) k = t_num(t, k, m);
    s->text_ver++;                                                    /* odd while the text changes */
    __sync_synchronize();
    for (uint32_t i = 0u; i < 44u; i++) s->text[i] = i < k ? t[i] : 0;
    __sync_synchronize();
    s->text_ver++;
    s->show_until = (cs_now_ms() + ms) | 1u;
}

static void repaint(void)
{
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)rf_api[A_PAINT_N];
    uint32_t mgr = rd32(rf_api[A_EV_MGR]);
    if (!mgr) return;
    if (*n < 2u) *n = 2u;
    void *ev = ((void *(*)(uint32_t))(uintptr_t)rf_api[A_NEW])(0x10u);
    if (!ev) return;
    ((void (*)(void *, uint32_t, uint32_t, uint32_t))(uintptr_t)rf_api[A_EV_CTOR])(ev, 0x150701a0u /* key notice */, 4u, 1u);
    ((void (*)(uint32_t, void *, uint32_t))(uintptr_t)rf_api[A_EV_PUSH])(mgr, ev, 1u);
}

static void nap(uint32_t ms)
{
    volatile struct rf_state *s = S;
    uint32_t now = cs_now_ms();
    if (s->show_until && (int32_t)(now - s->show_until) >= 0) s->show_until = 0u;
    uint32_t want = s->show_until ? s->text_ver + 1u : 0u;
    if (want != s->painted) { s->painted = want; s->paint_left = 2u; s->paint_ms = now - 200u; }
    if (s->paint_left && now - s->paint_ms >= 200u) { s->paint_left--; s->paint_ms = now; repaint(); }
    cs_sleep_ms((long)ms);
}

/* Pages of the core's variables or code (normal cached memory, as the core has it). */
static uint32_t map_page(uint32_t pa, int write, long bytes)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", 0x80000 | (write ? 2 : 0), 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, bytes, write ? 3 : 1, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) || !m ? 0u : (uint32_t)m;
}

/* ---------------- files ---------------- */

typedef int (*open_t)(const char *, uint32_t *, int);
typedef int (*write_t)(uint32_t, const void *, int);
typedef int (*close_t)(uint32_t);

static uint32_t letter_of(int slot)                                   /* slot 1 is mmcb, slot 2 is mmca; 0 = no card */
{
    char dev[10] = { '/', 'd', 'e', 'v', '/', 'm', 'm', 'c', (char)(slot == 1 ? 'b' : 'a'), 0 };
    uint32_t c = ((uint32_t (*)(const char *))(uintptr_t)rf_api[A_LETTER])(dev) & 0xffu;
    return c >= 'A' && c <= 'Z' ? c : 0u;
}

static int is_there(const char *name)
{
    uint32_t h = 0u;
    if (((open_t)(uintptr_t)rf_api[A_OPEN])(name, &h, 1)) return 0;
    ((close_t)(uintptr_t)rf_api[A_CLOSE])(h);
    return 1;
}

/* ---------------- the text files ---------------- */

struct txt { char *b; uint32_t n, out, h; };          /* text, its length, how much of it is on the card, the open file */

static int txt_open(struct txt *t, const char *name)
{
    if (is_there(name)) return E_NAME;
    int rc = ((open_t)(uintptr_t)rf_api[A_OPEN])(name, (uint32_t *)&t->h, 7);
    if (rc) { S->last_err = (uint32_t)rc; t->h = 0u; return E_OPEN; }
    return FINE;
}

/* What is new goes onto the card now, with the directory: Sony's file system would keep both in memory, and after a freeze that is gone. */
static int txt_put(struct txt *t)
{
    int n = (int)(t->n - t->out), rc;
    if (!t->h || !n) return FINE;
    rc = ((write_t)(uintptr_t)rf_api[A_WRITE])(t->h, t->b + t->out, n);
    if (rc != n) { S->last_err = (uint32_t)rc; return E_WRITE; }
    t->out = t->n;
    rc = ((close_t)(uintptr_t)rf_api[A_FLUSH])(t->h);
    if (rc) cs_log(RF_LOG, "rf_not_flushed", (uint32_t)rc);
    return FINE;
}

static int txt_close(struct txt *t)
{
    if (!t->h) return FINE;
    int e = txt_put(t), rc = ((close_t)(uintptr_t)rf_api[A_CLOSE])(t->h);
    t->h = 0u;
    if (rc && !e) { S->last_err = (uint32_t)rc; e = E_CLOSE; }
    return e;
}

static void put_s(struct txt *t, const char *a) { while (*a && t->n < TEXT_MAX) t->b[t->n++] = *a++; }
static void put_d(struct txt *t, const char *name, uint32_t v)
{
    char d[10];
    int n = 0;
    put_s(t, name);
    do { d[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n && t->n < TEXT_MAX) t->b[t->n++] = d[--n];
}
static void put_x(struct txt *t, const char *name, uint32_t v)
{
    put_s(t, name);
    for (int i = 28; i >= 0 && t->n < TEXT_MAX; i -= 4) t->b[t->n++] = "0123456789abcdef"[v >> i & 15u];
}

/* Sony's own list of all reserved memory, as it is. */
static void put_list(struct txt *t)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/proc/udm/dmm_units", CS_O_RDONLY_CLOEXEC, 0), n;
    if (fd < 0) { put_x(t, "no list ", (uint32_t)fd); return; }
    while (t->n < TEXT_MAX && (n = (int)cs_sc3(CS_NR_READ, fd, (long)(t->b + t->n), (long)(TEXT_MAX - t->n))) > 0) t->n += (uint32_t)n;
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
}

/* ---------------- the film ---------------- */

enum { FREE, WITH, FULL, SAVING, RESTING };                           /* a slot: ours, with a frame of Sony's, picture in it, being saved, not to be trusted for a while */
enum { GONE, WAITS, RUNS };                                           /* a frame object: free, prepared, set up */
enum { EMPTY, READY, DONE };                                          /* what a card's thread has to do */

struct shape { uint16_t mode, w, h, joined, vw, vh, left, top; };     /* stored size (both halves side by side), Sony's own note of what is visible */
static const struct shape SHAPE[] = {
    { 0x05, 2016, 1136, 2016, 2000, 1124,  6, 6 }, { 0x07, 2016, 1136, 2016, 2000, 1124, 6, 6 },
    { 0x4c, 4352, 2176, 3864, 3840, 2160, 12, 8 }, { 0x4d, 4352, 2176, 3864, 3840, 2160, 12, 8 },
    { 0x13, 5472, 2828, 5024, 5012, 2820,  6, 4 }, { 0x1f, 6208, 3392, 6024, 6000, 3376, 12, 8 },
};
struct slot { uint32_t pa, n, since; uint16_t no; uint8_t st, seen; };
struct ob   { uint32_t t0, seq; uint16_t slot; uint8_t st, set; };
struct box  { volatile uint32_t run, alive, st; uint32_t card, count, bytes, ms, list[16], files, kb, ms_all, ms_max; int rc; uint16_t slots[8]; char name[24]; };
struct film {
    struct slot s[MAX_SLOTS];
    struct ob   o[OBJECTS];
    struct box  b[2];
    uint16_t q[MAX_SLOTS];                                            /* finished frames in the order of the film */
    uint32_t qn, slots, next;
    uint32_t mode, kind, slot_len, offset, frame_bytes, limit, step;
    uint32_t last_look, seq, seq0, asking, full;
    uint32_t good, lost, holes[8], late, wiped, gap_max, free_min, t_first, t_last, odd;
    uint32_t piece[MAX_PIECES], pieces;
};
_Static_assert(sizeof(struct film) + 0x100u <= WORK_BYTES - TEXT_MAX, "struct film must fit in front of the text");

static uint32_t lock_at(void) { return S->page[P_LOCK] + 0x4acu + 0x28u * (rd8(S->page[P_WHICH] + 0x490u) & 1u); }
static uint32_t ob_at(uint32_t i)
{
    uint32_t a = 0x6bcu + i * OBJ_LEN;                                /* the pool starts at 0x643496bc; its pages are mapped in one piece */
    return S->pool + a;
}

static void hole(struct film *f, uint32_t n)
{
    if (f->lost < 8u) f->holes[f->lost] = n;
    f->lost++;
}

/* The object no longer has our slot: given back by Sony, or already with the next frame. */
static void end_of(struct film *f, struct ob *b, uint32_t now)
{
    struct slot *x = &f->s[b->slot];
    b->slot = NO;
    if (b->set && x->seen) { x->st = FULL; f->q[f->qn++] = (uint16_t)(x - f->s); f->good++; f->t_last = now; if (!f->t_first) f->t_first = now; }
    else { x->st = RESTING; x->since = now; hole(f, x->n); }
}

/* Writes the request into a prepared frame: what Sony's own one-shot request leaves there, but the normal picture stays on. */
static void hand(struct film *f, struct ob *b, uint32_t o)
{
    uint32_t k, i, left = 0u;
    if (cs_now_ms() - b->t0 > f->limit) { f->late++; return; }
    if (rd32(o + 0x1b0u) != f->mode || rd8(o + 0xe28u) || rd8(o + 0xe29u) || rd16(o + 0xbcu) != 0xffffu) { f->odd++; return; }
    for (i = 0u; i < f->slots; i++) left += f->s[i].st == FREE;
    if (left < f->free_min) f->free_min = left;
    if (!left) { f->full = 1u; return; }
    for (k = f->next; f->s[k].st != FREE; k = (k + 1u) % f->slots) { }
    struct slot *x = &f->s[k];
    wr16(o + 0xe2au, x->no);
    wr32(o + 0xe2cu, x->pa);
    wr32(o + 0xe30u, f->slot_len);
    wr8(o + 0xe34u, f->kind);
    __sync_synchronize();
    if (cs_now_ms() - b->t0 > f->limit) { f->late++; return; }        /* without the flag the other fields mean nothing */
    x->st = WITH;
    x->seen = 0u;
    x->n = (b->seq - f->seq0) / f->step;
    b->slot = (uint16_t)k;
    f->next = (k + 1u) % f->slots;
    wr8(o + 0xe29u, 1u);
    __sync_synchronize();
}

/* One look at Sony's twelve frame objects, about every millisecond. Only this thread changes slots. */
static void look(struct film *f)
{
    uint32_t now = cs_now_ms(), since = f->last_look, l = lock_at(), i, k;
    if (now - since > f->gap_max) f->gap_max = now - since;
    f->last_look = now;
    if (rd8(l + 0xau) == 2u) {                                        /* "RAW finished": which one? The frames before it are finished as well. */
        uint32_t pa = rd32(l + 0x10u);
        for (i = 0u; i < OBJECTS; i++) if (f->o[i].slot != NO && f->o[i].set && f->s[f->o[i].slot].pa == pa)
            for (k = 0u; k < OBJECTS; k++) if (f->o[k].slot != NO && f->o[k].set && (int32_t)(f->o[k].seq - f->o[i].seq) <= 0) f->s[f->o[k].slot].seen = 1u;
    }
    for (i = 0u; i < f->slots; i++) if (f->s[i].st == RESTING && now - f->s[i].since > 500u) f->s[i].st = FREE;
    for (i = 0u; i < OBJECTS; i++) {
        struct ob *b = &f->o[i];
        uint32_t o = ob_at(i), use = rd32(o) == IN_USE, w = use ? rd32(o + 0x16cu) : 0u;
        if (b->slot != NO && (!use || (b->set && !w))) end_of(f, b, now);
        if (!use) { b->st = GONE; continue; }
        if (w) {                                                      /* the set-up is over */
            if (b->st == WAITS) {
                if (b->slot != NO) b->set = 1u;
                else if (f->asking && b->seq >= f->seq0 && !((b->seq - f->seq0) % f->step) && !f->full) hole(f, (b->seq - f->seq0) / f->step);
            }
            b->st = RUNS;
            continue;
        }
        if (b->st == WAITS && b->slot != NO && (rd8(o + 0xe29u) != 1u || rd32(o + 0xe2cu) != f->s[b->slot].pa)) {
            f->s[b->slot].st = RESTING;                               /* Sony was still preparing it, or it is the next frame already */
            f->s[b->slot].since = now;
            b->slot = NO;
            f->wiped++;
            if (now - b->t0 > 2u * f->limit) { hole(f, (b->seq - f->seq0) / f->step); b->st = GONE; }
        }
        if (b->st != WAITS) {                                         /* new. Sony may still be preparing it: write at the next look */
            b->st = WAITS;
            b->set = 0u;
            b->slot = NO;
            b->t0 = since;
            b->seq = f->seq++;
            continue;
        }
        if (b->slot == NO && f->asking && !f->full && b->seq >= f->seq0 && !((b->seq - f->seq0) % f->step)) hand(f, b, o);
    }
}

static int with_sony(const struct film *f) { for (uint32_t i = 0u; i < OBJECTS; i++) if (f->o[i].slot != NO) return 1; return 0; }

/* ---------------- the cards ---------------- */

static void *rf_writer(void *arg)
{
    struct box *b = (struct box *)arg;
    /* the time in Sony's form: 0, time, date, time, date, ffff, 0, ffff, 0, ffff, time. All our files say 28 Dec 2026, 12:00. */
    static const uint16_t when[11] = { 0, 0x6000, 0x5d9c, 0x6000, 0x5d9c, 0xffff, 0, 0xffff, 0, 0xffff, 0x6000 };
    while (b->run) {
        if (b->st != READY) { cs_sleep_ms(1); continue; }
        uint32_t t0 = cs_now_ms();
        b->rc = ((int (*)(const char *, const uint16_t *, uint32_t, uint32_t *, uint32_t))(uintptr_t)rf_fs_api[0])(b->name, when, b->bytes, b->list, b->count);
        b->ms = cs_now_ms() - t0;
        __sync_synchronize();
        b->st = DONE;
        __sync_synchronize();
    }
    b->alive = 0u;
    return (void *)0;
}

/* Collects what the cards have saved and gives each idle one the next frames; last = no more will come, small groups too. 0 = all is done. */
static int cards(struct film *f, int last, int *err)
{
    int busy = 0;
    for (uint32_t w = 0u; w < 2u; w++) {
        struct box *b = &f->b[w];
        if (b->st == DONE) {
            for (uint32_t i = 0u; i < b->count; i++) { if (b->rc) hole(f, f->s[b->slots[i]].n); f->s[b->slots[i]].st = FREE; }
            if (b->rc) { S->last_err = (uint32_t)b->rc; *err = E_WRITE; f->good -= b->count; b->run = 0u; cs_log(RF_LOG, "rf_card_stops", (uint32_t)b->rc); }
            else { b->files++; b->kb += b->bytes >> 10; b->ms_all += b->ms; if (b->ms > b->ms_max) b->ms_max = b->ms; }
            b->st = EMPTY;
        }
        if (b->run && b->st == EMPTY && f->qn && (last || f->qn >= GROUP)) {
            uint32_t n = 0u, i, v;
            while (n < GROUP && n < f->qn && (!n || f->s[f->q[n]].n == f->s[f->q[n - 1u]].n + 1u)) {
                struct slot *x = &f->s[f->q[n]];
                x->st = SAVING;
                b->slots[n] = f->q[n];
                b->list[2u * n] = x->pa + f->offset;
                b->list[2u * n + 1u] = f->frame_bytes;
                n++;
            }
            for (i = 2u * n; i < 16u; i++) b->list[i] = 0u;
            for (v = f->s[f->q[0]].n, i = 17u; i >= 11u; i--, v /= 10u) b->name[i] = (char)('0' + v % 10u);
            for (i = n; i < f->qn; i++) f->q[i - n] = f->q[i];
            f->qn -= n;
            b->count = n;
            b->bytes = n * f->frame_bytes;
            __sync_synchronize();
            b->st = READY;
            __sync_synchronize();
        }
        busy |= b->st != EMPTY || (b->run && f->qn);
    }
    return busy;
}

/* ---------------- memory ---------------- */

/* Where the frames can lie. In standby Sony's photo slots are free. While a clip records, Sony divides this memory in another way: there are
 * no photo slots then, but three large pieces of that division stay free (notes/raw4k.md, 28 Dec, 12:15). */
struct place { uint32_t unit, len, count, from, to; };
static const struct place STANDBY[] = { { 0x5056eu, 0x3000000u, 14u, 0x96000000u, 0xc0000000u } };
static const struct place CLIP[] = { { 0x36eu, 0xc800000u, 1u, 0x99c00000u, 0xa6400000u }, { 0x36fu, 0x6400000u, 1u, 0xad400000u, 0xb3800000u }, { 0x371u, 0x6400000u, 1u, 0xb9c00000u, 0xc0000000u } };

/* Sony's list: does anything lie between from and to? Line: handle type status alloc open rdv serial relation ADDRESS SIZE extent */
static uint32_t used_by_sony(const char *t, uint32_t n, uint32_t from, uint32_t to)
{
    uint32_t i = 0u, busy = 0u;
    while (i < n) {
        uint32_t w = 0u, v = 0u, in = 0u, adr = 0u;
        for (; i < n && t[i] != '\n'; i++) {
            char c = t[i];
            uint32_t d = c >= '0' && c <= '9' ? (uint32_t)(c - '0') : c >= 'a' && c <= 'f' ? (uint32_t)(c - 'a' + 10) : 16u;
            if (d < 16u) { v = in ? v << 4 | d : d; in = 1u; }
            else if (in) { if (w == 8u) adr = v; if (w == 9u && adr < to && adr + v > from) busy = adr; w++; in = 0u; }
        }
        i++;
    }
    return busy;
}

static void give_back(struct film *f)
{
    for (uint32_t i = f->pieces; i--;) cs_log(RF_LOG, "rf_mem_back", (uint32_t)((int (*)(uint32_t))(uintptr_t)rf_api[A_FREE])(f->piece[i]));
    f->pieces = 0u;
}

/* Pieces from Sony's memory manager, cut into film slots. list = what Sony had reserved a moment ago: a place in use is not asked for, because the
 * manager would wait 10 s for it. */
static int reserve(struct film *f, uint32_t path, const char *list, uint32_t list_n)
{
    volatile struct rf_state *s = S;
    const struct place *p = path == 9u ? CLIP : STANDBY, *end = p + (path == 9u ? 3 : 1);
    for (; p < end && s->on; p++) {
        uint32_t each = p->len / f->slot_len, busy = used_by_sony(list, list_n, p->from, p->to);
        if (busy) { cs_log(RF_LOG, "rf_mem_used", busy); s->last_err = busy; continue; }
        for (uint32_t k = 0u; k < p->count && f->pieces < MAX_PIECES && f->slots + each <= MAX_SLOTS && s->on; k++) {
            uint32_t h = 0u, ext[2] = { 0u, 0u }, t0 = cs_now_ms();
            int rc = ((int (*)(uint32_t, uint32_t, uint32_t *))(uintptr_t)rf_api[A_ALLOC])(p->unit, 0u, &h);
            if (rc || !h) { s->last_err = (uint32_t)rc; cs_log(RF_LOG, "rf_not_free", (uint32_t)rc); break; }
            rc = ((int (*)(uint32_t, uint32_t, uint32_t *))(uintptr_t)rf_api[A_EXTENT])(h, 0u, ext);
            if (rc || rd32(h + 0xcu) != p->unit || rd32(h + 0x14u) != 1u || ext[1] != p->len || (ext[0] & 0xfffffu) || ext[0] < 0x81000000u || ext[0] > 0xc0000000u - p->len) {
                s->last_err = rc ? (uint32_t)rc : 1u;
                cs_log(RF_LOG, "rf_mem_odd", ext[0]);
                ((int (*)(uint32_t))(uintptr_t)rf_api[A_FREE])(h);
                break;
            }
            f->piece[f->pieces++] = h;
            for (uint32_t i = 0u; i < each; i++) { struct slot *x = &f->s[f->slots++]; x->pa = ext[0] + i * f->slot_len; x->no = (uint16_t)rd16(h + 0x10u); x->st = FREE; }
            if (cs_now_ms() - t0 > 1000u) break;                      /* somebody else wants this memory too: do not ask again */
        }
    }
    cs_log(RF_LOG, "rf_mem", f->pieces << 16 | f->slots);
    return f->slots >= 8u;
}

/* ---------------- one film ---------------- */

static struct txt *info(struct txt i[2]) { i[1].n = i[0].n; for (int k = 0; k < 2; k++) txt_put(&i[k]); return &i[0]; }

/* path 9 = along with Sony's clip, until that ends; 8 = a test of ms in standby */
static void film(uint32_t mode, uint32_t path, uint32_t ms)
{
    volatile struct rf_state *s = S;
    static const uint8_t KIND[3] = { 2, 4, 1 }, QUARTERS[5] = { 8, 2, 4, 3, 2 };
    const struct shape *m = (const struct shape *)0;
    uint32_t card[2] = { letter_of(1), letter_of(2) }, no, i, t0, tid = 0u, lines, from, lb, sec = NONE, was;
    int e = FINE, x;
    cs_log(RF_LOG, "rf_film", mode << 16 | path);
    s->last_err = 0u;
    for (i = 0u; i < sizeof SHAPE / sizeof SHAPE[0]; i++) if (SHAPE[i].mode == mode) m = &SHAPE[i];
    if (!m) { say(8000u, "RAW FILM: NOT IN THIS VIDEO MODE ", mode, 0, NONE); return; }
    if (s->cfg[CFG_CARDS] == 1u) card[1] = 0u;
    if (s->cfg[CFG_CARDS] == 2u) card[0] = 0u;
    if (!card[0] && !card[1]) { say(10000u, "RAW FILM: NO MEMORY CARD", NONE, 0, NONE); return; }
    was = rd8(lock_at());
    if (rd8(lock_at() + 8u) || rd8(lock_at() + 9u) || rd8(lock_at() + 0xau)) { cs_log(RF_LOG, "rf_busy", rd32(lock_at() + 8u)); say(8000u, "RAW FILM: CAMERA BUSY", NONE, 0, NONE); return; }
    long a = cs_sc6(CS_NR_MMAP2, 0, WORK_BYTES, 3, 0x22 /* private, anonymous */, -1, 0);
    if (!a || cs_is_err(a)) { say(10000u, "RAW FILM: TOO LITTLE MEMORY", NONE, 0, NONE); return; }
    struct film *f = (struct film *)(uintptr_t)a;
    char *text = (char *)(uintptr_t)a + (WORK_BYTES - TEXT_MAX);
    struct txt t[2] = { { text, 0u, 0u, 0u }, { text, 0u, 0u, 0u } };
    f->mode = mode;
    f->kind = KIND[s->cfg[CFG_FORMAT] % 3u];
    f->step = s->cfg[CFG_FRAMES] == 1u ? 2u : 1u;
    f->free_min = NONE;
    lb = m->w / 4u * QUARTERS[f->kind];
    lines = s->cfg[CFG_PICTURE] == 0u ? m->h : (s->cfg[CFG_PICTURE] == 1u ? m->vw / 2u : m->vw * 5u / 12u) & ~1u;
    from = lines == m->h ? 0u : (m->top + (m->vh - lines) / 2u) & ~1u;
    f->slot_len = (lb * m->h + 0xfffu) & ~0xfffu;
    f->offset = from * lb & ~0xfffu;
    f->frame_bytes = (((from + lines) * lb + 0xfffu) & ~0xfffu) - f->offset;
    for (i = 0u; i < OBJECTS; i++) f->o[i].slot = NO;
    /* what is reserved now: if the camera stops, INFO.TXT still says it */
    put_list(&t[0]);
    uint32_t list_n = t[0].n;
    /* a folder with a number that is new on every card */
    for (no = s->next_no; !e && no < 10000u; no++) {
        for (i = 0u, x = 0; i < 2u && !x; i++) if (card[i]) {
            char *d = f->b[i].name;
            static const char P[] = "A:/RF0000/F0000000.RAW";
            for (uint32_t k = 0u; k < sizeof P; k++) d[k] = P[k];
            d[0] = (char)card[i];
            for (uint32_t k = 8u, v = no; k >= 5u; k--, v /= 10u) d[k] = (char)('0' + v % 10u);
            d[9] = 0;
            x = ((int (*)(const char *))(uintptr_t)rf_api[A_MKDIR])(d);
            d[9] = '/';
        }
        if (!x) break;
        if (no - s->next_no > 300u) { s->last_err = (uint32_t)x; e = E_NAME; }
    }
    s->next_no = no + 1u;
    put_d(&t[0], "\nRAW Film 1\nfilm=", no);
    put_x(&t[0], " mode=", mode);
    put_d(&t[0], " path=", path);
    put_d(&t[0], "\nkind=", f->kind);
    put_d(&t[0], " width=", m->w);
    put_d(&t[0], " height=", m->h);
    put_d(&t[0], " line_bytes=", lb);
    put_d(&t[0], " offset=", f->offset);
    put_d(&t[0], " frame_bytes=", f->frame_bytes);
    put_d(&t[0], " joined=", m->joined);
    put_d(&t[0], " visible_width=", m->vw);
    put_d(&t[0], " visible_height=", m->vh);
    put_d(&t[0], " left=", m->left);
    put_d(&t[0], " top=", m->top);
    put_d(&t[0], "\nwanted from_line=", from);
    put_d(&t[0], " lines=", lines);
    put_d(&t[0], " every=", f->step);
    put_s(&t[0], "\nsettings");
    for (i = 0u; i < 160u; i++) put_x(&t[0], " ", rd32(s->page[P_MODE] + 0x3c4u + 4u * i));
    put_s(&t[0], "\n");
    for (i = 0u; i < 2u && !e; i++) if (card[i]) {
        char d[24];
        for (uint32_t k = 0u; k < 10u; k++) d[k] = f->b[i].name[k];
        static const char I[] = "INFO.TXT";
        for (uint32_t k = 0u; k < sizeof I; k++) d[10u + k] = I[k];
        e = txt_open(&t[i], d);
    }
    if (!e) info(t);
    if (!e && !reserve(f, path, text, list_n)) e = E_MEM;
    for (i = 0u; i < 2u && !e; i++) if (card[i]) {
        struct box *b = &f->b[i];
        b->run = b->alive = 1u;
        __sync_synchronize();
        if (((int (*)(uint32_t *, void *, void *(*)(void *), void *))(uintptr_t)rf_api[A_PTHREAD_CREATE])(&tid, (void *)0, rf_writer, b)) { b->run = b->alive = 0u; e = E_THREAD; }
        else ((int (*)(uint32_t))(uintptr_t)rf_api[A_PTHREAD_DETACH])(tid);
    }
    /* how long is a frame? watch 8 of them without asking for anything */
    f->last_look = t0 = cs_now_ms();
    f->limit = 0u;
    while (!e && f->seq < 9u && cs_now_ms() - t0 < 2000u) { look(f); if (f->seq <= 1u) t0 = cs_now_ms(); cs_sleep_ms(1); }
    uint32_t period = f->seq > 2u ? (cs_now_ms() - t0) * 10u / (f->seq - 2u) : 0u;       /* tenths of a millisecond; t0 = the 2nd new frame */
    if (!e && (f->seq < 9u || period < 70u || period > 1200u)) e = E_BUSY;
    f->limit = period * 4u / 100u;                                    /* 40 % of a frame */
    f->gap_max = 0u;
    f->seq0 = f->seq;
    f->asking = !e;
    t0 = cs_now_ms();
    while (!e && s->on && path_now() == path && mode_now() == mode && !f->full && (path == 9u || cs_now_ms() - t0 < ms)) {
        look(f);
        cards(f, 0, &e);
        i = (cs_now_ms() - t0) / 1000u;
        if (i != sec) { sec = i; say(3000u, "RAW FILM: ", i, " S, LOST ", f->lost); }
        if (f->good > 24u && f->lost > f->good) e = E_BUSY;           /* this does not work here: stop */
        nap(1u);
    }
    /* no more requests; the frames that have a slot need three more */
    f->asking = 0u;
    for (t0 = cs_now_ms(); with_sony(f) && cs_now_ms() - t0 < DONE_MS;) { look(f); cards(f, 0, &e); cs_sleep_ms(1); }
    if (with_sony(f)) { s->stuck = 1u; if (!e) e = E_NOT_DONE; }
    if (f->seq > f->seq0 && !s->stuck) {                              /* as Sony's own stop does */
        uint32_t l = lock_at();
        wr8(l + 8u, 0u);
        wr8(l + 9u, 0u);
        wr8(l, was);
        __sync_synchronize();
        wr8(l + 0xau, 0u);
    }
    if (f->good) say(60000u, "RAW FILM: SAVING", NONE, 0, NONE);
    while (cards(f, 1, &e)) nap(2u);
    while (f->qn) { hole(f, f->s[f->q[--f->qn]].n); f->good--; }      /* no card is left that could take them */
    for (i = 0u; i < 2u; i++) f->b[i].run = 0u;
    for (i = 0u; i < 2u; i++) while (f->b[i].alive) cs_sleep_ms(2);
    if (s->stuck) cs_log(RF_LOG, "rf_kept_reserved", f->pieces); else give_back(f);
    if (!e && f->full) e = E_FULL;
    put_d(&t[0], "result=", (uint32_t)e);
    put_x(&t[0], " error=", s->last_err);
    put_d(&t[0], " frames=", f->good);
    put_d(&t[0], " lost=", f->lost);
    put_d(&t[0], " period_us=", period * 100u);
    put_d(&t[0], " film_ms=", f->t_last - f->t_first);
    put_s(&t[0], "\nlost");
    for (i = 0u; i < 8u && i < f->lost; i++) put_d(&t[0], " ", f->holes[i]);
    put_d(&t[0], "\nring slots=", f->slots);
    put_d(&t[0], " free_min=", f->free_min == NONE ? f->slots : f->free_min);
    put_d(&t[0], " full=", f->full);
    put_d(&t[0], " look_ms_max=", f->gap_max);
    put_d(&t[0], " late=", f->late);
    put_d(&t[0], " wiped=", f->wiped);
    put_d(&t[0], " odd=", f->odd);
    for (i = 0u; i < 2u; i++) if (card[i]) {
        put_d(&t[0], "\ncard slot=", i + 1u);
        put_d(&t[0], " files=", f->b[i].files);
        put_d(&t[0], " kbytes=", f->b[i].kb);
        put_d(&t[0], " ms=", f->b[i].ms_all);
        put_d(&t[0], " ms_max=", f->b[i].ms_max);
    }
    put_s(&t[0], "\nend\n");
    info(t);
    for (i = 0u; i < 2u; i++) { x = txt_close(&t[i]); if (!e) e = x; }
    cs_log(RF_LOG, "rf_end", (uint32_t)e << 24 | (f->lost > 255u ? 255u : f->lost) << 16 | f->good);
    if (s->last_err) cs_log(RF_LOG, "rf_error", s->last_err);
    if (s->stuck) say(600000u, "RAW FILM: STOP - TAKE THE BATTERY OUT", NONE, 0, NONE);
    else if (e == E_FULL) say(15000u, "RAW FILM: CARDS TOO SLOW, ", f->good, " FRAMES SAVED", NONE);
    else if (e) say(15000u, "RAW FILM: ", f->good, " FRAMES - ERROR ", (uint32_t)e);
    else say(10000u, "RAW FILM: ", f->good, " FRAMES SAVED, LOST ", f->lost);
    cs_sc3(CS_NR_MUNMAP, a, WORK_BYTES, 0);
}

/* ---------------- the thread ---------------- */

static void *rf_worker(void *arg)
{
    volatile struct rf_state *s = S;
    static const uint8_t SECONDS[5] = { 2, 5, 10, 20, 60 };
    uint32_t since = cs_now_ms(), last = 0u, done = 0u, told = 0u;
    (void)arg;
    cs_log(RF_LOG, "rf_thread", path_now());
    while (s->on) {
        uint32_t path = path_now(), now = cs_now_ms(), key = path << 8 | (mode_now() & 0xffu);
        if (key != last) { last = key; since = now; }                 /* the video mode has to stand still for a moment */
        if (path != 9u && s->cfg[CFG_START] == 0u) done = 0u;
        if (!s->stuck && !done && s->cfg[CFG_START] == 0u && path == 9u && now - since >= 300u) { done = 1u; film(mode_now(), 9u, 0u); }
        else if (!s->stuck && !done && s->cfg[CFG_START] == 1u && path == 8u && now - since >= STILL_MS) { done = 1u; film(mode_now(), 8u, SECONDS[s->cfg[CFG_LENGTH] % 5u] * 1000u); }
        else if (!told && s->cfg[CFG_START] == 0u && path == 8u && now - since >= 500u) { told = 1u; say(6000u, "RAW FILM: READY FOR THE RED BUTTON", NONE, 0, NONE); }
        nap(20u);
    }
    s->show_until = 0u;
    cs_log(RF_LOG, "rf_thread_end", s->next_no);
    __sync_synchronize();
    s->worker = 0u;
    return (void *)0;
}

/* ---------------- the box (Sony's UI thread, inside GraphicsEngine::postRender) ---------------- */

typedef struct { uint8_t r, g, b, a; } gpu_color_t;
typedef struct { int16_t x, y, w, h; } gpu_rect_t;
#define CANVAS_IN_SCENE 0x404u

static void gpu_rect(void *canvas, int x, int y, int w, int h, const gpu_color_t *c)
{
    gpu_rect_t r = { (int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h };
    ((void (*)(void *, const gpu_color_t *, const gpu_rect_t *))(uintptr_t)rf_api[A_FILLRECT])(canvas, c, &r);
}

__attribute__((used, visibility("hidden"))) void rf_draw(void)
{
    volatile struct rf_state *s = S;
    if (s->magic != RF_MAGIC || !s->on) return;
    s->ui_rec = ((uint32_t (*)(uint32_t, uint32_t))(uintptr_t)rf_vu_api[0])(0u, 0u) ? 1u : 0u;
    if (!s->show_until || (s->text_ver & 1u) || !s->text[0]) return;
    void *canvas = ((void *(*)(void))(uintptr_t)rf_api[A_CANVAS])();
    if (!canvas) return;
    int in_scene = *((const volatile uint8_t *)canvas + CANVAS_IN_SCENE) & 1;
    ((void (*)(int, int, int, int))(uintptr_t)rf_api[A_SCISSOR])(0, 0, 640, 480);
    if (!in_scene) ((void (*)(const void *))(uintptr_t)rf_api[A_BEGIN])((const void *)0);
    static const gpu_color_t bg = { 0x10, 0x10, 0x14, 0xff }, fg = { 0xff, 0xff, 0xff, 0xff }, edge = { 0xff, 0x8c, 0x1a, 0xff };
    int n = 0;
    while (n < 43 && s->text[n]) n++;
    int w = n * 12 + 16, x = (640 - w) / 2, y = 80;
    gpu_rect(canvas, x, y, w, 26, &bg);
    gpu_rect(canvas, x, y, 4, 26, &edge);
    for (int i = 0; i < n; i++) {
        const uint8_t *g = cd_glyph(s->text[i]);
        for (int cx = 0; cx < 5; cx++)
            for (int ry = 0; ry < 7;) {
                if (!((g[cx] >> ry) & 1u)) { ry++; continue; }
                int a = ry;
                while (ry < 7 && ((g[cx] >> ry) & 1u)) ry++;
                gpu_rect(canvas, x + 10 + i * 12 + cx * 2, y + 6 + a * 2, 2, (ry - a) * 2, &fg);
            }
    }
    if (!in_scene) ((void (*)(void))(uintptr_t)rf_api[A_END])();
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */

static const uint8_t FP_POSTRENDER[16] = { 0x90, 0xf8, 0x31, 0x32, 0xb0, 0xb5, 0x05, 0x46, 0x00, 0xaf, 0x9b, 0xb1, 0xd0, 0xf8, 0x2c, 0x32 };
static const uint8_t FP_PAINT_ASK[18]  = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x18, 0x78, 0x00, 0x38, 0x18, 0xbf, 0x01, 0x20, 0x80, 0xbd };
static const uint8_t FP_PAINT_DONE[18] = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x1a, 0x78, 0x0a, 0xb1, 0x01, 0x3a, 0x1a, 0x70, 0x80, 0xbd };
static const uint8_t FP_ISREC[16]      = { 0x80, 0xb5, 0x16, 0x22, 0x00, 0xaf, 0x03, 0x23, 0xbd, 0xe8, 0x80, 0x40, 0x71, 0xf6, 0x0d, 0xbb };
#include "raw_film_stubs.h"            /* made by the build script: FP_STUB the jump table entries of the nine library functions, FP_DIRECT, the core's FP_* */

static int same(uint32_t fn, const uint8_t *want, int n)
{
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(fn & ~1u);
    for (int i = 0; i < n; i++) if (p[i] != want[i]) return 0;
    return 1;
}

static int known(void)
{
    if (!same(rf_api[A_POSTRENDER], FP_POSTRENDER, 16) || !same(rf_api[A_PAINT_ASK], FP_PAINT_ASK, 18) ||
        !same(rf_api[A_PAINT_DONE], FP_PAINT_DONE, 18) || !same(rf_vu_api[0], FP_ISREC, 16)) return 0;
    for (int i = 0; i < A_N - A_OPEN; i++) if (!same(rf_api[A_OPEN + i], FP_STUB[i], 12)) return 0;
    return same(rf_fs_api[0], FP_DIRECT, 24);
}

static void unmap_all(void)
{
    volatile struct rf_state *s = S;
    for (int i = 0; i < P_N; i++) { uint32_t a = s->page[i]; s->page[i] = 0u; if (a) cs_sc3(CS_NR_MUNMAP, (long)a, 0x1000, 0); }
    if (s->pool) cs_sc3(CS_NR_MUNMAP, (long)s->pool, POOL_BYTES, 0);
    s->pool = 0u;
}

static void refuse(uint32_t rec, const char *tag, uint32_t v)
{
    volatile struct rf_state *s = S;
    s->on = 0u;
    s->magic = 0u;
    if (s->gfxeng) lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_RAW);
    s->gfxeng = 0u;
    unmap_all();
    cs_log(RF_LOG, tag, v);
    mod_show_err(rec, "RAW Film", (uint32_t)(uintptr_t)&refuse & ~1u);
}

__attribute__((used)) void rf_on(int on, uint32_t rec)
{
    volatile struct rf_state *s = S;
    uint32_t tid = 0u;
    (void)on;
    if (s->magic == RF_MAGIC && s->worker) {                          /* the old thread is still in a call: say ERR */
        cs_log(RF_LOG, "rf_on_busy", s->next_no);
        mod_show_err(rec, "RAW Film", (uint32_t)(uintptr_t)&refuse & ~1u);
        return;
    }
    s->magic = 0u;
    if (s->stuck) { refuse(rec, "rf_battery_first", s->next_no); return; }
    if (!known()) { refuse(rec, "rf_refused", rf_api[A_POSTRENDER]); return; }
    for (int i = 0; i < P_N; i++) {
        s->page[i] = map_page(PAGE[i], i == P_LOCK, 0x1000);
        if (!s->page[i]) { refuse(rec, "rf_nomap", PAGE[i]); return; }
    }
    if (!same(s->page[P_PREPARE] + 0x5d8u, FP_PREPARE, 32) || !same(s->page[P_LOOKS] + 0xa30u, FP_LOOK1, 32) || !same(s->page[P_LOOKS] + 0xb40u, FP_LOOK2, 32) ||
        !same(s->page[P_CODE2] + 0xe20u, FP_DONE, 32)) { refuse(rec, "rf_other_core", rd32(s->page[P_PREPARE] + 0x5d8u)); return; }
    s->pool = map_page(POOL_PAGE, 1, POOL_BYTES);
    if (!s->pool) { refuse(rec, "rf_nomap", POOL_PAGE); return; }
    s->ui_rec = 0u;
    s->show_until = 0u;
    if (!s->next_no) s->next_no = 1u;
    s->on = 1u;
    s->worker = 1u;
    __sync_synchronize();
    s->magic = RF_MAGIC;
    __sync_synchronize();
    uint8_t *ge = ((uint8_t *(*)(void))(uintptr_t)rf_api[A_GE_INST])();
    if (!ge || !lab_hub_register(ge, LAB_SLOT_RAW, (uint32_t)(uintptr_t)&rf_draw)) { s->worker = 0u; refuse(rec, "rf_nohub", (uint32_t)(uintptr_t)ge); return; }
    s->gfxeng = (uint32_t)(uintptr_t)ge;
    int rc = ((int (*)(uint32_t *, void *, void *(*)(void *), void *))(uintptr_t)rf_api[A_PTHREAD_CREATE])(&tid, (void *)0, rf_worker, (void *)0);
    if (rc) { s->worker = 0u; refuse(rec, "rf_nothread", (uint32_t)rc); return; }
    ((int (*)(uint32_t))(uintptr_t)rf_api[A_PTHREAD_DETACH])(tid);
    cs_log(RF_LOG, "rf_on", s->cfg[CFG_START] | (uint32_t)s->cfg[CFG_PICTURE] << 4 | (uint32_t)s->cfg[CFG_FORMAT] << 8 | (uint32_t)s->cfg[CFG_CARDS] << 12 | (uint32_t)s->cfg[CFG_FRAMES] << 16);
}

__attribute__((used)) void rf_off(int on)
{
    volatile struct rf_state *s = S;
    (void)on;
    if (s->magic != RF_MAGIC) return;
    s->on = 0u;
    __sync_synchronize();
    if (s->gfxeng) lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_RAW);
    s->gfxeng = 0u;
    /* The thread must be gone before the code may go. Sony's memory manager can hold it for 10 s, a slow card for some seconds. */
    for (int i = 0; i < 2500 && s->worker; i++) cs_sleep_ms(10);
    if (s->worker) { cs_log(RF_LOG, "rf_off_busy", s->next_no); return; }
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)rf_api[A_PAINT_N];
    if (*n < 2u) *n = 2u;                                             /* wipe the box off the screen */
    s->magic = 0u;
    unmap_all();
    cs_log(RF_LOG, "rf_off", s->next_no);
    cs_sleep_ms(20);
}
