/* frame_lab.c - Frame Lab for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only.
 *
 * Lines over the live view that help to frame a photo: what a longer lens would see, picture shapes with the outside
 * darkened, golden ratio, diagonals, centre cross, a fine grid, the golden spiral. What is drawn where: frame_geom.h.
 *
 * How it works
 *   fl_draw    Sony's display code calls it after every repaint, on the UI thread (GraphicsEngine::postRender, through
 *              place 0 of lab_hub.h). It asks Sony's own functions what the screen shows, builds a new list of bars only
 *              when an answer changed, and draws the list.
 *   Clip       Sony repaints only the part of the screen that changed and clears it first. That rectangle is left in the
 *              GraphicsEngine at +0x210. Drawing exactly there means that every pixel is drawn once after it was cleared,
 *              so see-through lines stay as faint as they were meant to be.
 *   Under      The bars are blended underneath what Sony has drawn: source x (1 - alpha on the screen) + screen. Menus,
 *              symbols and focus frames stay on top, and a dark outside never dims them.
 *   repaint    When something changed, Sony is asked for a full repaint: its own counter (GraphicsSystem_gemini.cpp, libObj
 *              +0x12f3430) and an event that wakes the UI loop. Nothing is asked for while nothing changes.
 *   fl_watch   One thread while the mod is ON. Turning a zoom ring changes the picture but nothing that Sony draws, so no
 *              repaint would come: the thread looks 5 times a second whether the lens is still the one the lines are for.
 *
 * Nothing is written to the camera's settings, no code of Sony's is changed.
 * Log: /tmp_bt/mods/frame_lab.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/lab_hub.h"
#include "../mod_common/mod_shown.h"
#include "frame_geom.h"

#define FL_LOG   "/tmp_bt/mods/frame_lab.log"
#define FL_MAGIC 0x31424c46u   /* "FLB1" */
#define LOG_MAX  60u           /* lines about changes per ON */

/* frame_lab_trampoline.S, same order; the loader moves the addresses to where the libraries are. */
enum { GE_INSTANCE, POST_RENDER, CANVAS, SCISSOR, BEGIN_SCENE, END_SCENE, FILL_RECT, SET_STATE, GET_STATE, SET_MODE, GET_MODE,
       PUSH, POP, LOAD, PAINT_ASK, PAINT_DONE, EV_CTOR, EV_PUSH, MODEL_RECORD, NEW, THREAD, DETACH,
       LIST_CTOR, LIST_DTOR, MODEL_INFO, FIND_INT, OUTPUT_TYPE, IS_RECORDING, ZOOM_RATE, FUNCTIONS,
       CANVAS_CLASS = FUNCTIONS, CAMERA_CLASS, MODELS, PAINT_COUNT, EV_MANAGER, SCREEN_STATE };
extern const uint32_t fl_api[] __attribute__((visibility("hidden")));

