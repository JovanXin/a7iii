/* expo_lab.c - Expo Lab for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only, no hooks.
 *
 * A small strip over the live picture, photo and movie:
 *   EV      the camera's own metered error in stops (its "M.M." number), orange outside the metering range
 *   HI LO   share of the picture that is blown out / has no shadow detail, from Sony's own live histogram
 *   ROOM    stops between the brightest part of the picture and the clip level
 *   MID     brightness that half of the picture is darker than
 *   173°    shutter angle in movie mode; orange box when it is more than 1/3 stop away from 180
 * and, if wanted, a large histogram above it with marks at the clip level, at black and at middle grey.
 *
 * How it works
 *   el_worker  one thread, 5 times a second. It reads the values where Sony's models keep them (the camera core reports
 *              them there), works out the texts and asks for one repaint when something shown has changed. Every read goes
 *              through a pipe: the kernel copies the bytes, so an address that is gone gives an error and no crash.
 *   el_draw    Sony's UI thread, through the shared overlay hub: draws, only while the camera's own shooting screen is in
 *              front. Reads the few settings needed (picture profile, frame rate, movie or photo).
 *   el_start   compares the direct reads with Sony's own read function once; if they differ the mod does not start.
 *   Histogram  Sony only switches it on for the DISP screen "Histogram". While it is needed, the thread sends the same
 *              command as Sony's model (object 5, message 0x3200 / 0x201c) and switches it off again afterwards, unless Sony
 *              wants it on. Sony's setHistogram() is not used: it also writes the settings store (0x010700ae).
 *
 * Log: /tmp_bt/mods/expo_lab.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/lab_hub.h"
#include "../mod_common/mod_shown.h"
#include "expo_curves.h"

#define EL_LOG        "/tmp_bt/mods/expo_lab.log"
#define EL_MAGIC      0x31424c45u     /* "ELB1" */
#define LAB_SLOT_EXPO 4u

/* ---------------- settings (MODS menu, written by the loader to __smod_bss + 0) ---------------- */
enum { CFG_METER, CFG_CLIP, CFG_ANGLE, CFG_GRAPH, CFG_MID, CFG_POS, CFG_SIZE, CFG_N };
enum { CLIP_OFF, CLIP_AUTO, CLIP_NORMAL, CLIP_SLOG3 };

/* ---------------- firmware addresses (expo_lab_trampoline.S; moved to the live libraries by the loader) ---------------- */
enum { A_GE_INST, A_CANVAS, A_SCISSOR, A_BEGIN, A_END, A_FILLRECT, A_MODEL_FIND, A_OBJ_HANDLE, A_ID_GET, A_MSG_CTOR,
       A_MSG_CTOR0, A_MSG_DTOR, A_MSG_ADD, A_PUINT_CTOR, A_PUINT_DTOR, A_PBOOL_CTOR, A_PBOOL_DTOR, A_SEND_SYNC, A_MSG_GET,
       A_UINT_GET, A_PTHREAD_CREATE, A_PTHREAD_DETACH, A_BK_READ, A_BK_READ_MR, A_IS_MOVIE, A_IS_SQ, A_LIST_CTOR, A_LIST_DTOR,
       A_GET_INFO, A_FIND_INT, A_CODE,
       D_PAINT_N = A_CODE, D_UI_PIPE, D_VIEWMGR, D_VT_CAMERA, D_VT_HISTO, D_MR_FLAG, A_N };
extern const uint32_t el_api[A_N] __attribute__((visibility("hidden")));

/* FNV-1a of the first 12 bytes of every function above in the 4.04 files (stock check; the test recomputes them). */
static const uint32_t STOCK[A_CODE] = {
#include "expo_stock.h"
};

/* ---------------- Sony's data (all read only) ---------------- */
#define VM_COUNT       0x00u          /* view manager: number of layers, model manager, layers of 16 bytes each */
#define VM_MODELS      0x18u
#define VM_LAYERS      0x20u          /* layer: +4 view object (0 = none), +8 screen id */
#define MAX_LAYERS     64             /* firmware 4.04 has 39 */
#define HOLD_MODEL     0x1cu          /* model holder: the model object, 0 = not there now */
#define CAM_METER      0x16cu         /* int 1 = not valid, +4 int8 error in steps, +8 int step: 0 = 1/4, 1 = 1/3, 2 = 1/2 EV */
#define CAM_SHUTTER    0x210u         /* numerator (0xffff = Bulb), denominator */
#define CAM_NO_METER   0x5d5cu        /* 1 = outside the metering range */
#define HIS_BINS       0x90u          /* 128 x u16, brightness only */
#define HIS_ON         0x490u         /* byte: Sony itself has the live histogram on */

#define SET_PP         0x0107031cu    /* picture profile, 0 = off, 1..10 / the same in Memory Recall */
#define SET_PP_MR      0x01070ee2u
#define SET_RATE       0x01070c9au    /* movie frame rate: 0 60p, 1 60i, 2 30p, 3 24p, 4 120p */
#define SET_RATE_MR    0x01070d12u
#define SET_TV         0x010704fdu    /* NTSC or PAL */
static const uint32_t SET_GAMMA[10]    = { 0x01070299u, 0x0107029au, 0x0107029bu, 0x0107029cu, 0x0107029du,
                                           0x0107029eu, 0x0107029fu, 0x010702a0u, 0x010702a1u, 0x010719f0u };
static const uint32_t SET_GAMMA_MR[10] = { 0x01070e96u, 0x01070e97u, 0x01070e98u, 0x01070e99u, 0x01070e9au,
                                           0x01070e9bu, 0x0107117bu, 0x0107117cu, 0x0107117du, 0x01071a7cu };
#include "expo_gamma.h"               /* G_*: Sony's numbers for the gammas, TV_PAL */

