"""Pure-python tests for severinium.pngstat (no severin needed).

Run from anywhere the `severinium` package is importable — i.e. after
copying severinium/ into a project, or via a symlinked checkout:

    python3 severinium/tests/test_pngstat.py
"""
import os, struct, sys, tempfile, zlib

here = os.path.dirname(os.path.abspath(__file__))          # .../severinium/tests
sys.path.insert(0, os.path.dirname(os.path.dirname(here)))  # dir containing severinium/

from severinium import pngstat


def write_png(path, w, h, px):
    """px: rows of (r, g, b) tuples. 8-bit truecolor, non-interlaced."""
    raw = b"".join(b"\x00" + bytes(v for p in row for v in p) for row in px)

    def chunk(t, d):
        return (struct.pack(">I", len(d)) + t + d
                + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def frame(w, h, box, bg=(29, 34, 43)):
    box_color, x0, y0, x1, y1 = box
    return [[box_color if (x0 <= x < x1 and y0 <= y < y1) else bg
             for x in range(w)] for y in range(h)]


def main():
    tmp = tempfile.mkdtemp(prefix="severinium-test-")
    W, H = 320, 200
    a = os.path.join(tmp, "a.png")
    b = os.path.join(tmp, "b.png")
    write_png(a, W, H, frame(W, H, ((59, 66, 82), 40, 60, 280, 140)))
    write_png(b, W, H, frame(W, H, ((94, 129, 172), 40, 60, 280, 140)))

    # stats
    st = pngstat.stats(a)
    assert st["width"] == 320 and st["height"] == 200, st
    assert st["distinct_colors"] == 2, st
    assert st["top_color"] == "#1d222b" and st["top_ratio"] == 0.7, st

    # palette
    pal = pngstat.palette(a, 4)
    assert pal == [("#1d222b", 0.7), ("#3b4252", 0.3)], pal

    # color_map: the box must show up as #3b4252 cells inside a #1d222b frame
    cm = pngstat.color_map(a, cols=10)
    lines = cm.splitlines()
    assert len(lines) == 3, lines          # 2:1 cells, like ascii_preview
    assert "#3b4252" in lines[1] and "#1d222b" in lines[0], cm

    # diff: identical -> nothing; different box color -> exact bbox + pair
    d0 = pngstat.diff(a, a)
    assert d0["changed"] == 0 and d0["bbox"] is None, d0
    d = pngstat.diff(a, b)
    assert d["changed"] == 240 * 80, d           # the box, pixel-exact
    assert d["bbox"] == [40, 60, 240, 80], d
    assert d["pairs"] == [{"from": "#334455", "to": "#5588aa", "n": 19200}], d
    assert "@" in d["map"] and " " in d["map"], d["map"]   # dense core, blank frame

    # tol: small deltas count as unchanged
    write_png(b, W, H, frame(W, H, ((60, 67, 83), 40, 60, 280, 140)))
    assert pngstat.diff(a, b, tol=3)["changed"] == 0
    assert pngstat.diff(a, b)["changed"] == 240 * 80

    # size mismatch raises
    other = os.path.join(tmp, "other.png")
    write_png(other, 100, 100, frame(100, 100, ((0, 0, 0), 0, 0, 10, 10)))
    try:
        pngstat.diff(a, other)
        raise AssertionError("expected ValueError")
    except ValueError:
        pass

    # crop: exact pixels out of the source, clamped edges, integer upscale
    c1 = pngstat.crop(a, 40, 60, 240, 80, out=os.path.join(tmp, "c1.png"))
    assert c1["rect"] == [40, 60, 240, 80] and c1["scale"] == 1, c1
    wa, ha, cha, da = pngstat.load(a)
    wc, hc, chc, dc = pngstat.load(c1["path"])
    assert (wc, hc) == (240, 80), c1
    for yy in (0, 40, 79):
        for xx in (0, 120, 239):
            i = (yy * wc + xx) * chc
            j = ((60 + yy) * wa + (40 + xx)) * cha
            assert list(dc[i:i + chc]) == list(da[j:j + cha]), (xx, yy)

    c2 = pngstat.crop(a, 40, 60, 4, 2, scale=2, out=os.path.join(tmp, "c2.png"))
    assert (c2["width"], c2["height"]) == (8, 4), c2
    w2, h2, ch2, d2 = pngstat.load(c2["path"])
    for yy in range(4):
        for xx in range(8):
            i = (yy * w2 + xx) * ch2
            j = ((60 + yy // 2) * wa + (40 + xx // 2)) * cha
            assert list(d2[i:i + ch2]) == list(da[j:j + cha]), (xx, yy)

    c3 = pngstat.crop(a, 300, 180, 100, 100, out=os.path.join(tmp, "c3.png"))
    assert c3["rect"] == [300, 180, 20, 20], c3      # clamped to the image
    try:
        pngstat.crop(a, 400, 400, 10, 10, out=os.path.join(tmp, "c4.png"))
        raise AssertionError("expected ValueError")
    except ValueError:
        pass

    # ascii_preview still works
    assert len(pngstat.ascii_preview(a, cols=20).splitlines()) > 0

    print("test_pngstat: all ok")


if __name__ == "__main__":
    main()
