/* focus_lab.c - Focus Lab for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only, no hooks.
 *
 * What it does
 *   - shows the focus distance, the near and far limit of sharpness and the hyperfocal distance over the live picture;
 *   - one button drives the lens to infinity or to the hyperfocal distance and holds it there in MF; the same button gives
 *     your AF mode back;
 *   - a second button moves focus by single steps (stars).
 *
 * How it works
 *   fl_worker     one thread while the mod is ON. It polls, and hooks nothing: Sony's own table of every button's state
 *                 (InfraInput, the one GetEventStatus reads, libObj +0x8842ac), Sony's word for "which view is open"
 *                 (CmnForUseMultipleViewStatus, viewUnified2) and, read only, a few variables of the camera core. Focus moves
 *                 with Sony's own command 0x650a, a bounded number of steps, each one checked against the lens position.
 *                 Sony refuses those steps in every AF mode, so the mod sets MF first (0x7564) and your AF mode afterwards.
 *   fl_draw       runs on Sony's UI thread at the end of every redraw (shared hub, cinema_common/lab_hub.h, place 1). It reads
 *                 aperture, focal length and focus mode from Sony's model and draws one box. Nothing is asked for and nothing
 *                 is repainted unless a shown value changed.
 *
 * The distance is the lens's own: the number behind Sony's focus bar, which Sony shows in MF only (av-cam VA 0x64307d60, mm,
 * -1 = infinity, with a "valid" byte at +5). The mod reads it in AF too.
 *
 * Log: /tmp_bt/mods/focus_lab.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/lab_hub.h"
#include "../mod_common/mod_shown.h"

#define FL_LOG   "/tmp_bt/mods/focus_lab.log"
#define FL_MAGIC 0x31424c46u   /* "FLB1" */

/* ---------------- settings (MODS menu, written by the loader to __smod_bss + 0) ---------------- */
enum { CFG_SHOW, CFG_UNITS, CFG_SHARP, CFG_PLACE, CFG_GO, CFG_TARGET, CFG_STEP, CFG_SIZE, CFG_N };
enum { SHOW_ALWAYS, SHOW_HALF, SHOW_CHANGE, SHOW_OFF };
/* Circle of confusion in micrometres: full frame, then APS-C (Super 35). Pixel = two pixels of this sensor, in both. */
static const uint8_t COC_UM[2][3] = { { 30, 20, 12 }, { 20, 13, 12 } };
static const int16_t BOX_Y[3] = { 341, 404, 84 };   /* free of Shot Lab's line (372) and Sony's sound levels (up to 338) */

/* ---------------- buttons: Sony's id, press = +2, release = +1; here only the state is read ---------------- */
enum { K_C1, K_C1B, K_C2, K_C3, K_TRASH, K_S1, K_S2, K_POWER, K_N };
static const uint32_t KEY_ID[K_N] = { 0x150102e0u, 0x150103a0u, 0x150103b0u, 0x150103e0u, 0x15010100u,
                                      0x15010020u, 0x15010030u, 0x15010010u };
#define BIT(k) (1u << (k))
static const uint8_t BUTTON[5] = { 0, BIT(K_C1) | BIT(K_C1B), BIT(K_C2), BIT(K_C3), BIT(K_TRASH) };   /* options Off..Trash */
#define SHUTTER (BIT(K_S1) | BIT(K_S2))

/* ---------------- firmware (focus_lab_trampoline.S; moved to the live library bases by the loader) ---------------- */
enum { A_EV_CTOR, A_EV_PUSH, A_EV_MGR, A_NEW, A_OBJ_HANDLE, A_MSG_CTOR, A_MSG_CTOR0, A_MSG_DTOR, A_MSG_ADD, A_MSG_RELAY,
       A_PINT_CTOR, A_PINT_DTOR, A_PUINT_CTOR, A_PUINT_DTOR, A_SEND_SYNC, A_SEND_ASYNC, A_PTHREAD_CREATE, A_PTHREAD_DETACH,
       A_GE_INST, A_POSTRENDER, A_CANVAS, A_SCISSOR, A_BEGIN, A_END, A_FILLRECT, A_PAINT_ASK, A_PAINT_DONE, A_PAINT_N,
       A_INH_INFO, A_MSG_GET, A_MSG_GET_T, A_BOOL_GET, A_ARRAY_GET, A_KEY_LOOKUP, A_INPUT };
extern const uint32_t fl_api[] __attribute__((visibility("hidden")));
enum { V_LIST_CTOR, V_LIST_DTOR, V_MODEL, V_FIND_INT, V_FIND_BOOL, V_APSC, V_MENU_OPEN, V_VIEW_SLOT };
extern const uint32_t fl_vu_api[] __attribute__((visibility("hidden")));

#define EV_REPAINT      0x150701a0u   /* Sony's "a key follows" notice: nothing acts on it, but it wakes the UI loop */

/* camera object messages (libObj ActionExeFocusDrive 0x49f12c, prv_ActionSetFocusMode 0x4a57f0) */
#define OBJ_CAMERA      8u
#define MSG_CAT         0x3100u
#define MSG_FOCUS_DRIVE 0x650au
#define P_DRIVE_DIR     0x95deu
#define P_DRIVE_SIZE    0x95ddu
#define V_DRIVE_MINUS   0x135         /* the lens position falls or rises: 0x136 = farther in the core's code, and checked */
#define MSG_FOCUS_MODE  0x7564u
#define P_FOCUS_MODE    0x95dfu
#define V_FOCUS_MF      0x137
static const uint16_t AF_KIND[9] = { 0, 0x138, 0x139, 0x13a, 0x13b, 0x13c, 0x13d, 0x408, 0xb47 };  /* 0x468900 */
#define RC_INHIBITED    0xa000
#define INH_FOCUS_DRIVE 0x346u        /* Sony's rule table: off in every AF mode, and with the lens's own switch on MF */
#define CND_LENS_ON_MF  0x913u
#define INH_WORDS       193
#define NONE            (~0u)

/* How far one step of size 1..7 moves the lens: coef * lens unit / 1024 (av-cam's table, VA 0x6430e9f0). */
static const uint16_t STEP_COEF[8] = { 36, 96, 256, 675, 1783, 4702, 12413, 32768 };
#define MAX_STEPS       80u           /* one press of the button never sends more than this ... */
#define MAX_MOVE_MS     12000u        /* ... or goes on for longer than this */

/* Sony's UI model "@M00B": information number, value number (the getters of viewUnified2 ask the same way) */
#define I_FOCUS         0x0eu         /* 0x126 now, 0x125 as set (1 = MF, 2 = AF), 0x128 kind of AF 1..8 */
#define I_FNO           0x34u         /* bool 0x27e valid, int 0x1b5 F-number x 100 */
#define I_FOCAL         0x8fu         /* 0x3ce / 0x3cf mm: Sony sends tenths of a millimetre and 10 (libObj +0x4cbf46) */
#define I_DIST          0x04u         /* 0x10a mm, bool 0x1a1 infinity: only filled in MF */
#define I_LENS          0x73u         /* 0x30c = 1: Sony shows no distance for this lens */

/* Sony's view status word: what lies on top of the live view. */
#define VIEW_HIDES (0x00000002u /* a menu */ | 0x200000f0u /* playback */ | 0x00004000u /* a warning */ | \
                    0x08000000u /* Fn */ | 0x00800000u /* Quick Navi */ | 0x00100000u /* card repair */ | 0x00400000u)
#define VIEW_DEDICATED 0x11u          /* byte next to that word: a page of its own (Drive Mode ...) is open */
#define VIEW_PLAYING   0x20u          /* a video plays (Sony: getMoviePlaybackStatus) */
#define VIEW_REVIEW    0x23u          /* the photo just taken is shown (Sony: getAutoReviewStatus); no bit of the word is set then */

/* av-cam's variables, read only (PA = VA - 0x60000000) */
#define PG_LENS         0x0430e000u   /* the lens's last report: */
#define L_POS           0xa18u        /*   u16 position 0..0x7fff, falls towards infinity */
#define L_FOCAL         0xa1cu        /*   u16 changes with the zoom */
#define L_CODE          0xa24u        /*   u16 distance code */
#define L_UNIT          0xa34u        /*   u16 step unit */
#define L_NEAR          0xa44u        /*   u32 position at the close end */
#define L_FAR           0xa48u        /*   u32 position at infinity (the smaller number) */
#define PG_STATUS       0x04307000u
#define T_DIST          0xd60u        /*   s32 mm, -1 = infinity */
#define T_FLAG          0xd64u
#define T_VALID         0xd65u
#define PG_PATH         0x04339000u
#define T_PATH          0xe28u        /*   camera path: 2 photo live view, 8 movie standby, 9 recording */
#define PG_REC          0x04312000u
#define T_REC           0x2adu        /*   Sony's b1_Movie_Rec */
#define PG_CODE         0x03869000u   /* the code that writes the distance: proof that this is the 4.04 core */
#define CODE_AT         0x99cu
static const uint8_t FP_CORE[24] = { 0xc4, 0xf8, 0x98, 0x00, 0x1b, 0x78, 0xc4, 0xf8, 0xa0, 0x00, 0x84, 0xf8,
                                     0x9d, 0x30, 0x6b, 0x6b, 0xc4, 0xf8, 0xb0, 0x30, 0xab, 0x6b, 0xc4, 0xf8 };

