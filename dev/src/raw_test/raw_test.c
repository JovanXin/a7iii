/* raw_test.c - RAW Test for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only, no hooks.
 *
 * Asks Sony's camera core for single RAW pictures of the live picture in movie standby and saves them as files; then measures how
 * fast the cards take data from that memory. The core can do the first by itself: it is the service command "take one RAW of the
 * live picture" (notes/raw4k.md). This mod fills in the same record as the command does. Sony's own code then sets up the
 * hardware, says when the picture is finished and how large it is. The picture goes from its memory to the card with the function
 * that saves Sony's own photos (Fsys_WriteDirectFile): the main processor never reads or writes that memory.
 *
 * What it writes in the camera's memory: the request record (number, address, size, kind, "RAW wanted") and the lock byte with its
 * three marks, as Sony's own start and stop routines do. No register, no code. The picture goes to 48 MB that Sony's memory manager
 * has reserved for us; they are given back afterwards. If a picture is started and does not finish, nothing is touched any more and
 * the memory stays reserved, because the hardware may still write to it: only the battery helps then.
 *
 *   0x640e4ef8  request record: +0x14 .. +0x1c wishes (+0x1a = RAW), +0x1e memory number, +0x20 address, +0x24 size, +0x60 kind
 *   0x643ab4ac  lock object, 0x28 each, index in 0x6468d490: +0 +8 +9 done, +0xa 0 free / 1 taken by a frame / 2 finished, +0xc number,
 *               +0x10 address, +0x14 width, height, width, height, visible width, visible height, 0, 0, left, top
 *   0x63935380  the once-per-frame reader of the record        0x63adfe20  sets the lock to 2
 *   0x63adfc5c / 0x63adfce8  Sony's start and stop of the service command
 *   kinds: 0 = 16 bit, 1 = half a byte per pixel with a curve, 2 = one byte (Sony's normal compressed RAW), 3 = 6 bit, 4 = like 1, straight
 *
 * When: 3 s after the live picture of a movie mode stands (no menu, no recording), once for each mode; the speed test once.
 * One thread while the mod is ON, a second one while both cards are measured at the same time.
 * Log: /tmp_bt/mods/raw_test.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/lab_hub.h"
#include "../cinema_common/cinema_draw.h"
#include "../mod_common/mod_shown.h"

#define RT_LOG       "/tmp_bt/mods/raw_test.log"
#define RT_MAGIC     0x31545752u     /* "RWT1" */
#define STILL_MS     3000u
#define TAKEN_MS     500u
#define DONE_MS      1500u
#define MAX_TAKES    12u
#define PAGES_BYTES  0x10000u        /* working memory: the text file and one read of Sony's list */
#define TEXT_MAX     0xf000u
#define UNIT_48MB    0x5056eu        /* one photo RAW slot of Sony's */
#define UNIT_24MB    0x50505u

enum { CFG_KINDS, CFG_SPEED };
static const uint8_t KIND[5] = { 2, 1, 4, 3, 0 }, QUARTERS[5] = { 8, 2, 4, 3, 2 };   /* order of the pictures; quarter bytes per pixel of kind 0..4 */

enum { A_NEW, A_EV_CTOR, A_EV_PUSH, A_EV_MGR, A_PTHREAD_CREATE, A_PTHREAD_DETACH, A_GE_INST, A_POSTRENDER, A_CANVAS, A_SCISSOR,
       A_BEGIN, A_END, A_FILLRECT, A_PAINT_ASK, A_PAINT_DONE, A_PAINT_N, A_OPEN, A_WRITE, A_CLOSE, A_LETTER, A_REMOVE, A_ALLOC, A_EXTENT, A_FREE, A_FLUSH, A_N };
extern const uint32_t rt_api[] __attribute__((visibility("hidden")));
extern const uint32_t rt_vu_api[] __attribute__((visibility("hidden")));
extern const uint32_t rt_fs_api[] __attribute__((visibility("hidden")));

/* The camera core's pages (physical). Only the first two are mapped for writing. */
enum { P_REQ, P_LOCK, P_WHICH, P_ARGS, P_PATH, P_MODE, P_PERMIT, P_CODE, P_CODE2, P_N };
static const uint32_t PAGE[P_N] = { 0x040e4000u, 0x043ab000u, 0x0468d000u, 0x04356000u, 0x04339000u, 0x040e1000u, 0x040e2000u, 0x03935000u, 0x03adf000u };
#define VA_REQ  0x640e4ef8u
#define VA_LOCK 0x643ab4acu
#define REQ     (S->page[P_REQ] + 0xef8u)
static const uint8_t FP_READER[32] = { 0x6f, 0x6d, 0x97, 0xf8, 0x18, 0x90, 0x80, 0x46, 0xb9, 0xf1, 0x00, 0x0f, 0x08, 0xd0, 0x81, 0x7a,
                                       0x31, 0xb9, 0xa8, 0x68, 0x00, 0xf5, 0x7a, 0x60, 0x14, 0x30, 0x0c, 0xf0, 0xb1, 0xf1, 0x70, 0xb9 };
