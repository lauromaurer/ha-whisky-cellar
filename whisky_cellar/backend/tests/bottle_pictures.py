"""Product pictures drawn for the tests: a made-up bottle before a plain background."""

import io

from PIL import Image, ImageDraw

WHISKY = "#c8641e"
PAPER = "#f2ead6"


def bottle_picture(
    height: int = 800, background: str | None = "white", glass: str = WHISKY, beside: bool = False, form: str = "PNG",
    label: str = PAPER,
) -> bytes:
    """A bottle as high as the picture allows; `beside` = a gift box next to it, `background` None = see-through."""
    size = (height, height)
    image = Image.new("RGBA", size, background or (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    x, h = height // 2, height
    body, neck = 0.14 * h, 0.045 * h
    draw.rectangle((x - neck, 0.05 * h, x + neck, 0.18 * h), fill="#1b3a2a")  # cap
    draw.rectangle((x - neck, 0.18 * h, x + neck, 0.24 * h), fill="#d9ddda")  # empty glass
    draw.rectangle((x - neck, 0.24 * h, x + neck, 0.36 * h), fill=glass)
    draw.polygon([(x - neck, 0.3 * h), (x + neck, 0.3 * h), (x + body, 0.42 * h), (x - body, 0.42 * h)], fill=glass)
    draw.rectangle((x - body, 0.42 * h, x + body, 0.95 * h), fill=glass)
    draw.rectangle((x - 0.8 * body, 0.55 * h, x + 0.8 * body, 0.85 * h), fill=label)
    if beside:
        draw.rectangle((x + body + 5, 0.1 * h, x + 3 * body, 0.95 * h), fill="#225533")
    out = io.BytesIO()
    (image if form == "PNG" else image.convert("RGB")).save(out, form)
    return out.getvalue()
