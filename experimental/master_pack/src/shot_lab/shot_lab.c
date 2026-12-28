/* shot_lab.c - Shot Lab for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only.
 *
 * One press of the shutter button, a whole set of pictures. Modes:
 *   Focus stack     the first picture is yours; the mod then moves focus one step and takes the next one, and so on.
 *                   At the end focus goes back to where it started. With "Shots" on "1 per press" it only moves focus after
 *                   every picture you (or Sony's Interval Shooting) take; MENU ends that.
 *   HDR bracket     the same picture darker and brighter: 0, -, +, --, ++ ... in whole EV. In M with a fixed ISO the mod
 *                   turns the shutter speed dial, otherwise (P, A, S) the exposure compensation. Ends where the camera does.
 *   HDR stack       three exposures at every focus position.
 *   Photo series    the same picture again and again (night composites, "live ND" averages, hand-held super-resolution;
 *                   with Sony's Single Bracketing it runs the whole bracket).
 *   Bulb timer      with the shutter speed on BULB: hold the shutter button half-way for 2 s and let go. The exposure
 *                   starts a second later and ends by itself.
 *   Focus pull      movie mode: the trash button (C4) stores point A, then point B, then runs between them over the
 *                   chosen time with Sony's own focus-transition engine.
 *
 * A half press, any other button, a turn of the mode dial or the power switch stops a running set. While a set runs the
 * camera is held in MF: Sony refuses focus steps in every AF mode, and the camera must not refocus. Your AF mode comes back
 * afterwards, and so does your exposure. A lens whose own switch is on MF cannot be moved at all.
 *
 * How it works
 *   sl_on_event   sees every UI event inside EventManager::push (libObj +0x863fac): your buttons, and the camera's own
 *                 reports "picture started" and "live view is back". It runs with Sony's queue lock held, so it only sets
 *                 flags: no syscalls, no calls into Sony code.
 *   sl_on_saved   runs after every saved picture (hook at the top of WriteStillComp, libObj +0x8cb0f8): counts.
 *   sl_worker     one thread while the mod is ON. It takes a picture the way Sony's infrared remote does: it posts the
 *                 remote's shutter event and Sony's own code does the rest. Pressing the shutter button in software does
 *                 nothing: the real one is wired to the camera processor (Sony calls it "spinal reflex"), so the UI ignores
 *                 it (pvt_ActionExeCaptureStart, libObj +0x723e6c, STS_SPINAL = 1).
 *                 If the remote's event brings no picture, and always for the bulb timer, it sends the four commands of
 *                 Sony's self-timer instead: STILL_LOCK, STILL_CAPTURE_START, STILL_UNLOCK, STILL_CAPTURE_STOP. The core only
 *                 takes those while the button's wire is switched off, so it is, for that long (sl_keeps_wire_off stops
 *                 Sony's UI from switching it on again).
 *                 Focus and the shutter speed dial go through Sony's commands as well (FOCUS_DRIVE, SYNC_SHUT_DRIVE).
 *                 All traced in the emulator, 4.04.
 *   ui_serve      what only Sony's UI thread may do, asked for by the thread: read Sony's numbers (exposure mode, shutter
 *                 speed, compensation, ISO), set the compensation, lock the exposure. None of it is stored in the camera.
 *   sl_draw       a one-line status box, drawn with Sony's GPU calls through the shared postRender hub (slot 4). Sony
 *                 only repaints the parts of the screen it changed, so a new text or the end of the box asks for a full
 *                 repaint through Sony's own counter (GraphicsSystem_gemini.cpp, libObj +0x12f3430).
 *
 * Log: /tmp_bt/mods/shot_lab.log
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/lab_hub.h"
#include "../cinema_common/cinema_draw.h"
#include "../mod_common/mod_shown.h"

#define SL_LOG      "/tmp_bt/mods/shot_lab.log"
#define SL_MAGIC    0x31424c53u   /* "SLB1" */
#define SL_HUB_SLOT 4u

/* ---------------- settings (MODS menu, written by the loader to __smod_bss + 0) ---------------- */
enum { CFG_MODE, CFG_SHOTS, CFG_SIZE, CFG_STEPS, CFG_DIR, CFG_HDR, CFG_PAUSE, CFG_TIME, CFG_N };
enum { M_STACK, M_HDR, M_BOTH, M_SERIES, M_BULB, M_PULL, M_N };
enum { DIR_FAR, DIR_NEAR, DIR_BOTH };
#define ENDLESS 999u
static const uint16_t T_SHOTS[6]   = { 1, 3, 5, 9, 20, ENDLESS };    /* 1 = one per press: the mod only moves focus */
static const uint8_t  T_STEPS[6]   = { 1, 2, 3, 4, 6, 10 };
static const uint16_t T_PAUSE_S[6] = { 0, 1, 2, 5, 10, 30 };
static const uint8_t  T_TIME[6]    = { 1, 2, 4, 8, 15, 30 };         /* bulb: minutes, focus pull: seconds */

/* How far one step of each size moves the lens, from av-cam's own table (4.04, VA 0x6430e9f0, index = size). */
static const uint16_t STEP_COEF[7] = { 36, 96, 256, 675, 1783, 4702, 12413 };

/* ---------------- events (id at +4 of the event; buttons: press = base + 2, release = base + 1) ---------------- */
#define EV_KEY_NOTICE   0x150701a0u   /* Sony posts this right before every key event (keeps the camera awake) */
#define EV_NOTHING      EV_KEY_NOTICE /* what a swallowed key event is turned into: a notice nothing acts on */
#define EV_S1_PRESS     0x15010022u   /* the shutter button, half and full press */
#define EV_S1_RELEASE   0x15010021u
#define EV_S2_PRESS     0x15010032u
#define EV_S2_RELEASE   0x15010031u
#define EV_TRASH_PRESS  0x15010102u
#define EV_TRASH_REL    0x15010101u
#define EV_MENU         0x15010112u
#define EV_POWER        0x15010010u   /* power switch: +2 = off, +1 = on */
#define EV_MODE_DIAL    0x15070050u   /* posted when the mode dial starts to turn */
#define EV_REMOTE       0x15020012u   /* infrared remote: SHUTTER pressed. The still view then takes one picture */
#define EV_REMOTE_CABLE 0x15020202u   /* the same button of a cable remote and of a Bluetooth remote */
#define EV_REMOTE_BT    0x150703b2u
#define EV_LIVE         0x31008500u   /* the camera: EE_START, live view runs (again) */
#define EV_LOCKED       0x31008501u   /* STILL_LOCK, exposure and focus measured */
#define EV_STARTED      0x31008503u   /* STILL_CAPTURE_START */
#define EV_FAILED       0x310085e4u   /* NOTIFY_CAPTURE_FAIL: a commanded picture that did not start */
/* Buttons that stop a set. Those before the 0 can open something on the screen: the box goes away until the next half press. */
static const uint32_t STOP_KEY[] = {
    0x15010062u, 0x15010072u, 0x15010082u, 0x15010092u, 0x150100a2u,      /* centre, up, down, right, left */
    0x150100f2u, EV_TRASH_PRESS, EV_MENU, 0x15010122u,                    /* Play, trash, MENU, Fn */
    0x150102e2u, 0x150103a2u, 0x150103b2u, 0x150103e2u, 0x15010462u,      /* C1, C1, C2, C3, multi-selector */
    0u, 0x15010052u, 0x15010142u, 0x15010192u, 0x15010342u, 0x15010432u,  /* movie, AEL, AF-ON (two ids), focus hold */
};

/* ---------------- firmware functions (shot_lab_trampoline.S; moved to the live library bases by the loader) ---- */
enum { A_EV_CTOR, A_EV_PUSH, A_EV_MGR, A_NEW, A_OBJ_HANDLE, A_MSG_CTOR, A_MSG_CTOR0, A_MSG_DTOR, A_MSG_ADD, A_MSG_RELAY,
       A_PINT_CTOR, A_PINT_DTOR, A_PUINT_CTOR, A_PUINT_DTOR, A_SEND_SYNC, A_SEND_ASYNC, A_PTHREAD_CREATE, A_PTHREAD_DETACH,
       A_GE_INST, A_POSTRENDER, A_CANVAS, A_SCISSOR, A_BEGIN, A_END, A_FILLRECT, A_PAINT_ASK, A_PAINT_DONE, A_PAINT_N,
       A_INH_INFO, A_MSG_GET, A_MSG_GET_T, A_BOOL_GET, A_ARRAY_GET, A_AWAKE, A_PBOOL_CTOR, A_PBOOL_DTOR, A_CAM_INFO, A_PCHAR_CTOR, A_PCHAR_DTOR, A_N };
extern const uint32_t sl_api[] __attribute__((visibility("hidden")));
enum { V_FOCUS_ACT, V_FOCUS_SET, V_AF_KIND, V_GETTERS, V_LIST_CTOR = V_GETTERS, V_LIST_DTOR, V_MODEL, V_FIND, V_SET_BIAS, V_SET_AEL, V_N };
extern const uint32_t sl_vu_api[] __attribute__((visibility("hidden")));

/* camera object messages (libObj: ActionExeFocusDrive 0x49f12c, ActionExeShotTransition 0x4a6fb4 ... 0x4a75a8) */
#define OBJ_CAMERA      8u
#define MSG_CAT         0x3100u
#define MSG_FOCUS_DRIVE 0x650au
#define P_DRIVE_DIR     0x95deu
#define P_DRIVE_SIZE    0x95ddu
#define V_DRIVE_MINUS   0x135
#define V_DRIVE_PLUS    0x136
#define MSG_FOCUS_MODE  0x7564u       /* Sony's own "set focus mode" (prv_ActionSetFocusMode 0x4a57f0) */
#define P_FOCUS_MODE    0x95dfu
#define V_FOCUS_MF      0x137
static const uint16_t AF_KIND[9] = { 0, 0x138, 0x139, 0x13a, 0x13b, 0x13c, 0x13d, 0x408, 0xb47 };  /* 0x468900 */
#define MSG_WIRE        0x7512u       /* SET_SPINAL_REFLEX (Sony's sender: 0x710e90) */
#define P_WIRE_S1       0x9513u
#define P_WIRE_S2       0x9514u
#define MSG_LOCK        0x7506u       /* a picture without the button (Sony: 0x7214c4, 0x71f9d8, 0x723708, 0x720c08, 0x720a64) */
#define P_LOCK          0x99aeu
#define V_LOCK          0x489         /* LOCK_TRIGGER_USER */
#define MSG_S1_STATE    0x6532u
#define P_S1_STATE      0x9f28u
#define V_S1_OFF        0xb3f
#define V_S1_ON         0xb40
#define MSG_START       0x750au
#define P_START         0x9836u
#define V_START         0x31d         /* START_TRIGGER_USER */
#define MSG_UNLOCK      0x7508u
#define P_UNLOCK        0x99afu
#define V_UNLOCK        0x48b
#define MSG_STOP        0x750cu
#define P_STOP          0x9837u
#define V_STOP          0x31f
#define MSG_TR_MODE     0x7650u
#define P_TR_MODE       0x988au
#define V_TR_OFF        0x361
#define V_TR_STORE      0x362
#define V_TR_EXEC       0x364
#define MSG_TR_STORE    0x7652u
#define P_TR_STORE      0x98b6u
#define V_TR_STORE_A    0x3bd
#define MSG_TR_RUN      0x7656u
#define P_TR_RUN        0x98b9u
#define V_TR_RUN_A      0x3c1
#define P_TR_TIME       0x98b8u

#define MSG_SHUT_DRIVE  0x6504u       /* SYNC_SHUT_DRIVE: the shutter speed dial, so many clicks (pvt_SetShutterDrive 0x49c46c) */
#define P_SHUT_CLICKS   0x9574u       /* 8 bits, signed */

