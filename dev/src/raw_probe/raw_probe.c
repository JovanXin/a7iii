/* raw_probe.c - RAW Probe for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only, no hooks.
 *
 * The first test on the way to RAW video. In live view and in movie mode the full RAW picture never reaches the main memory of
 * this camera (notes/research_rawvideo.md). One small RAW picture does: the front end writes a reduced 16-bit RAW of every frame
 * ("miniRAW" in Sony's own debug texts) into a ring of two pictures in the on-chip memory. This mod copies a run of these
 * pictures, frame by frame, and saves them as one new file on the memory card. tools/rawvideo/rawvideo.py turns it into DNGs.
 *
 * It only READS the camera's memory: every map of /dev/mem is PROT_READ, no register is read or written, no code of Sony is
 * changed. What it writes: its own log, a one-line box on the screen, and the new file, with the file functions Sony itself uses
 * for whole files (libObj +0xc95848: open mode 7, write, close). It never opens an existing file for writing.
 *
 * Where the numbers come from (av-cam 4.04, physical address = address in the program - 0x60000000)
 *   0x63b52e18  gets the memory of the ring (unit 0x80020500), halves it, stores: half size 0x645cac00, first half 0x645cb0d8,
 *               second half 0x645cb318
 *   0x645ca960 and 0x645caf14  height << 16 | width of the small picture (384 x 208 in HD, 352 x 240 in photo live view)
 *   0x63b51b06  once per frame: 0x6468e3b0 = half that the hardware gets for the next frame, 0x6468e3af = the other one,
 *               0x645cae4c = the address it gets (channel 0xf3020280, a WRITE channel in Sony's table at 0x63e33224)
 * These counters change somewhere inside a frame, so they do not say when a picture is finished. The picture itself does: the
 * hardware writes it from the first to the last line. When the last line of a half has changed, that half is finished and stays
 * as it is until the other one is finished too. So after the copy the last lines of BOTH halves are read again: if neither has
 * changed, the hardware can't have started on our half again, and all of the copy is one picture. If both have changed since the
 * last look, Linux held us up for longer than a frame and nobody can tell which half is being written: that look is skipped.
 * The counters are only noted next to every frame.
 *   0x647032b8 / 0x64326d1c / 0x64751c4a  address, size and handle of the full RAW in the front end's own memory (log only)
 *
 * When: 3 s after the live picture stands (no menu), once for each movie mode and, if wanted, once while recording. The frames
 * of a recording are kept in memory and saved when it is over: nothing goes to the card while Sony writes a movie.
 * One thread while the mod is ON. Log: /tmp_bt/mods/raw_probe.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/lab_hub.h"
#include "../cinema_common/cinema_draw.h"
#include "../mod_common/mod_shown.h"

#define RP_LOG      "/tmp_bt/mods/raw_probe.log"
#define RP_MAGIC    0x31505752u      /* "RWP1" */
#define LAB_SLOT_RAW 3u              /* our place on the lab hub page (lab_hub.h) */

enum { CFG_FRAMES, CFG_REC };
static const uint8_t T_FRAMES[3] = { 12, 24, 48 };

#define MAX_W       1024u            /* widest picture we take; a line of it must fit into the buffers of grab() */
#define HEAD_BYTES  1024u
#define FRM_BYTES   32u
#define CHECK_BYTES 0x8000u
#define KEEP_FREE_KB 8192u           /* Linux keeps at least this much free memory */
#define CHIP_LO     0xfe000000u      /* the on-chip memory: 6 MB */
#define CHIP_HI     0xfe600000u
#define STILL_MS    3000u            /* the live picture must stand this long */
#define DEAD_MS     500u             /* no new picture for so long = there is none in this mode */
#define MAX_TAKES   8u

enum { A_NEW, A_EV_CTOR, A_EV_PUSH, A_EV_MGR, A_PTHREAD_CREATE, A_PTHREAD_DETACH, A_GE_INST, A_POSTRENDER, A_CANVAS, A_SCISSOR,
       A_BEGIN, A_END, A_FILLRECT, A_PAINT_ASK, A_PAINT_DONE, A_PAINT_N, A_OPEN, A_READ, A_WRITE, A_CLOSE, A_LETTER, A_N };
