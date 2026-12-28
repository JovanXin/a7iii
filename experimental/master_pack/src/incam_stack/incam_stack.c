/* incam_stack.c - Multi Shot for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only.
 *
 * One press takes 4 or 12 photos and the camera itself merges them into one JPEG with less noise. This is Sony's own
 * multi-shot noise reduction ("Multi Frame NR"), or the way of merging of Sony's scene "Hand-held Twilight": the image
 * processor of this body still has both, its menus do not offer them.
 *
 * How it works
 *   After every change of a setting Sony's camera object sends the image processor two commands: the ISO together with a
 *   noise reduction level (SetISOSpeedRateForLiro), and the capture mode (SetCapModeForLiro). is_iso_hook and is_cap_hook
 *   let Sony's functions fill in the command and then change one byte in each: level 0 -> 1 for 12 photos, capture mode
 *   0 (one photo) -> 0x14 or 8 (several photos, merged). The menus, the display and the camera's stored settings see
 *   nothing of it: for them the camera takes one normal photo at the ISO that you have set.
 *   judge() says whether the camera is set so that photos can be merged. If not, the commands stay as Sony made them and
 *   the press takes a normal photo.
 *   is_worker is one thread while the mod is ON. It reads in the image processor's memory what is set there, compares it
 *   with what it should be, and if that differs it sends your own ISO once more: then Sony makes both commands anew. That
 *   is how ON, OFF, a changed option, another mod and the shutter speed (which has no such command) take effect.
 *   is_draw is a one-line box that says what the next press does.
 *
 * Log: /tmp_bt/mods/multi_shot.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/lab_hub.h"
#include "../cinema_common/cinema_draw.h"
#include "../mod_common/mod_off_kept.h"

#define IS_LOG    "/tmp_bt/mods/multi_shot.log"
#define IS_MAGIC  0x31534e49u   /* "INS1" */
#define IS_NAME   "Multi Shot"
#define IS_AGAIN  "Multi Shot: press OFF again"

/* ---------------- settings (MODS menu, written by the loader to __smod_bss + 0) ---------------- */
enum { CFG_PHOTOS, CFG_N };
enum { ONE, FOUR, TWELVE, NIGHT };                                   /* what a press gives: one normal photo, or option + 1 */
#define KINDS 3u

/* ---------------- firmware functions (incam_stack_trampoline.S; moved to the live library bases by the loader) ---- */
enum { A_STORE, A_STORE_GET, A_OBJ_HANDLE, A_MSG_CTOR, A_MSG_DTOR, A_MSG_ADD, A_MSG_GET, A_MSG_RELAY, A_PINT_CTOR, A_PINT_DTOR,
       A_PUINT_CTOR, A_PUINT_DTOR, A_SEND_ASYNC, A_PTHREAD_CREATE, A_PTHREAD_DETACH, A_EV_CTOR, A_EV_PUSH, A_NEW, A_GE_INST,
       A_POSTRENDER, A_CANVAS, A_SCISSOR, A_BEGIN, A_END, A_FILLRECT, A_PAINT_ASK, A_PAINT_DONE, A_MODEL_RECORD, A_SHUTTER_IN,
       A_FUNCS,
       A_PAINT_N = A_FUNCS, A_EV_MGR, A_MODELS, A_CAMERA_CLASS, A_SCREEN, A_N };
extern const uint32_t is_api[] __attribute__((visibility("hidden")));
#define CALL(k, type) ((type)(uintptr_t)is_api[k])

/* Sony's own two functions, past the loader's jump (incam_stack_trampoline.S). 0 = the command is filled in. */
extern int is_cap_sony(uint32_t msg, volatile uint8_t *cmd, uint32_t seq) __attribute__((visibility("hidden")));
extern int is_iso_sony(uint32_t msg, volatile uint8_t *cmd, uint32_t seq) __attribute__((visibility("hidden")));

/* ---------------- commands for the image processor, as the two functions fill them in ---------------- */
#define CMD_CAP_MODE     8u       /* 0x401b */
#define CMD_CAP_FORMAT   0xbu     /* 0x401b: 0 JPEG, 1 RAW, 2 RAW+JPEG */
#define CMD_ISO_LEVEL    0xdu     /* 0x4032: 0 = 4 photos, 1 = 12 photos */
#define CAP_ONE          0u
#define CAP_MOVIE        6u
#define CAP_NIGHT        8u       /* hand-held twilight, always 4 photos */
#define CAP_MULTI        0x14u    /* multi-shot noise reduction, 4 or 12 photos */

/* ---------------- the command that makes Sony send both anew: the ISO, as the menu sends it ---------------- */
#define OBJ_CAMERA       8u
#define MSG_CAT          0x3100u
#define MSG_SET_ISO      0x75d0u
#define P_ISO            0x951eu
#define P_VIEW           0x9503u  /* in the message for the capture mode: 4 = photo live view, 3 = movie, 6 = panorama ... */
#define V_VIEW_PHOTO     4u

