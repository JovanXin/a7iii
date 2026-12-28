/* wifi_sync.c - Wi-Fi Sync for the Sony A7 III (ILCE-7M3, firmware 4.04), SMOD v2, RAM only.
 *
 * While it is ON the camera joins the Wi-Fi network named in WIFISYNC.TXT on the memory card, or opens its own, and shows its
 * photos as a web page on port 8765 (ws_core.c, ws_page.html). It reads the cards and never writes or deletes anything on them.
 *
 * Parts from WiFiSync, Copyright (c) 2026 ivica00, MIT License: which files, pins and library functions the radio, the card and the
 * sleep of the camera need. The text of the licence is in README.md.
 *
 * How it works
 *   wm_worker is the only thread that touches the radio: it loads Sony's own driver files with exactly the radio file that Sony
 *   chooses for this body (Backup 0x00A50006 and 0x01071563), starts Sony's wpa_supplicant and dhcpd or BusyBox's udhcpc, and then
 *   serves the page. Country, channel rules and power are left to Sony's driver: the mod never sets any of them, and its own network
 *   uses the band and channel that Sony's settings name for the camera's own network, 2.4 GHz only.
 *   Taking pictures comes first: ws_core leaves the card alone while the camera writes (hook at ConPutWriteStill), takes a photo
 *   (captureStatus, asked in Sony's UI thread) or records (camera path 9 of the camera core), and 1.5 s longer.
 *   Sleep: Linux on this camera restarts when it goes to sleep with the Wi-Fi driver loaded. im.elf writes to /sys/power/state for
 *   that; its open and close go through two words of its table, which the mod points at wm_im_open and wm_im_close. The first one
 *   waits until the worker has unloaded the driver, the second one says that the camera is awake again. If im.elf is not exactly the
 *   one of 4.04 the mod refuses to run.
 *   wm_draw draws the status box in Sony's UI thread.
 *
 * Files while ON: /tmp_bt/wifisync (memory only; the network's password is in there for a few seconds and never in a log).
 * Log: /tmp_bt/mods/wifi_sync.log, a few lines per ON.
 */
#include <stdint.h>
#include "../cinema_common/cinema_sys.h"
#include "../cinema_common/lab_hub.h"
#include "../cinema_common/cinema_draw.h"
#include "../mod_common/mod_shown.h"
#include "ws_core.h"
#include "af_boxes.h"

#define WM_LOG   "/tmp_bt/mods/wifi_sync.log"
#define DIR      "/tmp_bt/wifisync"
#define WM_MAGIC 0x31595357u          /* "WSY1" */
#define LAB_SLOT_WIFI 6u              /* free place in the drawing hub (lab_hub.h) */

/* settings (MODS menu, written by the loader to __smod_bss + 0) */
enum { CFG_NET, CFG_SEND, CFG_WHICH, CFG_REST, CFG_BOX, CFG_N };
enum { NET_SAVED, NET_OWN, NET_SONY };     /* NET_SONY: Sony's own "Ctrl w/ Smartphone" runs the radio, this mod only serves pages */
enum { BOX_CHANGE, BOX_ALWAYS, BOX_NEVER };
static const u16 T_REST[3] = { 0, 5, 15 };                            /* minutes */

enum { A_EV_CTOR, A_EV_PUSH, A_NEW, A_PTHREAD_CREATE, A_PTHREAD_DETACH, A_GE_INST, A_POSTRENDER, A_CANVAS, A_SCISSOR, A_BEGIN, A_END,
       A_FILLRECT, A_PAINT_ASK, A_PAINT_DONE, A_AWAKE, A_BACKUP, A_CAPTURE, A_OPEN, A_READ, A_CLOSE, A_SEEK, A_FIRST, A_NEXT, A_DRIVES,
       A_FN, A_EV_MGR = A_FN, A_PAINT_N, A_VIEW, A_FSYS, A_N };
extern const u32 wm_api[] __attribute__((visibility("hidden")));
extern int wm_clone(void *stack_end, void (*child)(void *), void *arg) __attribute__((visibility("hidden")));

/* FNV-1a of the first 16 bytes of every function above, from the 4.04 files (build_wifi_sync.py --prints) */
static const u32 FP[A_FN] = {
#include "wifi_sync_prints.h"
};

/* im.elf 4.04, not position independent: the function that puts the camera to sleep, its path, and the jump table entries it uses */
struct range { u32 at, len, fnv; };
static const struct range IM[4] = {
    { 0x9548u, 92u, 0x89cbc62au }, { 0xc22eu, 17u, 0xed5e4459u }, { 0x912cu, 12u, 0x695120e9u }, { 0x90e4u, 12u, 0xe126b1b9u },
};
#define IM_PATH  0xc22eu
#define IM_OPEN  (*(volatile u32 *)0x151e8u)
#define IM_CLOSE (*(volatile u32 *)0x151d0u)

#define EV_KEY_NOTICE 0x150701a0u     /* wakes Sony's UI loop (as in Shot Lab and Pre-Capture) */
#define PG_PATH       0x04339000u     /* camera core, read only: +0xe28 = camera path, 9 = recording */
#define VIEW_HIDES    0x28d040f2u     /* status word: menu, playback, warning, Fn, Quick Navi, card repair (as in Focus Lab) */

enum { N_IRQ, N_COMPAT, N_CFG, N_MMC, N_WRAP, N_DHD, N_MODS };
static const char KO[N_MODS][16] = { "wlanIrq", "compat", "cfg80211", "mmc_core", "mmcioWrapper", "bcmdhd" };

/* what the radio is doing */
enum { R_DOWN, R_STARTS, R_SAVED, R_OWN, R_REST, R_FAILED, R_LOCAL, R_SONY };
enum { E_NONE, E_STOP, E_TAKEN, E_DRIVER, E_NO_NET, E_PROGRAM, E_STUCK };

struct wm {
    u8  cfg[8];                       /* the loader writes the chosen option indices here */
    u32 magic;
    volatile u32 on, worker;
    u32 gfxeng, paint_ok, pg_path;
    /* from Sony's threads */
    volatile u32 ui_busy, ui_at;      /* a photo is being taken, asked at */
    volatile u32 writes, wrote_at;
    volatile u32 sleeping, waiting;   /* 1 = the camera goes to sleep / a thread of im.elf is waiting in wm_im_open */
    volatile u32 sleep_fd;            /* the open /sys/power/state, + 1 */
    u32 im_open, im_close;            /* Sony's words */
    /* the radio: worker only */
    volatile u32 radio, live;         /* R_* / 1 = the driver is loaded or about to be */
    u32 mods;                         /* bit k = the mod has loaded KO[k] */
    u32 err, fell_back, tries, try_at, lost_at, look_at, powered, net_used;
    int wpa, dhcp;                    /* processes, 0 = none */
    u32 up_at, awake_at, rest_writes, ip;
    /* WIFISYNC.TXT */
    char net[33], pass[65], own_net[33], own_pass[65];
    u8  pin_given, own_given, has_file;
    /* status box */
    volatile u32 text_ver, show;
    u32 changed_at, painted, paint_left, paint_at;
    char text[3][44];
    void *mem;
    u32 af_a, af_b, af_at;            /* worker only: the camera core's memory, only to read (af_boxes.h), 0 = not mapped / last try */
    struct af_clock af_clock;
    u32 stack[1024];                  /* for a new process until it runs its program */
    u32 find[532];                    /* Sony's buffer for one search: 2,112 bytes from the first multiple of 8 */
    char buf[2048];
    struct ws w;
};
_Static_assert(sizeof(struct wm) <= 20480, "BSS in build_wifi_sync.py");
extern struct wm __smod_bss __attribute__((visibility("hidden")));
/* The compiler must not know this address: it would put tables of pointers into the constant data, which nobody moves. */
static inline struct wm *state(void) { struct wm *s = &__smod_bss; __asm__("" : "+r"(s)); return s; }
#define S (state())