#define N_VIEWS 3
static const char VIEW_NAME[N_VIEWS][24] = { "view/STLREC", "view/MOVIE_REC_PATCH", "view/MOV_REC_PATCH" };

/* ---------------- state ---------------- */
enum { C_EV, C_HI, C_LO, C_ROOM, C_MID, C_ANGLE, C_N };
enum { ST_HIDDEN, ST_PLAIN, ST_HOT, ST_COLD, ST_ALARM };
#define CELL  8                       /* style, then the text */
#define COLS  32                      /* columns of the large histogram, 4 levels each */
#define SHOWN (C_N * CELL + COLS + 4) /* the columns' heights 0..255, then: 1 = graph on, columns used, clip / black column */

struct el_state {
    uint8_t  cfg[8];                  /* the loader writes the chosen option indices here */
    uint32_t magic;
    uint32_t on;
    uint32_t worker;                  /* 1 while the thread lives */
    uint32_t gfxeng;
    uint32_t hold_cam, hold_his;      /* Sony's holders of the two models */
    uint32_t pipe_r, pipe_w;          /* own pipe for safe reads */
    int32_t  views[4];                /* the shooting screens */
    /* settings, read by el_draw on the UI thread */
    uint32_t ask, set_ok, set_ms;
    uint32_t movie, sq, gamma, fps;   /* fps in 1/1000, 0 = no angle */
    uint32_t set_log;
    /* thread */
    int32_t  view;                    /* screen in front */
    uint32_t shut_num, shut_den;      /* last sample: two equal ones count */
    uint32_t his_mine, his_ms, his_sum, his_reply, his_ticks;
    uint32_t paint_ms, tries;
    uint32_t ver, drawn;              /* odd ver = what is shown is being changed */
    uint32_t frames, us, us_max, rects, paints;
    uint8_t  shown[SHOWN];
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct el_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct el_state) <= 320, "el_state must fit --bss 320 (build_expo_lab.py)");

static inline uint32_t rd32(uint32_t a) { return *(const volatile uint32_t *)(uintptr_t)a; }
#define CALL(i, type) ((type)(uintptr_t)el_api[i])
typedef void (*fn_p_t)(void *);
typedef void (*fn_pu_t)(void *, uint32_t);
typedef void (*fn_puu_t)(void *, uint32_t, uint32_t);
typedef void (*fn_pup_t)(void *, uint32_t, const void *);

/* ---------------- safe reads ---------------- */

/* n bytes from any address, by way of the kernel. 0 = not readable. */
static int peek(uint32_t a, void *to, uint32_t n)
{
    volatile struct el_state *s = S;
    if (a < 0x10000u) return 0;
    long w = cs_sc3(CS_NR_WRITE, (long)s->pipe_w, (long)a, (long)n);
    if (cs_is_err(w) || w <= 0) return 0;
    long r = cs_sc3(CS_NR_READ, (long)s->pipe_r, (long)to, w);
    return w == (long)n && r == w;
}

/* The model behind a holder, 0 if it is not there or not of the right class. */
static uint32_t model_of(uint32_t holder, uint32_t vt)
{
    uint32_t m = 0u, v = 0u;
    if (!holder || !peek(holder + HOLD_MODEL, &m, 4u) || !peek(m, &v, 4u) || v != vt) return 0u;
    return m;
}

/* The screen in front is the highest layer that has a view. */
static int32_t front_of(const uint32_t *layer, int n)
{
    for (int i = n - 1; i >= 0; i--) if (layer[4 * i + 1]) return (int16_t)layer[4 * i + 2];
    return -1;
}

static int32_t front_view_safe(void)
{
    uint32_t vm = rd32(el_api[D_VIEWMGR]), at = 0u, layer[4 * MAX_LAYERS];
    int32_t n = 0;
    if (!vm || !peek(vm + VM_COUNT, &n, 4u) || n <= 0 || n > MAX_LAYERS || !peek(vm + VM_LAYERS, &at, 4u) ||
        !peek(at, layer, 16u * (uint32_t)n)) return -1;
    return front_of(layer, n);
}

static int shooting(int32_t view)
{
    volatile struct el_state *s = S;
    for (int i = 0; i < N_VIEWS; i++) if (view > 0 && view == s->views[i]) return 1;
    return 0;
}

/* ---------------- thread: Sony's histogram ---------------- */

/* The command of Sony's ModelHistogram (libObj +0x5bde28): switch the live histogram, one set of numbers per 200 ms. */
static uint32_t his_cmd(uint32_t on)
{
    uint32_t cmd[4], reply[4], par[4], v = 0xffffu;
    void *obj = CALL(A_OBJ_HANDLE, void *(*)(uint32_t))(5u);
    if (!obj) return ~0u;
    CALL(A_MSG_CTOR, fn_puu_t)(cmd, 0x3200u, 0x201cu);
    CALL(A_MSG_CTOR0, fn_p_t)(reply);
    CALL(A_PBOOL_CTOR, fn_pu_t)(par, on);
    CALL(A_MSG_ADD, fn_pup_t)(cmd, 0x1050u, par);
    CALL(A_PBOOL_DTOR, fn_p_t)(par);
    CALL(A_PUINT_CTOR, fn_pu_t)(par, 200u);
    CALL(A_MSG_ADD, fn_pup_t)(cmd, 0x1051u, par);
    CALL(A_PUINT_DTOR, fn_p_t)(par);
    uint32_t rc = (uint32_t)CALL(A_SEND_SYNC, int (*)(void *, void *, void *))(obj, cmd, reply);
    if (!rc) {
        void *p = CALL(A_MSG_GET, void *(*)(void *, uint32_t))(reply, 0x1001u);
        if (p) v = CALL(A_UINT_GET, uint32_t (*)(void *))(p);
    }
    CALL(A_MSG_DTOR, fn_p_t)(reply);
    CALL(A_MSG_DTOR, fn_p_t)(cmd);
    return (rc << 16) | (v & 0xffffu);
}