extern const uint32_t rp_api[] __attribute__((visibility("hidden")));
extern const uint32_t rp_vu_api[] __attribute__((visibility("hidden")));

/* av-cam variables: page (physical) and offset */
enum { P_PATH, P_MODE, P_CAP, P_SIZE, P_ADDR, P_SWAP, P_STORE, P_HAND, P_N };
static const uint32_t PAGE[P_N] = { 0x04339000u, 0x040e1000u, 0x04326000u, 0x045ca000u, 0x045cb000u, 0x0468e000u, 0x04703000u, 0x04751000u };

struct rp_state {
    uint8_t  cfg[8];                 /* the loader writes the chosen option indices here */
    uint32_t magic, on, worker;
    uint32_t gfxeng;
    uint32_t page[P_N];              /* where the pages above are mapped, read-only */
    uint32_t ring, ring_len, ring_pa; /* the on-chip ring, read-only */
    uint32_t ui_rec, draws;          /* isMovieRecording(), asked on the UI thread / how often it was asked */
    uint32_t takes, done[MAX_TAKES]; /* mode and path that have been taken */
    uint32_t next_no, last_err;
    uint32_t show_until;             /* the box goes away then (ms), 0 = no box */
    uint32_t painted, paint_left, paint_ms, text_ver;
    char     text[44];
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct rp_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct rp_state) <= 512, "rp_state must fit --bss 512 (build_raw_probe.py)");

#define NONE (~0u)
static inline uint32_t rd32(uint32_t a) { return *(const volatile uint32_t *)(uintptr_t)a; }
static inline uint32_t rd8(uint32_t a)  { return *(const volatile uint8_t *)(uintptr_t)a; }
static inline uint32_t var(int page, uint32_t off) { return rd32(S->page[page] + off); }

static uint32_t path_now(void) { return var(P_PATH, 0xe28u); }        /* 2 = photo live view, 8 = movie, 9 = movie while recording */
static int recording(void)     { return path_now() == 9u || S->ui_rec == 1u; }

/* ---------------- box and log ---------------- */

/* text, number, text; at most 43 characters. ms = how long it stays. */
static void say(const char *a, uint32_t n, const char *b, uint32_t ms)
{
    volatile struct rp_state *s = S;
    char t[44];
    int k = 0;
    for (; *a && k < 43; a++) t[k++] = *a;
    if (n != NONE) {
        char d[10];
        int dn = 0;
        do { d[dn++] = (char)('0' + n % 10u); n /= 10u; } while (n && dn < 10);
        while (dn && k < 43) t[k++] = d[--dn];
    }
    for (; b && *b && k < 43; b++) t[k++] = *b;
    s->text_ver++;                                                    /* odd while the text changes */
    __sync_synchronize();
    for (int i = 0; i < 44; i++) s->text[i] = i < k ? t[i] : 0;
    __sync_synchronize();
    s->text_ver++;
    s->show_until = (cs_now_ms() + ms) | 1u;
}

/* The box changed or went away: Sony repaints the whole screen, both buffers (its own counter, and a notice that wakes the UI). */
static void repaint(void)
{
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)rp_api[A_PAINT_N];
    uint32_t mgr = rd32(rp_api[A_EV_MGR]);
    if (!mgr) return;
    if (*n < 2u) *n = 2u;
    void *ev = ((void *(*)(uint32_t))(uintptr_t)rp_api[A_NEW])(0x10u);
    if (!ev) return;
    ((void (*)(void *, uint32_t, uint32_t, uint32_t))(uintptr_t)rp_api[A_EV_CTOR])(ev, 0x150701a0u /* key notice */, 4u, 1u);
    ((void (*)(uint32_t, void *, uint32_t))(uintptr_t)rp_api[A_EV_PUSH])(mgr, ev, 1u);
}