/* The first 8 bytes of every function, firmware 4.04. */
static const uint8_t STOCK[FUNCTIONS][8] = {
    [GE_INSTANCE]  = { 0x03, 0x4b, 0x04, 0x4a, 0x7b, 0x44, 0x80, 0xb5 },
    [POST_RENDER]  = { 0x90, 0xf8, 0x31, 0x32, 0xb0, 0xb5, 0x05, 0x46 },
    [CANVAS]       = { 0x02, 0x48, 0x80, 0xb5, 0x78, 0x44, 0x00, 0x68 },
    [SCISSOR]      = { 0x2d, 0xe9, 0xf0, 0x47, 0x86, 0xb0, 0x04, 0xaf },
    [BEGIN_SCENE]  = { 0x90, 0xb5, 0x83, 0xb0, 0x04, 0x46, 0x00, 0xaf },
    [END_SCENE]    = { 0x80, 0xb5, 0x00, 0xaf, 0xfb, 0xf7, 0x45, 0xff },
    [FILL_RECT]    = { 0x2d, 0xe9, 0xf0, 0x41, 0x82, 0xb0, 0x0d, 0x46 },
    [SET_STATE]    = { 0xf0, 0xb5, 0x83, 0xb0, 0x0e, 0x46, 0x02, 0xaf },
    [GET_STATE]    = { 0xb0, 0xb5, 0x82, 0xb0, 0x0d, 0x46, 0x02, 0xaf },
    [SET_MODE]     = { 0x80, 0xb5, 0x00, 0xaf, 0xc0, 0xf8, 0x48, 0x13 },
    [GET_MODE]     = { 0x80, 0xb5, 0x00, 0xaf, 0xd0, 0xf8, 0x48, 0x03 },
    [PUSH]         = { 0xd0, 0xf8, 0x48, 0x33, 0x5c, 0x22, 0x80, 0xb5 },
    [POP]          = { 0xd0, 0xf8, 0x48, 0x33, 0x5c, 0x22, 0x80, 0xb5 },
    [LOAD]         = { 0xd0, 0xf8, 0x48, 0x33, 0x5c, 0x22, 0x80, 0xb5 },
    [PAINT_ASK]    = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf },
    [PAINT_DONE]   = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf },
    [EV_CTOR]      = { 0xb0, 0xb5, 0x04, 0x46, 0x41, 0x60, 0x00, 0xaf },
    [EV_PUSH]      = { 0x2d, 0xe9, 0xf0, 0x41, 0x84, 0xb0, 0x04, 0x46 },
    [MODEL_RECORD] = { 0x90, 0xb5, 0x85, 0xb0, 0x00, 0xaf, 0x07, 0xf1 },
    [NEW]          = { 0x11, 0xc6, 0x8f, 0xe2, 0x6a, 0xca, 0x8c, 0xe2 },
    [THREAD]       = { 0x11, 0xc6, 0x8f, 0xe2, 0x68, 0xca, 0x8c, 0xe2 },
    [DETACH]       = { 0x11, 0xc6, 0x8f, 0xe2, 0x69, 0xca, 0x8c, 0xe2 },
    [LIST_CTOR]    = { 0x07, 0xc6, 0x8f, 0xe2, 0x88, 0xca, 0x8c, 0xe2 },
    [LIST_DTOR]    = { 0x07, 0xc6, 0x8f, 0xe2, 0x88, 0xca, 0x8c, 0xe2 },
    [MODEL_INFO]   = { 0x07, 0xc6, 0x8f, 0xe2, 0x87, 0xca, 0x8c, 0xe2 },
    [FIND_INT]     = { 0x80, 0xb5, 0x01, 0x22, 0x00, 0xaf, 0xbd, 0xe8 },
    [OUTPUT_TYPE]  = { 0x2d, 0xe9, 0xf0, 0x41, 0x00, 0xaf, 0x04, 0x46 },
    [IS_RECORDING] = { 0x80, 0xb5, 0x16, 0x22, 0x00, 0xaf, 0x03, 0x23 },
    [ZOOM_RATE]    = { 0x90, 0xb5, 0x87, 0xb0, 0x00, 0xaf, 0x00, 0x21 },
};