/* ---------------- Sony's store of camera settings: number -> value ---------------- */
#define P_ISO_SET        0x9700u  /* what the user has set */
#define V_ISO_10         0x22u    /* ISO 10 to 80 (this camera has 50, 64 and 80): Sony's own list for multi-shot begins at 100 */
#define V_ISO_80         0x2bu
#define P_EXP_MODE       0x95cau
#define V_MODE_P         0xf2u
#define V_MODE_S         0xf4u
#define V_MODE_M         0xf5u
#define P_DRIVE          0x9541u
#define V_SINGLE         0x5eu
#define V_SELF_10        0x64u
#define V_SELF_2         0x65u
#define V_SELF_5         0x562u
#define P_FORMAT         0x9583u
#define V_JPEG           0xbdu
#define P_HDR            0x95d0u
#define V_HDR_OFF        0x11cu
/* Sony's own rule table (libSysDef) switches its multi-shot noise reduction off while one of the next three is on, and holds */
/* DRO at off as long as that noise reduction is chosen. The same goes for this mod. */
#define P_PROFILE        0x9a6du  /* Picture Profile PP1 to PP10 */
#define V_PROFILE_ON     0x50du
#define P_EFFECT         0x9764u  /* Picture Effect */
#define V_EFFECT_OFF     0x279u
#define P_SILENT         0x9985u  /* Silent Shooting */
#define V_SILENT_ON      0x451u
#define P_DRO            0x95cdu  /* D-Range Optimizer: AUTO unless the user has changed it */
#define V_DRO_AUTO       0x114u   /* AUTO, LV1 to LV5, PLUS; 0x113 is off, 0x11b not available */
#define V_DRO_LAST       0x11au
#define P_INTERVAL       0x9a90u
#define V_INTERVAL_ON    0x533u
#define P_WB_MEASURE     0x977cu  /* the camera waits for the photo of a custom white balance */
#define V_WB_MEASURE_ON  0x2b9u
#define P_FLASH_MODE     0x9571u
#define V_FLASH_OFF      0xabu
#define NONE             (~0u)

/* ---------------- the image processor's memory, read only (PA = VA - 0x60000000) ---------------- */
#define PG_SET           0x045ff000u
#define SET_FORMAT       0x7e4u
#define SET_CAP          0x7fcu
#define SET_LEVEL        0x9b0u
#define PG_PATH          0x04339000u
#define PATH_NOW         0xe28u
#define PATH_LIVE        2u       /* photo live view, also behind an open menu */

/* ---------------- Sony's camera model in the UI (libObj): the shutter speed that the display shows ---------------- */
#define CAM_SHUTTER      0x20cu   /* byte: valid, +4 numerator (0xffff = BULB), +8 denominator */
#define BULB_NUM         0xffffu
#define NR_PREAD64       180

/* ---------------- what is on the screen (viewUnified2) ---------------- */
#define ST_COVERED       (1u << 1 | 0xf0u | 1u << 29 | 1u << 28)      /* menu, playback, focus magnifier */
#define ST_MOVIE         (1u << 11)
#define ST_PLAYING       0x20u    /* bytes behind the word: a video plays / the photo just taken is shown */
#define ST_REVIEW        0x23u

#define SHOT_LAB_SLOT    4u       /* its place in the main hub */
#define EV_KEY_NOTICE    0x150701a0u   /* Sony posts this right before every key event; it wakes the UI loop */

/* ---------------- the lines of the box, at most 38 characters, only letters of cinema_draw.h ----------------
 * The first ones are at the same time the reasons for a normal photo. */
enum { R_OK, R_OFF, R_MOVIE, R_WB, R_SHOT_LAB, R_BUSY_SHOT, R_BUSY_FOCUS, R_BUSY_OTHER, R_BUSY_PRE, R_MODE, R_INTERVAL,
       R_DRIVE, R_FORMAT, R_HDR, R_DRO, R_PROFILE, R_EFFECT, R_SILENT, R_ISO, R_FLASH, R_BULB, R_SLOW, R_SPEED,
       L_ACTIVE_4, L_ACTIVE_12, L_ACTIVE_NIGHT, L_TAKING_4, L_TAKING_12, L_MOMENT, L_AGAIN, L_REFUSED, L_ANOTHER, L_N };
static const char LINES[] =
    "\0" "\0" "\0" "\0"                                              /* nothing to say: fine, OFF, movie, white balance */
    "MULTI SHOT: OFF WHILE SHOT LAB IS ON\0"
    "NOT NOW: SHOT LAB IS RUNNING\0"                                 /* these four in the order of lab_hub.h, owners 1 to 4 */
    "NOT NOW: FOCUS LAB IS RUNNING\0"
    "NOT NOW: ANOTHER MOD IS RUNNING\0"
    "NOT NOW: PRE-CAPTURE IS RUNNING\0"
    "NORMAL PHOTO: TURN DIAL TO P/A/S/M\0"
    "NORMAL PHOTO: INTERVAL SHOOTING IS ON\0"
    "NORMAL PHOTO: SET DRIVE MODE TO SINGLE\0"
    "NORMAL PHOTO: SET FILE FORMAT TO JPEG\0"
    "NORMAL PHOTO: TURN HDR OFF\0"
    "NORMAL PHOTO: TURN DRO OFF\0"
    "NORMAL PHOTO: TURN PICTURE PROFILE OFF\0"
    "NORMAL PHOTO: TURN PICTURE EFFECT OFF\0"
    "NORMAL PHOTO: TURN SILENT SHOOTING OFF\0"
    "NORMAL PHOTO: SET ISO TO 100 OR MORE\0"
    "NORMAL PHOTO: FLASH IS ON\0"
    "NORMAL PHOTO: NOT WITH BULB\0"
    "NORMAL PHOTO: SHUTTER TOO SLOW\0"
    "NORMAL PHOTO: NO SHUTTER SPEED YET\0"
    "MULTI SHOT: 4 PHOTOS IN 1\0"
    "MULTI SHOT: 12 PHOTOS IN 1\0"
    "MULTI SHOT: 4 PHOTOS IN 1 - NIGHT\0"
    "HOLD STILL: TAKING 4 PHOTOS\0"
    "HOLD STILL: TAKING 12 PHOTOS\0"
    "MULTI SHOT: JUST A MOMENT\0"
    "NORMAL PHOTO: LET GO AND PRESS AGAIN\0"
    "NORMAL PHOTO: CAMERA REFUSED\0"
    "NORMAL PHOTO: CAMERA USES ANOTHER MODE\0";

