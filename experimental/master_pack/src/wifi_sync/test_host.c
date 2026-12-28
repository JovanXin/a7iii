/* test_host.c - the photo server of ws_core.c on a computer, for tests only: it listens on 127.0.0.1 and nowhere else and
 * reads two folders as the two memory cards.   test_host PORT CARD1 CARD2 PIN     ("-" = no card / no PIN)
 * Commands on standard input, one per line:  hold 0|1   shot   send 0|1|2   which 0|1|2   speed KB_PER_S (0 = no limit)
 *   card 1|2 FOLDER|-   cut (all connections break)   stat   quit */
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "ws_core.h"
#include "af_boxes.h"

static struct ws W;
static char card[2][512];
static u32 speed, bucket, bucket_ms, opens, reads;

static u32 clock_x = 1;                                              /* "clock 40": waiting times pass 40 times as fast */
u32 os_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (u32)(t.tv_sec * 1000u + (u32)(t.tv_nsec / 1000000)) * clock_x; }
void os_sleep(u32 ms) { usleep(ms * 1000u); }
int os_poll(struct ws_poll *p, u32 n, int ms)
{
    struct pollfd q[16];
    for (u32 i = 0; i < n; i++) { q[i].fd = p[i].fd; q[i].events = (short)((p[i].events & WS_IN ? POLLIN : 0) | (p[i].events & WS_OUT ? POLLOUT : 0)); q[i].revents = 0; }
    int r = poll(q, n, ms);
    for (u32 i = 0; i < n; i++) p[i].revents = (short)((q[i].revents & POLLIN ? WS_IN : 0) | (q[i].revents & POLLOUT ? WS_OUT : 0) | (q[i].revents & (POLLERR | POLLNVAL | POLLHUP) ? 8 : 0));
    return r < 0 && errno == EINTR ? 0 : r;
}
int os_accept(int fd)
{
    int c = accept(fd, 0, 0), one = 1, sb = 262144;
    if (c < 0) return -1;
    fcntl(c, F_SETFL, O_NONBLOCK);
    setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
    setsockopt(c, SOL_SOCKET, SO_SNDBUF, &sb, sizeof(sb));
    return c;
}
int os_recv(int fd, void *b, u32 n) { ssize_t r = recv(fd, b, n, 0); return r >= 0 ? (int)r : errno == EAGAIN || errno == EINTR ? -1 : -2; }
static u32 drain, way, way_ms;                                       /* "drain 40": a radio on which 40 bytes per ms are confirmed */
int os_send(int fd, const void *b, u32 n)
{
    if (speed) {
        u32 now = os_ms();
        bucket += (now - bucket_ms) * speed;
        bucket_ms = now;
        if (bucket > 262144u) bucket = 262144u;
        if (bucket < 1024u) { usleep(1000); return -1; }
        if (n > bucket) n = bucket;
    }
    ssize_t r = send(fd, b, n, 0);
    if (r > 0 && speed) bucket -= (u32)r;
    if (r > 0 && drain) way += (u32)r;
    return r >= 0 ? (int)r : errno == EAGAIN || errno == EINTR ? -1 : -2;
}
int os_unsent(int fd)
{
    int n = 0;
    socklen_t l = sizeof(n);
    if (drain) { u32 now = os_ms(), d = (now - way_ms) * drain; way_ms = now; return (int)(way = d < way ? way - d : 0); }
    return getsockopt(fd, SOL_SOCKET, SO_NWRITE, &n, &l) ? 0 : n;
}
u32 os_here(int fd) { struct sockaddr_in a; socklen_t l = sizeof(a); return getsockname(fd, (struct sockaddr *)&a, &l) ? 0 : a.sin_addr.s_addr; }
int os_connect(u32 ip, u16 port)
{
    struct sockaddr_in a;
    int one = 1, c = socket(AF_INET, SOCK_STREAM, 0);
    if (c < 0) return -1;
    memset(&a, 0, sizeof(a));
    a.sin_family = AF_INET;
    a.sin_port = htons(port);
    a.sin_addr.s_addr = ip;
    fcntl(c, F_SETFL, O_NONBLOCK);
    setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
    if (connect(c, (struct sockaddr *)&a, sizeof(a)) && errno != EINPROGRESS) { close(c); return -1; }
    return c;
}
void os_shut(int fd) { shutdown(fd, SHUT_WR); }
void os_close(int fd) { close(fd); }
int os_recvfrom(int fd, void *b, u32 n, u32 *ip, u16 *port)
{
    struct sockaddr_in a;
    socklen_t l = sizeof(a);
    ssize_t r = recvfrom(fd, b, n, 0, (struct sockaddr *)&a, &l);
    if (r < 0) return -1;
    *ip = a.sin_addr.s_addr;
    *port = ntohs(a.sin_port);
    return (int)r;
}
void os_sendto(int fd, const void *b, u32 n, u32 ip, u16 port)
{
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons(port), .sin_addr.s_addr = ip };
    sendto(fd, b, n, 0, (struct sockaddr *)&a, sizeof(a));
}

