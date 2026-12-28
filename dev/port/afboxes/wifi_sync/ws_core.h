/* ws_core.h - the photo server of Wi-Fi Sync, the part that is the same on the camera and on a computer.
 *
 * One thread, no allocation, no libc. The platform (wifi_sync.c on the camera, test_host.c on a computer) gives the
 * functions os_* and fs_* below, one block of memory of WS_MEM bytes, and calls ws_step() in a loop.
 * The card is only ever read: there is no function here that could write to it. */
#ifndef WS_CORE_H
#define WS_CORE_H
#include <stdint.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;

#define WS_PORT       8765u
#define WS_FIND_PORT  8766u          /* UDP: "where is the camera?" */
#define WS_CONNS      6u             /* what one browser opens at most */
#define WS_BUF        65536u         /* one piece of a photo per connection */
#define WS_ITEMS      12000u         /* photos on both cards together */
#define WS_HASH       32768u         /* places in the look-up table, a power of two */
#define WS_DIRS       64u
#define WS_CARDS      2u
#define WS_HEAD       8192u          /* the longest request */
#define SONY_AP       0x017aa8c0u    /* 192.168.122.1: the camera in its own network DIRECT-xxxx, which has a password already */
#define WS_QUIET_MS   1500u          /* so long after the last shot before the card is touched again */

/* ---- what the platform gives ---- */
struct ws_poll { int fd; short events, revents; };
#define WS_IN  1
#define WS_OUT 4
int  os_poll(struct ws_poll *p, u32 n, int ms);
int  os_accept(int fd);                               /* a new connection that never blocks, or -1 */
int  os_recv(int fd, void *b, u32 n);                 /* bytes, 0 = the other side is done, -1 = nothing yet, -2 = broken */
int  os_send(int fd, const void *b, u32 n);           /* bytes, -1 = no room yet, -2 = broken */
u32  os_here(int fd);                                 /* our address, as the other side of fd has reached us (first number in the lowest byte) */
int  os_connect(u32 ip, u16 port);                    /* never blocks; -1 = failed */
int  os_unsent(int fd);                               /* bytes the other side has not confirmed */
void os_shut(int fd);                                 /* nothing more from us */
void os_close(int fd);
int  os_recvfrom(int fd, void *b, u32 n, u32 *ip, u16 *port);
void os_sendto(int fd, const void *b, u32 n, u32 ip, u16 port);
u32  os_ms(void);
void os_sleep(u32 ms);
u32  os_boxes(char *out);                              /* what the camera's autofocus shows, as  ,"af":...,"boxes":[...]  (AF_JSON bytes at most); 0 = not known */

struct ws_find { char name[16]; u32 size, when; u8 dir, big; };   /* when = FAT date << 16 | FAT time; big = 4 GB or more */
u32  fs_cards(char letter[WS_CARDS]);                 /* how many cards are in; the drive letter of each slot, 0 = empty */
int  fs_first(const char *pattern, struct ws_find *f);     /* 0 found one, 1 no more, -1 failed */
int  fs_next(struct ws_find *f);
int  fs_open(const char *path);                       /* a handle >= 0, or -1; reading only */
int  fs_seek(int h, u32 at);
int  fs_read(int h, void *b, u32 n);
void fs_close(int h);

/* ---- state ---- */
enum { KIND_JPG, KIND_ARW };
#define IT_GONE 1u                   /* no longer on the card */
#define IT_SENT 2u                   /* somebody has it, complete */
#define IT_OLD  4u                   /* was there when the mod was switched on */
#define IT_CRC  8u                   /* crc holds the checksum of the whole file */
struct ws_item { u32 size, when, crc; char name[8]; u8 kind, dir, flags, pass; };
struct ws_dir  { u8 card, used; char name[9]; };

