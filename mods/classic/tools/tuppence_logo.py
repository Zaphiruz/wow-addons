"""Draws the Tuppence logo: two coins, a gold one over a copper one, on a deep green badge.

Usage: python tuppence_logo.py out.png   (needs Pillow)
"""
import math
import sys
from PIL import Image, ImageDraw, ImageFilter

from badge import W, s, INK, GOLD_LIGHT, GOLD_DARK, gold_fill, vertical_gradient, background, sparkle, finish

BG_CENTER = (40, 104, 76)
BG_EDGE = (6, 24, 18)

COPPER = [(0, (255, 196, 150)), (0.45, (214, 128, 72)), (1, (128, 62, 26))]
COPPER_DARK = (118, 56, 24)


def coin_layer(cx, cy, r, copper):
    """One coin: a rim, a raised face and a big 1 struck into it."""
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    box = [s(cx - r), s(cy - r), s(cx + r), s(cy + r)]
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).ellipse(box, fill=255)

    shadow = mask.filter(ImageFilter.GaussianBlur(s(6)))
    layer.paste((0, 0, 0, 150), (s(4), s(8)), shadow)

    face = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    if copper:
        grad = vertical_gradient(W, box[3] - box[1], COPPER)
        full = Image.new("RGB", (W, W), COPPER_DARK)
        full.paste(grad, (0, box[1]))
        face.paste(full, (0, 0), mask)
    else:
        gold_fill(face, mask, (box[1], box[3]))
    layer = Image.alpha_composite(layer, face)

    d = ImageDraw.Draw(layer)
    edge = (COPPER_DARK if copper else GOLD_DARK) + (255,)
    d.ellipse(box, outline=INK + (255,), width=s(3.5))
    inner = r - 13
    d.ellipse([s(cx - inner), s(cy - inner), s(cx + inner), s(cy + inner)], outline=edge, width=s(3))
    # Milled edge: short ticks between the rim and the face.
    for i in range(36):
        a = math.radians(i * 10)
        x0, y0 = cx + math.cos(a) * (r - 10), cy + math.sin(a) * (r - 10)
        x1, y1 = cx + math.cos(a) * (r - 4), cy + math.sin(a) * (r - 4)
        d.line([(s(x0), s(y0)), (s(x1), s(y1))], fill=edge, width=s(2))
    # The 1.
    h = r * 0.52
    one = [(cx - h * 0.42, cy - h * 0.55), (cx + h * 0.12, cy - h), (cx + h * 0.30, cy - h),
           (cx + h * 0.30, cy + h * 0.72), (cx + h * 0.62, cy + h * 0.72), (cx + h * 0.62, cy + h),
           (cx - h * 0.50, cy + h), (cx - h * 0.50, cy + h * 0.72), (cx - h * 0.10, cy + h * 0.72),
           (cx - h * 0.10, cy - h * 0.40), (cx - h * 0.30, cy - h * 0.26)]
    d.polygon([(s(x), s(y)) for x, y in one], fill=edge, outline=INK + (255,), width=s(2))
    # A highlight along the upper left of the rim.
    d.arc([s(cx - r + 6), s(cy - r + 6), s(cx + r - 6), s(cy + r - 6)], start=200, end=262,
          fill=(255, 250, 225, 210), width=s(3))
    return layer


def main(out):
    canvas = background(BG_CENTER, BG_EDGE, shift=(0, -30))
    canvas.alpha_composite(coin_layer(238, 172, 78, copper=True))
    canvas.alpha_composite(coin_layer(160, 150, 86, copper=False))
    d = ImageDraw.Draw(canvas)
    sparkle(d, 86, 70, 11, GOLD_LIGHT + (255,))
    sparkle(d, 322, 92, 8, (255, 240, 190, 230))
    sparkle(d, 318, 248, 6, (255, 246, 210, 220))
    finish(canvas, "TUPPENCE", out, title_size=52, tracking=5)


if __name__ == "__main__":
    main(sys.argv[1])
