/* lvtest.c - asks the camera's core for live-view JPEGs through /dev/uipc and saves them. Test program for the virtual camera only.
 * lvtest [pictures 30] [width 1024] [level 5] [fps 30] [selector pin 0..2] : /tmp/lv0.jpg ... /tmp/lv2.jpg, one line per picture.
 * The messages come from apps/camera-daemon/src/osal.c, MIT, (c) 2026 ivica00 (linked in unchanged). */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include "a6400_osal.h"

/* The same message Sony's libInfraStreamingServer.so (4.04) builds in pvtSfrSetPath: fn 6 = connect the picture, 2 = start, 1 = stop, 7 = disconnect */
static int path(struct a6400_uipc *u, uint32_t fn, int jpeg, uint32_t fps, uint32_t width, uint32_t level, uint32_t kb)
{
    uint8_t *m = 0, *r = 0; int st = -1, rc;
    a6400_uipc_purge(u);
    if ((rc = a6400_uipc_valloc(u, A6400_UIPC_Q_SCALAR, (void **)&m, 88))) return rc;
    memset(m, 0, 88);
    uint32_t h[5] = { u->reply_qid, 0xa0a0a0a0u, 1u | 88u << 16, 20u, 20u }; memcpy(m, h, 20);
    uint8_t *p = m + 20; uint16_t v[4] = { 0x2009, 0x100, 0x44, 1 }; memcpy(p, v, 8); memcpy(p + 8, &fn, 4);
    p[15] = 0x50; p[17] = (uint8_t)fps; p[18] = 1; p[19] = (uint8_t)level; p[20] = (uint8_t)width; p[21] = (uint8_t)(width >> 8);
    memcpy(p + 24, &kb, 4); p[29] = 1; p[30] = 4; p[64] = (uint8_t)jpeg;
    if (a6400_uipc_send(u, A6400_UIPC_Q_SCALAR, m)) { a6400_uipc_free_msg(u, A6400_UIPC_Q_SCALAR, m); return -5; }
    if ((rc = a6400_uipc_recv(u, u->reply_qid, (void **)&r, 5000)) || !r) return rc ? rc : -71;
    memcpy(&st, r + 32, 4); a6400_uipc_free_msg(u, u->reply_qid, r); return st;
}

static uint32_t ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint32_t)(t.tv_sec * 1000 + t.tv_nsec / 1000000); }

/* lvtest pins : which picture stages are connected to which (questions only, changes nothing) */
static int pins(void)
{
    static const struct { const char *n; uint32_t q; } S[] = { { "ISP", 0x00050004 }, { "VDF", 0x0059000e }, { "DISP", 0x005a0048 }, { "ENC", 0x01670464 }, { "GFX", 0x00b201aa } };
    struct a6400_uipc u; if (a6400_uipc_open(&u)) return 1;
    for (int s = 0; s < 5; s++) for (uint32_t dir = 1; dir < 3; dir++) for (uint32_t no = 0; no < 8; no++) {
        uint32_t w[8]; int r = a6400_df_get_pin_info(&u, S[s].q, 0, dir, no, w, 300);
        if (r) { printf("%s %s %u: rc %d\n", S[s].n, dir == 1 ? "in" : "out", no, r); if (r != 0) break; continue; }
        printf("%s %s %u:", S[s].n, dir == 1 ? "in" : "out", no); for (int i = 0; i < 8; i++) printf(" %08x", w[i]); puts("");
    }
    a6400_uipc_close(&u); return 0;
}