static void nap(uint32_t ms)
{
    volatile struct rp_state *s = S;
    uint32_t now = cs_now_ms();
    if (s->show_until && (int32_t)(now - s->show_until) >= 0) s->show_until = 0u;
    uint32_t want = s->show_until ? s->text_ver + 1u : 0u;
    if (want != s->painted) { s->painted = want; s->paint_left = 2u; s->paint_ms = now - 200u; }
    if (s->paint_left && now - s->paint_ms >= 200u) { s->paint_left--; s->paint_ms = now; repaint(); }
    cs_sleep_ms((long)ms);
}

/* ---------------- memory ---------------- */

/* Own read-only map of physical memory. sync = 0: av-cam's variables (normal cached memory); 1: the on-chip memory. */
static uint32_t map_ro(uint32_t pa, uint32_t bytes, int sync)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", sync ? CS_O_RDONLY_SYNC : CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, (long)bytes, 1 /* PROT_READ */, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) || !m ? 0u : (uint32_t)m;
}

static void unmap(uint32_t va, uint32_t bytes) { if (va) cs_sc3(CS_NR_MUNMAP, (long)va, (long)bytes, 0); }

/* 32 bytes per step, whole words only: the on-chip memory is mapped without a cache. */
static void copy32(uint8_t *to, uint32_t from, uint32_t bytes)
{
    register uint32_t d __asm__("r0") = (uint32_t)(uintptr_t)to, f __asm__("r1") = from, n __asm__("r2") = bytes;
    __asm__ volatile("1: ldmia r1!, {r3, r4, r5, r6, r8, r9, r10, r12}\n"
                     "   stmia r0!, {r3, r4, r5, r6, r8, r9, r10, r12}\n"
                     "   subs r2, r2, #32\n"
                     "   bne 1b\n"
                     : "+r"(d), "+r"(f), "+r"(n) : : "r3", "r4", "r5", "r6", "r8", "r9", "r10", "r12", "cc", "memory");
}

/* The number behind one name in /proc/meminfo, 0 if it is not there. */
static uint32_t mem_line(const char *b, int n, const char *key)
{
    for (int i = 0; i < n; i++) {
        int k = 0;
        uint32_t v = 0u;
        if (i && b[i - 1] != '\n') continue;
        while (key[k] && i + k < n && b[i + k] == key[k]) k++;
        if (key[k]) continue;
        for (i += k; i < n && b[i] == ' '; i++) { }
        for (; i < n && b[i] >= '0' && b[i] <= '9'; i++) v = v * 10u + (uint32_t)(b[i] - '0');
        return v;
    }
    return 0u;
}

/* What Linux can give at once: free pages, and file pages that nobody uses (this Linux keeps almost everything in its cache). */
static uint32_t free_kb(void)
{
    char b[1024];
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/proc/meminfo", CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0u;
    int n = (int)cs_sc3(CS_NR_READ, fd, (long)b, 1024);
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return mem_line(b, n, "MemFree:") + mem_line(b, n, "Inactive(file):");
}

/* The ring as av-cam describes it now: 1 = as expected and mapped. Everything that does not fit is refused. */
static int ring_ok(uint32_t half[2], uint32_t *w, uint32_t *h)
{
    volatile struct rp_state *s = S;
    uint32_t size = var(P_SIZE, 0xc00u), wh = var(P_SIZE, 0x960u), bytes;
    half[0] = var(P_ADDR, 0x0d8u);
    half[1] = var(P_ADDR, 0x318u);
    *w = wh & 0xffffu;
    *h = wh >> 16;
    if (wh != var(P_SIZE, 0xf14u) || *w < 64u || *w > MAX_W || (*w & 15u) || *h < 32u || *h > 1024u) return 0;
    bytes = *w * *h * 2u;
    if (size < bytes || size > 0x100000u || (half[0] & 15u) || half[1] != half[0] + size) return 0;
    if (half[0] < CHIP_LO || half[1] > CHIP_HI - size) return 0;
    if (!s->ring) {
        uint32_t base = half[0] & ~0xfffu, len = ((half[1] + size + 0xfffu) & ~0xfffu) - base;
        s->ring_len = len;
        s->ring_pa = half[0];
        s->ring = map_ro(base, len, 1);
        cs_log(RP_LOG, "rp_ring", half[0]);
        cs_log(RP_LOG, "rp_ring_map", s->ring);
    }
    return s->ring && s->ring_pa == half[0] && half[1] + bytes - (half[0] & ~0xfffu) <= s->ring_len;
}