/* ---------------- small helpers ---------------- */
#define NR_EXECVE 11
#define NR_UNLINK 10
#define NR_LSEEK 19
#define NR_KILL 37
#define NR_MKDIR 39
#define NR_RMDIR 40
#define NR_IOCTL 54
#define NR_DUP2 63
#define NR_SETPRIO 97
#define NR_WAIT4 114
#define NR_INIT_MODULE 128
#define NR_DELETE_MODULE 129
#define NR_SCHED_SET 156
#define NR_POLL 168
#define NR_FCNTL 221
#define NR_SOCKET 281
#define NR_CONNECT 283
#define NR_GETSOCKNAME 286
#define NR_BIND 282
#define NR_LISTEN 284
#define NR_ACCEPT 285
#define NR_SENDTO 290
#define NR_RECVFROM 292
#define NR_SHUTDOWN 293
#define NR_SETSOCKOPT 294

#define CALL(n, type) ((type)(uintptr_t)wm_api[n])
#define log_(tag, v) cs_log(WM_LOG, tag, (u32)(v))

static u32 rd32(u32 a) { return *(const volatile u32 *)(uintptr_t)a; }
static u32 fnv(u32 at, u32 n)
{
    const volatile u8 *p = (const volatile u8 *)(uintptr_t)at;
    u32 h = 0x811c9dc5u;
    while (n--) h = (h ^ *p++) * 0x01000193u;
    return h;
}
static u32 len(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
static char *put(char *p, const char *s) { while (*s) *p++ = *s++; *p = 0; return p; }
static char *putn(char *p, u32 v)
{
    char d[10];
    int n = 0;
    do { d[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n) *p++ = d[--n];
    *p = 0;
    return p;
}
static char *puthex(char *p, const u8 *b, u32 n)
{
    for (; n; n--, b++) { *p++ = "0123456789abcdef"[*b >> 4]; *p++ = "0123456789abcdef"[*b & 15]; }
    *p = 0;
    return p;
}
static char *putip(char *p, u32 ip)
{
    for (int i = 0; i < 4; i++) { p = putn(p, (ip >> (8 * i)) & 255u); if (i < 3) *p++ = '.'; }
    *p = 0;
    return p;
}
static void random_bytes(void *b, u32 n)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/urandom", 0, 0);
    if (fd < 0) return;
    cs_sc3(CS_NR_READ, fd, (long)b, (long)n);
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
}
/* The first bytes of a small system file, ended by 0; -> how many */
static u32 slurp(const char *path, char *b, u32 cap)
{
    u32 n = 0;
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)path, 0, 0), r;
    b[0] = 0;
    if (fd < 0) return 0;
    while (n < cap - 1u && (r = (int)cs_sc3(CS_NR_READ, fd, (long)(b + n), (long)(cap - 1u - n))) > 0) n += (u32)r;
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    b[n] = 0;
    return n;
}
static int spit(const char *path, const char *text, int mode)
{
    cs_sc3(NR_UNLINK, (long)path, 0, 0);
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)path, 0xc1 /* O_WRONLY | O_CREAT | O_EXCL */, mode);
    if (fd < 0) return 0;
    long n = (long)len(text), r = cs_sc3(CS_NR_WRITE, fd, (long)text, n);
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return r == n;
}
/* Is there a line that begins with these words? (/proc/modules) */
static int driver_loaded(const char *name)
{
    u32 n = len(name);
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/proc/modules", 0, 0), r, hit = 0;
    u32 at = 0;                                                       /* place in the line; ~0 = this line is another one */
    char b[256];
    if (fd < 0) return 0;
    while (!hit && (r = (int)cs_sc3(CS_NR_READ, fd, (long)b, sizeof(b))) > 0)
        for (int i = 0; i < r; i++) {
            if (b[i] == '\n') { at = 0; continue; }
            if (at == ~0u) continue;
            if (at == n) { if (b[i] == ' ') { hit = 1; break; } at = ~0u; }
            else if (b[i] == name[at]) at++;
            else at = ~0u;
        }
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return hit;
}

/* ---------------- ws_core's system: sockets and time ---------------- */
struct addr { u16 family, port; u32 ip; u32 zero[2]; };
static u16 swap16(u16 v) { return (u16)(v << 8 | v >> 8); }

u32 os_ms(void) { return cs_now_ms(); }
void os_sleep(u32 ms) { cs_sleep_ms((long)ms); }
int os_poll(struct ws_poll *p, u32 n, int ms) { long r = cs_sc3(NR_POLL, (long)p, (long)n, ms); return r < 0 ? 0 : (int)r; }
int os_accept(int fd)
{
    int c = (int)cs_sc3(NR_ACCEPT, fd, 0, 0), v = 512 * 1024;
    if (c < 0) return -1;
    cs_sc3(NR_FCNTL, c, 4 /* F_SETFL */, 0x802 /* O_RDWR | O_NONBLOCK */);
    cs_sc3(NR_FCNTL, c, 2 /* F_SETFD */, 1);
    if (cs_sc6(NR_SETSOCKOPT, c, 1, 32 /* SO_SNDBUFFORCE */, (long)&v, 4, 0) < 0) cs_sc6(NR_SETSOCKOPT, c, 1, 7 /* SO_SNDBUF */, (long)&v, 4, 0);
    return c;
}
int os_recv(int fd, void *b, u32 n)
{
    long r = cs_sc6(NR_RECVFROM, fd, (long)b, (long)n, 0x40 /* MSG_DONTWAIT */, 0, 0);
    return r >= 0 ? (int)r : r == -11 || r == -4 ? -1 : -2;
}
int os_send(int fd, const void *b, u32 n)
{
    long r = cs_sc6(NR_SENDTO, fd, (long)b, (long)n, 0x4040 /* MSG_DONTWAIT | MSG_NOSIGNAL */, 0, 0);
    return r >= 0 ? (int)r : r == -11 || r == -4 || r == -105 ? -1 : -2;
}
u32 os_here(int fd)
{
    struct addr a = { 0, 0, 0, { 0, 0 } };
    u32 l = sizeof(a);
    return cs_sc3(NR_GETSOCKNAME, fd, (long)&a, (long)&l) < 0 ? 0u : a.ip;
}
int os_connect(u32 ip, u16 port)
{
    struct addr a = { 2, swap16(port), ip, { 0, 0 } };
    int c = (int)cs_sc3(NR_SOCKET, 2, 1 | 0x80800 /* SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK */, 0);
    if (c < 0) return -1;
    long r = cs_sc3(NR_CONNECT, c, (long)&a, sizeof(a));
    if (r < 0 && r != -115 /* EINPROGRESS */) { cs_sc3(CS_NR_CLOSE, c, 0, 0); return -1; }
    return c;
}
int os_unsent(int fd) { int n = 0; return cs_sc3(NR_IOCTL, fd, 0x5411 /* SIOCOUTQ */, (long)&n) < 0 ? 0 : n; }
void os_shut(int fd) { cs_sc3(NR_SHUTDOWN, fd, 1, 0); }
void os_close(int fd) { cs_sc3(CS_NR_CLOSE, fd, 0, 0); }
int os_recvfrom(int fd, void *b, u32 n, u32 *ip, u16 *port)
{
    struct addr a;
    u32 l = sizeof(a);
    long r = cs_sc6(NR_RECVFROM, fd, (long)b, (long)n, 0x40, (long)&a, (long)&l);
    if (r < 0) return -1;
    *ip = a.ip;
    *port = swap16(a.port);
    return (int)r;
}
void os_sendto(int fd, const void *b, u32 n, u32 ip, u16 port)
{
    struct addr a = { 2, swap16(port), ip, { 0, 0 } };
    cs_sc6(NR_SENDTO, fd, (long)b, (long)n, 0x4040, (long)&a, sizeof(a));
}