/* One picture: 0 = got it (saved to file when name is given) */
static int shot(struct a6400_dmm *d, int mem, const char *name, int talk)
{
    struct a6400_jpeg_result j; memset(&j, 0, sizeof j);
    if (a6400_scalar_get_jpeg(d, 800, &j) || j.err || !j.ready) return 1;
    uint32_t phys = 0, size = 0, len = 0; int o = a6400_dmm_open_unit(d, j.handle1, &phys, &size); uint8_t *m = MAP_FAILED;
    if (!o && phys && size && size < 0x200000) m = mmap(0, (size + 4095) & ~4095u, PROT_READ, MAP_SHARED, mem, phys);
    if (m != MAP_FAILED) {
        uint32_t up = j.size_upper_bound < size ? j.size_upper_bound : size; uint8_t *b = malloc(up); memcpy(b, m, up);
        for (len = up; len > 2 && !(b[len - 2] == 0xff && b[len - 1] == 0xd9); len--) ;
        if (name) { int h = open(name, O_CREAT | O_TRUNC | O_WRONLY, 0644); if (write(h, b, len) != (int)len) puts("write"); close(h); }
        if (talk) printf("  handles %x %x at %08x size %u, at most %u, JPEG %u, starts %02x%02x\n", j.handle1, j.handle2, phys, size, up, len, b[0], b[1]);
        free(b); munmap(m, (size + 4095) & ~4095u);
    } else printf("  handles %x %x open %d at %08x size %u\n", j.handle1, j.handle2, o, phys, size);
    a6400_dmm_close_unit(d, j.handle1); a6400_dmm_free_unit(d, j.handle1);
    if (j.handle2 && j.handle2 != 0xffff) { a6400_dmm_close_unit(d, j.handle2); a6400_dmm_free_unit(d, j.handle2); }
    return 0;
}

/* lvtest try QUEUE NO [QUEUE NO ...] : connect one output after the other to the encoder's input 0 and wait 3 s for pictures */
static int try(int n, char **a)
{
    int mem = open("/dev/mem", O_RDONLY | O_SYNC); struct a6400_uipc u; if (a6400_uipc_open(&u)) return 1; struct a6400_dmm d = { &u };
    for (int i = 0; i + 1 < n; i += 2) {
        uint32_t q = strtoul(a[i], 0, 16), no = strtoul(a[i + 1], 0, 0), s1 = ~0u, s2 = ~0u, src[4] = { 0, 2, no, q }, dst[4] = { 0, 1, 0, 0x01670464 };
        int r5 = a6400_dmm_set_rule(&d, 5, 0), p6 = path(&u, 6, 1, 30, 1024, 5, 300), c = a6400_df_pin_connect(&u, q, src, dst, &s1, 1500), p2 = path(&u, 2, 1, 30, 1024, 5, 300), got = 0;
        uint32_t w[8]; a6400_df_get_pin_info(&u, 0x01670464, 0, 1, 0, w, 300);
        printf("%08x out %u: rule %d connect %d, pins %d (%x), encoder in 0 is %s, start %d\n", q, no, r5, p6, c, s1, w[5] ? "free" : "connected", p2); fflush(stdout);
        char f[32]; sprintf(f, "/tmp/lv%x_%u.jpg", q >> 16, no);
        for (uint32_t t0 = ms(); ms() - t0 < 3000; usleep(8000)) if (!shot(&d, mem, got ? 0 : f, got < 3)) got++;
        c = a6400_df_pin_disconnect(&u, q, 0, 2, no, &s2, 1500);
        printf("  %d pictures in 3 s; stop %d, pins off %d (%x), ", got, path(&u, 1, 0, 30, 640, 11, 50), c, s2); printf("disconnect %d, rule %d\n", path(&u, 7, 0, 30, 640, 11, 50), a6400_dmm_set_rule(&d, 0, 0)); fflush(stdout);
    }
    a6400_uipc_close(&u); return 0;
}

/* Newest live picture unit (type 0x000e0b00) in the kernel's list; *r = its place in the order */
static uint32_t newest(uint32_t *r)
{
    static char b[65536]; int f = open("/proc/udm/dmm_units", O_RDONLY), n = 0, k; if (f < 0) return 0;
    while (n < (int)sizeof b - 1 && (k = read(f, b + n, sizeof b - 1 - n > 4096 ? 4096 : sizeof b - 1 - n)) > 0) n += k;
    close(f); b[n] = 0; uint32_t best = 0, br = 0;
    for (char *p = b, *e; p && *p; p = e ? e + 1 : 0) {
        e = strchr(p, '\n'); if (e) *e = 0; unsigned h, t, st, al, op, rd, se, re, ad, sz;
        if (sscanf(p, "%x %x %x %x %x %x %x %x %x %x", &h, &t, &st, &al, &op, &rd, &se, &re, &ad, &sz) < 10 || t != 0x000e0b00 || sz < 0x1000) continue;
        if (!best || (int32_t)(re - br) > 0) best = h, br = re;
    }
    if (r) *r = br; return best;
}