static void his_switch(uint32_t on)
{
    volatile struct el_state *s = S;
    uint32_t r = his_cmd(on);
    if (r != s->his_reply || on != s->his_mine) cs_log(EL_LOG, on ? "el_hist_on" : "el_hist_off", r);
    s->his_reply = r;
    s->his_mine = on;
    s->his_ms = cs_now_ms();
}

/* Keep it on while it is needed. Sony's own switch goes first; the camera may have dropped ours (mode change, playback), so
 * ask again when the numbers have stood still for 5 s. */
static void his_keep(int need, int sony_on, uint32_t sum)
{
    volatile struct el_state *s = S;
    if (sum != s->his_sum) { s->his_sum = sum; s->his_ms = cs_now_ms(); }
    if (sony_on) { s->his_mine = 0u; return; }
    if (!need) { if (s->his_mine) his_switch(0u); return; }
    if (!s->his_mine || cs_now_ms() - s->his_ms >= 5000u) his_switch(1u);
}

/* ---------------- thread: numbers to texts ---------------- */

static void put(uint8_t *c, uint32_t style, const char *t)
{
    c[0] = (uint8_t)style;
    for (int i = 0; i < CELL - 2 && t[i]; i++) c[1 + i] = (uint8_t)t[i];
}

/* Tenths: "1.7", from 100 on "10". Returns the length. */
static int tenths(char *t, uint32_t v)
{
    int n = 0;
    if (v >= 1000u) t[n++] = (char)('0' + v / 1000u % 10u);
    if (v >= 100u) t[n++] = (char)('0' + v / 100u % 10u);
    t[n++] = (char)('0' + v / 10u % 10u);
    if (v < 100u) { t[n++] = '.'; t[n++] = (char)('0' + v % 10u); }
    return n;
}

static void cell_ev(uint8_t *c, uint32_t cam)
{
    int32_t m[3], none = 0;
    char t[8] = { 0 };
    if (!cam || !peek(cam + CAM_METER, m, 12u) || m[0] == 1 || (uint32_t)m[2] > 2u) { put(c, ST_PLAIN, "--"); return; }
    int32_t e = (int8_t)m[1];
    uint32_t a = (uint32_t)(e < 0 ? -e : e);
    a = m[2] == 1 ? (a * 10u + 1u) / 3u : m[2] == 0 ? (a * 10u + 2u) / 4u : a * 5u;
    if (e) t[0] = e < 0 ? '-' : '+';
    tenths(t + (e != 0), a);
    if (!peek(cam + CAM_NO_METER, &none, 4u)) none = 0;
    put(c, none == 1 ? ST_HOT : ST_PLAIN, t);
}

/* Where a picture ends: first blown level, last level without shadow detail, middle grey, brightness table (4 = none).
 * Levels count from 0 to 127; movie level = (video code - 16) / 2, photo level = value / 2. Measured in clips of this
 * camera model: normal pictures end at code 255, S-Log3 at 223 to 224 (Sony says 94 %). Other gammas: Sony's published
 * highest output. Photos in S-Log3: scale not checked. */
struct scale { uint8_t hi, lo, grey, curve; };

static struct scale scale_now(void)
{
    volatile struct el_state *s = S;
    uint32_t want = s->cfg[CFG_CLIP], g = s->gamma;
    if (want == CLIP_NORMAL) g = 0u;
    if (want == CLIP_SLOG3 || (g && g == G_SLOG3)) return s->movie ? (struct scale){ 102, 4, 44, 3 } : (struct scale){ 110, 12, 52, 2 };
    if (!s->movie) return (struct scale){ 127, 0, 58, 0 };
    if (g && g == G_SLOG2) return (struct scale){ 114, 3, 35, 4 };                  /* 106 % */
    if (g && g == G_HLG1) return (struct scale){ 93, 0, 23, 4 };                    /*  87 % */
    if (g && g == G_HLG2) return (struct scale){ 102, 0, 28, 4 };                   /*  95 % */
    if (g && (g == G_CINE2 || g == G_HLG || g == G_HLG3)) return (struct scale){ 107, 0, 37, 4 };   /* 100 % */
    return (struct scale){ 118, 0, 45, 1 };
}

/* c / all in 1/1000. */
static uint32_t share(uint32_t part, uint32_t all)
{
    while (all > 4000000u) { all >>= 1; part >>= 1; }
    return all ? (part * 1000u + all / 2u) / all : 0u;
}

static void cell_share(uint8_t *c, uint32_t p, uint32_t style)
{
    char t[8] = { 0 };
    t[tenths(t, p)] = '%';
    put(c, p ? style : ST_PLAIN, t);
}

static uint32_t root(uint32_t v)
{
    uint32_t r = 0u;
    for (uint32_t b = 1u << 15; b; b >>= 1) if ((r | b) * (r | b) <= v) r |= b;
    return r;
}

