/* af_boxes.c - see af_boxes.h. No libc, no allocation, no writes outside of its own arguments.
 *
 * What is read (addresses of the camera core, all in its own variables):
 *   0x645ff220  faces, eyes and the tracked object, written once per picture by Camera::FC_Sync. In picture coordinates: 3:2 is 640x427,
 *               16:9 is 640x360. A face: 24 bytes, x,y (upper left corner),w,h at +8; +0x17 = the autofocus takes this one (Sony's white
 *               frame), +0x1c = 1: there is a face. Eyes of that face: centres.
 *   0x641dd218  the focus result that comes with every picture (PIN_YC_FOCUS_INFO), through the pointer at 0x641dffac
 *   0x641ea0c4  the finished list of green frames. It is the last one that was drawn, so it only counts while the focus is locked.
 *               In coordinates of the drawing surface, whose size is in the list.
 *   0x641de990  where the picture is on that surface, for a surface of 640x480 */
#include "af_boxes.h"

#define DRIVER   0x641ddf3cu                          /* the display driver's object: its first word is its table of functions */
#define DRIVER_T 0x646b57b0u
#define FOCUS_P  0x641dffacu
#define FOCUS    0x641dd218u
#define FRAMES   0x641ea0c4u
#define PLACE    0x641de990u
#define FACES    0x645ff220u

const uint32_t af_code[AF_CODES][2] = {
    { 0x635c6000u, 0x45eeee60u },                     /* head of the core's file */
    { 0x63744090u, 0x31b6915cu },                     /* builds the list of green frames */
    { 0x63762898u, 0x08e22925u },                     /* copies it to FRAMES */
    { 0x63731b90u, 0x5b1a4103u },                     /* takes the focus result of a picture */
    { 0x63748834u, 0xf3850e5eu },                     /* is the focus locked? */
    { 0x63bd87f0u, 0x6fa7f49bu },                     /* writes FACES */
};

static uint32_t u16_(const uint8_t *b) { return (uint32_t)b[0] | (uint32_t)b[1] << 8; }
static uint32_t u32_(const uint8_t *b) { return u16_(b) | u16_(b + 2) << 16; }

/* The core writes while we read: only two equal copies in a row count. */
static int steady(af_read rd, uint32_t va, uint8_t *a, uint8_t *b, uint32_t n)
{
    for (int t = 0; t < 4; t++) {
        uint32_t i = 0;
        if (!rd(va, a, n) || !rd(va, b, n)) return 0;
        while (i < n && a[i] == b[i]) i++;
        if (i == n) return 1;
    }
    return 0;
}

int af_known(af_read rd)
{
    uint8_t b[32];
    for (uint32_t i = 0; i < AF_CODES; i++) {
        uint32_t h = 0x811c9dc5u;
        if (!rd(af_code[i][0], b, 32)) return 0;
        for (int k = 0; k < 32; k++) h = (h ^ b[k]) * 0x01000193u;
        if (h != af_code[i][1]) return 0;
    }
    return rd(DRIVER, b, 4) && u32_(b) == DRIVER_T;
}

/* left/top edge and size -> thousandths of W x H. 0 = not (or hardly) inside the picture */
static int to_box(struct af_box *o, int32_t x, int32_t y, int32_t w, int32_t h, int32_t W, int32_t H, uint32_t kind)
{
    int32_t cx = x + w / 2, cy = y + h / 2, r = x + w, d = y + h;
    if (w <= 0 || h <= 0 || cx < 0 || cy < 0 || cx >= W || cy >= H) return 0;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (r > W) r = W;
    if (d > H) d = H;
    x = (x * 1000 + W / 2) / W;
    y = (y * 1000 + H / 2) / H;
    r = (r * 1000 + W / 2) / W;
    d = (d * 1000 + H / 2) / H;
    if (r <= x || d <= y) return 0;
    o->x = (uint16_t)x;
    o->y = (uint16_t)y;
    o->w = (uint16_t)(r - x);
    o->h = (uint16_t)(d - y);
    o->kind = (uint8_t)kind;
    o->state = AF_GREY;
    return 1;
}