/* lvtest feed SECONDS WIDTH LEVEL : hand the newest live pictures to the encoder ourselves */
static int feed(int n, char **a)
{
    int sec = n > 0 ? atoi(a[0]) : 3, wid = n > 1 ? atoi(a[1]) : 640, lev = n > 2 ? atoi(a[2]) : 8, mem = open("/dev/mem", O_RDONLY | O_SYNC);
    struct a6400_uipc u; if (a6400_uipc_open(&u)) return 1; struct a6400_dmm d = { &u }; uint32_t last = 0; int push = 0, got = 0, seen = 0, bad = 0;
    printf("rule %d connect %d start %d\n", a6400_dmm_set_rule(&d, 5, 0), path(&u, 6, 1, 30, wid, lev, 300), path(&u, 2, 1, 30, wid, lev, 300)); fflush(stdout);
    for (uint32_t t0 = ms(); ms() - t0 < (uint32_t)sec * 1000; usleep(5000)) {
        uint32_t re, h = newest(&re); if (!h || h == last) { usleep(5000); continue; }
        last = h; seen++; uint32_t phys = 0, size = 0; int o = a6400_dmm_open_unit(&d, h, &phys, &size); if (o || !phys) { bad++; continue; }
        uint8_t *m = mmap(0, 0x2000, PROT_READ, MAP_SHARED, mem, phys & ~4095u), c[0x1000]; if (m == MAP_FAILED) { bad++; a6400_dmm_close_unit(&d, h); continue; }
        memcpy(c, m + (phys & 4095), sizeof c); munmap(m, 0x2000); a6400_dmm_close_unit(&d, h);
        if (seen < 3) { printf("unit %x at %08x size %u:", h, phys, size); for (int i = 0; i < 40; i++) printf("%s%08x", i % 8 ? " " : "\n  ", ((uint32_t *)c)[i]); puts(""); }
        uint16_t r1 = 0, r2 = 0, yh = 0; uint32_t yt = 0, cnt = *(uint32_t *)(c + 12), off = *(uint32_t *)(c + 16), so = 0;
        for (uint32_t i = 0; i < cnt && i < 64 && off < 0xfe0; i++) { if (*(uint32_t *)(c + off + 4) == 0) { so = *(uint32_t *)(c + off + 12); break; } off = *(uint32_t *)(c + off + 20); }
        if (so && so < 0xfc0) { memcpy(&yt, c + so + 4, 4); memcpy(&yh, c + so + 8, 2); if (seen < 3) { printf("  picture part at %x:", so); for (int i = 0; i < 16; i++) printf(" %08x", *(uint32_t *)(c + so + i * 4)); puts(""); } }
        int f1 = a6400_dmm_ref_unit(&d, 0x000e0b00, h, &r1), f2 = yh && yh != 0xffff ? a6400_dmm_ref_unit(&d, yt, yh, &r2) : 99, p = f1 ? 98 : a6400_scalar_push_yc(&d, h, 0x000e0b00);
        if (seen < 3) printf("  ref %d %d push %d\n", f1, f2, p);
        if (p) { bad++; continue; }
        push++; char fn[32]; sprintf(fn, "/tmp/lvf%d.jpg", got % 3);
        for (uint32_t t1 = ms(); ms() - t1 < 200; usleep(4000)) if (!shot(&d, mem, fn, got < 3)) { got++; break; }
        if (push > 4 && !got) break;
    }
    printf("new pictures seen %d, handed over %d, JPEGs %d, bad %d; ", seen, push, got, bad); printf("stop %d ", path(&u, 1, 0, 30, 640, 11, 50)); printf("disconnect %d rule %d\n", path(&u, 7, 0, 30, 640, 11, 50), a6400_dmm_set_rule(&d, 0, 0));
    a6400_uipc_close(&u); return 0;
}