/* ---------------- ws_core's system: the cards, through Sony's file library, only read ---------------- */
u32 fs_cards(char letter[WS_CARDS])
{
    u32 mask = CALL(A_DRIVES, u32 (*)(void))(), n = 0;
    for (u32 i = 0; i < WS_CARDS; i++) letter[i] = 0;
    for (u32 i = 0; i < 26u; i++) {
        u32 rec = mask >> i & 1u ? rd32(wm_api[A_FSYS] + 4u * i) : 0u;
        if (!rec) continue;
        const volatile char *d = (const volatile char *)(uintptr_t)(rec + 0x954u);
        int slot = d[0] == '/' && d[1] == 'd' && d[5] == 'm' && d[6] == 'm' && d[7] == 'c' ? (d[8] == 'b') :
                   d[0] == '/' && d[1] == 'd' && d[5] == 'm' && d[6] == 's' ? 1 : -1;
        if (slot < 0 || letter[slot]) continue;
        letter[slot] = (char)('A' + i);
        n++;
    }
    return n;
}
static int found(int rc, struct ws_find *f)
{
    u32 at = ((u32)(uintptr_t)S->find + 7u) & ~7u;
    const volatile char *n = (const volatile char *)(uintptr_t)rd32(at);
    u32 k = 0;
    if (rc || !n) return rc == 2 ? 1 : -1;
    while (k < 15u && n[k]) { f->name[k] = n[k]; k++; }
    f->name[n[k] ? 0 : k] = 0;                                        /* longer names are none of ours */
    f->size = rd32(at + 8u);
    f->big = rd32(at + 12u) != 0u;
    f->when = (u32)*(const volatile u16 *)(uintptr_t)(at + 0x14u) << 16 | *(const volatile u16 *)(uintptr_t)(at + 0x16u);
    f->dir = (*(const volatile u8 *)(uintptr_t)(at + 0x26u) & 0x10u) != 0u;
    return 0;
}
int fs_first(const char *pattern, struct ws_find *f)
{
    u32 at = ((u32)(uintptr_t)S->find + 7u) & ~7u;
    for (u32 i = 0; i < sizeof(S->find) / 4u; i++) S->find[i] = 0;
    return found(CALL(A_FIRST, int (*)(const char *, int, u32))(pattern, 0x80, at), f);
}
int fs_next(struct ws_find *f)
{
    u32 at = ((u32)(uintptr_t)S->find + 7u) & ~7u;
    return found(CALL(A_NEXT, int (*)(u32))(at), f);
}
int fs_open(const char *path) { int h = -1; return CALL(A_OPEN, int (*)(const char *, int *, int))(path, &h, 1) ? -1 : h; }
int fs_seek(int h, u32 at) { return CALL(A_SEEK, int (*)(int, unsigned long long, int, void *))(h, at, 0, (void *)0) ? -1 : 0; }
int fs_read(int h, void *b, u32 n) { return CALL(A_READ, int (*)(int, void *, u32))(h, b, n); }
void fs_close(int h) { CALL(A_CLOSE, int (*)(int))(h); }

/* ---------------- WIFISYNC.TXT on a memory card ---------------- */
static int is_key(const char *k, const char *word)
{
    for (; *word; k++, word++) if ((*k | 0x20) != (*word | 0x20)) return 0;
    while (*k == ' ' || *k == '\t') k++;
    return *k == '=';
}
static void take(char *to, u32 cap, const char *from, u32 n)
{
    u32 i = 0;
    if (n < cap) for (; i < n; i++) to[i] = from[i];                  /* too long: as if it were not there */
    to[i] = 0;
}
static void line_of(char *k)
{
    struct wm *s = S;
    char *v = k;
    u32 n;
    while (*k == ' ' || *k == '\t') k++;
    while (*v && *v != '=') v++;
    if (*v != '=') return;
    do v++; while (*v == ' ' || *v == '\t');
    for (n = len(v); n && (v[n - 1] == ' ' || v[n - 1] == '\t' || v[n - 1] == '\r'); n--) { }
    if (is_key(k, "network")) take(s->net, sizeof(s->net), v, n);
    else if (is_key(k, "password")) take(s->pass, sizeof(s->pass), v, n);
    else if (is_key(k, "own_network") && n) take(s->own_net, sizeof(s->own_net), v, n);
    else if (is_key(k, "own_password") && n >= 8u && n <= 63u) { take(s->own_pass, sizeof(s->own_pass), v, n); s->own_given = 1; }
    else if (is_key(k, "pin") && n >= 4u && n <= 8u) {
        for (u32 i = 0; i < n; i++) if (v[i] < '0' || v[i] > '9') return;
        take(s->w.pin, sizeof(s->w.pin), v, n);
        s->pin_given = 1;
    } else if (is_key(k, "name") && n && n < sizeof(s->w.host)) {
        for (u32 i = 0; i < n; i++) {
            char c = v[i];
            if (c >= 'A' && c <= 'Z') v[i] = c = (char)(c | 0x20);
            if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || (c == '-' && i && i + 1u < n))) return;
        }
        take(s->w.host, sizeof(s->w.host), v, n);
    }
}
static void read_config(void)
{
    struct wm *s = S;
    u8 r[16];
    char letter[WS_CARDS], path[20];
    random_bytes(r, sizeof(r));
    for (u32 i = 0; i < 4u; i++) s->w.pin[i] = (char)('0' + r[i] % 10u);
    s->w.pin[4] = 0;
    for (u32 i = 0; i < 10u; i++) s->own_pass[i] = (char)('0' + r[4u + i] % 10u);
    s->own_pass[10] = 0;
    s->net[0] = s->pass[0] = 0;
    s->pin_given = s->own_given = s->has_file = 0;
    put(s->own_net, "A7III-SYNC");
    put(s->w.host, "a7iii");
    fs_cards(letter);
    for (u32 c = 0; c < WS_CARDS && !s->has_file; c++) {
        if (!letter[c]) continue;
        path[0] = letter[c];
        put(path + 1, ":/WIFISYNC.TXT");
        int h = fs_open(path), n;
        if (h < 0) continue;
        n = fs_read(h, s->buf, sizeof(s->buf) - 1u);
        fs_close(h);
        if (n <= 0) continue;
        s->has_file = 1;
        s->buf[n] = 0;
        char *p = s->buf;
        if ((u8)p[0] == 0xefu && (u8)p[1] == 0xbbu && (u8)p[2] == 0xbfu) p += 3;
        while (*p) {
            char *e = p;
            while (*e && *e != '\n' && *e != '\r') e++;
            int more = *e != 0;
            *e = 0;
            line_of(p);
            p = e + more;
        }
    }
    for (u32 i = 0; i < sizeof(s->buf); i++) ((volatile char *)s->buf)[i] = 0;    /* the password was in there */
}

/* ---------------- status box ---------------- */
static void repaint(void)
{
    volatile u8 *n = (volatile u8 *)(uintptr_t)wm_api[A_PAINT_N];
    u32 mgr = rd32(wm_api[A_EV_MGR]);
    if (!S->paint_ok || !mgr) return;
    if (*n < 2u) *n = 2u;
    void *ev = CALL(A_NEW, void *(*)(u32))(0x10u);
    if (!ev) return;
    CALL(A_EV_CTOR, void (*)(void *, u32, u32, u32))(ev, EV_KEY_NOTICE, 4u, 1u);
    CALL(A_EV_PUSH, void (*)(u32, void *, u32))(mgr, ev, 1u);
}

