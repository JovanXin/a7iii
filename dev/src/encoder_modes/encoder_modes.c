/* encoder_modes.c -> EncoderModes.mod ("Encoder Modes"), Sony A7 III (ILCE-7M3 FW 4.04), SMOD v2 + settings page. NEVER RUN ON A REAL CAMERA.
 *
 * SPDX-License-Identifier: GPL-3.0-only
 * Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
 * Copyright (C) 2026 amjadnab
 * Based on amjadnab's a7 III encoder mods <https://github.com/amjadnab/a7iii-encoder-mods> (values and places), which are based on Arcane
 * Lantern's work; memory access, log and recording check after Pro 422 Advanced by abetllacer (GPL-3.0). This is a changed version and not
 * the original of any of them; none of them made or approved it. Terms: LICENSE and NOTICE.
 *
 * One settings row per camera mode; every option is one whole set of the 28 changeable bytes of that mode (em_table.h).
 *   - Before anything is written: 4.04 image header, G+0x3c = 0, 6K and Open Gate off, all rows of Pro 422 at Sony's bytes, and every
 *     row of ours exactly one of its known sets. Otherwise nothing is written and the MODS page says ERR.
 *   - Every row is read back; a failure puts back all rows of this call.
 *   - OFF puts back Sony's bytes in every row that holds one of our sets and touches nothing else. A row we never wrote may belong to
 *     another mod by now and is left alone; one we did write and no longer know is reported (ERR), never guessed at.
 *   - Nothing is changed while Sony reports a movie recording (a failed query counts as one): an ON, an option change or an OFF that
 *     would have to write is refused.
 * RAM only. Log: /tmp_bt/mods/encoder_modes.log */
#include <stdint.h>
#include "em_table.h"
#include "mod_off_kept.h"

#define PHYS(va) ((va) - 0x60000000u)
#define AVCAM_PHYS 0x035c6000u
#define EM_NAME "Encoder Modes"
#define EM_HERE ((uint32_t)(uintptr_t)&em_run)

extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define OPT  __smod_bss           /* the 8 options, copied in by the loader before ON and before every change */
#define OURS (__smod_bss + 8)     /* per mode the option we wrote last: 0 = none, DIRTY = a failed write could not be undone */
#define DIRTY 0xfeu
extern const uint32_t em_vu_api[] __attribute__((visibility("hidden")));

static const uint8_t LIRO_HDR[16] = { 0x0a, 0, 0, 0xea, 0x4f, 0x52, 0x49, 0x4c, 0x04, 0, 0, 0, 0x44, 0x60, 0x5c, 0x63 };
static const uint8_t ISREC_FP[16] = { 0x80, 0xb5, 0x16, 0x22, 0x00, 0xaf, 0x03, 0x23, 0xbd, 0xe8, 0x80, 0x40, 0x71, 0xf6, 0x0d, 0xbb };
/* Whoever holds one of these is ON: 6K 1080p, Open Gate (the first word it writes), then Pro 422 (stream profile and channel format of
 * 4K 24p/30p and HD 24p/30p/60p/120p). None of our options changes any of them, so they stay valid while this mod is ON. */
#define N_LOCK 14
static const struct { uint32_t va; uint8_t n, b[6]; } LOCK[N_LOCK] = {
    { 0x63957624u, 4, { 0x01, 0x4b, 0x7b, 0x44 } }, { 0x63e0d798u, 4, { 0x60, 0x0c, 0x62, 0x0d } },
    { 0x63e34209u, 6, { 0x64, 0x33, 1, 0, 5, 7 } }, { 0x63e34079u, 6, { 0x64, 0x33, 1, 0, 5, 7 } }, { 0x63e345f1u, 6, { 0x64, 0x29, 1, 0, 5, 7 } },
    { 0x63e34529u, 6, { 0x64, 0x29, 1, 0, 5, 7 } }, { 0x63e34461u, 6, { 0x64, 0x2a, 1, 0, 5, 7 } }, { 0x63e342d1u, 6, { 0x64, 0x33, 1, 0, 1, 7 } },
    { 0x63e38a94u, 6, { 0, 1, 1, 3, 5, 7 } }, { 0x63e389f4u, 6, { 0, 1, 1, 3, 5, 7 } }, { 0x63e38c24u, 6, { 0, 1, 1, 3, 5, 7 } },
    { 0x63e38bd4u, 6, { 0, 1, 1, 3, 5, 7 } }, { 0x63e38b84u, 6, { 0, 1, 1, 3, 5, 7 } }, { 0x63e38ae4u, 6, { 0, 1, 1, 2, 1, 7 } } };
