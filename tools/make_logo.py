# Usage: uv run --with pillow python tools/make_logo.py whiskey_cellar   (macOS: uses the Georgia font)
# Draws icon.png (128x128) and logo.png (250x100) for the Home Assistant app store: a tumbler of
# whiskey with a bottle behind it, cream and amber on dark brown. Drawn large, scaled down.
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(sys.argv[1])
PEAT = (58, 34, 22)
CREAM = (247, 240, 230)
AMBER = (217, 132, 38)
LIGHT_AMBER = (238, 170, 78)
COPPER = (150, 84, 40)

def bottle(d, u):
    """A bottle on a 24-unit grid: cork, neck, round shoulders and a label."""
    box = lambda x0, y0, x1, y1: tuple(int(v * u) for v in (x0, y0, x1, y1))
    d.rounded_rectangle(box(7.6, 2.6, 10.6, 4.9), radius=0.5 * u, fill=LIGHT_AMBER)
    d.rectangle(box(7.9, 5.2, 10.3, 9.5), fill=COPPER)
    d.rounded_rectangle(box(5.0, 8.2, 13.2, 20.6), radius=2.2 * u, fill=COPPER)
    d.rectangle(box(5.0, 12.2, 13.2, 17.2), fill=CREAM)

def glass(d, u):
    """A tumbler in front: a dark gap around it, cream glass, amber whiskey."""
    shape = lambda grow: [(int(x * u), int(y * u)) for x, y in (
        (10.2 - grow, 11.6 - grow), (20.2 + grow, 11.6 - grow), (19.2 + grow, 21 + grow), (11.2 - grow, 21 + grow))]
    d.polygon(shape(0.6), fill=PEAT)
    d.polygon(shape(0), fill=CREAM)
    d.polygon([(int(x * u), int(y * u)) for x, y in ((11.3, 15.0), (19.1, 15.0), (18.6, 19.7), (11.8, 19.7))], fill=AMBER)
    d.polygon([(int(x * u), int(y * u)) for x, y in ((11.0, 12.4), (19.4, 12.4), (19.15, 14.7), (11.25, 14.7))], fill=PEAT)

def icon(size):
    big = size * 8
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, big - 1, big - 1), radius=big * 0.22, fill=PEAT)
    drawing = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    bottle(ImageDraw.Draw(drawing), big / 24)
    glass(ImageDraw.Draw(drawing), big / 24)
    img.alpha_composite(drawing, (int(-big * 0.025), 0))
    return img.resize((size, size), Image.LANCZOS)

icon(128).save(OUT / "icon.png", optimize=True)

# Logo: icon + name, transparent background.
W, H, k = 250, 100, 4
logo = Image.new("RGBA", (W * k, H * k), (0, 0, 0, 0))
logo.alpha_composite(icon(80 * k), (6 * k, 10 * k))
d = ImageDraw.Draw(logo)
title = ImageFont.truetype("/System/Library/Fonts/Supplemental/Georgia Bold.ttf", 22 * k)
sub = ImageFont.truetype("/System/Library/Fonts/Supplemental/Georgia.ttf", 15 * k)
d.text((95 * k, 26 * k), "Whiskykeller", font=title, fill=(196, 118, 44))  # readable on light and dark
d.text((96 * k, 57 * k), "Whiskey Cellar", font=sub, fill=(140, 128, 120))
logo.resize((W, H), Image.LANCZOS).save(OUT / "logo.png", optimize=True)
print("ok")