static const char *line_text(uint32_t i)
{
    const char *p = LINES;
    while (i--) while (*p++) { }
    return p;
}

struct is_state {
    uint8_t  cfg[8];           /* the loader writes the chosen option indices here */
    uint32_t magic;
    uint32_t on;
    uint32_t worker;           /* 0 no thread, 1 it is being started, else the thread pointer of the one that counts */
    uint32_t quit;             /* OFF has waited long enough: the thread has to go now */
    uint32_t clean;            /* the thread's last word: 1 = the image processor has Sony's own values again */
    uint32_t inside;           /* hooks that are running right now */
    uint32_t caps, isos;       /* commands that have gone through the hooks */
    uint32_t pg_set, pg_path;
    uint32_t gfxeng;
    uint32_t camera;           /* Sony's camera model, looked up on the UI thread */
    uint32_t slow, speed_ms;   /* what the shutter speed says (R_OK, R_BULB, R_SLOW, R_SPEED) / when it was last known */
    uint32_t relay;
    uint32_t iso_mine, iso_other, iso_lost;     /* see is_iso_hook */
    uint32_t line, show;       /* the line in the box / 1 = the box is on the screen */
    uint32_t painted, paint_left, paint_ms;     /* full repaints: what the screen was last asked to show */
    uint32_t notes;            /* lines in the log since ON */
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct is_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct is_state) <= 256, "is_state must fit --bss 256 (build_incam_stack.py)");

static inline uint32_t rd32(uint32_t a) { return *(const volatile uint32_t *)(uintptr_t)a; }
static inline uint32_t my_tp(void) { uint32_t r; __asm__ volatile("mrc p15, 0, %0, c13, c0, 3" : "=r"(r)); return r; }

static void note(const char *tag, uint32_t v)
{
    if (S->notes >= 100u) return;
    S->notes++;
    cs_log(IS_LOG, tag, v);
}

/* ---------------- can the photos be merged as the camera is set now? ---------------- */

/* One value out of Sony's store, NONE if it is not there. Sony's lock is inside, so any thread may ask. */
static uint32_t stored(uint32_t id)
{
    uint32_t out[2] = { 0u, 0u };                                    /* a parameter: value, type */
    uint32_t store = CALL(A_STORE, uint32_t (*)(void))();
    return store && !CALL(A_STORE_GET, int (*)(uint32_t, uint32_t, uint32_t *))(store, id, out) ? out[0] : NONE;
}

static int in_pasm(uint32_t mode) { return mode >= V_MODE_P && mode <= V_MODE_M; }

/* Sony's own four words for "it will flash". */
static int flash_fires(void)
{
    if (stored(P_FLASH_MODE) == V_FLASH_OFF) return 0;
    return stored(0x956cu) == 0xa7u || stored(0x956du) == 0xa7u || stored(0x972bu) == 0x22cu || stored(0x9730u) == 0x23du;
}

/* 0 = yes, otherwise the first reason why not (camera thread inside the hooks, and is_worker). */
static uint32_t judge(void)
{
    volatile struct is_state *s = S;
    uint8_t *ge = (uint8_t *)(uintptr_t)s->gfxeng;
    volatile struct pr_hub *h = pr_hub_find(ge);
    volatile uint32_t *o = lab_owner(ge);
    uint32_t v = o ? *o : 0u;
    if (h && h->slots[SHOT_LAB_SLOT]) return R_SHOT_LAB;
    if (v && v != LAB_WHO_MULTI) return v <= LAB_WHO_PRE ? R_BUSY_SHOT + v - 1u : R_BUSY_OTHER;
    if (rd32(is_api[A_SCREEN]) & ST_MOVIE) return R_MOVIE;
    if (stored(P_WB_MEASURE) == V_WB_MEASURE_ON) return R_WB;
    if (!in_pasm(stored(P_EXP_MODE))) return R_MODE;
    if (stored(P_INTERVAL) == V_INTERVAL_ON) return R_INTERVAL;
    v = stored(P_DRIVE);
    if (v != V_SINGLE && v != V_SELF_10 && v != V_SELF_2 && v != V_SELF_5) return R_DRIVE;
    if (stored(P_FORMAT) != V_JPEG) return R_FORMAT;
    v = stored(P_HDR);
    if (v != NONE && v != V_HDR_OFF) return R_HDR;
    v = stored(P_DRO);
    if (v >= V_DRO_AUTO && v <= V_DRO_LAST) return R_DRO;
    if (stored(P_PROFILE) == V_PROFILE_ON) return R_PROFILE;
    v = stored(P_EFFECT);
    if (v != NONE && v != V_EFFECT_OFF) return R_EFFECT;
    if (stored(P_SILENT) == V_SILENT_ON) return R_SILENT;
    v = stored(P_ISO_SET);
    if (v >= V_ISO_10 && v <= V_ISO_80) return R_ISO;
    if (flash_fires()) return R_FLASH;
    return s->slow;
}

