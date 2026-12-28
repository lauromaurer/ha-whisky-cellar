"""Seam: the 3D look the AI builds from a bottle's photos: tidying its loose answer
(pure), and the one AI call, with Home Assistant faked at the HTTP boundary."""

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.ai import AiConfig, AiService, AiServiceConfig, AiSettingsStore
from app.db import Database
from app.ha import SUPERVISOR_CORE_API, HomeAssistantClient
from app.look import BottleLook, Crop, LookOutcome, build_look, tidy_look
from tests.fake_anthropic import VALID_KEY, FakeAnthropic
from tests.fake_ha import FakeHomeAssistant, ha_client, in_ha
from tests.helpers import JPEG, new_whisky

LOOK_TASK = "whisky cellar bottle look"

AI_LOOK = {
    "section": "round",
    "body_width": "28",
    "shoulder_height": "60",
    "neck_height": "72",
    "neck_width": "11",
    "shoulder_round": "80",
    "glass": "green",
    "liquid": "#C27A2C",
    "cap": "cork",
    "cap_colour": "#101010",
    "label_bottom": "10",
    "label_top": "45",
    "label_wrap": "50",
    "label_colour": "#f4ead0",
    "front_left": "20",
    "front_top": "40",
    "front_right": "80",
    "front_bottom": "90",
    "back_left": "5",
    "back_top": "10",
    "back_right": "95",
    "back_bottom": "85",
    "bottle_left": "",
    "bottle_right": "",
}


def tidied(**answers: Any) -> BottleLook:
    look = tidy_look(AI_LOOK | answers)
    assert look is not None
    return look


def test_a_complete_answer_becomes_a_look_in_fractions() -> None:
    assert tidied() == BottleLook(
        section="round",
        body_width=0.28,
        shoulder_height=0.6,
        neck_height=0.72,
        neck_width=0.11,
        shoulder_round=0.8,
        glass="green",
        liquid="#c27a2c",
        cap="cork",
        cap_colour="#101010",
        label_bottom=0.1,
        label_top=0.45,
        label_wrap=0.5,
        label_colour="#f4ead0",
        front_crop=Crop(left=0.2, top=0.4, right=0.8, bottom=0.9),
        back_crop=Crop(left=0.05, top=0.1, right=0.95, bottom=0.85),
    )


@pytest.mark.parametrize(
    ("answer", "value"),
    [("28 %", 0.28), ("28,5%", 0.285), ("about 30", 0.3), ("0.31", 0.31), ("5", 0.2), ("95", 0.7)],
)
def test_sizes_are_read_loosely_and_kept_in_range(answer: str, value: float) -> None:
    assert tidied(body_width=answer).body_width == value


@pytest.mark.parametrize("answer", ["", "unknown", "450", "-20", None])
def test_an_unusable_size_falls_back_to_a_usual_bottle(answer: str | None) -> None:
    assert tidied(body_width=answer).body_width == 0.28


def test_every_field_falls_back_on_its_own() -> None:
    look = tidy_look({"glass": "brown"})

    assert look is not None
    assert look.glass == "brown"
    assert look.section == "round"
    assert look.front_crop is None and look.back_crop is None


@pytest.mark.parametrize("answer", [{}, {name: "" for name in AI_LOOK}, {name: "red" for name in AI_LOOK}])
def test_an_answer_with_nothing_usable_is_no_look(answer: dict[str, str]) -> None:
    assert tidy_look(answer) is None


@pytest.mark.parametrize(
    ("shoulder", "neck"),
    [("72", "60"), ("60", "60"), ("90", "95"), ("10", "20"), ("88", ""), ("", "50"), ("85", "85"), ("", "10")],
)
def test_the_neck_always_begins_above_the_shoulder(shoulder: str, neck: str) -> None:
    look = tidied(shoulder_height=shoulder, neck_height=neck)

    assert 0.35 <= look.shoulder_height < look.neck_height <= 0.92


def test_swapped_heights_are_put_in_order() -> None:
    look = tidied(shoulder_height="72", neck_height="60", label_bottom="45", label_top="10")

    assert (look.shoulder_height, look.neck_height) == (0.6, 0.72)
    assert (look.label_bottom, look.label_top) == (0.1, 0.45)


