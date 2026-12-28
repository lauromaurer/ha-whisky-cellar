"""Measuring a bottle in its product picture."""

import io

import pytest
from PIL import Image

from app.cutout import NoBottle, cut_out, make_skin
from tests.bottle_pictures import bottle_picture

LABEL = (0.1, 0.5555, 0.9, 0.8889)  # of the bottle, which takes 5 to 95 % of the picture
CAP = 0.1444


@pytest.mark.parametrize("background", ["white", "#dde3ea", None])
def test_the_outline_is_measured_from_floor_to_top(background: str | None) -> None:
    outline = cut_out(bottle_picture(background=background)).outline

    assert outline[10] == pytest.approx(0.14 / 0.9, abs=0.004)  # body
    assert outline[-10] == pytest.approx(0.045 / 0.9, abs=0.004)  # neck
    assert outline[70] == pytest.approx(0.14 / 0.9, abs=0.004)
    assert all(a >= b - 0.002 for a, b in zip(outline[20:], outline[21:], strict=False))


def noisy() -> bytes:
    out = io.BytesIO()
    Image.effect_noise((600, 900), 90).convert("RGB").save(out, "PNG")
    return out.getvalue()


@pytest.mark.parametrize(
    "picture",
    [bottle_picture(beside=True), bottle_picture(height=300), noisy(), b"no picture", b""],
    ids=["with a box", "too small", "no plain background", "no picture", "empty"],
)
def test_anything_but_one_bottle_is_refused(picture: bytes) -> None:
    with pytest.raises(NoBottle):
        cut_out(picture)


def test_the_skin_keeps_the_label_and_the_cap_when_the_whisky_is_gone() -> None:
    skin = make_skin(cut_out(bottle_picture()), [LABEL], CAP)

    sheet = Image.open(io.BytesIO(skin.jpeg)).convert("L")
    width, height = (sheet.width - 16) // 2, sheet.height

    def keeps(x: float, y: float) -> bool:
        value = sheet.getpixel((width + round(x * width), round(y * height)))
        assert isinstance(value, int)
        return value > 128

    assert keeps(0.5, 0.7) and keeps(0.5, 0.05)  # label, cap
    assert not keeps(0.5, 0.5) and not keeps(0.95, 0.7)  # whisky above and beside the label
    assert skin.fill == pytest.approx(1 - 0.19 / 0.9, abs=0.02)
    assert skin.liquid is not None and skin.liquid.startswith("#c")


def test_a_label_of_nearly_the_same_colour_stays() -> None:
    skin = make_skin(cut_out(bottle_picture(label="#e0a040")), [LABEL], CAP)

    sheet = Image.open(io.BytesIO(skin.jpeg)).convert("L")
    value = sheet.getpixel(((sheet.width - 16) // 4 * 3, round(0.7 * sheet.height)))
    assert isinstance(value, int) and value > 128


def test_dark_glass_hides_the_level() -> None:
    skin = make_skin(cut_out(bottle_picture(glass="#0d3a1a")), [LABEL], CAP)

    assert (skin.fill, skin.liquid) == (None, None)