/* What the user has chosen: FOUR, TWELVE or NIGHT. */
static uint32_t chosen(void) { return S->cfg[CFG_PHOTOS] < KINDS ? S->cfg[CFG_PHOTOS] + 1u : FOUR; }

/* ---------------- hooks: Sony's camera thread, a command for the image processor is being made ---------------- */

/* A number out of the message that the command is made from, NONE if it is not in there. */
static uint32_t asked(uint32_t msg, uint32_t id)
{
    uint32_t p = CALL(A_MSG_GET, uint32_t (*)(uint32_t, uint32_t))(msg, id);
    return p ? rd32(p) : NONE;
}

__attribute__((used, visibility("hidden"))) int is_cap_hook(uint32_t msg, volatile uint8_t *cmd, uint32_t seq)
{
    volatile struct is_state *s = S;
    __sync_fetch_and_add(&s->inside, 1u);
    int rc = is_cap_sony(msg, cmd, seq);
    if (!rc && s->magic == IS_MAGIC) {
        uint32_t view = asked(msg, P_VIEW);
        if (s->on && cmd[CMD_CAP_MODE] == CAP_ONE && cmd[CMD_CAP_FORMAT] == 0u && (view == V_VIEW_PHOTO || view == NONE) && !judge())
            cmd[CMD_CAP_MODE] = chosen() == NIGHT ? CAP_NIGHT : CAP_MULTI;
        s->caps++;
    }
    __sync_fetch_and_sub(&s->inside, 1u);
    return rc;
}

/* The ISO numbers of the menu (AUTO, 50 to 204800 and their thirds). Sony's list also has "ISO n with multi-shot noise
 * reduction": the UI would write one of those into the camera's stored settings, so they are never sent. */
static int menu_iso(uint32_t v)
{
    return (v >= 0x21u && v <= 0x4au) || (v >= 0x274u && v <= 0x277u) || (v >= 0x3fdu && v <= 0x3ffu) || (v >= 0x50eu && v <= 0x513u);
}

/* The thread sends the ISO that is set (iso_mine). If you turn the ISO in the very same moment, the thread's command can
 * come behind yours and undo it. So the hook keeps what you have set since the thread looked (iso_other); when the
 * thread's own command comes by and has another number, yours is lost, and the thread sends it again (iso_lost). */
__attribute__((used, visibility("hidden"))) int is_iso_hook(uint32_t msg, volatile uint8_t *cmd, uint32_t seq)
{
    volatile struct is_state *s = S;
    __sync_fetch_and_add(&s->inside, 1u);
    int rc = is_iso_sony(msg, cmd, seq);
    if (!rc && s->magic == IS_MAGIC) {
        if (s->on && chosen() == TWELVE && cmd[CMD_ISO_LEVEL] == 0u && !judge()) cmd[CMD_ISO_LEVEL] = 1u;
        uint32_t iso = asked(msg, P_ISO), mine = s->iso_mine;
        if (mine && iso == mine) {
            s->iso_lost = s->iso_other != iso ? s->iso_other : 0u;
            s->iso_mine = s->iso_other = 0u;
        } else if (menu_iso(iso)) {
            s->iso_other = mine ? iso : 0u;
            s->iso_lost = 0u;
        }
        s->isos++;
    }
    __sync_fetch_and_sub(&s->inside, 1u);
    return rc;
}

/* ---------------- thread ---------------- */

/* The ISO that is set, once more, in the menu's own form. 0 = on its way. */
static int send_iso(void)
{
    uint32_t iso, cmd[4], par[4];
    void *obj = CALL(A_OBJ_HANDLE, void *(*)(uint32_t))(OBJ_CAMERA);
    S->iso_other = 0u;
    S->iso_mine = NONE;                                              /* from here on the hook keeps what you set */
    __sync_synchronize();
    iso = S->iso_lost;
    if (!iso) iso = stored(P_ISO_SET);
    if (!obj || !menu_iso(iso)) { S->iso_mine = S->iso_lost = 0u; return -1; }
    S->iso_mine = iso;
    __sync_synchronize();
    CALL(A_MSG_CTOR, void (*)(void *, uint32_t, uint32_t))(cmd, MSG_CAT, MSG_SET_ISO);
    CALL(A_PUINT_CTOR, void (*)(void *, uint32_t))(par, ++S->relay);
    CALL(A_MSG_RELAY, void (*)(void *, uint32_t, const void *))(cmd, 1u, par);
    CALL(A_PUINT_DTOR, void (*)(void *))(par);
    CALL(A_PINT_CTOR, void (*)(void *, int32_t))(par, (int32_t)iso);
    CALL(A_MSG_ADD, void (*)(void *, uint32_t, const void *))(cmd, P_ISO, par);
    CALL(A_PINT_DTOR, void (*)(void *))(par);
    int rc = CALL(A_SEND_ASYNC, int (*)(void *, void *))(obj, cmd);
    CALL(A_MSG_DTOR, void (*)(void *))(cmd);
    if (rc) S->iso_mine = 0u;                                        /* it will not come by */
    return rc;
}

