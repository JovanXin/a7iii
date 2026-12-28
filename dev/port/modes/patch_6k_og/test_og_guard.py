"""The 6K guard: Open Gate's word changed -> ON refused, 0 writes; OFF still works; stock camera unaffected.
Run with A7M3_WORK set, after building src/sixk_2430 (their harness, their test stays unchanged)."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "src" / "sixk_2430"))
import test_sixk_2430_unicorn as t

code, on_off, off_off = t.load_mod(t.MOD_PATH)
orig = bytearray(t.AVCAM_PATH.read_bytes())
o = lambda va: va - t.PHYS_DELTA - t.AVCAM_PHYS
for va, b in t.KIT_YC_STOCK.items():
    orig[o(va):o(va) + len(b)] = b
assert orig[o(0x63E0D798):o(0x63E0D798) + 4] == bytes.fromhex("600c620d")

img = bytearray(orig); img[o(0x63E0D798)] ^= 1
before = bytes(img)
ret, log, writes = t.run_life(code, on_off, 1, img)
assert ret == -9 and not writes and bytes(img) == before and "sixk_og_on" in log, (ret, log)
img = bytearray(orig)
assert t.run_life(code, on_off, 1, img)[0] == 0
img[o(0x63E0D798)] ^= 1
assert t.run_life(code, off_off, 0, img)[0] == 0
img[o(0x63E0D798)] ^= 1
assert img == orig
print("OK: refused over Open Gate with 0 writes, OFF unaffected")