int main(int n, char **a)
{
    if (n > 1 && !strcmp(a[1], "feed")) return feed(n - 2, a + 2);
    if (n > 1 && !strcmp(a[1], "pins")) return pins();
    if (n > 1 && !strcmp(a[1], "try")) return try(n - 2, a + 2);
    int want = n > 1 ? atoi(a[1]) : 30, got = 0, mem = open("/dev/mem", O_RDONLY | O_SYNC);
    struct a6400_uipc u; struct a6400_dmm d = { &u };
    struct a6400_scalar_path_cfg p = { 1, n > 4 ? atoi(a[4]) : 30, n > 2 ? atoi(a[2]) : 1024, n > 3 ? atoi(a[3]) : 5, 300, 3000, n > 5 ? atoi(a[5]) : 0 };
    int r = a6400_uipc_open(&u); printf("open %d reply queue %08x pool %u\n", r, u.reply_qid, u.pool_size); if (r) return 1;
    printf("rule 5: %d\n", a6400_dmm_set_rule(&d, 5, 0)); uint32_t t0 = ms();
    int how = n > 6 ? atoi(a[6]) : 0, secs = n > 7 ? atoi(a[7]) : 25;      /* how: 1 = live view ON message first, 2 = the other start message */
    if (how & 4) { t0 = ms(); printf("connect: %d after ", path(&u, 6, 1, p.rate_fps, p.width, p.comp_level, p.param_val)); printf("%u ms\n", ms() - t0); t0 = ms(); }
    if (how & 1) printf("live view on: %d\n", a6400_scalar_set_liveview(&d, 1, 3000));
    printf("start: %d after ", how & 2 ? a6400_scalar_set_path_uvc(&d, 1, p.rate_fps, p.width, (uint8_t)p.comp_level, 300, 3000) : a6400_scalar_set_path(&d, &p)); printf("%u ms\n", ms() - t0); t0 = ms();
    uint32_t last = t0;
    while (got < want && ms() - t0 < (uint32_t)secs * 1000u) {
        struct a6400_jpeg_result j; memset(&j, 0, sizeof j);
        r = a6400_scalar_get_jpeg(&d, 800, &j);
        if (r || j.err || !j.ready) { if (ms() - last > 5000) { printf("nothing: rc %d err %u ready %u\n", r, j.err, j.ready); last = ms(); } usleep(8000); continue; }
        uint32_t phys = 0, size = 0; int o = a6400_dmm_open_unit(&d, j.handle1, &phys, &size); uint8_t *m = MAP_FAILED; uint32_t len = 0;
        if (!o && phys && size && size < 0x200000) m = mmap(0, (size + 4095) & ~4095u, PROT_READ, MAP_SHARED, mem, phys);
        if (m != MAP_FAILED) {
            uint32_t up = j.size_upper_bound < size ? j.size_upper_bound : size; uint8_t *b = malloc(up); memcpy(b, m, up);
            for (len = up; len > 2 && !(b[len - 2] == 0xff && b[len - 1] == 0xd9); len--) ;
            if (got < 3) { char f[32]; sprintf(f, "/tmp/lv%d.jpg", got); int h = open(f, O_CREAT | O_TRUNC | O_WRONLY, 0644); if (write(h, b, len) != (int)len) puts("write"); close(h); }
            printf("%d: %u ms, handles %x %x, open %d at %08x size %u, at most %u, JPEG %u, starts %02x%02x\n", got, ms() - last, j.handle1, j.handle2, o, phys, size, up, len, b[0], b[1]);
            free(b); munmap(m, (size + 4095) & ~4095u);
        } else printf("%d: handles %x %x open %d at %08x size %u\n", got, j.handle1, j.handle2, o, phys, size);
        last = ms(); a6400_dmm_close_unit(&d, j.handle1); a6400_dmm_free_unit(&d, j.handle1);
        if (j.handle2 && j.handle2 != 0xffff) { a6400_dmm_close_unit(&d, j.handle2); a6400_dmm_free_unit(&d, j.handle2); }
        got++;
    }
    printf("%d pictures in %u ms\n", got, ms() - t0);
    p.enable = 0; printf("stop: %d\n", how & 2 ? a6400_scalar_set_path_uvc(&d, 0, 0, 0, 0, 0, 3000) : a6400_scalar_set_path(&d, &p));
    if (how & 4) printf("disconnect: %d\n", path(&u, 7, 0, 30, 0x280, 11, 50));
    if (how & 1) printf("live view off: %d\n", a6400_scalar_set_liveview(&d, 0, 3000)); printf("rule 0: %d\n", a6400_dmm_set_rule(&d, 0, 0)); a6400_uipc_close(&u); return got ? 0 : 2;
}