static void compose(char t[3][64])
{
    struct wm *s = S;
    static const char WHY[7][44] = {
        "", "", "THE CAMERA USES WI-FI ITSELF: SWITCH IT OFF", "WI-FI DID NOT START", "NETWORK NOT FOUND", "WI-FI DID NOT START",
        "WI-FI IS STUCK: BATTERY OUT, THEN IN AGAIN",
    };
    char *p, *at = 0;
    u32 n = 0, wide = len(s->own_net) > 16u;                          /* a long name has the line to itself */
    t[0][0] = t[1][0] = t[2][0] = 0;
    switch (s->radio) {
    case R_OWN:
        p = put(put(t[n++], "WI-FI "), s->own_net);
        p = wide ? t[n] : put(p, "  ");
        p = s->own_given ? put(p, "YOUR PASSWORD") : put(put(p, "PASSWORD "), s->own_pass);
        if (wide) at = put(p, "  ");
        break;
    case R_REST:   put(t[0], "WI-FI RESTS UNTIL THE NEXT PHOTO"); return;
    case R_FAILED: put(t[0], WHY[s->err < 7u ? s->err : 3u]); return;
    case R_SAVED:
    case R_SONY:
    case R_LOCAL:  break;
    default:       put(t[0], s->fell_back ? "NETWORK NOT FOUND, OPENING MY OWN" : "WI-FI STARTS"); return;
    }
    p = put(putip(at ? at : t[n], s->ip), s->radio == R_SONY ? ":8765/monitor" : ":8765");
    if (s->w.ask_pin == 1u) put(put(p, "  PIN "), s->w.pin);
    n++;
    p = t[n];
    if (!s->w.cards && s->w.scanned) put(p, "NO CARD");
    else if (!s->w.scanned) put(p, "LOOKING AT THE CARD");
    else if (!s->w.left) put(p, s->w.offered ? "ALL SENT" : "NO PHOTOS YET");
    else {
        if (s->w.held) p = put(p, "PAUSED  ");
        else if (s->w.sending) p = put(p, "SENDING  ");
        put(putn(p, s->w.left), " LEFT");
    }
}

/* Keeps text and screen right; called from every wait of the worker. */
static void tick(void)
{
    struct wm *s = S;
    u32 now = cs_now_ms(), diff = 0, want;
    if (now - s->changed_at >= 1000u || !s->text_ver) {
        char t[3][64];
        compose(t);
        for (u32 l = 0; l < 3u; l++) {
            int end = 0;
            for (u32 i = 0; i < 44u; i++) {
                char c = end || i == 43u ? 0 : t[l][i];
                if (!c) end = 1;
                t[l][i] = c;
                diff |= (u32)(c != s->text[l][i]);
            }
        }
        if (diff) {
            s->text_ver++;
            __sync_synchronize();
            for (u32 l = 0; l < 3u; l++) for (u32 i = 0; i < 44u; i++) ((volatile char *)s->text[l])[i] = t[l][i];
            __sync_synchronize();
            s->text_ver++;
            s->changed_at = now;
        }
    }
    s->show = s->cfg[CFG_BOX] == BOX_ALWAYS ||
              (s->cfg[CFG_BOX] != BOX_NEVER && (!s->w.clients || s->w.sending || now - s->changed_at < 8000u));
    want = s->show ? s->text_ver + 1u : 0u;
    if (want != s->painted) { s->painted = want; s->paint_left = 2u; s->paint_at = now - 200u; }
    if (s->paint_left && now - s->paint_at >= 200u) { s->paint_left--; s->paint_at = now; repaint(); }
}

/* Waits, but not longer than the mod is ON and the camera awake; 0 = stop now */
static int pause_(u32 ms)
{
    u32 t = cs_now_ms();
    do {
        if (!S->on || S->sleeping) return 0;
        tick();
        cs_sleep_ms(20);
    } while (cs_now_ms() - t < ms);
    return S->on && !S->sleeping;
}

/* ---------------- other programs ---------------- */
struct job { char text[320]; char *argv[16], *env[4]; };
static char *words(char *to, char **list, const char *from)           /* one word per line -> list of pointers, ended by 0 */
{
    u32 n = 0;
    while (*from) {
        list[n++] = to;
        while (*from && *from != '\n') *to++ = *from++;
        *to++ = 0;
        if (*from) from++;
    }
    list[n] = 0;
    return to;
}
static void in_child(void *a)
{
    struct job *j = a;
    u32 none[2] = { 0, 0 };
    cs_sc6(CS_NR_RTSIGMASK, 2 /* SIG_SETMASK */, (long)none, 0, 8, 0, 0);
    for (int fd = 3; fd < 1024; fd++) cs_sc3(CS_NR_CLOSE, fd, 0, 0);  /* Sony's files and pictures are none of its business */
    int n = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/null", 2, 0);
    for (int fd = 0; fd < 3; fd++) if (n != fd) cs_sc3(NR_DUP2, n, fd, 0);
    cs_sc3(NR_EXECVE, (long)j->argv[0], (long)j->argv, (long)j->env);
}
/* Starts a program and does not wait for it; line = the program and its words, each in a line of its own */
static int run(const char *line)
{
    struct job j;
    words(words(j.text, j.argv, line), j.env, "PATH=/bin:/sbin:/usr/bin:/usr/sbin\nLD_LIBRARY_PATH=/lib:/usr/lib");
    int pid = wm_clone((void *)(((uintptr_t)(S->stack + sizeof(S->stack) / 4u)) & ~7u), in_child, &j);
    return pid > 0 ? pid : 0;
}
static int alive(int pid) { return pid > 0 && cs_sc6(NR_WAIT4, pid, 0, 0x40000001 /* __WALL | WNOHANG */, 0, 0, 0) == 0; }
static void stop_both(void)
{
    int *p[2] = { &S->dhcp, &S->wpa };
    for (u32 sig = 0; sig < 2u; sig++) {
        for (u32 i = 0; i < 2u; i++) {
            if (!alive(*p[i])) *p[i] = 0;
            else cs_sc3(NR_KILL, *p[i], sig ? 9 : 15, 0);
        }
        for (u32 k = 0; k < 60u && (S->dhcp || S->wpa); k++) {
            for (u32 i = 0; i < 2u; i++) if (!alive(*p[i])) *p[i] = 0;
            if (S->dhcp || S->wpa) cs_sleep_ms(20);
        }
    }
}

/* ---------------- the network interface ---------------- */
struct ifreq_ { char name[16]; u16 family, port; u32 ip; u32 rest[2]; };
static int interface(int req, struct ifreq_ *r)
{
    int fd = (int)cs_sc3(NR_SOCKET, 2, 2 | 0x80000 /* SOCK_DGRAM | SOCK_CLOEXEC */, 0), rc;
    if (fd < 0) return -1;
    put(r->name, "wlan0");
    rc = (int)cs_sc3(NR_IOCTL, fd, req, (long)r);
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return rc;
}
static u32 if_flags(void) { struct ifreq_ r = { { 0 }, 0, 0, 0, { 0, 0 } }; return interface(0x8913, &r) < 0 ? 0u : r.family; }
static int if_up(int up)
{
    struct ifreq_ r = { { 0 }, 0, 0, 0, { 0, 0 } };
    if (interface(0x8913, &r) < 0) return -1;
    r.family = (u16)(up ? r.family | 1u : r.family & ~1u);
    return interface(0x8914, &r);
}
static u32 if_address(void) { struct ifreq_ r = { { 0 }, 2, 0, 0, { 0, 0 } }; return interface(0x8915, &r) < 0 ? 0u : r.ip; }
static int if_set(int req, u32 ip) { struct ifreq_ r = { { 0 }, 2, 0, ip, { 0, 0 } }; return interface(req, &r); }