@pytest.mark.parametrize(("bottom", "top"), [("30", "90"), ("55", "70"), ("30", "31"), ("", "50"), ("80", "90")])
def test_the_label_stays_on_the_straight_body(bottom: str, top: str) -> None:
    look = tidied(label_bottom=bottom, label_top=top)

    assert 0 <= look.label_bottom < look.label_top <= look.shoulder_height


def test_the_neck_is_narrower_than_the_body() -> None:
    look = tidied(body_width="20", neck_width="30")

    assert look.neck_width < look.body_width


@pytest.mark.parametrize(
    ("field", "answer", "value"),
    [
        ("section", "Square", "square"),
        ("section", "eckig", "square"),
        ("section", "rund", "round"),
        ("glass", "dark green", "green"),
        ("glass", "Klarglas", "clear"),
        ("glass", "amber", "brown"),
        ("glass", "blau", "blue"),
        ("glass", "purple", "clear"),
        ("cap", "screw cap", "screw"),
        ("cap", "Schraubverschluss", "screw"),
        ("cap", "red wax", "wax"),
        ("cap", "Korken", "cork"),
    ],
)
def test_words_are_mapped_to_the_known_values(field: str, answer: str, value: str) -> None:
    assert getattr(tidied(**{field: answer}), field) == value


@pytest.mark.parametrize(
    ("answer", "colour"),
    [("#A1B2C3", "#a1b2c3"), ("a1b2c3", "#a1b2c3"), ("#fa0", "#ffaa00"), ("gold", None), ("#12345", None),
     ("#gg0000", None), ("url(x)", None)],
)
def test_colours_must_be_hex(answer: str, colour: str | None) -> None:
    assert tidied(liquid=answer).liquid == (colour or tidied(liquid="").liquid)


@pytest.mark.parametrize(
    ("left", "top", "right", "bottom", "crop"),
    [
        ("80", "90", "20", "40", (0.2, 0.4, 0.8, 0.9)),  # corners swapped
        ("0.2", "0.4", "0.8", "0.9", (0.2, 0.4, 0.8, 0.9)),  # fractions instead of percent
        ("-3", "0", "104", "100", (0, 0, 1, 1)),  # a bit outside the photo
        ("20", "40", "24", "90", None),  # too narrow
        ("20", "40", "80", "44", None),  # too flat
        ("20", "40", "25", "45", (0.2, 0.4, 0.25, 0.45)),  # 5 % is just enough
        ("20", "40", "", "90", None),
        ("", "", "", "", None),
    ],
)
def test_a_crop_is_complete_ordered_and_large_enough(
    left: str, top: str, right: str, bottom: str, crop: tuple[float, float, float, float] | None
) -> None:
    look = tidied(front_left=left, front_top=top, front_right=right, front_bottom=bottom)

    found = look.front_crop
    assert (found and (found.left, found.top, found.right, found.bottom)) == crop


@pytest.mark.parametrize(
    "change",
    [
        {"body_width": 0.9},
        {"neck_height": 0.5},  # below the shoulder
        {"label_top": 0.05},  # below its bottom
        {"liquid": "gold"},
        {"cap": "crown"},
        {"unknown": 1},
        {"front_crop": {"left": 0.8, "top": 0, "right": 0.2, "bottom": 1}},
        {"front_crop": {"left": 0, "top": 0, "right": 1.2, "bottom": 1}},
    ],
)
def test_a_look_set_by_hand_must_be_drawable(change: dict[str, Any]) -> None:
    valid = tidied().model_dump()
    BottleLook.model_validate(valid)

    with pytest.raises(ValidationError):
        BottleLook.model_validate(valid | change)


# --- The AI call ---


def build(tmp_path: Path, ha: FakeHomeAssistant, files: list[str], daily_limit: int = 5) -> LookOutcome:
    ai = AiService(
        Database(tmp_path / "cellar.db"),
        AiSettingsStore(tmp_path / "ai_settings.json"),
        lambda: HomeAssistantClient("token", SUPERVISOR_CORE_API, httpx.MockTransport(ha.handle)),
        AiServiceConfig("", daily_limit, tmp_path / "media"),
    )
    return asyncio.run(build_look(ai, files))


