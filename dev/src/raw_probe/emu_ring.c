/* emu_ring.c - plays the hardware that writes the small RAW picture, for the VIRTUAL camera (which leaves it empty). Never in a
 * pack, never on the real camera.
 *
 *   emu_ring SECONDS       Sony's firmware runs as always and tells the channel 0xf3020280 every frame where to write. This program
 *                          reads that address and writes a test picture there, line by line, first to last, before the next frame.
 * The picture: eight RGGB colour bars (black 512) that move by 8 pixels per frame, and the number of the picture as 16 blocks of
 * 8 x 8 pixels at the top left (block = one bit, lowest bit first).
 * Build: re_venv/bin/python -m ziglang cc -target arm-linux-musleabi -mcpu=cortex_a5 -static -Os -s -o emu_ring emu_ring.c */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

static int fd;
static volatile uint32_t *map(uint32_t pa, uint32_t len, int prot)
{
    void *p = mmap(0, len, prot, MAP_SHARED, fd, (off_t)pa);
    if (p == MAP_FAILED) { perror("mmap"); exit(2); }
    return (volatile uint32_t *)p;
}
static uint32_t now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint32_t)(t.tv_sec * 1000 + t.tv_nsec / 1000000); }

static uint16_t pixel(uint32_t x, uint32_t y, uint32_t w, uint32_t n)
{
    static const uint8_t RGB[8][3] = { { 9, 9, 9 }, { 9, 9, 1 }, { 1, 9, 9 }, { 1, 9, 1 }, { 9, 1, 9 }, { 9, 1, 1 }, { 1, 1, 9 }, { 1, 1, 1 } };
    if (y < 8 && x < 128) return (n >> (x / 8) & 1) ? 12000 : 600;
    uint32_t c = (y & 1) + (x & 1);
    return (uint16_t)(512 + 1200 * RGB[((x & ~1u) + 8 * n) % w * 8 / w][c] + (x * 31 + y * 17 + n * 7) % 61);
}

int main(int argc, char **a)
{
    uint32_t t0 = now(), end = argc > 1 ? (uint32_t)atoi(a[1]) * 1000u : 5000u, n = 0, late = 0, last = 0;
    fd = open("/dev/mem", O_RDWR | O_SYNC);
    if (fd < 0) { perror("/dev/mem"); return 2; }
    volatile uint32_t *pqd = map(0xf3020000, 0x1000, PROT_READ), *idt = map(0xf3031000, 0x1000, PROT_READ);
    volatile uint8_t *ring = (volatile uint8_t *)map(0xfe400000, 0x80000, PROT_READ | PROT_WRITE);
    while (now() - t0 < end) {
        uint32_t to = pqd[0x2a0 / 4], wh = idt[0x7c8 / 4], w = wh >> 16, h = wh & 0xffff;
        if (to == last || to < 0xfe400000 || w < 128 || h < 16 || to + w * h * 2 > 0xfe480000) { usleep(500); continue; }
        last = to;
        volatile uint32_t *d = (volatile uint32_t *)(ring + (to - 0xfe400000));
        for (uint32_t y = 0; y < h; y++)
            for (uint32_t x = 0; x < w; x += 2) *d++ = pixel(x, y, w, n) | (uint32_t)pixel(x + 1, y, w, n) << 16;
        if (pqd[0x2a0 / 4] != to) late++;
        n++;
    }
    printf("%u pictures in %u ms, %u of them not finished before the next frame\n", n, now() - t0, late);
    return 0;
}