/* ---------------- the radio: only the worker calls these ---------------- */
static int pin(u32 mode)              /* the chip's switch: 9 = on, 0x11 = off (Sony's own call) */
{
    struct { u32 zero; u8 group, a[3], bit, b[3]; u32 mode; } g = { 0, 9, { 0 }, 18, { 0 }, mode };
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/gpio", 2, 0), rc;
    if (fd < 0) return -1;
    rc = (int)cs_sc3(NR_IOCTL, fd, (long)0xc0104702u, (long)&g);
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return rc;
}
static int load_driver(u32 k, const char *options)
{
    char path[40];
    put(put(put(path, "/usr/kmod/"), KO[k]), ".ko");
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)path, 0, 0);
    if (fd < 0) return fd;
    long n = cs_sc3(NR_LSEEK, fd, 0, 2), m = cs_sc6(CS_NR_MMAP2, 0, n, 1, 2 /* MAP_PRIVATE */, fd, 0), rc;
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    if (n <= 0 || cs_is_err(m)) return -12;
    rc = cs_sc3(NR_INIT_MODULE, m, n, (long)options);
    cs_sc3(CS_NR_MUNMAP, m, n, 0);
    return (int)rc;
}
static void forget(void)
{
    static const char NAME[7][12] = { "wpa.conf", "wpa.log", "dhcp.sh", "dhcpd.conf", "leases", "dhcpd.pid", "ctrl/wlan0" };
    char path[40];
    for (u32 i = 0; i < 7u; i++) { put(put(path, DIR "/"), NAME[i]); cs_sc3(NR_UNLINK, (long)path, 0, 0); }
}
/* Programs ended, driver unloaded, chip off. 1 = everything is as before the mod. */
static int take_down(void)
{
    struct wm *s = S;
    u32 t = cs_now_ms();
    stop_both();
    if (s->mods >> N_DHD & 1u) if_up(0);
    for (int k = N_MODS - 1; k >= 0; k--)
        for (u32 i = 0; i < 40u && s->mods >> k & 1u; i++) {
            long r = cs_sc3(NR_DELETE_MODULE, (long)KO[k], 0x800 /* O_NONBLOCK */, 0);
            if (r == 0 || r == -2) s->mods &= ~(1u << k);
            else cs_sleep_ms(50);
        }
    if (!s->mods && s->powered) { pin(0x11u); s->powered = 0u; }
    forget();
    s->ip = 0u;
    log_("down", s->mods << 16 | (cs_now_ms() - t));
    if (!s->mods) s->live = 0u;
    return !s->mods;
}

static int wpa_config(int own)
{
    struct wm *s = S;
    char *p = s->buf;
    const char *net = own ? s->own_net : s->net, *pass = own ? s->own_pass : s->pass;
    p = put(p, own ? "ap_scan=2\nnetwork={\nssid=" : "ap_scan=1\nnetwork={\nscan_ssid=1\nssid=");
    p = puthex(p, (const u8 *)net, len(net));
    if (own) {
        /* the channel Sony's settings name for the camera's own network; 5 GHz only with Sony's own functions */
        u8 b[8] = { 0, 0, 0, 0, 0, 0, 0, 0 };
        u32 ch = 6u;
        CALL(A_BACKUP, int (*)(u32, void *))(0x013e0022u, b);
        if (b[0] == 1u && b[1] >= 1u && b[1] <= 11u) ch = b[1];
        p = put(putn(put(p, "\nmode=2\nfrequency="), 2407u + 5u * ch), "\nproto=RSN\npairwise=CCMP\ngroup=CCMP");
    }
    if (*pass) p = put(put(put(p, "\nkey_mgmt=WPA-PSK\npsk=\""), pass), "\"\n}\n");
    else p = put(p, "\nkey_mgmt=NONE\n}\n");
    int ok = spit(DIR "/wpa.conf", s->buf, 0600);
    for (u32 i = 0; i < sizeof(s->buf); i++) ((volatile char *)s->buf)[i] = 0;
    return ok;
}
static int bring_up(int own)
{
    struct wm *s = S;
    char options[160], *p = options;
    u8 pattern[8] = { 0 }, high[8] = { 0 };
    u32 t;
    if (driver_loaded(KO[N_DHD])) return s->mods ? E_STUCK : E_TAKEN;
    /* the radio file: Sony's choice for this body, or none at all */
    CALL(A_BACKUP, int (*)(u32, void *))(0x00a50006u, pattern);
    CALL(A_BACKUP, int (*)(u32, void *))(0x01071563u, high);
    if (pattern[0] < 1u || pattern[0] > 15u) { log_("pattern", pattern[0]); return E_DRIVER; }
    p = put(p, "firmware_path=/usr/wlan/bcm/bcm4339.bin nvram_path=");
    char *file = p;
    p = put(p, high[0] == 1u ? "/usr/share/network/nvram/high/bcm4339_H_" : "/usr/share/network/nvram/low/bcm4339_L_");
    *p++ = (char)('0' + pattern[0] / 10u);
    *p++ = (char)('0' + pattern[0] % 10u);
    p = put(p, ".txt");
    if (!slurp(file, s->buf, 16)) { log_("no_radio_file", pattern[0]); return E_DRIVER; }
    p = put(p, own ? " op_mode=2" : " op_mode=0");
    cs_sc3(NR_MKDIR, (long)DIR, 0700, 0);
    forget();
    s->live = 1u;
    __sync_synchronize();
    if (!S->on || S->sleeping) return E_STOP;
    if (pin(0x11u) < 0) return E_DRIVER;
    s->powered = 1u;
    if (!pause_(103)) return E_STOP;
    if (pin(9u) < 0) return E_DRIVER;
    if (!pause_(150)) return E_STOP;
    for (u32 k = 0; k < N_MODS; k++) {
        int rc = load_driver(k, k == N_DHD ? options : "");
        if (rc == 0) s->mods |= 1u << k;
        else if (rc != -17 /* there already: Sony's, it stays */) { log_("driver", k << 16 | ((u32)-rc & 0xffffu)); return E_DRIVER; }
        if (!S->on || S->sleeping) return E_STOP;
    }
    for (t = cs_now_ms(); interface(0x8913, &(struct ifreq_){ { 0 }, 0, 0, 0, { 0, 0 } }) < 0;) {
        if (cs_now_ms() - t > 3000u) return E_DRIVER;
        if (!pause_(50)) return E_STOP;
    }
    if (if_up(1) < 0) return E_DRIVER;
    if (!S->on || S->sleeping) return E_STOP;
    if (own && (if_set(0x8916, 0x017aa8c0u) < 0 || if_set(0x891c, 0x00ffffffu) < 0)) return E_DRIVER;     /* 192.168.122.1, as Sony */
    if (!wpa_config(own)) return E_PROGRAM;
    s->wpa = run("/usr/bin/wpa_supplicant\n-Dnl80211\n-iwlan0\n-c" DIR "/wpa.conf\n-f" DIR "/wpa.log");
    if (own) {
        for (t = cs_now_ms();;) {
            if (!pause_(200)) return E_STOP;
            if (!alive(s->wpa)) return E_PROGRAM;
            if (cs_now_ms() - t > 1000u && (slurp(DIR "/wpa.log", s->buf, sizeof(s->buf)), cs_has(s->buf, "CTRL-EVENT-CONNECTED") || if_flags() & 0x40u)) break;
            if (cs_now_ms() - t > 10000u) return E_PROGRAM;
        }
        if (!spit(DIR "/dhcpd.conf", "ddns-update-style none;\nauthoritative;\ndefault-lease-time 3600;\nmax-lease-time 7200;\n"
                  "subnet 192.168.122.0 netmask 255.255.255.0 {\n range 192.168.122.100 192.168.122.200;\n}\n", 0600) ||
            !spit(DIR "/leases", "", 0600)) return E_PROGRAM;
        s->dhcp = run("/usr/sbin/dhcpd\n-f\n-cf\n" DIR "/dhcpd.conf\n-lf\n" DIR "/leases\n-pf\n" DIR "/dhcpd.pid\nwlan0");
        if (!pause_(500)) return E_STOP;
        if (!alive(s->dhcp)) return E_PROGRAM;
        s->ip = 0x017aa8c0u;
    } else {
        /* no route and no name server on purpose: the camera talks to its own network only */
        if (!spit(DIR "/dhcp.sh", "#!/bin/busybox sh\ncase \"$1\" in\ndeconfig) /bin/busybox ifconfig $interface 0.0.0.0 up;;\n"
                  "bound|renew) /bin/busybox ifconfig $interface $ip netmask ${subnet:-255.255.255.0} up;;\nesac\n", 0700)) return E_PROGRAM;
        put(put(s->buf, "/bin/busybox\nudhcpc\n-f\n-iwlan0\n-t5\n-T3\n-A3\n-s" DIR "/dhcp.sh\n-xhostname:"), s->w.host);
        s->dhcp = run(s->buf);
        for (t = cs_now_ms(); !(s->ip = if_address());) {
            if (!pause_(200)) return E_STOP;
            if (!alive(s->wpa) || !alive(s->dhcp)) return E_PROGRAM;
            if (cs_now_ms() - t > 25000u) return E_NO_NET;
        }
    }
    cs_sc3(NR_UNLINK, (long)(DIR "/wpa.conf"), 0, 0);                 /* the password: read, no longer needed */
    return E_NONE;
}