static const uint8_t FP_DONE[32]   = { 0x10, 0xb5, 0xff, 0xf7, 0x0d, 0xff, 0x02, 0x23, 0x28, 0x21, 0x09, 0x4c, 0x7c, 0x44, 0x83, 0x72,
                                       0x08, 0x4b, 0x7b, 0x44, 0x1a, 0x78, 0x4a, 0x43, 0x07, 0x4b, 0x27, 0x39, 0x7b, 0x44, 0x98, 0x18 };

struct rt_state {
    uint8_t  cfg[8];                 /* the loader writes the chosen option indices here */
    uint32_t magic, on, worker;
    uint32_t gfxeng;
    uint32_t page[P_N];
    uint32_t ui_rec;                 /* isMovieRecording(), asked on the UI thread */
    uint32_t takes, done[MAX_TAKES];
    uint32_t next_no, last_err;
    uint32_t stuck;                  /* a picture never finished: hands off until the battery was out */
    uint32_t mem, mem_pa, mem_len, mem_no;
    uint32_t t_taken, t_done;
    uint32_t measured;               /* the speed test runs once */
    uint32_t second, second_ms, second_rc;  /* the thread for the other card: 1 = running */
    uint32_t show_until, painted, paint_left, paint_ms, text_ver;
    char     text[44];
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct rt_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct rt_state) <= 512, "rt_state must fit --bss 512 (build_raw_test.py)");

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
static int recording(void)     { return path_now() == 9u || S->ui_rec == 1u; }
static int go_on(void)         { return S->on && !recording(); }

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
    volatile struct rt_state *s = S;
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
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)rt_api[A_PAINT_N];
    uint32_t mgr = rd32(rt_api[A_EV_MGR]);
    if (!mgr) return;
    if (*n < 2u) *n = 2u;
    void *ev = ((void *(*)(uint32_t))(uintptr_t)rt_api[A_NEW])(0x10u);
    if (!ev) return;
    ((void (*)(void *, uint32_t, uint32_t, uint32_t))(uintptr_t)rt_api[A_EV_CTOR])(ev, 0x150701a0u /* key notice */, 4u, 1u);
    ((void (*)(uint32_t, void *, uint32_t))(uintptr_t)rt_api[A_EV_PUSH])(mgr, ev, 1u);
}

static void nap(uint32_t ms)
{
    volatile struct rt_state *s = S;
    uint32_t now = cs_now_ms();
    if (s->show_until && (int32_t)(now - s->show_until) >= 0) s->show_until = 0u;
    uint32_t want = s->show_until ? s->text_ver + 1u : 0u;
    if (want != s->painted) { s->painted = want; s->paint_left = 2u; s->paint_ms = now - 200u; }
    if (s->paint_left && now - s->paint_ms >= 200u) { s->paint_left--; s->paint_ms = now; repaint(); }
    cs_sleep_ms((long)ms);
}

/* ---------------- memory ---------------- */

/* One page of the core's variables or code (normal cached memory, as the core has it). */
static uint32_t map_page(uint32_t pa, int write)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", 0x80000 | (write ? 2 : 0), 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, 0x1000, write ? 3 : 1, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) || !m ? 0u : (uint32_t)m;
}

/* Sony's memory manager gives us one photo RAW slot. If somebody has it, the manager waits 10 s and says no. */
static int reserve(void)
{
    volatile struct rt_state *s = S;
    static const uint32_t unit[2] = { UNIT_48MB, UNIT_24MB };
    static const uint32_t want[2] = { 0x3000000u, 0x1800000u };
    for (int k = 0; k < 2 && s->on; k++) {
        uint32_t h = 0u, ext[2] = { 0u, 0u };
        int rc = ((int (*)(uint32_t, uint32_t, uint32_t *))(uintptr_t)rt_api[A_ALLOC])(unit[k], 0u, &h);
        if (rc || !h) { s->last_err = (uint32_t)rc; cs_log(RT_LOG, "rt_not_free", (uint32_t)rc); continue; }
        rc = ((int (*)(uint32_t, uint32_t, uint32_t *))(uintptr_t)rt_api[A_EXTENT])(h, 0u, ext);
        cs_log(RT_LOG, "rt_mem", ext[0]);
        cs_log(RT_LOG, "rt_mem_len", ext[1]);
        /* the handle: +0xc unit, +0x10 the manager's number for it, +0x14 pieces */
        if (!rc && rd32(h + 0xcu) == unit[k] && rd32(h + 0x14u) == 1u && ext[1] == want[k] && !(ext[0] & 0xfffffu) &&
            ext[0] >= 0x81000000u && ext[0] <= 0xc0000000u - ext[1]) {
            s->mem = h;
            s->mem_pa = ext[0];
            s->mem_len = ext[1];
            s->mem_no = rd16(h + 0x10u);
            cs_log(RT_LOG, "rt_mem_no", s->mem_no);
            return 1;
        }
        s->last_err = rc ? (uint32_t)rc : 1u;
        ((int (*)(uint32_t))(uintptr_t)rt_api[A_FREE])(h);
    }
    return 0;
}

