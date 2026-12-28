/* hd_probe.c - "HD OpenGate Probe" for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only.
 * SPDX-License-Identifier: GPL-3.0-only (uses cinema_sys.h and cinema_settings.h of abetllacer/a7iii-mods-private)
 *
 * NEVER RUN ON A CAMERA. It changes nothing: every page of /dev/mem is mapped with PROT_READ, it reads only normal memory (no
 * hardware register), has no hook, draws nothing and touches no file but its own log in /tmp_bt.
 *
 * Why: Open Gate (full 3:2 sensor) in XAVC S HD can be worked out on paper (README.md, hd24_plan.tsv), but some of it can only be
 * settled by a real camera. Whenever the live picture has stood for 3 s, the probe logs one block:
 *   head   path (2 photo, 8 movie, 9 recording), drive mode, pictures the front end made in so many ms, Open Gate on or off
 *   req    Sony's request for the drive mode (0x64356224 the copy in use, 0x64356498 the last one asked for)
 *   cap    the capture parameters 0x64326dc4 (+0x30 mode, +0x38 / +0x3c line length and lines)
 *   store  memory of the front end for one picture: address, size
 *   rows   the timing rows in use, built at power-on: 16 full height 60 Hz, 18 HD 30/60p (25/50p), 19 HD 24p, 20 HD 120p (100p),
 *          27 4K 25p, 28 4K 24p. H x V, second H x V, derived byte
 *   tables Sony's tables that an HD Open Gate depends on: ok = as in firmware 4.04
 *   plan   all 80 places an HD 24p Open Gate would change: how many hold the stock value, and the first ones that do not
 * A block that says the same as an earlier one is one line. Log: /tmp_bt/mods/hd_probe.log, then hd_probe1.log, hd_probe2.log.
 */
#include <stdint.h>
#include "../../src/cinema_common/cinema_sys.h"
#include "../../src/cinema_common/cinema_settings.h"
#include "../../src/mod_common/mod_shown.h"
#include "hd_sites.h"

#define HP_NAME     "HD OpenGate Probe"
#define HP_MAGIC    0x31504448u      /* "HDP1" */
#define STILL_MS    3000u
#define COUNT_MS    2000u
#define MAX_BLOCKS  16u
#define FILE_SPLIT  11000u           /* the log tools read a file in one go: keep each one below 16 KB */
#define TEXT_MAX    2300u

extern const uint32_t hp_api[] __attribute__((visibility("hidden")));   /* pthread_create, pthread_detach */
enum { P_PATH, P_MODE, P_FRAME, P_N };                                  /* pages that stay mapped while the mod is ON */
static const uint32_t PAGE[P_N] = { 0x04339000u, 0x040e1000u, 0x0468e000u };

struct hp_state {
    uint8_t  cfg[8];
    uint32_t magic, on, worker;
    uint32_t page[P_N];
    uint32_t cur_pa, cur_va;         /* the one page the reader below has mapped */
    uint32_t fail;                   /* pages that could not be mapped */
    uint32_t blocks, file_no, file_bytes, n;
    uint32_t key[MAX_BLOCKS], hash[MAX_BLOCKS];
    char     text[TEXT_MAX];
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((struct hp_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct hp_state) <= 2560, "hp_state must fit --bss 2560 (build_hd_probe.py)");

/* ---------------- reading ---------------- */

static uint32_t map_ro(uint32_t page)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, 0x1000, 1 /* PROT_READ */, 1 /* MAP_SHARED */, fd, (long)(page >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) || !m ? 0u : (uint32_t)m;
}

static void drop(void)
{
    struct hp_state *s = S;
    if (s->cur_va) cs_sc3(CS_NR_MUNMAP, (long)s->cur_va, 0x1000, 0);
    s->cur_va = s->cur_pa = 0u;
}