/* ---------------- the page's doors ---------------- */
static int door(int type, u32 ip, u16 port)
{
    struct addr a = { 2, swap16(port), ip, { 0, 0 } };
    int one = 1, fd = (int)cs_sc3(NR_SOCKET, 2, type | 0x80800 /* SOCK_CLOEXEC | SOCK_NONBLOCK */, 0);
    if (fd < 0) return -1;
    cs_sc6(NR_SETSOCKOPT, fd, 1, 2 /* SO_REUSEADDR */, (long)&one, 4, 0);
    if (cs_sc3(NR_BIND, fd, (long)&a, sizeof(a)) < 0 || (type == 1 && cs_sc3(NR_LISTEN, fd, 16, 0) < 0)) { cs_sc3(CS_NR_CLOSE, fd, 0, 0); return -1; }
    return fd;
}
static void close_doors(void)
{
    struct ws *w = &S->w;
    int *fd[3] = { &w->lfd, &w->ufd, &w->mfd };
    ws_end(w);
    for (u32 i = 0; i < 3u; i++) { if (*fd[i] >= 0) cs_sc3(CS_NR_CLOSE, *fd[i], 0, 0); *fd[i] = -1; }
    w->ip = 0;
}
static int open_doors(int local)
{
    struct wm *s = S;
    struct ws *w = &s->w;
    u32 at = local ? 0x0100007fu : 0u, member[2] = { 0xfb0000e0u /* 224.0.0.251 */, s->ip }, ttl = 255;
    w->lfd = door(1, at, WS_PORT);
    w->ufd = door(2, at, WS_FIND_PORT);
    w->mfd = local ? -1 : door(2, 0, 5353);
    if (w->mfd >= 0) {
        cs_sc6(NR_SETSOCKOPT, w->mfd, 0, 35 /* IP_ADD_MEMBERSHIP */, (long)member, 8, 0);
        cs_sc6(NR_SETSOCKOPT, w->mfd, 0, 33 /* IP_MULTICAST_TTL */, (long)&ttl, 4, 0);
    }
    w->ip = s->ip;
    return w->lfd >= 0;
}

/* From nothing to a page that can be opened */
static u32 choice(u32 i, u32 n) { u32 v = S->cfg[i]; return v < n ? v : 0u; }   /* what the settings page says now */

static void go(void)
{
    struct wm *s = S;
    int local = 0, own, sony, rc;
    s->net_used = choice(CFG_NET, 3);
    sony = s->net_used == NET_SONY;
    own = !sony && (s->net_used == NET_OWN || !s->net[0]);
    s->radio = R_STARTS;
    s->fell_back = 0u;
    s->try_at = cs_now_ms();
    /* only for tests in the virtual camera, which has no radio: nothing but the camera itself can reach the page then */
    { char b[8]; local = slurp(DIR "/only_local", b, sizeof(b)) != 0u; }
    if (local) {
        s->dhcp = run("/bin/busybox\nsleep\n100000");                 /* stands for the programs of the real thing */
        s->ip = 0x0100007fu;
        rc = E_NONE;
    } else if (sony) {                                                /* nothing to start: the doors stand open until Sony's network is there */
        s->ip = SONY_AP;
        rc = E_NONE;
    } else {
        rc = bring_up(own);
        if (rc != E_NONE && rc != E_STOP && rc != E_TAKEN && !own) {  /* the saved network is not here: open our own */
            log_("no_saved_net", (u32)rc);
            s->fell_back = 1u;
            own = 1;
            rc = take_down() ? bring_up(1) : E_STUCK;
        }
    }
    s->w.ask_pin = (u8)(sony ? 2 : local || !own);                    /* our own network has a password already */
    if (rc == E_NONE && !open_doors(local)) rc = E_PROGRAM;
    s->err = (u32)rc;
    if (rc == E_NONE) {
        s->radio = local ? R_LOCAL : sony ? R_SONY : own ? R_OWN : R_SAVED;
        s->up_at = cs_now_ms();
        log_("up", s->radio << 28 | (s->up_at - s->try_at));          /* how and after how many ms */
        s->try_at = s->up_at;
        s->lost_at = 0u;
        s->tries = 0u;
        return;
    }
    close_doors();
    if (!sony && !take_down() && rc != E_TAKEN) s->err = E_STUCK;
    if (rc == E_STOP) { s->radio = R_DOWN; return; }
    log_("failed", (u32)rc);
    s->tries++;
    s->try_at = cs_now_ms();
    s->radio = R_FAILED;
}

/* ---------------- the autofocus frames of the camera core (af_boxes.c), only to read ---------------- */
static u32 map_core(u32 pa, u32 bytes)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, (long)bytes, 1 /* PROT_READ */, 1 /* MAP_SHARED */, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) || !m ? 0u : (u32)m;
}
static int core_read(u32 va, void *to, u32 n)
{
    struct wm *s = S;
    u32 at = 0u, page = 0u;
    if (s->af_a && va >= AF_A && va - AF_A <= AF_A_BYTES - n) at = s->af_a + (va - AF_A);
    else if (s->af_b && va >= AF_B && va - AF_B <= AF_B_BYTES - n) at = s->af_b + (va - AF_B);
    else {                                                            /* a piece of Sony's code, for af_known() */
        for (u32 i = 0; i < AF_CODES; i++) if (va == af_code[i][0] && n == 32u && (va & 0xfffu) <= 0xfe0u) page = map_core(AF_PA(va) & ~0xfffu, 0x1000u);
        if (!page) return 0;
        at = page + (va & 0xfffu);
    }
    for (u32 i = 0; i < n; i++) ((volatile u8 *)to)[i] = *(const volatile u8 *)(uintptr_t)(at + i);
    if (page) cs_sc3(CS_NR_MUNMAP, (long)page, 0x1000, 0);
    return 1;
}
static void drop_core(void)
{
    struct wm *s = S;
    if (s->af_a) cs_sc3(CS_NR_MUNMAP, (long)s->af_a, AF_A_BYTES, 0);
    if (s->af_b) cs_sc3(CS_NR_MUNMAP, (long)s->af_b, AF_B_BYTES, 0);
    s->af_a = s->af_b = 0u;
}
u32 os_boxes(char *out)               /* worker: only when a phone asks for it, nothing is mapped before */
{
    struct wm *s = S;
    struct af_seen seen;
    u32 now = cs_now_ms();
    if (!s->af_a) {
        if (s->af_at && now - s->af_at < 10000u) return 0u;
        s->af_at = now | 1u;
        s->af_a = map_core(AF_PA(AF_A), AF_A_BYTES);
        s->af_b = map_core(AF_PA(AF_B), AF_B_BYTES);
        u32 ok = s->af_a && s->af_b && af_known(core_read);
        log_("focus_frames", ok);
        if (!ok) { drop_core(); return 0u; }
        s->af_clock.on = 0u;
    }
    if (!af_look(core_read, &seen)) return 0u;
    if (!af_fresh(&s->af_clock, seen.picture, now)) { seen.n = 0u; seen.state = AF_GREY; }     /* menu, playback: nothing new since 0.7 s */
    return (u32)(af_json(out, &seen) - out);
}