/* Sony's UI model "@M00B": information number, value number (the getters of viewUnified2 ask the same way) */
#define I_EXP_MODE      0x0fu, 0x12cu /* CmnViewModelWrpCameraExposureMode::getExposureModeActVal */
#define I_SHUT_NUM      0x35u, 0x1b8u /* CmnViewModelWrpCameraShutter::getShutterSpeed, ...Denom */
#define I_SHUT_DEN      0x35u, 0x1b9u
#define I_BIAS          0x33u, 0x1aeu /* CmnViewModelWrpCameraExposureBias::getExposureBias, ...Step */
#define I_BIAS_STEP     0x33u, 0x1b1u /* 1 = 1/4, 2 = 1/3, 3 = 1/2 EV */
#define I_BIAS_SW       0x33u, 0x1abu
#define I_ISO           0x48u, 0x1f4u /* the ISO the user has chosen (WrapperIso::getIso), 0 = AUTO */
#define I_AEL           0x42u, 0x1e2u /* CmnViewModelWrpCameraAel::getAel: 0 = locked, 1 = off, 2 = spot */

/* Sony's "inhibited features": libSysDef holds a table of which conditions switch which feature off (sm_refTbl), and the
 * camera object answers 0xa000 to a command whose feature is off (InhFeatureCheck, libObj +0xb2a60c). */
#define RC_INHIBITED    0xa000
#define INH_FOCUS_DRIVE 0x346u        /* off in every AF mode, and with the lens's own switch on MF */
#define INH_SHOT_TRANS  0x410u
#define CND_LENS_ON_MF  0x913u        /* "NID_LENS_AF_POSSIBLE uc_AFMF_sw_State" = 1 */
#define INH_WORDS       193

/* av-cam variables, read only (PA = VA - 0x60000000) */
#define PG_PATH    0x04339000u        /* +0xe28 current camera path (2 = photo live view), +0xebc AF state */
#define PG_LENS    0x0430e000u        /* +0xa18 u16 lens position 0..0x7fff */
#define PG_TRANS   0x0467c000u        /* +0xd97 run state, +0xd99 target, +0xd9b mode (0 off 1 store 2 check 3 run) */

#define HOLD_RESET_MS 900u
#define ARM_MS        2000u           /* bulb timer: how long to hold the half press */
#define START_MS      60000u          /* how long to go on trying when the camera takes no picture (buffer full ...) */

struct sl_state {
    uint8_t  cfg[8];           /* the loader writes the chosen option indices here */
    uint32_t magic;
    uint32_t on;
    uint32_t worker;           /* 1 while the thread lives */
    uint32_t worker_tp;        /* its thread pointer (log only) */
    /* written by the hooks */
    uint32_t saves;            /* picture files written since ON */
    uint32_t starts, photos;   /* pictures begun / over (live view back), as the camera reports them */
    uint32_t busy;             /* 1 = between the two */
    uint32_t locks, fails;     /* "exposure measured" / "capture failed" reports */
    uint32_t trig;             /* full presses that may start a set */
    uint32_t trig_photos, trig_saves;   /* the counts at that press */
    uint32_t half, full;       /* half / full press held right now */
    uint32_t cancel;
    uint32_t ab_press, ab_rel; /* trash button presses / releases in movie mode */
    uint32_t show;             /* 1 = the status box is wanted */
    uint32_t hide;             /* 1 = a menu or playback may be open: draw nothing until the next half press */
    uint32_t power, off;       /* 1 = the power switch was moved / it stands on OFF */
    /* worker */
    uint32_t run;              /* 0 idle, 1 waiting for the first picture, 2 running */
    uint32_t done, total;
    uint32_t relay;
    int32_t  net;              /* focus steps away from the start (of the size in use) */
    uint32_t ab_state;         /* focus pull: 0 nothing stored, 1 A stored, 2 A and B stored */
    uint32_t ab_at;            /* 0 = at A, 1 = at B */
    uint32_t pg_path, pg_lens, pg_trans;
    uint32_t path_idle;        /* the camera path while nothing goes on = normal live view */
    uint32_t moved, stuck;     /* the lens position was seen to change (2 = "+" makes it smaller) / moves in a row without a change */
    uint32_t home, ref, ref_c; /* the lens position at the start / the longest move for its steps: position, sum of STEP_COEF */
    uint32_t went;             /* sum of STEP_COEF of all steps since the start: the way back is never longer */
    uint32_t locked;           /* focus mode to put back after a set (value of P_FOCUS_MODE), 0 = nothing changed */
    uint32_t fm_ok, fm_act, fm_set, fm_kind, fm_ms;   /* focus mode as Sony's UI reports it, read on the UI thread */
    uint32_t fm_ask;           /* 1 = ask for it now, even during a set */
    uint32_t gfxeng;
    uint32_t awake_ms;         /* when Sony's sleep timer was last wound up */
    uint32_t wire_off, wire_ms;   /* 1 = the mod has switched the shutter button's wire off: it has to come back / last try */
    uint32_t tail;             /* 1 = one picture per press: a series is going on, MENU or the mode dial ends it */
    uint32_t unl;              /* your AF mode has been sent back, but nobody could check yet: 1 + number of questions since */
    uint32_t lost;             /* the lens did not get back to where a stack started: say so at the next half press too */
    uint32_t pull_ok;          /* focus pull: the shared word is ours, so the trash button is too */
    uint32_t ui_op;            /* UI_*: something for the UI thread to do, then 0 */
    int32_t  ui_arg;
    uint32_t ex_mode, ex_num, ex_den, ex_bias, ex_step, ex_sw, ex_iso, ex_ael;
    uint32_t ael;              /* 1 = the mod has locked the exposure */
    uint32_t way;              /* how this camera takes a picture: 0 not known yet, W_REMOTE, W_COMMANDS */
    uint32_t ex_owed;          /* what has to be put back: 0 nothing, X_BIAS, X_TIME */
    int32_t  ex_base;          /* where it was: the compensation / log2 of the shutter speed */
    int32_t  ex_net, ex_dir;   /* dial clicks away from there / +1 when a click makes the picture brighter */
    uint32_t ex_per_ev;        /* clicks (steps) per EV */
    uint32_t ex_ms, ex_tries;  /* the last try to put it back / how many failed since you last touched the camera */
    uint32_t touch;            /* counts half presses, power switch and mode dial */
    uint32_t ex_sent;          /* when the last dial click was sent */
    uint32_t no_events;        /* 1 = this camera saved a picture without reporting its start: go by the files */
    uint32_t paint_ok, painted, paint_left, paint_ms;   /* full repaints: what the screen was last asked to show */
    uint32_t text_ver;         /* odd while the text is being changed */
    char     text[44];
    uint32_t err;
};
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct sl_state *)(uintptr_t)__smod_bss)
_Static_assert(sizeof(struct sl_state) <= 512, "sl_state must fit --bss 512 (build_shot_lab.py)");

static inline uint32_t rd32(uint32_t a) { return *(const volatile uint32_t *)(uintptr_t)a; }
static inline uint32_t my_tp(void) { uint32_t r; __asm__ volatile("mrc p15, 0, %0, c13, c0, 3" : "=r"(r)); return r; }

/* ---------------- hooks ---------------- */

/* After WriteStillComp was entered: one more picture saved. */
__attribute__((used, visibility("hidden"))) void sl_on_saved(void)
{
    if (S->magic == SL_MAGIC) __sync_fetch_and_add(&S->saves, 1u);
}

static int in_movie(void)
{
    uint32_t pg = S->pg_path, p = pg ? rd32(pg + 0xe28u) : 0u;
    return p == 8u || p == 9u;
}

/* A picture of yours is about to be taken: it may start a set. */
static void trigger(void)
{
    volatile struct sl_state *s = S;
    if (in_movie()) return;
    s->trig_photos = s->photos;
    s->trig_saves = s->saves;
    __sync_synchronize();
    s->trig++;
}

/* Every UI event on its way into the queue (Sony's lock is held: flags only). ev+4 = id. */
__attribute__((used, visibility("hidden"))) void sl_on_event(volatile uint32_t *ev)
{
    volatile struct sl_state *s = S;
    if (s->magic != SL_MAGIC || !s->on || !ev) return;
    uint32_t id = ev[1], mode = s->cfg[CFG_MODE];
    switch (id) {
    case EV_STARTED:
        if (s->busy) s->photos++;                                    /* no live view in between: the one before is over */
        s->busy = 1u;
        s->starts++;
        return;
    case EV_LIVE:
        if (s->busy) { s->busy = 0u; s->photos++; }
        return;
    case EV_LOCKED:
        s->locks++;
        return;
    case EV_FAILED:
        s->fails++;
        return;
    case EV_REMOTE:
    case EV_REMOTE_CABLE:
    case EV_REMOTE_BT:
        if (my_tp() == s->worker_tp) return;                         /* the mod's own */
        s->show = 1u;
        s->hide = 0u;
        if (s->run == 2u) s->cancel = 1u;
        else trigger();
        return;
    case EV_MODE_DIAL:
        s->touch++;
        s->hide = 1u;
        if (s->run || s->tail) s->cancel = 1u;
        return;
    case EV_POWER + 1u:
    case EV_POWER + 2u:
        s->touch++;
        s->hide = 1u;
        s->off = id == EV_POWER + 2u;
        s->power = 1u;
        s->half = s->full = 0u;
        if (s->run) s->cancel = 1u;
        return;
    case EV_S1_PRESS:
        s->touch++;
        s->half = 1u;
        s->show = 1u;
        s->hide = 0u;
        if (s->run == 2u && mode != M_BULB) s->cancel = 1u;          /* a timed bulb ends with a full press */
        return;
    case EV_S1_RELEASE:
        s->half = 0u;
        return;
    case EV_S2_PRESS:
        s->full = 1u;
        if (s->run == 2u) s->cancel = 1u;
        else trigger();
        return;
    case EV_S2_RELEASE:
        s->full = 0u;
        return;
    case EV_TRASH_REL:
        if (mode == M_PULL && s->ab_press != s->ab_rel) { ev[1] = EV_NOTHING; s->ab_rel = s->ab_press; }
        return;
    default:
        break;
    }
    if ((id & 0xffff0000u) != 0x15010000u) return;
    if (id == EV_TRASH_PRESS && mode == M_PULL && s->pull_ok && in_movie()) {
        ev[1] = EV_NOTHING;
        s->ab_press++;
        s->show = 1u;
        s->hide = 0u;
        return;
    }
    for (uint32_t i = 0u, opens = 1u; i < sizeof(STOP_KEY) / sizeof(STOP_KEY[0]); i++) {
        if (!STOP_KEY[i]) opens = 0u;
        if (STOP_KEY[i] != id) continue;
        if (opens) s->hide = 1u;
        if (s->run || (id == EV_MENU && s->tail)) s->cancel = 1u;
        return;
    }
}

/* Sony's UI wants the shutter button's wire back as soon as it hears that it is off, and at the start of every picture
 * (pvt_SetSpinalReflex, libObj +0x711078, 31 callers). Its own rule says no while the self-timer is on; this hook says no
 * while the mod takes pictures. 1 = no. */
__attribute__((used, visibility("hidden"))) uint32_t sl_keeps_wire_off(uint32_t on)
{
    volatile struct sl_state *s = S;
    return on && s->magic == SL_MAGIC && s->on && s->run && s->wire_off;
}

/* ---------------- worker helpers ---------------- */