/* Is the shutter speed short enough? The camera model belongs to the UI thread, so it is read through the kernel: a place
 * that is gone gives an error and no crash. In P and A the camera moves the speed by itself; there a merged photo ends at
 * 0.8 s and comes back at 0.5 s, so that the mode does not flip to and fro. */
static uint32_t speed(int mem, uint32_t now)
{
    volatile struct is_state *s = S;
    uint32_t b[3] = { 0u, 0u, 0u }, at = s->camera, mode = stored(P_EXP_MODE);
    long n = at && mem >= 0 ? cs_sc6(NR_PREAD64, mem, (long)b, 12, 0, (long)(at + CAM_SHUTTER), 0) : 0;
    if (n != 12 || !(b[0] & 0xffu) || !b[2]) return now - s->speed_ms > 1000u ? R_SPEED : s->slow;
    s->speed_ms = now;
    if (b[1] == BULB_NUM) return R_BULB;
    if (mode == V_MODE_S || mode == V_MODE_M) return b[1] >= b[2] ? R_SLOW : R_OK;
    if (b[1] * 10u >= b[2] * 8u) return R_SLOW;
    return b[1] * 2u > b[2] && s->slow == R_SLOW ? R_SLOW : R_OK;
}

/* The image processor's state: the button is half-way down / it takes photos. */
static int path_half(uint32_t p) { return p == 0x11u || p == 0x3bu || p == 0x41u || p == 0x42u || p == 0x48u; }
static int path_shot(uint32_t p) { return p == 0x13u || p == 0x0bu || p == 0x2au || p == 0x3fu || p == 0x45u || p == 0x49u; }

static int covered(void)
{
    const volatile uint8_t *at = (const volatile uint8_t *)(uintptr_t)is_api[A_SCREEN];
    return (rd32(is_api[A_SCREEN]) & (ST_COVERED | ST_MOVIE)) || at[ST_PLAYING] || at[ST_REVIEW];
}

/* Sony repaints only what it has changed itself, so a new line or the end of the box needs a full repaint: Sony's own
 * counter, and a notice that wakes the UI loop (as in Shot Lab). Asked twice per change: two threads use the counter. */
static void repaint(void)
{
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)is_api[A_PAINT_N];
    uint32_t mgr = rd32(is_api[A_EV_MGR]);
    if (!mgr) return;
    if (*n < 2u) *n = 2u;
    void *ev = CALL(A_NEW, void *(*)(uint32_t))(0x10u);
    if (!ev) return;
    CALL(A_EV_CTOR, void (*)(void *, uint32_t, uint32_t, uint32_t))(ev, EV_KEY_NOTICE, 4u, 1u);
    CALL(A_EV_PUSH, void (*)(uint32_t, void *, uint32_t))(mgr, ev, 1u);
}

static void paint(uint32_t now, int hidden)
{
    volatile struct is_state *s = S;
    uint32_t look = s->show && !hidden ? s->line : 0u;
    if (look != s->painted) {
        s->painted = look;
        s->paint_left = 2u;
        s->paint_ms = now - 200u;
    }
    if (!s->paint_left || now - s->paint_ms < 200u) return;
    s->paint_left--;
    s->paint_ms = now;
    repaint();
}

#define TRY_AGAIN   800u         /* ms from one try to the next */
#define TRIES       4u           /* then only now and then */
#define OFF_LIMIT   5500u        /* OFF does not take longer than this */