static const struct { uint8_t off, n; } FIELD[6] = { { 0x1c, 6 }, { 0x25, 6 }, { 0x38, 4 }, { 0x3c, 1 }, { 0x40, 4 }, { 0x44, 1 } };   /* then 6 channel bytes */

static inline long sc6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r0 __asm__("r0") = a, r1 __asm__("r1") = b, r2 __asm__("r2") = c, r3 __asm__("r3") = d, r4 __asm__("r4") = e, r5 __asm__("r5") = f;
    register long r7 __asm__("r7") = n;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory");
    return r0;
}

static int io(int nr, int fd, uint32_t va, uint8_t *buf, uint32_t n)      /* 180 pread64, 181 pwrite64 */
{
    for (uint32_t k = 0; k < n; ) {
        int r = (int)sc6(nr, fd, (long)(buf + k), (long)(n - k), 0, (long)(PHYS(va) + k), 0);
        if (r <= 0) return -1;
        k += (uint32_t)r;
    }
    return 0;
}

static int mem_eq(const uint8_t *a, const uint8_t *b, uint32_t n)
{
    for (uint32_t i = 0; i < n; i++) if (a[i] != b[i]) return 0;
    return 1;
}

static const char CREDIT[] = "Encoder Modes, a changed version. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>, "
                             "Copyright (C) 2026 amjadnab. GPL-3.0-only, no warranty.\n";

static void log_raw(const char *s, int n)
{
    int fd = (int)sc6(5, (long)"/tmp_bt/mods/encoder_modes.log", 0x441, 0644, 0, 0, 0);
    if (fd >= 0) { sc6(4, fd, (long)s, n, 0, 0, 0); sc6(6, fd, 0, 0, 0, 0, 0); }
}

static void log_line(const char *tag, uint32_t v)
{
    char buf[48]; int n = 0;
    while (tag[n] && n < 30) { buf[n] = tag[n]; n++; }
    buf[n++] = ' ';
    for (int s = 28; s >= 0; s -= 4) { unsigned d = (v >> s) & 0xfu; buf[n++] = (char)(d < 10u ? '0' + d : 'a' + d - 10u); }
    buf[n++] = '\n';
    log_raw(buf, n);
}

static int recording_now(void)                                            /* UI thread only */
{
    const uint8_t *p = (const uint8_t *)(uintptr_t)(em_vu_api[0] & ~1u);
    if (!mem_eq(p, ISREC_FP, 16)) { log_line("em_query_bad", 1); return 1; }
    return ((uint32_t (*)(uint32_t, uint32_t))em_vu_api[0])(0u, 0u) ? 1 : 0;
}

/* Reads (nr 180) or writes (181) the 28 bytes of a mode. */
static int row(int nr, int fd, const em_mode_t *m, uint8_t *b)
{
    for (int f = 0; f < 6; b += FIELD[f].n, f++) if (io(nr, fd, m->row + FIELD[f].off, b, FIELD[f].n) < 0) return -1;
    return io(nr, fd, m->ch, b, 6);
}

/* Which option does the camera hold? 0xff = none of them, -1 = cannot be read. */
static int held(int fd, const em_mode_t *m)
{
    uint8_t b[EM_LEN];
    if (row(180, fd, m, b) < 0) return -1;
    for (int o = 0; o < m->n; o++) if (mem_eq(b, EM_OPT[m->first + o], EM_LEN)) return o;
    return 0xff;
}

static int put(int fd, const em_mode_t *m, int o)
{
    uint8_t b[EM_LEN];
    for (int i = 0; i < EM_LEN; i++) b[i] = EM_OPT[m->first + o][i];
    return row(181, fd, m, b) < 0 || held(fd, m) != o ? -1 : 0;
}

