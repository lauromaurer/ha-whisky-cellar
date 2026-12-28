"""Measuring a bottle and joining its labels from photos taken while it was turned."""

import io
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.around import MIN_PHOTOS, Bottle, NotRound, measure, opaque_in, outline_of, sheet_of
from app.main import Settings, create_app
from tests.fake_anthropic import VALID_KEY, FakeAnthropic
from tests.helpers import JPEG, new_whisky
from tests.turntable import BACK, CAP, FRONT, boxes, photo, radius, shots, wrapping

SIZE = (750, 1000)
TAKEN = shots(8, seed=2, clockwise=False)


@pytest.fixture(scope="module")
def photos() -> list[bytes]:
    return [photo(shot, SIZE) for shot in TAKEN]


@pytest.fixture(scope="module")
def bottle(photos: list[bytes]) -> Bottle:
    return measure(photos, boxes(TAKEN, SIZE))


def label(place: tuple[float, float, float, float], room: float = 0) -> tuple[float, float, float, float]:
    left, bottom, right, top = place
    return ((left + 180) / 360 - room, 1 - top - room, (right + 180) / 360 + room, 1 - bottom + room)


def test_the_outline_is_found_before_a_cluttered_background(bottle: Bottle) -> None:
    outline = np.array(outline_of(bottle))

    off = np.abs(outline - radius(np.linspace(0, 1, len(outline))))
    assert off.mean() < 0.003
    assert np.percentile(off, 90) < 0.008


def test_the_turns_are_found_although_they_are_uneven_and_the_other_way(bottle: Bottle) -> None:
    wanted = np.array([shot.turn for shot in TAKEN])

    off = (bottle.turns - wanted + 180) % 360 - 180
    assert np.abs(off).max() < 4


def test_the_labels_are_joined_without_steps(bottle: Bottle) -> None:
    places = [label(FRONT), label((BACK[0], BACK[1], 180, BACK[3])), label((-180, BACK[1], BACK[2] - 360, BACK[3]))]
    opaque = opaque_in(sheet_of(bottle), places, 1 - CAP)

    sheet = sheet_of(bottle, opaque)

    # Compared with the label that was printed, allowing for a small shift of the whole.
    height, width = sheet.shape[:2]
    real = np.asarray(wrapping().convert("RGB").resize((width, height)), dtype=float).mean(axis=2)
    left, top, right, bottom = label(FRONT, -0.01)
    rows, columns = slice(round(top * height), round(bottom * height)), slice(round(left * width), round(right * width))
    wanted = real[rows, columns]

    def like(down: int, aside: int) -> float:
        found = np.roll(sheet.mean(axis=2), (down, aside), (0, 1))[rows, columns]
        return float(np.corrcoef(wanted.ravel(), found.ravel())[0, 1])

    assert max(like(down, aside) for down in range(-16, 17, 4) for aside in range(-12, 13, 3)) > 0.75
    paper = sheet[rows, columns].mean(axis=2)
    bright = np.array([np.percentile(column, 90) for column in np.array_split(paper, 12, axis=1)])
    assert bright.std() / bright.mean() < 0.06  # the lamp stood on one side


def test_glass_in_the_corners_of_a_box_is_left_out() -> None:
    sheet = np.full((400, 600, 3), (190.0, 105, 30))
    y, x = np.mgrid[0:400, 0:600]
    sheet[((x - 300) / 100) ** 2 + ((y - 200) / 80) ** 2 < 1] = (240, 230, 210)  # an oval label

    opaque = opaque_in(sheet, [(200 / 600, 0.3, 400 / 600, 0.7)], 0.1)

    assert opaque[200, 300] and opaque[10, 10]
    assert not opaque[124, 206] and not opaque[200, 100]


def test_a_box_that_is_too_small_keeps_the_paper() -> None:
    sheet = np.full((400, 600, 3), (190.0, 105, 30))
    sheet[100:300, 200:400] = (240, 230, 210)
    sheet[150:250:20, 220:380] = (40, 30, 30)  # lines of print

    opaque = opaque_in(sheet, [(0.36, 0.3, 0.64, 0.7)], 0.1)

    assert opaque[125:275, 220:380].all()


def test_a_box_around_the_seam_reaches_both_edges() -> None:
    sheet = np.full((400, 600, 3), (190.0, 105, 30))
    sheet[100:300, :60] = sheet[100:300, 540:] = (240, 230, 210)

    opaque = opaque_in(sheet, [(0, 0.25, 0.1, 0.75), (0.9, 0.25, 1, 0.75)], 0.1)

    assert opaque[105:295, :55].all() and opaque[105:295, 545:].all() and not opaque[200, 300]