/* One value of 1, 2 or 4 bytes (aligned) from a physical address of av-cam's memory. One page is mapped at a time. */
static uint32_t rd(uint32_t pa, uint32_t w)
{
    struct hp_state *s = S;
    if (!s->cur_va || s->cur_pa != (pa & ~0xfffu)) {
        drop();
        s->cur_va = map_ro(pa & ~0xfffu);
        s->cur_pa = pa & ~0xfffu;
        if (!s->cur_va) { s->fail++; return 0u; }
    }
    uint32_t a = s->cur_va + (pa & 0xfffu);
    return w == 1u ? *(const volatile uint8_t *)(uintptr_t)a : w == 2u ? *(const volatile uint16_t *)(uintptr_t)a : *(const volatile uint32_t *)(uintptr_t)a;
}

/* ---------------- text ---------------- */

static void ch(char c) { struct hp_state *s = S; if (s->n < TEXT_MAX) s->text[s->n++] = c; }
static void str(const char *t) { while (*t) ch(*t++); }
static void hex(uint32_t v, int digits) { for (int i = digits - 1; i >= 0; i--) { uint32_t d = v >> (4 * i) & 15u; ch((char)(d < 10u ? '0' + d : 'a' + d - 10u)); } }
static void dec(uint32_t v)
{
    char d[10];
    int k = 0;
    do { d[k++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (k) ch(d[--k]);
}
static void words(const char *name, uint32_t pa, uint32_t n)
{
    str(name);
    for (uint32_t i = 0u; i < n; i++) { ch(' '); hex(rd(pa + 4u * i, 4u), 8); }
    ch('\n');
}

static void flush(void)
{
    struct hp_state *s = S;
    char path[] = "/tmp_bt/mods/hd_probe.log\0";
    if (s->file_bytes > FILE_SPLIT) { s->file_no++; s->file_bytes = 0u; }
    if (s->file_no) { const char *e = "0.log"; for (int i = 0; i < 6; i++) path[21 + i] = e[i]; path[21] = (char)('0' + s->file_no % 10u); }
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)path, CS_O_LOGAPPEND, 0644);
    if (fd >= 0) {
        cs_sc3(CS_NR_WRITE, fd, (long)s->text, (long)s->n);
        cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    }
    s->file_bytes += s->n;
    s->n = 0u;
}

/* ---------------- one block ---------------- */

static void row(uint32_t n)
{
    uint32_t a = 0x04200000u + n * 0x78u;
    ch(' '); dec(n); ch(':');
    dec(rd(a + 0x08u, 4u)); ch('x'); dec(rd(a + 0x0cu, 4u)); ch('/');
    dec(rd(a + 0x68u, 4u)); ch('x'); dec(rd(a + 0x6cu, 4u)); ch('/');
    dec(rd(0x0420162cu + n * 0x30u, 1u));
}

/* Everything below the head line. */
__attribute__((used, noinline)) void hp_tables(void)
{
    static const uint8_t ROWS[6] = { 16, 18, 19, 20, 27, 28 };
    words("req", 0x04356224u, 23u);
    words("asked", 0x04356498u, 23u);
    words("cap", 0x04326dc4u, 24u);
    str("store "); hex(rd(0x047032b8u, 4u), 8); ch(' '); hex(rd(0x04326d1cu, 4u), 8);
    str("\nrows");
    for (int i = 0; i < 6; i++) row(ROWS[i]);
    str("\ntables");
    for (int r = 0; r < HP_NRANGE; r++) {
        uint32_t h = 0x811c9dc5u;
        for (uint32_t i = 0u; i < HP_RANGE[r].words; i++) h = (h ^ rd(HP_RANGE[r].pa + 4u * i, 4u)) * 0x01000193u;
        ch(' '); str(HP_RANGE[r].name);
        if (h == HP_RANGE[r].hash) str("=ok"); else { ch('='); hex(h, 8); }
    }
    uint32_t good = 0u, shown = 0u;
    uint32_t bad[4], have[4];
    for (uint32_t i = 0u; i < HP_NSITE; i++) {
        uint32_t w = HP_SITE[i].pa >> 28, v = rd(HP_SITE[i].pa & 0x0fffffffu, w);
        if (v == HP_SITE[i].stock) good++;
        else if (shown < 4u) { bad[shown] = i; have[shown++] = v; }
    }
    str("\nplan "); dec(good); ch('/'); dec(HP_NSITE); str(" stock");
    for (uint32_t i = 0u; i < shown; i++) {
        ch(' '); hex(HP_SITE[bad[i]].pa & 0x0fffffffu, 8); ch('='); hex(have[i], (int)(HP_SITE[bad[i]].pa >> 28) * 2);
    }
    if (S->fail) { str(" unreadable pages "); dec(S->fail); }
    ch('\n');
    drop();
}