static void *is_worker(void *arg)
{
    volatile struct is_state *s = S;
    uint8_t *ge = (uint8_t *)(uintptr_t)s->gfxeng;
    uint32_t me = my_tp(), now = cs_now_ms(), before, was = NONE, seen = 0u, tries = 0u, mine = 0u, left = 0u, going = 0u;
    uint32_t t_wrong = now, t_right = now - 1000u, t_cmd = now, t_sent = now, t_shot = now, t_off = now;
    (void)arg;
    if (!__sync_bool_compare_and_swap(&s->worker, 1u, me)) return (void *)0;
    int mem = (int)cs_sc3(CS_NR_OPEN, (long)"/proc/self/mem", CS_O_RDONLY_CLOEXEC, 0);
    note("ms_thread", rd32(s->pg_path + PATH_NOW));
    uint32_t nap = 50u;
    for (;; cs_sleep_ms(nap)) {
        if (s->worker != me) { if (mem >= 0) cs_sc3(CS_NR_CLOSE, mem, 0, 0); return (void *)0; }      /* a newer one is there */
        before = now;
        now = cs_now_ms();
        uint32_t on = s->on, path = rd32(s->pg_path + PATH_NOW), cap = rd32(s->pg_set + SET_CAP), level = rd32(s->pg_set + SET_LEVEL);
        s->slow = speed(mem, now);
        uint32_t why = on ? judge() : R_OFF, want = why ? ONE : chosen(), pasm = (uint32_t)in_pasm(stored(P_EXP_MODE));
        uint32_t have = cap == CAP_MULTI ? (level ? TWELVE : FOUR) : cap == CAP_NIGHT && pasm ? NIGHT : ONE;
        uint32_t half = (uint32_t)path_half(path), shot = (uint32_t)path_shot(path);
        /* 2 = not what it should be, 1 = only the level is still ours, or an ISO of yours got lost. The level only where the
         * ISO is yours (P/A/S/M), and nothing at all in movie mode. */
        uint32_t wrong = have != want ? 2u : (want != TWELVE && level && pasm) || s->iso_lost ? 1u : 0u;
        if (cap == CAP_MOVIE || why == R_MOVIE) wrong = 0u;
        if (want != was) { was = want; tries = 0u; t_wrong = now; }
        if (s->caps + s->isos != seen) { seen = s->caps + s->isos; t_cmd = now; }
        if (wrong) t_right = now;
        else { tries = 0u; t_wrong = now; }
        if (!on && !going) { going = 1u; nap = 20u; t_off = now; }
        if (s->iso_mine && now - t_sent > 1500u) s->iso_mine = 0u;   /* lost on the way: what comes next is not the thread's */

        /* Live view: go. Back to a normal photo also with the button half-way down, and in the end from everywhere. */
        uint32_t may = path == PATH_LIVE || (!want && have && half) || (going && now - t_off > 1500u);
        if (wrong && may && now - t_wrong >= (want ? 200u : 0u) && now - t_cmd >= (on ? 300u : 60u) &&
            (!tries || now - t_sent >= (tries < TRIES ? TRY_AGAIN : want ? 15000u : 2000u))) {
            int rc = send_iso();
            tries++;
            t_sent = now;
            note(want ? "ms_merge" : "ms_normal", (why << 24) | ((uint32_t)rc & 0xffu) << 16 | cap << 8 | (level & 0xfu) << 4 | (path & 0xfu));
        }

        /* While it takes the photos no other mod of ours moves the lens. */
        if (have && shot) {
            t_shot = now;
            if (!mine) mine = !lab_claim(ge, LAB_WHO_MULTI);
        } else if (mine && (path == PATH_LIVE || half || now - t_shot > 1000u)) {
            lab_release(ge, LAB_WHO_MULTI);
            mine = 0u;
        }
        if (going) {
            s->clean = !wrong && !s->iso_mine && now - t_right >= 150u && now - t_cmd >= 150u;      /* nothing is on its way any more */
            if (s->clean || s->quit || now - t_off > OFF_LIMIT) break;
            continue;
        }

        uint32_t line = why;
        if (have && (have == want || (want && half))) line = !mine ? L_ACTIVE_4 + have - FOUR : have == TWELVE ? L_TAKING_12 : L_TAKING_4;
        else if (have) line = L_MOMENT;
        else if (want) line = tries >= TRIES && now - t_sent >= TRY_AGAIN ? (cap ? L_ANOTHER : L_REFUSED) : half ? L_AGAIN : L_MOMENT;
        if (line != s->line) {
            s->line = line;
            left = 6000u;
            note("ms_line", line << 16 | (cap & 0xffu) << 8 | (path & 0xffu));
        }
        int hidden = covered();
        if (half || shot) left = left < 3000u ? 3000u : left;        /* and always while the finger is on the button */
        else if (!hidden) left = left > now - before ? left - (now - before) : 0u;
        s->show = left && *line_text(line);
        paint(now, hidden);
        nap = half || shot || wrong || s->paint_left || now - t_cmd < 1000u ? 50u : hidden ? 200u : 100u;    /* nothing going on: rest */
    }
    if (mine) lab_release(ge, LAB_WHO_MULTI);
    if (mem >= 0) cs_sc3(CS_NR_CLOSE, mem, 0, 0);
    note(s->clean ? "ms_thread_end" : "ms_thread_left", rd32(s->pg_set + SET_CAP));
    __sync_synchronize();
    __sync_bool_compare_and_swap(&s->worker, me, 0u);
    return (void *)0;
}

static int start_thread(void)
{
    volatile struct is_state *s = S;
    uint32_t tid = 0u;
    s->worker = 1u;
    __sync_synchronize();
    int rc = CALL(A_PTHREAD_CREATE, int (*)(uint32_t *, void *, void *(*)(void *), void *))(&tid, (void *)0, is_worker, (void *)0);
    if (rc) s->worker = 0u;
    else CALL(A_PTHREAD_DETACH, int (*)(uint32_t))(tid);
    return rc;
}

/* ---------------- the box (Sony's UI thread, inside GraphicsEngine::postRender) ---------------- */

static uint32_t camera_model(void)
{
    uint32_t all = rd32(is_api[A_MODELS]), list = all ? rd32(all + 0x18u) : 0u;
    uint32_t record = list ? CALL(A_MODEL_RECORD, uint32_t (*)(uint32_t, uint32_t))(list, 11u) : 0u;
    uint32_t camera = record ? rd32(record + 0x1cu) : 0u;
    return camera && rd32(camera) == is_api[A_CAMERA_CLASS] ? camera : 0u;
}

typedef struct { uint8_t r, g, b, a; } gpu_color_t;
typedef struct { int16_t x, y, w, h; } gpu_rect_t;
#define CANVAS_IN_SCENE 0x404u
#define BOX_Y 300                /* above the boxes of Pre-Capture (340) and Shot Lab (372) */