static void put(uint8_t *at, int word, uint32_t v) { ((uint32_t *)(uintptr_t)at)[word] = v; }

/* ---------------- the file ---------------- */

enum { SAVED, E_CARD, E_NAME, E_OPEN, E_WRITE, E_CLOSE, E_CHECK };
typedef int (*open_t)(const char *, uint32_t *, int);
typedef int (*io_t)(uint32_t, void *, int);
typedef int (*close_t)(uint32_t);

static uint32_t card_letter(void)                                     /* slot 1, else slot 2; 0 = no card */
{
    uint32_t (*letter)(const char *) = (uint32_t (*)(const char *))(uintptr_t)rp_api[A_LETTER];
    for (int k = 0; k < 2; k++) {
        char dev[10] = { '/', 'd', 'e', 'v', '/', 'm', 'm', 'c', (char)(k ? 'a' : 'b'), 0 };
        uint32_t c = letter(dev) & 0xffu;
        if (c >= 'A' && c <= 'Z') return c;
    }
    return 0u;
}

static void name_no(char *name, uint32_t no) { for (int i = 10; i >= 7; i--) { name[i] = (char)('0' + no % 10u); no /= 10u; } }

/* A new file, one frame at a time, then read back and compared. A recording that starts meanwhile ends the file early (it stays
 * valid: the frames are counted by its length). */
static int save(uint8_t *file, uint32_t frames, uint32_t bytes, uint8_t *check, uint32_t *no, uint32_t *wrote)
{
    volatile struct rp_state *s = S;
    char name[16] = { 'A', ':', '/', 'R', 'A', 'W', 'P', '0', '0', '0', '0', '.', 'R', 'P', 'B', 0 };
    uint32_t h = 0u, c = card_letter(), n;
    int rc;
    *wrote = 0u;
    if (!c) return E_CARD;
    name[0] = (char)c;
    cs_log(RP_LOG, "rp_drive", c);
    for (n = s->next_no; n < s->next_no + 200u; n++) {                /* the first number that is not on the card yet */
        name_no(name, n);
        rc = ((open_t)(uintptr_t)rp_api[A_OPEN])(name, &h, 1);
        if (rc) break;
        ((close_t)(uintptr_t)rp_api[A_CLOSE])(h);
    }
    if (n == s->next_no + 200u) return E_NAME;
    s->last_err = (uint32_t)rc;
    cs_log(RP_LOG, "rp_new_name", (uint32_t)rc);                       /* what Sony says for "there is no such file" */
    rc = ((open_t)(uintptr_t)rp_api[A_OPEN])(name, &h, 7);
    if (rc) { s->last_err = (uint32_t)rc; return E_OPEN; }
    s->next_no = n + 1u;
    *no = n;
    uint32_t at = 0u, want = HEAD_BYTES, bad = 0u;
    for (uint32_t i = 0u; i <= frames; i++) {
        if (i && recording()) break;
        rc = ((io_t)(uintptr_t)rp_api[A_WRITE])(h, file + at, (int)want);
        if (rc != (int)want) { s->last_err = (uint32_t)rc; bad = E_WRITE; break; }
        at += want;
        want = FRM_BYTES + bytes;
        *wrote = i;
        nap(1u);
    }
    rc = ((close_t)(uintptr_t)rp_api[A_CLOSE])(h);
    if (bad) return (int)bad;
    if (rc) { s->last_err = (uint32_t)rc; return E_CLOSE; }
    if (((open_t)(uintptr_t)rp_api[A_OPEN])(name, &h, 1)) return E_CHECK;
    for (uint32_t p = 0u; p < at && !bad; p += CHECK_BYTES) {
        uint32_t len = at - p < CHECK_BYTES ? at - p : CHECK_BYTES;
        if (((io_t)(uintptr_t)rp_api[A_READ])(h, check, (int)len) != (int)len) bad = E_CHECK;
        for (uint32_t i = 0u; i < len && !bad; i += 4u)
            if (*(uint32_t *)(uintptr_t)(check + i) != *(uint32_t *)(uintptr_t)(file + p + i)) bad = E_CHECK;
        if (recording()) break;                                       /* a movie has the card now: the rest stays unchecked */
    }
    ((close_t)(uintptr_t)rp_api[A_CLOSE])(h);
    return (int)bad;
}

