/* frame_geom.h - what Frame Lab draws and where, on Sony's 640 x 480 screen plane. Pure C, no calls: the mod and the
 * tests on the Mac compile the same file.
 *
 * fg_build() turns the settings and the state of the camera into a short list of bars. The list is drawn "underneath":
 * a later bar never covers an earlier one. So the order is numbers, their boxes, lines, the dark edges of the lines, and
 * last the dark outside. */
#ifndef FRAME_GEOM_H
#define FRAME_GEOM_H
#include <stdint.h>

/* The settings, in the order of the menu (build_frame_lab.py). */
enum { CFG_LENS, CFG_BASE, CFG_SHAPE, CFG_SHOW, CFG_TURN, CFG_GRID, CFG_COLOUR, CFG_STRENGTH, CFG_N };
enum { SHOW_OFF, SHOW_LINE, SHOW_DIM };                               /* from SHOW_DIM up the outside is darkened */
enum { GRID_OFF, GRID_GOLDEN, GRID_DIAGONALS, GRID_CROSS, GRID_FINE, GRID_SPIRAL };
enum { STRENGTH_THICK = 4 };

/* Where the picture is. The numbers are Sony's own: CmnViewFocus::getOutputType, table at viewUnified2 +0x74b330. */
enum { OUT_FINDER, OUT_MONITOR, OUT_HDMI, OUT_N };
enum { PIC_3_2 = 3, PIC_16_9 = 4, PIC_MOVIE = 6 };

typedef struct {
    uint8_t  cfg[CFG_N];
    uint8_t  out, pic;       /* OUT_*, PIC_* */
    uint8_t  crop;           /* 1 = the camera takes APS-C pictures */
    uint8_t  gate;           /* movie: Open Gate shows its 3:2 picture in the 3:2 window: 0 no, 1 centred, 2 at the top */
    uint16_t focal;          /* the lens, in 0.1 mm; 0 = it does not say */
    uint16_t zoom;           /* digital zoom in percent, 100 = none */
} fg_in;

enum { INK_TEXT, INK_BOX, INK_LINE, INK_EDGE, INK_DIM, INK_N };
typedef struct {
    int16_t x, y, w, h;      /* a bar in pixels; slanted: a line from (x, y) to (w, h), in 1/16 pixel */
    uint8_t ink, slanted;
} fg_bar;
#define FG_MAX 124                                                    /* room in the list */
#define FG_MOST 120                                                   /* what it is allowed to hold */

typedef struct { float x, y, w, h; } fg_rect;
typedef struct { int x0, y0, x1, y1; } fg_box;
typedef struct { fg_bar *bar; int n, t, frames; fg_box frame[6]; } fg_list;   /* t = thickness of a line; the lens frames */

static inline int fg_round(float v) { return (int)(v + 4096.5f) - 4096; }