static void picture_size(uint32_t code, int32_t *W, int32_t *H)      /* Sony's tables 0x63e673be and 0x63e673c4 */
{
    *W = code == 3u ? 480 : 640;
    *H = code == 1u ? 427 : code == 2u ? 360 : 480;
}

static uint32_t apart(uint32_t a, uint32_t aw, uint32_t b, uint32_t bw)          /* distance of the two middles, times 2 */
{
    int32_t d = (int32_t)(2u * a + aw) - (int32_t)(2u * b + bw);
    return (uint32_t)(d < 0 ? -d : d);
}

/* Is the green frame g the frame of this face, eye or object? Then the app gets one box, not two. */
static int belongs(const struct af_box *g, const struct af_box *b)
{
    if (b->kind == AF_EYE) return apart(g->x, g->w, b->x, b->w) <= 2u * b->w && apart(g->y, g->h, b->y, b->h) <= 2u * b->h && g->w <= 4u * b->w;
    return apart(g->x, g->w, b->x, b->w) <= b->w / 2u && apart(g->y, g->h, b->y, b->h) <= b->h / 2u && 2u * g->w >= b->w && g->w <= 2u * b->w;
}

static void add_green(af_read rd, struct af_seen *s, uint32_t others)
{
    uint8_t a[0x128], b[0x128], p[8], q[8];
    if (!steady(rd, FRAMES, a, b, sizeof(a)) || !steady(rd, PLACE, p, q, 8u)) return;
    uint32_t n = u32_(a + 0x14);
    int32_t sw = (int32_t)u16_(a + 0x10), sh = (int32_t)u16_(a + 0x12);
    int32_t px = (int32_t)u16_(p), py = (int32_t)u16_(p + 2), pw = (int32_t)u16_(p + 4), ph = (int32_t)u16_(p + 6);
    if (n > 17u || sw < 320 || sw > 3200 || sh < 240 || sh > 3200) return;     /* 640 * 3200 * 1000 still fits into 31 bits */
    if (pw < 160 || ph < 120 || px + pw > 640 || py + ph > 480) return;
    for (uint32_t i = 0; i < n && s->n < AF_BOXES_MAX; i++) {
        const uint8_t *e = a + 0x18 + 16u * i;
        uint32_t type = u32_(e), into = others;
        struct af_box g;
        if (type == 5u || type > 31u || e[12] != 1u) continue;       /* 5 = the round focus lamp in the corner */
        /* surface -> 640 wide -> the picture; all times sw or sh, so that nothing is lost */
        if (!to_box(&g, (int32_t)u16_(e + 4) * 640 - px * sw, (int32_t)u16_(e + 6) * 480 - py * sh, (int32_t)u16_(e + 8) * 640, (int32_t)u16_(e + 10) * 480,
                    pw * sw, ph * sh, AF_AREA)) continue;
        g.state = AF_FOCUSED;
        for (uint32_t k = others; k-- > 0;) if (belongs(&g, &s->box[k])) { into = k; break; }       /* eyes stand after the faces: they win */
        if (into < others) { g.kind = s->box[into].kind; s->box[into] = g; }
        else s->box[s->n++] = g;
    }
}