/* Pictures of the front end in *ms: Sony flips a byte once per picture. polls says how often we looked (3 per picture or more = good). */
static uint32_t count(uint32_t *polls, uint32_t *ms)
{
    struct hp_state *s = S;
    const volatile uint8_t *f = (const volatile uint8_t *)(uintptr_t)(s->page[P_FRAME] + 0x3afu);
    uint32_t t0 = cs_now_ms(), t = t0, n = 0u;
    uint8_t last = *f;
    *polls = 0u;
    while (s->on && t - t0 < COUNT_MS) {
        cs_sleep_ms(1);
        uint8_t v = *f;
        n += v != last;
        last = v;
        (*polls)++;
        t = cs_now_ms();
    }
    *ms = t - t0;
    return n;
}

static void block(uint32_t path, uint32_t mode)
{
    struct hp_state *s = S;
    uint32_t polls, ms, pics = count(&polls, &ms), b = s->blocks, same = 0u, h = 0x811c9dc5u, k = mode << 8 | path;
    if (!s->on || b >= MAX_BLOCKS) return;
    str("block "); dec(b + 1u); str(" path "); dec(path); str(" mode 0x"); hex(mode, 2);
    str(" pictures "); dec(pics); str(" in ms "); dec(ms); str(" polls "); dec(polls);
    uint32_t og = rd(0x03e0d9a6u, 2u);
    str(og == 5818u ? " og off" : og == 6888u ? " og 4K24" : " og other");
    str(rd(0x03937d84u, 2u) == 0x2007u && rd(0x03937e9au, 2u) == 0x2005u ? " 6k off" : " 6k on");
    ch('\n');
    uint32_t head = s->n;
    hp_tables();
    for (uint32_t i = head; i < s->n; i++) h = (h ^ (uint8_t)s->text[i]) * 0x01000193u;
    for (uint32_t i = 0u; i < b && !same; i++) if (s->key[i] == k && s->hash[i] == h) same = i + 1u;
    s->key[b] = k;
    s->hash[b] = h;
    if (same) { s->n = head - 1u; str(" same as block "); dec(same); ch('\n'); }
    s->blocks = b + 1u;
    if (s->blocks == MAX_BLOCKS) str("full: switch the probe OFF and ON for more\n");
    flush();
}

static void *hp_worker(void *arg)
{
    struct hp_state *s = S;
    uint32_t key = 0u, since = cs_now_ms(), done = 0u;
    (void)arg;
    while (*(volatile uint32_t *)&s->on) {
        uint32_t path = *(const volatile uint32_t *)(uintptr_t)(s->page[P_PATH] + 0xe28u);
        uint32_t mode = *(const volatile uint32_t *)(uintptr_t)(s->page[P_MODE] + 0x498u);
        uint32_t live = path == 2u || path == 8u || path == 9u, k = live ? (mode << 8 | path) : 0u, now = cs_now_ms();
        if (k != key) { key = k; since = now; done = 0u; }
        if (k && !done && now - since >= STILL_MS && s->blocks < MAX_BLOCKS) { block(path, mode & 0xffu); done = 1u; }
        cs_sleep_ms(100);
    }
    __sync_synchronize();
    s->worker = 0u;
    return (void *)0;
}

/* ---------------- ON / OFF (Sony's UI thread) ---------------- */

static const uint8_t FP_CREATE[12] = { 0x11, 0xc6, 0x8f, 0xe2, 0x68, 0xca, 0x8c, 0xe2, 0xb8, 0xf1, 0xbc, 0xe5 };
static const uint8_t FP_DETACH[12] = { 0x11, 0xc6, 0x8f, 0xe2, 0x69, 0xca, 0x8c, 0xe2, 0x70, 0xfb, 0xbc, 0xe5 };

