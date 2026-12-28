#!/bin/zsh
# check-clip.sh CLIP.MP4 [FOLDER]   Decodes a clip completely and lists damaged frames. Reads the clip only, never changes it.
# Three separate tests, because damaged 4K 4:2:2 can decode without a single ffmpeg error:
#   DECODE  ffmpeg reports broken data, or frames are missing
#   FLASH   the colour of one frame (or part of it) jumps against the frame before AND after it, while those two match
#           (limit 70 of 1023: ten real videos stayed below 54, a faint damaged square gives 86)
# A jump in brightness alone proves nothing (fast movement, a light, a cut): such frames are only listed to look at, without a verdict.
#   COLOUR  the colour channels of one half of the picture are noise that follows the brightness detail
#           or the colour breaks exactly at the middle column while the brightness does not (the fault of the "4K 4:2:2" mod by amjadnab: right half from x = 1920 on)
# FOLDER (default: CLIP_check in the current folder) gets overview.jpg (12 frames over the whole clip) and the frames in question as
# pictures: always look at them. Takes about as long as the clip runs. Exit: 0 nothing found, 1 damage found, 2 the check itself failed.
emulate -L zsh; setopt pipefail
P=$CHECK_PYTHON; for q in ${0:A:h}/tools/stack/.venv/bin/python $HOME/a7iii-mods/tools/stack/.venv/bin/python $HOME/a7iii-lab/re_venv/bin/python; do [[ -n $P ]] && break; [[ -x $q ]] && $q -c 'import numpy' 2>/dev/null && P=$q; done
[[ -n $P ]] || { echo "No Python with numpy found. Run ~/a7iii-mods/stack-photos.sh once: it sets one up."; exit 2 }
(( $+commands[ffmpeg] && $+commands[ffprobe] )) || { echo "This needs ffmpeg:  brew install ffmpeg"; exit 2 }
[[ -f $1 ]] || { echo "usage: check-clip.sh CLIP.MP4 [FOLDER]"; exit 2 }
clip=${1:A}; out=${2:-$PWD/${1:t:r}_check}; mkdir -p $out || exit 2
exec $P -I - "$clip" "$out" <<'PY'
import json, re, subprocess, sys
import numpy as np
clip, out = sys.argv[1:3]
def run(*a): return subprocess.run(a, capture_output=True, text=True, errors="replace")
r = run("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=profile,level,pix_fmt,width,height,r_frame_rate,bit_rate", "-of", "json", clip)
try: s = json.loads(r.stdout)["streams"][0]
except Exception: print("This is not a readable video file.", r.stderr[:300]); sys.exit(2)
W, H = s["width"], s["height"]; a, b = map(int, s["r_frame_rate"].split("/")); fps = a / b; flags = run("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=flags", "-of", "csv=p=0", clip).stdout.split()
packets = sum("D" not in x for x in flags)                      # D = hidden by the file itself (a clip that was trimmed without re-encoding)
print(f"{clip.split('/')[-1]}: {W}x{H} {fps:.3f} fps, {s.get('profile')} {s['pix_fmt']}, level {s.get('level', 0) / 10}, "
      f"{int(s.get('bit_rate', 0)) / 1e6:.1f} Mbit/s, {packets} frames in the file")
# one picture point of every 4x4 block, unfiltered, so that noise stays noise
w, h = W // 8 * 2, H // 8 * 2
p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", clip, "-map", "0:v:0", "-fps_mode", "passthrough", "-vf",
                      f"scale={w}:{h}:flags=neighbor,format=yuv444p10le", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=open(out + "/decode_errors.txt", "wb"))