#define INF_MM          1000000.0f    /* Sony calls more than 999,999 mm infinity */
#define MSG_MS          4000u
#define STAY_MS         3000u         /* "Half press" and "When it changes": how long the box stays */

/* What the box shows. kind: 0 nothing, 1 numbers, 2 a message (in c); edge: 1 = the orange one of a hold or a move. */
struct box { char a[12], b[16], c[36]; uint32_t kind; int16_t x, y, w, edge; };

struct fl_state {
    uint8_t  cfg[8];           /* the loader writes the chosen option indices here */
    uint32_t magic;
    uint32_t on;
    uint32_t worker;           /* 1 while the thread lives */
    uint32_t worker_tp;
    uint32_t pg_lens, pg_status, pg_path, pg_rec;
    uint32_t relay;
    uint32_t gfxeng, paint_ok, model_ok;
    uint32_t view_word;        /* address of Sony's view status word */
    uint32_t rec[8];           /* addresses of the button records, 0 = not found (KEY_ID) */
    uint32_t keys_ms;
    /* what a look at the camera gave (worker) */
    uint32_t down;             /* buttons held right now */
    uint32_t front_ms;         /* when something was last on top of the live view */
    uint32_t go_was, go_edge;  /* Go button: held at the last look / pressed since it was last asked for */
    uint32_t off;              /* the power switch stands on OFF */
    /* Sony's model (UI thread) */
    uint32_t ask;              /* 1 = read it now */
    uint32_t answers, slow_ms;
    uint32_t fm_act, fm_set, fm_kind;
    uint32_t fno, focal, apsc, no_dist, ui_mm;
    /* holding focus */
    uint32_t locked;           /* AF mode to give back (value of P_FOCUS_MODE), 0 = nothing owed */
    uint32_t held;             /* 1 = the mod holds focus in MF until the button is pressed again */
    uint32_t took_af;          /* answers in a row that say you have set AF yourself */
    uint32_t moving, stop, steps, go_ms;
    uint32_t flip;             /* 1 = this lens turned out to move the other way round */
    int32_t  net;              /* single steps since the last move: + closer, - farther */
    uint32_t err;
    /* the box */
    uint32_t half_ms, val_ms, val_key;
    uint32_t msg_ver, msg_end;
    uint32_t painted, paint_left, paint_ms;
    uint32_t turn;             /* which one is drawn */
    uint32_t was_clear;        /* nothing lay over the live view at the last look */
    uint32_t draws, repaints, cost_us;
    uint32_t snaps;
    char     msg[36];
    struct box shown[2];       /* the thread writes one while the UI thread draws the other */
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct fl_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct fl_state) <= 512, "fl_state must fit --bss 512 (build_focus_lab.py)");

static inline uint32_t rd32(uint32_t a) { return *(const volatile uint32_t *)(uintptr_t)a; }
static inline uint32_t rd16(uint32_t a) { return *(const volatile uint16_t *)(uintptr_t)a; }
static inline uint32_t rd8(uint32_t a) { return *(const volatile uint8_t *)(uintptr_t)a; }
static inline uint32_t my_tp(void) { uint32_t r; __asm__ volatile("mrc p15, 0, %0, c13, c0, 3" : "=r"(r)); return r; }
static inline float root(float x) { float r; __asm__("vsqrt.f32 %0, %1" : "=t"(r) : "t"(x)); return r; }

static uint32_t now_us(void)
{
    long ts[2] = { 0, 0 };
    cs_sc3(CS_NR_CLOCKGET, 1, (long)ts, 0);
    return (uint32_t)ts[0] * 1000000u + (uint32_t)(ts[1] / 1000L);
}

/* ---------------- numbers ---------------- */

/* Distance to the subject from the sensor, in mm: 0 = not known, INF_MM = infinity. */
static float distance(void)
{
    volatile struct fl_state *s = S;
    if (s->no_dist) return 0.0f;
    if (s->pg_status && rd8(s->pg_status + T_VALID)) {
        int32_t mm = (int32_t)rd32(s->pg_status + T_DIST);
        if (mm < 0 || mm > 999999) return INF_MM;
        if (mm) return (float)mm;
    }
    if (s->fm_act == 1u && s->ui_mm) return s->ui_mm > 999999u ? INF_MM : (float)s->ui_mm;
    return 0.0f;
}

/* Hyperfocal distance from the sensor, 0 = aperture or focal length not known. */
static float hyperfocal(void)
{
    volatile struct fl_state *s = S;
    float f = (float)s->focal * 0.1f, n = (float)s->fno * 0.01f;
    float c = (float)COC_UM[s->apsc != 0u][s->cfg[CFG_SHARP] % 3u] * 0.001f;
    return s->focal && s->fno ? f * f / (n * c) + 2.0f * f : 0.0f;
}

/* Near and far limit of sharpness for focus at d (all measured from the sensor). h = hyperfocal(). */
static void limits(float d, float h, float *near, float *far)
{
    float f = (float)S->focal * 0.1f, hl = h - f;                           /* the lens formulas count from the lens */
    if (d >= INF_MM) { *near = hl; *far = INF_MM; return; }
    float q = d * d - 4.0f * f * d;
    float s = q > 0.0f ? 0.5f * (d + root(q)) : 2.0f * f, back = d - s;
    *near = s * (hl - f) / (hl + s - 2.0f * f) + back;
    *far = s < hl ? s * (hl - f) / (hl - s) + back : INF_MM;
    if (*far > INF_MM) *far = INF_MM;
}

/* ---------------- text ---------------- */

#define SIGN_INF 1                                                   /* the infinity sign in our strings */

static char *str(char *o, const char *t) { while (*t) *o++ = *t++; return o; }

static char *num(char *o, float v, int dec)
{
    char d[12];
    int k = 0;
    uint32_t n = (uint32_t)(v * (dec == 2 ? 100.0f : dec ? 10.0f : 1.0f) + 0.5f);
    do { d[k++] = (char)('0' + n % 10u); n /= 10u; } while ((n || k <= dec) && k < 11);
    while (k) { if (k == dec) *o++ = '.'; *o++ = d[--k]; }
    return o;
}

static char *dist_text(char *o, float mm, int unit)
{
    int feet = S->cfg[CFG_UNITS] == 1u;
    if (mm >= INF_MM) { *o++ = SIGN_INF; return o; }
    float v = feet ? mm * (1.0f / 304.8f) : mm * 0.001f;
    o = num(o, v, v < 9.995f ? 2 : v < 99.95f ? 1 : 0);
    return unit ? str(o, feet ? " FT" : " M") : o;
}

/* The numbers, from what is known right now. Used by both threads: the same values give the same text. */
static __attribute__((noinline)) void numbers(struct box *t)
{
    float d = distance(), h = hyperfocal();
    char *a = t->a, *b = t->b, *c = t->c;
    if (d > 0.0f) a = dist_text(a, d, 1);
    if (d > 0.0f && h > 0.0f) {
        float n, f;
        limits(d, h, &n, &f);
        float deep = f - n;
        if (f < INF_MM && deep < 100.0f) {                           /* close up both would read the same */
            int feet = S->cfg[CFG_UNITS] == 1u;
            float v = feet ? deep * (1.0f / 25.4f) : deep;
            b = str(num(str(b, "DEPTH "), v, feet ? (v < 0.995f ? 2 : 1) : v < 9.95f), feet ? " IN" : " MM");
        } else {
            b = dist_text(str(dist_text(b, n, 0), " - "), f, 0);
        }
    }
    if (h > 0.0f) c = dist_text(str(c, "HYPER "), h, d <= 0.0f);
    *a = *b = *c = 0;
    t->kind = t->a[0] || t->c[0];
}

static uint32_t text_key(const struct box *t)
{
    uint32_t h = 0x811c9dc5u ^ t->kind;
    const char *p[3] = { t->a, t->b, t->c };
    for (int i = 0; i < 3; i++) {
        for (const char *q = p[i]; *q; q++) h = (h ^ (uint8_t)*q) * 16777619u;
        h = (h ^ 0x100u) * 16777619u;
    }
    return h | 1u;
}

/* What the box has to show now. */
static void compose(struct box *t)
{
    volatile struct fl_state *s = S;
    uint32_t now = cs_now_ms(), show = s->cfg[CFG_SHOW], ver = s->msg_ver;
    t->a[0] = t->b[0] = t->c[0] = 0;
    t->kind = 0u;
    if (!(ver & 1u) && s->msg[0] && (int32_t)(s->msg_end - now) > 0) {
        int i = 0;
        for (; i < 35 && s->msg[i]; i++) t->c[i] = s->msg[i];
        t->c[i] = 0;
        t->kind = 2u;
        return;
    }
    if (s->held || show == SHOW_ALWAYS || (show == SHOW_HALF && now - s->half_ms < STAY_MS) ||
        (show == SHOW_CHANGE && now - s->val_ms < STAY_MS))
        numbers(t);
}