/* ---------------- one clip ---------------- */

static int differ(const uint32_t *a, const uint32_t *b, uint32_t bytes)
{
    for (uint32_t i = 0u; i < bytes / 4u; i++) if (a[i] != b[i]) return 1;
    return 0;
}

static uint32_t grab(uint8_t *file, uint32_t want, const uint32_t half[2], uint32_t line, uint32_t bytes)
{
    volatile struct rp_state *s = S;
    uint32_t end[2][MAX_W / 2u], cur[2][MAX_W / 2u], src[2], got = 0u, missed = 0u, t = cs_now_ms(), k;
    for (k = 0u; k < 2u; k++) {
        src[k] = s->ring + (half[k] - (half[0] & ~0xfffu));
        copy32((uint8_t *)end[k], src[k] + bytes - line, line);
    }
    while (got < want && s->on) {
        uint32_t now = cs_now_ms(), fresh = 0u;
        for (k = 0u; k < 2u; k++) {
            copy32((uint8_t *)cur[k], src[k] + bytes - line, line);
            if (differ(cur[k], end[k], line)) fresh |= 1u << k;
        }
        if (fresh == 3u) {                                            /* held up for longer than a frame: which half is being written now? */
            copy32((uint8_t *)end, (uint32_t)(uintptr_t)cur, sizeof(end));
            missed++;
            t = now;
            continue;
        }
        if (!fresh) {
            if (now - t > DEAD_MS) break;
            cs_sleep_ms(1);
            continue;
        }
        k = fresh >> 1;
        t = now;
        for (int i = 0; i < 16; i++) {                                /* the last line may be half written: read it until it stands still */
            copy32((uint8_t *)end[k], src[k] + bytes - line, line);
            if (!differ(cur[k], end[k], line)) break;
            copy32((uint8_t *)cur[k], (uint32_t)(uintptr_t)end[k], line);
        }
        uint8_t *f = file + HEAD_BYTES + got * (FRM_BYTES + bytes), *px = f + FRM_BYTES;
        copy32(px, src[k], bytes);
        for (uint32_t j = 0u; j < 2u; j++) copy32((uint8_t *)cur[j], src[j] + bytes - line, line);
        int spoiled = differ(cur[0], end[0], line) || differ(cur[1], end[1], line) || differ((const uint32_t *)(uintptr_t)(px + bytes - line), end[k], line);
        copy32((uint8_t *)cur[0], src[k], line);
        spoiled |= differ((const uint32_t *)(uintptr_t)px, cur[0], line);
        put(f, 0, 0x314d5246u);                                       /* "FRM1" */
        put(f, 1, got);
        put(f, 2, now);
        put(f, 3, k);
        put(f, 4, half[k]);
        put(f, 5, (uint32_t)recording() | rd8(s->page[P_SWAP] + 0x3b0u) << 8 | rd8(s->page[P_SWAP] + 0x3afu) << 16 | (var(P_SIZE, 0xe4cu) == half[1] ? 1u << 24 : 0u));
        put(f, 6, k);
        put(f, 7, spoiled ? k ^ 1u : k);                              /* another number = the hardware was already writing over it */
        got++;
    }
    if (missed) cs_log(RP_LOG, "rp_held_up", missed);
    return got;
}

