# Store8020 launcher icon in the stock Sailfish OS style (like the other 8020 apps):
# a circle with one square corner, soft diagonal gradient, pale inner disc and a
# muted, flat glyph (shopping bag with a download arrow) on yellow #fccc19. Drawn large, scaled down.
# Writes icons/<size>.png, qml/images/store.png (cover) and logo-preview.png.
import os
import sys
from PIL import Image, ImageDraw, ImageChops

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
S = 1032            # 86 * 12
K = S / 86.0        # template units -> pixels

OUTER_TL = (255, 226, 102)  # light yellow, top-left
OUTER_BR = (236, 172, 0)    # deep golden yellow, bottom-right (base colour #fccc19 sits in between)
INNER_TL = (255, 251, 234)
INNER_BR = (252, 238, 196)
GLYPH = (112, 84, 28)       # muted warm brown, like the stock glyphs
GLYPH_SHADE = (84, 60, 16)
ARROW = (255, 246, 214)


def gradient(size, c0, c1):
    w, h = size
    g = Image.new("RGB", (w, h))
    px = g.load()
    for y in range(h):
        for x in range(w):
            t = (x + y) / float(w + h - 2)
            px[x, y] = tuple(int(c0[i] + (c1[i] - c0[i]) * t) for i in range(3))
    return g


def shape_mask():
    """Circle with the top-right corner left square."""
    m = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([0, 0, S - 1, S - 1], fill=255)
    d.rounded_rectangle([S // 2, 0, S - 1, S // 2], radius=int(3 * K), fill=255)
    d.rectangle([S // 2, int(3 * K), S - 1, S // 2], fill=255)
    d.rectangle([S // 2, 0, S - int(3 * K), S // 2], fill=255)
    return m


def main():
    small = 258
    outer = gradient((small, small), OUTER_TL, OUTER_BR).resize((S, S), Image.BICUBIC)
    icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icon.paste(outer, (0, 0), shape_mask())

    r = int(33 * K)
    cx, cy = S // 2, S // 2
    inner = gradient((small, small), INNER_TL, INNER_BR).resize((2 * r, 2 * r), Image.BICUBIC)
    dm = Image.new("L", (2 * r, 2 * r), 0)
    ImageDraw.Draw(dm).ellipse([0, 0, 2 * r - 1, 2 * r - 1], fill=255)
    icon.paste(inner, (cx - r, cy - r), dm)

    d = ImageDraw.Draw(icon)
    u = K * 1.1
    # bag: handle arc, then a slightly tapered body (shade first, offset down)
    top, bot = cy - 7 * u, cy + 17 * u
    wt, wb = 17 * u, 19.5 * u
    for col, dy in ((GLYPH_SHADE, 1.4 * u), (GLYPH, 0)):
        hr = 8.5 * u
        d.arc([cx - hr, top - 9 * u + dy, cx + hr, top + 8 * u + dy], 180, 360, fill=col, width=int(3.2 * u))
        d.line([cx - hr + 1.6 * u, top - 0.5 * u + dy, cx - hr + 1.6 * u, top + 2 * u + dy], fill=col, width=int(3.2 * u))
        d.line([cx + hr - 1.6 * u, top - 0.5 * u + dy, cx + hr - 1.6 * u, top + 2 * u + dy], fill=col, width=int(3.2 * u))
        d.polygon([(cx - wt, top + dy), (cx + wt, top + dy), (cx + wb, bot + dy), (cx - wb, bot + dy)], fill=col)
    # round the bottom corners a little
    # download arrow, pale, inside the bag
    aw, ay0, ay1 = 3.0 * u, top + 4.5 * u, top + 15 * u
    d.rectangle([cx - aw / 2 * 1.2, ay0, cx + aw / 2 * 1.2, ay1], fill=ARROW)
    d.polygon([(cx - 7 * u, ay1 - 1.5 * u), (cx + 7 * u, ay1 - 1.5 * u), (cx, ay1 + 6 * u)], fill=ARROW)
    d.rounded_rectangle([cx - 9 * u, bot - 4.2 * u, cx + 9 * u, bot - 2.2 * u], radius=1 * u, fill=ARROW)

    alpha = ImageChops.multiply(icon.split()[3], shape_mask())
    icon.putalpha(alpha)

    os.makedirs(os.path.join(OUT, "icons"), exist_ok=True)
    for size in (86, 108, 128, 172, 256):
        icon.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, "icons", "%d.png" % size))
    os.makedirs(os.path.join(OUT, "qml", "images"), exist_ok=True)
    icon.resize((172, 172), Image.LANCZOS).save(os.path.join(OUT, "qml", "images", "store.png"))
    icon.resize((172, 172), Image.LANCZOS).save(os.path.join(OUT, "qml", "images", "apps", "store8020.png")) \
        if os.path.isdir(os.path.join(OUT, "qml", "images", "apps")) else None
    icon.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, "logo-preview.png"))
    print("icons written to", os.path.join(OUT, "icons"))


if __name__ == "__main__":
    main()
