/* SPDX-License-Identifier: GPL-3.0-only */
/* Marker Button, a button that sets a marker in the clip while you film. SMOD v2, Sony A7 III (ILCE-7M3), firmware 4.04.
 *
 * One of the four custom buttons (Sony's own function set to "Not set"): a short press sets a marker, holding it for 0.6 s
 * marks a good take. The time counts from the start of the recording to the moment the button went down. When the recording
 * is over, the markers go to the card as a small text file, MARKERS/C0003.TXT for the clip C0003.MP4. The clip itself is not
 * touched. On the Mac, markers.py turns the files into markers for DaVinci Resolve.
 *
 * No hooks: everything runs in the mod's own thread (cinema_common/lab_kit.h). Nothing is read from or written to the card
 * while a recording is running, except when the next one starts within the first two seconds: then the file is written at once.
 */
#define KIT_NAME  "Marker Button"
#define KIT_TAG   "MARKER"
#define KIT_LOG   "/tmp_bt/mods/marker_button.log"
#define KIT_PLACE 4u

enum { CFG_BUTTON, CFG_EARLIER, CFG_SHOW };
#define MOST    99u                    /* markers in one clip */
#define WAIT_MS 1500u                  /* Sony finishes the clip first (Motion Log waits as long; proven on the real camera) */

struct my {
    unsigned key[3];                   /* struct press */
    unsigned rec, t0;                  /* a recording is running, and since when */
    unsigned stop_ms, length;          /* over: when, and how long it was (ms); length 0 = nothing to do */
    unsigned known;                    /* date and time of the newest clip before this recording */
    unsigned looked, asked, n;         /* the cards were looked at; the button was checked; markers so far */
    unsigned at[MOST];                 /* ms from the start, bit 31 = a good take */
};
#include "../cinema_common/lab_kit.h"
#define GOOD 0x80000000u

static uint32_t kit_begin(void) { return 0u; }
static uint32_t kit_ui(uint32_t w, uint32_t a) { (void)w; (void)a; return 1u; }

static int kit_hello(void)
{
    uint32_t c = S->cfg[CFG_BUTTON] & 3u, who = claim_button(c);
    M->asked = 0u;
    if (who) (void)button_ok(c);                                       /* says whose it is */
    else say(NOTE_MS, button_name(c), " SETS ONE WHILE YOU FILM");
    return 1;
}

static void told(uint32_t ms, uint32_t good)                           /* "3 AT 1:15" */
{
    char t[KIT_TEXT];
    if (S->cfg[CFG_SHOW]) say(SHOW_MS, (t_clock(t, t_add(t, t_num(t, 0u, M->n), " AT "), ms / 1000u), t), good ? " GOOD TAKE" : (const char *)0);
}

static uint32_t t_sec(char *t, uint32_t k, uint32_t most, uint32_t ms)       /* 12480 -> 12.48 */
{
    char d[16];
    uint32_t n = t_num(d, 0u, ms / 1000u), h = ms % 1000u / 10u;
    n = t_add(d, n, h < 10u ? ".0" : ".");
    (void)t_num(d, n, h);
    for (n = 0u; d[n] && k < most; n++) t[k++] = d[n];
    return k;
}
static uint32_t t_put(char *t, uint32_t k, uint32_t most, const char *a) { while (*a && k < most) t[k++] = *a++; return k; }

/* The file for the recording that just ended; again = the next one is running already. */
static void save(uint32_t again)
{
    volatile struct my *m = M;
    char letter[2], name[12], num[12], card = 0, *t = (char *)(uintptr_t)(S->mem + SEARCH_BYTES);
    uint32_t most = 4096u - SEARCH_BYTES, k, when;
    cards(letter);
    when = find_clip(name, &card, letter, again ? m->known : 0u);
    if (!when || when == m->known) {                                   /* no new MP4 (AVCHD?): the time since the camera was switched on */
        uint32_t s = cs_now_ms() / 1000u % 1000000u;
        name[0] = 'T';
        for (int i = 6; i > 0; i--) { name[i] = (char)('0' + s % 10u); s /= 10u; }
        name[7] = 0;
        if (!card) card = letter[0] ? letter[0] : letter[1];
    } else m->known = when;
    if (!m->n) return;                                                 /* only looked which clip was the last */
    k = t_put(t, 0u, most, "A7 MARKERS 1\nCLIP ");
    k = t_put(t, k, most, name);
    k = t_put(t, k, most, "\nLENGTH ");
    k = t_sec(t, k, most, m->length);
    k = t_put(t, k, most, "\n");
    for (uint32_t i = 0u; i < m->n; i++) {
        (void)t_num(num, 0u, i + 1u);
        k = t_put(t, k, most, num);
        k = t_put(t, k, most, " ");
        k = t_sec(t, k, most, m->at[i] & ~GOOD);
        k = t_put(t, k, most, m->at[i] & GOOD ? " GOOD\n" : " MARK\n");
    }
    int ok = card && save_text(card, "MARKERS", name, t, k);
    note_down(ok ? "mb_saved" : "mb_not_saved", m->n);
    (void)t_num(num, 0u, m->n);
    if (!ok) say(NOTE_MS, "NOT SAVED: ", card ? "CHECK THE CARD" : "NO CARD");
    else if (S->cfg[CFG_SHOW]) {
        char line[KIT_TEXT];
        (void)t_add(line, t_add(line, t_add(line, 0u, m->n == 1u ? "" : "ALL "), num), " SAVED FOR ");
        say(NOTE_MS, line, name);
    }
}

static void kit_step(uint32_t now)
{
    static const uint16_t EARLIER[4] = { 0u, 2000u, 5000u, 10000u };
    volatile struct my *m = M;
    uint32_t c = S->cfg[CFG_BUTTON] & 3u, rec = (uint32_t)recording(), p;
    if (!m->looked && !rec) {                                          /* once after ON: which clip is the newest now? */
        char letter[2], name[12], card = 0;
        m->looked = 1u;
        cards(letter);
        m->known = find_clip(name, &card, letter, 0u);
    }
    if (m->length && (rec || now - m->stop_ms >= WAIT_MS)) { save(rec); m->length = 0u; }
    if (rec && !m->rec) { m->t0 = now; m->n = 0u; }
    if (!rec && m->rec) { m->stop_ms = now; m->length = (now - m->t0) | 1u; }
    m->rec = rec;
    /* Sony's own function of the button counts per mode: look once, in movie mode */
    if (!m->asked && !rec && !S->hello && !S->msg_end && in_movie() && front() && !finger()) m->asked = button_ok(c) >= 0;
    p = pressed((volatile struct press *)m->key, button_bits(c), now, (int)rec);
    if (!p) return;
    if (!rec && !(m->length && (int32_t)(m->stop_ms - m->key[1]) >= 0)) {         /* went down before the end: still a marker of that clip */
        if (in_movie()) say(SHOW_MS, "ONLY WHILE RECORDING", (const char *)0);
        return;
    }
    if (m->n >= MOST) { say(SHOW_MS, "99 IS THE LIMIT", (const char *)0); return; }
    uint32_t ms = m->key[1] - m->t0, e = EARLIER[S->cfg[CFG_EARLIER] & 3u];
    if ((int32_t)ms < 0) ms = 0u;                                      /* went down just before the recording began */
    ms = ms > e ? ms - e : 0u;
    m->at[m->n] = ms | (p == 2u ? GOOD : 0u);
    m->n++;
    told(ms, p == 2u);
}

static void kit_end(void) { }