static void take(uint32_t mode, uint32_t path)
{
    volatile struct rp_state *s = S;
    uint32_t want = T_FRAMES[s->cfg[CFG_FRAMES] < 3u ? s->cfg[CFG_FRAMES] : 1u], half[2], room = free_kb(), len = 0u, no = 0u, wrote = 0u, w = 0u, h = 0u;
    int rec = recording();
    cs_log(RP_LOG, "rp_take", mode << 16 | path << 8 | (uint32_t)rec);
    if (!ring_ok(half, &w, &h)) {
        cs_log(RP_LOG, "rp_no_ring", half[0]);
        cs_log(RP_LOG, "rp_no_ring_size", h << 16 | w);
        say("RAW PROBE: NO RAW PICTURE IN THIS MODE", NONE, 0, 8000u);
        return;
    }
    uint32_t bytes = w * h * 2u;
    while (want >= 6u) {
        len = HEAD_BYTES + want * (FRM_BYTES + bytes) + CHECK_BYTES;
        if (room >= (len >> 10) + KEEP_FREE_KB) break;
        want /= 2u;
    }
    long m = want < 6u ? 0 : cs_sc6(CS_NR_MMAP2, 0, (long)len, 3, 0x22 /* private, anonymous */, -1, 0);
    if (!m || cs_is_err(m)) {
        cs_log(RP_LOG, "rp_no_memory", room);
        say("RAW PROBE: TOO LITTLE MEMORY", NONE, 0, 8000u);
        return;
    }
    uint8_t *file = (uint8_t *)(uintptr_t)m, *check = file + len - CHECK_BYTES;
    for (uint32_t i = 0u; i < len; i += 4096u) *(volatile uint8_t *)(file + i) = 0u;      /* have the memory there before it starts */
    say(rec ? "RAW PROBE: TAKING WHILE RECORDING" : "RAW PROBE: TAKING", NONE, 0, 60000u);
    nap(1u);
    uint32_t t0 = cs_now_ms(), got = grab(file, want, half, w * 2u, bytes), ms = cs_now_ms() - t0;
    put(file, 0, 0x31425052u);                                        /* "RPB1", then what tools/rawvideo/rawvideo.py reads */
    put(file, 1, HEAD_BYTES);
    put(file, 2, w);
    put(file, 3, h);
    put(file, 4, bytes);
    put(file, 5, 0u);
    put(file, 6, 512u);
    put(file, 7, mode);
    uint32_t more[] = { path, (uint32_t)rec, want, var(P_SIZE, 0xc00u), half[0], half[1], var(P_SIZE, 0xe4cu), rd8(s->page[P_SWAP] + 0x3afu),
                        var(P_STORE, 0x2b8u), var(P_CAP, 0xd1cu), var(P_CAP, 0xd24u), var(P_HAND, 0xc48u), t0, ms, room, s->ui_rec };
    for (int i = 0; i < 16; i++) put(file, 8 + i, more[i]);
    for (int i = 0; i < 64; i++) put(file, 24 + i, var(P_CAP, 0xd00u + 4u * (uint32_t)i));   /* driver sizes and frame timing */
    cs_log(RP_LOG, "rp_got", got << 16 | (ms & 0xffffu));
    if (got < 2u) say("RAW PROBE: NO RAW PICTURE IN THIS MODE", NONE, 0, 8000u);
    else {
        while (s->on && recording()) { if (!rec) break; nap(100u); }  /* never write to the card while Sony writes a movie */
        for (int i = 0; rec && s->on && i < 30; i++) nap(100u);
        if (s->on) {
            say("RAW PROBE: SAVING - WAIT", NONE, 0, 60000u);
            nap(1u);
            int e = save(file, got, bytes, check, &no, &wrote);
            cs_log(RP_LOG, "rp_saved", (uint32_t)e << 24 | no << 8 | wrote);
            if (e) cs_log(RP_LOG, "rp_error", s->last_err);
            if (e == E_CARD) say("RAW PROBE: NO MEMORY CARD", NONE, 0, 10000u);
            else if (e) say("RAW PROBE: CARD REFUSED - ERROR ", (uint32_t)e, 0, 15000u);
            else {
                char t[] = "RAW PROBE: SAVED RAWP0000.RPB - ";
                for (int i = 24; i >= 21; i--) { t[i] = (char)('0' + no % 10u); no /= 10u; }
                say(t, wrote, " FRAMES", 10000u);
            }
        }
    }
    unmap((uint32_t)m, len);
}

/* ---------------- the thread ---------------- */