static void say_n(uint32_t n, const char *text, uint32_t code, uint32_t ms)
{
    volatile struct fl_state *s = S;
    char t[48], *o = t;
    if (n != NONE) { o = num(o, (float)n, 0); *o++ = ' '; }
    o = str(o, text);
    if (code != NONE) o = num(o, (float)code, 0);
    *o = 0;
    s->msg_ver++;
    __sync_synchronize();
    for (int i = 0; i < 36; i++) s->msg[i] = i < 35 && &t[i] < o ? t[i] : 0;
    s->msg_end = cs_now_ms() + ms;
    __sync_synchronize();
    s->msg_ver++;
}

static void say(const char *text) { say_n(NONE, text, NONE, MSG_MS); }

/* ---------------- worker: looking ---------------- */

/* A line of decimal numbers in the log. */
static void log_nums(const char *tag, const int32_t *v, int n)
{
    char b[160];
    int k = 0;
    while (*tag && k < 20) b[k++] = *tag++;
    for (int i = 0; i < n && k < 145; i++) {
        char d[12];
        int m = 0;
        uint32_t u = v[i] < 0 ? 0u - (uint32_t)v[i] : (uint32_t)v[i];
        b[k++] = ' ';
        if (v[i] < 0) b[k++] = '-';
        do { d[m++] = (char)('0' + u % 10u); u /= 10u; } while (u);
        while (m) b[k++] = d[--m];
    }
    b[k++] = '\n';
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)FL_LOG, CS_O_LOGAPPEND, 0644);
    if (fd < 0) return;
    cs_sc3(CS_NR_WRITE, fd, (long)b, k);
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
}

static uint32_t lens16(uint32_t at) { return S->pg_lens ? rd16(S->pg_lens + at) : 0u; }
static uint32_t lens32(uint32_t at) { return S->pg_lens ? rd32(S->pg_lens + at) : 0u; }
static int32_t lens_pos(void) { return (int32_t)lens16(L_POS); }
static uint32_t view_now(void) { return S->view_word ? rd32(S->view_word) : 0u; }
static uint32_t path_now(void) { return S->pg_path ? rd32(S->pg_path + T_PATH) : 0u; }

/* Everything a wrong distance could be explained with; the README says how to read it. */
static void snap(const char *tag)
{
    volatile struct fl_state *s = S;
    if (s->snaps++ >= 80u) return;
    int32_t v[16] = { lens_pos(), (int32_t)lens16(L_UNIT), (int32_t)lens32(L_NEAR), (int32_t)lens32(L_FAR), (int32_t)lens16(L_CODE),
                      s->pg_status ? (int32_t)rd32(s->pg_status + T_DIST) : 0, s->pg_status ? (int32_t)rd8(s->pg_status + T_VALID) : 0,
                      s->pg_status ? (int32_t)rd8(s->pg_status + T_FLAG) : 0, (int32_t)s->ui_mm, (int32_t)s->no_dist,
                      (int32_t)s->fno, (int32_t)s->focal, (int32_t)s->apsc,
                      (int32_t)(s->fm_act * 100u + s->fm_set * 10u + s->fm_kind), (int32_t)view_now(), (int32_t)path_now() };
    log_nums(tag, v, 16);
}

/* 1 = these bytes are there (asks the kernel, reads nothing). */
static int mapped(uint32_t p, uint32_t len)
{
    uint32_t page = p & ~0xfffu;
    return p >= 0x10000u && !(p & 3u) && p + len > p && msh_msync(page, p + len - page) == 0;
}

/* Sony's button table: instance -> list of listeners -> the one of kind 3 -> records of 0x44 bytes, id at +4, state at
 * +0x14 (1 = down). The way InfraInput::GetEventStatus walks it. */
static void find_keys(void)
{
    volatile struct fl_state *s = S;
    uint32_t in = rd32(fl_api[A_INPUT]), n;
    if (!mapped(in, 0xa0u)) return;
    n = rd32(in + 0x9cu);
    for (int hop = 0; hop < 16 && mapped(n, 0x30u); hop++, n = rd32(n)) {
        if (rd32(n + 0x14u) != 3u) continue;
        uint32_t count = rd32(n + 0x28u), r = rd32(n + 0x2cu);
        if (!count || count > 1024u || !mapped(r, count * 0x44u)) return;
        for (int k = 0; k < K_N; k++) {
            uint32_t a = r, i = 0u;
            while (i < count && rd32(a + 4u) != KEY_ID[k]) { i++; a += 0x44u; }
            s->rec[k] = i < count ? a : 0u;
        }
        return;
    }
}

/* Nothing on top of the live view? */
static int front(void)
{
    uint32_t w = S->view_word;
    return w && !(rd32(w) & VIEW_HIDES) && !rd8(w + VIEW_DEDICATED) && !rd8(w + VIEW_PLAYING) && !rd8(w + VIEW_REVIEW);
}

static void look(void)
{
    volatile struct fl_state *s = S;
    uint32_t now = cs_now_ms(), down = 0u, lost = 0u;
    for (int k = 0; k < K_N; k++) {
        uint32_t r = s->rec[k];
        if (!r || rd32(r + 4u) != KEY_ID[k]) lost = 1u;
        else if (rd32(r + 0x14u) == 1u) down |= BIT(k);
    }
    if (lost && now - s->keys_ms > 2000u) { s->keys_ms = now; find_keys(); }
    s->down = down;
    if (!front()) s->front_ms = now;
    uint32_t go = (down & BUTTON[s->cfg[CFG_GO] % 5u]) != 0u;
    if (go && !s->go_was && now - s->front_ms >= 200u) s->go_edge = 1u;
    s->go_was = go;
    if (down & BIT(K_S1)) s->half_ms = now;
}

/* ---------------- worker: the screen ---------------- */

static void post_event(uint32_t id)
{
    uint32_t mgr = rd32(fl_api[A_EV_MGR]);
    void *ev = mgr ? ((void *(*)(uint32_t))(uintptr_t)fl_api[A_NEW])(0x10u) : (void *)0;
    if (!ev) return;
    ((void (*)(void *, uint32_t, uint32_t, uint32_t))(uintptr_t)fl_api[A_EV_CTOR])(ev, id, 4u, 1u);
    ((void (*)(uint32_t, void *, uint32_t))(uintptr_t)fl_api[A_EV_PUSH])(mgr, ev, 1u);
}

/* Have Sony repaint the whole screen, both buffers: its own counter "full repaints to do", then something that wakes the
 * UI loop (Shot Lab does the same). */
static void repaint(void)
{
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)fl_api[A_PAINT_N];
    if (!S->paint_ok) return;
    if (*n < 2u) *n = 2u;
    S->repaints++;
    post_event(EV_REPAINT);
}

static void lay(struct box *t);

/* Keep the screen right: ask for a repaint when what the box shows has changed, and once more 0.2 s later in case the UI
 * thread touched the counter in the same moment. At most 6 a second while focus runs. */
static void paint(void)
{
    volatile struct fl_state *s = S;
    struct box t;
    uint32_t now = cs_now_ms(), key;
    int clear = front();
    if (clear) {
        numbers(&t);
        key = text_key(&t);
        if (key != s->val_key) { s->val_key = key; s->val_ms = now; }
        if (!s->was_clear) s->paint_left = 1u;                       /* Sony may have painted a moment too early for us */
    }
    s->was_clear = (uint32_t)clear;
    compose(&t);
    lay(&t);
    key = t.kind ? (text_key(&t) ^ (uint32_t)t.x << 21 ^ (uint32_t)t.y << 11 ^ (uint32_t)t.edge << 10) | 1u : 0u;
    if (key != s->painted) {
        if (now - s->paint_ms < 150u) return;
        volatile uint32_t *to = (volatile uint32_t *)&s->shown[~s->turn & 1u];
        for (uint32_t i = 0u; i < sizeof(t) / 4u; i++) to[i] = ((const uint32_t *)&t)[i];
        __sync_synchronize();
        s->turn ^= 1u;
        s->painted = key;
        s->paint_left = 2u;
    } else if (!s->paint_left || now - s->paint_ms < 200u) return;
    s->paint_left--;
    s->paint_ms = now;
    if (clear) repaint();
}

/* Sleep in short slices while focus moves; 0 = stop now. The shutter button, the Go button, a menu, playback, the power
 * switch and OFF all stop a move. */
static int nap(uint32_t ms)
{
    volatile struct fl_state *s = S;
    uint32_t t0 = cs_now_ms();
    for (;;) {
        look();
        if (!s->on || (s->down & (SHUTTER | BIT(K_POWER))) || s->go_edge || !front()) s->stop = 1u;
        paint();
        if (s->stop) return 0;
        uint32_t gone = cs_now_ms() - t0;
        if (gone >= ms) return 1;
        cs_sleep_ms(ms - gone > 15u ? 15 : (long)(ms - gone));
    }
}

