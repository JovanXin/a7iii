/* SPDX-License-Identifier: GPL-3.0-only */
/* Only for the virtual camera: hold the shutter half-way, and one photo is asked for with the trigger of a computer. Writes the
 * core's state words down as they change. */
#define KIT_NAME  "Calm Probe"
#define KIT_TAG   "PROBE"
#define KIT_LOG   "/tmp_bt/mods/calm_probe.log"
#define KIT_PLACE 6u
#define KIT_STEP_MS 1
struct my { unsigned was, t0, half, fired, stopped, n, keyed, x; };
#include "../cinema_common/lab_kit.h"
static uint32_t kit_begin(void) { return 0u; }
static uint32_t kit_ui(uint32_t w, uint32_t a) { (void)w; (void)a; return 1u; }
static int kit_hello(void) { ask(KW_FOCUS, 0u); note_down("cp_drive", S->drive); ask(KW_READ, 0u); note_down("cp_time", S->ex_num << 16 | S->ex_den); note_down("cp_mode", S->ex_mode); say(1500, "READY", 0); return 1; }
static void kit_end(void) { }
static unsigned key(int on)          /* the half press of a computer (PC Remote) */
{
    struct par a[2] = { { 0x973au, 0x3fc, 'i' }, { 0x9739u, on, 'i' } };
    note_down(on == 0x24c ? "cp_key" : "cp_nokey", (uint32_t)obj_send(OBJ_CAMERA, MSG_CAT_CAMERA, 0x651au, a, 2, 1));
    return 1u;
}
static void kit_step(uint32_t now)
{
    uint32_t p = path_now(), half = S->down & BIT(K_S1), full = S->down & BIT(K_S2);
    if (p != M->was) { note_down("cp_path", p << 24 | (half ? 1u << 23 : 0u) | (full ? 1u << 22 : 0u) | ((now - M->t0) & 0x3fffffu)); M->was = p; }
    if (half && !M->half) { M->t0 = now; M->fired = M->stopped = M->n = 0u; note_down("cp_half", now); }
    M->half = half;
    if (half && !M->keyed && now - M->t0 > 600u && (S->cfg[0] == 2u || S->cfg[0] >= 4u)) M->keyed = key(0x24c);
    if (half && !full && M->n < (S->cfg[0] == 5u ? 0u : S->cfg[0] > 2u ? 3u : 1u) && now - M->t0 > 1500u * (M->n + 1u) && S->cfg[0]) {
        struct par a = { 0x9836u, 0x3fa, 'i' };
        M->fired = now, M->stopped = 0u, M->n++;
        note_down("cp_start", (uint32_t)obj_send(OBJ_CAMERA, MSG_CAT_CAMERA, 0x750au, &a, 1, 0));
    }
    if (M->fired && !M->stopped && now - M->fired > 60u) {
        struct par a = { 0x9837u, 0x3fb, 'i' };
        M->stopped = now;
        note_down("cp_stop", (uint32_t)obj_send(OBJ_CAMERA, MSG_CAT_CAMERA, 0x750cu, &a, 1, 0));
    }
    if (!half && M->keyed) { key(0x24d); M->keyed = 0u; }
}