static void *rp_worker(void *arg)
{
    volatile struct rp_state *s = S;
    uint32_t key = 0u, since = cs_now_ms();
    (void)arg;
    cs_log(RP_LOG, "rp_thread", path_now());
    while (s->on) {
        uint32_t path = path_now(), mode = var(P_MODE, 0x498u), now = cs_now_ms(), k = (mode << 8 | path) + 1u, seen = 0u;
        int live = path == 2u || path == 8u || path == 9u;
        if (k != key || !live) { key = k; since = now; }
        for (uint32_t i = 0u; i < s->takes; i++) seen |= s->done[i] == k;
        if (live && !seen && s->takes < MAX_TAKES && now - since >= STILL_MS && (!recording() || s->cfg[CFG_REC])) {
            s->done[s->takes] = k;
            s->takes++;
            take(mode, path);
            since = cs_now_ms();
        }
        nap(50u);
    }
    s->show_until = 0u;
    cs_log(RP_LOG, "rp_thread_end", s->takes);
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
    ((void (*)(void *, const gpu_color_t *, const gpu_rect_t *))(uintptr_t)rp_api[A_FILLRECT])(canvas, c, &r);
}

__attribute__((used, visibility("hidden"))) void rp_draw(void)
{
    volatile struct rp_state *s = S;
    if (s->magic != RP_MAGIC || !s->on) return;
    s->ui_rec = ((uint32_t (*)(uint32_t, uint32_t))(uintptr_t)rp_vu_api[0])(0u, 0u) ? 1u : 0u;
    s->draws++;
    if (!s->show_until || (s->text_ver & 1u) || !s->text[0]) return;
    void *canvas = ((void *(*)(void))(uintptr_t)rp_api[A_CANVAS])();
    if (!canvas) return;
    int in_scene = *((const volatile uint8_t *)canvas + CANVAS_IN_SCENE) & 1;
    ((void (*)(int, int, int, int))(uintptr_t)rp_api[A_SCISSOR])(0, 0, 640, 480);
    if (!in_scene) ((void (*)(const void *))(uintptr_t)rp_api[A_BEGIN])((const void *)0);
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
    if (!in_scene) ((void (*)(void))(uintptr_t)rp_api[A_END])();
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */

static const uint8_t FP_POSTRENDER[16] = { 0x90, 0xf8, 0x31, 0x32, 0xb0, 0xb5, 0x05, 0x46, 0x00, 0xaf, 0x9b, 0xb1, 0xd0, 0xf8, 0x2c, 0x32 };
static const uint8_t FP_PAINT_ASK[18]  = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x18, 0x78, 0x00, 0x38, 0x18, 0xbf, 0x01, 0x20, 0x80, 0xbd };
static const uint8_t FP_PAINT_DONE[18] = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x1a, 0x78, 0x0a, 0xb1, 0x01, 0x3a, 0x1a, 0x70, 0x80, 0xbd };
static const uint8_t FP_ISREC[16]      = { 0x80, 0xb5, 0x16, 0x22, 0x00, 0xaf, 0x03, 0x23, 0xbd, 0xe8, 0x80, 0x40, 0x71, 0xf6, 0x0d, 0xbb };
static const uint8_t FP_STUB[5][12] = {                               /* jump table entries: open, read, write, close, letter */
    { 0x11, 0xc6, 0x8f, 0xe2, 0x67, 0xca, 0x8c, 0xe2, 0xc0, 0xf2, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x68, 0xca, 0x8c, 0xe2, 0xfc, 0xf7, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x68, 0xca, 0x8c, 0xe2, 0x20, 0xfd, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x68, 0xca, 0x8c, 0xe2, 0x40, 0xf4, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x69, 0xca, 0x8c, 0xe2, 0x1c, 0xfb, 0xbc, 0xe5 },
};

static int same(uint32_t fn, const uint8_t *want, int n)
{
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(fn & ~1u);
    for (int i = 0; i < n; i++) if (p[i] != want[i]) return 0;
    return 1;
}

static int known(void)
{
    if (!same(rp_api[A_POSTRENDER], FP_POSTRENDER, 16) || !same(rp_api[A_PAINT_ASK], FP_PAINT_ASK, 18) ||
        !same(rp_api[A_PAINT_DONE], FP_PAINT_DONE, 18) || !same(rp_vu_api[0], FP_ISREC, 16)) return 0;
    for (int i = 0; i < 5; i++) if (!same(rp_api[A_OPEN + i], FP_STUB[i], 12)) return 0;
    return 1;
}

