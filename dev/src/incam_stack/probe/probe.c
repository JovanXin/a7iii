/* probe.c - test tool for the virtual camera only (never part of a pack for the real camera).
 * While ON, one thread runs the command lines it finds in /tmp_bt/pc.cmd and logs to /tmp_bt/pc.log:
 *   c MSG s|a|n [PID=tVAL]...   camera command: s = wait for the answer, a = do not wait, n = do not wait, no running number
 *                               t = i int, u unsigned, b bool, c 8 bits signed; everything in hex
 *   z MSG [PID=tVAL]...         Sony's internal message 0x3130/MSG, wrapped into 0x3130/0xa04b as Sony's own sequences do
 *   w MS(dec)                   wait
 *   i FEATURE                   which condition switches this feature off (0 = none)
 *   x|y OFFSET [ARG]...         call the function at libObj / viewUnified2 + OFFSET (bit 0 = Thumb)
 *   b|d OFFSET BYTE             write one byte at libObj / viewUnified2 + OFFSET
 *   g|h OFFSET COUNT            print COUNT words at libObj / viewUnified2 + OFFSET
 *   m ADDRESS COUNT             print COUNT words of this process */
#include <stdint.h>
#include "../../cinema_common/cinema_sys.h"
#define LOG "/tmp_bt/pc.log"
#define CMD "/tmp_bt/pc.cmd"
enum { A_OBJ_HANDLE, A_MSG_CTOR, A_MSG_CTOR0, A_MSG_DTOR, A_MSG_ADD, A_MSG_RELAY, A_PINT_CTOR, A_PINT_DTOR, A_PUINT_CTOR, A_PUINT_DTOR,
       A_PBOOL_CTOR, A_PBOOL_DTOR, A_SEND_SYNC, A_SEND_ASYNC, A_PTHREAD_CREATE, A_PTHREAD_DETACH, A_INH_INFO, A_MSG_GET, A_MSG_GET_T,
       A_BOOL_GET, A_ARRAY_GET, A_OBJ_BASE, A_VU_BASE, A_MSG_ADDP, A_PCHAR_CTOR, A_PCHAR_DTOR };
extern const uint32_t pb_api[] __attribute__((visibility("hidden")));
extern uint8_t __smod_bss[] __attribute__((visibility("hidden")));
struct st { uint32_t on, worker, relay; char b[2048]; };
#define S ((volatile struct st *)(uintptr_t)__smod_bss)

static void put(const char *p, int n)
{
    int fd = (int)cs_sc3(CS_NR_OPEN, (long)LOG, CS_O_LOGAPPEND, 0644);
    if (fd < 0) return;
    cs_sc3(CS_NR_WRITE, fd, (long)p, n);
    cs_sc3(CS_NR_CLOSE, fd, 0, 0);
}
static uint32_t hexv(const char **p)
{
    int n;
    while (**p == ' ') (*p)++;
    uint32_t v = cs_parse_hex(*p, &n);
    *p += n;
    return v;
}

static int command(uint32_t msg, char how, const char *p)
{
    typedef void (*c2)(void *, uint32_t, uint32_t); typedef void (*c1)(void *, uint32_t); typedef void (*f1)(void *);
    typedef void (*add)(void *, uint32_t, const void *);
    uint32_t cmd[4], reply[4], par[4], wrap[4];
    void *obj = ((void *(*)(uint32_t))(uintptr_t)pb_api[A_OBJ_HANDLE])(8u);
    if (!obj) return -1;
    ((c2)(uintptr_t)pb_api[A_MSG_CTOR])(cmd, how == 'z' ? 0x3130u : 0x3100u, msg);
    if (how == 's') ((f1)(uintptr_t)pb_api[A_MSG_CTOR0])(reply);
    if (how != 'n' && how != 'z') {
        ((c1)(uintptr_t)pb_api[A_PUINT_CTOR])(par, ++S->relay);
        ((add)(uintptr_t)pb_api[A_MSG_RELAY])(cmd, 1u, par);
        ((f1)(uintptr_t)pb_api[A_PUINT_DTOR])(par);
    }
    for (;;) {
        while (*p == ' ') p++;
        if (!*p) break;
        uint32_t id = hexv(&p);
        if (*p++ != '=') break;
        char t = *p++;
        uint32_t v = hexv(&p);
        int k = t == 'u' ? A_PUINT_CTOR : t == 'b' ? A_PBOOL_CTOR : t == 'c' ? A_PCHAR_CTOR : A_PINT_CTOR;
        if (t == 'c') v = (uint32_t)(int32_t)(int8_t)v;
        ((c1)(uintptr_t)pb_api[k])(par, v);
        ((add)(uintptr_t)pb_api[A_MSG_ADD])(cmd, id, par);
        ((f1)(uintptr_t)pb_api[k + 1])(par);
    }
    if (how == 'z') {
        ((c2)(uintptr_t)pb_api[A_MSG_CTOR])(wrap, 0x3130u, 0xa04bu);
        ((add)(uintptr_t)pb_api[A_MSG_ADDP])(wrap, 0xc03fu, cmd);
        int r = ((int (*)(void *, void *))(uintptr_t)pb_api[A_SEND_ASYNC])(obj, wrap);
        ((f1)(uintptr_t)pb_api[A_MSG_DTOR])(wrap);
        ((f1)(uintptr_t)pb_api[A_MSG_DTOR])(cmd);
        return r;
    }
    int rc = how == 's' ? ((int (*)(void *, void *, void *))(uintptr_t)pb_api[A_SEND_SYNC])(obj, cmd, reply)
                        : ((int (*)(void *, void *))(uintptr_t)pb_api[A_SEND_ASYNC])(obj, cmd);
    if (how == 's') ((f1)(uintptr_t)pb_api[A_MSG_DTOR])(reply);
    ((f1)(uintptr_t)pb_api[A_MSG_DTOR])(cmd);
    return rc;
}

