/* ws_core.c - the photo server of Wi-Fi Sync: the list of photos, the web page, previews, downloads, ZIP, PIN.
 * See ws_core.h. The idea of taking the pictures' own embedded previews, and what a camera has to do while it shoots, are
 * from WiFiSync, Copyright (c) 2026 ivica00, MIT License; the code here was written anew. */
#include "ws_core.h"
#include "af_boxes.h"

/* ---------------- small helpers ---------------- */

u32 zlen(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
int zeq(const char *a, const char *b) { while (*a && *a == *b) { a++; b++; } return *a == *b; }
char *zput(char *p, const char *s) { while (*s) *p++ = *s++; return p; }
char *zputn(char *p, u32 v)
{
    char d[10];
    int n = 0;
    do { d[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n) *p++ = d[--n];
    return p;
}
static char *zputx(char *p, u32 v, int digits)
{
    for (int s = digits * 4 - 4; s >= 0; s -= 4) *p++ = "0123456789abcdef"[(v >> s) & 15u];
    return p;
}
static char *zput2(char *p, u32 v) { *p++ = (char)('0' + v / 10u % 10u); *p++ = (char)('0' + v % 10u); return p; }
static void copy(void *to, const void *from, u32 n) { u8 *a = to; const u8 *b = from; while (n--) *a++ = *b++; }
static void clear(void *to, u32 n) { volatile u8 *a = to; while (n--) *a++ = 0; }
static int same(const void *x, const void *y, u32 n) { const u8 *a = x, *b = y; while (n--) if (*a++ != *b++) return 0; return 1; }
static int digit(char c) { return c >= '0' && c <= '9'; }
static char up(char c) { return c >= 'a' && c <= 'z' ? (char)(c - 32) : c; }
static int starts(const char *s, const char *with) { while (*with) if (*s++ != *with++) return 0; return 1; }
/* a number at *p, moves *p; 0xffffffff if there is none or it does not fit */
static u32 getn(const char **p, u32 base)
{
    const char *s = *p;
    u32 v = 0, n = 0;
    for (;; s++, n++) {
        u32 d = digit(*s) ? (u32)(*s - '0') : base == 16u && *s >= 'a' && *s <= 'f' ? (u32)(*s - 'a') + 10u : 99u;
        if (d >= base) break;
        if (v > (0xffffffffu - d) / base) return ~0u;
        v = v * base + d;
    }
    *p = s;
    return n ? v : ~0u;
}

static void crc_init(struct ws *w)
{
    for (u32 i = 0; i < 256u; i++) {
        u32 v = i;
        for (int k = 0; k < 8; k++) v = v & 1u ? 0xedb88320u ^ (v >> 1) : v >> 1;
        w->crc_table[i] = v;
    }
}
u32 ws_crc(const struct ws *w, u32 crc, const u8 *p, u32 n)
{
    crc = ~crc;
    while (n--) crc = w->crc_table[(crc ^ *p++) & 255u] ^ (crc >> 8);
    return ~crc;
}

/* ---------------- the list of photos ---------------- */

/* FAT date and time as minutes since 1980 */
static u32 minutes(u32 when)
{
    static const u16 before[12] = { 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334 };
    u32 y = when >> 25, m = (when >> 21) & 15u, d = (when >> 16) & 31u;
    if (m < 1u || m > 12u) m = 1u;
    d += y * 365u + (y + 3u) / 4u + before[m - 1u] + (m > 2u && !(y & 3u));
    return d * 1440u + ((when >> 11) & 31u) * 60u + ((when >> 5) & 63u);
}

static int wanted(const struct ws *w, const struct ws_item *it, u32 newest)
{
    if (it->flags & IT_GONE) return 0;
    if (w->send == SEND_JPG && it->kind != KIND_JPG) return 0;
    if (w->send == SEND_ARW && it->kind != KIND_ARW) return 0;
    if (w->which == WHICH_NEW && (it->flags & IT_OLD)) return 0;
    return w->which != WHICH_DAY || minutes(it->when) + 1440u >= newest;
}

static u32 newest(const struct ws *w)
{
    u32 best = 0;
    for (u32 i = 0; i < w->total; i++)
        if (!(w->item[i].flags & IT_GONE) && w->item[i].when > best) best = w->item[i].when;
    return minutes(best);
}

static void recount(struct ws *w)
{
    u32 n = 0, kb = 0, top = newest(w);
    w->offered = 0;
    for (u32 i = 0; i < w->total; i++) {
        const struct ws_item *it = &w->item[i];
        if (!wanted(w, it, top)) continue;
        w->offered++;
        if (it->flags & IT_SENT) continue;
        n++;
        kb += (it->size + 1023u) >> 10;
    }
    w->left_mb = (kb + 1023u) >> 10;
    w->left = n;
    w->dirty = 0;
}

static void changed(struct ws *w) { w->ver++; w->dirty = 1; }

static u32 place(const struct ws *w, const char *name, u32 kind, u32 dir)
{
    u32 h = 2166136261u;
    for (int i = 0; i < 8; i++) h = (h ^ (u8)name[i]) * 16777619u;
    h = (h ^ (kind | dir << 1)) * 16777619u;
    for (h ^= h >> 15;; h++) {
        u32 k = w->hash[h &= WS_HASH - 1u];
        const struct ws_item *it = &w->item[k - 1u];
        if (!k || (it->dir == dir && it->kind == kind && same(it->name, name, 8))) return h;
    }
}

/* DSC00001.JPG: eight letters or digits, the last four are digits */
static int photo_name(const char *n, u32 *kind)
{
    for (int i = 0; i < 8; i++) {
        char c = up(n[i]);
        if (!(digit(c) || (i < 4 && ((c >= 'A' && c <= 'Z') || c == '_' || c == '-')))) return 0;
    }
    if (n[8] != '.' || n[12]) return 0;
    char a = up(n[9]), b = up(n[10]), c = up(n[11]);
    if (a == 'J' && b == 'P' && c == 'G') *kind = KIND_JPG;
    else if (a == 'A' && b == 'R' && c == 'W') *kind = KIND_ARW;
    else return 0;
    return 1;
}

static void found(struct ws *w, const struct ws_find *f)
{
    u32 kind, slot;
    if (f->dir || f->big || !f->size || !photo_name(f->name, &kind)) return;
    slot = place(w, f->name, kind, w->scan_dir);
    if (w->hash[slot]) {
        struct ws_item *it = &w->item[w->hash[slot] - 1u];
        if (it->size == f->size && it->when == f->when) {
            it->pass = (u8)w->pass;
            if (it->flags & IT_GONE) { it->flags &= (u8)~IT_GONE; changed(w); }
            return;
        }
        it->flags |= IT_GONE;                          /* the same name, another photo */
    }
    if (w->total >= WS_ITEMS) { w->full = 1; return; }
    struct ws_item *it = &w->item[w->total];
    it->size = f->size;
    it->when = f->when;
    it->crc = 0;
    copy(it->name, f->name, 8);
    it->kind = (u8)kind;
    it->dir = (u8)w->scan_dir;
    it->flags = !w->scanned || !w->dir[w->scan_dir].used ? IT_OLD : 0u;
    it->pass = (u8)w->pass;
    __sync_synchronize();
    w->total++;
    w->hash[slot] = (u16)w->total;
    changed(w);
}

static void found_dir(struct ws *w, const struct ws_find *f)
{
    if (!f->dir || zlen(f->name) != 8u || !digit(f->name[0]) || !digit(f->name[1]) || !digit(f->name[2])) return;
    for (int i = 3; i < 8; i++) if (!digit(f->name[i]) && up(f->name[i]) < 'A') return;
    u32 i = 0;
    while (i < w->dirs && !(w->dir[i].card == w->scan_card && zeq(w->dir[i].name, f->name))) i++;
    if (i == w->dirs) {
        if (i == WS_DIRS) { w->full = 1; return; }
        w->dir[i].card = (u8)w->scan_card;
        w->dir[i].used = w->scanned && !w->fresh[w->scan_card];      /* 1 = a new folder of the camera, 0 = came with a card */
        copy(w->dir[i].name, f->name, 9);
        w->dirs++;
    }
}

/* Everything of this folder (or, all = 1, of this card) that the last look did not see is gone. */
static void drop(struct ws *w, u32 dir, u32 card, int all)
{
    for (u32 i = 0; i < w->total; i++) {
        struct ws_item *it = &w->item[i];
        if ((it->flags & IT_GONE) || (all ? w->dir[it->dir].card != card : it->dir != dir || it->pass == (u8)w->pass)) continue;
        it->flags |= IT_GONE;
        changed(w);
    }
}

static char *dcim(struct ws *w, char *p, u32 card)
{
    *p++ = w->letter[card];
    return zput(p, ":/DCIM/");
}

/* The folder with the highest number of a card: that is where new photos go. */
static int last_dir(const struct ws *w, u32 d)
{
    for (u32 i = 0; i < w->dirs; i++)
        if (w->dir[i].card == w->dir[d].card && !same(w->dir[i].name, w->dir[d].name, 3))
            for (int k = 0; k < 3; k++) {
                if (w->dir[i].name[k] > w->dir[d].name[k]) return 0;
                if (w->dir[i].name[k] < w->dir[d].name[k]) break;
            }
    return 1;
}

enum { S_IDLE, S_CARD, S_DIRS, S_DIR, S_FILES };

/* A few milliseconds of looking at the card. */
static void scan_step(struct ws *w)
{
    char path[32], *p;
    u32 t0 = os_ms(), n = 0;
    while (w->scan != S_IDLE) {
        int r;
        switch (w->scan) {
        case S_CARD:                                   /* the folders of the next card */
            while (w->scan_card < WS_CARDS && !w->letter[w->scan_card]) w->scan_card++;
            if (w->scan_card >= WS_CARDS) { w->scan = S_DIR; w->scan_dir = 0; w->pass++; break; }
            p = dcim(w, path, w->scan_card);
            *p++ = '*';
            *p = 0;
            r = fs_first(path, &w->f);
            if (r == 0) { found_dir(w, &w->f); w->scan = S_DIRS; }
            else w->scan_card++;
            break;
        case S_DIRS:
            r = fs_next(&w->f);
            if (r == 0) found_dir(w, &w->f);
            else { w->scan_card++; w->scan = S_CARD; }
            break;
        case S_DIR:                                    /* the photos of the next folder */
            while (w->scan_dir < w->dirs && (!w->letter[w->dir[w->scan_dir].card] || (!w->scan_all && !last_dir(w, w->scan_dir)))) w->scan_dir++;
            if (w->scan_dir >= w->dirs) {
                for (u32 i = 0; i < w->dirs; i++) w->dir[i].used = 1;
                for (u32 i = 0; i < WS_CARDS; i++) w->fresh[i] = 0;
                w->scanned++;
                w->scan = S_IDLE;
                w->scan_at = os_ms();
                w->dirty = 1;
                break;
            }
            p = dcim(w, path, w->dir[w->scan_dir].card);
            p = zput(p, w->dir[w->scan_dir].name);
            p = zput(p, "/*");
            *p = 0;
            r = fs_first(path, &w->f);
            if (r == 0) { found(w, &w->f); w->scan = S_FILES; }
            else { if (r > 0) drop(w, w->scan_dir, 0, 0); w->scan_dir++; }
            break;
        default:
            r = fs_next(&w->f);
            if (r == 0) { found(w, &w->f); break; }
            if (r > 0) drop(w, w->scan_dir, 0, 0);
            w->scan_dir++;
            w->scan = S_DIR;
        }
        if (++n >= 8u && os_ms() - t0 >= 8u) return;
    }
}

static void scan_begin(struct ws *w, u32 all)
{
    w->scan = S_CARD;
    w->scan_card = 0;
    w->scan_all = all;
}

/* ---------------- answers ---------------- */

static void c_drop(struct ws_conn *c)
{
    if (c->h >= 0) fs_close(c->h);
    if (c->fd >= 0) os_close(c->fd);
    if (c->up >= 0) os_close(c->up);
    c->h = c->fd = c->up = -1;
    c->st = C_FREE;
}

static char *head(struct ws_conn *c, const char *status, const char *type, u32 len)
{
    char *p = (char *)c->buf;
    p = zput(p, "HTTP/1.1 ");
    p = zput(p, status);
    p = zput(p, "\r\nConnection: close\r\nX-Content-Type-Options: nosniff\r\n");
    if (type) { p = zput(p, "Content-Type: "); p = zput(p, type); p = zput(p, "\r\n"); }
    if (len != ~0u) { p = zput(p, "Content-Length: "); p = zputn(p, len); p = zput(p, "\r\n"); }
    return p;
}

static void go(struct ws_conn *c, char *end)           /* the answer begins with what is in buf */
{
    c->pos = 0;
    c->len = (u32)(end - (char *)c->buf);
    c->st = C_SEND;
    c->winlen = 0;
}

static void json(struct ws_conn *c, const char *status, const char *body)
{
    char *p = head(c, status, "application/json", zlen(body));
    c->mode = M_NONE;
    c->whole = 0;
    go(c, zput(zput(p, "Cache-Control: no-store\r\n\r\n"), body));
}

#define HDR_NOSTORE "Cache-Control: no-store\r\n\r\n"

static char *put_path(const struct ws *w, char *p, const struct ws_item *it, int zip)
{
    const struct ws_dir *d = &w->dir[it->dir];
    if (zip && d->card) p = zput(p, "slot2-");           /* both cards can hold the same numbers */
    p = zput(p, d->name);
    *p++ = '/';
    copy(p, it->name, 8);
    p += 8;
    return zput(p, it->kind == KIND_JPG ? ".JPG" : ".ARW");
}

static int open_item(struct ws *w, struct ws_conn *c, const struct ws_item *it)
{
    char path[48], *p;
    const struct ws_dir *d = &w->dir[it->dir];
    if ((it->flags & IT_GONE) || !w->letter[d->card]) return -1;
    p = path;
    *p++ = w->letter[d->card];
    p = zput(p, ":/DCIM/");
    *put_path(w, p, it, 0) = 0;
    c->h = fs_open(path);
    c->winlen = 0;
    return c->h < 0 ? -1 : 0;
}

/* n bytes of the open file at `at`, through a window in buf; 0 = not there */
static const u8 *peek(struct ws_conn *c, u32 at, u32 n, u32 size)
{
    if (at > size || n > size - at || n > 1024u) return 0;
    if (!c->winlen || at < c->win || at + n > c->win + c->winlen) {
        u32 from = at & ~511u, want = size - from < 4096u ? size - from : 4096u, got = 0;
        c->winlen = 0;
        if (fs_seek(c->h, from) != 0) return 0;
        while (got < want) {
            int r = fs_read(c->h, c->buf + got, want - got);
            if (r <= 0) return 0;
            got += (u32)r;
        }
        c->win = from;
        c->winlen = want;
    }
    return c->buf + (at - c->win);
}

static u32 num(const u8 *p, u32 n, int big)
{
    u32 v = 0;
    for (u32 i = 0; i < n; i++) v |= (u32)p[big ? n - 1u - i : i] << (8u * i);
    return v;
}

struct slice { u32 at, len; };

/* One directory of a TIFF block at `base`. want 1: tags 0x201/0x202 (an embedded JPEG); want 2: the second picture of the
 * multi-picture index. *next = offset of the following directory. */
static void tiff_dir(struct ws_conn *c, u32 size, u32 base, u32 at, int big, int want, struct slice *s, u32 *next)
{
    const u8 *q;
    u32 n, off = 0, len = 0;
    *next = 0;
    if (at < 8u || at > size || base > size - at || !(q = peek(c, base + at, 2, size))) return;
    n = num(q, 2, big);
    if (n > 200u) return;
    for (u32 i = 0; i < n; i++) {
        if (!(q = peek(c, base + at + 2u + 12u * i, 12, size))) return;
        u32 tag = num(q, 2, big), count = num(q + 4, 4, big), v = num(q + 8, 4, big);
        if (want == 1 && tag == 0x201u) off = v;
        if (want == 1 && tag == 0x202u) len = v;
        if (want == 2 && tag == 0xb002u && count >= 32u && v <= size && base + v <= size - 32u) {
            if (!(q = peek(c, base + v + 16u, 16, size))) return;
            len = num(q + 4, 4, big);
            off = num(q + 8, 4, big);
        }
    }
    if ((q = peek(c, base + at + 2u + 12u * n, 4, size))) *next = num(q, 4, big);
    if (!off || len < 100u || off > size || base > size - off || len > size - off - base) return;
    q = peek(c, base + off, 2, size);
    if (q && q[0] == 0xffu && q[1] == 0xd8u) { s->at = base + off; s->len = len; }
}

static int tiff(struct ws_conn *c, u32 size, u32 base, int want, struct slice *first, struct slice *second)
{
    const u8 *q = peek(c, base, 8, size);
    u32 next, dummy;
    int big;
    if (!q) return 0;
    if (q[0] == 'I' && q[1] == 'I' && q[2] == 42u) big = 0;
    else if (q[0] == 'M' && q[1] == 'M' && q[3] == 42u) big = 1;
    else return 0;
    tiff_dir(c, size, base, num(q + 4, 4, big), big, want, first, &next);
    if (next && second) tiff_dir(c, size, base, next, big, want, second, &dummy);
    return 1;
}

/* The pictures inside a photo: small = about 160 points wide, large = about 1616. */
static void previews(struct ws_conn *c, const struct ws_item *it, struct slice *small, struct slice *large)
{
    u32 size = it->size, at = 2;
    struct slice none = { 0, 0 };
    const u8 *q;
    if (it->kind == KIND_ARW) { (void)tiff(c, size, 0, 1, large, small); return; }
    if (!(q = peek(c, 0, 2, size)) || q[0] != 0xffu || q[1] != 0xd8u) return;
    for (int i = 0; i < 24 && at < 1000000u; i++) {
        if (!(q = peek(c, at, 14, size)) || q[0] != 0xffu || q[1] == 0xdau || q[1] == 0xd9u) return;
        u32 len = num(q + 2, 2, 1);
        if (len < 2u) return;
        if (q[1] == 0xe1u && same(q + 4, "Exif\0", 6)) (void)tiff(c, size, at + 10u, 1, &none, small);
        else if (q[1] == 0xe2u && same(q + 4, "MPF", 4)) (void)tiff(c, size, at + 8u, 2, large, 0);
        at += 2u + len;
    }
}

/* ---- requests ---- */

/* The value of a header line, 0 = not there. */
static const char *field(const char *h, const char *name)
{
    while (*h) {
        while (*h && *h != '\n') h++;
        if (!*h) return 0;
        h++;
        u32 i = 0;
        while (name[i] && up(h[i]) == up(name[i])) i++;
        if (!name[i] && h[i] == ':') {
            h += i + 1u;
            while (*h == ' ') h++;
            return h;
        }
    }
    return 0;
}

/* The value after "name=" in a query or a list of cookies. */
static const char *param(const char *q, const char *name)
{
    while (q && *q && *q != ' ' && *q != '\r') {
        u32 i = 0;
        while (name[i] && q[i] == name[i]) i++;
        if (!name[i] && q[i] == '=') return q + i + 1u;
        while (*q && *q != '&' && *q != ';' && *q != '\r' && !(*q == ' ' && q[1] != ' ')) q++;
        while (*q == '&' || *q == ';' || *q == ' ') q++;
    }
    return 0;
}

static int key_ok(const struct ws *w, const char *k)
{
    u32 bad = 0;
    if (!k) return 0;
    for (u32 i = 0; i < 32u; i++) {
        bad |= (u32)(k[i] ^ w->key[i]);
        if (!k[i]) return 0;
    }
    return !bad;
}

/* "12-5b98932a-01a4b0c0": number, time and size of a photo. The three must fit, so an old link never gives another photo. */
static struct ws_item *item_of(struct ws *w, const char **p, u32 *index)
{
    u32 i = getn(p, 10), when, size;
    if (i >= w->total || *(*p)++ != '-') return 0;
    when = getn(p, 16);
    if (*(*p)++ != '-') return 0;
    size = getn(p, 16);
    *index = i;
    struct ws_item *it = &w->item[i];
    return it->when == when && it->size == size && !(it->flags & IT_GONE) ? it : 0;
}

static int picked(const struct ws_conn *c, u32 i) { return c->pick[i >> 3] >> (i & 7u) & 1u; }

static u32 zip_name(const struct ws *w, const struct ws_item *it)
{
    char t[40];
    return (u32)(put_path(w, t, it, 1) - t);
}

static char *put_state(struct ws *w, char *p)
{
    if (w->dirty) recount(w);
    p = zput(p, "\"gen\":\""); p = zput(p, w->gen);
    p = zput(p, "\",\"ver\":"); p = zputn(p, w->ver);
    p = zput(p, ",\"total\":"); p = zputn(p, w->total);
    p = zput(p, ",\"left\":"); p = zputn(p, w->left);
    p = zput(p, ",\"leftMB\":"); p = zputn(p, w->left_mb);
    p = zput(p, ",\"busy\":"); p = zputn(p, w->held);
    p = zput(p, ",\"cards\":"); p = zputn(p, w->cards);
    p = zput(p, ",\"full\":"); p = zputn(p, w->full);
    p = zput(p, ",\"ready\":"); p = zputn(p, w->scanned != 0u);
    p = zput(p, ",\"send\":"); p = zputn(p, w->send);
    p = zput(p, ",\"which\":"); return zputn(p, w->which);
}

static void login(struct ws *w, struct ws_conn *c, const char *body, u32 now)
{
    char t[80], *p;
    const char *pin = param(body, "pin");
    u32 n = zlen(w->pin), bad = !pin;
    if (w->locked_for && now - w->locked >= w->locked_for) w->locked_for = 0;
    if (!w->locked_for) {
        for (u32 i = 0; i < n && !bad; i++) bad |= pin[i] != w->pin[i];
        if (!bad && (digit(pin[n]) || !n)) bad = 1;
        if (!bad) {
            w->wrong = 0;
            p = head(c, "200 OK", "application/json", 32u + 10u);
            p = zput(p, "Set-Cookie: a7sync="); p = zput(p, w->key);
            p = zput(p, "; Path=/; HttpOnly; SameSite=Strict\r\n" HDR_NOSTORE "{\"key\":\"");
            p = zput(p, w->key);
            c->mode = M_NONE;
            go(c, zput(p, "\"}"));
            return;
        }
        if (++w->wrong >= 5u) {                        /* 30 s, 1 min, 2 min ... 16 min for each further wrong PIN */
            u32 k = w->wrong - 5u;
            w->locked = now;
            w->locked_for = 30000u << (k > 5u ? 5u : k);
        }
    }
    p = zput(t, "{\"wrong\":1,\"wait\":");
    p = zputn(p, w->locked_for ? (w->locked_for - (now - w->locked) + 999u) / 1000u : 0u);
    *zput(p, "}") = 0;
    json(c, "403 Forbidden", t);
}

/* POST /api/sent: one photo per line, or "all". Somebody has these photos, checked. */
static void note_sent(struct ws *w, struct ws_conn *c, const char *b)
{
    u32 n = 0, i, all = starts(b, "all");
    char t[40], *p;
    if (all) {
        u32 top = newest(w);
        for (i = 0; i < w->total; i++)
            if (wanted(w, &w->item[i], top) && !(w->item[i].flags & IT_SENT)) { w->item[i].flags |= IT_SENT; n++; }
    }
    while (!all && *b) {
        struct ws_item *it = item_of(w, &b, &i);
        if (it) { n += !(it->flags & IT_SENT); it->flags |= IT_SENT; }
        while (*b && *b != '\n') b++;
        if (*b) b++;
    }
    if (n) changed(w);
    p = zput(t, "{\"noted\":");
    *zput(zputn(p, n), "}") = 0;
    json(c, "200 OK", t);
}

static void start_zip(struct ws *w, struct ws_conn *c, const char *q)
{
    const char *ids = param(q, "ids"), *g = param(q, "gen");
    u32 top = newest(w), size = 22u, day = 0;
    char *p;
    if (!g || !starts(g, w->gen)) { json(c, "409 Conflict", "{\"error\":\"The list is out of date. Reload the page.\"}"); return; }
    clear(c->pick, sizeof(c->pick));
    c->a = ~0u;
    while (ids && digit(*ids)) {
        u32 from = getn(&ids, 10), to = from;
        if (*ids == '-') { ids++; to = getn(&ids, 10); }
        if (from >= w->total || to >= w->total || to < from) break;
        for (; from <= to; from++) {
            const struct ws_item *it = &w->item[from];
            if (picked(c, from) || !wanted(w, it, top)) continue;
            c->pick[from >> 3] |= (u8)(1u << (from & 7u));
            u32 more = it->size + 30u + 16u + 46u + 2u * zip_name(w, it);
            if (it->size > 4000000000u || size > 4000000000u - more) { size = 0; break; }
            size += more;
            if (c->a == ~0u) c->a = from;
            if (it->when > day) day = it->when;
        }
        if (!size) break;
        if (*ids == ',') ids++;
    }
    if (!size) { json(c, "413 Too Large", "{\"error\":\"Too much for one file. Choose fewer photos.\"}"); return; }
    if (c->a == ~0u) { json(c, "404 Not Found", "{\"error\":\"No photos chosen.\"}"); return; }
    p = head(c, "200 OK", "application/zip", size);
    p = zput(p, "Content-Disposition: attachment; filename=\"A7III_");
    p = zputn(p, 1980u + (day >> 25)); *p++ = '-';
    p = zput2(p, day >> 21 & 15u); *p++ = '-';
    p = zput2(p, day >> 16 & 31u);
    c->mode = M_ZIP;
    c->zphase = 0;
    c->whole = 1;
    c->b = 0;                                          /* bytes of the ZIP so far */
    go(c, zput(p, ".zip\"\r\n" HDR_NOSTORE));
}

static void start_photo(struct ws *w, struct ws_conn *c, const char *path, const char *req, const char *q)
{
    int thumb = starts(path, "thumb/"), view = starts(path, "view/"), crc = starts(path, "crc/");
    u32 index = 0, from = 0, to;
    struct slice small = { 0, 0 }, large = { 0, 0 }, s;
    char range[80], name[20], tag[24], *p;
    u32 part = 0;
    while (*path != '/') path++;
    path++;
    struct ws_item *it = item_of(w, &path, &index);
    if (!it) { json(c, "404 Not Found", "{\"error\":\"This photo is no longer on the card.\"}"); return; }
    c->item = index;
    p = tag; *p++ = '"'; p = zputx(p, it->when, 8); *p++ = '-'; p = zputx(p, it->size, 8); *p++ = '"'; *p = 0;
    range[0] = 0;
    const char *r = field(req, "Range"), *ifr = field(req, "If-Range"), *have = field(req, "If-None-Match");
    if (r) { u32 i = 0; while (i < sizeof(range) - 1u && r[i] && r[i] != '\r') { range[i] = r[i]; i++; } range[i] = 0; }
    if (ifr && !starts(ifr, tag)) range[0] = 0;
    int inline_ = param(q, "show") != 0, fresh = have && starts(have, tag);
    if (crc) {
        if (!(it->flags & IT_CRC) && open_item(w, c, it) != 0) { json(c, "404 Not Found", "{\"error\":\"Cannot read this photo.\"}"); return; }
        c->mode = M_CRC;
        c->off = c->crc = 0;
        c->left = it->flags & IT_CRC ? 0u : it->size;
        c->st = C_SEND;
        c->pos = c->len = 0;
        return;
    }
    if ((thumb || view) && fresh) {
        p = head(c, "304 Not Modified", 0, ~0u);
        c->mode = M_NONE;
        go(c, zput(p, "\r\n"));
        return;
    }
    if (open_item(w, c, it) != 0) { json(c, "404 Not Found", "{\"error\":\"Cannot read this photo.\"}"); return; }
    s.at = 0;
    s.len = it->size;
    if (thumb || view) {
        previews(c, it, &small, &large);
        s = thumb ? (small.len ? small : large) : (large.len ? large : it->kind == KIND_JPG ? s : small);
        if (!s.len) { fs_close(c->h); c->h = -1; json(c, "404 Not Found", "{\"error\":\"No preview in this photo.\"}"); return; }
    }
    to = s.len;
    if (!thumb && !view && starts(range, "bytes=")) {
        const char *b = range + 6;
        if (*b == '-') {                               /* the last n bytes */
            b++;
            u32 n = getn(&b, 10);
            if (n && n != ~0u && !*b) { part = 1; from = n >= to ? 0u : to - n; }
        } else {
            u32 a = getn(&b, 10), e = to - 1u;
            if (a != ~0u && *b == '-') {
                b++;
                if (digit(*b)) e = getn(&b, 10);
                if (!*b && a >= to) {
                    fs_close(c->h);
                    c->h = -1;
                    p = head(c, "416 Range Not Satisfiable", 0, 0);
                    p = zput(p, "Content-Range: bytes */");
                    p = zputn(p, to);
                    c->mode = M_NONE;
                    go(c, zput(p, "\r\n\r\n"));
                    return;
                }
                if (!*b && e >= a) { part = 1; from = a; if (e < to - 1u) to = e + 1u; }
            }
        }
    }
    if (fs_seek(c->h, s.at + from) != 0) { fs_close(c->h); c->h = -1; json(c, "500 Error", "{\"error\":\"Cannot read this photo.\"}"); return; }
    copy(name, it->name, 8);
    *zput(name + 8, it->kind == KIND_JPG ? ".JPG" : ".ARW") = 0;
    p = head(c, part ? "206 Partial Content" : "200 OK", thumb || view || it->kind == KIND_JPG ? "image/jpeg" : "image/x-sony-arw", to - from);
    p = zput(p, "ETag: "); p = zput(p, tag); p = zput(p, "\r\n");
    if (thumb || view) p = zput(p, "Cache-Control: private, max-age=604800\r\n\r\n");
    else {
        p = zput(p, "Accept-Ranges: bytes\r\nCache-Control: no-store\r\nContent-Disposition: ");
        p = zput(p, inline_ ? "inline" : "attachment");
        p = zput(p, "; filename=\""); p = zput(p, name); p = zput(p, "\"\r\n");
        if (part) {
            p = zput(p, "Content-Range: bytes "); p = zputn(p, from); *p++ = '-'; p = zputn(p, to - 1u);
            *p++ = '/'; p = zputn(p, it->size); p = zput(p, "\r\n");
        }
        p = zput(p, "\r\n");
    }
    c->mode = M_FILE;
    c->whole = !thumb && !view && !from && to == it->size;
    c->off = s.at + from;
    c->left = to - from;
    c->crc = 0;
    go(c, p);
}

/* ---------------- Sony's own remote control, passed on: /api/sony/PORT/PATH ----------------
 * While "Ctrl w/ Smartphone" is on, Sony's software has its servers on these ports of the camera's address. A web page may
 * ask only the server it came from, so this one hands the question over and the answer back, both unchanged. */
static void relay(struct ws_conn *c, const char *path, const char *q, int post, u32 body, u32 now)
{
    char t[640], *p = t;
    u32 port = getn(&path, 10), n = post ? zlen((const char *)c->buf + body) : 0u, l = zlen(path) + (q ? zlen(q) + 1u : 0u), ip = os_here(c->fd), k, bad = 0;
    for (const char *s = path; *s; s++) if ((u8)*s <= ' ') bad = 1;
    for (const char *s = q; s && *s; s++) if ((u8)*s <= ' ') bad = 1;
    if (bad || *path != '/' || l > 400u || (port != 64321u && port != 10000u && port != 60152u && port != 8080u)) { json(c, "404 Not Found", "{}"); return; }
    if ((c->up = os_connect(ip, (u16)port)) < 0) { json(c, "502 Bad Gateway", "{\"sony\":0}"); return; }
    p = zput(zput(p, post ? "POST " : "GET "), path);
    if (q) { *p++ = '?'; p = zput(p, q); }
    p = zput(p, " HTTP/1.1\r\nHost: ");
    for (k = 0; k < 4u; k++) { p = zputn(p, ip >> (8u * k) & 255u); *p++ = k < 3u ? '.' : ':'; }
    p = zput(zputn(p, port), "\r\nConnection: close\r\n");
    if (post) p = zput(zputn(zput(p, "Content-Type: application/json\r\nContent-Length: "), n), "\r\n");
    p = zput(p, "\r\n");
    k = (u32)(p - t);
    if (k <= body) copy(c->buf + k, c->buf + body, n);
    else for (u32 i = n; i--;) c->buf[k + i] = c->buf[body + i];
    copy(c->buf, t, k);
    c->len = k + n;
    c->pos = c->zphase = 0;
    c->st = C_RELAY;
    c->seen = now;
}

/* One round; cl and up = what os_poll says about the browser and about Sony's server */
static void c_relay(struct ws_conn *c, int cl, int up, u32 now)
{
    int r;
    u8 t[64];
    if (cl & ~(WS_IN | WS_OUT)) { c_drop(c); return; }
    if (cl & WS_IN) { r = os_recv(c->fd, t, sizeof(t)); if (r == 0 || r == -2) { c_drop(c); return; } }      /* the page has gone */
    if (c->zphase == 0u) {                                             /* the question */
        r = up & ~(WS_IN | WS_OUT) ? -2 : up & WS_OUT ? os_send(c->up, c->buf + c->pos, c->len - c->pos) : -1;
        if (r == -2) { os_close(c->up); c->up = -1; json(c, "502 Bad Gateway", "{\"sony\":0}"); c->seen = now; return; }
        if (r > 0) { c->pos += (u32)r; c->seen = now; }
        if (c->pos == c->len) { c->zphase = 1; c->pos = c->len = 0; }
    } else if (c->pos < c->len) {                                      /* a piece of the answer */
        r = cl & WS_OUT ? os_send(c->fd, c->buf + c->pos, c->len - c->pos) : -1;
        if (r == -2) { c_drop(c); return; }
        if (r > 0) { c->pos += (u32)r; c->seen = now; }
    } else if (up) {                                                   /* the next piece */
        r = os_recv(c->up, c->buf, WS_BUF);
        if (r > 0) { c->pos = 0; c->len = (u32)r; c->seen = now; }
        else if (r != -1) {                                            /* that was all */
            os_close(c->up);
            c->up = -1;
            c->mode = M_NONE;
            c->whole = c->zphase = 0;
            os_shut(c->fd);
            c->st = C_LINGER;
            c->seen = now;
        }
    }
    if (c->st == C_RELAY && now - c->seen > 40000u) c_drop(c);
}

static void request(struct ws *w, struct ws_conn *c, u32 body, u32 now)
{
    char *b = (char *)c->buf, *q = 0, *path;
    int post = starts(b, "POST "), hd = starts(b, "HEAD ");
    c->h = -1;
    c->whole = 0;
    if (!post && !hd && !starts(b, "GET ")) { json(c, "405 Not Allowed", "{}"); return; }
    path = b + (post || hd ? 5 : 4);
    char *e = path;
    while (*e && *e != ' ' && *e != '\r') { if (*e == '?' && !q) { *e = 0; q = e + 1; } e++; }
    if (*e != ' ') { json(c, "400 Bad Request", "{}"); return; }
    *e = 0;
    const char *rest = e + 1;                          /* the header lines */
    u32 mon = zeq(path, "/monitor");
    if (!post && (mon || zeq(path, "/") || zeq(path, "/index.html"))) {
        char *p = head(c, "200 OK", "text/html; charset=utf-8", mon ? ws_mon_len : ws_page_len);
        p = zput(p, "Content-Encoding: gzip\r\nReferrer-Policy: no-referrer\r\nContent-Security-Policy: default-src 'none'; img-src 'self' data: blob:; media-src blob:; "
                    "style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'\r\n" HDR_NOSTORE);
        c->mode = M_PAGE;
        c->a = 0;
        c->item = mon;
        go(c, p);
        goto done;
    }
    if (!starts(path, "/api/")) { json(c, "404 Not Found", "{}"); goto done; }
    path += 5;
    if (post && zeq(path, "login")) { login(w, c, (char *)c->buf + body, now); return; }
    if (w->ask_pin == 1u || (w->ask_pin && os_here(c->fd) != SONY_AP)) {
        const char *k = field(rest, "X-Sync-Key"), *ck = field(rest, "Cookie");
        if (!key_ok(w, k) && !key_ok(w, param(ck, "a7sync"))) { json(c, "401 Unauthorized", "{\"pin\":1}"); goto done; }
    }
    if (!w->heard || now - w->heard > 60000u) w->clients++;
    w->heard = now ? now : 1u;
    if (starts(path, "sony/")) { relay(c, path + 5, q, post, body, now); if (c->st == C_RELAY) return; goto done; }
    if (!post && zeq(path, "cam/live")) { c->mode = M_NONE; go(c, zput(head(c, "204 No Content", 0, ~0u), "X-Why: starting\r\n\r\n")); goto done; }
    if (!post && zeq(path, "cam/state")) {             /* the monitor: talk to Sony's server; the focus frames come from here */
        char t[AF_JSON + 32u], *p = zput(t, "{\"relay\":1");
        *zput(p + os_boxes(p), "}") = 0;
        json(c, "200 OK", t);
        goto done;
    }
    if (post) {
        if (zeq(path, "sent")) note_sent(w, c, (char *)c->buf + body);
        else json(c, "404 Not Found", "{}");
        return;
    }
    if (zeq(path, "state")) {
        char t[256], *p = zput(t, "{");
        *zput(put_state(w, p), "}") = 0;
        json(c, "200 OK", t);
    } else if (zeq(path, "list")) {
        const char *f = param(q, "from");
        c->a = f ? getn(&f, 10) : 0u;
        if (c->a > w->total) c->a = 0;
        c->b = w->total - c->a > 1000u ? c->a + 1000u : w->total;
        c->crc = newest(w);
        char *p = head(c, "200 OK", "application/json", ~0u);
        p = zput(p, HDR_NOSTORE "{");
        p = put_state(w, p);
        p = zput(p, ",\"next\":"); p = zputn(p, c->b);
        p = zput(p, ",\"dirs\":[");
        for (u32 i = 0; i < w->dirs; i++) {
            p = zput(p, i ? ",[" : "["); p = zputn(p, w->dir[i].card + 1u); p = zput(p, ",\""); p = zput(p, w->dir[i].name); p = zput(p, "\"]");
        }
        p = zput(p, "],\"items\":[");
        c->mode = M_LIST;
        c->item = 0;                                   /* rows so far */
        go(c, p);
    } else if (zeq(path, "flags")) {
        char *p = head(c, "200 OK", "text/plain", w->total);
        c->a = 0;
        c->b = w->total;
        c->crc = newest(w);
        c->mode = M_FLAGS;
        go(c, zput(p, HDR_NOSTORE));
    } else if (zeq(path, "zip")) {
        start_zip(w, c, q);
    } else if (starts(path, "thumb/") || starts(path, "view/") || starts(path, "file/") || starts(path, "crc/")) {
        start_photo(w, c, path, rest, q);
    } else {
        json(c, "404 Not Found", "{}");
    }
done:
    if (hd) {                                          /* only the head */
        for (u32 i = 0; i + 3u < c->len; i++) if (same(c->buf + i, "\r\n\r\n", 4)) { c->len = i + 4u; break; }
        c->mode = M_NONE;
        c->whole = 0;
        if (c->h >= 0) { fs_close(c->h); c->h = -1; }
    }
}

/* ---- the rest of an answer, piece by piece ---- */

static void le(u8 **p, u32 v, u32 n) { while (n--) { *(*p)++ = (u8)v; v >>= 8; } }

/* The next piece of the open file behind the bytes already in buf; 0 = fine */
static int file_piece(struct ws *w, struct ws_conn *c)
{
    u32 room = WS_BUF - c->len, n = c->left < room ? c->left : room;
    int r = n ? fs_read(c->h, c->buf + c->len, n) : 0;
    if (r <= 0 || (u32)r > n) return -1;
    c->crc = ws_crc(w, c->crc, c->buf + c->len, (u32)r);
    c->len += (u32)r;
    c->off += (u32)r;
    c->left -= (u32)r;
    return 0;
}

static void file_over(struct ws *w, struct ws_conn *c, u32 index)
{
    fs_close(c->h);
    c->h = -1;
    w->item[index].crc = c->crc;
    w->item[index].flags |= IT_CRC;
}

static int zip_piece(struct ws *w, struct ws_conn *c)
{
    u8 *p = c->buf;
    if (c->zphase == 0) {                              /* a photo begins */
        const struct ws_item *it = &w->item[c->a];
        u32 n = zip_name(w, it);
        if (open_item(w, c, it) != 0) return -1;
        le(&p, 0x04034b50u, 4); le(&p, 20u, 2); le(&p, 8u, 2); le(&p, 0u, 2);
        le(&p, it->when & 0xffffu, 2); le(&p, it->when >> 16, 2);
        le(&p, 0u, 4); le(&p, it->size, 4); le(&p, it->size, 4); le(&p, n, 2); le(&p, 0u, 2);
        (void)put_path(w, (char *)p, it, 1);
        c->len = 30u + n;
        c->left = it->size;
        c->off = c->crc = 0;
        c->zphase = 1;
    }
    if (c->zphase == 1) {
        if (file_piece(w, c) != 0) return -1;
        if (!c->left) { file_over(w, c, c->a); c->zphase = 2; }
        return 0;
    }
    if (c->zphase == 2) {                              /* a photo ends */
        const struct ws_item *it = &w->item[c->a];
        le(&p, 0x08074b50u, 4); le(&p, it->crc, 4); le(&p, it->size, 4); le(&p, it->size, 4);
        c->b += 30u + zip_name(w, it) + it->size + 16u;
        for (c->a++; c->a < WS_ITEMS && !picked(c, c->a); c->a++) { }
        c->zphase = c->a < WS_ITEMS ? 0u : 3u;
        if (c->zphase == 3u) { c->a = 0; c->off = 0; c->left = 0; c->item = 0; }
    } else if (c->zphase == 3) {                       /* the table of contents: off = offset of this photo, left = bytes of the table */
        for (; c->a < WS_ITEMS && p - c->buf < 32000; c->a++) {
            const struct ws_item *it = &w->item[c->a];
            if (!picked(c, c->a)) continue;
            u32 n = zip_name(w, it);
            le(&p, 0x02014b50u, 4); le(&p, 20u, 2); le(&p, 20u, 2); le(&p, 8u, 2); le(&p, 0u, 2);
            le(&p, it->when & 0xffffu, 2); le(&p, it->when >> 16, 2);
            le(&p, it->crc, 4); le(&p, it->size, 4); le(&p, it->size, 4); le(&p, n, 2);
            le(&p, 0u, 4); le(&p, 0u, 4); le(&p, 0u, 4); le(&p, c->off, 4);
            p = (u8 *)put_path(w, (char *)p, it, 1);
            c->off += 30u + n + it->size + 16u;
            c->left += 46u + n;
            c->item++;
        }
        if (c->a >= WS_ITEMS) c->zphase = 4;
    } else {
        le(&p, 0x06054b50u, 4); le(&p, 0u, 4); le(&p, c->item, 2); le(&p, c->item, 2); le(&p, c->left, 4); le(&p, c->b, 4); le(&p, 0u, 2);
        c->mode = M_NONE;
        c->left = 0;
    }
    c->len = (u32)(p - c->buf);
    return 0;
}

/* buf is empty: fill it again. -1 = give up (the other side sees a broken download, never a wrong photo). */
static int more(struct ws *w, struct ws_conn *c)
{
    char *p = (char *)c->buf;
    c->pos = c->len = 0;
    switch (c->mode) {
    case M_PAGE: {
        u32 all = c->item ? ws_mon_len : ws_page_len, n = all - c->a;
        if (n > WS_BUF) n = WS_BUF;
        copy(c->buf, (c->item ? ws_mon : ws_page) + c->a, n);
        c->a += n;
        c->len = n;
        if (c->a == all) c->mode = M_NONE;
        return 0;
    }
    case M_FILE:
        if (file_piece(w, c) != 0) return -1;
        if (!c->left) {
            if (c->whole) file_over(w, c, c->item);
            else { fs_close(c->h); c->h = -1; }
            c->mode = M_NONE;
        }
        return 0;
    case M_CRC: {
        char t[40];
        if (c->left) {
            if (file_piece(w, c) != 0) return -1;
            c->len = 0;
            if (c->left) return 0;
            file_over(w, c, c->item);
        }
        p = zput(t, "{\"crc\":\"");
        *zput(zputx(p, w->item[c->item].crc, 8), "\"}") = 0;
        json(c, "200 OK", t);
        return 0;
    }
    case M_LIST:
        for (; c->a < c->b && p - (char *)c->buf < 60000; c->a++) {
            const struct ws_item *it = &w->item[c->a];
            if (!wanted(w, it, c->crc)) continue;
            if (c->item++) *p++ = ',';
            *p++ = '['; p = zputn(p, c->a);
            *p++ = ','; p = zputn(p, it->dir);
            p = zput(p, ",\""); copy(p, it->name, 8); p += 8;
            p = zput(p, "\","); p = zputn(p, it->kind);
            *p++ = ','; p = zputn(p, it->size);
            *p++ = ','; p = zputn(p, it->when);
            *p++ = ','; p = zputn(p, (it->flags & IT_SENT) != 0u);
            *p++ = ']';
        }
        if (c->a >= c->b) { p = zput(p, "]}"); c->mode = M_NONE; }
        c->len = (u32)(p - (char *)c->buf);
        return 0;
    case M_FLAGS:                                      /* one character per photo: 0 = new, 1 = sent, x = not (or no longer) offered */
        for (; c->a < c->b && c->len < WS_BUF; c->a++)
            c->buf[c->len++] = !wanted(w, &w->item[c->a], c->crc) ? 'x' : w->item[c->a].flags & IT_SENT ? '1' : '0';
        if (c->a >= c->b) c->mode = M_NONE;
        return 0;
    default:
        return zip_piece(w, c);
    }
}

static int needs_card(const struct ws_conn *c)
{
    return c->st == C_SEND && c->pos == c->len && (c->mode == M_FILE || c->mode == M_CRC || c->mode == M_ZIP);
}

/* The other side has everything. */
static void delivered(struct ws *w, struct ws_conn *c, int zip)
{
    u32 n = 0;
    for (u32 i = 0; i < w->total; i++) {
        struct ws_item *it = &w->item[i];
        if (zip ? !picked(c, i) : i != c->item) continue;
        w->sent_files++;
        w->sent_kb += it->size >> 10;
        if (it->flags & IT_SENT) continue;
        it->flags |= IT_SENT;
        n++;
    }
    if (n) changed(w);
}

static int body_at(const struct ws_conn *c, u32 *total)
{
    for (u32 i = 3; i < c->in && i < WS_HEAD; i++) {
        if (!same(c->buf + i - 3, "\r\n\r\n", 4)) continue;
        const char *v = field((const char *)c->buf, "Content-Length");
        u32 n = v ? getn(&v, 10) : 0u;
        *total = n > 32768u ? ~0u : i + 1u + n;
        return (int)i + 1;
    }
    *total = c->in >= WS_HEAD ? ~0u : 0u;
    return 0;
}

static void c_read(struct ws *w, struct ws_conn *c, u32 now)
{
    u32 total;
    int body, r = os_recv(c->fd, c->buf + c->in, WS_BUF - 1u - c->in);
    if (r == -1) return;
    if (r <= 0) { c_drop(c); return; }
    c->in += (u32)r;
    c->buf[c->in] = 0;
    body = body_at(c, &total);
    if (total == ~0u) { json(c, "431 Too Large", "{}"); return; }
    if (!body || c->in < total) return;
    for (u32 i = 0; i < c->in; i++) if (!c->buf[i]) { json(c, "400 Bad Request", "{}"); return; }
    c->buf[total] = 0;
    c->seen = now;
    /* A photo starts only when the card may be touched: keep the request until then. */
    if (w->held && !starts((char *)c->buf, "POST ") &&
        (starts((char *)c->buf + 4, "/api/thumb") || starts((char *)c->buf + 4, "/api/view") || starts((char *)c->buf + 4, "/api/file") ||
         starts((char *)c->buf + 4, "/api/crc") || starts((char *)c->buf + 4, "/api/zip"))) { c->zphase = 9; c->b = total; c->a = (u32)body; return; }
    request(w, c, (u32)body, now);
}

static void c_send(struct ws *w, struct ws_conn *c, u32 now)
{
    int r;
    if (c->pos == c->len) {
        if (c->mode == M_NONE) { os_shut(c->fd); c->st = C_LINGER; c->seen = now; return; }
        if (w->held && needs_card(c)) return;
        if (more(w, c) != 0) { c_drop(c); return; }
        if (c->pos == c->len) { c->seen = now; return; }
    }
    r = os_send(c->fd, c->buf + c->pos, c->len - c->pos);
    if (r == -1) return;
    if (r < 0) { c_drop(c); return; }
    c->pos += (u32)r;
    c->seen = now;
    c->rest = ~0u;
}

/* Has nothing at all moved for so long? A slow connection may take its time, somebody who has gone may not. */
static int stuck(struct ws_conn *c, u32 now, u32 ms)
{
    u32 rest;
    if (now - c->seen <= ms) return 0;
    rest = (u32)os_unsent(c->fd);
    if (rest == c->rest) return 1;
    c->rest = rest;
    c->seen = now;
    return 0;
}

static void c_linger(struct ws *w, struct ws_conn *c, u32 now)
{
    u8 t[256];
    int r = os_recv(c->fd, t, sizeof(t));
    if (r == -2) { c_drop(c); return; }
    if (os_unsent(c->fd) == 0) {                       /* everything has arrived there */
        if (c->whole) delivered(w, c, c->zphase == 4u);
        c_drop(c);
    } else if (stuck(c, now, 8000u)) c_drop(c);
}

/* ---------------- finding the camera ---------------- */

/* "a7iii.local": Macs, iPhones and new Androids ask everybody in the network with a small packet (multicast DNS). */
static u8 *dns_name(u8 *p, const char *host)
{
    u32 n = zlen(host);
    *p++ = (u8)n;
    copy(p, host, n);
    p += n;
    copy(p, "\5local", 7);
    return p + 7;
}
static u8 *be(u8 *p, u32 v, u32 n) { while (n--) *p++ = (u8)(v >> (8u * n)); return p; }

u32 ws_mdns(const struct ws *w, const u8 *q, u32 n, u8 *out, u32 cap)
{
    u8 name[32], *p = out;
    u32 len = (u32)(dns_name(name, w->host) - name), at = 12, hit = 0, count;
    if (cap < 128u || !w->ip) return 0;
    if (q) {
        if (n < 12u || (q[2] & 0x80u)) return 0;       /* an answer, not a question */
        count = num(q + 4, 2, 1);
        for (u32 k = 0; k < count && k < 16u; k++) {
            u32 i = 0, a = at;
            while (a < n && q[a] && q[a] < 64u) a += q[a] + 1u;      /* the end of the name */
            if (a >= n) return 0;
            u32 end = q[a] ? a + 2u : a + 1u;          /* a name can end with a pointer to an earlier one: never ours */
            if (end > n || n - end < 4u) return 0;
            while (!q[a] && end - at == len && i < len && up((char)q[at + i]) == up((char)name[i])) i++;
            u32 type = num(q + end, 2, 1);
            if (i == len && (type == 1u || type == 28u || type == 255u)) hit = 1;
            at = end + 4u;
        }
        if (!hit) return 0;
    }
    p = be(p, 0, 2); p = be(p, 0x8400u, 2); p = be(p, 0, 2); p = be(p, 2, 2); p = be(p, 0, 4);
    copy(p, name, len); p += len;                      /* our address */
    p = be(p, 1, 2); p = be(p, 0x8001u, 2); p = be(p, 120, 4); p = be(p, 4, 2);
    for (u32 i = 0; i < 4u; i++) *p++ = (u8)(w->ip >> (8u * i));
    copy(p, name, len); p += len;                      /* "and there is no other kind of address" */
    p = be(p, 47, 2); p = be(p, 0x8001u, 2); p = be(p, 120, 4); p = be(p, len + 3u, 2);
    copy(p, name, len); p += len;
    *p++ = 0; *p++ = 1; *p++ = 0x40;
    return (u32)(p - out);
}

static void finder(struct ws *w, int fd, int mdns)
{
    u8 in[512], out[160];
    u32 ip = 0;
    u16 port = 0;
    int n = os_recvfrom(fd, in, sizeof(in), &ip, &port);
    if (n <= 0) return;
    if (mdns) {
        u32 k = ws_mdns(w, in, (u32)n, out, sizeof(out));
        if (k) os_sendto(fd, out, k, 0xfb0000e0u, 5353);             /* 224.0.0.251: everybody */
        if (k && port != 5353u) os_sendto(fd, out, k, ip, port);
    } else if (n >= 7 && same(in, "A7SYNC?", 7)) {
        char *p = zput((char *)out, "A7SYNC ");
        p = zputn(p, WS_PORT);
        *p++ = ' ';
        p = zput(p, w->gen);
        os_sendto(fd, out, (u32)(p - (char *)out), ip, port);
    }
}

/* ---------------- one round ---------------- */

void ws_start(struct ws *w, void *mem)
{
    u8 *m = mem;
    for (u32 i = 0; i < WS_CONNS; i++, m += WS_BUF) { w->c[i].buf = m; w->c[i].fd = w->c[i].h = w->c[i].up = -1; w->c[i].st = C_FREE; }
    w->item = (struct ws_item *)(void *)m;
    w->hash = (u16 *)(void *)(m + WS_ITEMS * sizeof(struct ws_item));
    crc_init(w);
    w->cards = 0;
    w->scan = S_IDLE;
    w->scan_at = os_ms() - 100000u;
    w->hold_at = os_ms() - 100000u;
    w->shots_done = w->shots;
}

static void look_after_card(struct ws *w, u32 now)
{
    char letter[WS_CARDS] = { 0, 0 };
    if (w->scan <= S_CARD) {
        w->cards = fs_cards(letter);
        if (!same(letter, w->letter, WS_CARDS)) {                    /* a card came or went */
            for (u32 i = 0; i < WS_CARDS; i++) {
                if (letter[i] == w->letter[i]) continue;
                drop(w, 0, i, 1);
                w->fresh[i] = 1;
                for (u32 k = 0; k < w->dirs; k++) if (w->dir[k].card == i) w->dir[k].used = 0;
                w->letter[i] = letter[i];
            }
            changed(w);
            scan_begin(w, 1);
        }
    }
    if (!w->cards && !w->scanned) { w->scanned = 1; changed(w); }      /* no card at all: that is an answer too */
    if (w->scan == S_IDLE) {
        if (w->shots != w->shots_done) { w->shots_done = w->shots; w->again = 1; scan_begin(w, 0); }
        else if (w->again && now - w->scan_at > 3000u) { w->again = 0; scan_begin(w, 0); }     /* a slow card was still writing */
        else if (w->heard && now - w->heard < 60000u && now - w->scan_at > 30000u) scan_begin(w, 1);
    }
    if (w->scan != S_IDLE) scan_step(w);
}

void ws_step(struct ws *w, int wait_ms)
{
    struct ws_poll p[2u * WS_CONNS + 3u];
    u32 up[WS_CONNS], n = 0, now = os_ms(), busy = 0, nfree = 0, k[3] = { 99, 99, 99 };
    if (w->hold) w->hold_at = now;
    w->held = w->hold || now - w->hold_at < WS_QUIET_MS;
    if (!w->held) look_after_card(w, now);
    else if (w->scan != S_IDLE) scan_begin(w, w->scan_all);           /* the folder can change now: from the start, later */
    if (w->dirty) recount(w);
    for (u32 i = 0; i < WS_CONNS; i++) {
        struct ws_conn *c = &w->c[i];
        p[n].fd = c->fd;
        p[n].revents = 0;
        if (c->st == C_FREE) { p[n].fd = -1; nfree++; }
        if (c->st == C_READ && c->zphase == 9u && !w->held) { c->zphase = 0; request(w, c, c->a, now); }
        p[n].events = c->st == C_READ && c->zphase != 9u ? WS_IN : c->st == C_LINGER ? WS_IN : 0;
        if (c->st == C_SEND) {
            if (w->held && needs_card(c)) c->seen = now;             /* waits for the camera, not for the other side */
            else { p[n].events = WS_OUT; if (c->mode == M_FILE || c->mode == M_ZIP) busy = 1; }
        }
        if (c->st == C_LINGER && wait_ms > 40) wait_ms = 40;
        if (c->st == C_RELAY) p[n].events = c->zphase && c->pos < c->len ? WS_IN | WS_OUT : WS_IN;
        n++;
    }
    for (u32 i = 0; i < WS_CONNS; i++) {                               /* Sony's side of a relay; not asked while the page still has to take the last piece */
        struct ws_conn *c = &w->c[i];
        up[i] = n;
        if (c->st != C_RELAY || (c->zphase && c->pos < c->len)) { up[i] = ~0u; continue; }
        p[n].fd = c->up;
        p[n].events = c->zphase ? WS_IN : WS_OUT;
        p[n++].revents = 0;
    }
    w->sending = busy;
    if (nfree && w->lfd >= 0) { k[0] = n; p[n].fd = w->lfd; p[n].events = WS_IN; p[n++].revents = 0; }
    if (w->ufd >= 0) { k[1] = n; p[n].fd = w->ufd; p[n].events = WS_IN; p[n++].revents = 0; }
    if (w->mfd >= 0) { k[2] = n; p[n].fd = w->mfd; p[n].events = WS_IN; p[n++].revents = 0; }
    if (w->scan != S_IDLE && !w->held) wait_ms = 0;
    if (w->held && wait_ms > 100) wait_ms = 100;
    int r = os_poll(p, n, wait_ms);
    if (r < 0) { os_sleep(20); return; }
    now = os_ms();
    for (u32 i = 0; i < WS_CONNS; i++) {
        struct ws_conn *c = &w->c[i];
        if (c->st == C_FREE || p[i].fd < 0) continue;
        if (w->stop) return;
        if (c->st == C_READ) {
            if (c->zphase == 9u) { c->seen = now; if (p[i].revents & ~WS_IN) c_drop(c); }
            else if (p[i].revents) c_read(w, c, now);
            else if (now - c->seen > 10000u) c_drop(c);
        } else if (c->st == C_SEND) {
            if (p[i].revents & ~(WS_IN | WS_OUT)) c_drop(c);
            else if (p[i].revents & WS_OUT) c_send(w, c, now);
            else if (stuck(c, now, 15000u)) c_drop(c);
        } else if (c->st == C_RELAY) c_relay(c, p[i].revents, up[i] < n ? p[up[i]].revents : 0, now);
        else c_linger(w, c, now);
    }
    if (k[1] < n && p[k[1]].revents) finder(w, w->ufd, 0);
    if (k[2] < n && p[k[2]].revents) finder(w, w->mfd, 1);
    if (k[0] < n && p[k[0]].revents) {
        int fd = os_accept(w->lfd);
        for (u32 i = 0; fd >= 0 && i < WS_CONNS; i++) {
            struct ws_conn *c = &w->c[i];
            if (c->st != C_FREE) continue;
            c->fd = fd;
            c->h = c->up = -1;
            c->st = C_READ;
            c->in = c->pos = c->len = c->left = 0;
            c->zphase = c->whole = 0;
            c->mode = M_NONE;
            c->seen = now;
            break;
        }
    }
}

/* The settings "Send" and "Photos", also in the middle of everything. Page and Mac tool start their list anew when gen changes. */
void ws_choose(struct ws *w, u32 send, u32 which)
{
    if (w->send == send && w->which == which) return;
    w->send = send;
    w->which = which;
    w->gen[0] = w->gen[0] == 'f' ? '0' : w->gen[0] == '9' ? 'a' : (char)(w->gen[0] + 1);
    changed(w);
}

void ws_end(struct ws *w)
{
    for (u32 i = 0; i < WS_CONNS; i++) if (w->c[i].st != C_FREE) c_drop(&w->c[i]);
    w->scan = S_IDLE;
}