/* Everything that comes from the histogram. */
static void from_histogram(uint8_t *c, const uint16_t *bin)
{
    volatile struct el_state *s = S;
    struct scale k = scale_now();
    int clip = s->cfg[CFG_CLIP] != CLIP_OFF, mid = s->cfg[CFG_MID];
    uint32_t all = 0u, hi = 0u, lo = 0u, part = 0u;
    int i;
    for (i = 0; i < 128; i++) {
        all += bin[i];
        if (i >= k.hi) hi += bin[i];
        if (i <= k.lo) lo += bin[i];
    }
    if (clip) {
        put(c + C_HI * CELL, ST_PLAIN, "--");
        put(c + C_LO * CELL, ST_PLAIN, "--");
        put(c + C_ROOM * CELL, ST_PLAIN, "--");
    }
    if (mid) put(c + C_MID * CELL, ST_PLAIN, "--");
    if (s->cfg[CFG_GRAPH]) {                                         /* heights by square root: a small highlight stays visible */
        uint8_t *g = c + C_N * CELL;
        g[COLS] = 1u;
        g[COLS + 1] = (uint8_t)(s->movie ? 30u : 32u);               /* movie levels end at 119 */
        g[COLS + 2] = k.hi;
        g[COLS + 3] = k.lo;
        for (i = 0; i < COLS && all; i++) {
            uint32_t p = share(bin[4 * i] + bin[4 * i + 1] + bin[4 * i + 2] + bin[4 * i + 3], all);
            p = root(p * 542u);                                      /* full height = 12 % of the picture, as Sony's */
            g[i] = (uint8_t)(p > 255u ? 255u : p);
        }
    }
    if (!all) return;
    if (clip) {
        char t[8] = { 0 };
        cell_share(c + C_HI * CELL, share(hi, all), ST_HOT);
        cell_share(c + C_LO * CELL, share(lo, all), ST_COLD);
        for (i = 128; i > 0 && part * 500u < all;) part += bin[--i]; /* brightest level that 0.2 % of the picture reaches */
        if (k.curve < 4u) {
            int32_t room = i >= k.hi ? 0 : EV10[k.curve][k.hi] - EV10[k.curve][i];
            tenths(t, room > 99 ? 99u : (uint32_t)room);
            for (int n = 0; n < CELL; n++) c[C_ROOM * CELL + n] = 0u;
            put(c + C_ROOM * CELL, ST_PLAIN, t);
        }
    }
    if (mid) {
        char t[8] = { 0 };
        for (i = 0, part = bin[0]; i < 127 && part * 2u < all;) part += bin[++i];
        uint32_t p = ((uint32_t)(2 * i + 1) * 1000u) / (s->movie ? 219u : 255u) + 5u;   /* % x 10 + rounding */
        t[tenths(t, p / 10u * 10u)] = '%';
        if (p < 100u) { t[1] = '%'; t[2] = t[3] = 0; }
        put(c + C_MID * CELL, ST_PLAIN, t);
    }
}

/* Degrees = 360 x frame rate x exposure time. */
static uint32_t degrees(uint32_t fps_milli, uint32_t num, uint32_t den)
{
    if (!fps_milli || !num || num > 1000u || !den || den > 100000u) return 0u;
    uint32_t k = (3600u * fps_milli + 500u) / 1000u;                 /* tenths of a degree per second */
    return (k * num / den + 5u) / 10u;
}

static void cell_angle(uint8_t *c, uint32_t cam)
{
    volatile struct el_state *s = S;
    uint32_t v[2] = { 0u, 0u }, d;
    char t[8] = { 0 };
    if (!cam || !peek(cam + CAM_SHUTTER, v, 8u)) v[0] = v[1] = 0u;
    if (v[0] != s->shut_num || v[1] != s->shut_den) {                /* the two parts are written one after the other */
        s->shut_num = v[0];
        s->shut_den = v[1];
        for (int i = 0; i < CELL; i++) c[i] = s->shown[C_ANGLE * CELL + i];
        if (c[0]) return;
    }
    d = degrees(s->fps, v[0], v[1]);
    if (!d || d > 999u) { put(c, ST_PLAIN, "--"); return; }
    int n = 0;
    if (d >= 100u) t[n++] = (char)('0' + d / 100u);
    if (d >= 10u) t[n++] = (char)('0' + d / 10u % 10u);
    t[n++] = (char)('0' + d % 10u);
    t[n] = 'o';
    put(c, d < 143u || d > 227u ? ST_ALARM : ST_PLAIN, t);           /* 1/3 stop either way of 180 */
}

/* ---------------- thread ---------------- */

/* Have Sony repaint the screen once: the counter its display code uses after the panel was switched (libObj +0x12f3430),
 * then one byte into the pipe its UI loop sleeps on. */
static void repaint(void)
{
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)el_api[D_PAINT_N];
    uint32_t fd = rd32(el_api[D_UI_PIPE]);
    if (!*n) *n = 1u;
    __sync_synchronize();
    if (fd >= 3u && fd < 1024u) cs_sc3(CS_NR_WRITE, (long)fd, (long)"x", 1);
    S->paint_ms = cs_now_ms();
    S->paints++;
}

static void tick(void)
{
    volatile struct el_state *s = S;
    int32_t view = front_view_safe();
    int live = shooting(view), need = live && (s->cfg[CFG_CLIP] || s->cfg[CFG_GRAPH] || s->cfg[CFG_MID]), changed = 0;
    if (view != s->view) {
        s->view = view;
        s->set_ok = 0u;
        s->ask = 1u;
        s->tries = s->his_ticks = 0u;
        repaint();                                                   /* the strip comes or goes, and el_draw reads the settings */
    }
    uint32_t his = model_of(s->hold_his, el_api[D_VT_HISTO]), cam = live ? model_of(s->hold_cam, el_api[D_VT_CAMERA]) : 0u;
    uint32_t flags = 0u, sum = 0u;
    uint16_t bin[128];
    if (!his || !peek(his + HIS_BINS, bin, 256u) || !peek(his + HIS_ON, &flags, 4u))
        for (int i = 0; i < 128; i++) bin[i] = 0u;
    for (int i = 0; i < 128; i++) sum = sum * 31u + bin[i];
    if (his || s->his_mine) his_keep(need, (int)(flags & 1u), sum);
    if (!live || !s->set_ok) return;
    uint8_t c[SHOWN];
    for (int i = 0; i < SHOWN; i++) c[i] = 0u;
    if (need && s->his_ticks % 2u)                                   /* these change all the time: every 0.4 s is enough */
        for (int i = C_HI * CELL; i < SHOWN; i++) c[i] = s->shown[i];
    else if (need) from_histogram(c, bin);
    s->his_ticks++;
    for (int i = 0; i < CELL; i++) c[C_ANGLE * CELL + i] = 0u;
    if (s->cfg[CFG_METER]) cell_ev(c + C_EV * CELL, cam);
    if (s->cfg[CFG_ANGLE] && s->movie && !s->sq) cell_angle(c + C_ANGLE * CELL, cam);
    for (int i = 0; i < SHOWN; i++) if (c[i] != s->shown[i]) changed = 1;
    if (changed) {
        s->ver++;
        __sync_synchronize();
        for (int i = 0; i < SHOWN; i++) s->shown[i] = c[i];
        __sync_synchronize();
        s->ver++;
        s->tries = 0u;
        repaint();
    } else if (s->drawn != s->ver && s->tries < 5u && cs_now_ms() - s->paint_ms >= 300u) {
        s->tries++;                                                  /* the request got lost between two threads: again */
        repaint();
    }
}

