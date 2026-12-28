"""Turns a product picture of a bottle into the skin and the outline of its 3D model.

Shops and distilleries show bottles upright, straight from the front, before a plain background or
none at all. That is enough to measure the exact outline and to use the picture itself as the
surface. Everything here is plain picture arithmetic, no AI: a picture that does not show exactly
one upright bottle is refused with NoBottle.
"""

import io
from dataclasses import dataclass
from statistics import median

from PIL import Image, ImageChops, ImageFilter, ImageStat, UnidentifiedImageError

MAX_PIXELS = 40_000_000
WORK_HEIGHT = 1400  # the skin is at most this high
MIN_HEIGHT = 380  # of the bottle in the picture; less would look worse than the drawn bottle
OUTLINE_POINTS = 121
_ALPHA_SOLID = 40
_BACKGROUND_STEP = 12  # a pixel this different from the background belongs to the bottle


class NoBottle(ValueError):
    """The picture does not show one upright bottle before a plain background."""


@dataclass(frozen=True)
class Cutout:
    skin: Image.Image  # RGBA, cropped to the bottle, its axis in the middle
    outline: list[float]  # half widths from the floor to the top, as fractions of the height


def _open(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_PIXELS:
            raise NoBottle("picture too large")
        return image.convert("RGBA")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as err:
        raise NoBottle(f"not a readable picture: {err}") from err


def _mask(image: Image.Image) -> Image.Image:
    """White where the bottle is."""
    alpha = image.getchannel("A")
    width, height = image.size
    corners = [(1, 1), (width - 2, 1), (1, height - 2), (width - 2, height - 2)]
    alpha_low = alpha.getextrema()[0]
    assert not isinstance(alpha_low, tuple)
    if alpha_low < _ALPHA_SOLID:
        return alpha.point(lambda a: 255 if a >= _ALPHA_SOLID else 0)
    rgb = image.convert("RGB")
    frame = max(2, width // 60)
    sides = [rgb.crop((0, 0, frame, height)), rgb.crop((width - frame, 0, width, height))]
    if any(max(ImageStat.Stat(side).stddev) > 9 for side in sides):
        raise NoBottle("no plain background")
    colours = [rgb.getpixel(corner) for corner in corners]
    background = tuple(int(median(channel)) for channel in zip(*colours, strict=True))
    difference = ImageChops.difference(rgb, Image.new("RGB", rgb.size, background))
    r, g, b = difference.split()
    strongest = ImageChops.lighter(ImageChops.lighter(r, g), b)
    return strongest.point(lambda d: 255 if d > _BACKGROUND_STEP else 0).filter(ImageFilter.MedianFilter(5))


def _smooth(values: list[float], reach: int) -> list[float]:
    return [median(values[max(0, i - reach) : i + reach + 1]) for i in range(len(values))]


def cut_out(data: bytes) -> Cutout:
    image = _open(data)
    if image.height > 2 * WORK_HEIGHT:
        image.thumbnail((image.width, 2 * WORK_HEIGHT), Image.Resampling.LANCZOS)
    mask = _mask(image)
    box = mask.getbbox()
    if box is None:
        raise NoBottle("empty picture")
    image, mask = image.crop(box), mask.crop(box)
    if image.height < MIN_HEIGHT:
        raise NoBottle(f"bottle only {image.height} pixels high")
    if image.height > WORK_HEIGHT:
        size = (max(1, round(image.width * WORK_HEIGHT / image.height)), WORK_HEIGHT)
        image, mask = image.resize(size, Image.Resampling.LANCZOS), mask.resize(size)
    width, height = image.size
    if not 0.14 <= width / height <= 0.72:
        raise NoBottle(f"not the shape of a bottle ({width} x {height})")

    lefts: list[float] = []
    rights: list[float] = []
    for y in range(height):
        row = mask.crop((0, y, width, y + 1)).getbbox()
        if row is None:  # a gap: several things above each other
            raise NoBottle("not one connected bottle")
        lefts.append(row[0])
        rights.append(row[2])
    lefts, rights = _smooth(lefts, 3), _smooth(rights, 3)
    middle = median((a + b) / 2 for a, b in zip(lefts, rights, strict=True))
    uneven = sum(abs((a + b) / 2 - middle) for a, b in zip(lefts, rights, strict=True)) / height
    if uneven > 0.03 * width:  # a box, a glass or a second bottle beside it
        raise NoBottle("not symmetric")
    halves = [(b - a) / 2 for a, b in zip(lefts, rights, strict=True)]
    body = median(sorted(halves)[height // 2 :])
    top = median(halves[int(height * 0.04) : int(height * 0.1)])
    if top > 0.8 * body:
        raise NoBottle("no neck")
    # A shadow on the floor is wider than the bottle standing on it.
    foot = round(median(halves[int(height * 0.9) : int(height * 0.95)]))
    for y in range(int(height * 0.95), height):
        halves[y] = min(halves[y], foot)

    reach = max(halves)
    skin = image.crop((round(middle - reach), 0, round(middle + reach), height))
    points = []
    for i in range(OUTLINE_POINTS):
        row_at = round((height - 1) * (1 - i / (OUTLINE_POINTS - 1)))
        points.append(round(halves[row_at] / height, 4))
    return Cutout(skin, points)


# --- The skin ---------------------------------------------------------------

# The skin file holds three pictures side by side: the bottle, where it is printed or covered
# (white = keep it when the whisky is gone), and the bottle's plain colour at each height.
PLAIN_STRIP = 16
_FLANK = 0.13  # of the width on each side
_EDGE = 0.94  # beyond this share of the width the glass is too dark to judge its colour

Box = tuple[float, float, float, float]  # left, top, right, bottom as fractions of the skin


@dataclass(frozen=True)
class Skin:
    jpeg: bytes
    fill: float | None  # height of the whisky in the picture; None if the glass hides it
    liquid: str | None  # colour of the whisky as seen, hex


def _pixels(box: Box, size: tuple[int, int]) -> tuple[int, int, int, int]:
    width, height = size
    left, top, right, bottom = box
    return round(left * width), round(top * height), round(right * width), round(bottom * height)


def _between(channel: Image.Image, low: float, high: float) -> Image.Image:
    return channel.point(lambda v: 255 if low <= v <= high else 0)


def _hue_near(hue: Image.Image, wanted: int, reach: int) -> Image.Image:
    return hue.point(lambda h: 255 if min((h - wanted) % 256, (wanted - h) % 256) <= reach else 0)


def make_skin(cutout: Cutout, labels: list[Box], cap_bottom: float) -> Skin:
    """`labels` = opaque labels, `cap_bottom` = lower edge of closure and capsule (0 = top of the picture)."""
    on_white = Image.new("RGBA", cutout.skin.size, "#f4f4f2")
    on_white.alpha_composite(cutout.skin)
    picture = _to_the_edges(on_white.convert("RGB"), cutout)
    width, height = picture.size
    hue, saturation, value = picture.convert("HSV").split()

    # What is certainly glass: below the cap, not at the edges, no label.
    covered = Image.new("L", picture.size, 0)
    cap_row = max(1, round(cap_bottom * height))
    covered.paste(255, (0, 0, width, cap_row))
    for box in labels:
        covered.paste(255, _pixels(box, picture.size))
    free = ImageChops.invert(covered)
    inside = round(width * (1 - _EDGE) / 2)
    free.paste(0, (0, 0, inside, height))
    free.paste(0, (width - inside, 0, width, height))

    # Whisky seen through clear glass is amber: hue 5 to 55 degrees, strong colour.
    amber = ImageChops.multiply(_between(hue, 3, 39), _between(saturation, 110, 255))
    amber = ImageChops.multiply(amber, _between(value, 60, 255))
    sure = ImageChops.multiply(amber, free)
    # The body's middle, where there is most to see; the label may leave little of it.
    amount = ImageStat.Stat(sure).sum[0] / 255
    fill: float | None = None
    liquid: str | None = None
    keep = covered
    if amount > 0.02 * width * height:
        shade = int(ImageStat.Stat(hue, sure).median[0])
        depth = ImageStat.Stat(saturation, sure).median[0]
        colour = ImageStat.Stat(picture, sure).median
        liquid = "#" + "".join(f"{int(c):02x}" for c in colour)
        whisky = ImageChops.multiply(_hue_near(hue, shade, 14), _between(saturation, 0.5 * depth, 255))
        dark = _between(value, 0, 70)  # shadows at the edges have no reliable hue
        seen = ImageChops.lighter(whisky, amber)
        whisky = ImageChops.lighter(seen, dark)
        # Pale streaks along the sides are reflections; in the middle they would be print.
        for y in range(cap_row, height):
            half = _row_share(cutout, y) * width / 2
            flank = round(2 * half * _FLANK)
            whisky.paste(255, (0, y, round(width / 2 - half) + flank, y + 1))
            whisky.paste(255, (round(width / 2 + half) - flank, y, width, y + 1))
        # Inside a label box only what is exactly like the whisky around a torn or shaped label counts.
        strict = ImageChops.multiply(_hue_near(hue, shade, 8), _between(saturation, 0.85 * depth, 255))
        # Letters of that colour are too thin to stay.
        strict = strict.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(9))
        glass = Image.composite(strict, whisky, covered)
        glass.paste(0, (0, 0, width, cap_row))
        keep = ImageChops.invert(glass).filter(ImageFilter.MedianFilter(3))
        # From the cap down: the first height at which most of the glass has whisky behind it.
        run = max(4, height // 25)
        full = 0
        for y in range(cap_row + height // 100, height):
            share = ImageStat.Stat(seen.crop((0, y, width, y + 1))).mean[0] / 255
            full = full + 1 if share > 0.4 * _row_share(cutout, y) else 0
            if full == run:  # a stripe on the capsule is no whisky
                fill = round(1 - (y - run + 1) / height, 4)
                break
        # Above the whisky there is only glass.
        if fill is not None:
            keep.paste(0, (0, cap_row, width, round((1 - fill) * height)))
            for box in labels:
                left, top, right, bottom = _pixels(box, picture.size)
                line = round((1 - fill) * height)
                if top < line:
                    keep.paste(255, (left, top, right, min(bottom, line)))

    plain = _plain(picture, keep, cutout, cap_row)
    sheet = Image.new("RGB", (2 * width + PLAIN_STRIP, height))
    sheet.paste(picture, (0, 0))
    sheet.paste(keep.filter(ImageFilter.GaussianBlur(0.7)).convert("RGB"), (width, 0))
    sheet.paste(plain, (2 * width, 0))
    out = io.BytesIO()
    sheet.save(out, "JPEG", quality=90, subsampling=0, optimize=True)
    return Skin(out.getvalue(), fill, liquid)


def _pixel(picture: Image.Image, x: int, y: int) -> tuple[int, ...]:
    colour = picture.getpixel((x, y))
    assert isinstance(colour, tuple)
    return colour


def _to_the_edges(picture: Image.Image, cutout: Cutout) -> Image.Image:
    """Continue the bottle's edge colours outwards, so that no background shows at the edge of the model."""
    width, height = picture.size
    result = picture.copy()
    for y in range(height):
        half = _row_share(cutout, y) * width / 2
        inset = max(2, round(half * 0.025))
        left, right = round(width / 2 - half) + inset, round(width / 2 + half) - inset - 1
        if left >= right:
            continue
        result.paste(_pixel(picture, left, y), (0, y, left, y + 1))
        result.paste(_pixel(picture, right, y), (right + 1, y, width, y + 1))
    return result


def _row_share(cutout: Cutout, y: int) -> float:
    """How much of the skin's width the bottle takes at a row."""
    points = cutout.outline
    at = max(0.0, (1 - y / max(1, cutout.skin.height - 1)) * (len(points) - 1))
    low = min(len(points) - 2, int(at))
    return (points[low] + (points[low + 1] - points[low]) * (at - low)) / max(points)


def _plain(picture: Image.Image, keep: Image.Image, cutout: Cutout, cap_row: int) -> Image.Image:
    """The colour of glass and whisky at each height, without labels: for the back of the bottle."""
    width, height = picture.size
    glass = ImageChops.invert(keep)
    colours: list[tuple[int, int, int] | None] = []
    step = 4
    for y in range(0, height, step):
        half = 0.7 * _row_share(cutout, y) * width / 2
        row = (round(width / 2 - half), y, round(width / 2 + half), min(height, y + step))
        mask = Image.new("L", (row[2] - row[0], row[3] - row[1]), 255) if y < cap_row else glass.crop(row)
        if ImageStat.Stat(mask).mean[0] < 0.12 * 255:
            colours.append(None)
            continue
        r, g, b = (int(c) for c in ImageStat.Stat(picture.crop(row), mask).median)
        colours.append((r, g, b))
    # Next to a label only a sliver of glass shows, often a reflection: the body gets one calm colour.
    body = [c for i, c in enumerate(colours) if c and len(colours) * 0.4 < i < len(colours) * 0.93]
    if body:
        calm = tuple(median(channel) for channel in zip(*body, strict=True))
        for i, colour in enumerate(colours):
            weight = 0.75 * min(1.0, max(0.0, (i / len(colours) - 0.33) / 0.08, 0.0)) if i < len(colours) * 0.93 else 0.0
            if colour and weight:
                r, g, b = (round(a + (c - a) * weight) for a, c in zip(colour, calm, strict=True))
                colours[i] = (r, g, b)
    known = [i for i, colour in enumerate(colours) if colour]
    column = Image.new("RGB", (1, len(colours)))
    for i in range(len(colours)):
        nearest = min(known, key=lambda k: abs(k - i)) if known else 0
        column.putpixel((0, i), colours[nearest] or (40, 40, 40))
    return column.resize((PLAIN_STRIP, height), Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(5))