static void give_back(void)
{
    volatile struct rt_state *s = S;
    uint32_t h = s->mem;
    if (!h) return;
    if (s->stuck) { cs_log(RT_LOG, "rt_kept_reserved", s->mem_pa); return; }
    s->mem = 0u;
    cs_log(RT_LOG, "rt_mem_back", (uint32_t)((int (*)(uint32_t))(uintptr_t)rt_api[A_FREE])(h));
}

/* ---------------- one picture ---------------- */

enum { FINE, E_CARD, E_NAME, E_OPEN, E_WRITE, E_CLOSE, E_MEM, E_BUSY, E_NOT_TAKEN, E_NOT_DONE, E_SIZE, E_STOPPED };

static uint32_t lock_at(void) { return S->page[P_LOCK] + 0x4acu + 0x28u * (rd8(S->page[P_WHICH] + 0x490u) & 1u); }

/* Nobody else is using the request, and it is wired as in a stock 4.04. */
static int idle(void)
{
    volatile struct rt_state *s = S;
    uint32_t which = rd8(s->page[P_WHICH] + 0x490u), l = lock_at(), va = VA_LOCK + 0x28u * which;
    return which <= 1u && !rd8(l + 8u) && !rd8(l + 9u) && !rd8(l + 0xau) && !rd32(REQ + 0x14u) && !rd32(REQ + 0x18u) && !rd8(REQ + 0x1cu) &&
           rd32(s->page[P_ARGS] + 0x128u + 0x54u) == VA_REQ && rd32(s->page[P_ARGS] + 0x6cu + 0x54u) == VA_REQ &&
           rd32(s->page[P_ARGS] + 0x128u + 0x58u) == va && rd32(s->page[P_ARGS] + 0x6cu + 0x58u) == va && rd32(s->page[P_PERMIT] + 0x828u);
}

static void ask(uint32_t no, uint32_t pa, uint32_t len, uint32_t kind)
{
    wr16(REQ + 0x1eu, no);
    wr32(REQ + 0x20u, pa);
    wr32(REQ + 0x24u, len);
    wr8(REQ + 0x60u, kind);
    __sync_synchronize();
}

/* note = 10 words of Sony's lock object after the picture */
static int shoot(uint32_t kind, uint32_t note[10])
{
    volatile struct rt_state *s = S;
    uint32_t t0, no = rd16(REQ + 0x1eu), pa = rd32(REQ + 0x20u), len = rd32(REQ + 0x24u), k0 = rd8(REQ + 0x60u);
    for (t0 = cs_now_ms(); !idle(); cs_sleep_ms(5)) if (!go_on() || cs_now_ms() - t0 > 2000u) return E_BUSY;
    if (!go_on()) return E_STOPPED;
    uint32_t l = lock_at(), was = rd8(l);
    ask(s->mem_no, s->mem_pa, s->mem_len, kind);
    if (rd16(REQ + 0x1eu) != s->mem_no || rd32(REQ + 0x20u) != s->mem_pa || rd32(REQ + 0x24u) != s->mem_len || rd8(REQ + 0x60u) != kind) { ask(no, pa, len, k0); return E_BUSY; }
    wr8(l, 0u);                                                       /* as Sony's own start does */
    t0 = cs_now_ms();
    wr8(REQ + 0x1au, 1u);                                             /* the next frame takes it */
    __sync_synchronize();
    while (!rd8(l + 0xau) && cs_now_ms() - t0 < TAKEN_MS) cs_sleep_ms(1);
    wr8(REQ + 0x1au, 0u);                                             /* one is enough: while this is 1 the live picture pauses */
    __sync_synchronize();
    s->t_taken = cs_now_ms() - t0;
    if (!rd8(l + 0xau)) {
        cs_sleep_ms(200);                                             /* a frame may have read it just now */
        if (!rd8(l + 0xau)) { wr8(l, was); ask(no, pa, len, k0); return E_NOT_TAKEN; }
    }
    while (rd8(l + 0xau) != 2u && cs_now_ms() - t0 < DONE_MS) cs_sleep_ms(1);
    s->t_done = cs_now_ms() - t0;
    if (rd8(l + 0xau) != 2u) { s->stuck = 1u; return E_NOT_DONE; }
    cs_sleep_ms(150);                                                 /* some frames more: everything of this one is over */
    for (uint32_t i = 0u; i < 10u; i++) note[i] = rd32(l + 4u * i);
    wr8(l + 8u, 0u);                                                  /* as Sony's own stop does */
    wr8(l + 9u, 0u);
    wr8(l, was);
    __sync_synchronize();
    wr8(l + 0xau, 0u);
    ask(no, pa, len, k0);
    return FINE;
}