enum { C_FREE, C_READ, C_SEND, C_LINGER, C_RELAY };
enum { M_NONE, M_FILE, M_LIST, M_FLAGS, M_ZIP, M_CRC, M_PAGE };
struct ws_conn {
    int fd, h, up;                   /* socket / open file / Sony's server (C_RELAY), -1 = none */
    u8  st, mode, whole, zphase;     /* whole = this answer is a complete original (or ZIP) */
    u32 seen;                        /* time of the last progress */
    u8 *buf;
    u32 in, pos, len;                /* request bytes / answer bytes sent and there */
    u32 off, left;                   /* file: next byte, bytes still to come */
    u32 rest;                        /* bytes that were not confirmed when we last looked */
    u32 win, winlen;                 /* the piece of the file that peek() has in buf */
    u32 item, a, b;                  /* the photo / next and last index of a list, ZIP offset */
    u32 crc;
    u8  pick[WS_ITEMS / 8u];         /* the photos of a ZIP */
};

enum { SEND_BOTH, SEND_JPG, SEND_ARW };
enum { WHICH_ALL, WHICH_DAY, WHICH_NEW };

struct ws {
    /* set by the platform */
    int lfd, ufd, mfd;               /* web page, finder, .local name; -1 = none */
    u32 ip;                          /* our address, first number in the lowest byte; 0 = none yet */
    u8  send, which;                 /* settings: SEND_*, WHICH_* */
    u8  ask_pin;                     /* 1 = yes, 2 = only somebody who does not come through the camera's own network (SONY_AP) */
    char pin[9];
    char key[33];                    /* random, 32 hex digits: what a browser gets for the right PIN */
    char gen[9];                     /* random, 8 hex digits: this list and no other */
    char host[16];                   /* "a7iii": the name in http://a7iii.local:8765/ */
    volatile u32 hold;               /* 1 = the camera takes, writes or records: hands off the card */
    volatile u32 shots;              /* photos written since ON */
    volatile u32 stop;
    volatile u32 mark_all;           /* 1 = count everything that is on the card as sent */

    /* read by the platform */
    u32 total, left, left_mb, offered;        /* photos known, still to send (after the settings) */
    u32 clients;                     /* connections with the right PIN so far */
    u32 heard;                       /* time of the last request with the right PIN */
    u32 sending;                     /* 1 = a photo is on its way */
    u32 sent_files, sent_kb;
    u32 full;                        /* 1 = more photos than WS_ITEMS */
    u32 scanned;                     /* complete looks at the card */
    u32 cards;

    /* own */
    u32 ver;                         /* goes up when a photo changes its state */
    u32 wrong, locked, locked_for;   /* wrong PINs, locked since / for */
    u32 dirty;
    u32 hold_at, held;
    u32 scan, scan_all, scan_card, scan_dir, pass, shots_done, scan_at, again;
    u8  fresh[WS_CARDS];             /* 1 = this card was put in after ON: its photos are not new ones */
    char letter[WS_CARDS];
    struct ws_find f;
    struct ws_dir dir[WS_DIRS];
    u32 dirs;
    u32 crc_table[256];
    struct ws_conn c[WS_CONNS];
    struct ws_item *item;
    u16 *hash;
};

#define WS_MEM (WS_CONNS * WS_BUF + WS_ITEMS * (u32)sizeof(struct ws_item) + WS_HASH * 2u)

void ws_start(struct ws *w, void *mem);        /* the platform has zeroed w and filled in its part */
void ws_step(struct ws *w, int wait_ms);       /* one round; waits at most so long for a request */
void ws_end(struct ws *w);                     /* closes connections and files; the platform closes lfd, ufd, mfd */
void ws_choose(struct ws *w, u32 send, u32 which);
u32  ws_crc(const struct ws *w, u32 crc, const u8 *p, u32 n);
u32  ws_mdns(const struct ws *w, const u8 *q, u32 n, u8 *out, u32 cap);   /* answer to a .local question, 0 = none */

/* small helpers without libc */
u32  zlen(const char *s);
int  zeq(const char *a, const char *b);
char *zput(char *p, const char *s);
char *zputn(char *p, u32 v);

extern const u8 ws_page[] __attribute__((visibility("hidden")));
extern const u32 ws_page_len __attribute__((visibility("hidden")));
extern const u8 ws_mon[] __attribute__((visibility("hidden")));             /* the monitor: app/page/monitor.min.html */
extern const u32 ws_mon_len __attribute__((visibility("hidden")));
#endif
