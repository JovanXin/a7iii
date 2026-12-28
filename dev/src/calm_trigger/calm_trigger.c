/* SPDX-License-Identifier: GPL-3.0-only */
/* calm_trigger.c - Calm Trigger for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only.
 *
 * For photos in low light without a tripod. Hold the shutter button half-way and keep still: the camera waits for a moment in
 * which your hands are calm and takes the photo by itself, up to eight of them, and then says during which one it moved least.
 * A full press works as always.
 *
 * How it works
 *   The gyroscope of the stabiliser sends how fast the camera turns, 60 times a second (lab_kit.h, turns_*). While the button is
 *   half-way down the mod learns its resting value and how much these hands shake. Every new number is carried on to the middle
 *   of the exposure (the mean of the last six, and where they are heading) and compared with all those since the press: it has
 *   to be among the calmest 6 % at first; the share grows until the time is up. Tried on made-up hand shake that is as strong as
 *   in a clip of the real camera (study/when_to_fire.py): the waiting takes away a tenth of the blur, the best of five photos half.
 *   The photo itself is Sony's own: the core gets "start" with the trigger number of a computer that controls the camera, which
 *   counts whatever the finger does, and "stop" right after (Pre-Capture does the same).
 *   After each photo the turning during its exposure is added up, in pixels of the picture at the lens's focal length. What
 *   SteadyShot took out of it is not known, so the mod says "calmest" and not "sharpest".
 *
 * Log: /tmp_bt/mods/calm_trigger.log
 */
#define KIT_NAME  "Calm Trigger"
#define KIT_TAG   "CALM"
#define KIT_LOG   "/tmp_bt/mods/calm_trigger.log"
#define KIT_PLACE 6u
#define KIT_STEP_MS 8                 /* the list of numbers is 267 ms long; what matters is to be quick when it is calm */

/* settings, in the order of build_calm_trigger.py */
enum { CFG_PHOTOS, CFG_WAIT, CFG_FROM, CFG_SHOW };
enum { SHOW_NOTHING, SHOW_RESULT, SHOW_ALL };

#define HN 128u                       /* pictures of which the numbers are kept: 2.1 s */
#define SN 512u                       /* numbers of one wait: 8.5 s */
struct sample { short up, side, tilt; unsigned short focal; unsigned t; };
struct my {
    unsigned stage, since;            /* ST_*, and when it began */
    unsigned want, k, expo, limit;    /* photos wanted and begun / exposure time and longest wait, ms */
    unsigned asked, began, lived;     /* "start" sent / the photo has begun / live pictures since the last photo, as last seen */
    unsigned cnt, hi, scores, wait0;  /* numbers since the hands are still / in h / in score / start of this wait */
    float    sum[3];
    float    score_now;
    unsigned moved[8];                /* 1/10 pixel, NONE = no numbers */
    struct sample h[HN];
    unsigned short score[SN];
};
#include "../cinema_common/lab_kit.h"

enum { ST_IDLE, ST_PRESSED, ST_AIM, ST_ASKED, ST_PHOTO, ST_DEALT };
#define P_HELD(p)  ((p) == 0x11u || (p) == 0x3bu || (p) == 0x48u)       /* the core: half press, focusing / held / held with AF-C */
#define SETTLE_MS  350u               /* after the focus is found; before that the hands still move the camera into place */
#define LEARN      36u                /* numbers, 0.6 s */
#define TURNED     300.0f             /* steps off the mean, 17 degrees a second: this is no shake, the camera is being turned */
#define LAG_MS     80u                /* from the newest number to the start of the exposure */
#define MSG_START  0x750au
#define P_START    0x9836u
#define V_START    0x3fa              /* START_TRIGGER of a computer (pre_capture.c) */
#define MSG_STOP   0x750cu
#define P_STOP     0x9837u
#define V_STOP     0x3fb
#define PG_LIVE    0x0432e000u
#define T_LIVE     0xce4u             /* av-cam 0x6432ece4: live pictures since the last photo */
static const uint8_t  N_PHOTOS[4] = { 1, 3, 5, 8 };
static const uint16_t WAITS[5] = { 0, 1000, 2000, 4000, 8000 };
static const uint16_t FROM[6] = { 0, 250, 125, 60, 30, 15 };            /* 1/x s and longer; 0 = always */

static float root(float x) { __asm__("vsqrt.f32 %0, %1" : "=t"(x) : "t"(x)); return x; }
static float size3(float a, float b, float c) { return root(a * a + b * b + c * c); }

