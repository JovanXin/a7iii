/*
 * Sixk2430.mod ("6K 24p/30p") - Sony A7 III (ILCE-7M3 FW 4.04) SMOD v2 toggle.
 * The camera-verified kit research/tenbit/hd_6k_native_v3_test (41 blocks) as a MODS toggle:
 *   XAVC S HD 24p 50M -> full-width oversampled readout (mode 0x1f), High 4:2:2 10-bit ~100-112 Mb/s
 *   XAVC S HD 30p 50M -> oversampled 1.2x crop readout (mode 0x13), High 4:2:2 10-bit
 *   XAVC S HD 60p 50M -> stock line-skipped readout, High 4:2:2 10-bit 194M cap
 * Uses comp 0 / IF4 and RTOS code blocks (pipe-1 getter 0x63957624, enc chroma 0x63689922, AIC/SAIC):
 *   after ON (and after OFF) the power switch must go OFF 5 s -> ON (I-cache reload).
 *   Never record 4K while ON (the kit also sets the 4K YC row to comp 0).
 * Lockout: refuses ON and OFF while Pro 422 Bitrate is ON (its 4K 24p row 0x63e34209 must be stock);
 *   Pro 422 Bitrate refuses while this is ON (0x63957624 patched). Pull the battery to switch over.
 *   Pro 422 Advanced can leave 4K 24p on Stock and set the other modes: ON is refused then too (its 4K 30p and HD 120p
 *   rows must be stock, and no HD row may hold the 10-bit values while 6K itself is off).
 * Lockout: refuses ON while Open Gate 3:2 is ON (its front-end record 0x63e0d798 must be stock); Open Gate refuses
 *   ON and OFF while this is ON. OFF is allowed here: the two write no common byte, and it is the way out of both ON.
 * Same safety core as Pro 422 Bitrate: LIRO check, G+0x3c read-only (must be 00), every block
 *   stock-or-target before any write, read-back, rollback. Never writes 0x6433ccac/0x635d6106/0x63957d66/0x63957fe2.
 */

#include <stdint.h>
#include "sixk_blocks.h"
#include "../mod_common/mod_off_kept.h"

#define O_RDONLY    0
#define O_WRONLY    1
#define O_RDWR      2
#define O_CREAT     64
#define O_APPEND    1024

#define NR_write    4
#define NR_open     5
#define NR_close    6
#define NR_pread64  180
#define NR_pwrite64 181

#define PHYS_DELTA  0x60000000u
#define AVCAM_PHYS  0x035c6000u
#define G3C_PHYS    (0x6433ccacu - PHYS_DELTA)

static const uint8_t LIRO_HDR[16] = {
    0x0a, 0x00, 0x00, 0xea, 0x4f, 0x52, 0x49, 0x4c,
    0x04, 0x00, 0x00, 0x00, 0x44, 0x60, 0x5c, 0x63
};

static inline long sc3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}

static inline long sc6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    __asm__ volatile("svc #0"
                     : "+r"(r0)
                     : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7)
                     : "memory");
    return r0;
}

static int sys_open(const char *p, int flags, int mode)
{
    return (int)sc3(NR_open, (long)p, flags, mode);
}

static void sys_close(int fd)
{
    sc3(NR_close, fd, 0, 0);
}

static int pread_all(int fd, uint32_t phys, uint8_t *buf, uint32_t n)
{
    uint32_t got = 0;
    while (got < n) {
        int r = (int)sc6(NR_pread64, fd, (long)(buf + got), (long)(n - got),
                         0, (long)(phys + got), 0);
        if (r <= 0) return -1;
        got += (uint32_t)r;
    }
    return 0;
}

static int pwrite_all(int fd, uint32_t phys, const uint8_t *buf, uint32_t n)
{
    uint32_t put = 0;
    while (put < n) {
        int r = (int)sc6(NR_pwrite64, fd, (long)(buf + put), (long)(n - put),
                         0, (long)(phys + put), 0);
        if (r <= 0) return -1;
        put += (uint32_t)r;
    }
    return 0;
}

static int mem_eq(const uint8_t *a, const uint8_t *b, uint32_t n)
{
    for (uint32_t i = 0; i < n; i++) {
        if (a[i] != b[i]) return 0;
    }
    return 1;
}

static void log_line(const char *tag, uint32_t val)
{
    char buf[64];
    int p = 0;
    while (tag[p] && p < 44) {
        buf[p] = tag[p];
        p++;
    }
    buf[p++] = ' ';
    for (int sh = 28; sh >= 0; sh -= 4) {
        uint32_t d = (val >> sh) & 0xfu;
        buf[p++] = (char)(d < 10 ? ('0' + d) : ('a' + d - 10));
    }
    buf[p++] = '\n';

    int fd = sys_open("/tmp_bt/mods/sixk_2430.log", O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd >= 0) {
        sc3(NR_write, fd, (long)buf, p);
        sys_close(fd);
    }
}