/* ---------------- files ---------------- */

typedef int (*open_t)(const char *, uint32_t *, int);
typedef int (*write_t)(uint32_t, const void *, int);
typedef int (*close_t)(uint32_t);

static uint32_t letter_of(int slot)                                   /* slot 1 is mmcb, slot 2 is mmca; 0 = no card */
{
    char dev[10] = { '/', 'd', 'e', 'v', '/', 'm', 'm', 'c', (char)(slot == 1 ? 'b' : 'a'), 0 };
    uint32_t c = ((uint32_t (*)(const char *))(uintptr_t)rt_api[A_LETTER])(dev) & 0xffu;
    return c >= 'A' && c <= 'Z' ? c : 0u;
}

/* X:/RTnnnnab.eee ; two letters say what it is */
static void name_it(char t[17], uint32_t card, uint32_t no, char a, char b, const char *ext)
{
    static const char f[] = "A:/RT0000AA.RAW";
    for (uint32_t i = 0u; i < 16u; i++) t[i] = f[i];
    t[0] = (char)card;
    for (uint32_t i = 8u; i >= 5u; i--, no /= 10u) t[i] = (char)('0' + no % 10u);
    t[9] = a;
    t[10] = b;
    for (uint32_t i = 0u; i < 3u; i++) t[12u + i] = ext[i];
}

static int is_there(const char *name)
{
    uint32_t h = 0u;
    if (((open_t)(uintptr_t)rt_api[A_OPEN])(name, &h, 1)) return 0;
    ((close_t)(uintptr_t)rt_api[A_CLOSE])(h);
    return 1;
}

static const char KINDS[] = "01234";
/* The first number none of our names has on this card. 0 = none left. */
static uint32_t free_number(uint32_t card)
{
    volatile struct rt_state *s = S;
    char t[17];
    for (uint32_t n = s->next_no; n < s->next_no + 300u && n < 10000u; n++) {
        int used = 0;
        for (uint32_t i = 0u; i < 9u && !used; i++) {
            if (i < 5u) name_it(t, card, n, 'K', KINDS[i], "RAW");
            else if (i < 7u) name_it(t, card, n, 'T', i == 5u ? 'A' : 'B', "TXT");
            else name_it(t, card, n, 'S', i == 7u ? '1' : '2', "TMP");
            used = is_there(t);
        }
        if (!used) return n;
    }
    return 0u;
}

/* Sony's function for its own photos: one new file from up to 8 pieces of memory, written by the card controller. */
static int save_direct(const char *name, uint32_t bytes, uint32_t pa, uint32_t piece, uint32_t count, uint32_t *ms)
{
    uint32_t list[16];
    /* the time in Sony's form: 0, time, date, time, date, ffff, 0, ffff, 0, ffff, time. All our files say 28 Dec 2026, 12:00. */
    static const uint16_t when[11] = { 0, 0x6000, 0x5d9c, 0x6000, 0x5d9c, 0xffff, 0, 0xffff, 0, 0xffff, 0x6000 };
    for (uint32_t i = 0u; i < 8u; i++) { list[2u * i] = i < count ? pa : 0u; list[2u * i + 1u] = i < count ? piece : 0u; }
    if (is_there(name)) return E_NAME;
    uint32_t t0 = cs_now_ms();
    int rc = ((int (*)(const char *, const uint16_t *, uint32_t, uint32_t *, uint32_t))(uintptr_t)rt_fs_api[0])(name, when, bytes, list, count);
    *ms = cs_now_ms() - t0;
    if (rc) { S->last_err = (uint32_t)rc; return E_WRITE; }
    return FINE;
}

/* ---------------- the text files ---------------- */

struct txt { char *b; uint32_t n, out, h; };          /* text, its length, how much of it is on the card, the open file */

static int txt_open(struct txt *t, const char *name)
{
    if (is_there(name)) return E_NAME;
    int rc = ((open_t)(uintptr_t)rt_api[A_OPEN])(name, (uint32_t *)&t->h, 7);
    if (rc) { S->last_err = (uint32_t)rc; t->h = 0u; return E_OPEN; }
    return FINE;
}