size = w * h * 3 * 2; TY, TX = 6, 8; hy, wx = h // TY, w // TX
def tiles(d): return d[..., :hy * TY, :wx * TX].reshape(d.shape[0], TY, hy, TX, wx).mean((2, 4))
bad = {}; odd = []; n = 0; prev = []; ratio = []
def note(k, what): bad.setdefault(k, []).append(what)
while True:
    buf = p.stdout.read(size)
    if len(buf) < size: break
    f = np.frombuffer(buf, "<u2").reshape(3, h, w).astype(np.int16)
    g = np.abs(f[:, :, 1:] - f[:, :, :-1]); half = w // 2; R = []
    for x in (slice(0, half - 1), slice(half, None)):       # colour detail against brightness detail, left and right half
        R.append(float((g[1, :, x].mean() + g[2, :, x].mean()) / 2 / (g[0, :, x].mean() + 2.0)))
    ratio.append(R); lo, hi = min(R), max(R)
    if hi > 0.55 and hi > 2.2 * lo: note(n, f"COLOUR noise in the {'left' if R[0] == hi else 'right'} half ({hi:.2f} against {lo:.2f})")
    elif lo > 0.6: note(n, f"COLOUR noise in the whole picture ({lo:.2f}, normal is about 0.1 to 0.3)")
    m = w // 2; e = h // 12                                    # 12 bands of rows; averages over the rows of a band: noise cancels out, a break stays
    st = np.abs(np.diff(f[:, :e * 12].reshape(3, 12, e, w).mean(2), axis=2)); top = np.percentile(st, 95, axis=2)
    hit = [int(((st[c, :, m - 1] > np.maximum(5.0, 3 * top[c])) & (st[0, :, m - 1] < 2 * top[0] + 2)).sum()) for c in (1, 2)]
    if max(hit) >= 10: note(n, f"COLOUR break at the middle column over {max(hit)} of 12 parts of the height, none in the brightness")
    if len(prev) == 2:
        d1, d2, d3 = (tiles(np.abs(x - y)) for x, y in ((prev[1], prev[0]), (f, prev[1]), (f, prev[0])))
        ex = np.minimum(d1, d2) - 1.5 * d3                     # steps of 1023; ordinary movement makes d3 the largest
        c, y, x = np.unravel_index(ex.argmax(), ex.shape); at = f"about x {int((x + .5) * W / TX)} y {int((y + .5) * H / TY)}"
        if ex[1:].max() > 70: note(n - 1, f"FLASH of colour in {int((ex[1:] > 35).any(0).sum())} of {TY * TX} fields, worst at {at}")
        elif ex.max() > 10: odd.append((float(ex.max()), n - 1, at))
    prev = (prev + [f])[-2:]; n += 1
p.wait(); harmless = re.compile(r"\bdts\b|muxer|Unsupported codec with id", re.I)      # time stamps, Sony's data track: not the picture
err = [l for l in open(out + "/decode_errors.txt", errors="replace") if l.strip() and not harmless.search(l)]
if n == 0: print("Not one frame could be decoded." if packets else "There is no video frame in this file."); sys.exit(1 if packets else 2)
gen = 0
if err:                                                         # slow second pass, one thread: which frame each message belongs to
    q = subprocess.Popen(["ffmpeg", "-hide_banner", "-threads", "1", "-v", "repeat+info", "-i", clip, "-map", "0:v:0", "-fps_mode", "passthrough", "-vf", "showinfo=checksum=0",
                          "-f", "null", "-"], stderr=subprocess.PIPE, text=True, errors="replace"); k = 0; seen = {}
    for l in q.stderr:
        m = re.search(r"\] n: *(\d+) ", l)
        if m: k = int(m[1]) + 1
        elif re.search(r"error|corrupt|conceal|invalid|missing|non-existing|out of range|negative|overread", l, re.I) and "showinfo" not in l and not harmless.search(l): seen[k] = seen.get(k, 0) + 1
    for k, c in seen.items(): note(min(k, n - 1), f"DECODE {c} message(s) of broken data here (up to 4 frames off)")
    if not seen: gen = len(err)
t = lambda k: f"{int(k / fps // 60)}:{k / fps % 60:05.2f}"
if packets and n < packets: print(f"MISSING: only {n} of {packets} frames came out of the decoder.")
if gen: print(f"ffmpeg gave {gen} message(s) that belong to no single frame: {out}/decode_errors.txt")
for k in sorted(bad)[:60]: print(f"  frame {k}  {t(k)}  " + "; ".join(bad[k]))
if len(bad) > 60: print(f"  ... and {len(bad) - 60} more")
odd = sorted(o for o in sorted(odd, reverse=True)[:6]); odd.sort(key=lambda o: o[1])
if odd: print("  Look at these too, they stand out from both neighbours (nearly always fast movement, a light or a cut): " + ", ".join(f"frame {k} {t(k)}" for _, k, _ in odd))
step = max(1, n // 12)
run("ffmpeg", "-y", "-v", "error", "-i", clip, "-vf", f"select='not(mod(n\\,{step}))',scale=640:-2,tile=4x3", "-frames:v", "1", out + "/overview.jpg")
for k, name in [(k, "frame") for k in sorted(bad)[:8]] + [(k, "look") for _, k, _ in odd]:
    run("ffmpeg", "-y", "-v", "error", "-i", clip, "-vf", f"select='eq(n\\,{k})'", "-fps_mode", "passthrough", "-frames:v", "1", "-q:v", "2", f"{out}/{name}_{k}.jpg")
L, R = np.median(np.array(ratio), 0); print(f"colour detail against brightness detail: left half {L:.2f}, right half {R:.2f} (alike = normal)")
hurt = bool(bad or gen or (packets and n < packets))
print(f"RESULT: {len(bad)} of {n} frames look damaged." if hurt else f"RESULT: no damage found in {n} frames."); print(f"Look at {out}/overview.jpg yourself as well: no program finds every fault."); sys.exit(1 if hurt else 0)
PY