static void say(const char *a, uint32_t n, const char *b, uint32_t m, const char *c)
{
    volatile struct sl_state *s = S;
    char t[44];
    int k = 0;
    const char *part[3] = { a, b, c };
    uint32_t num[2] = { n, m };
    for (int p = 0; p < 3; p++) {
        for (const char *q = part[p]; q && *q && k < 42; q++) t[k++] = *q;
        if (p < 2 && num[p] != ~0u) {
            char d[10];
            int dn = 0;
            uint32_t v = num[p];
            do { d[dn++] = (char)('0' + v % 10u); v /= 10u; } while (v && dn < 10);
            while (dn && k < 42) t[k++] = d[--dn];
        }
    }
    int same = 1;
    for (int i = 0; i < 44; i++) if (s->text[i] != (i < k ? t[i] : 0)) same = 0;
    if (same) return;
    s->text_ver++;
    __sync_synchronize();
    for (int i = 0; i < 44; i++) s->text[i] = i < k ? t[i] : 0;
    __sync_synchronize();
    s->text_ver++;
}
#define NONE (~0u)

static void post_event(uint32_t id)
{
    uint32_t mgr = rd32(sl_api[A_EV_MGR]);
    void *ev = mgr ? ((void *(*)(uint32_t))(uintptr_t)sl_api[A_NEW])(0x10u) : (void *)0;
    if (!ev) return;
    ((void (*)(void *, uint32_t, uint32_t, uint32_t))(uintptr_t)sl_api[A_EV_CTOR])(ev, id, 4u, 1u);
    ((void (*)(uint32_t, void *, uint32_t))(uintptr_t)sl_api[A_EV_PUSH])(mgr, ev, 1u);
}

/* The box changed or went away: have Sony repaint the whole screen, both buffers. The counter is the one Sony's display
 * code adds 2 to after the panel was switched; the UI loop repaints everything while it is not 0 and counts it down. The
 * notice wakes that loop. Asked twice per change, in case the two threads touch the counter at the same moment. */
static void repaint(void)
{
    volatile uint8_t *n = (volatile uint8_t *)(uintptr_t)sl_api[A_PAINT_N];
    if (!S->paint_ok) return;
    if (*n < 2u) *n = 2u;
    post_event(EV_KEY_NOTICE);
}

static void paint_tick(void)
{
    volatile struct sl_state *s = S;
    uint32_t want = (s->show || s->run) && !s->hide ? s->text_ver + 1u : 0u, now = cs_now_ms();
    if (want != s->painted) { s->painted = want; s->paint_left = 2u; }
    else if (!s->paint_left || now - s->paint_ms < 200u) return;
    s->paint_left--;
    s->paint_ms = now;
    repaint();
}

/* While the thread waits: keep the screen right, and no power save in the middle of a set. */
static void tick(void)
{
    volatile struct sl_state *s = S;
    paint_tick();
    if (!s->run || cs_now_ms() - s->awake_ms < 5000u) return;
    s->awake_ms = cs_now_ms();
    ((void (*)(void))(uintptr_t)sl_api[A_AWAKE])();
}

/* Sleep in short slices; 0 = stop now (mod OFF or cancelled). */
static int nap(uint32_t ms)
{
    uint32_t t0 = cs_now_ms();
    while (S->on && !S->cancel) {
        tick();
        uint32_t left = ms - (cs_now_ms() - t0);
        if ((int32_t)left <= 0) return 1;
        cs_sleep_ms(left > 20u ? 20 : (long)left);
    }
    return 0;
}

/* One command to the camera object. Types: 'i' int, 'u' unsigned, 'b' bool, 'c' 8 bits signed. */
struct par { uint32_t id; int32_t v; char t; };

static int cam_send(uint32_t msg, const struct par *p, int n, int sync)
{
    typedef void (*ctor2_t)(void *, uint32_t, uint32_t);
    typedef void (*ctor1_t)(void *, uint32_t);
    typedef void (*fn1_t)(void *);
    typedef void (*add_t)(void *, uint32_t, const void *);
    uint32_t cmd[4], reply[4], par[4];
    void *obj = ((void *(*)(uint32_t))(uintptr_t)sl_api[A_OBJ_HANDLE])(OBJ_CAMERA);
    if (!obj) return -1;
    ((ctor2_t)(uintptr_t)sl_api[A_MSG_CTOR])(cmd, MSG_CAT, msg);
    if (sync) ((fn1_t)(uintptr_t)sl_api[A_MSG_CTOR0])(reply);
    if (msg != MSG_START && msg != MSG_STOP) {                       /* Sony sends these two without a running number */
        ((ctor1_t)(uintptr_t)sl_api[A_PUINT_CTOR])(par, ++S->relay);
        ((add_t)(uintptr_t)sl_api[A_MSG_RELAY])(cmd, 1u, par);
        ((fn1_t)(uintptr_t)sl_api[A_PUINT_DTOR])(par);
    }
    for (int i = 0; i < n; i++) {
        int k = p[i].t == 'u' ? A_PUINT_CTOR : p[i].t == 'b' ? A_PBOOL_CTOR : p[i].t == 'c' ? A_PCHAR_CTOR : A_PINT_CTOR;
        ((ctor1_t)(uintptr_t)sl_api[k])(par, (uint32_t)p[i].v);
        ((add_t)(uintptr_t)sl_api[A_MSG_ADD])(cmd, p[i].id, par);
        ((fn1_t)(uintptr_t)sl_api[k + 1])(par);                      /* each destructor follows its constructor */
    }
    int rc = sync ? ((int (*)(void *, void *, void *))(uintptr_t)sl_api[A_SEND_SYNC])(obj, cmd, reply)
                  : ((int (*)(void *, void *))(uintptr_t)sl_api[A_SEND_ASYNC])(obj, cmd);
    if (sync) ((fn1_t)(uintptr_t)sl_api[A_MSG_DTOR])(reply);
    ((fn1_t)(uintptr_t)sl_api[A_MSG_DTOR])(cmd);
    return rc;
}

/* With two values: an int and one of type t2, or two bools. */
static int cam_cmd(uint32_t msg, uint32_t p1, int32_t v1, uint32_t p2, int32_t v2, char t2, int sync)
{
    struct par p[2] = { { p1, v1, t2 == 'b' ? 'b' : 'i' }, { p2, v2, t2 } };
    return cam_send(msg, p, p2 ? 2 : 1, sync);
}

static int cam1(uint32_t msg, uint32_t p, int32_t v, int sync) { return cam_cmd(msg, p, v, 0u, 0, 0, sync); }

/* Why a feature is switched off right now: 0 = it is not, otherwise the number of a condition that does it. */
static uint32_t blocked_by(uint32_t feature)
{
    uint32_t msg[4], cond = 0u;
    ((void (*)(void *))(uintptr_t)sl_api[A_MSG_CTOR0])(msg);
    ((void (*)(uint32_t, void *, uint32_t))(uintptr_t)sl_api[A_INH_INFO])(feature, msg, 1u);
    const void *p = ((const void *(*)(const void *, uint32_t))(uintptr_t)sl_api[A_MSG_GET])(msg, 0x1000u);
    if (p && (((uint32_t (*)(const void *))(uintptr_t)sl_api[A_BOOL_GET])(p) & 0xffu)) {
        cond = NONE;
        p = ((const void *(*)(const void *, uint32_t, uint32_t))(uintptr_t)sl_api[A_MSG_GET_T])(msg, 0x1001u, 0x26u);
        const uint32_t *w = p ? ((const uint32_t *(*)(const void *))(uintptr_t)sl_api[A_ARRAY_GET])(p) : (const uint32_t *)0;
        for (int i = 0; w && i < INH_WORDS && cond == NONE; i++) {
            uint32_t v = i ? w[i] : w[i] & ~1u;                      /* bit 0 only says "any" */
            for (uint32_t b = 0u; v && b < 32u; b++) if ((v >> b) & 1u) { cond = (uint32_t)i * 32u + b; break; }
        }
        if (w && ((w[CND_LENS_ON_MF >> 5] >> (CND_LENS_ON_MF & 31u)) & 1u)) cond = CND_LENS_ON_MF;
    }
    ((void (*)(void *))(uintptr_t)sl_api[A_MSG_DTOR])(msg);
    return cond;
}

static uint32_t lens_pos(void)
{
    uint32_t pg = S->pg_lens;
    return pg ? *(const volatile uint16_t *)(uintptr_t)(pg + 0xa18u) : 0u;
}

/* One focus step: size 1 (finest) .. 7, dir +1 / -1. av-cam handles one step per picture frame, so leave 60 ms. Refused
 * while the camera is still busy with something (or not in MF yet): try again for up to 3 s. */
static int focus_step(int dir, uint32_t size)
{
    int rc;
    for (uint32_t i = 0u;; i++) {
        rc = cam_cmd(MSG_FOCUS_DRIVE, P_DRIVE_DIR, dir > 0 ? V_DRIVE_PLUS : V_DRIVE_MINUS, P_DRIVE_SIZE, (int32_t)size, 'i', 1);
        if (rc != RC_INHIBITED || i >= 30u || !S->on || S->cancel) break;
        if (!i) cs_log(SL_LOG, "sl_wait_focus", blocked_by(INH_FOCUS_DRIVE));
        cs_sleep_ms(100);
    }
    cs_sleep_ms(60);
    return rc;
}

/* The lens position once it stands still: another one than was, three times the same. Without any change after ms: was. */
static uint32_t lens_still(uint32_t was, uint32_t ms)
{
    uint32_t t0 = cs_now_ms(), v = lens_pos(), same = 0u, dt;
    while (S->on && same < 3u && (dt = cs_now_ms() - t0) < (v != was ? 1000u : ms)) {
        cs_sleep_ms(20);
        uint32_t n = lens_pos();
        same = n == v && n != was ? same + 1u : 0u;
        v = n;
    }
    return v;
}

/* n steps of one size. 0 = done, 1 = the lens is at the end of its range (it did move before, and three moves in a row
 * changed nothing), -1 = refused. */
static int focus_move(int dir, uint32_t size, uint32_t n)
{
    volatile struct sl_state *s = S;
    uint32_t a = lens_pos();
    for (uint32_t i = 0; i < n && s->on; i++) {
        int rc = focus_step(dir, size);
        if (rc) {
            s->err = blocked_by(INH_FOCUS_DRIVE);
            cs_log(SL_LOG, "sl_focus_err", (uint32_t)rc);
            cs_log(SL_LOG, "sl_blocked", s->err);
            return -1;
        }
        s->net += dir;
        s->went += STEP_COEF[size];
    }
    uint32_t c = n * STEP_COEF[size], b = lens_still(a, s->moved || s->went == c ? 500u : 120u);
    cs_log(SL_LOG, "sl_lens", (a << 16) | b);
    if (a != b) {
        uint32_t d = a > b ? a - b : b - a;
        if ((uint64_t)d * s->ref_c >= (uint64_t)s->ref * c) { s->ref = d; s->ref_c = c; }
        s->moved = (b > a) == (dir > 0) ? 1u : 2u;
        s->stuck = 0u;
        return 0;
    }
    if (!n || !s->moved || ++s->stuck < 3u) return 0;
    s->net -= dir * (int32_t)(n * 3u);                               /* those steps did not happen */
    return 1;
}

/* MF while the mod takes its pictures: a half press then cannot refocus. Nothing to do if the camera is in MF. */
static void focus_lock(void)
{
    volatile struct sl_state *s = S;
    uint32_t kind = s->fm_kind;
    if (s->locked || !s->fm_ok || s->fm_act == 1u || s->fm_set == 1u || kind < 1u || kind > 8u) return;
    s->locked = AF_KIND[kind];                                       /* before it is sent: "busy" (-1) can mean that it still comes */
    int rc = cam_cmd(MSG_FOCUS_MODE, P_FOCUS_MODE, V_FOCUS_MF, 0u, 0, 0, 0);
    cs_log(SL_LOG, "sl_lock", (kind << 16) | ((uint32_t)rc & 0xffffu));
    cs_sleep_ms(250);
}