def test_both_photos_are_read_in_one_call(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={LOOK_TASK: AI_LOOK})

    outcome = build(tmp_path, ha, ["front.jpg", "back.jpg"])

    assert (outcome.status, outcome.look) == ("ok", tidied())
    (call,) = ha.ai_calls(LOOK_TASK)
    assert [a["media_content_id"].rsplit("/", 1)[1] for a in call["attachments"]] == ["front.jpg", "back.jpg"]
    assert set(call["structure"]) == set(AI_LOOK)


def test_the_ai_is_told_what_to_do_with_a_close_up_of_the_label(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={LOOK_TASK: AI_LOOK})

    build(tmp_path, ha, ["front.jpg"])

    (call,) = ha.ai_calls(LOOK_TASK)
    assert "only the label close up" in call["instructions"]
    assert "usual bottle" in call["instructions"]


def test_without_a_back_photo_there_is_no_back_crop(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={LOOK_TASK: AI_LOOK})  # answers back_* all the same

    outcome = build(tmp_path, ha, ["front.jpg"])

    assert outcome.look is not None
    assert outcome.look.front_crop is not None and outcome.look.back_crop is None


def test_a_useless_answer_is_a_failure(tmp_path: Path) -> None:
    outcome = build(tmp_path, FakeHomeAssistant(), ["front.jpg"])  # "red" everywhere

    assert outcome == LookOutcome("failed", None)


def test_ai_problems_come_back_as_a_status(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={LOOK_TASK: AI_LOOK})

    assert build(tmp_path, ha, ["front.jpg"], daily_limit=0) == LookOutcome("limit", None)
    assert build(tmp_path, FakeHomeAssistant(reachable=False), ["front.jpg"]) == LookOutcome("failed", None)


def test_a_whisky_gets_its_look_from_its_photos_in_the_background(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers={LOOK_TASK: AI_LOOK}))
    whisky_id = new_whisky(client)["id"]
    client.put(f"/api/whiskies/{whisky_id}/label", content=JPEG, headers={"Content-Type": "image/jpeg"})

    requested = client.post(f"/api/whiskies/{whisky_id}/look")

    assert requested.json()["look_status"] == "pending"
    whisky = client.get(f"/api/whiskies/{whisky_id}").json()
    assert whisky["look_status"] == "ok"
    assert whisky["look"] == tidied(back_left="").model_dump()


@pytest.mark.parametrize(
    ("left", "right", "wrap"),
    [("30", "70", 0.5), ("20", "80", 0.2323), ("", "", 0.45), ("49", "51", 0.45)],
    ids=["as wide as the bottle", "two thirds", "unknown", "nonsense"],
)
def test_how_far_the_label_goes_around_is_measured(left: str, right: str, wrap: float) -> None:
    look = tidied(
        section="round", label_wrap="45", bottle_left=left, bottle_right=right,
        front_left="30", front_right="70", front_top="40", front_bottom="80",
    )
    assert look.label_wrap == wrap


def test_a_search_answers_only_with_pages_it_found(tmp_path: Path) -> None:
    fake = FakeAnthropic()
    fake.pages = ["https://a.example/1", "https://b.example/2"]
    store = AiSettingsStore(tmp_path / "ai.json")
    db = Database(tmp_path / "cellar.db")
    ai = AiService(db, store, lambda: None, AiServiceConfig("", 5, tmp_path), fake.transport())
    assert (asyncio.run(ai.search_web("t", "q", ["shop.example"])).status, fake.requests) == ("unavailable", [])
    store.save(AiConfig(provider="anthropic", anthropic_api_key=VALID_KEY))

    result = asyncio.run(ai.search_web("t", "q", ["shop.example"]))

    assert (result.status, result.urls) == ("ok", ["https://b.example/2", "https://a.example/1"])  # its own order
    assert fake.requests[0]["tools"][0]["max_uses"] == 3
    assert fake.requests[0]["tools"][0]["blocked_domains"] == ["shop.example"]