static void *el_worker(void *arg)
{
    volatile struct el_state *s = S;
    (void)arg;
    while (s->on) {
        tick();
        for (int i = 0; i < 10 && s->on; i++) cs_sleep_ms(20);
    }
    uint32_t his = model_of(s->hold_his, el_api[D_VT_HISTO]), flags = 0u;
    if (his && !peek(his + HIS_ON, &flags, 4u)) flags = 0u;
    if (s->his_mine && !(flags & 1u)) his_switch(0u);                /* as the user had it */
    cs_sc3(CS_NR_CLOSE, (long)s->pipe_r, 0, 0);
    cs_sc3(CS_NR_CLOSE, (long)s->pipe_w, 0, 0);
    cs_log(EL_LOG, "el_frames", s->frames);
    cs_log(EL_LOG, "el_paints", s->paints);
    cs_log(EL_LOG, "el_us_max", s->us_max);
    __sync_synchronize();
    s->worker = 0u;
    return (void *)0;
}

/* ---------------- Sony's UI thread, inside GraphicsEngine::postRender ---------------- */

static uint32_t setting(uint32_t id, uint32_t id_mr, uint32_t mr)
{
    uint32_t b[16];
    for (int i = 0; i < 16; i++) b[i] = 0u;
    if (mr) CALL(A_BK_READ_MR, void (*)(uint32_t, uint32_t, void *))(0u, id_mr, b);
    else CALL(A_BK_READ, void (*)(uint32_t, void *))(id, b);
    return b[0] & 0xffu;
}

static void read_settings(uint32_t now)
{
    static const uint32_t FPS[2][5] = { { 59940u, 0u, 29970u, 23976u, 119880u }, { 50000u, 0u, 25000u, 0u, 100000u } };
    volatile struct el_state *s = S;
    uint32_t mr = *(const volatile uint8_t *)(uintptr_t)el_api[D_MR_FLAG] == 1u;
    uint32_t pp = setting(SET_PP, SET_PP_MR, mr), rate = setting(SET_RATE, SET_RATE_MR, mr), tv = setting(SET_TV, 0u, 0u);
    uint32_t g = pp >= 1u && pp <= 10u ? setting(SET_GAMMA[pp - 1u], SET_GAMMA_MR[pp - 1u], mr) : 0u;
    s->movie = CALL(A_IS_MOVIE, uint32_t (*)(uint32_t, uint32_t))(0u, 0u) & 1u;
    s->sq = CALL(A_IS_SQ, uint32_t (*)(uint32_t, uint32_t))(0u, 0u) & 1u;
    s->gamma = g;
    s->fps = rate < 5u ? FPS[tv == TV_PAL][rate] : 0u;
    __sync_synchronize();
    s->set_ms = now;
    s->ask = 0u;
    s->set_ok = 1u;
    uint32_t l = 0x80000000u | s->movie << 28 | s->sq << 24 | mr << 20 | pp << 16 | g << 8 | rate << 4 | tv;
    if (l != s->set_log) { s->set_log = l; cs_log(EL_LOG, "el_set", l); }
}

typedef struct { uint8_t r, g, b, a; } col_t;
typedef struct { int16_t x, y, w, h; } rect_t;
struct pen { void *cv; const col_t *ink, *paper; uint32_t n; };

static const col_t PAPER = { 0x10, 0x10, 0x14, 0xff }, WHITE = { 0xff, 0xff, 0xff, 0xff }, GREY = { 0xa8, 0xa8, 0xb0, 0xff },
                   DIM = { 0x58, 0x58, 0x60, 0xff }, HOT = { 0xff, 0x8c, 0x1a, 0xff }, COLD = { 0x60, 0xb4, 0xff, 0xff };

