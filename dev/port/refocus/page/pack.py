#!/usr/bin/env python3
"""pack.py: makes monitor.min.html from monitor.html and prints the sizes.

Takes out comments and indentation, and the parts between the marks <full> and </full> (whole lines), which only
the page of the Mac and iPad app has: the small page also sits in a camera mod, where every byte counts. Nothing else,
so the small page stays readable and otherwise behaves the same. Goal: under 45 KB after gzip, hard limit 60 KB (exit code 1 above it).

  python3 pack.py            writes monitor.min.html next to monitor.html
  python3 pack.py --gz       also writes monitor.min.html.gz (for a server that sends it as it is)
"""
import gzip
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOAL, LIMIT = 45 * 1024, 60 * 1024


def strip_js(s):
    """Removes // and /* */ comments outside of strings, templates and regular expressions."""
    out, i, n = [], 0, len(s)
    word = ''  # last characters that count, to tell a division from a regular expression
    while i < n:
        c, two = s[i], s[i:i + 2]
        if two == '//':
            while i < n and s[i] != '\n':
                i += 1
            continue
        if two == '/*':
            i = s.index('*/', i) + 2
            continue
        if c in '\'"`' or (c == '/' and (not word or word[-1] in '(,=:[!&|?{};+-*%~^<>\n' or re.search(r'\b(return|typeof|case)$', word))):
            j, in_class = i + 1, False
            while s[j] != c or in_class:
                if s[j] == '\\':
                    j += 1
                elif c == '/' and s[j] == '[':
                    in_class = True
                elif c == '/' and s[j] == ']':
                    in_class = False
                j += 1
            part = s[i:j + 1]
            if c == '`':  # the shader: its comments and indentation go too
                part = '\n'.join(l for l in (re.sub(r'//.*', '', l).strip() for l in part.split('\n')) if l)
            out.append(part)
            word = 'x'
            i = j + 1
            continue
        out.append(c)
        if not c.isspace():
            word = (word + c)[-12:]
        elif c == '\n':
            word += '\n' if word and word[-1] in ';{}' else ''
        i += 1
    return '\n'.join(l for l in (l.strip() for l in ''.join(out).split('\n')) if l)


def strip_css(s):
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
    s = re.sub(r'\s+', ' ', s)
    s = re.sub(r'\s*([{};,])\s*', r'\1', s)
    return s.replace(';}', '}').strip()


def without_full(html):
    """Drops every line from one with <full> to one with </full> (both in one line for a single line)."""
    html = re.sub(r'(?m)^.*<full>(?:.*\n)*?.*</full>.*\n', '', html)
    if 'full>' in html:
        sys.exit('monitor.html: a <full> mark without its partner')
    return html


def pack(html):
    html = without_full(html)
    html = re.sub(r'(<style>)(.*?)(</style>)', lambda m: m[1] + strip_css(m[2]) + m[3], html, flags=re.S)
    head, js, tail = re.split(r'(?<=<script>)(.*)(?=</script>)', html, flags=re.S)
    head = re.sub(r'<!--.*?-->', '', head, flags=re.S)
    head = '\n'.join(l.strip() for l in head.split('\n') if l.strip())
    return head + strip_js(js) + tail.replace('\n', '') + '\n'


def main():
    src = (HERE / 'monitor.html').read_text('utf8')
    small = pack(src).encode()
    gz = gzip.compress(small, 9, mtime=0)
    (HERE / 'monitor.min.html').write_bytes(small)
    if '--gz' in sys.argv:
        (HERE / 'monitor.min.html.gz').write_bytes(gz)
    print(f'monitor.html      {len(src.encode()):7d} bytes')
    print(f'monitor.min.html  {len(small):7d} bytes, {len(gz)} after gzip ({len(gz) / 1024:.1f} KB; goal {GOAL // 1024}, limit {LIMIT // 1024})')
    if len(gz) > LIMIT:
        sys.exit('too large')
    if len(gz) > GOAL:
        print('over the goal')


if __name__ == '__main__':
    main()
