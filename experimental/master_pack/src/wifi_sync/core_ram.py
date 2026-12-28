"""core_ram.py : invented memory of the camera core for the tests of af_boxes.c (only the variables that it reads; places and layout: af_boxes.c)."""
import struct

A, A_BYTES, B, B_BYTES = 0x641DD000, 0xE000, 0x645FF000, 0x1000


class Core:
    def __init__(self):
        self.a, self.b = bytearray(A_BYTES), bytearray(B_BYTES)
        self.put(0x641DDF3C, "<I", 0x646B57B0)                        # the display driver runs
        self.put(0x641DFFAC, "<I", 0x641DD218)                        # its focus result
        self.put(0x641DE990, "<4H", 0, 0, 640, 428)                   # the picture on the screen
        self.put(0x645FF220 + 0xFB, "<3B", 1, 0xFF, 1)                # 3:2
        self.tick(1)

    def put(self, va, form, *v):
        ram, at = (self.a, va - A) if A <= va < A + A_BYTES else (self.b, va - B)
        struct.pack_into(form, ram, at, *v)

    def tick(self, n):
        self.put(0x645FF220, "<I", n)

    def focus(self, still=0, movie=0, how=0):
        self.put(0x641DD219, "<B", still)
        self.put(0x641DD218 + 3, "<B", how)
        self.put(0x641DD218 + 0xEC, "<B", movie)

    def green(self, *frames, surface=(640, 480), lamp=True):
        """(x, y, w, h) on the surface; the round lamp stands first, as in Sony's list"""
        frames = [(5, 14, 445, 20, 20)] * lamp + [(6, *f) for f in frames]
        self.put(0x641EA0C4 + 0x10, "<2HI", *surface, len(frames))
        for i, f in enumerate(frames):
            self.put(0x641EA0C4 + 0x18 + 16 * i, "<I4HB", *f, 1)

    def faces(self, *faces, eyes=()):
        """(x, y, w, h, the autofocus takes it) in 640 x 427; eyes = middle points"""
        self.put(0x645FF220 + 8, "<240x")
        self.put(0x645FF220 + 0xF7, "<B", len(faces))
        for i, (x, y, w, h, main) in enumerate(faces):
            self.put(0x645FF220 + 8 + 24 * i, "<4H", x, y, w, h)
            self.put(0x645FF220 + 0x17 + 24 * i, "<B", main)
            self.put(0x645FF220 + 0x1C + 24 * i, "<B", 1)
        self.put(0x645FF220 + 0xFB, "<3B", 1, 0xFF, 1)
        for i in range(2):
            self.put(0x645FF220 + 0xFE + i, "<B", i < len(eyes))
            self.put(0x645FF220 + 0x100 + 4 * i, "<2H", *(eyes[i] if i < len(eyes) else (0, 0)))

    def both(self):
        return bytes(self.a + self.b)


def portrait():
    """One face that the autofocus takes, one that it does not; the left eye is in focus. -> memory, what the app must get"""
    c = Core()
    c.tick(7)
    c.faces((60, 40, 50, 60, 0), (300, 100, 100, 120, 1), eyes=((330, 150), (370, 150)))
    c.focus(still=4)
    c.green((323, 143, 14, 14))
    return c, {"relay": 1, "af": "ok", "af_raw": [4, 0, 0],
               "boxes": [[469, 234, 156, 281, 1, 0], [94, 94, 78, 140, 1, 0], [505, 334, 22, 33, 2, 1], [559, 323, 38, 56, 2, 0]]}
