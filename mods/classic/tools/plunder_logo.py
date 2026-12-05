"""Draws the Plunder logo: an open sack with gold coins tumbling into it and spilled around it.

Usage: python plunder_logo.py out.png   (needs Pillow)
"""
import sys
from PIL import Image, ImageDraw, ImageFilter

from badge import W, s, INK, GOLD_LIGHT, GOLD_DARK, gold_fill, background, sparkle, finish

BG_CENTER = (150, 44, 60)
BG_EDGE = (34, 8, 20)
SACK_INSIDE = (58, 32, 12)
CORD = (36, 70, 140)
CORD_LIGHT = (96, 140, 214)


def coin(layer, x, y, r, tilt):
    """One coin seen a little from the side, turned by tilt degrees."""
    one = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    shape = Image.new("L", (W, W), 0)
    box = [s(x - r), s(y - r * 0.72), s(x + r), s(y + r * 0.72)]
    ImageDraw.Draw(shape).ellipse(box, fill=255)
    shadow = shape.filter(ImageFilter.GaussianBlur(s(4)))
    one.paste((0, 0, 0, 130), (s(3), s(5)), shadow)
    gold = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gold_fill(gold, shape, (s(y - r * 0.72), s(y + r * 0.72)))
    one = Image.alpha_composite(one, gold)
    d = ImageDraw.Draw(one)
    d.ellipse(box, outline=INK + (255,), width=s(3))
    inner = [s(x - r * 0.62), s(y - r * 0.42), s(x + r * 0.62), s(y + r * 0.42)]
    d.ellipse(inner, outline=GOLD_DARK + (230,), width=s(2.5))
    d.arc([s(x - r * 0.8), s(y - r * 0.56), s(x + r * 0.8), s(y + r * 0.56)], start=190, end=260,
          fill=GOLD_LIGHT + (230,), width=s(3))
    one = one.rotate(tilt, resample=Image.BICUBIC, center=(s(x), s(y)))
    layer.alpha_composite(one)


def sack():
    """An open sack: a round body, a gathered neck and a dark mouth with a cord hanging from it."""
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ink = INK + (255,)
    lw = s(3.5)

    body = [s(110), s(152), s(290), s(280)]
    neck = [(s(146), s(180)), (s(254), s(180)), (s(266), s(142)), (s(134), s(142))]
    mouth = [s(128), s(124), s(272), s(164)]

    shape = Image.new("L", (W, W), 0)
    d = ImageDraw.Draw(shape)
    d.ellipse(body, fill=255)
    d.polygon(neck, fill=255)
    d.ellipse(mouth, fill=255)

    shadow = shape.filter(ImageFilter.GaussianBlur(s(7)))
    layer.paste((0, 0, 0, 150), (s(4), s(9)), shadow)
    gold = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gold_fill(gold, shape, (s(124), s(280)))
    layer = Image.alpha_composite(layer, gold)

    d = ImageDraw.Draw(layer)
    # The outline: the body's lower curve, the two sides of the neck, the mouth.
    d.arc(body, start=-24, end=204, fill=ink, width=lw)
    d.line([(s(134), s(144)), (s(146), s(180)), (s(124), s(192))], fill=ink, width=lw, joint="curve")
    d.line([(s(266), s(144)), (s(254), s(180)), (s(276), s(192))], fill=ink, width=lw, joint="curve")
    d.ellipse(mouth, fill=SACK_INSIDE + (255,), outline=ink, width=lw)
    d.arc([s(136), s(134), s(264), s(166)], start=10, end=170, fill=(20, 10, 4, 255), width=s(5))
    # Folds where the neck is gathered, and a highlight down the left side.
    for x0, x1 in [(170, 162), (200, 200), (230, 238)]:
        d.line([(s(x0), s(180)), (s(x1), s(210))], fill=GOLD_DARK + (210,), width=s(3))
    d.arc([s(124), s(168), s(214), s(268)], start=120, end=200, fill=GOLD_LIGHT + (170,), width=s(5))
    # The cord around the neck, with its two ends hanging at the right.
    d.line([(s(146), s(180)), (s(254), s(180))], fill=ink, width=s(11))
    d.line([(s(148), s(180)), (s(252), s(180))], fill=CORD + (255,), width=s(6))
    d.line([(s(150), s(178)), (s(250), s(178))], fill=CORD_LIGHT + (255,), width=s(2))
    for dx, length in [(0, 40), (12, 30)]:
        x = 246 + dx
        d.line([(s(250), s(181)), (s(x), s(188)), (s(x + 4), s(188 + length))], fill=ink, width=s(8), joint="curve")
        d.line([(s(250), s(181)), (s(x), s(188)), (s(x + 4), s(188 + length))], fill=CORD + (255,), width=s(4),
               joint="curve")
        d.ellipse([s(x - 1), s(184 + length), s(x + 9), s(194 + length)], fill=CORD_LIGHT + (255,), outline=ink,
                  width=s(2))
    return layer


def main(out):
    canvas = background(BG_CENTER, BG_EDGE, shift=(0, -30))
    # Coins already spilled, behind the sack at its foot.
    coin(canvas, 100, 262, 22, 8)
    coin(canvas, 304, 258, 22, -10)
    canvas.alpha_composite(sack())
    coin(canvas, 132, 276, 20, -6)
    coin(canvas, 276, 274, 20, 12)
    # Coins on the way in: one going into the mouth, three above it.
    coin(canvas, 204, 132, 26, -12)
    coin(canvas, 258, 84, 24, 28)
    coin(canvas, 150, 78, 22, -34)
    coin(canvas, 204, 46, 19, 14)
    d = ImageDraw.Draw(canvas)
    sparkle(d, 326, 150, 9, (255, 246, 210, 255))
    sparkle(d, 72, 168, 8, (255, 240, 190, 235))
    sparkle(d, 318, 54, 7, (255, 246, 210, 235))
    sparkle(d, 86, 60, 6, (255, 240, 190, 220))
    finish(canvas, "PLUNDER", out, title_size=56, tracking=6)


if __name__ == "__main__":
    main(sys.argv[1])