static void gpu_rect(void *canvas, int x, int y, int w, int h, const gpu_color_t *c)
{
    gpu_rect_t r = { (int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h };
    CALL(A_FILLRECT, void (*)(void *, const gpu_color_t *, const gpu_rect_t *))(canvas, c, &r);
}

__attribute__((used, visibility("hidden"))) void is_draw(void)
{
    volatile struct is_state *s = S;
    if (s->magic != IS_MAGIC || !s->on) return;
    s->camera = camera_model();
    if (!s->show || covered()) return;
    uint32_t line = s->line;
    const char *t = line_text(line);
    void *canvas = CALL(A_CANVAS, void *(*)(void))();
    if (!*t || !canvas) return;
    int in_scene = *((const volatile uint8_t *)canvas + CANVAS_IN_SCENE) & 1;
    CALL(A_SCISSOR, void (*)(int, int, int, int))(0, 0, 640, 480);
    if (!in_scene) CALL(A_BEGIN, void (*)(const void *))((const void *)0);
    static const gpu_color_t bg = { 0x10, 0x10, 0x14, 0xff }, fg = { 0xff, 0xff, 0xff, 0xff }, on = { 0xff, 0x8c, 0x1a, 0xff };
    int n = 0;
    while (t[n]) n++;
    int w = n * 12 + 16, x = (640 - w) / 2;
    gpu_rect(canvas, x, BOX_Y, w, 26, &bg);
    gpu_rect(canvas, x, BOX_Y, 4, 26, line >= L_ACTIVE_4 && line <= L_TAKING_12 ? &on : &fg);       /* orange = photos get merged */
    for (int i = 0; i < n; i++) {
        const uint8_t *g = cd_glyph(t[i]);
        for (int cx = 0; cx < 5; cx++)
            for (int ry = 0; ry < 7;) {
                if (!((g[cx] >> ry) & 1u)) { ry++; continue; }
                int a = ry;
                while (ry < 7 && ((g[cx] >> ry) & 1u)) ry++;
                gpu_rect(canvas, x + 10 + i * 12 + cx * 2, BOX_Y + 6 + a * 2, 2, (ry - a) * 2, &fg);
            }
    }
    if (!in_scene) CALL(A_END, void (*)(void))();
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */

/* The first bytes of every function in is_api, in its order: another firmware is refused. */
static const uint8_t STOCK[A_FUNCS][12] = {
    { 0xf8, 0xb5, 0x00, 0xaf, 0x10, 0x4c, 0x11, 0x4b, 0x7c, 0x44, 0xe6, 0x58 },
    { 0x2d, 0xe9, 0xf0, 0x41, 0x00, 0xf5, 0x56, 0x54, 0x48, 0x34, 0x05, 0x46 },
    { 0x80, 0xb5, 0x00, 0xaf, 0xbd, 0xe8, 0x80, 0x40, 0x30, 0xf0, 0xbb, 0xbc },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x68, 0xca, 0x8c, 0xe2, 0x94, 0xfe, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x69, 0xca, 0x8c, 0xe2, 0x18, 0xf4, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x67, 0xca, 0x8c, 0xe2, 0x30, 0xfa, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x67, 0xca, 0x8c, 0xe2, 0x5c, 0xf2, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x68, 0xca, 0x8c, 0xe2, 0xd4, 0xfe, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x68, 0xca, 0x8c, 0xe2, 0xd8, 0xf6, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x69, 0xca, 0x8c, 0xe2, 0xa8, 0xf8, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x66, 0xca, 0x8c, 0xe2, 0xf8, 0xfa, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x6a, 0xca, 0x8c, 0xe2, 0x10, 0xf8, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x6a, 0xca, 0x8c, 0xe2, 0x48, 0xf8, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x68, 0xca, 0x8c, 0xe2, 0xb8, 0xf1, 0xbc, 0xe5 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x69, 0xca, 0x8c, 0xe2, 0x70, 0xfb, 0xbc, 0xe5 },
    { 0xb0, 0xb5, 0x04, 0x46, 0x41, 0x60, 0x00, 0xaf, 0x02, 0x72, 0x43, 0x72 },
    { 0x2d, 0xe9, 0xf0, 0x41, 0x84, 0xb0, 0x04, 0x46, 0x02, 0xaf, 0x08, 0x46 },
    { 0x11, 0xc6, 0x8f, 0xe2, 0x6a, 0xca, 0x8c, 0xe2, 0x78, 0xf8, 0xbc, 0xe5 },
    { 0x03, 0x4b, 0x04, 0x4a, 0x7b, 0x44, 0x80, 0xb5, 0x00, 0xaf, 0x9b, 0x58 },
    { 0x90, 0xf8, 0x31, 0x32, 0xb0, 0xb5, 0x05, 0x46, 0x00, 0xaf, 0x9b, 0xb1 },
    { 0x02, 0x48, 0x80, 0xb5, 0x78, 0x44, 0x00, 0x68, 0x00, 0xaf, 0x80, 0xbd },
    { 0x2d, 0xe9, 0xf0, 0x47, 0x86, 0xb0, 0x04, 0xaf, 0x99, 0x46, 0x04, 0x46 },
    { 0x90, 0xb5, 0x83, 0xb0, 0x04, 0x46, 0x00, 0xaf, 0xfb, 0xf7, 0x5e, 0xff },
    { 0x80, 0xb5, 0x00, 0xaf, 0xfb, 0xf7, 0x45, 0xff, 0x03, 0x68, 0x5b, 0x69 },
    { 0x2d, 0xe9, 0xf0, 0x41, 0x82, 0xb0, 0x0d, 0x46, 0x02, 0xaf, 0x04, 0x46 },
    { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x18, 0x78, 0x00, 0x38 },
    { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x1a, 0x78, 0x0a, 0xb1 },
    { 0x90, 0xb5, 0x85, 0xb0, 0x00, 0xaf, 0x07, 0xf1, 0x10, 0x03, 0x00, 0xf1 },
    { 0xf0, 0xb5, 0x0d, 0x46, 0x87, 0xb0, 0x67, 0x49, 0x00, 0x26, 0x02, 0xaf },
};

/* NONE = this is the firmware the mod was made for, else the number of the first function that differs. */
static uint32_t stranger(void)
{
    for (uint32_t k = 0u; k < A_FUNCS; k++) {
        const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(is_api[k] & ~1u);
        if (k == A_EV_PUSH && p[0] == 0xdfu && p[1] == 0xf8u) continue;      /* Recipe Lab is ON: the loader's jump stands there */
        for (uint32_t i = 0u; i < 12u; i++) if (p[i] != STOCK[k][i]) return k;
    }
    return NONE;
}

/* Cached read-only page of /dev/mem: the image processor's variables are Normal write-back memory (no O_SYNC). */
static uint32_t map_page(uint32_t pa)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, 0x1000, 1 /* PROT_READ */, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) || !m ? 0u : (uint32_t)m;
}

