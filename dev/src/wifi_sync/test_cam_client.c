/* Test client for the virtual camera (its BusyBox has no wget): talks to the mod over the camera's own 127.0.0.1.
 *   camget get PATH [KEY]            status, length, CRC-32 and the first letters of the answer
 *   camget post PATH BODY            the same for POST
 *   camget slow PATH KEY SECONDS     takes a file slowly, says what it got and how it ended
 *   camget crc FILE                  length and CRC-32 of a file on the card
 *   camget find                      asks "where is the camera?" (UDP 8766)
 * MIT, see README.md */
#include <arpa/inet.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static unsigned crc_step(unsigned c, const unsigned char *p, long n)
{
    while (n--) { c ^= *p++; for (int k = 0; k < 8; k++) c = c >> 1 ^ (0xedb88320u & -(c & 1u)); }
    return c;
}
static double now(void) { struct timeval t; gettimeofday(&t, 0); return t.tv_sec + t.tv_usec / 1e6; }

int main(int n, char **a)
{
    static unsigned char b[65536], head[4096], show[901];
    struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons(8765), .sin_addr.s_addr = htonl(0x7f000001) };
    unsigned c = ~0u;
    long got = 0, r, hn = 0, sn = 0;
    if (n < 2) return 2;
    if (getenv("TO")) inet_pton(AF_INET, getenv("TO"), &to.sin_addr);
    if (!strcmp(a[1], "serve")) {                                    /* stands in for Sony's server: serve PORT TIMES. Says back what it was asked */
        int l = socket(AF_INET, SOCK_STREAM, 0), on = 1;
        to.sin_port = htons(atoi(a[2]));
        setsockopt(l, SOL_SOCKET, SO_REUSEADDR, &on, sizeof(on));
        if (bind(l, (void *)&to, sizeof(to)) || listen(l, 4)) { perror("serve"); return 1; }
        for (int i = atoi(a[3]); i > 0; i--) {
            int s = accept(l, 0, 0);
            r = read(s, b, sizeof(b) - 1);
            b[r > 0 ? r : 0] = 0;
            for (unsigned char *p = b; *p; p++) if (*p < 32) *p = '~';
            r = snprintf((char *)head, sizeof(head), "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\nSONY[%s]", b);
            if (write(s, head, r) != r) perror("write");
            close(s);
        }
        return 0;
    }
    if (!strcmp(a[1], "crc")) {
        int f = open(a[2], O_RDONLY);
        if (f < 0) { perror(a[2]); return 1; }
        while ((r = read(f, b, sizeof(b))) > 0) { c = crc_step(c, b, r); got += r; }
        printf("FILE %ld %08x\n", got, ~c);
        return 0;
    }
    if (!strcmp(a[1], "find")) {
        int s = socket(AF_INET, SOCK_DGRAM, 0);
        struct timeval t = { 3, 0 };
        to.sin_port = htons(8766);
        setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof(t));
        sendto(s, "A7SYNC?", 7, 0, (void *)&to, sizeof(to));
        r = recv(s, b, sizeof(b) - 1, 0);
        printf("FIND %.*s\n", (int)(r > 0 ? r : 0), b);
        return r <= 0;
    }
    int post = !strcmp(a[1], "post"), slow = !strcmp(a[1], "slow");
    const char *key = !post && n > 3 ? a[3] : "";
    int s = socket(AF_INET, SOCK_STREAM, 0);
    double t0 = now();
    if (connect(s, (void *)&to, sizeof(to))) { perror("connect"); return 1; }
    r = snprintf((char *)b, sizeof(b), "%s %s HTTP/1.1\r\nHost: 127.0.0.1\r\n%s%s%sContent-Length: %d\r\n\r\n%s", post ? "POST" : "GET", a[2], *key ? "X-Sync-Key: " : "",
                 key, *key ? "\r\n" : "", post ? (int)strlen(a[3]) : 0, post ? a[3] : "");
    if (write(s, b, r) != r) return 1;
    if (slow) { int q = 4096; setsockopt(s, SOL_SOCKET, SO_RCVBUF, &q, sizeof(q)); }
    while ((r = read(s, b, slow ? 2048 : sizeof(b))) > 0) {
        unsigned char *p = b;
        if (hn >= 0) {                                               /* still in the head */
            long k = r < (long)sizeof(head) - 1 - hn ? r : (long)sizeof(head) - 1 - hn;
            memcpy(head + hn, b, k);
            head[hn += k] = 0;
            char *e = strstr((char *)head, "\r\n\r\n");
            if (!e) continue;
            long rest = hn - (e + 4 - (char *)head);                 /* bytes of the body that came with the head */
            *e = 0;
            p = b + r - rest;
            r = rest;
            hn = -1;
        }
        long k = r < 900 - sn ? r : 900 - sn;
        memcpy(show + sn, p, k);
        sn += k;
        c = crc_step(c, p, r);
        got += r;
        if (slow) usleep(100000);
        if (slow && now() - t0 > atof(a[4])) break;
    }
    head[strcspn((char *)head, "\r\n")] = 0;
    for (long i = 0; i < sn; i++) if (show[i] < 32 || show[i] > 126) { show[i] = 0; break; }
    printf("%s | %ld bytes %08x %.2f s %s| %s\n", head, got, ~c, now() - t0, r < 0 ? "CUT " : r == 0 ? "" : "STOPPED ", show);
    return 0;
}
