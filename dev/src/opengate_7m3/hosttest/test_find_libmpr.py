"""find_libmpr() of opengate_7m3.c, compiled for this computer: whole code part, split by another mod's hook, gaps, wrong files, any read size."""
import re, pathlib, subprocess, tempfile, sys
S = (pathlib.Path(__file__).parents[1] / 'opengate_7m3.c').read_text(); cut = lambda a, b: S[S.index(a):S.index(b, S.index(a))]
body = cut('static uintptr_t parse_hex', '/* FNV-1a over identity window')
C = '''#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define OG_MPR_TEXT_LEN 0x00bca000u
static const char *T; static long P, STEP;
static long sc3(int n, long a, long b, long c) { if (n == 5) { P = 0; return 3; } if (n == 6) return 0; long l = (long)strlen(T) - P; if (l > c) l = c; if (l > STEP) l = STEP; memcpy((void *)b, T + P, l); P += l; return l; }
''' + body + '''
int main(int n, char **a) { static char t[65536]; t[fread(t, 1, 65535, stdin)] = 0; T = t; STEP = 1; unsigned long r = 0, f = 1; for (STEP = 1; STEP < 1500; STEP += STEP < 40 ? 1 : 97) { unsigned long x = find_libmpr(); if (f) r = x, f = 0; if (x != r) { puts("unstable"); return 1; } } printf("%lx\\n", r); return 0; }'''
B = 0x075ef000; Z = 0xbca000; n = '/usr/lib/libmpr.so'
ln = lambda lo, hi, p, off, f=n: f'{lo:08x}-{hi:08x} {p} {off:08x} 1f:05 1234       {f}\n'
pre = ln(0x8000, 0x100000, 'r-xp', 0, '/usr/bin/im.elf') + ln(0x062c0000, 0x07396000, 'r-xp', 0, '/usr/lib/libObj.so') + '40000000-40001000 rw-p 00000000 00:00 0\n'; post = ln(B + Z, B + Z + 0x9f000, 'rw-p', 0xbca000) + ln(0x1436c000, 0x15000000, 'r-xp', 0, '/usr/lib/viewUnified2.so')
h = B + 0x504000
CASES = {'whole': (ln(B, B + Z, 'r-xp', 0), B), 'one page opened': (ln(B, h, 'r-xp', 0) + ln(h, h + 0x1000, 'rwxp', 0x504000) + ln(h + 0x1000, B + Z, 'r-xp', 0x505000), B),
  'first page opened': (ln(B, B + 0x1000, 'rwxp', 0) + ln(B + 0x1000, B + Z, 'r-xp', 0x1000), B), 'gap': (ln(B, h, 'r-xp', 0) + ln(h + 0x1000, B + Z, 'r-xp', 0x505000), 0),
  'too short': (ln(B, B + Z - 0x1000, 'r-xp', 0), 0), 'other version': (ln(B, B + Z + 0x1000, 'r-xp', 0), 0), 'other file': (ln(B, B + Z, 'r-xp', 0, '/usr/lib/libmpr2.so'), 0), 'wrong place in the file': (ln(B, h, 'r-xp', 0) + ln(h, B + Z, 'r-xp', 0x505000), 0), 'missing': ('', 0)}
bad = 0
with tempfile.TemporaryDirectory() as d:
    p = pathlib.Path(d); (p / 't.c').write_text(C); subprocess.run(['cc', '-O1', '-w', '-o', p / 't', p / 't.c'], check=True)
    for k, (m, w) in CASES.items():
        r = subprocess.run([p / 't'], input=pre + m + post, capture_output=True, text=True); ok = r.returncode == 0 and r.stdout.strip() == f'{w:x}'; bad += not ok; print('ok  ' if ok else 'BAD ', k, r.stdout.strip(), r.stderr[:200])
print('failed:', bad); sys.exit(bad > 0)
