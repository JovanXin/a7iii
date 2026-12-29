"""half.py: reads the "half size" RAW of the A7 III (formats 1 and 4 of the mods RAW Film and RAW Test: ten bits, half a byte per pixel).

    px, bad = half.decode(data, width, lines, line_bytes)      ten-bit numbers as stored; bad = words that break the format (0 = a sound picture)
    half.table(kind)[px]                                       the same on the 14-bit scale (black 512)

The work is done by half.c; Apple's compiler builds it once on this Mac, into the hidden folder .build beside it. Format and proof:
notes/raw10/half_size_format.md. Every column of 16 pixels is one chain from the first line of the picture down, so data must start at line 0.
"""
import ctypes, functools, hashlib, os, pathlib, platform, subprocess
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
KINDS = (1, 4)


@functools.lru_cache(None)
def library():
    src = HERE / "half.c"; so = HERE / ".build" / f"half-{platform.machine()}-{hashlib.sha256(src.read_bytes()).hexdigest()[:16]}.so"
    if not so.is_file():
        so.parent.mkdir(exist_ok=True); new = so.with_suffix(f".{os.getpid()}")
        try: subprocess.run(["cc", "-O3", "-shared", "-fPIC", "-o", str(new), str(src)], check=True, capture_output=True, text=True)
        except FileNotFoundError: raise SystemExit("Apple's compiler is missing. Run this once: xcode-select --install")
        except subprocess.CalledProcessError as e: raise SystemExit("half.c could not be built. If Apple's compiler is missing, run this once: xcode-select --install\n" + e.stderr[-800:])
        os.replace(new, so)
    lib = ctypes.CDLL(str(so)); lib.half_decode.restype = ctypes.c_long
    lib.half_decode.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
    return lib


def decode(data, width, lines, line_bytes=None, missing=None):
    """missing: an array lines x width of uint8 that gets the number of low bits the camera left out of each pixel."""
    line_bytes = line_bytes or width // 2
    if width % 16 or not 0 < width <= 65536 or lines < 1 or line_bytes < width // 2: raise ValueError(f"{width} x {lines} with {line_bytes} bytes a line is no half-size picture")
    if len(data) < lines * line_bytes: raise ValueError(f"too short: {len(data)} bytes, {lines * line_bytes} needed")
    if missing is not None and (missing.shape != (lines, width) or missing.dtype != np.uint8 or not missing.flags.c_contiguous): raise ValueError("missing: an array of uint8, lines x width")
    out = np.empty((lines, width), np.uint16)
    return out, library().half_decode(bytes(data), width, lines, line_bytes, out.ctypes.data, missing.ctypes.data if missing is not None else None)


def table(kind):
    """What the 1024 numbers mean on the 14-bit scale. The camera rounds its 12-bit numbers to the nearest step, a half upwards: the middle of a step lies 2 lower."""
    c = np.arange(1024)
    if kind == 4: t = 16 * c - 2
    elif kind == 1: t = np.where(c <= 256, 4 * c, np.where(c <= 512, 8 * c - 1024, np.where(c <= 704, 16 * c - 5120, 32 * c - 16384)) - 2)        # knees 1024, 3072, 6144: Sony's set-up of the chip
    else: raise ValueError(f"format {kind} is not half size")
    return np.clip(t, 0, 16383).astype(np.uint16)