/* Have the UI thread read Sony's model (fl_draw). 0 = no answer. */
static int ask_ui(void)
{
    volatile struct fl_state *s = S;
    uint32_t seen = s->answers;
    if (!s->model_ok || !s->gfxeng || !s->paint_ok) return 0;
    s->ask = 1u;
    for (int i = 0; i < 80 && s->on; i++) {
        if (i % 20 == 0) repaint();
        cs_sleep_ms(10);
        if (s->answers != seen && !s->ask) return 1;
    }
    s->ask = 0u;
    return 0;
}

/* ---------------- worker: commands ---------------- */

struct par { uint32_t id; int32_t v; };

/* One command with int values to the camera object, in the form Sony's own senders use. */
static int cam_send(uint32_t msg, const struct par *p, int n, int sync)
{
    typedef void (*ctor2_t)(void *, uint32_t, uint32_t);
    typedef void (*ctor1_t)(void *, uint32_t);
    typedef void (*fn1_t)(void *);
    typedef void (*add_t)(void *, uint32_t, const void *);
    uint32_t cmd[4], reply[4], par[4];
    void *obj = ((void *(*)(uint32_t))(uintptr_t)fl_api[A_OBJ_HANDLE])(OBJ_CAMERA);
    if (!obj) return -1;
    ((ctor2_t)(uintptr_t)fl_api[A_MSG_CTOR])(cmd, MSG_CAT, msg);
    if (sync) ((fn1_t)(uintptr_t)fl_api[A_MSG_CTOR0])(reply);
    ((ctor1_t)(uintptr_t)fl_api[A_PUINT_CTOR])(par, ++S->relay);
    ((add_t)(uintptr_t)fl_api[A_MSG_RELAY])(cmd, 1u, par);
    ((fn1_t)(uintptr_t)fl_api[A_PUINT_DTOR])(par);
    for (int i = 0; i < n; i++) {
        ((ctor1_t)(uintptr_t)fl_api[A_PINT_CTOR])(par, (uint32_t)p[i].v);
        ((add_t)(uintptr_t)fl_api[A_MSG_ADD])(cmd, p[i].id, par);
        ((fn1_t)(uintptr_t)fl_api[A_PINT_DTOR])(par);
    }
    int rc = sync ? ((int (*)(void *, void *, void *))(uintptr_t)fl_api[A_SEND_SYNC])(obj, cmd, reply)
                  : ((int (*)(void *, void *))(uintptr_t)fl_api[A_SEND_ASYNC])(obj, cmd);
    if (sync) ((fn1_t)(uintptr_t)fl_api[A_MSG_DTOR])(reply);
    ((fn1_t)(uintptr_t)fl_api[A_MSG_DTOR])(cmd);
    return rc;
}

static int set_focus_mode(uint32_t mode)
{
    struct par p = { P_FOCUS_MODE, (int32_t)mode };
    int rc = cam_send(MSG_FOCUS_MODE, &p, 1, 0);
    cs_log(FL_LOG, "fl_mode", (mode << 16) | ((uint32_t)rc & 0xffffu));
    return rc;
}

/* Why focus steps are switched off right now: 0 = they are not, otherwise the number of a condition that does it. */
static uint32_t blocked_by(void)
{
    uint32_t msg[4], cond = 0u;
    ((void (*)(void *))(uintptr_t)fl_api[A_MSG_CTOR0])(msg);
    ((void (*)(uint32_t, void *, uint32_t))(uintptr_t)fl_api[A_INH_INFO])(INH_FOCUS_DRIVE, msg, 1u);
    const void *p = ((const void *(*)(const void *, uint32_t))(uintptr_t)fl_api[A_MSG_GET])(msg, 0x1000u);
    if (p && (((uint32_t (*)(const void *))(uintptr_t)fl_api[A_BOOL_GET])(p) & 0xffu)) {
        cond = NONE;
        p = ((const void *(*)(const void *, uint32_t, uint32_t))(uintptr_t)fl_api[A_MSG_GET_T])(msg, 0x1001u, 0x26u);
        const uint32_t *w = p ? ((const uint32_t *(*)(const void *))(uintptr_t)fl_api[A_ARRAY_GET])(p) : (const uint32_t *)0;
        for (int i = 0; w && i < INH_WORDS && cond == NONE; i++) {
            uint32_t v = i ? w[i] : w[i] & ~1u;                      /* bit 0 only says "any" */
            for (uint32_t b = 0u; v && b < 32u; b++) if ((v >> b) & 1u) { cond = (uint32_t)i * 32u + b; break; }
        }
        if (w && ((w[CND_LENS_ON_MF >> 5] >> (CND_LENS_ON_MF & 31u)) & 1u)) cond = CND_LENS_ON_MF;
    }
    ((void (*)(void *))(uintptr_t)fl_api[A_MSG_DTOR])(msg);
    return cond;
}

enum { R_OK, R_STOP, R_SWITCH, R_REFUSED, R_STILL, R_SHORT, R_LONG, R_NO_DIST, R_NO_FNO, R_NO_UI };
enum { FARTHER, CLOSER };
#define UNHEARD 0x100u                /* took_af: Sony's UI has not said MF yet since the hold began */

/* One focus step, size 1 (finest) .. 7. A refusal ends the move, nothing is tried again. */
static int step(int way, uint32_t size)
{
    volatile struct fl_state *s = S;
    if (s->steps >= MAX_STEPS || cs_now_ms() - s->go_ms > MAX_MOVE_MS) return R_LONG;
    s->steps++;
    struct par p[2] = { { P_DRIVE_DIR, V_DRIVE_MINUS + (int32_t)((way == FARTHER) ^ (s->flip & 1u)) }, { P_DRIVE_SIZE, (int32_t)size } };
    int rc = cam_send(MSG_FOCUS_DRIVE, p, 2, 1);
    if (!rc) return R_OK;
    uint32_t why = blocked_by();
    s->err = why && why != NONE ? why : (uint32_t)rc;
    cs_log(FL_LOG, "fl_step_err", ((uint32_t)rc << 16) | (why & 0xffffu));
    return why == CND_LENS_ON_MF ? R_SWITCH : R_REFUSED;
}

/* Where the lens stands once it has come to rest. A lens that does not start within 0.3 s will not. */
static int32_t settle(int32_t from)
{
    uint32_t t0 = cs_now_ms(), still = t0;
    int32_t last = from;
    int moved = 0;
    nap(60u);                                                        /* the core takes one step per picture frame */
    while (nap(15u)) {
        uint32_t now = cs_now_ms();
        int32_t p = lens_pos(), d = p - last;
        if (d) { last = p; still = d > 2 || d < -2 ? now : still; }
        if (p != from) moved = 1;
        if (now - still >= (moved ? 80u : 300u) || now - t0 > 2500u) break;
    }
    return lens_pos();
}

/* How far the table says a step goes, and the biggest step that does not go farther than `room` with this lens's gain. */
static float reach(uint32_t size) { return (float)STEP_COEF[size] * (float)lens16(L_UNIT) * (1.0f / 1024.0f); }

static uint32_t fitting(float room, float gain)
{
    uint32_t z = 7u;
    while (z > 1u && reach(z) * gain > room) z--;
    return z;
}

/* What a step really did against the table; the core itself adds 20 or 25 % for some lenses. */
static float learn(float gain, int32_t moved, uint32_t size)
{
    float r = reach(size), g = r > 0.0f ? (float)moved / r : gain;
    if (r < 8.0f) return gain;                                       /* too small to tell */
    return g < 0.5f ? 0.5f : g > 4.0f ? 4.0f : g;
}

/* Did the lens move the way it was sent (1), the other way (-1) or not at all (0)? Its reports may flicker by one count. */
static int moved(int32_t went, uint32_t size)
{
    return went > 1 || (went == 1 && reach(size) < 4.0f) ? 1 : went < -1 ? -1 : 0;
}

/* To the lens's infinity mark: the biggest steps that fit, then smaller ones. A lens that names no mark is driven until it
 * stops. */
static int to_infinity(void)
{
    volatile struct fl_state *s = S;
    int32_t far = (int32_t)lens32(L_FAR), near = (int32_t)lens32(L_NEAR);
    int marked = far >= 0 && far < near && near <= 0x7fff, same = 0, turned = 0, ever = 0;
    float gain = 1.25f;
    for (;;) {
        int32_t p = lens_pos(), left = p - far;
        if (marked && left <= 0) return R_OK;
        uint32_t z = marked ? fitting((float)left, gain) : same ? 3u : 5u;
        int r = step(FARTHER, z);
        if (r) return r;
        int32_t went = p - settle(p);
        if (s->stop) return R_STOP;
        int ok = moved(went, z);
        if (!ok) {
            if (++same < 2) continue;
            if (!marked || (float)left <= 4.0f * reach(1)) return ever || marked ? R_OK : R_STILL;
            return ever ? R_SHORT : R_STILL;                         /* a focus limiter on the lens, say / no motor */
        }
        same = 0;
        ever = 1;
        if (ok < 0) {                                                /* the wrong way: turn round, once */
            if (turned++) return R_STILL;
            s->flip ^= 1u;
            cs_log(FL_LOG, "fl_flip", s->flip);
        } else gain = learn(gain, went, z);
    }
}