static void box(struct pen *p, const col_t *c, int x, int y, int w, int h)
{
    rect_t r = { (int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h };
    if (w <= 0 || h <= 0) return;
    p->n++;
    CALL(A_FILLRECT, void (*)(void *, const col_t *, const rect_t *))(p->cv, c, &r);
}

/* A character is one filled box with holes in the colour of the strip, at most four rectangles. Bits: the seven bars of a
 * calculator digit (1 top, 2 upper right, 4 lower right, 8 bottom, 16 lower left, 32 upper left, 64 middle). */
static uint32_t bars(char c)
{
    static const uint8_t DIGIT[10] = { 0x3f, 0x06, 0x5b, 0x4f, 0x66, 0x6d, 0x7d, 0x07, 0x7f, 0x6f };
    if (c >= '0' && c <= '9') return DIGIT[c - '0'];
    return c == 'E' ? 0x79u : c == 'H' ? 0x76u : c == 'L' ? 0x38u : c == 'O' || c == 'D' ? 0x3fu : c == 'R' ? 0x77u : 0u;
}

/* Width of a character in a font of digits w x h with bars t thick. */
static int wide(char c, int w, int h, int t)
{
    return c == '.' || c == 'I' ? t : c == 'M' ? w + t : c == 'o' ? h / 2 - 1 : w;
}

static void glyph(struct pen *p, char c, int x, int y, int w, int h, int t)
{
    int m = y + (h - t) / 2, k = w / 2;
    uint32_t b = bars(c);
    if (c == '.') box(p, p->ink, x, y + h - t, t, t);
    else if (c == '-') box(p, p->ink, x, m, w, t);
    else if (c == '+') { box(p, p->ink, x, m, w, t); box(p, p->ink, x + (w - t) / 2, m - (w - t) / 2, t, w); }
    else if (c == 'I') box(p, p->ink, x, y, t, h);
    else if (c == '1') { box(p, p->ink, x + k, y, t, h); box(p, p->ink, x + k - t, y + t, t, t); }
    else if (c == 'V') {
        box(p, p->ink, x, y, t, h - t);
        box(p, p->ink, x + w - t, y, t, h - t);
        box(p, p->ink, x + t, y + h - 2 * t, w - 2 * t, 2 * t);
    } else if (c == 'M') {
        k = (w - 2 * t) / 2;
        box(p, p->ink, x, y, w + t, h);
        box(p, p->paper, x + t, y + t, k, h - t);
        box(p, p->paper, x + 2 * t + k, y + t, w - 2 * t - k, h - t);
    } else if (c == 'o') {
        k = h / 2 - 1;
        box(p, p->ink, x, y, k, k);
        box(p, p->paper, x + t - 1, y + t - 1, k - 2 * t + 2, k - 2 * t + 2);
    } else if (c == '%') {
        box(p, p->ink, x, y, t, t + 1);
        box(p, p->ink, x + w - t, y + h - t - 1, t, t + 1);
        for (k = 0; k < 3; k++) box(p, p->ink, x + (w - 3 * t) / 2 + (2 - k) * t, y + k * h / 3, t, (k + 1) * h / 3 - k * h / 3);
    } else if (b) {
        int x0 = b & 32u ? x + t : x, x1 = b & 2u ? x + w - t : x + w, y0 = b & 1u ? y + t : y;
        int u0 = b & 16u ? x + t : x, u1 = b & 4u ? x + w - t : x + w, u2 = b & 8u ? y + h - t : y + h;
        box(p, p->ink, x, y, w, h);
        if (b & 64u) {
            box(p, p->paper, x0, y0, x1 - x0, m - y0);
            box(p, p->paper, u0, m + t, u1 - u0, u2 - m - t);
        } else box(p, p->paper, x0, y0, x1 - x0, u2 - y0);
        if (c == 'R') box(p, p->paper, x + w - 1, m, 1, t);          /* a notch, or it reads as A */
        if (c == 'D') { box(p, p->paper, x + w - 1, y, 1, t); box(p, p->paper, x + w - 1, y + h - t, 1, t); }
    }
}

static const uint8_t SIZE[3][10] = { { 8, 14, 2, 2, 7, 11, 2, 8, 6, 48 }, { 11, 20, 3, 3, 8, 14, 2, 11, 8, 64 },
                                     { 16, 28, 4, 4, 10, 18, 3, 14, 12, 96 } };
enum { Z_W, Z_H, Z_T, Z_GAP, Z_LW, Z_LH, Z_LT, Z_SEP, Z_COL, Z_GRAPH };  /* digits, label letters, space, histogram */
static const char LABEL[C_N][5] = { "EV", "HI", "LO", "ROOM", "MID", "" };
static const char WIDEST[C_N][6] = { "+0.0", "0.0%", "0.0%", "0.0", "00%", "000o" };   /* fixed: the strip does not jump */
#define TOP_ROW (1u << C_EV | 1u << C_MID | 1u << C_ANGLE)            /* when it takes two rows: these above, clipping below */
#define BUDGET 118u                                                   /* rectangles per frame: 0.14 ms each on a camera */

/* Draws one text (p = 0: only measures), returns its width without the last gap. */
static int text(struct pen *p, const char *t, int x, int y, int w, int h, int k, int gap)
{
    int x0 = x;
    for (; *t; t++) {
        if (p) glyph(p, *t, x, y, w, h, k);
        x += wide(*t, w, h, k) + gap;
    }
    return x - x0 - gap;
}

static int label_width(int i, const uint8_t *z)
{
    return LABEL[i][0] ? text(0, LABEL[i], 0, 0, z[Z_LW], z[Z_LH], z[Z_LT], 2) + z[Z_GAP] + 2 : 0;
}

static int cell_width(int i, const uint8_t *z)
{
    return label_width(i, z) + text(0, WIDEST[i], 0, 0, z[Z_W], z[Z_H], z[Z_T], z[Z_GAP]);
}

/* The large histogram, x and y = upper left corner of its columns. Columns of the same height in a row are one rectangle;
 * coarser steps when there are too many. */
static void graph(struct pen *p, const uint8_t *g, int x, int y, const uint8_t *z, int grey)
{
    int n = g[COLS + 1], cw = z[Z_COL], full = z[Z_GRAPH], hi = g[COLS + 2] / 4, lo = g[COLS + 3] / 4, step = 2, runs, h[COLS];
    do {
        runs = 0;
        for (int i = 0; i < n; i++) {
            h[i] = (g[i] * full / 255 + step - 1) / step * step;
            if (h[i] > full) h[i] = full;
            if (h[i] && (!i || h[i] != h[i - 1] || i == hi || i == lo + 1)) runs++;
        }
        step *= 2;
    } while (runs + (int)p->n + 3 > (int)BUDGET && step < 32);
    box(p, &DIM, x + grey * cw / 4, y, 1, full);
    for (int i = 0, a; i < n; i = a) {
        for (a = i + 1; a < n && h[a] == h[i] && a != hi && a != lo + 1; a++) {}
        box(p, i >= hi ? &HOT : i <= lo ? &COLD : &GREY, x + i * cw, y + full - h[i], (a - i) * cw, h[i]);
    }
    box(p, &HOT, x + g[COLS + 2] * cw / 4, y - 4, 2, full + 4);
    box(p, &COLD, x + (g[COLS + 3] + 1) * cw / 4 - 2, y - 4, 2, full + 4);
}

static void strip(struct pen *p, uint8_t *c)
{
    volatile struct el_state *s = S;
    const uint8_t *z = SIZE[s->cfg[CFG_SIZE] % 3u], *g = c + C_N * CELL;
    int room = s->movie ? 412 : 486, left = s->movie ? 150 : 80, top = s->cfg[CFG_POS] == 1u;   /* free between Sony's icons */
    int row_h = z[Z_H] + 8, rows = 0, w = 0, h, row[2] = { 0, 0 };
    for (int i = 0; i < C_N; i++) if (c[i * CELL]) row[!(TOP_ROW >> i & 1u)] += cell_width(i, z) + z[Z_SEP];
    if (row[0] || row[1]) {
        w = row[0] + row[1];
        rows = 1;
        if (w > room && row[0] && row[1]) { rows = 2; w = row[0] > row[1] ? row[0] : row[1]; }
        w += 16 - z[Z_SEP];
    }
    h = rows * row_h;
    int gw = g[COLS] ? g[COLS + 1] * z[Z_COL] : 0, gh = gw ? z[Z_GRAPH] + 8 : 0, pw = gw + 16 > w && gw ? gw + 16 : w;
    int x = (640 - pw) / 2, y = top ? 84 : 428 - h - gh;             /* one panel for both; the histogram on the picture's side */
    if (!pw) return;
    if (x < left) x = left;
    box(p, &PAPER, x, y, pw, h + gh);
    int at[2] = { x + (pw - w) / 2 + 8, x + (pw - w) / 2 + 8 }, sy = top ? y : y + gh;
    for (int i = 0; i < C_N; i++) if (c[i * CELL]) {
        int r = rows == 2 && !(TOP_ROW >> i & 1u), cx = at[r], cy = sy + r * row_h + 4, lw = label_width(i, z);
        uint32_t st = c[i * CELL];
        at[r] += cell_width(i, z) + z[Z_SEP];
        p->ink = &GREY;
        p->paper = &PAPER;
        if (lw) text(p, LABEL[i], cx, cy + z[Z_H] - z[Z_LH], z[Z_LW], z[Z_LH], z[Z_LT], 2);
        cx += lw;
        p->ink = st == ST_HOT ? &HOT : st == ST_COLD ? &COLD : &WHITE;
        if (st == ST_ALARM) {
            box(p, &HOT, cx - 4, cy - 4, at[r] - z[Z_SEP] - cx + 8, row_h);
            p->ink = &PAPER;
            p->paper = &HOT;
        }
        if (i == C_ANGLE) cx = at[r] - z[Z_SEP] - text(0, (const char *)&c[i * CELL + 1], 0, 0, z[Z_W], z[Z_H], z[Z_T], z[Z_GAP]);
        text(p, (const char *)&c[i * CELL + 1], cx, cy, z[Z_W], z[Z_H], z[Z_T], z[Z_GAP]);
    }
    if (gw) graph(p, g, x + (pw - gw) / 2, (top ? y + h : y) + 6, z, scale_now().grey);
}

static uint32_t now_us(void)
{
    long ts[2] = { 0, 0 };
    cs_sc3(CS_NR_CLOCKGET, 1, (long)ts, 0);
    return (uint32_t)ts[0] * 1000000u + (uint32_t)ts[1] / 1000u;
}

__attribute__((used, visibility("hidden"))) void el_draw(void)
{
    volatile struct el_state *s = S;
    if (s->magic != EL_MAGIC || !s->on) return;
    uint32_t t0 = now_us(), vm = rd32(el_api[D_VIEWMGR]), at = vm ? rd32(vm + VM_LAYERS) : 0u, ver = s->ver;
    int32_t n = vm ? (int32_t)rd32(vm + VM_COUNT) : 0;
    if (!at || n <= 0 || n > MAX_LAYERS || !shooting(front_of((const uint32_t *)(uintptr_t)at, n))) return;
    uint32_t now = cs_now_ms();
    if (s->ask || !s->set_ok || now - s->set_ms >= 1000u) read_settings(now);
    uint8_t c[SHOWN];
    __sync_synchronize();
    for (int i = 0; i < SHOWN; i++) c[i] = s->shown[i];
    __sync_synchronize();
    if ((ver & 1u) || ver != s->ver) return;                         /* being changed: the thread asks again */
    struct pen p = { CALL(A_CANVAS, void *(*)(void))(), &WHITE, &PAPER, 0u };
    if (!p.cv) return;
    int in_scene = *((const volatile uint8_t *)p.cv + 0x404u) & 1;
    CALL(A_SCISSOR, void (*)(int, int, int, int))(0, 0, 640, 480);
    if (!in_scene) CALL(A_BEGIN, void (*)(const void *))((const void *)0);
    strip(&p, c);
    if (!in_scene) CALL(A_END, void (*)(void))();
    s->rects = p.n;
    s->drawn = ver;
    s->frames++;
    s->us = now_us() - t0;
    if (s->us > s->us_max) s->us_max = s->us;
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */

/* Index of the first function that is not the 4.04 one, A_CODE = all fine. */
static uint32_t foreign(void)
{
    for (uint32_t i = 0; i < A_CODE; i++) {
        const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(el_api[i] & ~1u);
        uint32_t h = 0x811c9dc5u;
        for (int k = 0; k < 12; k++) h = (h ^ p[k]) * 0x01000193u;
        if (h != STOCK[i]) return i;
    }
    return A_CODE;
}

/* One whole number out of Sony's camera model, with Sony's own read function. 0 = no answer. */
static int official(uint32_t info, uint32_t value, int32_t *v)
{
    uint32_t list[8];
    int ok = 0;
    CALL(A_LIST_CTOR, fn_pu_t)(list, 0u);
    if (CALL(A_GET_INFO, int (*)(const char *, uint32_t, void *, const void *))("@M00B", info, list, (const void *)0)) {
        const int32_t *p = CALL(A_FIND_INT, const int32_t *(*)(void *, uint32_t))(list, value);
        if (p) { *v = p[4]; ok = 1; }
    }
    CALL(A_LIST_DTOR, fn_p_t)(list);
    return ok;
}

/* The direct reads of this mod against Sony's own: 0 = the same, 1 = different, 2 = no camera model there to compare. */
static uint32_t compare(void)
{
    static const uint16_t WHAT[5][3] = { { 0x2f, 0x19d, CAM_METER }, { 0x2f, 0x19e, CAM_METER + 4u }, { 0x2f, 0x1a0, CAM_METER + 8u },
                                         { 0x35, 0x1b8, CAM_SHUTTER }, { 0x35, 0x1b9, CAM_SHUTTER + 4u } };
    uint32_t cam = model_of(S->hold_cam, el_api[D_VT_CAMERA]), res = 2u;
    for (int i = 0; i < 5 && cam; i++) {
        int32_t a = 0, b = 0;
        if (!peek(cam + WHAT[i][2], &a, 4u) || !official(WHAT[i][0], WHAT[i][1], &b)) continue;
        if (i == 1 ? (int8_t)a != (int8_t)b : a != b) { cs_log(EL_LOG, "el_differs", (uint32_t)i << 24 | ((uint32_t)b & 0xffffffu)); return 1u; }
        res = 0u;
    }
    return res;
}

static uint32_t start(void)
{
    volatile struct el_state *s = S;
    uint32_t bad = foreign(), vm = rd32(el_api[D_VIEWMGR]), mm = vm ? rd32(vm + VM_MODELS) : 0u, th = 0u;
    int fd[2] = { -1, -1 };
    if (bad != A_CODE) return 0x100u | bad;
    if (!mm) return 0x200u;
    if (rd32(vm + VM_COUNT) - 1u >= MAX_LAYERS || !rd32(vm + VM_LAYERS)) return 0x800u;   /* it could not tell which screen is in front */
    int (*id_of)(const char *) = CALL(A_ID_GET, int (*)(const char *));
    uint32_t (*find)(uint32_t, int) = CALL(A_MODEL_FIND, uint32_t (*)(uint32_t, int));
    for (int i = 0; i < N_VIEWS; i++) s->views[i] = (int16_t)id_of(VIEW_NAME[i]);
    s->hold_cam = find(mm, (int16_t)id_of("@M00B"));
    s->hold_his = find(mm, (int16_t)id_of("@M05B"));
    if (!s->hold_cam || !s->hold_his || s->views[0] <= 0) return 0x300u;
    if (cs_is_err(cs_sc3(359 /* pipe2 */, (long)fd, 0x80800 /* no wait, close on exec */, 0))) return 0x400u;
    s->pipe_r = (uint32_t)fd[0];
    s->pipe_w = (uint32_t)fd[1];
    s->view = -2;
    bad = compare();
    cs_log(EL_LOG, "el_compare", bad);
    if (bad == 1u) bad = 0x500u;
    else {
        s->gfxeng = CALL(A_GE_INST, uint32_t (*)(void))();
        s->magic = EL_MAGIC;
        s->on = s->worker = 1u;
        __sync_synchronize();
        if (!lab_hub_register((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_EXPO, (uint32_t)(uintptr_t)&el_draw | 1u)) bad = 0x600u;
        else {
            void *run = (void *)((uintptr_t)&el_worker | 1u);
            if (!CALL(A_PTHREAD_CREATE, int (*)(void *, const void *, void *, void *))(&th, (const void *)0, run, (void *)0)) {
                CALL(A_PTHREAD_DETACH, int (*)(uint32_t))(th);
                return 0u;
            }
            lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_EXPO);
            bad = 0x700u;
        }
    }
    s->on = s->worker = s->magic = 0u;
    cs_sc3(CS_NR_CLOSE, fd[0], 0, 0);
    cs_sc3(CS_NR_CLOSE, fd[1], 0, 0);
    return bad;
}

/* rec: the loader's record of this mod (mod_shown.h) */
__attribute__((used, visibility("hidden"))) void el_start(int on, uint32_t rec)
{
    (void)on;
    uint32_t r = start();
    cs_log(EL_LOG, r ? "el_refused" : "el_on", r);
    if (!r) cs_log(EL_LOG, "el_state", (uint32_t)(uintptr_t)S);
    if (r) mod_show_err(rec, "Expo Lab", (uint32_t)(uintptr_t)&el_start);
}

__attribute__((naked, visibility("default"))) void el_on(void)
{
    __asm__ volatile("mov r1, r4\n\tb.w el_start");                  /* r4 = the loader's record */
}

__attribute__((used, visibility("default"))) void el_off(void)
{
    volatile struct el_state *s = S;
    if (s->magic != EL_MAGIC) return;
    s->on = 0u;
    __sync_synchronize();
    lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_EXPO);
    for (int i = 0; i < 200 && s->worker; i++) cs_sleep_ms(20);      /* the thread ends within 20 ms, or after its command */
    cs_log(EL_LOG, "el_off", s->worker);
    repaint();
    s->magic = 0u;
}

/* An option was changed while ON: new numbers and a new place, even if the picture is the same. */
__attribute__((used, visibility("default"))) void el_cfg(int reason)
{
    (void)reason;
    S->ask = 1u;
    S->view = -2;
}