/* The HD 24p, 30p and 60p encoder rows: Pro 422 Advanced writes the same 15 places, at 194M with the same bytes. */
static int p422_row(int i) { return (i >= 9 && i < 14) || (i >= 26 && i < 31) || i >= 36; }

/*
 * on != 0 -> apply all 41 blocks (6K 24p/30p kit v3)
 * on == 0 -> restore all 41 blocks back to exact 4.04 stock bytes
 * Returns 0 on success, negative error code on refusal/failure.
 */
static int sixk_apply(int on)
{
    int fd = sys_open("/dev/mem", O_RDWR, 0);
    if (fd < 0) {
        log_line("open_err", (uint32_t)(-fd));
        return -1;
    }

    /* 1. Verify LIRO header at PA 0x035c6000 */
    uint8_t hdr[16];
    if (pread_all(fd, AVCAM_PHYS, hdr, 16) < 0 || !mem_eq(hdr, LIRO_HDR, 16)) {
        log_line("liro_bad", 0);
        sys_close(fd);
        return -2;
    }

    /* 2. Read G+0x3c (never written); refuse ON unless it is 0x00 */
    uint8_t g3c = 0xff;
    if (pread_all(fd, G3C_PHYS, &g3c, 1) < 0) {
        log_line("g3c_read_err", 0);
        sys_close(fd);
        return -3;
    }
    if (on && g3c != 0x00) {
        log_line("g3c_nonzero", g3c);
        sys_close(fd);
        return -4;
    }

    /* 2b. Lockout: Pro 422 Bitrate (shares the HD encoder rows; its v7h breaks with this mode).
     *     Its 4K 24p row (0x63e34209, never written by this mod) must be stock, else refuse ON and OFF. ON looks at
     *     the 4K 30p and HD 120p rows too (Pro 422 Advanced can leave 4K 24p alone), and at the HD rows in step 3. */
    for (int k = 0; k < (on ? 3 : 1); k++) {
        static const uint32_t P422_ROW[3] = { 0x63e34209u, 0x63e34079u, 0x63e342d1u };
        static const uint8_t P422_SIG_STOCK[3][6] = { { 0x64, 0x33, 0x01, 0x00, 0x05, 0x07 },
                                                      { 0x64, 0x33, 0x01, 0x00, 0x05, 0x07 },
                                                      { 0x64, 0x33, 0x01, 0x00, 0x01, 0x07 } };
        uint8_t sig[6];
        if (pread_all(fd, P422_ROW[k] - PHYS_DELTA, sig, 6) < 0) {
            log_line("p422_sig_err", 0);
            sys_close(fd);
            return -5;
        }
        if (!mem_eq(sig, P422_SIG_STOCK[k], 6)) {
            log_line("sixk_p422_on", ((uint32_t)sig[0] << 24) | ((uint32_t)sig[1] << 16) | ((uint32_t)sig[2] << 8) | sig[3]);
            sys_close(fd);
            return -8;
        }
    }

    /* 2c. Lockout: Open Gate 3:2 (its own sensor window and encoder rows; never both). The first word it writes in
     *     every mode, and the last it restores (0x63e0d798, never written by this mod), must be stock, else refuse ON. */
    if (on) {
        static const uint8_t OG_SIG_STOCK[4] = { 0x60, 0x0c, 0x62, 0x0d };
        uint8_t sig[4];
        if (pread_all(fd, 0x63e0d798u - PHYS_DELTA, sig, 4) < 0) {
            log_line("og_sig_err", 0);
            sys_close(fd);
            return -5;
        }
        if (!mem_eq(sig, OG_SIG_STOCK, 4)) {
            log_line("sixk_og_on", ((uint32_t)sig[3] << 24) | ((uint32_t)sig[2] << 16) | ((uint32_t)sig[1] << 8) | sig[0]);
            sys_close(fd);
            return -9;
        }
    }

    /* 3. Inspect all 41 blocks before writing anything. OFF while 6K itself is not in (it clears an ERR): the encoder rows
     *    belong to Pro 422 then, they are neither judged nor put back. */
    uint8_t prev[TOTAL_BYTES];
    uint8_t need[N_BLOCKS];
    uint32_t pre_cnt = 0; /* count of blocks already holding TARGET before this call */
    int own = 0;          /* block 0 (0x63957624) holds TARGET: 6K itself is in */
    for (int i = 0; i < N_BLOCKS; i++) {
        uint32_t pa  = BLK[i].va - PHYS_DELTA;
        uint32_t off = BLK[i].off;
        uint32_t len = BLK[i].len;
        if (!on && !own && p422_row(i)) { need[i] = 0; continue; }
        if (pread_all(fd, pa, prev + off, len) < 0) {
            log_line("pread_err", (uint32_t)i);
            sys_close(fd);
            return -5;
        }
        int is_stock  = mem_eq(prev + off, STOCK_BYTES + off, len);
        int is_target = mem_eq(prev + off, TARGET_BYTES + off, len);
        if (!is_stock && !is_target) {
            log_line("unexpected_blk", BLK[i].va);
            sys_close(fd);
            return -6;
        }
        if (is_target) pre_cnt++;
        if (is_target && i == 0) own = 1;
        if (on) {
            need[i] = is_target ? 0 : 1;
        } else {
            need[i] = is_stock ? 0 : 1;
        }
    }

    /* 3b. Read-only state report: count of blocks already patched before this call (0x29 = all 41). */
    log_line(on ? "sixk_pre_on" : "sixk_pre_off", pre_cnt);
    if (on && pre_cnt && !own) {
        log_line("sixk_p422_hd", pre_cnt); /* the HD rows are Pro 422's: see 2b */
        sys_close(fd);
        return -8;
    }

    /* 4. Apply writes with rollback on any write or read-back failure */
    int written = 0;
    int fail_idx = -1;
    for (int i = 0; i < N_BLOCKS; i++) {
        if (!need[i]) continue;
        uint32_t pa  = BLK[i].va - PHYS_DELTA;
        uint32_t off = BLK[i].off;
        uint32_t len = BLK[i].len;
        const uint8_t *want = on ? (TARGET_BYTES + off) : (STOCK_BYTES + off);
        uint8_t rb[MAX_BLK_LEN];
        if (pwrite_all(fd, pa, want, len) < 0 ||
            pread_all(fd, pa, rb, len) < 0 ||
            !mem_eq(rb, want, len)) {
            fail_idx = i;
            break;
        }
        written++;
    }

    if (fail_idx >= 0) {
        for (int j = 0; j <= fail_idx; j++) {
            if (!need[j]) continue;
            pwrite_all(fd, BLK[j].va - PHYS_DELTA, prev + BLK[j].off, BLK[j].len);
        }
        log_line("write_fail_rb", (uint32_t)fail_idx);
        sys_close(fd);
        return -7;
    }

    /* 5. Final G+0x3c safety check */
    uint8_t g3c_after = 0xff;
    if (pread_all(fd, G3C_PHYS, &g3c_after, 1) < 0 || (on && g3c_after != 0x00)) {
        log_line("g3c_after_bad", g3c_after);
        sys_close(fd);
        return -8;
    }

    log_line(on ? "sixk_on" : "sixk_off", (uint32_t)written);
    sys_close(fd);
    return 0;
}