int af_look(af_read rd, struct af_seen *s)
{
    static const uint8_t STILL[5] = { AF_GREY, AF_FOCUSED, AF_SEARCHES, AF_SEARCHES, AF_FOCUSED }, MOVIE[3] = { AF_GREY, AF_SEARCHES, AF_FOCUSED };   /* 0x63de9258, 0x63de926c */
    uint8_t a[0x10c], b[0x10c];
    int32_t W, H, ew = 0, eh = 0;
    uint32_t main_face = 0u, first_eye, eyes = 0u;

    s->n = 0u;
    s->state = s->still = s->movie = s->how = 0u;
    if (!steady(rd, FACES, a, b, sizeof(a))) return 0;
    s->picture = u32_(a);
    if (a[0xf7] > 8u) return 0;
    picture_size(a[0xfb], &W, &H);
    for (uint32_t pass = 0; pass < 2u; pass++)                       /* the face that the autofocus takes comes first */
        for (uint32_t i = 0; i < 8u && a[0xf7]; i++) {
            const uint8_t *f = a + 0x18u * i;
            int32_t x = (int32_t)u16_(f + 8), y = (int32_t)u16_(f + 10), w = (int32_t)u16_(f + 12), h = (int32_t)u16_(f + 14);
            if (f[0x1c] != 1u || (f[0x17] ? 0u : 1u) != pass || x + w > W || y + h > H) continue;
            if (!to_box(&s->box[s->n], x, y, w, h, W, H, AF_FACE)) continue;
            if (!s->n++) { ew = w; eh = h; main_face = 1u; }
        }
    /* An eye is only a point for Sony. The size of its box is ours: a fifth of the face, at least 14 of 640 like Sony's small frame. */
    ew = (ew > eh ? ew : eh) / 5;
    if (ew < 14) ew = 14;
    first_eye = s->n;
    for (uint32_t i = 0; i < 2u; i++) {
        int32_t x = (int32_t)u16_(a + 0x100u + 4u * i), y = (int32_t)u16_(a + 0x102u + 4u * i);
        if (a[0xfeu + i] != 1u || !x || !y || x >= W || y >= H) continue;
        if (to_box(&s->box[s->n], x - ew / 2, y - ew / 2, ew, ew, W, H, AF_EYE)) { s->n++; eyes++; }
    }
    if (a[0xf4] == 1u && a[0xfa] == 1u) {
        int32_t x = (int32_t)u16_(a + 0xe8), y = (int32_t)u16_(a + 0xea), w = (int32_t)u16_(a + 0xec), h = (int32_t)u16_(a + 0xee);
        picture_size(a[0xfd], &W, &H);
        if (x + w <= W && y + h <= H && to_box(&s->box[s->n], x, y, w, h, W, H, AF_TRACK)) s->n++;
    }

    if (!rd(FOCUS_P, b, 4u) || u32_(b) != FOCUS || !steady(rd, FOCUS, a, b, 0xf0u)) return 1;      /* no focus result yet: faces only */
    s->still = a[1];
    s->movie = a[0xec];
    s->how = a[3];
    if (s->still > 4u || s->movie > 2u) return 1;
    s->state = STILL[s->still] ? STILL[s->still] : MOVIE[s->movie];
    if (s->state == AF_FOCUSED) add_green(rd, s, s->n);
    else if (s->state == AF_SEARCHES && s->n) {
        for (uint32_t i = 0; i < eyes; i++) s->box[first_eye + i].state = AF_SEARCHES;
        if (!eyes) s->box[main_face ? 0u : s->n - 1u].state = AF_SEARCHES;
    }
    return 1;
}

int af_fresh(struct af_clock *c, uint32_t picture, uint32_t now_ms)
{
    if (!c->on || picture != c->picture) { c->on = 1u; c->picture = picture; c->at = now_ms; }
    return now_ms - c->at < 700u;
}

static char *num(char *p, uint32_t v)
{
    char t[10];
    int n = 0;
    do t[n++] = (char)('0' + v % 10u); while (v /= 10u);
    while (n) *p++ = t[--n];
    return p;
}
static char *str(char *p, const char *s) { while (*s) *p++ = *s++; return p; }

char *af_json(char *p, const struct af_seen *s)
{
    p = str(p, ",\"af\":\"");
    p = str(p, s->state == AF_FOCUSED ? "ok" : s->state == AF_SEARCHES ? "search" : "");
    p = str(p, "\",\"boxes\":[");
    for (uint32_t i = 0; i < s->n && i < AF_BOXES_MAX; i++) {
        const struct af_box *b = &s->box[i];
        const uint32_t v[6] = { b->x, b->y, b->w, b->h, b->kind, b->state };
        for (uint32_t k = 0; k < 6u; k++) { p = str(p, k ? "," : i ? ",[" : "["); p = num(p, v[k]); }
        *p++ = ']';
    }
    p = str(p, "],\"af_raw\":[");
    p = num(p, s->still);
    *p++ = ',';
    p = num(p, s->movie);
    *p++ = ',';
    p = num(p, s->how);
    *p++ = ']';
    *p = 0;
    return p;
}