/* To the distance `want` (mm), or a little beyond, never nearer: position against 1/distance is close to a straight line, so
 * each look gives the next aim, kept between the nearest and the farthest place already tried. */
static int to_distance(float want)
{
    volatile struct fl_state *s = S;
    int32_t far = (int32_t)lens32(L_FAR), near = (int32_t)lens32(L_NEAR), lo, hi;
    if (far < 0 || far >= near || near > 0x7fff) { far = 0; near = 0x7fff; }
    lo = far;                                                        /* lo: too far or right, hi: too near */
    hi = near;
    int same = 0, turned = 0, ever = 0;
    float gain = 1.25f, aim = want * 1.03f;
    for (;;) {
        float d = distance();
        int32_t p = lens_pos();
        if (d <= 0.0f) return R_NO_DIST;
        if (d >= want && d <= want * 1.08f) return R_OK;
        if (d > want) { if (p > lo) lo = p; } else if (p < hi) hi = p;
        float fine = reach(1) * gain;
        if (d > want && ever && ((float)(hi - lo) <= fine + 1.0f || same >= 2)) return R_OK;       /* no finer step, or as near as it gets */
        float to = d >= INF_MM ? (float)lo + (float)(hi - lo) * 0.0625f : (float)far + (float)(p - far) * d / aim;
        if (to <= (float)lo) to = (float)lo + 0.25f * (float)(hi - lo);
        if (to >= (float)hi) to = (float)hi - 0.25f * (float)(hi - lo);
        float room = to - (float)p;
        if (d > want && room < 0.0f) room = fine;                    /* a mark that does not fit the distances: feel the way */
        if (d < want && room > 0.0f) room = -fine;
        int way = room > 0.0f ? CLOSER : FARTHER;
        if (room < 0.0f) room = -room;
        uint32_t z = fitting(room, gain);
        int r = step(way, z);
        if (r) return r;
        int32_t went = way == CLOSER ? settle(p) - p : p - settle(p);
        if (s->stop || !nap(40u)) return R_STOP;                     /* the distance comes with the next report */
        int ok = moved(went, z);
        if (!ok) { if (++same > 2) return ever ? R_SHORT : R_STILL; continue; }
        same = 0;
        ever = 1;
        if (ok < 0) {
            if (turned++) return R_STILL;
            s->flip ^= 1u;
            cs_log(FL_LOG, "fl_flip", s->flip);
            lo = far;
            hi = near;
        } else gain = learn(gain, went, z);
    }
}

/* ---------------- worker: MF and back ---------------- */

/* MF, so that Sony takes focus steps and a half press does not refocus. Your AF mode is noted before the command goes out:
 * the camera answers -1 while it is busy with an earlier command and still carries this one out, so only the rule table says
 * whether MF is there. Nothing is sent when the lens's own switch is on MF. */
static int take_mf(void)
{
    volatile struct fl_state *s = S;
    uint32_t t0, why;
    if (blocked_by() == CND_LENS_ON_MF) return R_SWITCH;
    if (s->fm_set != 1u) {
        uint32_t kind = s->fm_kind;
        if (kind < 1u || kind > 8u) return R_NO_UI;
        s->locked = AF_KIND[kind];
        set_focus_mode(V_FOCUS_MF);
    }
    for (t0 = cs_now_ms(); (why = blocked_by()) != 0u;) {
        if (why == CND_LENS_ON_MF) return R_SWITCH;
        if (cs_now_ms() - t0 > 2000u) { s->err = why; return R_REFUSED; }
        if (!nap(50u)) return R_STOP;
    }
    return R_OK;
}

/* Your AF mode again. Sony's UI is asked whether it took; if not, the command goes out again. With the power switch off it
 * is sent once and looked at when the camera is on again (the thread's loop). -1 = still MF. */
static int give_back(int look_first)
{
    volatile struct fl_state *s = S;
    uint32_t want = s->locked;
    s->held = 0u;
    if (!want) return 0;
    for (int i = 0, mute = 0; i < 3; i++) {
        if (!look_first || i) {
            set_focus_mode(want);
            if (s->on) cs_sleep_ms(200);                             /* the UI hears of it later: an older MF of ours may still be on its way */
        }
        for (int k = 0; k < 6; k++) {
            look();
            if (s->down & BIT(K_POWER)) return 0;
            int answer = ask_ui();
            if (!s->on || (answer && s->fm_set == 2u)) { s->locked = 0u; return 0; }   /* OFF: the UI thread waits for us */
            if (!answer && ++mute >= 2) return 0;                    /* still owed: the thread's loop looks again */
            paint();
            cs_sleep_ms(80);
        }
    }
    s->locked = 0u;
    cs_log(FL_LOG, "fl_af_lost", want);
    return -1;
}

#define TEXT_AF_LOST "STILL IN MF - SET AF YOURSELF"

static void tell(int r, int mine)
{
    switch (r) {
    case R_STOP:    say(mine ? "STOPPED - AF IS BACK" : "STOPPED"); break;
    case R_SWITCH:  say("SET LENS SWITCH TO AF"); break;
    case R_REFUSED: say_n(NONE, "FOCUS REFUSED - CODE ", S->err & 0xffffu, MSG_MS); break;
    case R_STILL:   say("LENS DID NOT MOVE"); break;
    case R_SHORT:   say("THE LENS STOPS BEFORE THAT"); break;
    case R_LONG:    say("STOPPED - TOOK TOO LONG"); break;
    case R_NO_DIST: say("NO DISTANCE FROM THIS LENS"); break;
    case R_NO_FNO:  say("NO APERTURE FROM THIS LENS"); break;
    default:        say("THE CAMERA DID NOT ANSWER"); break;
    }
}

static int recording(void) { return S->pg_rec && rd8(S->pg_rec + T_REC) == 1u; }

/* Our mods take turns at the lens: the word in the shared page is ours from before the first command until the lens stands
 * still, and again while AF is given back (the thread's loop gives it up). In between, while focus is only held, the others
 * may take their photos. 0 = another one has it, so nothing is sent and the box says which. */
static int our_turn(void)
{
    uint32_t who = lab_claim((uint8_t *)(uintptr_t)S->gfxeng, LAB_WHO_FOCUS);
    if (who) say(who == LAB_WHO_SHOT ? "NOT NOW: SHOT LAB IS RUNNING" : who == LAB_WHO_MULTI ? "NOT NOW: MULTI SHOT IS RUNNING" :
                 who == LAB_WHO_PRE ? "NOT NOW: PRE-CAPTURE IS RUNNING" : "NOT NOW: ANOTHER MOD IS RUNNING");
    return !who;
}
static int free_now(void) { return !lab_claim((uint8_t *)(uintptr_t)S->gfxeng, LAB_WHO_FOCUS); }
static void turn_over(void) { lab_release((uint8_t *)(uintptr_t)S->gfxeng, LAB_WHO_FOCUS); }

/* The Go button: there and hold, or let go. */
static void go(void)
{
    volatile struct fl_state *s = S;
    int hyper = s->cfg[CFG_TARGET] == 1u, r;
    s->go_edge = 0u;
    if (s->down & (SHUTTER | BIT(K_POWER))) return;
    if (s->held) {
        if (!our_turn()) return;
        r = give_back(0);
        say(r < 0 ? TEXT_AF_LOST : "AF IS BACK");
        snap("fl_released");
        return;
    }
    if (recording()) { say("NOT WHILE RECORDING"); return; }
    if (!our_turn()) return;
    s->stop = s->steps = 0u;
    s->net = 0;
    s->go_ms = cs_now_ms();
    s->moving = 1u;
    say_n(NONE, hyper ? "GOING TO HYPERFOCAL" : "GOING TO INFINITY", NONE, MAX_MOVE_MS + 4000u);
    paint();
    if (s->locked) give_back(1);                                     /* owed since the power was off */
    r = ask_ui() ? R_OK : R_NO_UI;
    float h = hyper ? hyperfocal() : INF_MM;
    if (r == R_OK && hyper) r = h <= 0.0f ? R_NO_FNO : distance() <= 0.0f ? R_NO_DIST : R_OK;
    if (r == R_OK) r = take_mf();
    snap("fl_go");
    if (r == R_OK) r = h * 1.03f >= INF_MM ? to_infinity() : to_distance(h);
    cs_log(FL_LOG, "fl_moved", ((uint32_t)r << 24) | (s->steps << 16) | (uint32_t)lens_pos());
    snap("fl_there");
    int mine = s->locked != 0u;
    s->moving = 0u;
    if (r == R_OK) {
        s->held = (uint32_t)mine;
        s->took_af = UNHEARD;
        s->go_ms = cs_now_ms();
        if (mine) say(hyper ? "AT HYPERFOCAL - HELD IN MF" : "AT INFINITY - HELD IN MF");
        else say(hyper ? "AT HYPERFOCAL" : "AT INFINITY");
    } else if (give_back(0) < 0) say(TEXT_AF_LOST);
    else tell(r, mine);
    s->go_edge = 0u;                                                 /* the press that stopped it does not start it again */
}