static void unmap(void)
{
    volatile struct is_state *s = S;
    uint32_t a = s->pg_set, b = s->pg_path;
    s->pg_set = s->pg_path = 0u;
    if (a) cs_sc3(CS_NR_MUNMAP, (long)a, 0x1000, 0);
    if (b) cs_sc3(CS_NR_MUNMAP, (long)b, 0x1000, 0);
}

static void refuse(uint32_t rec, const char *tag, uint32_t v)
{
    volatile struct is_state *s = S;
    s->on = 0u;
    s->magic = 0u;
    if (s->gfxeng) lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_MULTI);
    s->gfxeng = 0u;
    unmap();
    note(tag, v);
    mod_show_err(rec, IS_NAME, (uint32_t)(uintptr_t)&refuse & ~1u);
}

/* rec: the loader's record of this mod, so that the MODS page can say ERR (mod_shown.h, mod_off_kept.h). */
__attribute__((used)) void is_on(int on, uint32_t rec)
{
    volatile struct is_state *s = S;
    uint32_t k = stranger();
    (void)on;
    s->magic = 0u;
    if (k != NONE) { refuse(rec, "ms_refused", k); return; }
    s->pg_set = map_page(PG_SET);
    s->pg_path = map_page(PG_PATH);
    if (!s->pg_set || !s->pg_path) { refuse(rec, "ms_nomem", s->pg_set); return; }
    k = rd32(s->pg_set + SET_CAP) << 16 | rd32(s->pg_set + SET_LEVEL) << 8 | rd32(s->pg_set + SET_FORMAT);
    if (rd32(s->pg_set + SET_CAP) > 0x1eu || rd32(s->pg_set + SET_LEVEL) > 1u || rd32(s->pg_set + SET_FORMAT) > 2u ||
        stored(P_DRIVE) == NONE || stored(P_ISO_SET) == NONE) { refuse(rec, "ms_strange", k); return; }
    uint8_t *ge = CALL(A_GE_INST, uint8_t *(*)(void))();
    s->camera = camera_model();
    s->slow = R_SPEED;
    s->speed_ms = cs_now_ms() - 2000u;
    s->relay = 0x5c000000u;
    s->on = 1u;
    __sync_synchronize();
    s->magic = IS_MAGIC;
    __sync_synchronize();
    if (!ge || !lab_hub_register(ge, LAB_SLOT_MULTI, (uint32_t)(uintptr_t)&is_draw)) { refuse(rec, "ms_nohub", (uint32_t)(uintptr_t)ge); return; }
    s->gfxeng = (uint32_t)(uintptr_t)ge;
    int rc = start_thread();
    if (rc) { refuse(rec, "ms_nothread", (uint32_t)rc); return; }
    note("ms_on", k | chosen() << 24);
}

__attribute__((used)) void is_off(int on, uint32_t rec)
{
    volatile struct is_state *s = S;
    uint32_t here = (uint32_t)(uintptr_t)&refuse & ~1u;
    (void)on;
    mod_off_again(rec, IS_NAME, here);
    if (s->magic != IS_MAGIC) return;
    s->clean = s->quit = 0u;
    s->on = 0u;                                                      /* from here on the hooks change nothing */
    __sync_synchronize();
    lab_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, LAB_SLOT_MULTI);
    *(volatile uint8_t *)(uintptr_t)is_api[A_PAINT_N] = 2u;          /* wipe the box off the screen */
    if (!s->worker) start_thread();                                  /* OFF once more after one that did not work */
    for (int i = 0; i < 600 && s->worker; i++) cs_sleep_ms(10);      /* the thread brings the normal photo back and ends */
    s->quit = 1u;
    for (int i = 0; i < 50 && s->worker; i++) cs_sleep_ms(10);
    if (!s->clean && mod_off_kept(rec, IS_NAME, IS_AGAIN, here)) {
        note("ms_off_left", rd32(s->pg_set + SET_CAP));
        return;
    }
    s->magic = 0u;
    __sync_synchronize();
    for (int i = 0; i < 50 && s->inside; i++) cs_sleep_ms(10);
    note(s->worker ? "ms_off_busy" : "ms_off", s->caps << 16 | (s->isos & 0xffffu));
    cs_sleep_ms(20);
    if (!s->worker) unmap();
}