def test_boxes_without_a_bottle_are_refused(photos: list[bytes]) -> None:
    with pytest.raises(NotRound):
        measure(photos, [(0.1, 0.1, 0.9, 0.2)] * 8)


# --- through the API ----------------------------------------------------------


def percent(box: tuple[float, float, float, float]) -> str:
    return ", ".join(f"{100 * side:.1f}" for side in box)


@pytest.fixture
def claude() -> FakeAnthropic:
    answer = {f"box_{i}": percent(box) for i, box in enumerate(boxes(TAKEN, SIZE), 1)}
    answer |= {"section": "round", "glass": "clear", "cap_bottom": "13.9", "liquid": "#be691e", "label_colour": "#efe4c8"}
    answer |= {f"label_{i}": "" for i in range(2, 7)} | {"label_1": percent(label(FRONT))}
    return FakeAnthropic(answer)


def cellar(tmp_path: Path, claude: FakeAnthropic, limit: int = 30) -> TestClient:
    settings = Settings("0", tmp_path / "static", tmp_path / "cellar.db", media_dir=tmp_path / "media", ai_daily_limit=limit)
    client = TestClient(create_app(settings, anthropic_transport=claude.transport()))
    body = {"enabled": True, "provider": "anthropic", "anthropic_model": "claude-haiku-5-5", "anthropic_api_key": VALID_KEY}
    assert client.put("/api/ai-settings", json=body).status_code == 200
    return client


def upload(client: TestClient, photos: list[bytes]) -> list[str]:
    headers = {"Content-Type": "image/jpeg"}
    return [client.post("/api/labels/drafts", content=data, headers=headers).json()["draft"] for data in photos]


def files(tmp_path: Path) -> list[str]:
    return sorted(path.name for path in (tmp_path / "media/whisky_cellar/labels").glob("*"))


def test_a_bottle_from_photos_around_it(tmp_path: Path, claude: FakeAnthropic, photos: list[bytes]) -> None:
    client = cellar(tmp_path, claude)
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    response = client.post(f"{url}/photos-around", json={"drafts": upload(client, photos)})

    assert (response.status_code, response.json()["look_status"]) == (202, "pending")
    whisky = client.get(url).json()
    look, model = whisky["look"], whisky["look"]["model"]
    assert (whisky["look_status"], model["around"], model["source"]) == ("ok", True, "")
    assert look["body_width"] == pytest.approx(0.28, abs=0.015)
    assert look["label_wrap"] == pytest.approx(130 / 360, abs=0.01)
    assert (model["cap"], look["liquid"]) == (0.861, "#be691e")
    assert len(claude.requests) == 2
    assert files(tmp_path) == [model["skin"]]  # the photos are not kept
    skin = Image.open(io.BytesIO(client.get(f"/api/whiskies/skins/{model['skin']}").content)).convert("L")
    width = skin.width // 2
    kept = [skin.getpixel((width + round(x * width), round(y * skin.height))) for x, y in ((0.5, 0.65), (0.5, 0.05), (0.8, 0.65), (0.5, 0.3))]
    assert [isinstance(value, int) and value > 128 for value in kept] == [True, True, False, False]


@pytest.mark.parametrize("problem", ["square", "no bottle", "no photo"])
def test_photos_that_do_not_work_leave_the_look_as_it_was(tmp_path: Path, claude: FakeAnthropic, photos: list[bytes], problem: str) -> None:
    assert claude.answer is not None
    if problem == "square":
        claude.answer["section"] = "square"
    elif problem == "no bottle":
        claude.answer["box_3"] = ""
    client = cellar(tmp_path, claude)
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    client.post(f"{url}/photos-around", json={"drafts": upload(client, photos if problem != "no photo" else [JPEG] * 8)})

    whisky = client.get(url).json()
    assert (whisky["look_status"], whisky["look"], files(tmp_path)) == ("failed", None, [])


def test_after_the_daily_limit_the_photos_can_be_sent_again(tmp_path: Path, claude: FakeAnthropic, photos: list[bytes]) -> None:
    client = cellar(tmp_path, claude, limit=0)
    url = f"/api/whiskies/{new_whisky(client)['id']}"
    drafts = upload(client, photos)

    client.post(f"{url}/photos-around", json={"drafts": drafts})

    assert client.get(url).json()["look_status"] == "limit"
    assert files(tmp_path) == sorted(drafts)


def test_only_uploaded_photos_and_enough_of_them(tmp_path: Path, claude: FakeAnthropic) -> None:
    client = cellar(tmp_path, claude)
    url = f"/api/whiskies/{new_whisky(client)['id']}/photos-around"

    assert client.post(url, json={"drafts": ["../cellar.db"] * MIN_PHOTOS}).status_code == 422
    assert client.post(url, json={"drafts": upload(client, [JPEG] * (MIN_PHOTOS - 1))}).status_code == 422