/* 1 = Sony's UI says that the camera is in an AF mode. */
static int af_is_back(void)
{
    S->fm_ask = 1u;
    repaint();
    for (int k = 0; k < 10 && S->fm_ask; k++) cs_sleep_ms(30);
    return !S->fm_ask && S->fm_set == 2u;
}

/* Your own AF mode again. Sony's UI is asked afterwards whether it took (sl_draw, on the UI thread); if it did not, the
 * command is sent again. With the power switch off it is sent once and checked at the next half press. -1 = still MF. */
static int focus_unlock(void)
{
    volatile struct sl_state *s = S;
    uint32_t want = s->locked;
    if (!want) return 0;
    if (s->unl && s->on && !s->power && af_is_back()) { s->locked = s->unl = 0u; return 0; }   /* sent before, with the power off */
    for (int i = 0; i < 3; i++) {
        s->unl = 1u;
        int rc = cam_cmd(MSG_FOCUS_MODE, P_FOCUS_MODE, (int32_t)want, 0u, 0, 0, 0);
        cs_log(SL_LOG, "sl_unlock", (want << 16) | ((uint32_t)rc & 0xffffu));
        for (int k = 0; k < 10; k++) {
            if (s->on && s->power) return 0;
            if (!s->on || !s->gfxeng || !s->paint_ok) { s->locked = s->unl = 0u; return 0; }
            cs_sleep_ms(80);
            s->fm_ask = 1u;
            repaint();
            cs_sleep_ms(70);
            if (!s->fm_ask && s->fm_set == 2u) { s->locked = s->unl = 0u; return 0; }
        }
    }
    s->locked = s->unl = 0u;
    cs_log(SL_LOG, "sl_af_lost", want);
    return -1;
}

/* A new stack starts here. */
static void focus_from_here(void)
{
    S->home = lens_pos();
    S->net = 0;
    S->moved = S->stuck = S->ref = S->ref_c = S->went = 0u;
}

/* Back to the start with as few moves as possible: the biggest size that still fits, then the next one (each size moves
 * about 2.64 times the one below). Ends within half of the finest step. Steps beyond the end of the lens never happened, so
 * the lens position says how far it is; the count of steps only if the position never changed. -1 = a step was refused. */
static int focus_home(uint32_t size)
{
    volatile struct sl_state *s = S;
    uint32_t left = (uint32_t)(s->net < 0 ? -s->net : s->net) * STEP_COEF[size], still = 0u, most = s->went + 2u * STEP_COEF[6];
    int by = s->net < 0 ? 1 : -1;
    for (uint32_t z = 6u; z >= 1u && s->on && still < 5u; z--)
        for (int first = 0; s->on && still < 5u;) {
            uint32_t need = z > 1u ? STEP_COEF[z] : STEP_COEF[1] / 2u, at = lens_pos(), d = at > s->home ? at - s->home : s->home - at;
            if (s->moved) by = (at < s->home) == (s->moved == 1u) ? 1 : -1;
            if (s->moved ? (uint64_t)d * s->ref_c < (uint64_t)s->ref * need || !d : left < need) break;
            if (first && by != first) break;                         /* passed it: smaller steps now */
            if (most < STEP_COEF[z]) { still = 5u; break; }          /* further than it ever went: that position means something else */
            most -= STEP_COEF[z];
            first = by;
            if (focus_step(by, z)) { cs_log(SL_LOG, "sl_home_err", blocked_by(INH_FOCUS_DRIVE)); return -1; }
            left = left > STEP_COEF[z] ? left - STEP_COEF[z] : 0u;
            still = lens_still(at, s->moved ? 500u : 20u * z) == at && s->moved ? still + 1u : 0u;
        }
    s->net = 0;
    uint32_t at = lens_pos(), d = at > s->home ? at - s->home : s->home - at;
    cs_log(SL_LOG, "sl_home", at);
    return s->on && s->moved && (uint64_t)d * s->ref_c > (uint64_t)s->ref * STEP_COEF[2] ? -1 : 0;   /* accepted, but nothing moved */
}

/* av-cam's path word tells live view from everything else. path_idle = its value while nothing was going on. */
static uint32_t path_now(void) { return S->pg_path ? rd32(S->pg_path + 0xe28u) : 0u; }
static int path_live(void) { return path_now() == S->path_idle; }

/* Until the last picture is over, nobody holds the button and the camera has been still for 200 ms, so that focus never
 * moves during an exposure. Goes on when a set was stopped: the picture still has to end. 1 = yes, 0 = mod OFF,
 * -1 = not within ms. */
static int wait_rest(uint32_t ms)
{
    volatile struct sl_state *s = S;
    uint32_t t0 = cs_now_ms(), last = ~0u;
    for (uint32_t ok = 0u; ok < 10u;) {
        if (!s->on) return 0;
        if (cs_now_ms() - t0 >= ms) return -1;
        tick();
        cs_sleep_ms(20);
        uint32_t p = path_now();
        ok = p == last && !s->half && !s->full && (s->starts ? !s->busy : path_live()) ? ok + 1u : 0u;
        last = p;
    }
    if (s->starts) s->path_idle = last;
    return 1;
}

/* Until a picture is over: the camera reports "live view is back" (photos counts up), or a file was written and the camera
 * has been in live view for a second without that report. 1 = over, 0 = stopped, -1 = nothing begun within start_ms or not over within ms. */
static int wait_photo(uint32_t photos, uint32_t saves, uint32_t start_ms, uint32_t ms)
{
    volatile struct sl_state *s = S;
    uint32_t t0 = cs_now_ms(), rest = 0u;
    while (s->photos == photos) {
        rest = s->saves != saves && (s->path_idle ? path_live() : !s->busy) ? rest + 1u : 0u;
        if (rest >= 50u) { if (s->busy) { s->busy = 0u; s->photos++; } break; }
        if (!s->on || (s->cancel && !s->busy)) return 0;
        if (s->cancel) say("STOPPING AFTER THIS PHOTO", NONE, 0, NONE, 0);
        uint32_t dt = cs_now_ms() - t0;
        if (dt >= ms || (dt >= start_ms && !s->busy && s->saves == saves)) return -1;
        tick();
        cs_sleep_ms(20);
    }
    return wait_rest(15000u) ? 1 : 0;
}

/* The shutter button is wired straight to the camera core ("spinal reflex"). While that wire is on, the core answers the
 * commands below with CAPTURE_FAIL (seen in the emulator), so Sony switches it off for its own self-timer. The mod does the
 * same for the length of a set and puts it back at every end of one. If Sony has it off already, it is left alone.
 * Sony's camera object notes what the core has confirmed: one byte for the half press, one for the full press. */
static int core_wire(void)
{
    const volatile uint8_t *c = ((const volatile uint8_t *(*)(void))(uintptr_t)sl_api[A_CAM_INFO])();
    return c[0x98] && c[0xb8];
}

static int finger(void) { return S->half || S->full; }

static void wire(int on)
{
    volatile struct sl_state *s = S;
    if ((on && !s->wire_off) || core_wire() == on) { if (on) s->wire_off = 0u; return; }
    if (on && (s->off || (finger() && cs_now_ms() - s->wire_ms < 5000u))) return;          /* the thread's loop tries again */
    uint32_t t0 = s->wire_ms = cs_now_ms();
    s->wire_off = 1u;
    int rc = cam_cmd(MSG_WIRE, P_WIRE_S1, on, P_WIRE_S2, on, 'b', 0);
    while (!rc && core_wire() != on && cs_now_ms() - t0 < 500u) cs_sleep_ms(5);
    if (core_wire() != on) cs_log(SL_LOG, on ? "sl_wire_on_err" : "sl_wire_off_err", (uint32_t)rc);
    else if (on) s->wire_off = 0u;
}

static void wire_back(void) { S->wire_ms = cs_now_ms(); wire(1); }

enum { W_NONE, W_REMOTE, W_COMMANDS };

/* The four commands of Sony's self-timer. hold = leave the "button" down (bulb), otherwise the camera takes exactly one, in
 * continuous drive too. 0 = sent, 1 = stopped, else refused. */
static int by_commands(int hold)
{
    volatile struct sl_state *s = S;
    uint32_t locks = s->locks, t0;
    wire(0);
    t0 = cs_now_ms();
    int rc = cam1(MSG_LOCK, P_LOCK, V_LOCK, 0);
    cam1(MSG_S1_STATE, P_S1_STATE, V_S1_ON, 1);
    while (!rc && s->locks == locks && cs_now_ms() - t0 < (s->no_events ? 500u : 1500u) && nap(10u)) ;
    int go = s->on && !s->cancel;
    if (go) rc = cam1(MSG_START, P_START, V_START, 0);
    cam1(MSG_UNLOCK, P_UNLOCK, V_UNLOCK, 0);
    if (!hold || !go || rc) cam1(MSG_STOP, P_STOP, V_STOP, 0);
    cam1(MSG_S1_STATE, P_S1_STATE, V_S1_OFF, 1);
    return go ? rc : 1;
}

/* Begins a picture. As long as none has worked yet it tries the two ways in turns, later the other one after three failures.
 * While the camera is busy (buffer full ...) it goes on for up to a minute. 1 = it has started, 0 = stopped, -1 = it does
 * not start. */
static int begin_photo(int hold)
{
    volatile struct sl_state *s = S;
    uint32_t first = cs_now_ms(), tries = 0u;
    while (finger() && cs_now_ms() - first < 5000u && nap(20u)) ;    /* first let go of the button */
    while (nap(tries ? 500u : 0u)) {
        uint32_t starts = s->starts, fails = s->fails, way = s->way, t0;
        if (hold || s->no_events || (!s->wire_off && !core_wire())) way = W_COMMANDS;      /* or Sony's self-timer is on: the remote would start it */
        else if (way == W_NONE) way = tries & 1u ? W_COMMANDS : W_REMOTE;
        else if ((tries / 3u) & 1u) way ^= W_REMOTE ^ W_COMMANDS;
        int rc = 0;
        tries++;
        if (way == W_REMOTE) { if (s->wire_off) wire_back(); post_event(EV_REMOTE); }
        else if ((rc = by_commands(hold)) == 1) return 0;
        if (!rc && s->no_events) return 1;
        t0 = cs_now_ms();
        while (!rc && s->starts == starts && s->fails == fails && s->on && cs_now_ms() - t0 < (s->way ? 4000u : 2500u)) { tick(); cs_sleep_ms(10); }
        if (s->starts != starts) {
            if (!hold && way != s->way) { s->way = way; cs_log(SL_LOG, "sl_way", way); }
            return 1;
        }
        cs_log(SL_LOG, "sl_nostart", (way << 24) | (tries << 16) | ((uint32_t)rc & 0xffffu));
        if (hold && !rc) cam1(MSG_STOP, P_STOP, V_STOP, 0);
        if (cs_now_ms() - first >= START_MS) return -1;
    }
    return 0;
}

/* ---------------- exposure ---------------- */

enum { UI_NONE, UI_READ, UI_BIAS, UI_AEL };
enum { AEL_ON, AEL_OFF };
enum { X_NONE, X_BIAS, X_TIME };                                     /* turned with the compensation / the shutter speed dial */
enum { EXP_P = 1, EXP_A, EXP_S, EXP_M };                             /* as Sony's UI counts them (read in the emulator) */
#define NO_TIME   0x7fff
#define LATE_MS   5000u          /* so long the camera may take to show a new exposure (seen in the emulator: over 3 s) */
#define SETTLE_MS 700u           /* it has moved: so long without another change means it is there */

static int32_t lg(uint32_t v)                                        /* log2 of v > 0, in 1/64 */
{
    uint32_t top = 31u - (uint32_t)__builtin_clz(v), m = top > 15u ? v >> (top - 15u) : v << (15u - top);
    int32_t r = (int32_t)top * 64;
    for (int32_t bit = 32; bit; bit >>= 1) {
        m = (m * m) >> 15;
        if (m >= 0x10000u) { m >>= 1; r += bit; }
    }
    return r;
}

