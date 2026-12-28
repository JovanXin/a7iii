/* SPDX-License-Identifier: GPL-3.0-only */
/* steady_range.c -> SteadyRange.mod ("Steady Range"). Sony A7 III (ILCE-7M3), firmware 4.04, SMOD v2, 0 hooks, RAM only.
 *
 * The camera core lets the stabilised sensor move at most  focal length x 1340 / 4096 / 16  (0.30 degrees), 60 times a second
 * worked out anew from one 16-bit number in its working copy of settings item 0xf0024 (+0x1c). This mod makes that number larger.
 * Nothing else is touched. Sony has two limit routines (av-cam 0x638cee24 and 0x638cf1ca). Video and live view: 500 um at most
 * (+0x1a) and the lens's own limit in both. During a photo the 500 um does NOT apply: the first is held by Sony's travel table,
 * the second only by this number; then the chip's own stop. 2x sends for a lens what Sony sends for one twice as long;
 * Max leaves it to Sony's caps (video 500 um) or, in the second routine during a photo, to the chip's stop alone.
 * Found and worked out in notes/steady_range.md. */
#include <stdint.h>
#include "mod_off_kept.h"

#define LOG_PATH "/tmp_bt/mods/steady_range.log"
#define SR_NAME  "Steady Range"
#define LIRO_PA  0x035c6004u          /* "ORIL" */
#define BLOCK_PA 0x04614a9eu          /* the working copy, 128 bytes; av-cam 0x64614a9e */
#define AT_K     0x1cu
#define STOCK    1340u

/* 1.5x, 2x, Max (6x). Max is high enough that from 16 mm up Sony's own caps decide and not this number (16 mm x 8040 = 502 um), and low
 * enough that the core's 16-bit result cannot wrap round below a focal length of 2086 mm. */
#define N_WIDER 3u
static const uint16_t WIDER[N_WIDER] = { 2010u, 2680u, 8040u };

struct sr_state { uint8_t cfg[8]; };  /* the loader writes one byte per option line */
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
#define S ((volatile struct sr_state *)(uintptr_t)__smod_bss)

static long sc6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r0 __asm__("r0") = a, r1 __asm__("r1") = b, r2 __asm__("r2") = c, r3 __asm__("r3") = d, r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f, r7 __asm__("r7") = n;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory");
    return r0;
}
/* One page of the camera core's memory, cached (no O_SYNC): the memory type the core itself uses, so both see the same bytes.
 * Never pread/pwrite here; the same way as Pre-Capture and Open Gate. 0 = not mapped. */
static uint32_t map_page(uint32_t pa, int writable)
{
    int fd = (int)sc6(5, (long)"/dev/mem", 0x80000 | (writable ? 2 : 0), 0, 0, 0, 0);
    if (fd < 0) return 0u;
    long m = sc6(192, 0, 0x1000, writable ? 3 : 1, 1, fd, (long)(pa >> 12));
    sc6(6, fd, 0, 0, 0, 0, 0);
    return !m || (unsigned long)m > 0xfffff000ul ? 0u : (uint32_t)m;
}
static void unmap(uint32_t m) { if (m) sc6(91, (long)m, 0x1000, 0, 0, 0, 0); }

static void note(const char *tag, uint32_t v)
{
    char b[48];
    int n = 0;
    while (tag[n] && n < 30) { b[n] = tag[n]; n++; }
    b[n++] = ' ';
    for (int s = 28; s >= 0; s -= 4) { uint32_t d = (v >> s) & 15u; b[n++] = (char)(d < 10u ? '0' + d : 'a' + d - 10u); }
    b[n++] = '\n';
    int fd = (int)sc6(5, (long)LOG_PATH, 0x441, 0644, 0, 0, 0);
    if (fd >= 0) { sc6(4, fd, (long)b, n, 0, 0, 0); sc6(6, fd, 0, 0, 0, 0, 0); }
}

static int ours(uint32_t k)
{
    for (uint32_t i = 0; i < N_WIDER; i++) if (k == WIDER[i]) return 1;
    return 0;
}

/* Is this 4.04? 0 = yes. */
static int firmware(void)
{
    uint32_t p = map_page(LIRO_PA, 0);
    if (!p) return -2;
    uint32_t w = *(volatile uint32_t *)(uintptr_t)(p + (LIRO_PA & 0xfffu));
    unmap(p);
    return w == 0x4c49524fu ? 0 : -3;                                    /* "ORIL" */
}

/* Is the block the one we know? b = where it is mapped, *k = the number that stands there now. 0 = yes. */
static int look(uint32_t at, uint32_t *k)
{
    static const uint8_t HEAD[4] = { 0x25, 0x21, 0xff, 0x1e };
    volatile const uint8_t *b = (volatile const uint8_t *)(uintptr_t)at;
    for (uint32_t i = 0; i < 4u; i++) if (b[i] != HEAD[i]) return -4;
    if (b[0x1a] != 0xf4u || b[0x1b] != 0x01u) return -5;                 /* Sony's 500 um must stand */
    for (uint32_t i = 0x1eu; i < 0x26u; i++) if (b[i]) return -6;
    if (b[0x26] != 0x32u) return -7;
    *k = *(volatile const uint16_t *)(uintptr_t)(at + AT_K);
    return *k == STOCK || ours(*k) ? 0 : -8;
}

static void store(uint32_t at, uint32_t v)
{
    *(volatile uint16_t *)(uintptr_t)(at + AT_K) = (uint16_t)v;          /* aligned: the core reads the old or the new number, never half */
    __asm__ volatile("dmb ish" ::: "memory");
}

/* 0 = done; below 0 = refused, nothing changed, or (-10) the write did not hold. */
static int put(int on)
{
    uint32_t k = 0u, want = on ? WIDER[S->cfg[0] < N_WIDER ? S->cfg[0] : 0u] : STOCK;   /* an unknown option = the smallest */
    int r = firmware();
    uint32_t p = r ? 0u : map_page(BLOCK_PA, 1), at = p + (BLOCK_PA & 0xfffu);
    if (!r && !p) r = -9;
    if (!r) r = look(at, &k);
    if (!r && k != want) {
        store(at, want);
        if (look(at, &k) || k != want) { r = -10; store(at, STOCK); }    /* never leave anything but Sony's value */
    }
    unmap(p);
    note(r ? "sr_refused" : on ? "sr_on" : "sr_off", r ? (uint32_t)-r : want);
    return r;
}

/* After a refused OFF: may our number still be there? 1 also when it cannot be read. */
static int held(void)
{
    uint32_t p = map_page(BLOCK_PA, 0);
    if (!p) return 1;
    uint32_t k = *(volatile uint16_t *)(uintptr_t)(p + (BLOCK_PA & 0xfffu) + AT_K);
    unmap(p);
    return ours(k);
}

#define HERE ((uint32_t)(uintptr_t)&sr_run)
__attribute__((used)) void sr_run(int on, uint32_t rec)
{
    if (!on) mod_off_again(rec, SR_NAME, HERE);
    int r = put(on);
    if (on && r) (void)mod_show_err(rec, SR_NAME, HERE);
    if (!on && r && held()) (void)mod_off_kept(rec, SR_NAME, "Steady: pull the battery", HERE);
}
__attribute__((naked, visibility("default"))) void sr_life(void) { __asm__ volatile("mov r1, r4\n\tb.w sr_run"); }

/* The option was changed while the mod is ON. */
__attribute__((used)) void sr_cfg(int reason) { if (reason == 2) (void)put(1); }
