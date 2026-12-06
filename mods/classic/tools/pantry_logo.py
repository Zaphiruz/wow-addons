"""Draws the Pantry logo: a gold storage jar on a shelf, full to the lid.

Usage: python pantry_logo.py out.png   (needs Pillow)
"""
import sys
from PIL import Image, ImageDraw, ImageFilter

from badge import W, s, INK, GOLD_LIGHT, GOLD_DARK, gold_fill, background, sparkle, finish

BG_CENTER = (46, 128, 96)
BG_EDGE = (8, 36, 30)

CX = 200
LID_TOP, LID_BOTTOM = 62, 88        # the lid, wider than the neck
NECK_BOTTOM = 104
BODY_TOP, BODY_BOTTOM = 100, 246    # the jar itself
BODY_HALF, NECK_HALF, LID_HALF = 76, 50, 60
SHELF_TOP, SHELF_BOTTOM = 246, 262
SHELF_HALF = 128


def box(half, top, bottom):
    return [s(CX - half), s(top), s(CX + half), s(bottom)]


def jar():
    """A lidded jar standing on a shelf, in gold with a dark outline."""
    shape = Image.new("L", (W, W), 0)
    d = ImageDraw.Draw(shape)
    d.rounded_rectangle(box(BODY_HALF, BODY_TOP, BODY_BOTTOM), radius=s(30), fill=255)
    d.rectangle(box(NECK_HALF, LID_BOTTOM - 4, NECK_BOTTOM + 8), fill=255)
    d.rounded_rectangle(box(LID_HALF, LID_TOP, LID_BOTTOM), radius=s(9), fill=255)
    d.rounded_rectangle(box(14, LID_TOP - 14, LID_TOP + 4), radius=s(7), fill=255)   # the lid's knob
    d.rounded_rectangle(box(SHELF_HALF, SHELF_TOP, SHELF_BOTTOM), radius=s(5), fill=255)

    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    shadow = shape.filter(ImageFilter.GaussianBlur(s(7)))
    layer.paste((0, 0, 0, 150), (s(4), s(9)), shadow)
    outline = shape.filter(ImageFilter.MaxFilter(2 * s(3) + 1))
    layer.paste(INK + (255,), (0, 0), outline)
    gold = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gold_fill(gold, shape, (s(LID_TOP - 14), s(SHELF_BOTTOM)))
    layer = Image.alpha_composite(layer, gold)

    d = ImageDraw.Draw(layer)
    ink = INK + (255,)
    # Where the lid, the neck and the shelf meet the jar.
    d.rounded_rectangle(box(LID_HALF, LID_TOP, LID_BOTTOM), radius=s(9), outline=ink, width=s(2.5))
    d.line([s(CX - NECK_HALF), s(NECK_BOTTOM), s(CX + NECK_HALF), s(NECK_BOTTOM)], fill=ink, width=s(2.5))
    d.line([s(CX - SHELF_HALF + 4), s(SHELF_TOP), s(CX + SHELF_HALF - 4), s(SHELF_TOP)], fill=ink, width=s(2.5))
    # A label, with two lines of writing on it.
    d.rounded_rectangle(box(46, 148, 206), radius=s(6), fill=GOLD_LIGHT + (235,), outline=ink, width=s(2.5))
    d.line([s(CX - 28), s(168), s(CX + 28), s(168)], fill=GOLD_DARK + (255,), width=s(4))
    d.line([s(CX - 28), s(186), s(CX + 12), s(186)], fill=GOLD_DARK + (255,), width=s(4))
    # A shine down the jar's left side.
    d.line([s(CX - BODY_HALF + 13), s(BODY_TOP + 30), s(CX - BODY_HALF + 13), s(BODY_BOTTOM - 34)],
           fill=GOLD_LIGHT + (200,), width=s(4))
    return layer


def main(out):
    canvas = background(BG_CENTER, BG_EDGE, shift=(0, -30))
    canvas.alpha_composite(jar())
    d = ImageDraw.Draw(canvas)
    sparkle(d, 326, 78, 9, (255, 246, 210, 255))
    sparkle(d, 70, 108, 7, (255, 240, 190, 235))
    sparkle(d, 334, 204, 7, (255, 246, 210, 235))
    finish(canvas, "PANTRY", out, title_y=326, title_size=50, tracking=6)


if __name__ == "__main__":
    main(sys.argv[1])