static int same_bytes(uint32_t at, const uint8_t *want, int n)
{
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)at;
    for (int i = 0; i < n; i++) if (p[i] != want[i]) return 0;
    return 1;
}

static void unmap_all(void)
{
    struct hp_state *s = S;
    drop();
    for (int i = 0; i < P_N; i++) { if (s->page[i]) cs_sc3(CS_NR_MUNMAP, (long)s->page[i], 0x1000, 0); s->page[i] = 0u; }
}

static void refuse(uint32_t rec, const char *why)
{
    struct hp_state *s = S;
    s->on = s->magic = s->worker = 0u;
    unmap_all();
    str("refused: "); str(why); ch('\n');
    flush();
    mod_show_err(rec, HP_NAME, (uint32_t)(uintptr_t)&refuse & ~1u);
}

/* Record Setting as Sony stores it (format 1 HD, 6 4K; rate 0 60p, 2 30p, 3 24p, 4 120p; 25/50/100p unknown). Read on Sony's own
 * thread only, with the function and the two numbers Open Gate a10 uses there. */
static void setting(const char *when)
{
    uint32_t b = cset_libbackup();
    str(when); str(" format "); hex(b ? cset_read_u8(b, CSET_ID_FORMAT) : CSET_UNKNOWN, 2);
    str(" rate "); hex(b ? cset_read_u8(b, CSET_ID_FPS) : CSET_UNKNOWN, 2);
}

__attribute__((used)) void hp_on(int on, uint32_t rec)
{
    struct hp_state *s = S;
    uint32_t tid = 0u;
    (void)on;
    if (s->magic == HP_MAGIC && s->worker) { mod_show_err(rec, HP_NAME, (uint32_t)(uintptr_t)&refuse & ~1u); return; }
    s->magic = s->blocks = s->n = s->fail = s->cur_va = s->cur_pa = 0u;
    if (!same_bytes(hp_api[0], FP_CREATE, 12) || !same_bytes(hp_api[1], FP_DETACH, 12)) { refuse(rec, "not firmware 4.04 (libObj)"); return; }
    /* av-cam 4.04: the first words of the function that asks for a drive mode, and of the one that picks the front-end record */
    if (rd(0x03933290u, 4u) != 0x47f0e92du || rd(0x03933294u, 4u) != 0x4d8b461eu || rd(0x037872c4u, 4u) != 0x2b456803u) { refuse(rec, "not firmware 4.04 (av-cam)"); return; }
    drop();
    for (int i = 0; i < P_N; i++) if (!(s->page[i] = map_ro(PAGE[i]))) { refuse(rec, "no memory map"); return; }
    setting("on 1");
    str(" tv "); str(rd(0x04200d28u, 4u) == 525u ? "59.94" : rd(0x04200cb0u, 4u) == 525u ? "50" : "?"); ch('\n');
    drop();
    flush();
    s->on = 1u;
    s->worker = 1u;
    __sync_synchronize();
    s->magic = HP_MAGIC;
    __sync_synchronize();
    if (((int (*)(uint32_t *, void *, void *(*)(void *), void *))(uintptr_t)hp_api[0])(&tid, (void *)0, hp_worker, (void *)0)) { refuse(rec, "no thread"); return; }
    ((int (*)(uint32_t))(uintptr_t)hp_api[1])(tid);
}

__attribute__((used)) void hp_off(int on)
{
    struct hp_state *s = S;
    (void)on;
    if (s->magic != HP_MAGIC) return;
    s->on = 0u;
    __sync_synchronize();
    for (int i = 0; i < 300 && *(volatile uint32_t *)&s->worker; i++) cs_sleep_ms(10);   /* the thread must be gone before the code may go */
    if (s->worker) return;                                                          /* keep everything: the next ON says ERR */
    unmap_all();
    s->magic = 0u;
    setting("off"); str(" blocks "); dec(s->blocks); ch('\n');
    flush();
    cs_sleep_ms(20);
}
