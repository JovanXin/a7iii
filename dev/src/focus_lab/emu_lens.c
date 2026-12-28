/* emu_lens.c - a stand-in lens for the VIRTUAL camera (which has none). Never in a pack, never on the real camera.
 *
 *   emu_lens run NEAR FAR POS UNIT MFD_MM SPEED SECONDS   play a lens: fill the variables a lens's report fills in the camera core
 *                                                         and move them after every focus step the core has taken (its own counter
 *                                                         at PA 0x045ffce1, size at 0x045ffce0). SPEED = position units per ms.
 *   emu_lens poke PA HEXBYTES                             write some bytes of the virtual camera's memory
 * Prints a line for every step seen. Build: see tools line in STATE.md. */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

static const uint16_t COEF[8] = { 36, 96, 256, 675, 1783, 4702, 12413, 32768 };
static int fd;
static volatile uint8_t *page(uint32_t pa)
{
    void *p = mmap(0, 0x1000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, (off_t)(pa & ~0xfffu));
    if (p == MAP_FAILED) { perror("mmap"); exit(2); }
    return (volatile uint8_t *)p;
}
static uint32_t now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint32_t)(t.tv_sec * 1000 + t.tv_nsec / 1000000); }

int main(int n, char **a)
{
    fd = open("/dev/mem", O_RDWR);
    if (fd < 0) { perror("/dev/mem"); return 2; }
    if (n == 4 && !strcmp(a[1], "poke")) {
        uint32_t pa = strtoul(a[2], 0, 0);
        for (const char *h = a[3]; h[0] && h[1]; h += 2, pa++) { char b[3] = { h[0], h[1], 0 }; page(pa)[pa & 0xfff] = (uint8_t)strtoul(b, 0, 16); }
        return 0;
    }
    if (n != 9 || strcmp(a[1], "run")) return 1;
    float near = atof(a[2]), far = atof(a[3]), pos = atof(a[4]), unit = atof(a[5]), mfd = atof(a[6]), speed = atof(a[7]), goal = pos;
    volatile uint8_t *lens = page(0x0430e000), *st = page(0x04307000), *set = page(0x045ff000);
    uint8_t last = set[0xce1];
    uint32_t t0 = now(), t = t0, end = (uint32_t)atoi(a[8]) * 1000u, lost = 0;
    printf("start pos %d valid %d counter %d size %d\n", *(volatile uint16_t *)(lens + 0xa18), st[0xd65], last, set[0xce0]);
    fflush(stdout);
    while (now() - t0 < end) {
        int8_t d = (int8_t)(set[0xce1] - last);
        if (d) {
            uint8_t z = set[0xce0] & 7;
            last = set[0xce1];
            goal -= d * ((COEF[z] * unit + 512.0f) / 1024.0f);
            if (goal < far) goal = far;
            if (goal > near) goal = near;
            printf("%u step %d size %d goal %.0f\n", now() - t0, d, z, goal);
            fflush(stdout);
        }
        uint32_t m = now();
        float go = speed * (float)(m - t);
        t = m;
        pos = pos < goal ? (goal - pos < go ? goal : pos + go) : pos - goal < go ? goal : pos - go;
        float x = (pos - far) / (near - far);
        int32_t mm = x < 1e-4f ? -1 : (int32_t)(mfd / x);
        if (st[0xd65] != 1) lost++;
        *(volatile uint16_t *)(lens + 0xa18) = (uint16_t)(pos + 0.5f);
        *(volatile uint16_t *)(lens + 0xa34) = (uint16_t)unit;
        *(volatile uint32_t *)(lens + 0xa44) = (uint32_t)near;
        *(volatile uint32_t *)(lens + 0xa48) = (uint32_t)far;
        *(volatile int32_t *)(st + 0xd60) = mm;
        st[0xd65] = 1;
        usleep(2000);
    }
    printf("end pos %.0f, overwritten %u times\n", pos, lost);
    st[0xd65] = 0;
    *(volatile uint16_t *)(lens + 0xa18) = 0;
    *(volatile uint32_t *)(lens + 0xa44) = *(volatile uint32_t *)(lens + 0xa48) = 0;
    return 0;
}