/* The Step button: one step of the chosen size. */
static void nudge(int way)
{
    volatile struct fl_state *s = S;
    if (!our_turn()) return;
    uint32_t why = blocked_by();
    if (why) {
        if (why == CND_LENS_ON_MF) tell(R_SWITCH, 0);
        else say("STEPS NEED MF");
        return;
    }
    s->stop = s->steps = 0u;
    s->go_ms = cs_now_ms();
    int r = step(way, s->cfg[CFG_SIZE] % 4u + 1u);
    if (r) { tell(r, 0); return; }
    s->net += way == CLOSER ? 1 : -1;
    int32_t n = s->net < 0 ? -s->net : s->net;
    if (!n) say_n(NONE, "BACK WHERE IT WAS", NONE, 1500u);
    else say_n((uint32_t)n, s->net > 0 ? (n == 1 ? "STEP CLOSER" : "STEPS CLOSER") : n == 1 ? "STEP FARTHER" : "STEPS FARTHER", NONE, 1500u);
    cs_log(FL_LOG, "fl_nudge", ((uint32_t)s->net << 16) | (uint32_t)lens_pos());
    cs_sleep_ms(60);
}

/* ---------------- worker: the loop ---------------- */

static void *fl_worker(void *arg)
{
    volatile struct fl_state *s = S;
    uint32_t half = 0u, pressed = 0u, held_ms = 0u, longer = 0u, dark = 0u, told = 0u, tick = 0u, seen = 0u;
    (void)arg;
    s->worker_tp = my_tp();
    find_keys();
    look();
    cs_log(FL_LOG, "fl_thread", s->worker_tp);
    int32_t found[K_N];
    for (int k = 0; k < K_N; k++) found[k] = s->rec[k] != 0u;
    log_nums("fl_buttons", found, K_N);
    if (ask_ui()) snap("fl_first");
    while (s->on) {
        look();
        uint32_t now = cs_now_ms(), ready = now - s->front_ms >= 200u;

        /* power switch: give AF back before the camera sleeps, and look again when it is awake */
        if (s->down & BIT(K_POWER)) {
            if (!s->off) {
                s->off = 1u;
                s->held = s->go_edge = 0u;
                if (s->locked) { (void)free_now(); set_focus_mode(s->locked); }
            }
        } else s->off = 0u;
        if (s->locked && !s->held && !s->off && now - s->front_ms > 1000u && free_now() && give_back(1) < 0) say(TEXT_AF_LOST);

        /* you have chosen an AF mode yourself while the mod held MF: the hold is over. Sony's UI hears of the mod's MF later
         * than the rule table that take_mf() asks: its "AF" counts once it has said MF, or after 3 s. */
        if (s->held && s->answers != seen) {
            seen = s->answers;
            uint32_t n = s->took_af;
            s->took_af = n = s->fm_set != 2u ? 0u : n != UNHEARD ? n + 1u : now - s->go_ms > 3000u ? 1u : UNHEARD;
            if (n == 1u) { s->ask = 1u; repaint(); }
            if (n >= 2u && n != UNHEARD) { s->held = s->locked = 0u; cs_log(FL_LOG, "fl_yours", s->fm_kind); }
        }
        if (s->held && !s->cfg[CFG_GO] && free_now()) { if (give_back(0) < 0) say(TEXT_AF_LOST); }                /* no button left to end it */

        /* once: this lens tells no distance (not over the words of a hold) */
        if (!ready || s->off || s->held) dark = now;
        else if (distance() > 0.0f) { dark = now; told = 0u; }
        else if (!told && now - dark > 1500u) {
            told = 1u;
            if (s->cfg[CFG_SHOW] != SHOW_OFF) say("NO DISTANCE FROM THIS LENS");
        }

        if ((s->down & BIT(K_S1)) && !half) snap("fl_half");
        half = s->down & BIT(K_S1);

        if (s->go_edge && !s->off) go();

        /* Step button: a short press = closer, held = farther, one step every 0.4 s */
        uint32_t button = s->cfg[CFG_STEP] % 5u, d = 0u;
        if (button && button != s->cfg[CFG_GO] % 5u) d = (s->down & BUTTON[button]) != 0u;
        now = cs_now_ms();
        if (d && !pressed) { held_ms = now; longer = 0u; }
        if (d && (!ready || (s->down & (SHUTTER | BIT(K_POWER))))) longer = 99u;      /* a photo, or something opened: this press is over */
        if (d && longer < 40u && now - held_ms >= 500u + longer * 400u) { longer++; nudge(FARTHER); }
        if (!d && pressed && !longer) nudge(CLOSER);
        pressed = d;
        if (s->held || !s->locked) turn_over();

        if (tick++ % 3u == 0u) paint();
        cs_sleep_ms(20);
    }
    give_back(0);
    turn_over();
    __sync_synchronize();
    s->worker = 0u;
    return (void *)0;
}

/* ---------------- Sony's UI thread, inside GraphicsEngine::postRender ---------------- */

/* All of one information out of Sony's model, the way Sony's getters do it (viewUnified2 +0x3e09a4). */
typedef struct { uint32_t w[8]; } list_t;

static int model(uint32_t info, list_t *l)
{
    ((void (*)(void *, uint32_t))(uintptr_t)fl_vu_api[V_LIST_CTOR])(l, 0u);
    return ((int (*)(const char *, uint32_t, void *, uint32_t))(uintptr_t)fl_vu_api[V_MODEL])("@M00B", info, l, 0u);
}
static void done(list_t *l) { ((void (*)(void *))(uintptr_t)fl_vu_api[V_LIST_DTOR])(l); }

static uint32_t int_in(list_t *l, uint32_t value)                    /* 0 = not there */
{
    const uint32_t *p = ((const uint32_t *(*)(void *, uint32_t))(uintptr_t)fl_vu_api[V_FIND_INT])(l, value);
    return p ? p[4] : 0u;
}
static uint32_t bool_in(list_t *l, uint32_t value)
{
    const uint8_t *p = ((const uint8_t *(*)(void *, uint32_t))(uintptr_t)fl_vu_api[V_FIND_BOOL])(l, value);
    return p ? p[0x10] : 0u;
}

/* At every redraw, so that a turn of the aperture ring shows at once; the two that hardly ever change twice a second. */
static void read_model(uint32_t now)
{
    volatile struct fl_state *s = S;
    list_t l;
    if (!s->model_ok) return;
    uint32_t f = 0u, mm = 0u;
    if (model(I_FNO, &l) && bool_in(&l, 0x27eu)) f = int_in(&l, 0x1b5u);
    done(&l);
    s->fno = f < 0xffffu ? f : 0u;
    f = 0u;
    if (model(I_FOCAL, &l)) {
        uint32_t n = int_in(&l, 0x3ceu), d = int_in(&l, 0x3cfu);
        f = d == 10u ? n : d && n < 100000u ? n * 10u / d : 0u;
    }
    done(&l);
    s->focal = f < 20000u ? f : 0u;                                  /* 0.1 mm */
    if (model(I_FOCUS, &l)) {
        s->fm_act = int_in(&l, 0x126u);
        s->fm_set = int_in(&l, 0x125u);
        s->fm_kind = int_in(&l, 0x128u);
    }
    done(&l);
    if (s->ask || !s->slow_ms || now - s->slow_ms > 500u) {
        s->slow_ms = now | 1u;
        s->apsc = ((uint32_t (*)(void *))(uintptr_t)fl_vu_api[V_APSC])((void *)0) & 1u;
        if (model(I_LENS, &l)) s->no_dist = int_in(&l, 0x30cu) == 1u;
        done(&l);
    }
    if (model(I_DIST, &l)) mm = bool_in(&l, 0x1a1u) ? 1000000u : int_in(&l, 0x10au);
    done(&l);
    s->ui_mm = mm;
    __sync_synchronize();
    s->ask = 0u;
    s->answers++;
}

typedef struct { uint8_t r, g, b, a; } gpu_color_t;
typedef struct { int16_t x, y, w, h; } gpu_rect_t;
#define CANVAS_IN_SCENE 0x404u