/* What is new goes onto the card now, with the directory: Sony's file system would keep both in memory, and after a freeze that is gone. */
static int txt_put(struct txt *t)
{
    int n = (int)(t->n - t->out), rc;
    if (!t->h || !n) return FINE;
    rc = ((write_t)(uintptr_t)rt_api[A_WRITE])(t->h, t->b + t->out, n);
    if (rc != n) { S->last_err = (uint32_t)rc; return E_WRITE; }
    t->out = t->n;
    rc = ((close_t)(uintptr_t)rt_api[A_FLUSH])(t->h);
    if (rc) cs_log(RT_LOG, "rt_not_flushed", (uint32_t)rc);
    return FINE;
}

static int txt_close(struct txt *t)
{
    if (!t->h) return FINE;
    int e = txt_put(t), rc = ((close_t)(uintptr_t)rt_api[A_CLOSE])(t->h);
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

/* ---------------- how fast are the cards ---------------- */

/* 192 MB on slot 1, 96 MB on slot 2 */
static uint32_t pieces(int slot) { return (slot == 1 ? 4u : 2u) << (S->mem_len == 0x3000000u ? 0 : 1); }

/* The reserved memory again and again as one file, which is deleted afterwards: a new name that was not on the card. */
static int speed_one(int slot, uint32_t card, uint32_t no, uint32_t *ms)
{
    volatile struct rt_state *s = S;
    char name[17];
    uint32_t piece = s->mem_len, count = pieces(slot);
    name_it(name, card, no, 'S', slot == 1 ? '1' : '2', "TMP");
    int e = save_direct(name, piece * count, s->mem_pa, piece, count, ms);
    if (e != E_NAME) {
        int rc = ((int (*)(const char *))(uintptr_t)rt_api[A_REMOVE])(name);
        if (rc) cs_log(RT_LOG, "rt_not_removed", (uint32_t)rc);
    }
    return e;
}

static void *rt_second(void *arg)
{
    volatile struct rt_state *s = S;
    uint32_t v = (uint32_t)(uintptr_t)arg, ms = 0u;
    s->second_rc = (uint32_t)speed_one(2, v >> 16, v & 0xffffu, &ms);
    s->second_ms = ms;
    __sync_synchronize();
    s->second = 0u;
    return (void *)0;
}

static void speed(struct txt *t)
{
    volatile struct rt_state *s = S;
    uint32_t card[3] = { 0u, letter_of(1), letter_of(2) }, no[3] = { 0u, 0u, 0u }, ms = 0u, tid = 0u;
    int e;
    put_d(t, "speed piece=", s->mem_len);
    txt_put(t);
    for (int k = 1; k <= 2; k++) {
        if (!card[k] || !go_on()) continue;
        say(60000u, "RAW TEST: CARD SPEED, SLOT ", (uint32_t)k, 0, NONE);
        nap(1u);
        no[k] = free_number(card[k]);
        e = no[k] ? speed_one(k, card[k], no[k], &ms) : E_NAME;
        put_d(t, "\nspeed slot=", (uint32_t)k);
        put_d(t, " bytes=", s->mem_len * pieces(k));
        put_d(t, " ms=", ms);
        put_d(t, " result=", (uint32_t)e);
        txt_put(t);
        cs_log(RT_LOG, "rt_speed", (uint32_t)k << 28 | (uint32_t)e << 24 | (ms & 0xffffffu));
        if (e) card[k] = 0u;
    }
    if (card[1] && card[2] && go_on()) {
        say(60000u, "RAW TEST: CARD SPEED, BOTH SLOTS", NONE, 0, NONE);
        nap(1u);
        s->second_ms = 0u;
        s->second_rc = 99u;
        s->second = 1u;
        __sync_synchronize();
        int rc = ((int (*)(uint32_t *, void *, void *(*)(void *), void *))(uintptr_t)rt_api[A_PTHREAD_CREATE])(&tid, (void *)0, rt_second, (void *)(uintptr_t)(card[2] << 16 | no[2]));
        if (rc) s->second = 0u;
        else {
            ((int (*)(uint32_t))(uintptr_t)rt_api[A_PTHREAD_DETACH])(tid);
            e = speed_one(1, card[1], no[1], &ms);
            while (s->second) cs_sleep_ms(5);                         /* it uses the memory: wait for its end in any case */
            put_d(t, "\nspeed both slot1_ms=", ms);
            put_d(t, " result=", (uint32_t)e);
            put_d(t, " slot2_ms=", s->second_ms);
            put_d(t, " result=", s->second_rc);
            cs_log(RT_LOG, "rt_speed_both", ms << 16 | (s->second_ms & 0xffffu));
        }
    }
    put_s(t, "\n");
    s->last_err = 0u;
}

/* ---------------- one mode ---------------- */

static void take(uint32_t mode, uint32_t path)
{
    volatile struct rt_state *s = S;
    static const uint8_t pictures[3] = { 5, 2, 0 };
    uint32_t want = pictures[s->cfg[CFG_KINDS] % 3u], got = 0u, note[10] = { 0u }, no, card;
    char name[17];
    int e = FINE, x;
    cs_log(RT_LOG, "rt_take", mode << 16 | path);
    s->last_err = 0u;
    card = letter_of(1);
    if (!card) card = letter_of(2);
    if (!card) { say(10000u, "RAW TEST: NO MEMORY CARD", NONE, 0, NONE); return; }
    say(60000u, "RAW TEST: WAIT", NONE, 0, NONE);
    nap(1u);
    long m = cs_sc6(CS_NR_MMAP2, 0, PAGES_BYTES, 3, 0x22 /* private, anonymous */, -1, 0);
    if (!m || cs_is_err(m)) { cs_log(RT_LOG, "rt_no_buffer", (uint32_t)m); say(10000u, "RAW TEST: TOO LITTLE MEMORY", NONE, 0, NONE); return; }
    struct txt t = { (char *)(uintptr_t)m, 0u, 0u, 0u };
    no = free_number(card);
    /* before anything is asked for: if the camera stops, this file says what was reserved at that moment */
    put_x(&t, "RAW Test 1, before\nmode=", mode);
    put_s(&t, "\n");
    put_list(&t);
    name_it(name, card, no, 'T', 'A', "TXT");
    e = no ? txt_open(&t, name) : E_NAME;
    x = txt_close(&t);
    if (!e) e = x;
    if (!e) s->next_no = no;
    t.n = t.out = 0u;
    put_x(&t, "RAW Test 1\nmode=", mode);
    put_d(&t, " path=", path);
    /* the report grows with every picture: after a freeze the card holds everything up to that point */
    name_it(name, card, no, 'T', 'B', "TXT");
    if (!e) e = txt_open(&t, name);
    if (!e) e = txt_put(&t);
    if (!e && !reserve()) e = E_MEM;
    if (s->mem) {
        put_x(&t, "\nmemory address=", s->mem_pa);
        put_d(&t, " bytes=", s->mem_len);
        put_d(&t, " number=", s->mem_no);
    }
    put_s(&t, "\nsettings");
    for (uint32_t j = 0u; j < 160u; j++) put_x(&t, " ", rd32(s->page[P_MODE] + 0x3c4u + 4u * j));      /* the core's frame settings */
    put_s(&t, "\n");
    for (uint32_t i = 0u; i < want && !e; i++) {
        uint32_t kind = KIND[i], w, h, bytes, ms = 0u;
        if (!kind && s->mem_len < 0x3000000u) break;                  /* 16 bit needs the large slot */
        if (!go_on() || mode_now() != mode || path_now() != path) { e = E_STOPPED; break; }
        say(60000u, "RAW TEST: HOLD STILL - PICTURE ", i + 1u, " OF ", want);
        nap(1u);
        put_d(&t, "next kind=", kind);
        put_s(&t, "\n");
        if ((e = txt_put(&t)) != FINE) break;
        e = shoot(kind, note);
        cs_log(RT_LOG, "rt_shot", kind << 24 | (uint32_t)e << 16 | (s->t_done & 0xffffu));
        put_d(&t, "picture kind=", kind);
        put_d(&t, " result=", (uint32_t)e);
        put_d(&t, " taken_ms=", s->t_taken);
        put_d(&t, " done_ms=", s->t_done);
        if (!e) {
            w = note[5] & 0xffffu;
            h = note[5] >> 16;
            bytes = w * h / 4u * QUARTERS[kind];
            put_d(&t, " width=", w);
            put_d(&t, " height=", h);
            put_d(&t, " bytes=", bytes);
            put_s(&t, " lock=");
            for (uint32_t j = 0u; j < 10u; j++) put_x(&t, j ? "," : "", note[j]);
            if (w < 64u || h < 64u || w > 8192u || h > 8192u || (w & 15u) || note[4] != s->mem_pa || (note[3] & 0xffffu) != s->mem_no ||
                bytes > s->mem_len) e = E_SIZE;
            else {
                say(60000u, "RAW TEST: SAVING ", i + 1u, " OF ", want);
                nap(1u);
                name_it(name, card, no, 'K', KINDS[kind], "RAW");
                e = save_direct(name, bytes, s->mem_pa, (bytes + 0xfffu) & ~0xfffu, 1u, &ms);
                put_d(&t, " saved=", (uint32_t)e);
                put_d(&t, " save_ms=", ms);
                put_s(&t, " file=");
                put_s(&t, name + 3);
                cs_log(RT_LOG, "rt_saved", (uint32_t)e << 24 | (ms & 0xffffffu));
                if (!e) got++;
            }
        }
        put_s(&t, "\n");
        x = txt_put(&t);
        if (!e) e = x;
    }
    if (!e && s->cfg[CFG_SPEED] == 0u && !s->measured) { s->measured = 1u; speed(&t); }
    give_back();
    put_d(&t, "end result=", (uint32_t)e);
    put_d(&t, " pictures=", got);
    put_x(&t, " error=", s->last_err);
    put_s(&t, "\n");
    if (t.h) {
        x = txt_close(&t);
        if (!e) e = x;
        s->next_no = no + 1u;
    }
    cs_sc3(CS_NR_MUNMAP, m, PAGES_BYTES, 0);
    cs_log(RT_LOG, "rt_end", (uint32_t)e << 24 | got << 16 | no);
    if (s->last_err) cs_log(RT_LOG, "rt_error", s->last_err);
    if (s->stuck) say(600000u, "RAW TEST: STOP - TAKE THE BATTERY OUT", NONE, 0, NONE);
    else if (e == E_STOPPED) say(5000u, "RAW TEST: INTERRUPTED", NONE, 0, NONE);
    else if (e) say(15000u, "RAW TEST: ", got, " SAVED - STOPPED, ERROR ", (uint32_t)e);
    else say(10000u, "RAW TEST: DONE - ", got, " PICTURES SAVED", NONE);
}

/* ---------------- the thread ---------------- */

static void *rt_worker(void *arg)
{
    volatile struct rt_state *s = S;
    uint32_t key = 0u, since = cs_now_ms();
    (void)arg;
    cs_log(RT_LOG, "rt_thread", path_now());
    while (s->on) {
        uint32_t path = path_now(), mode = mode_now(), now = cs_now_ms(), k = (mode << 8 | path) + 1u, seen = 0u;
        int live = path == 8u && !recording();                        /* photo mode never: Sony uses the same request there itself */
        if (k != key || !live) { key = k; since = now; }
        for (uint32_t i = 0u; i < s->takes; i++) seen |= s->done[i] == k;
        if (live && !seen && !s->stuck && s->takes < MAX_TAKES && now - since >= STILL_MS) {
            s->done[s->takes] = k;
            s->takes++;
            take(mode, path);
            since = cs_now_ms();
        }
        nap(50u);
    }
    s->show_until = 0u;
    cs_log(RT_LOG, "rt_thread_end", s->takes);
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
    ((void (*)(void *, const gpu_color_t *, const gpu_rect_t *))(uintptr_t)rt_api[A_FILLRECT])(canvas, c, &r);
}

__attribute__((used, visibility("hidden"))) void rt_draw(void)
{
    volatile struct rt_state *s = S;
    if (s->magic != RT_MAGIC || !s->on) return;
    s->ui_rec = ((uint32_t (*)(uint32_t, uint32_t))(uintptr_t)rt_vu_api[0])(0u, 0u) ? 1u : 0u;
    if (!s->show_until || (s->text_ver & 1u) || !s->text[0]) return;
    void *canvas = ((void *(*)(void))(uintptr_t)rt_api[A_CANVAS])();
    if (!canvas) return;
    int in_scene = *((const volatile uint8_t *)canvas + CANVAS_IN_SCENE) & 1;
    ((void (*)(int, int, int, int))(uintptr_t)rt_api[A_SCISSOR])(0, 0, 640, 480);
    if (!in_scene) ((void (*)(const void *))(uintptr_t)rt_api[A_BEGIN])((const void *)0);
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
    if (!in_scene) ((void (*)(void))(uintptr_t)rt_api[A_END])();
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */

static const uint8_t FP_POSTRENDER[16] = { 0x90, 0xf8, 0x31, 0x32, 0xb0, 0xb5, 0x05, 0x46, 0x00, 0xaf, 0x9b, 0xb1, 0xd0, 0xf8, 0x2c, 0x32 };
static const uint8_t FP_PAINT_ASK[18]  = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x18, 0x78, 0x00, 0x38, 0x18, 0xbf, 0x01, 0x20, 0x80, 0xbd };
static const uint8_t FP_PAINT_DONE[18] = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x1a, 0x78, 0x0a, 0xb1, 0x01, 0x3a, 0x1a, 0x70, 0x80, 0xbd };
static const uint8_t FP_ISREC[16]      = { 0x80, 0xb5, 0x16, 0x22, 0x00, 0xaf, 0x03, 0x23, 0xbd, 0xe8, 0x80, 0x40, 0x71, 0xf6, 0x0d, 0xbb };
#include "raw_test_stubs.h"            /* FP_STUB: the jump table entries of the nine library functions; FP_DIRECT: made by the build script */