/* "boxes FILE": the two places of the camera core's memory, one behind the other; "boxes -" = not readable */
static u8 core[AF_A_BYTES + AF_B_BYTES];
static u32 has_core;
static struct af_clock core_clock;
static int core_read(u32 va, void *to, u32 n)
{
    if (va >= AF_A && va - AF_A <= AF_A_BYTES - n) memcpy(to, core + (va - AF_A), n);
    else if (va >= AF_B && va - AF_B <= AF_B_BYTES - n) memcpy(to, core + AF_A_BYTES + (va - AF_B), n);
    else abort();
    return 1;
}
u32 os_boxes(char *out)
{
    struct af_seen s;
    if (!has_core || !af_look(core_read, &s)) return 0;
    if (!af_fresh(&core_clock, s.picture, os_ms())) { s.n = 0; s.state = AF_GREY; }
    return (u32)(af_json(out, &s) - out);
}

static DIR *walk;
static char walk_dir[600];
static int guard(void) { if (W.held) { fprintf(stderr, "CARD TOUCHED WHILE BUSY\n"); abort(); } return 0; }
u32 fs_cards(char l[2]) { guard(); l[0] = card[0][0] ? 'A' : 0; l[1] = card[1][0] ? 'C' : 0; return (u32)!!l[0] + (u32)!!l[1]; }
static void local(const char *p, char *out, size_t n) { snprintf(out, n, "%s%s", card[p[0] == 'C'], p + 2); }
int fs_next(struct ws_find *f)
{
    struct dirent *d;
    struct stat s;
    char path[900];
    guard();
    while (walk && (d = readdir(walk))) {
        if (d->d_name[0] == '.' || strlen(d->d_name) > 15) continue;
        snprintf(path, sizeof(path), "%s/%s", walk_dir, d->d_name);
        if (stat(path, &s)) continue;
        struct tm *t = localtime(&s.st_mtime);
        strcpy(f->name, d->d_name);
        f->size = (u32)s.st_size;
        f->big = s.st_size >> 32 != 0;
        f->dir = S_ISDIR(s.st_mode);
        f->when = (u32)(((t->tm_year - 80) << 9 | (t->tm_mon + 1) << 5 | t->tm_mday) << 16 | t->tm_hour << 11 | t->tm_min << 5 | t->tm_sec / 2);
        return 0;
    }
    if (walk) closedir(walk);
    walk = 0;
    return 1;
}
int fs_first(const char *pattern, struct ws_find *f)
{
    guard();
    local(pattern, walk_dir, sizeof(walk_dir));
    walk_dir[strlen(walk_dir) - 2] = 0;
    if (walk) closedir(walk);
    walk = opendir(walk_dir);
    return walk ? fs_next(f) : -1;
}
int fs_open(const char *p) { char t[900]; guard(); local(p, t, sizeof(t)); opens++; return open(t, O_RDONLY); }
int fs_seek(int h, u32 at) { guard(); return lseek(h, at, SEEK_SET) == (off_t)at ? 0 : -1; }
int fs_read(int h, void *b, u32 n) { guard(); reads++; return (int)read(h, b, n); }
void fs_close(int h) { close(h); }

static int sock(int type, int port)
{
    int s = socket(AF_INET, type, 0), one = 1;
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons((u16)port), .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    if (bind(s, (struct sockaddr *)&a, sizeof(a)) || (type == SOCK_STREAM && listen(s, 16))) { perror("bind"); exit(1); }
    return s;
}
static void set_card(int i, const char *p) { snprintf(card[i], sizeof(card[i]), "%s", *p == '-' ? "" : p); }