static void gpu_rect(void *canvas, int x, int y, int w, int h, const gpu_color_t *c)
{
    gpu_rect_t r = { (int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h };
    ((void (*)(void *, const gpu_color_t *, const gpu_rect_t *))(uintptr_t)fl_api[A_FILLRECT])(canvas, c, &r);
}

/* Left and upper edge of a box `w` wide. "Low" goes up one line in photo mode while Pre-Capture is ON (its line is 340 there),
 * "Bottom" to the right in movie mode, where Sony's recording time stands on the left. */
static void place(int w, int *x, int *y)
{
    uint32_t at = S->cfg[CFG_PLACE] % 3u;
    int movie = path_now() >= 8u;
    volatile struct pr_hub *hub = lab_hub_find((uint8_t *)(uintptr_t)S->gfxeng);
    *x = (640 - w) / 2;
    *y = BOX_Y[at];
    if (at == 0u && !movie && hub && hub->slots[LAB_SLOT_PRE]) *y = hub->slots[LAB_SLOT_MULTI] ? 265 : 305;   /* Multi Shot's box is at 300 */
    if (at == 1u && movie && *x < 140) *x = 140;
}

/* A 5 x 7 block font as rectangles, so that a character costs the GPU three to five of them. */
#define R(x, y, w, h) ((x) | (y) << 3 | (w) << 6 | (h) << 9)
static const uint16_t FONT[][7] = {
    { R(0,0,1,7), R(4,0,1,7), R(1,0,3,1), R(1,6,3,1) },                              /* 0 */
    { R(2,0,1,7), R(1,1,1,1), R(1,6,3,1) },
    { R(0,0,5,1), R(4,1,1,2), R(0,3,5,1), R(0,4,1,2), R(0,6,5,1) },
    { R(0,0,4,1), R(4,0,1,7), R(1,3,3,1), R(0,6,4,1) },
    { R(0,0,1,3), R(0,3,4,1), R(4,0,1,7) },
    { R(0,0,5,1), R(0,1,1,2), R(0,3,5,1), R(4,4,1,2), R(0,6,5,1) },
    { R(0,0,1,7), R(1,0,4,1), R(1,3,4,1), R(4,4,1,2), R(1,6,4,1) },
    { R(0,0,4,1), R(4,0,1,7) },
    { R(0,0,1,7), R(4,0,1,7), R(1,0,3,1), R(1,3,3,1), R(1,6,3,1) },
    { R(0,0,1,4), R(4,0,1,7), R(1,0,3,1), R(1,3,3,1), R(0,6,4,1) },
    { R(0,1,1,6), R(4,1,1,6), R(1,0,3,1), R(1,3,3,1) },                              /* A */
    { R(0,0,1,7), R(1,0,3,1), R(1,3,3,1), R(1,6,3,1), R(4,1,1,2), R(4,4,1,2) },
    { R(0,1,1,5), R(1,0,4,1), R(1,6,4,1) },
    { R(0,0,1,7), R(1,0,3,1), R(1,6,3,1), R(4,1,1,5) },
    { R(0,0,1,7), R(1,0,4,1), R(1,3,3,1), R(1,6,4,1) },
    { R(0,0,1,7), R(1,0,4,1), R(1,3,3,1) },
    { R(0,1,1,5), R(1,0,4,1), R(1,6,4,1), R(4,3,1,3), R(2,3,2,1) },
    { R(0,0,1,7), R(4,0,1,7), R(1,3,3,1) },
    { R(1,0,1,7) },                                                                  /* I, narrow */
    { R(4,0,1,6), R(1,6,3,1), R(0,4,1,2) },
    { R(0,0,1,7), R(1,3,2,1), R(3,2,1,1), R(4,0,1,2), R(3,4,1,1), R(4,5,1,2) },
    { R(0,0,1,7), R(1,6,4,1) },
    { R(0,0,1,7), R(4,0,1,7), R(1,1,1,1), R(3,1,1,1), R(2,2,1,2) },
    { R(0,0,1,7), R(4,0,1,7), R(1,1,1,2), R(2,3,1,1), R(3,4,1,2) },
    { R(0,1,1,5), R(4,1,1,5), R(1,0,3,1), R(1,6,3,1) },
    { R(0,0,1,7), R(1,0,3,1), R(4,1,1,2), R(1,3,3,1) },
    { R(0,1,1,5), R(4,1,1,4), R(1,0,3,1), R(1,6,2,1), R(3,5,1,1), R(4,6,1,1) },
    { R(0,0,1,7), R(1,0,3,1), R(4,1,1,2), R(1,3,3,1), R(4,4,1,3) },
    { R(1,0,4,1), R(0,1,1,2), R(1,3,3,1), R(4,4,1,2), R(0,6,4,1) },
    { R(0,0,5,1), R(2,1,1,6) },
    { R(0,0,1,6), R(4,0,1,6), R(1,6,3,1) },
    { R(0,0,1,4), R(4,0,1,4), R(1,4,1,2), R(3,4,1,2), R(2,6,1,1) },
    { R(0,0,1,7), R(4,0,1,7), R(1,6,3,1), R(2,3,1,3) },
    { R(0,0,1,2), R(4,0,1,2), R(1,2,1,1), R(3,2,1,1), R(2,3,1,1), R(0,5,1,2), R(4,5,1,2) },
    { R(0,0,1,3), R(4,0,1,3), R(1,3,3,1), R(2,4,1,3) },
    { R(0,0,5,1), R(4,1,1,1), R(3,2,1,1), R(2,3,1,1), R(1,4,1,1), R(0,5,1,1), R(0,6,5,1) },
    { R(1,3,3,1) },                                                                  /* - */
    { R(0,5,2,2) },                                                                  /* . */
    { R(1,1,2,1), R(4,1,2,1), R(1,5,2,1), R(4,5,2,1), R(0,2,1,3), R(3,2,1,3), R(6,2,1,3) },       /* infinity */
    { R(0,1,2,2), R(0,4,2,2) },                                                      /* : */
};

static int glyph(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'A' && c <= 'Z') return c - 'A' + 10;
    return c == '-' ? 36 : c == '.' ? 37 : c == SIGN_INF ? 38 : c == ':' ? 39 : -1;
}
static int advance(char c) { return c == '.' || c == ':' ? 3 : c == ' ' || c == 'I' ? 4 : c == SIGN_INF ? 8 : 6; }

static int width(const char *t)
{
    int w = 0;
    while (*t) w += advance(*t++);
    return w ? w - 1 : 0;
}

static void put(void *canvas, const char *t, int x, int y, int k, const gpu_color_t *c)
{
    for (; *t; x += advance(*t++) * k) {
        int g = glyph(*t);
        for (int i = 0; g >= 0 && i < 7 && FONT[g][i]; i++) {
            int r = FONT[g][i];
            gpu_rect(canvas, x + (r & 7) * k, y + ((r >> 3) & 7) * k, ((r >> 6) & 7) * k, ((r >> 9) & 7) * k, c);
        }
    }
}

#define BOX_H   30
#define FIELD_A 120                                                  /* fixed places, so that nothing jumps while focus runs */
#define FIELD_B 126
#define FIELD_C 116
#define GAP     14

/* Size, place and edge of the box for its text. */
static void lay(struct box *t)
{
    int w = 22, x, y;
    if (t->kind == 1u && t->a[0]) w += FIELD_A + (t->b[0] ? GAP + FIELD_B : 0) + (t->c[0] ? GAP + FIELD_C : 0);
    else w += width(t->c) * 2;
    place(w, &x, &y);
    t->x = (int16_t)x;
    t->y = (int16_t)y;
    t->w = (int16_t)w;
    t->edge = S->held || S->moving;
}

static void draw_box(void *canvas, const struct box *t)
{
    static const gpu_color_t bg = { 0x10, 0x10, 0x14, 0xff }, fg = { 0xff, 0xff, 0xff, 0xff }, dim = { 0xd0, 0xd0, 0xd4, 0xff },
                             hold = { 0xff, 0x8c, 0x1a, 0xff };
    int at = t->x + 12, y = t->y;
    gpu_rect(canvas, t->x, y, t->w, BOX_H, &bg);
    gpu_rect(canvas, t->x, y, 4, BOX_H, t->edge ? &hold : &fg);
    if (t->a[0]) { put(canvas, t->a, at, y + 4, 3, &fg); at += FIELD_A + GAP; }
    if (t->b[0]) { put(canvas, t->b, at, y + 8, 2, &fg); at += FIELD_B + GAP; }
    if (t->c[0]) put(canvas, t->c, at, y + 8, 2, t->kind == 1u && t->a[0] ? &dim : &fg);
}

