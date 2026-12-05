"""Draws the Shipshape logo: a gold ship's wheel, everything in order.

Usage: python shipshape_logo.py out.png   (needs Pillow)
"""
import math
import sys
from PIL import Image, ImageDraw, ImageFilter

from badge import W, s, INK, GOLD_LIGHT, GOLD_DARK, gold_fill, background, sparkle, finish

BG_CENTER = (40, 104, 150)
BG_EDGE = (6, 22, 48)

CX, CY = 200, 152   # the hub
RIM, RIM_WIDTH = 74, 15
SPOKE, SPOKE_WIDTH = 104, 11
KNOB, HUB = 9, 19


def at(r, degrees):
    a = math.radians(degrees)
    return (s(CX + r * math.cos(a)), s(CY + r * math.sin(a)))


def wheel():
    """Eight spokes with handles, a rim and a hub, in gold with a dark outline."""
    shape = Image.new("L", (W, W), 0)
    d = ImageDraw.Draw(shape)
    for i in range(8):
        angle = i * 45 + 22.5
        d.line([at(0, angle), at(SPOKE, angle)], fill=255, width=s(SPOKE_WIDTH))
        x, y = at(SPOKE, angle)
        d.ellipse([x - s(KNOB), y - s(KNOB), x + s(KNOB), y + s(KNOB)], fill=255)
    d.ellipse([s(CX - RIM), s(CY - RIM), s(CX + RIM), s(CY + RIM)], outline=255, width=s(RIM_WIDTH))
    d.ellipse([s(CX - HUB), s(CY - HUB), s(CX + HUB), s(CY + HUB)], fill=255)

    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    shadow = shape.filter(ImageFilter.GaussianBlur(s(7)))
    layer.paste((0, 0, 0, 150), (s(4), s(9)), shadow)
    outline = shape.filter(ImageFilter.MaxFilter(2 * s(3) + 1))
    layer.paste(INK + (255,), (0, 0), outline)
    gold = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gold_fill(gold, shape, (s(CY - SPOKE - KNOB), s(CY + SPOKE + KNOB)))
    layer = Image.alpha_composite(layer, gold)

    d = ImageDraw.Draw(layer)
    ink = INK + (255,)
    # The rim's two edges and a groove along its middle.
    for r in (RIM, RIM - RIM_WIDTH):
        d.ellipse([s(CX - r), s(CY - r), s(CX + r), s(CY + r)], outline=ink, width=s(2.5))
    mid = RIM - RIM_WIDTH / 2
    d.ellipse([s(CX - mid), s(CY - mid), s(CX + mid), s(CY + mid)], outline=GOLD_DARK + (170,), width=s(2))
    d.arc([s(CX - RIM + 4), s(CY - RIM + 4), s(CX + RIM - 4), s(CY + RIM - 4)], start=200, end=290,
          fill=GOLD_LIGHT + (210,), width=s(3))
    # The hub, with a pin in it.
    d.ellipse([s(CX - HUB), s(CY - HUB), s(CX + HUB), s(CY + HUB)], outline=ink, width=s(3))
    d.ellipse([s(CX - 7), s(CY - 7), s(CX + 7), s(CY + 7)], fill=GOLD_DARK + (255,), outline=ink, width=s(2.5))
    return layer


def main(out):
    canvas = background(BG_CENTER, BG_EDGE, shift=(0, -30))
    canvas.alpha_composite(wheel())
    d = ImageDraw.Draw(canvas)
    sparkle(d, 330, 70, 9, (255, 246, 210, 255))
    sparkle(d, 66, 96, 7, (255, 240, 190, 235))
    sparkle(d, 338, 232, 7, (255, 246, 210, 235))
    finish(canvas, "SHIPSHAPE", out, title_y=326, title_size=46, tracking=4)


if __name__ == "__main__":
    main(sys.argv[1])