static int same(uint32_t fn, const uint8_t *want, int n)
{
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(fn & ~1u);
    for (int i = 0; i < n; i++) if (p[i] != want[i]) return 0;
    return 1;
}

static int known(void)
{
    if (!same(rt_api[A_POSTRENDER], FP_POSTRENDER, 16) || !same(rt_api[A_PAINT_ASK], FP_PAINT_ASK, 18) ||
        !same(rt_api[A_PAINT_DONE], FP_PAINT_DONE, 18) || !same(rt_vu_api[0], FP_ISREC, 16)) return 0;
    for (int i = 0; i < A_N - A_OPEN; i++) if (!same(rt_api[A_OPEN + i], FP_STUB[i], 12)) return 0;
    return same(rt_fs_api[0], FP_DIRECT, 24);
}

static void unmap_all(void)
{
    volatile struct rt_state *s = S;
    for (int i = 0; i < P_N; i++) { uint32_t a = s->page[i]; s->page[i] = 0u; if (a) cs_sc3(CS_NR_MUNMAP, (long)a, 0x1000, 0); }
}

static void refuse(uint32_t rec, const char *tag, uint32_t v)
{
    volatile struct rt_state *s = S;
    s->on = 0u;
    s->magic = 0u;
    if (s->gfxeng) lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_RAW);
    s->gfxeng = 0u;
    unmap_all();
    cs_log(RT_LOG, tag, v);
    mod_show_err(rec, "RAW Test", (uint32_t)(uintptr_t)&refuse & ~1u);
}