static void fg_add(fg_list *l, int ink, int x, int y, int w, int h)
{
    if (w <= 0 || h <= 0 || l->n >= FG_MAX) return;
    l->bar[l->n++] = (fg_bar){ (int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h, (uint8_t)ink, 0 };
}

static void fg_slant(fg_list *l, float x0, float y0, float x1, float y1)
{
    if (l->n >= FG_MAX) return;
    l->bar[l->n++] = (fg_bar){ (int16_t)fg_round(x0 * 16.f), (int16_t)fg_round(y0 * 16.f),
                               (int16_t)fg_round(x1 * 16.f), (int16_t)fg_round(y1 * 16.f), INK_LINE, 1 };
}

static fg_box fg_pixels(fg_rect r)
{
    return (fg_box){ fg_round(r.x), fg_round(r.y), fg_round(r.x + r.w), fg_round(r.y + r.h) };
}

/* The picture on the screen; 0 = a mode this file does not know: nothing is drawn. */
static int fg_picture(const fg_in *in, fg_rect *r, float *aspect)
{
    static const int16_t WINDOW[OUT_N][2][4] = {                      /* 3:2, 16:9 */
        { { 0, 26, 640, 428 }, { 0, 60, 640, 360 } },
        { { 0, 0, 640, 428 }, { 0, 60, 640, 360 } },
        { { 50, 0, 540, 480 }, { 0, 0, 640, 480 } },
    };
    int out = in->out, wide = in->pic != PIC_3_2;
    if (out >= OUT_N || (wide && in->pic != PIC_16_9 && in->pic != PIC_MOVIE)) return 0;
    if (in->pic == PIC_MOVIE && in->gate && out != OUT_HDMI) {
        out = in->gate == 1 ? OUT_FINDER : OUT_MONITOR;
        wide = 0;
    }
    const int16_t *w = WINDOW[out][wide];
    *r = (fg_rect){ w[0], w[1], w[2], w[3] };
    *aspect = wide ? 16.f / 9.f : 1.5f;
    return 1;
}

/* ---------------- numbers beside the lens lines: strokes, so a digit costs only 1 to 5 bars ---------------- */

#define GLYPH_W    8
#define GLYPH_H    14
#define GLYPH_STEP 11
#define NARROW     5                                                  /* the step after a "1" */
#define PAD        2                                                  /* the box around a name */

static int fg_text_width(const char *s)
{
    int w = GLYPH_W - GLYPH_STEP;
    for (; *s; s++) w += *s == '1' ? NARROW : GLYPH_STEP;
    return w;
}

static void fg_text(fg_list *l, int x, int y, const char *s)
{
    /* bits: 0 top, 1 middle, 2 bottom, 3 left upper, 4 left lower, 5 right upper, 6 right lower */
    static const uint8_t DIGIT[10] = { 0x7d, 0, 0x37, 0x67, 0x6a, 0x4f, 0x5f, 0x61, 0x7f, 0x6f };
    for (; *s; s++) {
        if (*s == '1') {
            fg_add(l, INK_TEXT, x, y, 2, GLYPH_H);
            x += NARROW;
            continue;
        }
        int g = *s >= '0' && *s <= '9' ? DIGIT[*s - '0'] : *s == 'A' ? 0x7b : *s == 'P' ? 0x3b : *s == 'S' ? 0x4f : *s == 'C' ? 0x1d : 0x02;
        int left = g >> 3 & 3, right = g >> 5 & 3;                    /* 1 upper, 2 lower, 3 both */
        if (left) fg_add(l, INK_TEXT, x, left == 2 ? y + 6 : y, 2, left == 3 ? GLYPH_H : 8);
        if (right) fg_add(l, INK_TEXT, x + GLYPH_W - 2, right == 2 ? y + 6 : y, 2, right == 3 ? GLYPH_H : 8);
        for (int i = 0; i < 3; i++) {                                 /* as wide as the uprights beside it leave room */
            static const uint8_t BESIDE[3] = { 1, 3, 2 };
            int a = left & BESIDE[i] ? 2 : 0, b = right & BESIDE[i] ? GLYPH_W - 2 : GLYPH_W;
            if (g >> i & 1) fg_add(l, INK_TEXT, x + a, y + 6 * i, b - a, 2);
        }
        x += GLYPH_STEP;
    }
}

/* ---------------- lens lines ---------------- */

typedef struct { fg_box line; const char *name; } fg_lens;

static int fg_meet(const fg_box *a, const fg_box *b)
{
    return a->x0 < b->x1 && b->x0 < a->x1 && a->y0 < b->y1 && b->y0 < a->y1;
}

/* Does a label touch the line of a frame (that is, neither inside nor outside)? */
static int fg_on_line(const fg_box *label, const fg_box *f)
{
    return fg_meet(label, f) && !(label->x0 >= f->x0 + 2 && label->x1 <= f->x1 - 2 && label->y0 >= f->y0 + 2 && label->y1 <= f->y1 - 2);
}

/* The best place for the name of frame i: at one of its corners, just outside, inside or beside it, else a little further
 * away. "APS-C" goes to the top, numbers to the bottom, and neighbours start on opposite sides. Where frames are too close
 * together a line may run behind a name, but no name covers another. */
static fg_box fg_place(const fg_lens *lens, int n, int i, const fg_box *taken, const fg_box *pic)
{
    const fg_box *f = &lens[i].line;
    int w = fg_text_width(lens[i].name) + 2 * PAD, h = GLYPH_H + 2 * PAD, best = 99, first = (i & 1 ? 3 : 0) | (lens[i].name[0] == 'A' ? 4 : 0);
    fg_box place = { 0, 0, 0, 0 };
    for (int k = 0; k < 32 && best; k++) {
        int c = k ^ first, right = c & 1, inside = c & 2, top = c & 4, beside = c & 8, away = c & 16 ? 6 : 0, cost;
        fg_box b;
        if (beside) {
            b.x0 = right ? f->x1 + 1 + away : f->x0 - 1 - away - w;
            b.y0 = top ? f->y0 : f->y1 - h;
        } else {
            int in = inside ? 2 + away : 0, out = inside ? -h - in : 1 + away;
            b.x0 = right ? f->x1 - in - w : f->x0 + in;
            b.y0 = top ? f->y0 - out - h : f->y1 + out;
        }
        b.x1 = b.x0 + w;
        b.y1 = b.y0 + h;
        cost = b.x0 >= pic->x0 && b.x1 <= pic->x1 && b.y0 >= pic->y0 && b.y1 <= pic->y1 ? 0 : 50;
        for (int j = 0; j < n; j++) cost += fg_on_line(&b, &lens[j].line);
        for (int j = 0; j < i; j++) cost += 10 * fg_meet(&b, &taken[j]);
        if (cost < best) {
            best = cost;
            place = b;
        }
    }
    return place;
}

static fg_box fg_scaled(fg_rect p, float s)
{
    return fg_pixels((fg_rect){ p.x + p.w * (1.f - s) / 2.f, p.y + p.h * (1.f - s) / 2.f, p.w * s, p.h * s });
}

static void fg_lens_lines(fg_list *l, const fg_in *in, fg_rect p)
{
    static const struct { uint8_t mm; char name[4]; } LENS[5] = { { 35, "35" }, { 50, "50" }, { 75, "75" }, { 85, "85" }, { 135, "135" } };
    static const uint8_t PICK[6] = { 0, 0x0b, 0x1a, 0x1f, 0x20, 0x3f };   /* CFG_LENS: which of them; bit 5 = APS-C */
    static const uint8_t BASE[6] = { 20, 24, 28, 35, 50, 85 };            /* CFG_BASE */
    const float APS_C = 3936.f / 6000.f;                                  /* the width of an APS-C picture / a full one */
    int pick = PICK[in->cfg[CFG_LENS] % 6u], n = 0;
    float f = (in->focal ? in->focal / 10.f : (float)BASE[in->cfg[CFG_BASE] % 6u]) * in->zoom / 100.f;
    fg_box pic = fg_pixels(p), label[6];
    fg_lens lens[6];
    for (int i = 0; i < 5; i++)
        if (pick >> i & 1 && f < LENS[i].mm * 0.985f && f > LENS[i].mm * 0.05f)
            lens[n++] = (fg_lens){ fg_scaled(p, f / LENS[i].mm), LENS[i].name };
    if (pick & 0x20 && in->pic != PIC_MOVIE && !in->crop && in->zoom == 100) lens[n++] = (fg_lens){ fg_scaled(p, APS_C), "APS-C" };
    for (int i = 0; i < n; i++) {
        label[i] = fg_place(lens, n, i, label, &pic);
        fg_text(l, label[i].x0 + PAD, label[i].y0 + PAD, lens[i].name);
    }
    for (int i = 0; i < n; i++) fg_add(l, INK_BOX, label[i].x0, label[i].y0, label[i].x1 - label[i].x0, label[i].y1 - label[i].y0);
    for (int i = 0, t = l->t; i < n; i++) {
        fg_box b = l->frame[l->frames++] = lens[i].line;
        fg_add(l, INK_LINE, b.x0, b.y0, b.x1 - b.x0, t);
        fg_add(l, INK_LINE, b.x0, b.y1 - t, b.x1 - b.x0, t);
        fg_add(l, INK_LINE, b.x0, b.y0 + t, t, b.y1 - b.y0 - 2 * t);
        fg_add(l, INK_LINE, b.x1 - t, b.y0 + t, t, b.y1 - b.y0 - 2 * t);
    }
}

/* ---------------- picture shape ---------------- */

/* Width / height of the chosen shape. A quarter turn swaps the two. */
static float fg_shape_aspect(const fg_in *in)
{
    static const float SHAPE[6] = { 1.f, 4.f / 5.f, 5.f / 7.f, 16.f / 9.f, 2.39f, 9.f / 16.f };
    float a = SHAPE[in->cfg[CFG_SHAPE] % 6u];
    return in->cfg[CFG_TURN] & 1u ? 1.f / a : a;
}

/* The largest centred part of a picture (width / height = from) that has another shape. */
static fg_rect fg_crop(fg_rect p, float from, float to)
{
    float w = to < from ? p.w * to / from : p.w, h = to > from ? p.h * from / to : p.h;
    return (fg_rect){ p.x + (p.w - w) / 2.f, p.y + (p.h - h) / 2.f, w, h };
}

/* The two lines just outside the shape, their edges beside them, or the two dark parts. */
static void fg_outside(fg_list *l, int ink, fg_box pic, fg_box c)
{
    int side = c.x0 > pic.x0, before = side ? c.x0 - pic.x0 : c.y0 - pic.y0, after = side ? pic.x1 - c.x1 : pic.y1 - c.y1;
    if (ink == INK_EDGE) {
        if (before <= l->t) return;
        if (side) c.x0 -= l->t, c.x1 += l->t; else c.y0 -= l->t, c.y1 += l->t;
        before = after = 1;
    }
    if (ink == INK_LINE && before > l->t) before = after = l->t;
    if (side) {
        fg_add(l, ink, c.x0 - before, c.y0, before, c.y1 - c.y0);
        fg_add(l, ink, c.x1, c.y0, after, c.y1 - c.y0);
    } else {
        fg_add(l, ink, c.x0, c.y0 - before, c.x1 - c.x0, before);
        fg_add(l, ink, c.x0, c.y1, c.x1 - c.x0, after);
    }
}

/* ---------------- grids ---------------- */

static void fg_upright(fg_list *l, fg_rect p, float k)
{
    fg_box b = fg_pixels(p);
    fg_add(l, INK_LINE, fg_round(p.x + p.w * k - l->t / 2.f), b.y0, l->t, b.y1 - b.y0);
}

static void fg_level(fg_list *l, fg_rect p, float k)
{
    fg_box b = fg_pixels(p);
    fg_add(l, INK_LINE, b.x0, fg_round(p.y + p.h * k - l->t / 2.f), b.x1 - b.x0, l->t);
}

/* The golden spiral: quarter circles in ever smaller squares, stretched to the picture. It ends at the lower right; each
 * turn takes that end to the next corner, clockwise. In an upright shape width and height change places. On a screen full
 * of lens lines it is made of fewer, longer pieces: every bar costs the camera about 0.14 ms. */
static void fg_spiral(fg_list *l, fg_rect p, int turn, int upright)
{
    static const struct { uint8_t steps; float c, s; } ARC[2][6] = {  /* cosine and sine of one step */
        { { 12, 0.99144486f, 0.13052619f }, { 9, 0.98480775f, 0.17364818f }, { 7, 0.97492791f, 0.22252093f },
          { 5, 0.95105652f, 0.30901699f }, { 4, 0.92387953f, 0.38268343f }, { 3, 0.86602540f, 0.5f } },
        { { 8, 0.98078528f, 0.19509032f }, { 6, 0.96592583f, 0.25881905f }, { 5, 0.95105652f, 0.30901699f },
          { 3, 0.86602540f, 0.5f }, { 2, 0.70710678f, 0.70710678f }, { 0, 1.f, 0.f } },
    };
    const int full = l->n + 40 + 2 > FG_MOST;                         /* 40 pieces, and room for the dark outside */
    const float PHI = 1.6180340f;
    float x0 = 0.f, y0 = 0.f, x1 = PHI, y1 = 1.f, px = 0.f, py = 0.f; /* what is left of the golden rectangle */
    for (int k = 0; k < 6; k++) {
        float a = k & 1 ? x1 - x0 : y1 - y0, cx, cy, c = 1.f, s = 0.f;
        switch (k & 3) {                                              /* cut off a square; the centre is its inner corner */
        case 0: x0 += a; cx = x0; cy = y1; break;
        case 1: y0 += a; cx = x0; cy = y0; break;
        case 2: x1 -= a; cx = x1; cy = y0; break;
        default: y1 -= a; cx = x1; cy = y1; break;
        }
        for (int i = 0; i <= ARC[full][k].steps; i++) {
            const float dx[4] = { -c, s, c, -s }, dy[4] = { -s, -c, s, c };
            float u = (cx + a * dx[k & 3]) / PHI, v = cy + a * dy[k & 3], next = c * ARC[full][k].c - s * ARC[full][k].s;
            if (upright) { float keep = u; u = v; v = keep; }
            if (turn == 1 || turn == 2) u = 1.f - u;
            if (turn >= 2) v = 1.f - v;
            u = p.x + p.w * u;
            v = p.y + p.h * v;
            if (i) fg_slant(l, px, py, u, v);
            px = u;
            py = v;
            s = s * ARC[full][k].c + c * ARC[full][k].s;
            c = next;
        }
    }
}

static void fg_grid(fg_list *l, const fg_in *in, fg_rect p, int upright)
{
    int across = upright ? 4 : 6, down = upright ? 6 : 4;
    switch (in->cfg[CFG_GRID]) {
    case GRID_GOLDEN:
        fg_upright(l, p, 0.381966f);
        fg_upright(l, p, 0.618034f);
        fg_level(l, p, 0.381966f);
        fg_level(l, p, 0.618034f);
        break;
    case GRID_DIAGONALS:
        fg_slant(l, p.x, p.y, p.x + p.w, p.y + p.h);
        fg_slant(l, p.x, p.y + p.h, p.x + p.w, p.y);
        break;
    case GRID_CROSS:
        fg_upright(l, p, 0.5f);
        fg_level(l, p, 0.5f);
        break;
    case GRID_FINE:
        for (int i = 1; i < across; i++) fg_upright(l, p, (float)i / (float)across);
        for (int i = 1; i < down; i++) fg_level(l, p, (float)i / (float)down);
        break;
    case GRID_SPIRAL:
        fg_spiral(l, p, in->cfg[CFG_TURN] & 3, upright);
        break;
    default:
        break;
    }
}

/* ---------------- edges ---------------- */

/* White lines vanish on a bright picture, so each gets a dark neighbour of one pixel (a black line gets a white one): outside of a
 * frame, to the right of or below a line of a grid, on both sides of a slanted line. A frame or a grid gets all of its edges or
 * none, and only while the list stays within `most`. from .. to = the lines of the grid. */
static void fg_edges(fg_list *l, int from, int to, int most, int shape, fg_box pic, fg_box crop)
{
    for (int i = 0; i < l->frames && l->n + 4 <= most; i++) {
        fg_box b = l->frame[i];
        fg_add(l, INK_EDGE, b.x0 - 1, b.y0 - 1, b.x1 - b.x0 + 2, 1);
        fg_add(l, INK_EDGE, b.x0 - 1, b.y1, b.x1 - b.x0 + 2, 1);
        fg_add(l, INK_EDGE, b.x0 - 1, b.y0, 1, b.y1 - b.y0);
        fg_add(l, INK_EDGE, b.x1, b.y0, 1, b.y1 - b.y0);
    }
    if (shape && l->n + 2 <= most) fg_outside(l, INK_EDGE, pic, crop);
    if (l->n + to - from > most) return;
    for (int i = from; i < to; i++) {
        fg_bar b = l->bar[i];
        if (b.slanted) {                                              /* the same line once more, drawn 2 pixels wider */
            b.ink = INK_EDGE;
            l->bar[l->n++] = b;
        } else if (b.w == l->t) fg_add(l, INK_EDGE, b.x + b.w, b.y, 1, b.h);
        else fg_add(l, INK_EDGE, b.x, b.y + b.h, b.w, 1);
    }
}

/* Fills bar[FG_MAX] and returns the number of bars. The grid belongs to the picture shape when there is one. In movie mode
 * there is none: Cinema HUD has the shapes for video. */
static int fg_build(const fg_in *in, fg_bar *bar)
{
    fg_list l;
    fg_rect pic, frame;
    float aspect;
    l.bar = bar;
    l.n = l.frames = 0;
    l.t = in->cfg[CFG_STRENGTH] == STRENGTH_THICK ? 2 : 1;
    if (!fg_picture(in, &pic, &aspect)) return 0;
    int shape = in->cfg[CFG_SHOW] != SHOW_OFF && in->pic != PIC_MOVIE;
    frame = shape ? fg_crop(pic, aspect, fg_shape_aspect(in)) : pic;
    fg_lens_lines(&l, in, pic);
    if (shape) fg_outside(&l, INK_LINE, fg_pixels(pic), fg_pixels(frame));
    int grid = l.n, dark = shape && in->cfg[CFG_SHOW] >= SHOW_DIM;
    fg_grid(&l, in, frame, shape && fg_shape_aspect(in) < 1.f);
    fg_edges(&l, grid, l.n, dark ? FG_MOST - 2 : FG_MOST, shape, fg_pixels(pic), fg_pixels(frame));
    if (dark) fg_outside(&l, INK_DIM, fg_pixels(pic), fg_pixels(frame));
    return l.n;
}
#endif
