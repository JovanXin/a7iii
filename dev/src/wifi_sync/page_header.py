#!/usr/bin/env python3
"""ws_page.html and the monitor of the app -> build/ws_page.c: both web pages, packed (gzip) the way every browser unpacks them by itself."""
import gzip
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
MONITOR = next(p / "app/page/monitor.min.html" for p in HERE.parents if (p / "app/page").is_dir())      # made by app/page/pack.py


def main():
    text, sizes = '#include "../ws_core.h"\n', []
    for name, src in (("ws_page", HERE / "ws_page.html"), ("ws_mon", MONITOR)):
        data = gzip.compress(src.read_bytes(), 9, mtime=0)
        rows = [",".join(str(b) for b in data[i:i + 32]) for i in range(0, len(data), 32)]
        text += f"const u8 {name}[] = {{\n" + ",\n".join(rows) + f"\n}};\nconst u32 {name}_len = sizeof({name});\n"
        sizes.append(len(data))
    (HERE / "build").mkdir(exist_ok=True)
    (HERE / "build" / "ws_page.c").write_text(text)
    return sizes


if __name__ == "__main__":
    print(main(), "bytes")
