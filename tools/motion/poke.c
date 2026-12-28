/* poke.c: only for the virtual camera.  poke PID ADDRESS WORD (hex): writes one word into a program's memory.  Build as feeder.c */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(int c, char **v)
{
    char p[40];
    if (c != 4) return 2;
    uint32_t a = strtoul(v[2], 0, 16), w = strtoul(v[3], 0, 16), old = 0;
    snprintf(p, sizeof p, "/proc/%s/mem", v[1]);
    int fd = open(p, O_RDWR);
    if (fd < 0 || pread(fd, &old, 4, a) != 4 || pwrite(fd, &w, 4, a) != 4) { puts("poke failed"); return 1; }
    printf("poke %08x: %08x -> %08x\n", a, old, w);
    return 0;
}