static void unmap_all(void)
{
    volatile struct rp_state *s = S;
    for (int i = 0; i < P_N; i++) { uint32_t a = s->page[i]; s->page[i] = 0u; unmap(a, 0x1000u); }
    uint32_t a = s->ring;
    s->ring = 0u;
    unmap(a, s->ring_len);
}

static void refuse(uint32_t rec, const char *tag, uint32_t v)
{
    volatile struct rp_state *s = S;
    s->on = 0u;
    s->magic = 0u;
    if (s->gfxeng) lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_RAW);
    s->gfxeng = 0u;
    unmap_all();
    cs_log(RP_LOG, tag, v);
    mod_show_err(rec, "RAW Probe", (uint32_t)(uintptr_t)&refuse & ~1u);
}

/* rec: the loader's record of this mod, so that the MODS page can say ERR instead of ON (mod_shown.h). */
__attribute__((used)) void rp_on(int on, uint32_t rec)
{
    volatile struct rp_state *s = S;
    uint32_t tid = 0u;
    (void)on;
    if (s->magic == RP_MAGIC && s->worker) {                          /* the old thread is still in a call to the card: say ERR */
        cs_log(RP_LOG, "rp_on_busy", s->takes);
        mod_show_err(rec, "RAW Probe", (uint32_t)(uintptr_t)&refuse & ~1u);
        return;
    }
    s->magic = 0u;
    if (!known()) { refuse(rec, "rp_refused", rp_api[A_POSTRENDER]); return; }
    for (int i = 0; i < P_N; i++) {
        s->page[i] = map_ro(PAGE[i], 0x1000u, 0);
        if (!s->page[i]) { refuse(rec, "rp_nomap", PAGE[i]); return; }
    }
    s->takes = 0u;
    s->ui_rec = 0u;
    s->show_until = 0u;
    if (!s->next_no) s->next_no = 1u;
    s->on = 1u;
    s->worker = 1u;
    __sync_synchronize();
    s->magic = RP_MAGIC;
    __sync_synchronize();
    uint8_t *ge = ((uint8_t *(*)(void))(uintptr_t)rp_api[A_GE_INST])();
    if (!ge || !lab_hub_register(ge, LAB_SLOT_RAW, (uint32_t)(uintptr_t)&rp_draw)) { s->worker = 0u; refuse(rec, "rp_nohub", (uint32_t)(uintptr_t)ge); return; }
    s->gfxeng = (uint32_t)(uintptr_t)ge;
    int rc = ((int (*)(uint32_t *, void *, void *(*)(void *), void *))(uintptr_t)rp_api[A_PTHREAD_CREATE])(&tid, (void *)0, rp_worker, (void *)0);
    if (rc) { s->worker = 0u; refuse(rec, "rp_nothread", (uint32_t)rc); return; }
    ((int (*)(uint32_t))(uintptr_t)rp_api[A_PTHREAD_DETACH])(tid);
    cs_log(RP_LOG, "rp_on", (uint32_t)s->cfg[CFG_FRAMES] << 4 | s->cfg[CFG_REC]);
}

__attribute__((used)) void rp_off(int on)
{
    volatile struct rp_state *s = S;
    (void)on;
    if (s->magic != RP_MAGIC) return;
    s->on = 0u;
    __sync_synchronize();
    if (s->gfxeng) lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_RAW);
    s->gfxeng = 0u;
    for (int i = 0; i < 600 && s->worker; i++) cs_sleep_ms(10);       /* the thread must be gone before the code may go */
    if (s->worker) { cs_log(RP_LOG, "rp_off_busy", s->takes); return; }
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)rp_api[A_PAINT_N];
    if (*n < 2u) *n = 2u;                                             /* wipe the box off the screen */
    s->magic = 0u;
    unmap_all();
    cs_log(RP_LOG, "rp_off", s->takes);
    cs_sleep_ms(20);
}