__attribute__((used)) void rt_on(int on, uint32_t rec)
{
    volatile struct rt_state *s = S;
    uint32_t tid = 0u;
    (void)on;
    if (s->magic == RT_MAGIC && s->worker) {                          /* the old thread is still in a call: say ERR */
        cs_log(RT_LOG, "rt_on_busy", s->takes);
        mod_show_err(rec, "RAW Test", (uint32_t)(uintptr_t)&refuse & ~1u);
        return;
    }
    s->magic = 0u;
    if (s->stuck) { refuse(rec, "rt_battery_first", s->mem_pa); return; }
    if (!known()) { refuse(rec, "rt_refused", rt_api[A_POSTRENDER]); return; }
    for (int i = 0; i < P_N; i++) {
        s->page[i] = map_page(PAGE[i], i <= P_LOCK);
        if (!s->page[i]) { refuse(rec, "rt_nomap", PAGE[i]); return; }
    }
    if (!same(s->page[P_CODE] + 0x380u, FP_READER, 32) || !same(s->page[P_CODE2] + 0xe20u, FP_DONE, 32)) { refuse(rec, "rt_other_core", rd32(s->page[P_CODE] + 0x380u)); return; }
    s->takes = 0u;
    s->measured = 0u;
    s->ui_rec = 0u;
    s->show_until = 0u;
    if (!s->next_no) s->next_no = 1u;
    s->on = 1u;
    s->worker = 1u;
    __sync_synchronize();
    s->magic = RT_MAGIC;
    __sync_synchronize();
    uint8_t *ge = ((uint8_t *(*)(void))(uintptr_t)rt_api[A_GE_INST])();
    if (!ge || !lab_hub_register(ge, LAB_SLOT_RAW, (uint32_t)(uintptr_t)&rt_draw)) { s->worker = 0u; refuse(rec, "rt_nohub", (uint32_t)(uintptr_t)ge); return; }
    s->gfxeng = (uint32_t)(uintptr_t)ge;
    int rc = ((int (*)(uint32_t *, void *, void *(*)(void *), void *))(uintptr_t)rt_api[A_PTHREAD_CREATE])(&tid, (void *)0, rt_worker, (void *)0);
    if (rc) { s->worker = 0u; refuse(rec, "rt_nothread", (uint32_t)rc); return; }
    ((int (*)(uint32_t))(uintptr_t)rt_api[A_PTHREAD_DETACH])(tid);
    cs_log(RT_LOG, "rt_on", s->cfg[CFG_KINDS]);
}

__attribute__((used)) void rt_off(int on)
{
    volatile struct rt_state *s = S;
    (void)on;
    if (s->magic != RT_MAGIC) return;
    s->on = 0u;
    __sync_synchronize();
    if (s->gfxeng) lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_RAW);
    s->gfxeng = 0u;
    /* The thread must be gone before the code may go. Sony's memory manager can hold it for 10 s, a slow card for some seconds. */
    for (int i = 0; i < 2500 && s->worker; i++) cs_sleep_ms(10);
    if (s->worker) { cs_log(RT_LOG, "rt_off_busy", s->takes); return; }
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)rt_api[A_PAINT_N];
    if (*n < 2u) *n = 2u;                                             /* wipe the box off the screen */
    s->magic = 0u;
    unmap_all();
    cs_log(RT_LOG, "rt_off", s->takes);
    cs_sleep_ms(20);
}