/* Have the UI thread do something (ui_serve). 0 = no answer. */
static int on_ui(uint32_t op, int32_t arg)
{
    volatile struct sl_state *s = S;
    if (!s->fm_ok || !s->gfxeng || !s->paint_ok) return 0;
    s->ui_arg = arg;
    __sync_synchronize();
    s->ui_op = op;
    for (int i = 0; i < 60 && s->on; i++) {
        if (i % 15 == 0) repaint();
        cs_sleep_ms(10);
        if (!s->ui_op) return 1;
    }
    s->ui_op = UI_NONE;
    return 0;
}

static int expo_read(void) { return on_ui(UI_READ, 0); }

#define BULB_NUM 0xffffu                                             /* Sony's numerator for BULB */

/* The shutter speed in clicks of the dial, counted from 1 s, longer = more. Sony's numbers are rounded ones (1/60 is really
 * 1/64, 1/10 is 1/11), so take the nearest click. BULB is one click past 30 s. */
static int32_t shutter(void)
{
    uint32_t n = S->ex_num, d = S->ex_den;
    if (n == BULB_NUM) return 5 * (int32_t)S->ex_per_ev + 1;
    if (!n || !d || n == NONE || d == NONE) return NO_TIME;
    return ((lg(n) - lg(d)) * (int32_t)S->ex_per_ev + 32) >> 6;
}

static int route(void)
{
    uint32_t m = S->ex_mode;
    if (m < EXP_P || m > EXP_M || S->ex_step < 1u || S->ex_step > 3u || S->ex_iso == NONE || S->ex_num == BULB_NUM) return X_NONE;
    return m == EXP_M && S->ex_iso ? X_TIME : X_BIAS;                 /* ISO 0 = AUTO */
}

/* A command that the camera may refuse while it is busy: try for up to 3 s. */
static int send_busy(uint32_t msg, const struct par *p, int n, int sync)
{
    int rc;
    for (uint32_t i = 0u; (rc = cam_send(msg, p, n, sync)) == RC_INHIBITED && (S->on ? i < 30u && !S->cancel : i < 15u); i++) cs_sleep_ms(100);
    if (rc) cs_log(SL_LOG, "sl_expo_err", (uint32_t)rc);
    return rc;
}

static int send_clicks(int32_t n)
{
    struct par p = { P_SHUT_CLICKS, n, 'c' };
    int rc = n ? send_busy(MSG_SHUT_DRIVE, &p, 1, 1) : 0;
    if (n && !rc) S->ex_sent = cs_now_ms();
    if (!rc) S->ex_net += n;
    return rc;
}

/* Steps >= 0 to whole EV, rounded down (the processor has no divide instruction). */
static int32_t whole_ev(int32_t steps)
{
    return (steps * (S->ex_per_ev == 4u ? 0x4000 : S->ex_per_ev == 3u ? 0x5556 : 0x8000)) >> 16;
}

/* How many steps the camera is away from where you left it, brighter = more. */
static int32_t expo_off(void)
{
    int32_t v = S->ex_owed == X_BIAS ? (int32_t)S->ex_bias : shutter();
    return v == NO_TIME ? NO_TIME : v - S->ex_base;
}

/* Until the camera shows that many steps, twice in a row. A busy camera shows a change seconds after the command, so "not
 * yet" is not "lost": 0 = it moved away from was and settled somewhere else, or nothing moved for ms. -1 = no answer (power
 * off, mod OFF): what the model said last is old then. */
static int expo_is(int32_t steps, int32_t was, uint32_t ms)
{
    uint32_t t0 = cs_now_ms(), good = 0u;
    do {
        if (!expo_read()) {                                          /* the UI thread is busy: not yet; the power or the mod is off: nobody knows */
            if (!S->on || S->off || S->power || cs_now_ms() - t0 >= ms) return -1;
            cs_sleep_ms(50);
            continue;
        }
        int32_t v = expo_off();
        good = v == steps ? good + 1u : 0u;
        if (good >= 2u) return 1;
        if (v != was) { was = v; t0 = cs_now_ms(); ms = SETTLE_MS; }
        cs_sleep_ms(50);
    } while (S->on && cs_now_ms() - t0 < ms);
    return S->on ? 0 : -1;
}

/* Which way does the dial turn? One click and a look at what it did; at the end of the range (nothing happens) one the other
 * way. */
static int learn_dial(void)
{
    volatile struct sl_state *s = S;
    s->ex_net = 0;
    s->ex_dir = 0;
    for (int32_t click = 1; click >= -1 && !s->ex_dir; click -= 2) {
        if (send_clicks(click)) return 0;
        if (expo_is(NO_TIME, 0, LATE_MS) < 0) return 0;              /* no answer: steer finds out */
        int32_t d = expo_off();
        if (d == NO_TIME) return 0;
        if (d) { s->ex_dir = (d > 0) == (click > 0) ? 1 : -1; s->ex_net = click; }
        else s->ex_net = 0;                                          /* that click did not count */
    }
    return s->ex_dir != 0;
}

static int expose_back(void);

/* Get ready to change the exposure: how, and how far can it go each way (whole EV)? */
static int expo_begin(int32_t *lo, int32_t *hi)
{
    volatile struct sl_state *s = S;
    if (s->ex_owed && !expose_back()) return X_NONE;                 /* an older change first, or its base would be lost */
    if (!expo_read()) return X_NONE;
    int r = route();
    s->ex_per_ev = s->ex_step == 1u ? 4u : s->ex_step == 2u ? 3u : 2u;
    s->ex_base = r == X_BIAS ? (int32_t)s->ex_bias : shutter();
    s->ex_net = 0;
    cs_log(SL_LOG, "sl_expo_mode", (s->ex_mode << 20) | ((s->ex_iso & 0xffu) << 8) | ((s->ex_sw & 0xfu) << 4) | (s->ex_step & 0xfu));
    cs_log(SL_LOG, "sl_expo_time", (s->ex_num << 16) | (s->ex_den & 0xffffu));
    cs_log(SL_LOG, "sl_expo_base", (uint32_t)s->ex_base);
    if (r == X_NONE || s->ex_base == NO_TIME) return X_NONE;
    if (r == X_BIAS) {
        *lo = whole_ev(5 * (int32_t)s->ex_per_ev + s->ex_base);
        *hi = whole_ev(5 * (int32_t)s->ex_per_ev - s->ex_base);
    } else {
        *lo = whole_ev(13 * (int32_t)s->ex_per_ev + s->ex_base);     /* 1/8000 = 13 EV below 1 s, 30 s = 5 EV above */
        *hi = whole_ev(5 * (int32_t)s->ex_per_ev - s->ex_base);
        s->ex_owed = X_TIME;
        if (!learn_dial()) return X_NONE;
    }
    s->ex_owed = (uint32_t)r;
    return r;
}

/* That many steps away from your exposure, one try. 1 = the camera shows it. */
static int steer(int32_t want)
{
    volatile struct sl_state *s = S;
    int32_t was = expo_off(), n = s->ex_dir ? want * s->ex_dir - s->ex_net : was == want || was == NO_TIME ? 0 : 1;   /* way not known: one click */
    int rc = s->ex_owed == X_BIAS ? !on_ui(UI_BIAS, s->ex_base + want) : send_clicks(n);
    int r = rc ? -1 : expo_is(want, was, LATE_MS);
    if (r > 0) return 1;
    int32_t off = expo_off();
    cs_log(SL_LOG, "sl_expo_off", ((uint32_t)want << 16) | ((uint32_t)off & 0xffffu));
    if (!r && s->ex_owed == X_TIME && off != NO_TIME) {
        if (n && was != NO_TIME && off != was) s->ex_dir = (off > was) == (n > 0) ? 1 : -1;    /* which way did it really turn? */
        s->ex_net = off * s->ex_dir;                                 /* clicks got lost: count from what it shows */
    }
    return 0;
}

/* Your exposure plus ev. */
static int expose(int32_t ev)
{
    volatile struct sl_state *s = S;
    int ok = 0;
    for (int i = 0; i < 3 && !ok && s->on && !s->cancel; i++) ok = steer(ev * (int32_t)s->ex_per_ev);
    cs_log(SL_LOG, ok ? "sl_ev" : "sl_ev_err", ((uint32_t)ev << 16) | (S->ex_owed == X_BIAS ? S->ex_bias & 0xffffu : (uint32_t)shutter() & 0xffffu));
    return ok;
}

/* Your own exposure again. Dial clicks only count in M, so with the mode dial moved it waits until M is back. When the mod is
 * being switched off, the UI thread waits for us and cannot answer: the dial goes back without looking, sl_off does the
 * rest. 1 = done. */
static int expose_back(void)
{
    volatile struct sl_state *s = S;
    int ok = 0;
    s->ex_ms = cs_now_ms();
    s->ex_tries++;
    if (!s->ex_owed) return 1;
    if (s->off) return 0;
    if (!s->on) ok = s->ex_owed == X_TIME && s->ex_mode == EXP_M && !send_clicks(-s->ex_net);
    else if (s->ex_owed == X_TIME && (!expo_read() || s->ex_mode != EXP_M)) return 0;
    else if (s->ex_owed == X_TIME && !s->ex_dir && cs_now_ms() - s->ex_sent < LATE_MS) return 0;   /* a click may still show up: ask again later */
    else for (int i = 0; i < 3 && !ok && s->on && !s->off; i++) ok = steer(0);
    cs_log(SL_LOG, "sl_expo_back", (uint32_t)ok);
    if (!ok) return 0;
    s->ex_owed = 0u;
    s->ex_net = 0;
    return 1;
}

/* All pictures of a stack or series with the same exposure: Sony's own AE lock (the star on the screen). Not needed in M
 * with a fixed ISO, and yours is left alone. */
static void hold_ae(void)
{
    volatile struct sl_state *s = S;
    if (expo_read() && route() == X_BIAS && s->ex_ael == AEL_OFF) {
        s->ael = 1u;                                                 /* noted first: a late answer still has to be undone */
        on_ui(UI_AEL, AEL_ON);
    }
    cs_log(SL_LOG, "sl_ae_hold", (s->ex_mode << 8) | (s->ex_ael << 4) | s->ael);
}

static void free_ae(void)
{
    if (S->ael && !S->off && S->on && on_ui(UI_AEL, AEL_OFF)) S->ael = 0u;
}

/* The exposures of a bracket: yours, then darker and brighter in turns, up to lo and hi EV. The last one on each side may be
 * a smaller step if the camera goes no further. */
static uint32_t bracket(int8_t *out, uint32_t n, int32_t ev, int32_t lo, int32_t hi)
{
    uint32_t k = 1u;
    int32_t last[2] = { 0, 0 };
    out[0] = 0;
    for (uint32_t e = 1u; e < n; e++) {
        uint32_t up = !(e & 1u);
        int32_t v = (int32_t)((e + 1u) / 2u) * ev, lim = up ? hi : lo;
        if (v > lim) v = lim;
        if (v <= last[up]) continue;
        last[up] = v;
        out[k++] = (int8_t)(up ? v : -v);
    }
    return k;
}

static int shoot(uint32_t ms)
{
    uint32_t photos = S->photos, saves = S->saves;
    int r = begin_photo(0);
    return r == 1 ? wait_photo(photos, saves, ms, ms) : r;
}

static void lens_on_mf(void) { say("CANNOT MOVE FOCUS: SET LENS SWITCH TO AF", NONE, 0, NONE, 0); }

static void refused(uint32_t done)
{
    if (S->err == CND_LENS_ON_MF) lens_on_mf();
    else say("FOCUS REFUSED AT ", done, S->err ? " - CODE " : 0, S->err ? S->err : NONE, 0);
}