struct fl_state {
    uint8_t  cfg[CFG_N];       /* the loader writes the chosen options here */
    uint32_t magic;
    volatile uint32_t on, worker;          /* worker: 1 while the watch thread lives */
    volatile uint32_t lens_at, lens_was[2]; /* where the camera model keeps the lens (0 = no lens lines now), and what was there */
    uint32_t engine;           /* Sony's GraphicsEngine */
    uint32_t gate, gate_ms;    /* Open Gate's 3:2 window, and when that was last looked up */
    uint32_t lines;            /* log lines written */
    fg_in    seen;             /* what the bars were made for */
    uint32_t n;
    fg_bar   bar[FG_MAX];
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((struct fl_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct fl_state) <= 1536, "fl_state must fit --bss (build_frame_lab.py)");

#define CALL(i, type) ((type)(uintptr_t)fl_api[i])
static inline uint32_t rd32(uint32_t a) { return *(const volatile uint32_t *)(uintptr_t)a; }

/* ---------------- what the screen shows ---------------- */

/* One number out of Sony's UI models (the same five calls as in Sony's getters, viewUnified2 +0x3af960), 0 = not there. */
static int model_int(const char *model, uint32_t info, uint32_t what)
{
    uint32_t list[8];
    int v = 0;
    CALL(LIST_CTOR, void (*)(void *, uint32_t))(list, 0u);
    if (CALL(MODEL_INFO, int (*)(const char *, uint32_t, void *, void *))(model, info, list, (void *)0)) {
        const int *p = CALL(FIND_INT, const int *(*)(void *, uint32_t))(list, what);
        if (p) v = p[4];
    }
    CALL(LIST_DTOR, void (*)(void *))(list);
    return v;
}

/* Bytes in av-cam's memory (read only; PA = VA - 0x60000000), mapped for this one look. */
static int av_cam_has(uint32_t pa, const uint8_t *want, int n)
{
    long fd = cs_sc3(CS_NR_OPEN, (long)"/dev/mem", CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0;
    long m = cs_sc6(CS_NR_MMAP2, 0, 4096, 1 /* PROT_READ */, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    if (cs_is_err(m) || !m) return 0;
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)((uint32_t)m + (pa & 0xfffu));
    int same = 1;
    for (int i = 0; i < n; i++) if (p[i] != want[i]) same = 0;
    cs_sc3(CS_NR_MUNMAP, m, 4096, 0);
    return same;
}

/* Open Gate (another mod) can show its 3:2 video in Sony's 3:2 window instead of squeezed into 16:9. Its marks are the
 * ones Cinema HUD looks for: the sensor rows of its mode, the branch that picks the window, the branch that moves it up. */
static uint32_t gate_window(void)
{
    static const uint8_t ROW_A[4] = { 0x60, 0x0c, 0xd2, 0x0f }, ROW_B[4] = { 0x60, 0x0c, 0xb0, 0x0f };
    static const uint8_t WINDOW[12] = { 0x43, 0x68, 0x01, 0x2b, 0x05, 0xd0, 0x06, 0xd3, 0x02, 0x2b, 0x0e, 0xd1 };
    static const uint8_t TOP[12] = { 0x01, 0x2b, 0x12, 0xd0, 0x3a, 0xe0, 0x12, 0x21, 0x71, 0xf7, 0x06, 0xf3 };
    if (!av_cam_has(0x03e0d798u, ROW_A, 4) || !av_cam_has(0x03e0d7a0u, ROW_B, 4) || !av_cam_has(0x03d7b22au, WINDOW, 12)) return 0u;
    return av_cam_has(0x03a6e928u, TOP, 12) ? 2u : 1u;
}

/* Sony's status word (CmnForUseMultipleViewStatus, viewUnified2 +0xa85dd4) and two flags after it. */
#define ST_MENU       (1u << 1)
#define ST_PLAYBACK   (0xf0u | 1u << 29)
#define ST_MOVIE_MODE (1u << 11)
#define ST_MAGNIFIER  (1u << 28)      /* focus magnifier: the picture is enlarged */
#define ST_PLAYING    0x20u           /* byte: a video is playing */
#define ST_REVIEW     0x23u           /* byte: the photo just taken is on the screen */

/* The numbers of the lens in the camera model's own memory ("@M00B" is model 11), for the watch thread. 0 = not found. */
#define LENS_FOCAL 0x5da8u                 /* 0.1 mm */
#define LENS_WORDS 32u                     /* from there to the APS-C state */
static uint32_t lens_memory(void)
{
    uint32_t all = rd32(fl_api[MODELS]), list = all ? rd32(all + 0x18u) : 0u;
    uint32_t record = list ? CALL(MODEL_RECORD, uint32_t (*)(uint32_t, uint32_t))(list, 11u) : 0u;
    uint32_t camera = record ? rd32(record + 0x1cu) : 0u;
    return camera && rd32(camera) == fl_api[CAMERA_CLASS] ? camera + LENS_FOCAL : 0u;
}

/* Settings and state for fg_build(); out = OUT_N when no lines belong on the screen. */
static void look(struct fl_state *s, fg_in *in, int whole)
{
    static const uint32_t ANY_VIEW[3] = { 0, 0, 4 };                  /* CmnViewFocus; +8 = 4: ask the model for the shape */
    const volatile uint8_t *at = (const volatile uint8_t *)(uintptr_t)fl_api[SCREEN_STATE];
    uint32_t st = rd32(fl_api[SCREEN_STATE]);
    int pic = 0, v;
    for (uint32_t i = 0u; i < sizeof *in; i++) ((volatile uint8_t *)in)[i] = 0u;
    in->out = OUT_N;
    s->lens_at = 0u;
    if (st & (ST_MENU | ST_PLAYBACK | ST_MAGNIFIER) || at[ST_PLAYING] || at[ST_REVIEW]) return;
    if (!s->cfg[CFG_LENS] && !s->cfg[CFG_SHOW] && !s->cfg[CFG_GRID]) return;
    if (st & ST_MOVIE_MODE && CALL(IS_RECORDING, uint32_t (*)(uint32_t, uint32_t))(0u, 0u)) return;
    in->out = (uint8_t)CALL(OUTPUT_TYPE, int (*)(const void *, int *))(ANY_VIEW, &pic);
    in->pic = (uint8_t)pic;
    for (int i = 0; i < CFG_N; i++) in->cfg[i] = s->cfg[i];
    if (s->cfg[CFG_LENS]) {
        uint32_t a = lens_memory();
        if (a) {
            s->lens_was[0] = rd32(a);
            s->lens_was[1] = rd32(a + 4u * (LENS_WORDS - 1u));
        }
        s->lens_at = a;
    }
    v = model_int("@M00B", 0x8fu, 0x3ceu);                            /* NOTIFY_FOCAL_LENGTH: 0.1 mm */
    in->focal = v > 0 && v < 30000 ? (uint16_t)v : 0u;
    in->crop = model_int("@M00B", 0x94u, 0x3eeu) == 1;                /* APS-C size in force */
    v = CALL(ZOOM_RATE, int (*)(void))();                             /* percent; 0 = no digital zoom */
    in->zoom = v > 100 && v < 6400 ? (uint16_t)v : 100u;
    if (!(st & ST_MOVIE_MODE)) return;
    uint32_t now = cs_now_ms();
    if (whole || !s->gate_ms || now - s->gate_ms >= 1000u) {
        s->gate_ms = now | 1u;
        s->gate = gate_window();
    }
    in->gate = (uint8_t)s->gate;
}

/* ---------------- drawing ---------------- */

typedef struct { uint8_t r, g, b, a; } colour_t;
typedef struct { int16_t x, y, w, h; } rect_t;

#define IN_SCENE     0x404u        /* byte of the canvas, bit 0 */
#define STATE_BLEND  0u            /* blending on / off */
#define STATE_FACTOR 1u            /* how; 4 bits each, numbered as in the GPU: colour 0-7, alpha 16-23, target then source */
#define UNDER        0x00910091u   /* source x (1 - target alpha) + target */

/* The screen has 16 steps per colour and wants colours already multiplied by their alpha. */
static void mix_inks(const uint8_t *cfg, colour_t *ink)
{
    static const uint8_t RGB[6][3] = { { 255, 255, 255 }, { 255, 221, 0 }, { 255, 51, 34 }, { 51, 255, 51 }, { 0, 221, 255 }, { 0, 0, 0 } };
    static const uint8_t LINE[6] = { 5, 8, 11, 15, 15, 15 }, DIM[6] = { 0, 0, 4, 8, 11, 15 };
    const uint8_t *c = RGB[cfg[CFG_COLOUR] % 6u];
    uint32_t line = LINE[cfg[CFG_STRENGTH] % 6u], text = line < 12u ? 12u : line;
    uint8_t box = c[0] | c[1] | c[2] ? 0u : 102u;                     /* black numbers stand on a light box */
    ink[INK_TEXT] = (colour_t){ (uint8_t)(c[0] * text / 15u), (uint8_t)(c[1] * text / 15u), (uint8_t)(c[2] * text / 15u), (uint8_t)(text * 17u) };
    ink[INK_LINE] = (colour_t){ (uint8_t)(c[0] * line / 15u), (uint8_t)(c[1] * line / 15u), (uint8_t)(c[2] * line / 15u), (uint8_t)(line * 17u) };
    ink[INK_BOX] = (colour_t){ box, box, box, 102u };
    uint8_t edge = box ? (uint8_t)(line * 17u) : 0u;                  /* and black lines have light edges */
    ink[INK_EDGE] = (colour_t){ edge, edge, edge, (uint8_t)(line * 17u) };
    ink[INK_DIM] = (colour_t){ 0u, 0u, 0u, (uint8_t)(DIM[cfg[CFG_SHOW] % 6u] * 17u) };
}

/* A slanted line: the unit square laid along it. The matrix has its columns one after the other. */
static void lay_along(void *canvas, const fg_bar *b, float t)
{
    float dx = (b->w - b->x) / 16.f, dy = (b->h - b->y) / 16.f, len2 = dx * dx + dy * dy, len;
    if (len2 < 0.01f) len2 = 0.01f;
    __asm__("vsqrt.f32 %0, %1" : "=t"(len) : "t"(len2));
    float nx = -dy * t / len, ny = dx * t / len;
    const float m[16] = { dx, dy, 0.f, 0.f, nx, ny, 0.f, 0.f, 0.f, 0.f, 1.f, 0.f,
                          b->x / 16.f - nx / 2.f, b->y / 16.f - ny / 2.f, 0.f, 1.f };
    CALL(LOAD, void (*)(void *, const float *))(canvas, m);
}

static void paint(const struct fl_state *s, const fg_box *clip)
{
    static const rect_t UNIT = { 0, 0, 1, 1 };
    void (*set_scissor)(int, int, int, int) = CALL(SCISSOR, void (*)(int, int, int, int));
    void (*set_state)(void *, uint32_t, uint32_t) = CALL(SET_STATE, void (*)(void *, uint32_t, uint32_t));
    uint32_t (*get_state)(void *, uint32_t) = CALL(GET_STATE, uint32_t (*)(void *, uint32_t));
    void (*fill)(void *, const colour_t *, const rect_t *) = CALL(FILL_RECT, void (*)(void *, const colour_t *, const rect_t *));
    colour_t ink[INK_N];
    void *canvas = CALL(CANVAS, void *(*)(void))();
    if (!canvas || rd32((uint32_t)(uintptr_t)canvas) != fl_api[CANVAS_CLASS]) return;
    int in_scene = *((const volatile uint8_t *)canvas + IN_SCENE) & 1;
    mix_inks(s->seen.cfg, ink);
    set_scissor(clip->x0, clip->y0, clip->x1 - clip->x0, clip->y1 - clip->y0);
    if (!in_scene) CALL(BEGIN_SCENE, void (*)(const void *))((const void *)0);
    uint32_t blend = get_state(canvas, STATE_BLEND), factor = get_state(canvas, STATE_FACTOR);
    uint32_t mode = CALL(GET_MODE, uint32_t (*)(void *))(canvas);
    set_state(canvas, STATE_BLEND, 1u);
    set_state(canvas, STATE_FACTOR, UNDER);
    CALL(SET_MODE, void (*)(void *, uint32_t))(canvas, 0u);
    for (uint32_t i = 0u; i < s->n; i++) {
        const fg_bar *b = &s->bar[i];
        if (b->slanted) {
            fg_box box = { (b->x < b->w ? b->x : b->w) / 16 - 2, (b->y < b->h ? b->y : b->h) / 16 - 2,
                           (b->x > b->w ? b->x : b->w) / 16 + 3, (b->y > b->h ? b->y : b->h) / 16 + 3 };
            if (!fg_meet(&box, clip)) continue;
            CALL(PUSH, void (*)(void *))(canvas);
            lay_along(canvas, b, (s->seen.cfg[CFG_STRENGTH] == STRENGTH_THICK ? 2.f : 1.f) + (b->ink == INK_EDGE ? 2.f : 0.f));
            fill(canvas, &ink[b->ink], &UNIT);
            CALL(POP, void (*)(void *))(canvas);
        } else {
            fg_box box = { b->x, b->y, b->x + b->w, b->y + b->h };
            rect_t r = { b->x, b->y, b->w, b->h };
            if (fg_meet(&box, clip)) fill(canvas, &ink[b->ink], &r);
        }
    }
    CALL(SET_MODE, void (*)(void *, uint32_t))(canvas, mode);
    set_state(canvas, STATE_FACTOR, factor);                          /* this sends the bars to the GPU */
    set_state(canvas, STATE_BLEND, blend);
    if (!in_scene) CALL(END_SCENE, void (*)(void))();
    set_scissor(0, 0, 640, 480);
}

/* Have Sony repaint the whole screen, both buffers. While the counter is not 0 every pass of the UI loop repaints everything
 * and counts it down; the event (the one Sony posts before every key) wakes the loop. Shot Lab does the same. */
static void repaint(void)
{
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)fl_api[PAINT_COUNT];
    uint32_t manager = rd32(fl_api[EV_MANAGER]);
    if (*n < 2u) *n = 2u;
    void *ev = manager ? CALL(NEW, void *(*)(uint32_t))(0x10u) : (void *)0;
    if (!ev) return;
    CALL(EV_CTOR, void (*)(void *, uint32_t, uint32_t, uint32_t))(ev, 0x150701a0u, 4u, 1u);
    CALL(EV_PUSH, void (*)(uint32_t, void *, uint32_t))(manager, ev, 1u);
}

/* The watch thread. It reads through /proc/self/mem: a wrong address is an error there, not a crash. */
#define NR_PREAD64 180
#define NR_FUTEX   240
#define TIME_IS_UP (-110)                  /* ETIMEDOUT */
static void *fl_watch(void *arg)
{
    struct fl_state *s = S;
    const long nap[2] = { 0, 200000000L };
    uint32_t now[LENS_WORDS];
    long mem = cs_sc3(CS_NR_OPEN, (long)"/proc/self/mem", CS_O_RDONLY_CLOEXEC, 0);
    (void)arg;
    cs_log(FL_LOG, "fl_watch", (uint32_t)mem);
    while (s->on) {
        if (cs_sc6(NR_FUTEX, (long)&s->on, 0 /* sleep while it is */, 1, (long)nap, 0, 0) != TIME_IS_UP && s->on) cs_sleep_ms(50);
        uint32_t at = s->lens_at;
        if (!s->on || !at || cs_sc6(NR_PREAD64, mem, (long)now, (long)sizeof now, 0, (long)at, 0) != (long)sizeof now) continue;
        if (at == s->lens_at && (now[0] != s->lens_was[0] || now[LENS_WORDS - 1u] != s->lens_was[1])) repaint();
    }
    if (mem >= 0) cs_sc3(CS_NR_CLOSE, mem, 0, 0);
    __sync_synchronize();
    s->worker = 0u;
    return (void *)0;
}

/* After every repaint, on Sony's UI thread. */
__attribute__((used, visibility("hidden"))) void fl_draw(void)
{
    struct fl_state *s = S;
    if (s->magic != FL_MAGIC || !s->on) return;
    const volatile int16_t *c = (const volatile int16_t *)(uintptr_t)(s->engine + 0x210u);
    fg_box clip = { c[0], c[1], c[2], c[3] };                         /* left, top, right, bottom */
    int whole = clip.x0 <= 0 && clip.y0 <= 0 && clip.x1 >= 640 && clip.y1 >= 480, same = 1;
    fg_in now;
    look(s, &now, whole);
    for (uint32_t i = 0u; i < sizeof now; i++) if (((const uint8_t *)&now)[i] != ((const uint8_t *)&s->seen)[i]) same = 0;
    if (!same) {
        s->seen = now;
        s->n = (uint32_t)fg_build(&now, s->bar);
        if (s->lines++ < LOG_MAX) {
            cs_log(FL_LOG, "fl_view", (uint32_t)now.out << 28 | (uint32_t)(now.pic & 15u) << 24 | (uint32_t)now.crop << 20 | (uint32_t)now.gate << 16 | now.focal);
            cs_log(FL_LOG, "fl_bars", (uint32_t)now.zoom << 16 | s->n);
        }
        repaint();                                                    /* Sony draws into two buffers: this one and the other */
    }
    if (s->n && clip.x1 > clip.x0 && clip.y1 > clip.y0) paint(s, &clip);
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */

/* Is function i the one of firmware 4.04? */
static int known(uint32_t i)
{
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(fl_api[i] & ~1u);
    uint32_t k = 0u;
    while (k < 8u && p[k] == STOCK[i][k]) k++;
    /* Recipe Lab listens in at this one while it is ON: then the loader's jump (ldr pc, [pc, #4]; nop; nop) stands in front. */
    return k == 8u || (i == EV_PUSH && rd32((uint32_t)(uintptr_t)p) == 0xf004f8dfu && rd32((uint32_t)(uintptr_t)p + 4u) == 0xbf00bf00u);
}

/* The canvas has the class whose functions are called here. No canvas yet is fine: paint() looks again every time. */
static int canvas_known(void)
{
    uint32_t canvas = (uint32_t)(uintptr_t)CALL(CANVAS, void *(*)(void))();
    return !canvas || rd32(canvas) == fl_api[CANVAS_CLASS];
}

static uint32_t cfg_word(int from) { const uint8_t *c = &S->cfg[from]; return (uint32_t)c[0] << 12 | (uint32_t)c[1] << 8 | (uint32_t)c[2] << 4 | c[3]; }

__attribute__((used)) void fl_run(int on, uint32_t record)
{
    struct fl_state *s = S;
    if (!on) {
        if (s->magic != FL_MAGIC) return;
        s->on = 0u;
        __sync_synchronize();
        cs_sc6(NR_FUTEX, (long)&s->on, 1 /* wake */, 1, 0, 0, 0);
        for (int i = 0; i < 200 && s->worker; i++) cs_sleep_ms(10);   /* the thread must be gone before the code may go */
        lab_hub_unregister((uint8_t *)(uintptr_t)s->engine, LAB_SLOT_FRAME);   /* sleeps 20 ms more */
        s->magic = 0u;
        repaint();
        cs_log(FL_LOG, s->worker ? "fl_off_busy" : "fl_off", s->lines);
        return;
    }
    uint32_t bad = FUNCTIONS, thread = 0u;
    s->magic = 0u;
    for (uint32_t i = FUNCTIONS; i-- > 0u;) if (!known(i)) bad = i;
    uint8_t *engine = bad == FUNCTIONS ? CALL(GE_INSTANCE, uint8_t *(*)(void))() : (uint8_t *)0;
    for (uint32_t i = 0u; i < sizeof s->seen; i++) ((volatile uint8_t *)&s->seen)[i] = 0u;
    s->seen.out = OUT_N;
    s->n = s->lines = s->gate = s->gate_ms = s->lens_at = 0u;
    s->engine = (uint32_t)(uintptr_t)engine;
    s->on = 1u;
    __sync_synchronize();
    s->magic = FL_MAGIC;
    __sync_synchronize();
    if (engine && !canvas_known()) { engine = (uint8_t *)0; bad = FUNCTIONS + 1u; }
    if (!engine || !lab_hub_register(engine, LAB_SLOT_FRAME, (uint32_t)(uintptr_t)&fl_draw)) {
        s->magic = s->on = 0u;
        cs_log(FL_LOG, "fl_refused", bad);                            /* which function; FUNCTIONS = no place to draw from, +1 = unknown canvas */
        mod_show_err(record, "Frame Lab", (uint32_t)(uintptr_t)&fl_run);
        return;
    }
    s->worker = 1u;
    if (CALL(THREAD, int (*)(uint32_t *, const void *, void *(*)(void *), void *))(&thread, (const void *)0, fl_watch, (void *)0)) s->worker = 0u;
    else CALL(DETACH, int (*)(uint32_t))(thread);
    cs_log(FL_LOG, s->worker ? "fl_on" : "fl_on_nothread", cfg_word(CFG_LENS) << 16 | cfg_word(CFG_TURN));
}

/* SMOD v2 entry point for ON and OFF: r0 = on, r4 = the loader's record of this mod (mod_shown.h). */
__attribute__((naked, used)) void fl_life(void)
{
    __asm__ volatile("mov r1, r4\n\tb.w fl_run");
}

/* An option was changed while ON. The next repaint sees it; the menu is on the screen until then. */
__attribute__((used)) void fl_cfg(int reason)
{
    if (S->magic == FL_MAGIC) cs_log(FL_LOG, "fl_cfg", cfg_word(CFG_LENS) << 16 | cfg_word(CFG_TURN));
    (void)reason;
}