/* The camera takes a photo, writes or records */
static u32 camera_busy(u32 now)
{
    struct wm *s = S;
    if (s->pg_path && rd32(s->pg_path + 0xe28u) == 9u) return 1u;
    if (s->ui_busy && now - s->ui_at < 35000u) return 1u;
    return s->writes && now - s->wrote_at < 500u;                     /* ws_core waits 1.5 s more */
}

static void *wm_worker(void *unused)
{
    struct wm *s = S;
    u32 all[2] = { ~0u, ~0u }, prio = 0, now, rest;
    (void)unused;
    cs_sc6(CS_NR_RTSIGMASK, 0 /* SIG_BLOCK */, (long)all, 0, 8, 0, 0);
    cs_sc3(NR_SCHED_SET, 0, 0 /* SCHED_OTHER */, (long)&prio);        /* the UI thread's rank is not for us */
    cs_sc3(NR_SETPRIO, 0, 0, 10);
    ws_start(&s->w, s->mem);
    while (s->on) {
        now = cs_now_ms();
        s->w.shots = s->writes;
        s->w.hold = camera_busy(now);
        ws_choose(&s->w, choice(CFG_SEND, 3), choice(CFG_WHICH, 3));
        rest = T_REST[choice(CFG_REST, 3)] * 60000u;
        if (s->sleeping) {                                            /* the driver must be gone before Linux sleeps */
            if (s->live) { close_doors(); if (!take_down()) { s->err = E_STUCK; s->radio = R_FAILED; s->tries = 99u; } else s->radio = R_DOWN; }
            cs_sleep_ms(20);
            continue;
        }
        switch (s->radio) {
        case R_DOWN:
            if (s->w.hold) { pause_(200); break; }                    /* not while a photo is being taken */
            go();
            break;
        case R_REST:
            if (s->writes != s->rest_writes || !rest || choice(CFG_NET, 3) != s->net_used) s->radio = R_DOWN;
            else pause_(200);
            break;
        case R_FAILED:
            if (choice(CFG_NET, 3) != s->net_used && s->err != E_STUCK) { s->tries = 0u; s->radio = R_DOWN; }
            else if (now - s->try_at > (s->err == E_TAKEN ? 10000u : 60000u) && s->tries < 5u) s->radio = R_DOWN;
            else pause_(200);
            break;
        default:
            ws_step(&s->w, 100);
            tick();
            if (s->w.sending && now - s->awake_at > 5000u) { s->awake_at = now; CALL(A_AWAKE, void (*)(void))(); }
            if (now - s->look_at < 1000u) break;
            s->look_at = now;
            if (s->ui_busy && now - s->ui_at > 3000u) repaint();      /* ask again: is it still taking photos? */
            if (s->radio == R_SAVED) {
                u32 ip = if_address();
                if (ip) s->ip = s->w.ip = ip;
                if (ip && if_flags() & 0x40u) s->lost_at = 0u;
                else if (!s->lost_at) s->lost_at = now | 1u;
            }
            u32 other = s->radio != R_LOCAL && choice(CFG_NET, 3) != s->net_used;
            if (s->radio == R_SONY) {                                 /* the radio is Sony's: never touch it */
                if (other) { close_doors(); s->radio = R_DOWN; }
                break;
            }
            if (other || (s->lost_at && now - s->lost_at > 60000u) || (s->radio != R_LOCAL && (!alive(s->wpa) || !alive(s->dhcp)))) {
                log_(other ? "other_net" : "lost", s->lost_at ? 1u : 2u);
                close_doors();
                if (take_down()) s->radio = R_DOWN;
                else { s->err = E_STUCK; s->radio = R_FAILED; s->tries = 99u; }
            } else if (rest && !s->w.sending && now - s->up_at > rest && now - s->wrote_at > rest && (!s->w.heard || now - s->w.heard > rest)) {
                close_doors();
                if (take_down()) { s->rest_writes = s->writes; s->radio = R_REST; }
                else { s->err = E_STUCK; s->radio = R_FAILED; s->tries = 99u; }
            }
        }
    }
    close_doors();
    take_down();
    __sync_synchronize();
    s->worker = 0u;
    return (void *)0;
}

/* ---------------- in Sony's threads ---------------- */
__attribute__((used, visibility("hidden"))) void wm_wrote(void)
{
    struct wm *s = S;
    if (s->magic != WM_MAGIC) return;
    s->wrote_at = cs_now_ms();
    s->writes++;
}

__attribute__((used)) static int wm_im_open(const char *path, int flags, int mode)
{
    struct wm *s = S;
    int sleep = (u32)(uintptr_t)path == IM_PATH && s->magic == WM_MAGIC;
    if (sleep) {
        s->waiting = 1u;
        __sync_synchronize();
        s->sleeping = 1u;
        for (u32 i = 0; i < 700u && s->live && s->worker; i++) cs_sleep_ms(10);
        if (s->live) log_("sleeps_with_driver", s->mods);
    }
    long fd = cs_sc3(CS_NR_OPEN, (long)path, flags, mode);
    if (sleep) {
        if (fd >= 0) s->sleep_fd = (u32)fd + 1u;
        else s->sleeping = 0u;
        __sync_synchronize();
        s->waiting = 0u;
    }
    return fd < 0 ? -1 : (int)fd;
}
__attribute__((used)) static int wm_im_close(int fd)
{
    struct wm *s = S;
    if (s->sleep_fd && (u32)fd + 1u == s->sleep_fd) {                 /* the write has returned: awake again */
        s->sleep_fd = 0u;
        s->sleeping = 0u;
    }
    return cs_sc3(CS_NR_CLOSE, fd, 0, 0) < 0 ? -1 : 0;
}