static int apply(int fd, int on, int rec)          /* rec: a movie is being recorded, or we cannot tell */
{
    uint8_t b[16]; int cur[EM_N_MODES], want[EM_N_MODES], foreign = 0, n = 0; uint32_t opts = 0;
    if (io(180, fd, AVCAM_PHYS + 0x60000000u, b, 16) < 0 || !mem_eq(b, LIRO_HDR, 16)) { log_line("em_not_404", 0); return -2; }
    if (on) {
        if (io(180, fd, 0x6433ccacu, b, 1) < 0 || b[0]) { log_line("em_g3c", b[0]); return -4; }
        for (int i = 0; i < N_LOCK; i++)
            if (io(180, fd, LOCK[i].va, b, LOCK[i].n) < 0 || !mem_eq(b, LOCK[i].b, LOCK[i].n)) {
                log_line(i == 0 ? "em_6k_on" : i == 1 ? "em_opengate_on" : "em_pro422_on", LOCK[i].va);
                return -8;
            }
    }
    for (int m = 0; m < EM_N_MODES; m++) {
        cur[m] = held(fd, &EM_MODE[m]);
        want[m] = on && OPT[m] < EM_MODE[m].n ? OPT[m] : 0;
        opts |= (uint32_t)want[m] << (4 * m);
        if (cur[m] < 0) { log_line("em_read_err", (uint32_t)m); return -5; }
        if (cur[m] == 0xff) {
            log_line("em_unexpected", EM_MODE[m].row);
            if (on) return -6;
            if (OURS[m]) foreign = 1;
            want[m] = 0xff;
        }
    }
    for (int m = 0; rec && m < EM_N_MODES; m++) if (cur[m] != want[m]) { log_line("em_rec_refused", (uint32_t)on); return -10; }
    for (int m = 0; m < EM_N_MODES; m++) {
        if (cur[m] == want[m]) continue;
        if (put(fd, &EM_MODE[m], want[m]) < 0) {
            for (; m >= 0; m--)
                if (cur[m] != want[m] && put(fd, &EM_MODE[m], cur[m]) < 0) { OURS[m] = DIRTY; log_line("em_putback_err", (uint32_t)m); }
            log_line("em_write_fail", 0); return -7;
        }
        n++;
    }
    for (int m = 0; m < EM_N_MODES; m++) if (want[m] != 0xff) OURS[m] = (uint8_t)want[m];
    log_line(on ? "em_on" : "em_off", (uint32_t)n); log_line("em_opts", opts);
    return foreign ? -6 : 0;
}

static int em_do(int on)
{
    int rec = recording_now();
    int fd = (int)sc6(5, (long)"/dev/mem", 2, 0, 0, 0, 0);
    if (fd < 0) { log_line("em_open_err", (uint32_t)-fd); return -1; }
    int r = apply(fd, on, rec);
    sc6(6, fd, 0, 0, 0, 0, 0);
    return r;
}

/* on = 1 (ON) / 0 (OFF), rec = the loader's record of this mod */
__attribute__((used)) int em_run(int on, uint32_t rec)
{
    if (on) log_raw(CREDIT, sizeof CREDIT - 1); else mod_off_again(rec, EM_NAME, EM_HERE);
    int r = em_do(on);
    if (on && r) log_line(mod_show_err(rec, EM_NAME, EM_HERE) ? "shown_err" : "shown_unchanged", (uint32_t)-r);
    if (!on && r) log_line(mod_off_kept(rec, EM_NAME, r == -10 ? "Encoder: stop recording first" : "Encoder: pull the battery", EM_HERE) ? "off_shown_err" : "off_shown_unchanged", (uint32_t)-r);
    return r;
}

/* SMOD v2 entry: r0 = on, r4 = the loader's record of this mod (mod_shown.h) */
__attribute__((naked, visibility("default"))) void em_life(void) { __asm__ volatile("mov r1, r4\n\tb.w em_run"); }

/* An option changed while ON */
__attribute__((used)) void em_cfg(int reason) { if (reason == 2) em_do(1); }
