/* hdmi_4k_info.c -> Hdmi4kInfo.mod ("HDMI 4K Info"). Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, two hooks, settings page.
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * Idea, the three places in the camera's code and the only test on a real camera (24p, one monitor): klauckter, "HDMI 4K
 * Info+Face", github.com/abetllacer/a7iii-mods-private issue 13, GPL-3.0. This file was written from the text of that issue and from
 * the 4.04 firmware; his source is only in a zip that was not opened, so these are not his bytes and his test does not cover them.
 *
 * With HDMI Info. Display OFF Sony shows the picture on monitor and camera at once (enterConcurrentHdmiMode, viewUnified2.so
 * +0x2d2b10): video path, then info layer on HDMI off, then face frame to panel + EVF. Hook 1 (+0x2d2b7c, after the video path)
 * leaves the info layer on instead and (Face tracking On) sends the face frame to all three, if the camera is in 4K movie with HDMI (Sony's own test),
 * records to the card (4K Output Sel. at its normal value) and the frame rate is allowed. Sony's enterConcurrentHdmiUsbMode is the
 * same combination of this video path and the info layer.
 * Hook 2 (libObj.so +0xb49448) is one line of Sony's exclusion rules: "4K movie, recorded to the card, face resource given to HDMI:
 * face AF, face AE and all tracking OFF". With Face tracking On that line does not count. The same line for proxy movies stays.
 *
 * Reading a setting sends a message to another task and waits for the answer. Sony's helpers do that right before hook 1, on the UI
 * thread; Sony's rule function never does. So hook 2 looks at this mod's own memory only, and the frame rate it goes by is the one
 * seen when the mod was switched on or when hook 1 last ran (HDMI plugged in, menu left, playback left).
 *
 * Nothing is written but the loader's two hooks. Log: /tmp_bt/mods/hdmi_4k_info.log
 */
#include <stdint.h>
#include "cinema_common/cinema_sys.h"

#define H4_LOG      "/tmp_bt/mods/hdmi_4k_info.log"
#define ID_FPS      0x01070c9au            /* 2 = 30p, 3 = 24p (camera-confirmed on NTSC) */
#define ID_4K_OUT   0x01070ee6u            /* 4K Output Sel.: 0 = memory card + HDMI, else HDMI Only */
#define FPS_24P     3u

enum { A_READ, A_UTIL, A_NOT4K, A_N };     /* BackupManager::Bkup_Read, CmnViewBigModelUtil::getInstance, ::isNot4kMode */
extern const uint32_t h4_api[A_N] __attribute__((visibility("hidden")));

struct h4_state { uint8_t cfg[16]; uint32_t on, is24, views, given, rules, lifted, last; };   /* cfg[0]: 0 24p only, 1 all; cfg[1]: 0 face Off, 1 face On */
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct h4_state *)(uintptr_t)__smod_bss)

static uint32_t setting(uint32_t id)       /* one byte; 0xff = not readable */
{
    uint32_t v[16];
    for (uint32_t i = 0u; i < 16u; i++) ((volatile uint32_t *)v)[i] = 0u;
    return ((int (*)(uint32_t, void *))(uintptr_t)h4_api[A_READ])(id, v) == 0 ? (*(volatile uint32_t *)v & 0xffu) : 0xffu;
}

static void look(void) { S->is24 = setting(ID_FPS) == FPS_24P; }              /* UI thread only */
static uint32_t rate_ok(void) { return S->cfg[0] == 1u || S->is24; }

/* From hook 1, on Sony's UI thread. 0 = as Sony does it, 1 = info layer on, 3 = info layer on and the face frame on HDMI. */
__attribute__((used, visibility("hidden"))) uint32_t h4_view_want(void)
{
    volatile struct h4_state *s = S;
    uint32_t util, hd, out = 0u;
    s->views++;
    if (!s->on) return 0u;
    look();
    util = ((uint32_t (*)(void))(uintptr_t)h4_api[A_UTIL])();
    hd = !util || ((uint32_t (*)(uint32_t))(uintptr_t)h4_api[A_NOT4K])(util);
    if (!hd) out = setting(ID_4K_OUT);
    s->last = (hd ? 1u : 0u) | out << 8 | s->is24 << 16;                      /* for the log: 1 = not 4K, 4K Output Sel., 24p */
    if (hd || out != 0u || !rate_ok()) return 0u;
    s->given++;
    return s->cfg[1] == 1u ? 3u : 1u;
}

/* From hook 2, when Sony asks "HDMI has the face resource: what becomes of the 4K state?". 1 = that line does not count.
 * Own memory only: no setting is read, nothing waits. */
__attribute__((used, visibility("hidden"))) uint32_t h4_rule_lift(void)
{
    volatile struct h4_state *s = S;
    s->rules++;
    if (!s->on || s->cfg[1] != 1u || !rate_ok()) return 0u;
    s->lifted++;
    return 1u;
}

__attribute__((used, visibility("default"))) void h4_on(void)
{
    look();
    S->on = 1u;
    __sync_synchronize();
    cs_log(H4_LOG, "h4_on", S->cfg[0] | (uint32_t)S->cfg[1] << 8 | S->is24 << 16);
}

__attribute__((used, visibility("default"))) void h4_off(void)
{
    volatile struct h4_state *s = S;
    if (!s->on) return;
    s->on = 0u;
    __sync_synchronize();
    cs_log(H4_LOG, "h4_views", s->views);
    cs_log(H4_LOG, "h4_given", s->given);
    cs_log(H4_LOG, "h4_rules", s->rules);
    cs_log(H4_LOG, "h4_lifted", s->lifted);
    cs_log(H4_LOG, "h4_last", s->last);
}
