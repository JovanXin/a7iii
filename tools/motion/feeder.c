/* feeder.c: only for the virtual camera, which has no stabiliser. Writes counting numbers where the camera core of a real
 * A7 III keeps them: 60 pictures and 480 packets per second.  feeder SECONDS
 * Build: zig cc -target arm-linux-musleabi -static -Os feeder.c -o feeder */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
int main(int c, char **v)
{
    int fd = open("/dev/mem", O_RDWR | O_CLOEXEC), n = 0, secs = c > 1 ? atoi(v[1]) : 10;
    volatile uint8_t *r = mmap(0, 0x7000, 3, MAP_SHARED, fd, 0x0460e000), *p = mmap(0, 0x1000, 3, MAP_SHARED, fd, 0x040bd000);
    if (fd < 0 || r == MAP_FAILED || p == MAP_FAILED) { puts("no /dev/mem"); return 1; }
    struct timespec t0, t;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    for (int m = 1; ; m++) {                                    /* sleeps 10 ms (HZ = 100), then writes what became due meanwhile */
        while (clock_gettime(CLOCK_MONOTONIC, &t), (t.tv_sec - t0.tv_sec) * 480ll + (t.tv_nsec - t0.tv_nsec) * 480ll / 1000000000 < m) usleep(300);
        int16_t y = (int16_t)m, q = (int16_t)-m, z = (int16_t)(m * 2);
        p[0xb30 + 0x2a] = (uint16_t)y >> 8; p[0xb30 + 0x2b] = (uint8_t)y; p[0xb30 + 0x2c] = (uint16_t)q >> 8; p[0xb30 + 0x2d] = (uint8_t)q;
        p[0xb30 + 0x5c] = (uint16_t)z >> 8; p[0xb30 + 0x5d] = (uint8_t)z;
        uint16_t h = (uint16_t)(m * 40503); p[0xb30 + 0x10] = h >> 8; p[0xb30 + 0x11] = (uint8_t)h;     /* so that a half-written packet has a wrong check sum */
        uint16_t x = 0x0f0f;                                    /* Sony's check: all half-words together give 0x0f0f */
        for (int k = 0; k < 63; k++) x ^= ((volatile uint16_t *)(p + 0xb30))[k];
        ((volatile uint16_t *)(p + 0xb30))[63] = x;
        if (m % 8 == 0) {
            volatile uint16_t *idx = (volatile uint16_t *)(r + 0xfaa);
            uint32_t i = (*idx + 1) & 15;
            *idx = (uint16_t)i;                                 /* the number first, like Sony */
            volatile int16_t *e = (volatile int16_t *)(r + 0xfb2 + 20 * i);
            n++;
            e[0] = (int16_t)n; e[1] = (int16_t)-n; e[2] = (int16_t)(2 * n); e[3] = 35; e[4] = (int16_t)(3 * n); e[5] = (int16_t)(-3 * n); e[7] = 60; e[8] = 0x0100;
        }
        if (t.tv_sec - t0.tv_sec >= secs) break;
    }
    printf("fed %d pictures\n", n);
    return 0;
}
