/* SPDX-License-Identifier: GPL-3.0-only */
/* Only for tests: drives the camera part of lab_kit.h from the four buttons and writes down what comes of it. Never packed.
 *   C1     short: read the exposure    held: AE lock on / off
 *   C2     short: compensation -1 step held: +1 step; in M with a fixed ISO as C3
 *   C3     short: shutter dial +1      held: -1
 *   Trash  short: one photo            held: Sony's live histogram on / off */
#define KIT_NAME  "Expo Probe"
#define KIT_TAG   "PROBE"
#define KIT_LOG   "/tmp_bt/mods/expo_probe.log"
#define KIT_PLACE 5u
struct my { unsigned key[4][3], histo, val[32]; };
#include "../cinema_common/lab_kit.h"
#define note_down(tag, v) cs_log(KIT_LOG, tag, v)                      /* as many lines as it takes */

enum { OP_SCAN = 1 };
static uint32_t kit_begin(void) { return 0u; }
static uint32_t kit_ui(uint32_t w, uint32_t a)                         /* which values 32 numbers from a & 0xffff on have in the information a >> 16 */
{
    if (w == OP_SCAN) for (uint32_t i = 0u; i < 32u; i++) M->val[i] = model_int(a >> 16, (a & 0xffffu) + i);
    return 1u;
}
static int kit_hello(void) { say(SHOW_MS, "READY", 0); return 1; }

static void scan(uint32_t info, uint32_t from)
{
    if (!ask(OP_SCAN, info << 16 | from)) { note_down("ep_no_scan", info); return; }
    for (uint32_t i = 0u; i < 32u; i++) if (M->val[i] != NONE) { note_down("ep_id", info << 16 | (from + i)); note_down("ep_is", M->val[i]); }
}
static int read_all(void)
{
    if (!ask(KW_READ, 0u)) { note_down("ep_no_answer", 0u); return 0; }
    note_down("ep_mode", S->ex_mode << 24 | (S->ex_step & 0xffu) << 16 | (S->ex_sw & 0xffu) << 8 | (S->ex_ael & 0xffu));
    note_down("ep_time", S->ex_num << 16 | (S->ex_den & 0xffffu));
    note_down("ep_bias", S->ex_bias);
    note_down("ep_iso", S->ex_iso);
    return 1;
}
static void until_changed(void)                                        /* how long until the model shows something else? */
{
    uint32_t n = S->ex_num, d = S->ex_den, b = S->ex_bias, l = S->ex_ael, t0 = cs_now_ms();
    while (S->on && cs_now_ms() - t0 < 6000u) {
        if (!ask(KW_READ, 0u)) break;
        if (n != S->ex_num || d != S->ex_den || b != S->ex_bias || l != S->ex_ael) { note_down("ep_after_ms", cs_now_ms() - t0); (void)nap(700u); (void)read_all(); return; }
        cs_sleep_ms(20);
    }
    note_down("ep_no_change", cs_now_ms() - t0);
}
static void clicks(int n)
{
    struct par p = { P_SHUT_CLICKS, n, 'c' };
    note_down("ep_click_rc", (uint32_t)obj_send(OBJ_CAMERA, MSG_CAT_CAMERA, MSG_SHUT_DRIVE, &p, 1, 1));
    until_changed();
}
static void histo(int on)
{
    struct par p[2] = { { 0x1050u, on, 'b' }, { 0x1051u, 200, 'u' } };
    note_down(on ? "ep_histo_on" : "ep_histo_off", (uint32_t)obj_send(OBJ_DISPLAY, MSG_CAT_DISPLAY, 0x201cu, p, 2, 1));
}
static void kit_step(uint32_t now)
{
    uint32_t p[4];
    for (uint32_t c = 0u; c < 4u; c++) p[c] = pressed((volatile struct press *)M->key[c], button_bits(c), now, 1);
    if (p[0] == 1u) {
        note_down("ep_path", path_now());
        if (read_all()) { scan(0x0fu, 0x120u); scan(0x33u, 0x1a0u); scan(0x35u, 0x1b0u); scan(0x48u, 0x1f0u); scan(0x42u, 0x1dcu); scan(0x67u, 0x2ccu); }
        say(SHOW_MS, "READ", 0);
    }
    if (p[0] == 2u && read_all()) { note_down("ep_ael", ask(KW_AEL, S->ex_ael == AEL_ON ? AEL_OFF : AEL_ON)); until_changed(); }
    if (p[1] && read_all()) {
        if (S->ex_mode == EXP_M && S->ex_iso) clicks(p[1] == 1u ? 1 : -1);
        else { note_down("ep_bias_set", ask(KW_BIAS, S->ex_bias + (p[1] == 1u ? ~0u : 1u))); until_changed(); }
    }
    if (p[2] && read_all()) clicks(p[2] == 1u ? 1 : -1);
    if (p[3] == 1u) { uint32_t t0 = cs_now_ms(), t = 0u; note_down("ep_photo", (uint32_t)photo(20000u, &t)); note_down("ep_began_ms", t ? t - t0 : 0u); note_down("ep_took_ms", cs_now_ms() - t0); }
    if (p[3] == 2u) { M->histo = !M->histo; histo((int)M->histo); }
}
static void kit_end(void) { if (M->histo) histo(0); }