/* After a refused OFF (r): does any of the 41 blocks still hold its 6K bytes? 1 also when it cannot be read. The encoder rows
 * say nothing about 6K, Pro 422 has the same bytes there; they count only after a write that failed (-7). */
static int sixk_held(int r)
{
    int fd = sys_open("/dev/mem", O_RDONLY, 0);
    int held = fd < 0;
    for (int i = 0; i < N_BLOCKS && !held; i++) {
        uint8_t b[MAX_BLK_LEN];
        if (r != -7 && p422_row(i)) continue;
        if (pread_all(fd, BLK[i].va - PHYS_DELTA, b, BLK[i].len) < 0 || mem_eq(b, TARGET_BYTES + BLK[i].off, BLK[i].len))
            held = 1;
    }
    if (fd >= 0) sys_close(fd);
    return held;
}

#define SIXK_NAME "6K 24p/30p"
#define SIXK_HERE ((uint32_t)(uintptr_t)&sixk_run)

/* A refused or failed ON must not be listed as ON: the MODS page shows ERR, the reason is in the log. The same for an
 * OFF that left 6K in the camera: ERR, the name says what to do, the next press is an OFF again (mod_off_kept.h). */
__attribute__((used)) int sixk_run(void *bss, int on, uint32_t rec)
{
    (void)bss;
    if (!on) mod_off_again(rec, SIXK_NAME, SIXK_HERE);
    int r = sixk_apply(on);
    if (on && r < 0)
        log_line(mod_show_err(rec, SIXK_NAME, SIXK_HERE) ? "shown_err" : "shown_unchanged", (uint32_t)-r);
    if (!on && r < 0 && sixk_held(r))
        log_line(mod_off_kept(rec, SIXK_NAME, r == -8 ? "6K: turn Pro 422 off first" : "6K: pull the battery", SIXK_HERE)
                 ? "off_shown_err" : "off_shown_unchanged", (uint32_t)-r);
    return r;
}

/* SMOD v2 lifecycle entry point: r1 = on, r4 = the loader's record of this mod (mod_shown.h). */
__attribute__((naked, visibility("default"))) void sixk_life(void)
{
    __asm__ volatile("mov r2, r4\n\tb.w sixk_run");
}