static const char *mode_name(uint32_t m)
{
    return m == M_STACK ? "FOCUS STACK " : m == M_HDR ? "HDR " : m == M_BOTH ? "HDR STACK " : "SERIES ";
}

/* How many pictures (HDR stack: focus positions) the chosen number means in this mode. */
static uint32_t shots(void)
{
    uint32_t n = T_SHOTS[S->cfg[CFG_SHOTS] % 6u], m = S->cfg[CFG_MODE];
    if (n == 1u && m != M_STACK) return 3u;
    return m == M_HDR && n > 9u ? 9u : n;
}

static int one_per_press(void) { return S->cfg[CFG_MODE] == M_STACK && S->cfg[CFG_SHOTS] % 6u == 0u; }
static uint32_t hdr_step(void) { return S->cfg[CFG_HDR] % 3u + 1u; }

/* Focus Lab moves the lens too, Multi Shot and Pre-Capture take pictures: whoever starts first goes on until the end. 1 = it is ours. */
static int lens_ours(void)
{
    uint32_t who = lab_claim((uint8_t *)(uintptr_t)S->gfxeng, LAB_WHO_SHOT);
    if (!who) return 1;
    say(lab_busy(who), NONE, 0, NONE, 0);
    return 0;
}

static void progress(uint32_t mode, uint32_t done, uint32_t total)
{
    if (total >= ENDLESS) say(mode_name(mode), done, 0, NONE, 0);
    else say(mode_name(mode), done, "/", total, 0);
}

static void idle_text(void)
{
    uint32_t m = S->cfg[CFG_MODE], n = shots(), t = T_TIME[S->cfg[CFG_TIME] % 6u];
    if (m == M_BULB) say("BULB ", t, " MIN - HOLD HALF PRESS 2 S", NONE, 0);
    else if (m == M_PULL) say(S->ab_state == 0u ? "PULL: TRASH = SET A" : S->ab_state == 1u ? "PULL: TRASH = SET B" : "PULL READY: TRASH = GO", NONE, 0, NONE, 0);
    else if (one_per_press()) {
        if (S->done) say("STEP EACH SHOT ", S->done, " - MENU ENDS IT", NONE, 0);
        else say("STEP EACH SHOT - PRESS SHUTTER", NONE, 0, NONE, 0);
    }
    else if (m == M_HDR) say("HDR ", n, " X ", hdr_step(), " EV - PRESS SHUTTER");
    else if (m == M_BOTH && n < ENDLESS) say("HDR STACK ", n, " X ", 3u, " - PRESS SHUTTER");
    else if (n >= ENDLESS) say(m == M_STACK ? "FOCUS STACK TO THE END - PRESS SHUTTER" : m == M_BOTH ? "HDR STACK TO THE END - PRESS SHUTTER" : "SERIES NO LIMIT - PRESS SHUTTER", NONE, 0, NONE, 0);
    else say(mode_name(m), n, " - PRESS SHUTTER", NONE, 0);
}

static void no_hdr(void)
{
    if (S->ex_mode < EXP_P || S->ex_mode > EXP_M) say("HDR NEEDS THE DIAL ON P/A/S/M", NONE, 0, NONE, 0);
    else if (S->ex_num == BULB_NUM) say("HDR DOES NOT WORK WITH BULB", NONE, 0, NONE, 0);
    else say("HDR: CAMERA KEEPS ITS EXPOSURE", NONE, 0, NONE, 0);
}

/* ---------------- the modes ---------------- */

static void run_set(uint32_t mode)
{
    volatile struct sl_state *s = S;
    int stack = mode == M_STACK || mode == M_BOTH, hdr = mode == M_HDR || mode == M_BOTH;
    uint32_t want = shots(), places = mode == M_HDR ? 1u : want, each = 1u, asked = 1u, size = (s->cfg[CFG_SIZE] % 6u) + 1u;
    uint32_t steps = T_STEPS[s->cfg[CFG_STEPS] % 6u], dirsel = s->cfg[CFG_DIR] % 3u;
    uint32_t pause = T_PAUSE_S[s->cfg[CFG_PAUSE] % 6u] * 1000u;
    uint32_t t0 = cs_now_ms(), seen = s->trig;
    int dir = dirsel == DIR_NEAR ? -1 : 1, r;
    int8_t ev[9] = { 0 };
    enum { E_DONE, E_FOCUS, E_LENS_END, E_NO_PICTURE, E_NO_HDR, E_RANGE } end = E_DONE;

    s->cancel = 0u;
    focus_from_here();
    s->total = want;
    s->done = 0u;
    s->run = 1u;
    cs_log(SL_LOG, "sl_start", (mode << 24) | (want << 8) | size);
    /* 1. the picture you took yourself (long exposures plus noise reduction can take a minute or more) */
    for (;;) {
        r = wait_photo(s->trig_photos, s->trig_saves, 15000u, 200000u);
        if (seen == s->trig) break;
        seen = s->trig;                                              /* pressed again: start over */
        t0 = cs_now_ms();
    }
    if (r != 1 || s->cancel) {
        cs_log(SL_LOG, "sl_nofirst", (uint32_t)r);
        s->run = 0u;
        s->cancel = 0u;
        idle_text();
        return;
    }
    uint32_t limit = (cs_now_ms() - t0) * 2u + 15000u;
    if (limit > 240000u) limit = 240000u;
    s->no_events = !s->starts;
    cs_log(SL_LOG, "sl_first", (s->path_idle << 16) | (s->no_events << 8) | (s->photos & 0xffu));
    s->run = 2u;
    s->done = 1u;
    if (hdr) {
        int32_t lo = 0, hi = 0;
        asked = mode == M_HDR ? want : 3u;
        say(mode_name(mode), 1u, "/", places >= ENDLESS ? NONE : places * asked, 0);
        if (expo_begin(&lo, &hi) == X_NONE) { end = E_NO_HDR; places = 0u; }
        else each = bracket(ev, asked, (int32_t)hdr_step(), lo, hi);
        if (s->ex_owed == X_TIME || s->ex_num * 64u >= s->ex_den) limit += 65000u;   /* a bright photo may reach 30 s, and as long again for noise reduction */
        if (lo < 0 || hi < 0) each = 1u;
    }
    uint32_t total = places >= ENDLESS ? ENDLESS : places * each;
    if (end == E_DONE) progress(mode, 1u, total);
    if (places) { focus_lock(); focus_from_here(); }
    if (!hdr) hold_ae();

    /* 2. the rest */
    uint32_t mid = 0u;
    if (stack && dirsel == DIR_BOTH && places < ENDLESS && places) {
        mid = (places - 1u) / 2u;                                    /* places in front of the starting point */
        if (each < 2u && focus_move(-1, size, steps * mid) < 0) { end = E_FOCUS; places = 0u; }
    }
    for (uint32_t i = 0u; i < places && end == E_DONE; i++) {
        if (stack && i) {
            uint32_t n = steps;
            int d = dir;
            if (mid && i == 1u) { n = each < 2u ? 0u : steps * mid; d = -1; }   /* to the nearest place (already there without HDR) */
            if (mid && i == mid + 1u) n = steps * 2u;                /* step over the place you started from */
            int m = n ? focus_move(d, size, n) : 0;
            if (m) { end = m < 0 ? E_FOCUS : E_LENS_END; break; }
        }
        if (i) {
            uint32_t p0 = cs_now_ms(), gone;
            while ((gone = cs_now_ms() - p0) < pause) {
                say("PHOTO ", s->done + 1u, " IN ", (pause - gone + 999u) / 1000u, " S");
                if (!nap(pause - gone > 200u ? 200u : pause - gone)) break;
            }
        }
        for (uint32_t k = i ? 0u : 1u; k < each && end == E_DONE; k++) {
            if (s->cancel || !s->on) break;
            if (total >= ENDLESS || s->done < total) progress(mode, s->done, total);
            if (hdr && !expose(ev[k])) { if (!s->cancel) end = E_NO_HDR; break; }
            r = shoot(limit);
            if (r != 1) { if (r < 0) end = E_NO_PICTURE; break; }
            s->done++;
            if (!s->cancel) progress(mode, s->done, total);
        }
        if (s->cancel || !s->on) break;
    }
    if (end == E_DONE && !s->cancel && each < asked) end = E_RANGE;
    int stopped = s->cancel != 0u;
    s->cancel = 0u;
    if (!s->power) wait_rest(limit);
    int back = expose_back() || !s->on || s->power;
    free_ae();
    wire_back();
    if (stack && !s->power) { say("FOCUS BACK TO START", NONE, 0, NONE, 0); s->lost = (uint32_t)focus_home(size); }
    if (s->power) ;                                                  /* the thread's own loop does the rest */
    else if (focus_unlock() < 0) say("CAMERA IS STILL IN MF: SET IT TO AF", NONE, 0, NONE, 0);
    else if (!back) say("CHECK YOUR EXPOSURE SETTING", NONE, 0, NONE, 0);
    else if (s->lost) say("FOCUS IS NOT BACK AT ITS START", NONE, 0, NONE, 0);
    else if (stopped) say("STOPPED AT ", s->done, 0, NONE, 0);
    else if (end == E_FOCUS) refused(s->done);
    else if (end == E_NO_HDR) no_hdr();
    else if (end == E_RANGE) say("DONE ", s->done, " OF ", places * asked, " - NO MORE RANGE");
    else say(end == E_LENS_END ? "END OF FOCUS AT " : end == E_NO_PICTURE ? "NO PICTURE AT " : "DONE ", s->done, 0, NONE, 0);
    cs_log(SL_LOG, "sl_end", (s->saves << 24) | (s->photos & 0xffu) << 16 | (s->done & 0xffffu));
    s->run = 0u;
    s->cancel = 0u;
}

static void run_bulb(void)
{
    volatile struct sl_state *s = S;
    uint32_t want = T_TIME[s->cfg[CFG_TIME] % 6u] * 60000u, shown = NONE, why = 1u, photos, saves, t0;
    s->cancel = 0u;
    s->run = 2u;
    cs_log(SL_LOG, "sl_bulb", want);
    say("BULB STARTS", NONE, 0, NONE, 0);
    focus_lock();
    int r = nap(1000u) ? 1 : 0;                                      /* let the shake of your finger die down */
    photos = s->photos;
    saves = s->saves;
    if (r) r = begin_photo(1);
    t0 = cs_now_ms();
    while (r == 1) {
        uint32_t dt = cs_now_ms() - t0;
        if (dt >= want) break;
        if (s->photos != photos) { why = 2u; break; }                /* over already: the camera is not on BULB */
        if (dt / 1000u != shown) {
            shown = dt / 1000u;
            uint32_t left = (want - dt + 999u) / 1000u;
            say("BULB ", left / 60u, left % 60u < 10u ? ":0" : ":", left % 60u, " LEFT");
        }
        if (!nap(20u)) { why = 3u; break; }
    }
    if (r == 1) cam1(MSG_STOP, P_STOP, V_STOP, 0);
    cs_log(SL_LOG, "sl_bulb_end", (why << 24) | (((uint32_t)r & 0xfu) << 20) | (((cs_now_ms() - t0) / 100u) & 0xfffffu));
    s->cancel = 0u;
    say(r < 0 ? "THE CAMERA TOOK NO PICTURE" : why == 2u ? "SET SHUTTER SPEED TO BULB" : "BULB DONE", NONE, 0, NONE, 0);
    if (r == 1) wait_photo(photos, saves, 5000u, want + 60000u);     /* noise reduction takes as long as the exposure */
    wire_back();
    if (!s->power && focus_unlock() < 0) say("CAMERA IS STILL IN MF: SET IT TO AF", NONE, 0, NONE, 0);
    s->run = 0u;
    s->cancel = 0u;
}