static uint32_t blocked_by(uint32_t feature)
{
    uint32_t msg[4], cond = 0u;
    ((void (*)(void *))(uintptr_t)pb_api[A_MSG_CTOR0])(msg);
    ((void (*)(uint32_t, void *, uint32_t))(uintptr_t)pb_api[A_INH_INFO])(feature, msg, 1u);
    const void *p = ((const void *(*)(const void *, uint32_t))(uintptr_t)pb_api[A_MSG_GET])(msg, 0x1000u);
    if (p && (((uint32_t (*)(const void *))(uintptr_t)pb_api[A_BOOL_GET])(p) & 0xffu)) {
        cond = ~0u;
        p = ((const void *(*)(const void *, uint32_t, uint32_t))(uintptr_t)pb_api[A_MSG_GET_T])(msg, 0x1001u, 0x26u);
        const uint32_t *w = p ? ((const uint32_t *(*)(const void *))(uintptr_t)pb_api[A_ARRAY_GET])(p) : (const uint32_t *)0;
        for (int i = 0; w && i < 193; i++) {
            uint32_t v = i ? w[i] : w[i] & ~1u;
            for (uint32_t b = 0u; v && b < 32u; b++) if ((v >> b) & 1u) { cond = (uint32_t)i * 32u + b; cs_log(LOG, " cond", cond); }
        }
    }
    ((void (*)(void *))(uintptr_t)pb_api[A_MSG_DTOR])(msg);
    return cond;
}

static void line(const char *l)
{
    char k = l[0];
    const char *p = l + 1;
    int n = 0;
    while (l[n]) n++;
    put("> ", 2); put(l, n); put("\n", 1);
    uint32_t a = hexv(&p);
    if (k == 'c') { while (*p == ' ') p++; char how = *p++; cs_log(LOG, "rc", (uint32_t)command(a, how, p)); }
    else if (k == 'z') cs_log(LOG, "rc", (uint32_t)command(a, 'z', p));
    else if (k == 'w') { uint32_t ms = 0; for (p = l + 1; *p; p++) if (*p >= '0' && *p <= '9') ms = ms * 10u + (uint32_t)(*p - '0'); cs_sleep_ms((long)ms); }
    else if (k == 'i') cs_log(LOG, "blocked", blocked_by(a));
    else if (k == 'x' || k == 'y') {
        uint32_t v[4] = { 0, 0, 0, 0 };
        for (int i = 0; i < 4 && *p; i++) v[i] = hexv(&p);
        cs_log(LOG, "ret", ((uint32_t (*)(uint32_t, uint32_t, uint32_t, uint32_t))(uintptr_t)(pb_api[k == 'x' ? A_OBJ_BASE : A_VU_BASE] + a))(v[0], v[1], v[2], v[3]));
    } else if (k == 'b' || k == 'd') *(volatile uint8_t *)(uintptr_t)(pb_api[k == 'b' ? A_OBJ_BASE : A_VU_BASE] + a) = (uint8_t)hexv(&p);
    else if (k == 'g' || k == 'h' || k == 'm') {
        const volatile uint32_t *q = (const volatile uint32_t *)(uintptr_t)((k == 'g' ? pb_api[A_OBJ_BASE] : k == 'h' ? pb_api[A_VU_BASE] : 0u) + a);
        for (uint32_t c = hexv(&p); c; c--, q++) cs_log(LOG, " ", *q);
    }
}

static void *worker(void *arg)
{
    char *b = (char *)S->b;
    (void)arg;
    cs_log(LOG, "thread", (uint32_t)(uintptr_t)b);
    while (S->on) {
        int fd = (int)cs_sc3(CS_NR_OPEN, (long)CMD, 0, 0);
        if (fd < 0) { cs_sleep_ms(50); continue; }
        int n = (int)cs_sc3(CS_NR_READ, fd, (long)b, sizeof(S->b) - 1);
        cs_sc3(CS_NR_CLOSE, fd, 0, 0);
        cs_sc3(10 /* unlink */, (long)CMD, 0, 0);
        if (n <= 0) continue;
        b[n] = 0;
        for (int i = 0, s = 0; i <= n && S->on; i++)
            if (b[i] == '\n' || !b[i]) { b[i] = 0; if (b[s]) line(b + s); s = i + 1; }
        put("done\n", 5);
    }
    cs_log(LOG, "thread_end", 0);
    S->worker = 0u;
    return (void *)0;
}

__attribute__((used)) void pb_on(int on)
{
    (void)on;
    if (S->worker) return;
    S->relay = 0x5b000000u;
    S->on = S->worker = 1u;
    uint32_t tid = 0;
    int rc = ((int (*)(uint32_t *, void *, void *(*)(void *), void *))(uintptr_t)pb_api[A_PTHREAD_CREATE])(&tid, (void *)0, worker, (void *)0);
    cs_log(LOG, "on", (uint32_t)rc);
    if (rc) { S->on = S->worker = 0u; return; }
    ((int (*)(uint32_t))(uintptr_t)pb_api[A_PTHREAD_DETACH])(tid);
}
__attribute__((used)) void pb_off(int on)
{
    (void)on;
    S->on = 0u;
    for (int i = 0; i < 200 && S->worker; i++) cs_sleep_ms(10);
}