__attribute__((used, visibility("hidden"))) void fl_draw(void)
{
    volatile struct fl_state *s = S;
    if (s->magic != FL_MAGIC || !s->on) return;
    int clear = front();
    if (!clear && !s->ask) return;
    uint32_t t0 = now_us();
    read_model(cs_now_ms());
    if (!clear) return;
    /* What the thread has put together, not what holds right now: Sony also repaints parts of the screen on its own and
     * calls us then without clearing our place, so a box of another size would leave the old one standing around it. */
    const struct box *t = (const struct box *)&s->shown[s->turn & 1u];
    void *canvas = t->kind ? ((void *(*)(void))(uintptr_t)fl_api[A_CANVAS])() : (void *)0;
    if (canvas) {
        int in_scene = *((const volatile uint8_t *)canvas + CANVAS_IN_SCENE) & 1;
        ((void (*)(int, int, int, int))(uintptr_t)fl_api[A_SCISSOR])(0, 0, 640, 480);
        if (!in_scene) ((void (*)(const void *))(uintptr_t)fl_api[A_BEGIN])((const void *)0);
        draw_box(canvas, t);
        if (!in_scene) ((void (*)(void))(uintptr_t)fl_api[A_END])();
    }
    s->draws++;
    t0 = now_us() - t0;
    if (t0 > s->cost_us) s->cost_us = t0;
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */

/* Stock bytes of the Sony functions this mod calls or takes an address from, in the order of fl_api / fl_vu_api. */
static const struct { uint8_t vu, at, n, b[28]; } STOCK[] = {
    { 0, A_EV_CTOR,    12, { 0xb0, 0xb5, 0x04, 0x46, 0x41, 0x60, 0x00, 0xaf, 0x02, 0x72, 0x43, 0x72 } },
    { 0, A_EV_PUSH,    12, { 0x2d, 0xe9, 0xf0, 0x41, 0x84, 0xb0, 0x04, 0x46, 0x02, 0xaf, 0x08, 0x46 } },
    { 0, A_OBJ_HANDLE,  8, { 0x80, 0xb5, 0x00, 0xaf, 0xbd, 0xe8, 0x80, 0x40 } },
    { 0, A_POSTRENDER, 16, { 0x90, 0xf8, 0x31, 0x32, 0xb0, 0xb5, 0x05, 0x46, 0x00, 0xaf, 0x9b, 0xb1, 0xd0, 0xf8, 0x2c, 0x32 } },
    { 0, A_PAINT_ASK,  18, { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x18, 0x78, 0x00, 0x38, 0x18, 0xbf, 0x01, 0x20, 0x80, 0xbd } },
    { 0, A_PAINT_DONE, 18, { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x1a, 0x78, 0x0a, 0xb1, 0x01, 0x3a, 0x1a, 0x70, 0x80, 0xbd } },
    { 0, A_KEY_LOOKUP, 16, { 0xc6, 0x6a, 0xf6, 0x18, 0x44, 0x33, 0x75, 0x68, 0x45, 0x45, 0x01, 0xd0, 0x01, 0x32, 0x15, 0xe0 } },
    { 1, V_LIST_CTOR,  12, { 0x07, 0xc6, 0x8f, 0xe2, 0x88, 0xca, 0x8c, 0xe2, 0x7c, 0xf0, 0xbc, 0xe5 } },
    { 1, V_LIST_DTOR,  12, { 0x07, 0xc6, 0x8f, 0xe2, 0x88, 0xca, 0x8c, 0xe2, 0x6c, 0xf5, 0xbc, 0xe5 } },
    { 1, V_MODEL,      12, { 0x07, 0xc6, 0x8f, 0xe2, 0x87, 0xca, 0x8c, 0xe2, 0xd8, 0xf6, 0xbc, 0xe5 } },
    { 1, V_FIND_INT,   12, { 0x80, 0xb5, 0x01, 0x22, 0x00, 0xaf, 0xbd, 0xe8, 0x80, 0x40, 0xfd, 0xf7 } },
    { 1, V_FIND_BOOL,  12, { 0x80, 0xb5, 0x05, 0x22, 0x00, 0xaf, 0xbd, 0xe8, 0x80, 0x40, 0xfe, 0xf7 } },
    { 1, V_APSC,       16, { 0x90, 0xb5, 0x8b, 0xb0, 0x00, 0xaf, 0x00, 0x21, 0x07, 0xf1, 0x14, 0x00, 0xa1, 0xf6, 0x34, 0xef } },
    { 1, V_MENU_OPEN,  28, { 0x04, 0x4b, 0x05, 0x4a, 0x7b, 0x44, 0x80, 0xb5, 0x00, 0xaf, 0x9b, 0x58, 0x18, 0x68, 0xc0, 0xf3,
                             0x40, 0x00, 0x80, 0xbd, 0x60, 0x08, 0x5f, 0x00, 0x54, 0x54, 0x00, 0x00 } },
};

/* 0 = all as in 4.04, otherwise the number (from 1) of the first one that is not. */
static uint32_t stock(void)
{
    for (uint32_t i = 0u; i < sizeof(STOCK) / sizeof(STOCK[0]); i++) {
        uint32_t fn = (STOCK[i].vu ? fl_vu_api : fl_api)[STOCK[i].at] & ~1u;
        /* Recipe Lab listens in at this one while it is ON: then the loader's jump (ldr pc, [pc, #4]; nop; nop) stands in front. */
        if (!STOCK[i].vu && STOCK[i].at == A_EV_PUSH && rd32(fn) == 0xf004f8dfu && rd32(fn + 4u) == 0xbf00bf00u) continue;
        for (uint32_t k = 0u; k < STOCK[i].n; k++) if (rd8(fn + k) != STOCK[i].b[k]) return i + 1u;
    }
    return 0u;
}

/* Cached read-only page of /dev/mem: av-cam's variables are Normal write-back memory (no O_SYNC). */
static uint32_t map_page(uint32_t pa)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, 0x1000, 1 /* PROT_READ */, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) || !m ? 0u : (uint32_t)m;
}

static void unmap_page(uint32_t va) { if (va) cs_sc3(CS_NR_MUNMAP, (long)va, 0x1000, 0); }

static void unmap_all(void)
{
    volatile struct fl_state *s = S;
    uint32_t p[4] = { s->pg_lens, s->pg_status, s->pg_path, s->pg_rec };
    s->pg_lens = s->pg_status = s->pg_path = s->pg_rec = 0u;
    __sync_synchronize();
    for (int i = 0; i < 4; i++) unmap_page(p[i]);
}

static int core_is_404(void)
{
    uint32_t m = map_page(PG_CODE);
    int ok = m != 0u;
    for (uint32_t i = 0u; m && i < sizeof(FP_CORE); i++) if (rd8(m + CODE_AT + i) != FP_CORE[i]) ok = 0;
    unmap_page(m);
    return ok;
}

/* rec: the loader's record of this mod (mod_shown.h) */
__attribute__((used, visibility("hidden"))) void fl_start(int on, uint32_t rec)
{
    volatile struct fl_state *s = S;
    uint32_t why;
    (void)on;
    s->magic = 0u;
    why = stock();
    if (!why && !core_is_404()) why = 0x40u;
    if (!why) {
        s->pg_lens = map_page(PG_LENS);
        s->pg_status = map_page(PG_STATUS);
        s->pg_path = map_page(PG_PATH);
        s->pg_rec = map_page(PG_REC);
        s->view_word = rd32(fl_vu_api[V_VIEW_SLOT]);
        if (!s->pg_lens || !s->pg_status || !s->pg_path || !s->pg_rec) why = 0x41u;
        else if (!mapped(s->view_word, 0x24u)) why = 0x42u;
    }
    uint8_t *ge = (uint8_t *)0;
    if (!why) {
        s->paint_ok = s->model_ok = s->on = s->worker = 1u;
        s->relay = 0x5b000000u;
        s->front_ms = s->keys_ms = cs_now_ms();
        s->half_ms = s->val_ms = s->front_ms - STAY_MS;
        __sync_synchronize();
        s->magic = FL_MAGIC;
        __sync_synchronize();
        ge = ((uint8_t *(*)(void))(uintptr_t)fl_api[A_GE_INST])();
        if (!ge || !lab_hub_register(ge, LAB_SLOT_FOCUS, (uint32_t)(uintptr_t)&fl_draw)) why = 0x43u;
    }
    if (!why) {
        uint32_t tid = 0u;
        s->gfxeng = (uint32_t)(uintptr_t)ge;
        if (((int (*)(uint32_t *, void *, void *(*)(void *), void *))(uintptr_t)fl_api[A_PTHREAD_CREATE])(&tid, (void *)0, fl_worker, (void *)0)) {
            why = 0x44u;
            lab_hub_unregister(ge, LAB_SLOT_FOCUS);
        } else ((int (*)(uint32_t))(uintptr_t)fl_api[A_PTHREAD_DETACH])(tid);
    }
    if (why) {
        s->on = s->worker = s->magic = 0u;
        unmap_all();
        cs_log(FL_LOG, "fl_refused", why);
        cs_log(FL_LOG, mod_show_err(rec, "Focus Lab", (uint32_t)(uintptr_t)&fl_start) ? "shown_err" : "shown_unchanged", why);
        return;
    }
    cs_log(FL_LOG, "fl_on", (uint32_t)s->cfg[CFG_GO] << 8 | s->cfg[CFG_SHOW]);
}

/* SMOD v2 lifecycle entry: r0 = on, r4 = the loader's record of this mod. */
__attribute__((naked, used)) void fl_on(void) { __asm__ volatile("mov r1, r4\n\tb.w fl_start"); }

__attribute__((used)) void fl_off(int on)
{
    volatile struct fl_state *s = S;
    (void)on;
    if (s->magic != FL_MAGIC) return;
    s->on = 0u;
    __sync_synchronize();
    lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_FOCUS);
    *(volatile uint8_t *)(uintptr_t)fl_api[A_PAINT_N] = 2u;          /* wipe the box off the screen */
    for (int i = 0; i < 400 && s->worker; i++) cs_sleep_ms(10);      /* the thread must be gone before the code may go */
    s->magic = 0u;
    int32_t v[3] = { (int32_t)s->draws, (int32_t)s->repaints, (int32_t)s->cost_us };
    log_nums("fl_cost", v, 3);
    cs_log(FL_LOG, s->worker ? "fl_off_busy" : "fl_off", s->locked);
    cs_sleep_ms(20);
    if (!s->worker) unmap_all();
}

/* An option was changed while ON: the thread and the box read the new values by themselves; a move is over anyway, because a
 * menu is open. */
__attribute__((used)) void fl_cfg(int reason) { (void)reason; }
