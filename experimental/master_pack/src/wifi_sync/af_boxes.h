/* af_boxes.h - the camera's own autofocus frames, faces and eyes, for the monitor app. Read only: this file has no way to write to the camera core.
 *
 * Sony's camera core (av-cam, firmware 4.04) draws the green focus frames and the face frames itself. It keeps what it draws at
 * fixed places of its memory. Everything here was found by reading Sony's code and by running single functions of it on a
 * computer (dev/port/afboxes/test_af_boxes.py); no real camera has confirmed it yet. */
#ifndef AF_BOXES_H
#define AF_BOXES_H
#include <stdint.h>

enum { AF_AREA, AF_FACE, AF_EYE, AF_TRACK };          /* kind: focus area, face, eye, tracked object */
enum { AF_GREY, AF_FOCUSED, AF_SEARCHES };            /* state: only found, in focus, the camera tries and is not in focus */
struct af_box { uint16_t x, y, w, h; uint8_t kind, state; };      /* thousandths of the picture, from its upper left corner */

#define AF_BOXES_MAX 28u                              /* 17 green frames, 8 faces, 2 eyes, 1 tracked object */
#define AF_JSON  960u                                 /* room that af_json() needs at most */
struct af_seen {
    struct af_box box[AF_BOXES_MAX];
    uint32_t n;                                       /* boxes */
    uint32_t picture;                                 /* Sony's number of the picture the faces belong to */
    uint8_t  state;                                   /* AF_* of the whole camera */
    uint8_t  still, movie, how;                       /* Sony's own words: AfLockState, MovieAfLockState, AfFocusingState */
};
struct af_clock { uint32_t picture, at, on; };        /* zeroed at the start: are there new pictures at all? */

/* Copies n bytes of the core's memory at the core's address va to "to"; 0 = not possible. The platform gives it. It is only asked
 * for places inside AF_A and AF_B, and by af_known() for AF_CODE. */
typedef int (*af_read)(uint32_t va, void *to, uint32_t n);
#define AF_PA(va)    ((va) - 0x60000000u)             /* the core's address -> physical address */
#define AF_A         0x641dd000u                      /* what comes with every picture, the picture's place, the green list */
#define AF_A_BYTES   0xe000u
#define AF_B         0x645ff000u                      /* faces, eyes, tracked object */
#define AF_B_BYTES   0x1000u
#define AF_CODES     6u                               /* places of 32 bytes that af_known() compares */
extern const uint32_t af_code[AF_CODES][2] __attribute__((visibility("hidden")));      /* address, FNV-1a */

int   af_known(af_read rd);                           /* 1 = this is the camera core of 4.04 and its display driver runs */
int   af_look(af_read rd, struct af_seen *s);         /* 1 = s is filled in, 0 = nothing that can be trusted */
int   af_fresh(struct af_clock *c, uint32_t picture, uint32_t now_ms);      /* 0 = no new picture for a while: menu, playback, standby */
char *af_json(char *p, const struct af_seen *s);      /* ,"af":"ok","boxes":[[x,y,w,h,kind,state],...],"af_raw":[still,movie,how]   (ends with 0) */
#endif
