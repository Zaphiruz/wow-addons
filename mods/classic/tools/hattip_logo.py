"""Draws the Hattip logo: a gold hat with a feather, lifted off in a tip of thanks.

Usage: python hattip_logo.py out.png   (needs Pillow)
"""
import sys
from PIL import Image, ImageDraw, ImageFilter

from badge import W, s, INK, GOLD_LIGHT, GOLD_DARK, gold_fill, background, sparkle, finish

BG_CENTER = (36, 118, 110)
BG_EDGE = (6, 28, 34)
BAND = (120, 30, 40)
FEATHER = (246, 240, 224)
FEATHER_SHADE = (196, 186, 160)

CX, CY = 200, 150  # centre of the hat


def hat():
    """A wide-brimmed hat drawn level around the centre, then tilted as if being tipped."""
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))

    def P(x, y):
        return (s(CX + x), s(CY + y))

    brim = [P(-118, 18), P(118, 62)]
    crown = [P(-62, -66), P(62, 52)]

    shape = Image.new("L", (W, W), 0)
    d = ImageDraw.Draw(shape)
    d.ellipse(brim, fill=255)
    d.rounded_rectangle(crown, radius=s(34), fill=255)

    shadow = shape.filter(ImageFilter.GaussianBlur(s(7)))
    layer.paste((0, 0, 0, 150), (s(4), s(9)), shadow)
    gold = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gold_fill(gold, shape, (s(CY - 66), s(CY + 62)))
    layer = Image.alpha_composite(layer, gold)

    d = ImageDraw.Draw(layer)
    ink = INK + (255,)
    lw = s(3.5)
    # The brim, in front of the crown: its outline, and a darker underside.
    d.ellipse(brim, outline=ink, width=lw)
    d.arc([P(-104, 26), P(104, 58)], start=10, end=170, fill=GOLD_DARK + (200,), width=s(3))
    # The crown: sides and top, open at the bottom where it meets the brim.
    d.arc([P(-62, -66), P(6, 2)], start=180, end=270, fill=ink, width=lw)
    d.arc([P(-6, -66), P(62, 2)], start=270, end=360, fill=ink, width=lw)
    d.line([P(-28, -66), P(28, -66)], fill=ink, width=lw)
    d.line([P(-62, -34), P(-62, 30)], fill=ink, width=lw)
    d.line([P(62, -34), P(62, 30)], fill=ink, width=lw)
    # A dent in the top, and the band.
    d.arc([P(-30, -78), P(30, -50)], start=20, end=160, fill=GOLD_DARK + (220,), width=s(3))
    d.rounded_rectangle([P(-62, 8), P(62, 30)], radius=s(3), fill=BAND + (255,), outline=ink, width=s(3))
    d.line([P(-58, 13), P(58, 13)], fill=(190, 70, 80, 255), width=s(2))
    d.line([P(-44, -52), P(-44, 2)], fill=GOLD_LIGHT + (150,), width=s(4))   # highlight

    # A feather tucked into the band, sweeping up and back.
    feather = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    df = ImageDraw.Draw(feather)
    df.ellipse([P(30, -112), P(66, 22)], fill=FEATHER + (255,), outline=ink, width=s(3))
    df.line([P(48, -104), P(48, 26)], fill=FEATHER_SHADE + (255,), width=s(3))
    for y in range(-90, 10, 14):
        df.line([P(48, y + 10), P(36, y)], fill=FEATHER_SHADE + (255,), width=s(2))
        df.line([P(48, y + 10), P(60, y)], fill=FEATHER_SHADE + (255,), width=s(2))
    feather = feather.rotate(-24, resample=Image.BICUBIC, center=P(48, 20))
    layer = Image.alpha_composite(layer, feather)
    d = ImageDraw.Draw(layer)
    d.ellipse([P(40, 10), P(56, 26)], fill=GOLD_LIGHT + (255,), outline=ink, width=s(2.5))  # the pin holding it

    return layer.rotate(16, resample=Image.BICUBIC, center=(s(CX), s(CY)))


def lift():
    """Short curved strokes under the hat: it has just been lifted."""
    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i, (x0, y0, x1, y1) in enumerate([(86, 214, 150, 246), (150, 226, 230, 262), (236, 222, 300, 250)]):
        alpha = 230 - i * 20
        d.arc([s(x0), s(y0), s(x1), s(y1)], start=20, end=160, fill=INK + (alpha,), width=s(8))
        d.arc([s(x0), s(y0), s(x1), s(y1)], start=24, end=156, fill=GOLD_LIGHT + (alpha,), width=s(4))
    return layer


def main(out):
    canvas = background(BG_CENTER, BG_EDGE, shift=(0, -30))
    canvas.alpha_composite(lift())
    canvas.alpha_composite(hat())
    d = ImageDraw.Draw(canvas)
    sparkle(d, 78, 84, 10, (255, 246, 210, 255))
    sparkle(d, 322, 70, 7, (255, 240, 190, 235))
    sparkle(d, 330, 196, 8, (255, 246, 210, 235))
    finish(canvas, "HATTIP", out, title_size=58, tracking=6)


if __name__ == "__main__":
    main(sys.argv[1])