static uint32_t trans_word(void)
{
    uint32_t pg = S->pg_trans;
    if (!pg) return 0u;
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)pg;
    return ((uint32_t)p[0xd9b] << 16) | ((uint32_t)p[0xd97] << 8) | p[0xd99];
}

static void trans_log(const char *tag, int rc)
{
    cs_sleep_ms(150);
    cs_log(SL_LOG, tag, (uint32_t)rc);
    cs_log(SL_LOG, "sl_tr", trans_word());
    if (S->pg_path) cs_log(SL_LOG, "sl_path", (rd32(S->pg_path + 0xe28u) << 16) | (rd32(S->pg_path + 0xebcu) & 0xffffu));
}

static void pull_off(void)
{
    if (!S->ab_state) return;
    S->ab_state = 0u;
    trans_log("sl_tr_off", cam_cmd(MSG_TR_MODE, P_TR_MODE, V_TR_OFF, 0u, 0, 0, 0));
}

static void pull_press(uint32_t held_ms)
{
    volatile struct sl_state *s = S;
    if (held_ms >= HOLD_RESET_MS) { pull_off(); idle_text(); return; }
    if (s->ab_state && !(trans_word() >> 16)) s->ab_state = 0u;      /* the camera dropped it (mode change, lens off) */
    if (s->ab_state < 2u) {
        if (s->ab_state == 0u) trans_log("sl_tr_mode", cam_cmd(MSG_TR_MODE, P_TR_MODE, V_TR_STORE, 0u, 0, 0, 0));
        trans_log("sl_tr_store", cam_cmd(MSG_TR_STORE, P_TR_STORE, V_TR_STORE_A + (int32_t)s->ab_state, 0u, 0, 0, 0));
        if ((trans_word() >> 16) != 1u) {
            cs_log(SL_LOG, "sl_blocked", blocked_by(INH_SHOT_TRANS));
            say("FOCUS PULL NOT AVAILABLE HERE", NONE, 0, NONE, 0);
            s->ab_state = 0u;
            return;
        }
        s->ab_state++;
        s->ab_at = 1u;
        if (s->ab_state == 2u) trans_log("sl_tr_ready", cam_cmd(MSG_TR_MODE, P_TR_MODE, V_TR_EXEC, 0u, 0, 0, 0));
    } else {
        s->ab_at ^= 1u;
        trans_log("sl_tr_run", cam_cmd(MSG_TR_RUN, P_TR_RUN, V_TR_RUN_A + (int32_t)s->ab_at, P_TR_TIME,
                                       T_TIME[s->cfg[CFG_TIME] % 6u] * 1000, 'u', 0));
    }
    idle_text();
}

/* ---------------- the thread ---------------- */

/* Pictures so far: as the camera reports them, or by the files as long as it has not reported any. */
static uint32_t shot_count(void) { return S->starts ? S->photos : S->saves; }

/* Files only: RAW+JPEG or two cards write more than one per picture. Wait until the count stands still. */
static int settle(void)
{
    uint32_t v = S->saves;
    for (int i = 0; i < 15; i++) {
        if (!nap(150u)) return 0;
        if (S->saves == v) return 1;
        v = S->saves;
    }
    return 1;
}

static void *sl_worker(void *arg)
{
    volatile struct sl_state *s = S;
    uint32_t mode = NONE, trig = s->trig, seen = shot_count(), ab = s->ab_press, count = NONE, quiet = 0u, half = 0u, held = 0u, armed = 0u;
    uint32_t path = 0u, still = 0u, touch = s->touch;
    (void)arg;
    s->worker_tp = my_tp();
    __sync_synchronize();
    cs_log(SL_LOG, "sl_thread", s->worker_tp);
    if (s->pg_path) cs_log(SL_LOG, "sl_path", (rd32(s->pg_path + 0xe28u) << 16) | (rd32(s->pg_path + 0xebcu) & 0xffffu));
    cs_log(SL_LOG, "sl_lens0", lens_pos());
    while (s->on) {
        uint32_t m = s->cfg[CFG_MODE];
        if (s->wire_off && cs_now_ms() - s->wire_ms > 1000u) wire(1);          /* it was not taken yet: the power was off, say */
        if (s->touch != touch) { touch = s->touch; s->ex_tries = 0u; s->ex_ms = cs_now_ms(); }
        if ((s->ex_owed || s->ael) && !s->off && s->ex_tries < 4u && cs_now_ms() - s->ex_ms > 1500u) {
            uint32_t owed = s->ex_owed;
            if (expose_back() && owed) idle_text();                  /* no warning any more */
            free_ae();
        }
        if (s->locked && s->unl && s->unl < 5u && !s->off && !s->half && cs_now_ms() - s->ex_ms > 1000u * s->unl) {
            s->unl++;                                                /* power on again: is your AF mode back? Before you choose another one */
            if (af_is_back()) s->locked = s->unl = 0u;
        }
        if (m != mode || s->cfg[CFG_SHOTS] != count) {               /* a new setting: start fresh */
            if (mode == M_PULL && m != M_PULL) pull_off();
            focus_unlock();
            mode = m;
            count = s->cfg[CFG_SHOTS];
            trig = s->trig;
            seen = shot_count();
            ab = s->ab_press;
            armed = 0u;
            s->net = 0;
            s->moved = s->stuck = 0u;
            s->done = 0u;
            s->tail = 0u;
            s->cancel = 0u;
            idle_text();
        }
        if (s->power) {                                              /* switched off (or on again): forget the set */
            s->done = 0u;
            s->net = 0;
            s->tail = 0u;
            s->cancel = 0u;
            focus_unlock();
            trig = s->trig;
            seen = shot_count();
            armed = 0u;
            idle_text();
            s->power = 0u;
        }
        if (s->half && !half) {                                      /* a new half press: say what the next press will do */
            held = cs_now_ms();
            if (s->locked && !s->done) focus_unlock();               /* the power was off: is the AF mode really back? */
            idle_text();
            if (s->ex_owed) say(s->ex_owed == X_TIME && s->ex_mode != EXP_M ? "TURN TO M ONCE: SHUTTER SPEED GOES BACK" : "CHECK YOUR EXPOSURE SETTING", NONE, 0, NONE, 0);
            else if (s->lost) { s->lost = 0u; say("FOCUS IS NOT BACK AT ITS START", NONE, 0, NONE, 0); }
            else if ((mode == M_STACK || mode == M_BOTH) && blocked_by(INH_FOCUS_DRIVE) == CND_LENS_ON_MF) lens_on_mf();
            else if ((mode == M_HDR || mode == M_BOTH) && expo_read() && route() == X_NONE) no_hdr();
        }
        half = s->half;
        quiet = s->half ? 0u : quiet + 1u;                           /* hide the box 4 s after the last half press */
        if (quiet == 200u) { s->show = 0u; idle_text(); }
        if (mode <= M_SERIES && !one_per_press()) {
            if (s->trig != trig) { if (lens_ours()) run_set(mode); trig = s->trig; quiet = 0u; s->show = 1u; }
        } else if (mode == M_BULB) {
            if (s->trig != trig || s->hide || in_movie()) {          /* a picture by hand, or a menu: not now */
                if (armed || s->trig != trig) idle_text();
                trig = s->trig;
                armed = 0u;
                held = cs_now_ms() + ARM_MS * 4u;                    /* only a new half press counts */
            } else if (!armed && s->half && (int32_t)(cs_now_ms() - held) >= (int32_t)ARM_MS) {
                armed = 1u;
                say("LET GO: BULB ", T_TIME[s->cfg[CFG_TIME] % 6u], " MIN", NONE, 0);
            } else if (armed && !s->half) {
                armed = 0u;
                if (lens_ours()) run_bulb();
                trig = s->trig;
                quiet = 0u;
                s->show = 1u;
            }
        } else if (mode == M_STACK) {                                 /* one per press: focus moves after each of yours */
            uint32_t size = (s->cfg[CFG_SIZE] % 6u) + 1u;
            const char *end = 0;
            if (shot_count() != seen && (s->starts || settle()) && wait_rest(60000u)) {
                seen = shot_count();
                quiet = 0u;
                s->show = 1u;
                if (lens_ours()) {
                    s->tail = 1u;
                    if (!s->done) { focus_lock(); focus_from_here(); }
                    s->done++;
                    int r = focus_move(s->cfg[CFG_DIR] == DIR_NEAR ? -1 : 1, size, T_STEPS[s->cfg[CFG_STEPS] % 6u]);
                    if (r < 0) refused(s->done);
                    else if (r > 0) end = "END OF FOCUS AT ";
                    else idle_text();
                }
            }
            if (s->cancel && s->tail) end = "DONE ";
            s->cancel = 0u;
            if (end) {
                s->lost = (uint32_t)focus_home(size);
                if (focus_unlock() < 0) say("CAMERA IS STILL IN MF: SET IT TO AF", NONE, 0, NONE, 0);
                else if (s->lost) say("FOCUS IS NOT BACK AT ITS START", NONE, 0, NONE, 0);
                else say(end, s->done, " - FOCUS BACK TO START", NONE, 0);
                s->done = s->tail = 0u;
                s->moved = s->stuck = 0u;
                quiet = 0u;
            }
        } else if (mode == M_PULL) {
            if (s->ab_press != ab) {
                quiet = 0u;
                uint32_t t0 = cs_now_ms();
                while (s->ab_rel != s->ab_press && cs_now_ms() - t0 < HOLD_RESET_MS && s->on) cs_sleep_ms(20);
                uint32_t held = cs_now_ms() - t0;
                ab = s->ab_press;
                pull_press(held);
            }
        }
        s->pull_ok = mode == M_PULL && in_movie() && !lab_claim((uint8_t *)(uintptr_t)s->gfxeng, LAB_WHO_SHOT);   /* the trash button is ours there */
        if (s->pull_ok) ;
        else if (!one_per_press() || !s->done) lab_release((uint8_t *)(uintptr_t)s->gfxeng, LAB_WHO_SHOT);
        uint32_t p = path_now();
        still = p == path && !s->half && !s->full && !s->busy ? still + 1u : 0u;
        path = p;
        if (still >= 25u) s->path_idle = p;
        paint_tick();
        cs_sleep_ms(20);
    }
    s->half = s->full = 0u;                                          /* nobody keeps these up to date any more */
    wire(1);
    expose_back();
    if (mode == M_PULL) pull_off();
    focus_unlock();
    lab_release((uint8_t *)(uintptr_t)s->gfxeng, LAB_WHO_SHOT);
    cs_log(SL_LOG, "sl_thread_end", s->saves);
    __sync_synchronize();
    s->worker = 0u;
    return (void *)0;
}

/* ---------------- status box (Sony's UI thread, inside GraphicsEngine::postRender) ---------------- */

/* What the focus mode is: at most four times a second, during a set only when the thread wants to know (Cinema HUD asks
 * Sony's model the same way). */
static void focus_poll(uint32_t now)
{
    volatile struct sl_state *s = S;
    if (!s->fm_ok || (!s->fm_ask && (s->run || s->locked || (s->fm_ms && now - s->fm_ms < 250u)))) return;
    s->fm_ms = now | 1u;
    s->fm_act = ((uint32_t (*)(void))(uintptr_t)sl_vu_api[V_FOCUS_ACT])();
    s->fm_set = ((uint32_t (*)(void))(uintptr_t)sl_vu_api[V_FOCUS_SET])();
    s->fm_kind = ((uint32_t (*)(void))(uintptr_t)sl_vu_api[V_AF_KIND])();
    __sync_synchronize();
    s->fm_ask = 0u;
}