/* Memory with a forbidden page before and right behind it: any access outside stops the program. */
static void *fenced(size_t n)
{
    size_t pg = (size_t)getpagesize(), len = (n + pg - 1) / pg * pg;
    char *m = mmap(0, len + 2 * pg, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0);
    if (m == MAP_FAILED) exit(1);
    mprotect(m, pg, PROT_NONE);
    mprotect(m + pg + len, pg, PROT_NONE);
    return m + pg + (len - n);
}

int main(int argc, char **argv)
{
    char line[700];
    u32 in = 0;
    if (argc < 5) return 2;
    signal(SIGPIPE, SIG_IGN);
    set_card(0, argv[2]);
    set_card(1, argv[3]);
    W.lfd = sock(SOCK_STREAM, atoi(argv[1]));
    W.ufd = sock(SOCK_DGRAM, atoi(argv[1]) + 1);
    W.mfd = -1;
    W.ip = 0x0100007f;
    strcpy(W.host, "a7iii");
    if (*argv[4] != '-') { W.ask_pin = 1; snprintf(W.pin, sizeof(W.pin), "%s", argv[4]); }
    int r = open("/dev/urandom", O_RDONLY);
    u8 k[20];
    if (read(r, k, 20) != 20) return 1;
    close(r);
    for (int i = 0; i < 16; i++) sprintf(W.key + 2 * i, "%02x", k[i]);
    for (int i = 0; i < 4; i++) sprintf(W.gen + 2 * i, "%02x", k[16 + i]);
    fcntl(0, F_SETFL, O_NONBLOCK);
    bucket_ms = os_ms();
    ws_start(&W, calloc(1, WS_MEM));
    for (u32 i = 0; i < WS_CONNS; i++) W.c[i].buf = fenced(WS_BUF);
    W.item = fenced(WS_ITEMS * sizeof(struct ws_item));
    W.hash = fenced(WS_HASH * 2u);
    printf("ready\n");
    fflush(stdout);
    for (;;) {
        ws_step(&W, 50);
        ssize_t n = read(0, line + in, 1);
        if (n == 0) break;
        if (n < 0) continue;
        while (n > 0 && line[in] != '\n' && in < sizeof(line) - 2) { in++; n = read(0, line + in, 1); if (n < 0) { usleep(500); n = read(0, line + in, 1); } }
        line[in] = 0;
        in = 0;
        int v = atoi(strchr(line, ' ') ? strchr(line, ' ') + 1 : "0");
        if (!strncmp(line, "hold", 4)) W.hold = (u32)v;
        else if (!strncmp(line, "shot", 4)) { W.shots++; W.hold = 1; ws_step(&W, 0); W.hold = 0; }
        else if (!strncmp(line, "send", 4)) ws_choose(&W, v, W.which);
        else if (!strncmp(line, "which", 5)) ws_choose(&W, W.send, v);
        else if (!strncmp(line, "clock", 5)) clock_x = (u32)v;
        else if (!strncmp(line, "drain", 5)) { drain = (u32)v; way = 0; way_ms = os_ms(); }
        else if (!strncmp(line, "speed", 5)) { speed = (u32)v; bucket_ms = os_ms(); bucket = 0; }
        else if (!strncmp(line, "boxes", 5)) { FILE *f = fopen(line + 6, "rb"); has_core = f && fread(core, 1, sizeof(core), f) == sizeof(core); if (f) fclose(f); }
        else if (!strncmp(line, "card", 4)) set_card(line[5] - '1', line + 7);
        else if (!strncmp(line, "cut", 3)) { struct linger l = { 1, 0 }; for (u32 i = 0; i < WS_CONNS; i++) if (W.c[i].st) setsockopt(W.c[i].fd, SOL_SOCKET, SO_LINGER, &l, sizeof(l)); ws_end(&W); }
        else if (!strncmp(line, "quit", 4)) break;
        printf("total %u left %u mb %u scanned %u cards %u sent %u clients %u sending %u full %u opens %u reads %u held %u\n", W.total, W.left, W.left_mb,
               W.scanned, W.cards, W.sent_files, W.clients, W.sending, W.full, opens, reads, W.held);
        fflush(stdout);
    }
    ws_end(&W);
    close(W.lfd);
    close(W.ufd);
    return 0;
}