typedef struct { u8 r, g, b, a; } color_t;
static void rect(void *canvas, int x, int y, int w, int h, const color_t *c)
{
    int16_t r[4] = { (int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h };
    CALL(A_FILLRECT, void (*)(void *, const color_t *, const int16_t *))(canvas, c, r);
}
__attribute__((used, visibility("hidden"))) void wm_draw(void)
{
    struct wm *s = S;
    u32 now, v = wm_api[A_VIEW];
    if (s->magic != WM_MAGIC || !s->on) return;
    now = cs_now_ms();
    if (now - s->ui_at >= 100u) { s->ui_busy = CALL(A_CAPTURE, u32 (*)(void))() != 0u; s->ui_at = now; }
    if (!s->show || s->text_ver & 1u || !s->text[0][0]) return;
    u32 page = s->pg_path;
    if (page && rd32(page + 0xe28u) == 9u) return;                    /* no box over the picture while a movie is being recorded */
    if (rd32(v) & VIEW_HIDES || *(volatile u8 *)(uintptr_t)(v + 0x11u) || *(volatile u8 *)(uintptr_t)(v + 0x20u) || *(volatile u8 *)(uintptr_t)(v + 0x23u)) return;
    void *canvas = CALL(A_CANVAS, void *(*)(void))();
    if (!canvas) return;
    int in_scene = *((const volatile u8 *)canvas + 0x404u) & 1;
    CALL(A_SCISSOR, void (*)(int, int, int, int))(0, 0, 640, 480);
    if (!in_scene) CALL(A_BEGIN, void (*)(const void *))((const void *)0);
    static const color_t bg = { 0x10, 0x10, 0x14, 0xff }, fg = { 0xff, 0xff, 0xff, 0xff };
    int lines = 0, widest = 0;
    for (; lines < 3 && s->text[lines][0]; lines++) { int n = (int)len(s->text[lines]); if (n > widest) widest = n; }
    int w = widest * 12 + 16, x = (640 - w) / 2, y = 84;
    rect(canvas, x, y, w, lines * 22 + 6, &bg);
    for (int l = 0; l < lines; l++)
        for (int i = 0; i < 43 && s->text[l][i]; i++) {
            const u8 *g = cd_glyph(s->text[l][i]);
            for (int cx = 0; cx < 5; cx++)
                for (int ry = 0; ry < 7;) {
                    if (!((g[cx] >> ry) & 1u)) { ry++; continue; }
                    int a = ry;
                    while (ry < 7 && ((g[cx] >> ry) & 1u)) ry++;
                    rect(canvas, x + 8 + i * 12 + cx * 2, y + 7 + l * 22 + a * 2, 2, (ry - a) * 2, &fg);
                }
        }
    if (!in_scene) CALL(A_END, void (*)(void))();
}

/* ---------------- ON / OFF (called by the loader on Sony's UI thread) ---------------- */
static u32 known(void)                /* 0 = everything is as in 4.04, else which one is not */
{
    for (u32 i = 0; i < A_FN; i++) {
        u32 at = wm_api[i] & ~1u;
        if (fnv(at, 16) == FP[i]) continue;
        /* Recipe Lab listens in at this one while it is ON: then the loader's jump (ldr pc, [pc, #4]) stands in the first 12 bytes. */
        if (i == A_EV_PUSH && rd32(at) == 0xf004f8dfu && rd32(at + 4u) == 0xbf00bf00u && rd32(at + 12u) == 0x4616460du) continue;
        return i + 1u;
    }
    for (u32 i = 0; i < 4u; i++) if (fnv(IM[i].at, IM[i].len) != IM[i].fnv) return i + 0x101u;
    return 0u;
}
static u32 map_page(u32 pa)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)"/dev/mem", CS_O_RDONLY_CLOEXEC, 0);
    if (fd < 0) return 0u;
    long m = cs_sc6(CS_NR_MMAP2, 0, 0x1000, 1, 1, fd, (long)(pa >> 12));
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
    return cs_is_err(m) || !m ? 0u : (u32)m;
}
static void leave(void)               /* what ON took and nobody uses any more */
{
    struct wm *s = S;
    u32 page = s->pg_path;
    s->pg_path = 0u;
    if (page) cs_sc3(CS_NR_MUNMAP, (long)page, 0x1000, 0);
    drop_core();
    if (s->mem) cs_sc3(CS_NR_MUNMAP, (long)s->mem, WS_MEM, 0);
    s->mem = (void *)0;
}
static void refuse(u32 rec, const char *tag, u32 v)
{
    struct wm *s = S;
    s->on = 0u;
    s->magic = 0u;
    if (s->gfxeng) lab_hub_unregister((u8 *)(uintptr_t)s->gfxeng, LAB_SLOT_WIFI);
    s->gfxeng = 0u;
    leave();
    log_(tag, v);
    mod_show_err(rec, "Wi-Fi Sync", (u32)(uintptr_t)&refuse & ~1u);
}

/* The two words of im.elf: both or none. 0 = done */
static u32 sleep_hook(void)
{
    struct wm *s = S;
    u32 o = (u32)(uintptr_t)&wm_im_open, c = (u32)(uintptr_t)&wm_im_close;
    s->im_open = IM_OPEN;
    s->im_close = IM_CLOSE;
    if (!s->im_open || !s->im_close || s->im_open == o || s->im_close == c) return 1u;
    IM_CLOSE = c;                                                     /* does nothing special until open has */
    __sync_synchronize();
    IM_OPEN = o;
    __sync_synchronize();
    if (IM_OPEN == o && IM_CLOSE == c) return 0u;
    if (IM_OPEN == o) IM_OPEN = s->im_open;                           /* the dynamic linker was faster: leave everything to it */
    if (IM_CLOSE == c) IM_CLOSE = s->im_close;
    return 2u;
}
static void sleep_unhook(void)
{
    struct wm *s = S;
    if (IM_OPEN == (u32)(uintptr_t)&wm_im_open) IM_OPEN = s->im_open;
    __sync_synchronize();
    if (IM_CLOSE == (u32)(uintptr_t)&wm_im_close) IM_CLOSE = s->im_close;
}

/* rec: the loader's record of this mod, so that the MODS page can say ERR instead of ON (mod_shown.h). */
__attribute__((used)) void wm_on(int on, u32 rec)
{
    struct wm *s = S;
    u32 tid = 0u, why;
    (void)on;
    if (s->magic == WM_MAGIC || s->worker) return;
    if ((why = known())) { refuse(rec, "refused", why); return; }
    if (s->mods) { refuse(rec, "driver_still_there", s->mods); return; }  /* an OFF before this one could not unload it */
    for (u32 i = 0; i < sizeof(s->w); i++) ((volatile u8 *)&s->w)[i] = 0;
    s->sleeping = s->waiting = s->sleep_fd = 0u;
    s->ui_busy = s->ui_at = s->writes = s->wrote_at = 0u;
    s->radio = R_DOWN;
    s->live = s->err = s->fell_back = s->tries = s->lost_at = s->look_at = s->powered = s->ip = 0u;
    s->wpa = s->dhcp = 0;
    s->af_a = s->af_b = s->af_at = 0u;
    s->text_ver = s->show = s->painted = s->paint_left = 0u;
    for (u32 l = 0; l < 3u; l++) s->text[l][0] = 0;
    s->w.lfd = s->w.ufd = s->w.mfd = -1;
    s->w.send = choice(CFG_SEND, 3);
    s->w.which = choice(CFG_WHICH, 3);
    { u8 r[20]; random_bytes(r, sizeof(r)); puthex(s->w.key, r, 16); puthex(s->w.gen, r + 16, 4); }
    long m = cs_sc6(CS_NR_MMAP2, 0, WS_MEM, 3, 0x22 /* MAP_PRIVATE | MAP_ANONYMOUS */, -1, 0);
    if (cs_is_err(m) || !m) { refuse(rec, "no_memory", (u32)m); return; }
    s->mem = (void *)m;
    read_config();
    s->pg_path = map_page(PG_PATH);
    s->paint_ok = 1u;
    u8 *ge = CALL(A_GE_INST, u8 *(*)(void))();
    s->on = 1u;
    s->worker = 1u;
    __sync_synchronize();
    s->magic = WM_MAGIC;
    __sync_synchronize();
    if (!ge || !lab_hub_register(ge, LAB_SLOT_WIFI, (u32)(uintptr_t)&wm_draw)) { s->worker = 0u; refuse(rec, "no_place_on_screen", (u32)(uintptr_t)ge); return; }
    s->gfxeng = (u32)(uintptr_t)ge;
    if ((why = sleep_hook())) { s->worker = 0u; refuse(rec, "no_sleep_hook", why); return; }
    int rc = CALL(A_PTHREAD_CREATE, int (*)(u32 *, void *, void *(*)(void *), void *))(&tid, (void *)0, wm_worker, (void *)0);
    if (rc) { sleep_unhook(); s->worker = 0u; refuse(rec, "no_thread", (u32)rc); return; }
    CALL(A_PTHREAD_DETACH, int (*)(u32))(tid);
    log_("on", (u32)(s->has_file | (s->net[0] != 0) << 1 | s->pin_given << 2 | s->own_given << 3) << 8 | (s->pg_path != 0u));
}

__attribute__((used)) void wm_off(int on)
{
    struct wm *s = S;
    (void)on;
    if (s->magic != WM_MAGIC) return;
    s->on = 0u;
    __sync_synchronize();
    sleep_unhook();
    if (s->gfxeng) lab_hub_unregister((u8 *)(uintptr_t)s->gfxeng, LAB_SLOT_WIFI);
    s->gfxeng = 0u;
    *(volatile u8 *)(uintptr_t)wm_api[A_PAINT_N] = 2u;                /* wipe the box off the screen */
    for (u32 i = 0; i < 1000u && (s->worker || s->waiting); i++) cs_sleep_ms(10);   /* the driver and the thread must be gone */
    s->magic = 0u;
    __sync_synchronize();
    cs_sleep_ms(20);
    log_(s->worker ? "off_busy" : "off", s->mods);
    if (!s->worker) leave();
    for (u32 i = 0; i < sizeof(s->pass); i++) ((volatile char *)s->pass)[i] = ((volatile char *)s->own_pass)[i] = 0;
}