/* One value out of Sony's model, NONE if it is not there. The same five calls as in Sony's getters (viewUnified2 +0x3af960). */
static uint32_t model_int(uint32_t info, uint32_t value)
{
    uint32_t list[8], v = NONE;
    ((void (*)(void *, uint32_t))(uintptr_t)sl_vu_api[V_LIST_CTOR])(list, 0u);
    if (((int (*)(const char *, uint32_t, void *, uint32_t))(uintptr_t)sl_vu_api[V_MODEL])("@M00B", info, list, 0u)) {
        const uint32_t *p = ((const uint32_t *(*)(void *, uint32_t))(uintptr_t)sl_vu_api[V_FIND])(list, value);
        if (p) v = p[4];
    }
    ((void (*)(void *))(uintptr_t)sl_vu_api[V_LIST_DTOR])(list);
    return v;
}

static void set_bias(int32_t steps)
{
    ((void (*)(uint32_t, uint32_t, int32_t))(uintptr_t)sl_vu_api[V_SET_BIAS])(S->ex_sw == 1u ? 1u : 2u, S->ex_step, steps);
}

static void set_ael(uint32_t v) { ((void (*)(uint32_t))(uintptr_t)sl_vu_api[V_SET_AEL])(v); }

static void ui_serve(void)
{
    volatile struct sl_state *s = S;
    uint32_t op = s->ui_op;
    if (op == UI_NONE) return;
    __sync_synchronize();
    if (op == UI_BIAS) set_bias(s->ui_arg);
    else if (op == UI_AEL) set_ael((uint32_t)s->ui_arg);
    else {
        s->ex_mode = model_int(I_EXP_MODE);
        s->ex_num = model_int(I_SHUT_NUM);
        s->ex_den = model_int(I_SHUT_DEN);
        s->ex_bias = model_int(I_BIAS);
        s->ex_step = model_int(I_BIAS_STEP);
        s->ex_sw = model_int(I_BIAS_SW);
        s->ex_iso = model_int(I_ISO);
        s->ex_ael = model_int(I_AEL);
    }
    __sync_synchronize();
    s->ui_op = UI_NONE;
}

typedef struct { uint8_t r, g, b, a; } gpu_color_t;
typedef struct { int16_t x, y, w, h; } gpu_rect_t;
#define CANVAS_IN_SCENE 0x404u

static void gpu_rect(void *canvas, int x, int y, int w, int h, const gpu_color_t *c)
{
    gpu_rect_t r = { (int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h };
    ((void (*)(void *, const gpu_color_t *, const gpu_rect_t *))(uintptr_t)sl_api[A_FILLRECT])(canvas, c, &r);
}

__attribute__((used, visibility("hidden"))) void sl_draw(void)
{
    volatile struct sl_state *s = S;
    if (s->magic != SL_MAGIC || !s->on) return;
    focus_poll(cs_now_ms());
    ui_serve();
    if (s->hide || !(s->show || s->run) || (s->text_ver & 1u) || !s->text[0]) return;
    void *canvas = ((void *(*)(void))(uintptr_t)sl_api[A_CANVAS])();
    if (!canvas) return;
    int in_scene = *((const volatile uint8_t *)canvas + CANVAS_IN_SCENE) & 1;
    ((void (*)(int, int, int, int))(uintptr_t)sl_api[A_SCISSOR])(0, 0, 640, 480);
    if (!in_scene) ((void (*)(const void *))(uintptr_t)sl_api[A_BEGIN])((const void *)0);
    static const gpu_color_t bg = { 0x10, 0x10, 0x14, 0xff }, fg = { 0xff, 0xff, 0xff, 0xff }, on = { 0xff, 0x8c, 0x1a, 0xff };
    int n = 0;
    while (n < 43 && s->text[n]) n++;
    int w = n * 12 + 16, x = (640 - w) / 2, y = 372;
    gpu_rect(canvas, x, y, w, 26, &bg);
    gpu_rect(canvas, x, y, 4, 26, s->run ? &on : &fg);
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
    if (!in_scene) ((void (*)(void))(uintptr_t)sl_api[A_END])();
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */

static const uint8_t FP_POSTRENDER[16] = { 0x90, 0xf8, 0x31, 0x32, 0xb0, 0xb5, 0x05, 0x46, 0x00, 0xaf, 0x9b, 0xb1, 0xd0, 0xf8, 0x2c, 0x32 };
static const uint8_t FP_PAINT_ASK[18]  = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x18, 0x78, 0x00, 0x38, 0x18, 0xbf, 0x01, 0x20, 0x80, 0xbd };
static const uint8_t FP_PAINT_DONE[18] = { 0x04, 0x4b, 0x80, 0xb5, 0x7b, 0x44, 0x00, 0xaf, 0x1a, 0x78, 0x0a, 0xb1, 0x01, 0x3a, 0x1a, 0x70, 0x80, 0xbd };
static const uint8_t FP_CAM_INFO[16] = { 0xf8, 0xb5, 0x00, 0xaf, 0x10, 0x4c, 0x11, 0x4b, 0x7c, 0x44, 0xe6, 0x58, 0x33, 0x68, 0x13, 0xf0 };
static const uint8_t FP_AWAKE[16]      = { 0xb0, 0xb5, 0x82, 0xb0, 0x28, 0x4c, 0x29, 0x4b, 0x02, 0xaf, 0x7c, 0x44, 0xe3, 0x58, 0x1b, 0x78 };
static const uint8_t FP_OBJ_HANDLE[8]  = { 0x80, 0xb5, 0x00, 0xaf, 0xbd, 0xe8, 0x80, 0x40 };
static const uint8_t FP_VU_GETTER[8]   = { 0x90, 0xb5, 0x87, 0xb0, 0x00, 0xaf, 0x00, 0x21 };
static const uint8_t FP_VU_MODEL[6][12] = {                          /* three jump table entries and three functions */
    { 0x07, 0xc6, 0x8f, 0xe2, 0x88, 0xca, 0x8c, 0xe2, 0x7c, 0xf0, 0xbc, 0xe5 },
    { 0x07, 0xc6, 0x8f, 0xe2, 0x88, 0xca, 0x8c, 0xe2, 0x6c, 0xf5, 0xbc, 0xe5 },
    { 0x07, 0xc6, 0x8f, 0xe2, 0x87, 0xca, 0x8c, 0xe2, 0xd8, 0xf6, 0xbc, 0xe5 },
    { 0x80, 0xb5, 0x01, 0x22, 0x00, 0xaf, 0xbd, 0xe8, 0x80, 0x40, 0xfd, 0xf7 },
    { 0x2d, 0xe9, 0xf0, 0x47, 0x05, 0x46, 0x00, 0xaf, 0x14, 0x20, 0x0e, 0x46 },
    { 0x2d, 0xe9, 0xf0, 0x41, 0x05, 0x46, 0x00, 0xaf, 0x14, 0x20, 0xac, 0xf6 },
};

static int same(uint32_t fn, const uint8_t *want, int n)
{
    const volatile uint8_t *p = (const volatile uint8_t *)(uintptr_t)(fn & ~1u);
    for (int i = 0; i < n; i++) if (p[i] != want[i]) return 0;
    return 1;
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

/* rec: the loader's record of this mod, so that the MODS page can say ERR instead of ON (mod_shown.h). */
__attribute__((used)) void sl_on(int on, uint32_t rec)
{
    volatile struct sl_state *s = S;
    (void)on;
    s->magic = 0u;
    if (!same(sl_api[A_OBJ_HANDLE], FP_OBJ_HANDLE, 8) || !same(sl_api[A_AWAKE], FP_AWAKE, 16) ||
        !same(sl_api[A_CAM_INFO], FP_CAM_INFO, 16)) {
        cs_log(SL_LOG, "sl_refused", sl_api[A_OBJ_HANDLE]);
        mod_show_err(rec, "Shot Lab", (uint32_t)(uintptr_t)&sl_on & ~1u);
        return;
    }
    s->pg_path = map_page(PG_PATH);
    s->pg_lens = map_page(PG_LENS);
    s->pg_trans = map_page(PG_TRANS);
    s->relay = 0x5a000000u;
    s->paint_ok = (uint32_t)(same(sl_api[A_PAINT_ASK], FP_PAINT_ASK, 18) && same(sl_api[A_PAINT_DONE], FP_PAINT_DONE, 18));
    idle_text();
    s->on = 1u;
    s->worker = 1u;
    __sync_synchronize();
    s->magic = SL_MAGIC;
    __sync_synchronize();
    if (same(sl_api[A_POSTRENDER], FP_POSTRENDER, 16)) {
        uint8_t *ge = ((uint8_t *(*)(void))(uintptr_t)sl_api[A_GE_INST])();
        if (ge && pr_hub_register(ge, SL_HUB_SLOT, (uint32_t)(uintptr_t)&sl_draw)) s->gfxeng = (uint32_t)(uintptr_t)ge;
    }
    s->fm_ok = 1u;
    for (int i = 0; i < V_GETTERS; i++) if (!same(sl_vu_api[i], FP_VU_GETTER, 8)) s->fm_ok = 0u;
    for (int i = V_GETTERS; i < V_N; i++) if (!same(sl_vu_api[i], FP_VU_MODEL[i - V_GETTERS], 12)) s->fm_ok = 0u;
    focus_poll(cs_now_ms());
    cs_log(SL_LOG, "sl_focus_mode", (s->fm_ok << 24) | (s->fm_act << 16) | (s->fm_set << 8) | s->fm_kind);
    uint32_t tid = 0u;
    int rc = ((int (*)(uint32_t *, void *, void *(*)(void *), void *))(uintptr_t)sl_api[A_PTHREAD_CREATE])(&tid, (void *)0, sl_worker, (void *)0);
    if (rc) {
        s->worker = 0u;
        s->on = 0u;
        cs_log(SL_LOG, "sl_nothread", (uint32_t)rc);
        mod_show_err(rec, "Shot Lab", (uint32_t)(uintptr_t)&sl_on & ~1u);
        return;
    }
    ((int (*)(uint32_t))(uintptr_t)sl_api[A_PTHREAD_DETACH])(tid);
    cs_log(SL_LOG, "sl_on", (s->paint_ok << 12) | (s->gfxeng ? 0x100u : 0u) | s->cfg[CFG_MODE]);
}

__attribute__((used)) void sl_off(int on)
{
    volatile struct sl_state *s = S;
    (void)on;
    if (s->magic != SL_MAGIC) return;
    if (s->ex_owed && s->fm_ok) s->ex_mode = model_int(I_EXP_MODE);  /* the thread cannot ask any more: is the dial still on M? */
    s->on = 0u;
    __sync_synchronize();
    if (s->gfxeng) pr_hub_unregister((uint8_t *)(uintptr_t)s->gfxeng, SL_HUB_SLOT);
    if (s->paint_ok) *(volatile uint8_t *)(uintptr_t)sl_api[A_PAINT_N] = 2u;   /* wipe the box off the screen */
    for (int i = 0; i < 400 && s->worker; i++) cs_sleep_ms(10);      /* the thread must be gone before the code may go */
    if (s->ex_owed == X_BIAS) set_bias(s->ex_base);                  /* this is the UI thread: what the other one could not ask for */
    if (s->ael) set_ael(AEL_OFF);
    s->ex_owed = s->ael = 0u;
    s->magic = 0u;
    cs_log(SL_LOG, s->worker ? "sl_off_busy" : "sl_off", s->saves);
    cs_sleep_ms(20);
    uint32_t a = s->pg_path, b = s->pg_lens, c = s->pg_trans;
    s->pg_path = s->pg_lens = s->pg_trans = 0u;
    if (!s->worker) { unmap_page(a); unmap_page(b); unmap_page(c); }
}

/* An option was changed while ON: stop a running set; the thread picks up the new values by itself. */
__attribute__((used)) void sl_cfg(int reason)
{
    (void)reason;
    if (S->magic == SL_MAGIC && S->run) S->cancel = 1u;
}
