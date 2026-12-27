"""Seam: AI label reading over HTTP, with Home Assistant faked at the HTTP boundary."""

from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.analysis import tidy_label_reading
from tests.fake_ha import FakeHomeAssistant, ha_client, in_ha
from tests.helpers import JPEG, OTHER_JPEG, whiskey_json
from tests.test_profiles import AI_PROFILE, PROFILE_TASK

LABEL_TASK = "whiskey cellar label reading"
BOTTLES = {"count": 1, "size_ml": 700, "price": None, "keep_sealed": False}


def label_reader(**kwargs: Any) -> FakeHomeAssistant:
    """Reads labels as AI_READING; profiles get an empty answer so they fill nothing."""
    return FakeHomeAssistant(
        task_answers={LABEL_TASK: AI_READING, PROFILE_TASK: {}}, **kwargs
    )


# What a model typically returns: right content, untidy shapes.
AI_READING = {
    "distillery": " Lagavulin ",
    "bottler": "",
    "name": "Distillers Edition",
    "type": "Islay Single Malt Scotch Whisky",
    "country": "Schottland",
    "region": "Islay",
    "age_years": "16 years",
    "abv": "43% vol",
    "casks": "Bourbon, Pedro Ximénez Sherry",
    "smokiness": "4",
    "distilled_year": "1998",
    "bottled_year": "2014",
    "batch": "lgv 4/503",
    "cask_strength": "no",
    "non_chill_filtered": "",
    "natural_colour": "",
}


def upload_draft(client: TestClient, data: bytes = JPEG) -> str:
    """Capture step 1: store a photo, no AI yet."""
    response = client.post(
        "/api/labels/drafts", content=data, headers={"Content-Type": "image/jpeg"}
    )
    assert response.status_code == 201
    draft: str = response.json()["draft"]
    return draft


def read(client: TestClient, *drafts: str) -> dict[str, Any]:
    """Capture step 2: one AI call for all photos of the whiskey."""
    response = client.post("/api/labels/read?lang=de", json={"drafts": list(drafts)})
    assert response.status_code == 200
    result: dict[str, Any] = response.json()
    return result


def read_draft(client: TestClient, data: bytes = JPEG) -> dict[str, Any]:
    """Upload one photo and read it; the result includes the draft name."""
    draft = upload_draft(client, data)
    return read(client, draft) | {"draft": draft}


def test_capture_photo_is_read_into_tidy_whiskey_fields(tmp_path: Path) -> None:
    ha = label_reader()

    result = read_draft(ha_client(in_ha(tmp_path), ha))

    assert result["status"] == "ok"
    assert result["fields"] == {
        "distillery": "Lagavulin",
        "name": "Distillers Edition",
        "type": "single_malt",
        "country": "Schottland",
        "region": "Islay",
        "age_years": 16,
        "abv": 43.0,
        "casks": "Bourbon, Pedro Ximénez Sherry",
        "smokiness": 4,
        "distilled_year": 1998,
        "bottled_year": 2014,
        "batch": "lgv 4/503",
        "cask_strength": False,
    }
    (call,) = ha.ai_calls()
    assert call["entity_id"] == "ai_task.claude_ai_task"
    (attachment,) = call["attachments"]
    media_path = attachment["media_content_id"].removeprefix("media-source://media_source/local/")
    assert (tmp_path / "media" / media_path).read_bytes() == JPEG


def test_saving_the_capture_makes_the_draft_photo_the_whiskey_label(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), label_reader())
    draft = read_draft(client)["draft"]

    whiskey = client.post("/api/whiskeys", json=whiskey_json() | {"draft_label": draft}).json()

    assert client.get(f"/{whiskey['label_url']}").content == JPEG
    assert list((tmp_path / "media").rglob("draft-*")) == []


def test_unknown_draft_is_ignored_and_the_whiskey_still_saved(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path))

    response = client.post("/api/whiskeys", json=whiskey_json() | {"draft_label": "../../etc/passwd"})

    assert response.status_code == 201
    assert response.json()["label_url"] is None


def test_daily_limit_stops_ai_calls_but_not_capture(tmp_path: Path) -> None:
    ha = label_reader()
    client = ha_client(in_ha(tmp_path, ai_daily_limit=1), ha)  # no whiskey saved: no profile call

    first, second = read_draft(client), read_draft(client)

    assert (first["status"], second["status"]) == ("ok", "limit")
    assert second["fields"] == {}
    assert second["draft"]
    assert len(ha.ai_calls()) == 1


def test_unreachable_home_assistant_is_reported_as_failed(tmp_path: Path) -> None:
    result = read_draft(ha_client(in_ha(tmp_path), FakeHomeAssistant(reachable=False)))

    assert result["status"] == "failed"
    assert result["draft"]


def test_outside_home_assistant_reading_is_unavailable(tmp_path: Path) -> None:
    result = read_draft(ha_client(in_ha(tmp_path, supervisor_token=None)))

    assert result["status"] == "unavailable"


def test_nonsense_from_the_ai_is_dropped(tmp_path: Path) -> None:
    nonsense = {
        "distillery": "   ", "type": "gin", "age_years": "old", "abv": "430", "smokiness": "9",
        "distilled_year": "98", "bottled_year": "2999", "batch": "n/a", "cask_strength": "maybe",
    }

    result = read_draft(ha_client(in_ha(tmp_path), FakeHomeAssistant(ai_answer=nonsense)))

    assert result["status"] == "ok"
    assert result["fields"] == {}


def test_reading_a_saved_label_fills_only_empty_fields(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), label_reader())
    typed_by_hand = {
        "distillery": "Lagavulin", "type": "other", "abv": 43.5, "cask_strength": True, "bottles": BOTTLES
    }
    whiskey_id = client.post("/api/whiskeys", json=typed_by_hand).json()["id"]
    client.put(f"/api/whiskeys/{whiskey_id}/label", content=JPEG, headers={"Content-Type": "image/jpeg"})

    result = client.post(f"/api/whiskeys/{whiskey_id}/label/read?lang=de").json()

    assert result["status"] == "ok"
    assert {"name", "age_years", "casks", "smokiness", "batch"} <= set(result["filled"])
    assert {"distillery", "type", "abv", "cask_strength"}.isdisjoint(result["filled"])
    whiskey = client.get(f"/api/whiskeys/{whiskey_id}").json()
    assert (whiskey["type"], whiskey["abv"], whiskey["cask_strength"]) == ("other", 43.5, True)
    assert (whiskey["name"], whiskey["age_years"], whiskey["batch"]) == ("Distillers Edition", 16, "lgv 4/503")
    assert result["whiskey"] == whiskey


def test_reading_needs_a_label_photo(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), label_reader())
    whiskey_id = client.post("/api/whiskeys", json=whiskey_json()).json()["id"]

    response = client.post(f"/api/whiskeys/{whiskey_id}/label/read")

    assert (response.status_code, response.json()["detail"]) == (409, "no_photo")
    assert client.post("/api/whiskeys/999/label/read").status_code == 404


def test_a_whiskey_deleted_while_its_photo_is_read_is_not_found(tmp_path: Path) -> None:
    class DeletesTheWhiskey(FakeHomeAssistant):
        def handle(self, request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/generate_data"):
                assert client.delete(f"/api/whiskeys/{whiskey_id}").status_code == 204
            return super().handle(request)

    client = ha_client(in_ha(tmp_path), DeletesTheWhiskey(task_answers={LABEL_TASK: AI_READING}))
    whiskey_id = client.post("/api/whiskeys", json=whiskey_json()).json()["id"]
    client.put(f"/api/whiskeys/{whiskey_id}/label", content=JPEG, headers={"Content-Type": "image/jpeg"})

    response = client.post(f"/api/whiskeys/{whiskey_id}/label/read")

    assert (response.status_code, response.json()["detail"]) == (404, "whiskey_not_found")


def attachment_files(call: dict[str, Any]) -> list[str]:
    return [a["media_content_id"].rsplit("/", 1)[1] for a in call["attachments"]]


def test_front_and_back_are_read_in_one_ai_call(tmp_path: Path) -> None:
    ha = label_reader()
    client = ha_client(in_ha(tmp_path), ha)
    front, back = upload_draft(client, JPEG), upload_draft(client, OTHER_JPEG)
    assert ha.ai_calls() == []  # taking photos costs nothing

    result = read(client, front, back)

    assert result["status"] == "ok"
    (call,) = ha.ai_calls(LABEL_TASK)
    assert attachment_files(call) == [front, back]
    whiskey = client.post(
        "/api/whiskeys", json=whiskey_json() | {"draft_label": front, "draft_back_label": back}
    ).json()
    assert client.get(f"/{whiskey['label_url']}").content == JPEG
    assert client.get(f"/{whiskey['back_label_url']}").content == OTHER_JPEG


def test_reading_a_saved_whiskey_sends_front_and_back(tmp_path: Path) -> None:
    ha = label_reader()
    client = ha_client(in_ha(tmp_path), ha)
    whiskey_id = client.post("/api/whiskeys", json=whiskey_json()).json()["id"]
    for side, data in (("front", JPEG), ("back", OTHER_JPEG)):
        client.put(
            f"/api/whiskeys/{whiskey_id}/label?side={side}",
            content=data,
            headers={"Content-Type": "image/jpeg"},
        )

    client.post(f"/api/whiskeys/{whiskey_id}/label/read")

    (call,) = ha.ai_calls(LABEL_TASK)
    assert len(attachment_files(call)) == 2


def test_reading_unknown_drafts_is_rejected(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), label_reader())

    response = client.post("/api/labels/read", json={"drafts": ["../../etc/passwd"]})

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("word", "type"),
    [
        ("single_malt", "single_malt"),
        ("Single Malt Scotch Whisky", "single_malt"),
        ("Blended Malt", "blended_malt"),
        ("Vatted Malt", "blended_malt"),
        ("Blended Scotch Whisky", "blend"),
        ("Verschnitt", "blend"),
        ("Kentucky Straight Bourbon Whiskey", "bourbon"),
        ("Straight Rye", "rye"),
        ("Roggenwhisky", "rye"),
        ("Single Grain", "other"),
        ("Tennessee Whiskey", "other"),
        ("Single Pot Still", "other"),
        ("Andere", "other"),
        ("gin", None),
        ("", None),
    ],
)
def test_type_words_are_mapped_to_the_known_types(word: str, type: str | None) -> None:
    assert tidy_label_reading({"type": word}).get("type") == type


@pytest.mark.parametrize(
    ("answer", "abv"),
    [
        ("46% vol", 46.0),
        ("46,3 % Vol.", 46.3),
        ("57.15", 57.15),
        ("43 % vol / 86 proof", 43.0),
        ("86 proof (43%)", 43.0),
        ("100 proof", 50.0),
        ("4", None),
        ("430", None),
        ("cask strength", None),
    ],
)
def test_alcohol_is_read_as_percent(answer: str, abv: float | None) -> None:
    assert tidy_label_reading({"abv": answer}).get("abv") == abv


@pytest.mark.parametrize(
    ("answer", "age"),
    [("16", 16), ("12 Jahre", 12), ("Aged 21 Years", 21), ("NAS", None), ("", None), ("1998", None), ("36 months", None)],
)
def test_only_an_age_in_years_counts(answer: str, age: int | None) -> None:
    assert tidy_label_reading({"age_years": answer}).get("age_years") == age


@pytest.mark.parametrize(
    ("answer", "value"),
    [("yes", True), ("Ja", True), ("true", True), ("no", False), ("Nein", False), ("", None), ("unknown", None)],
)
def test_statements_are_yes_no_or_unknown(answer: str, value: bool | None) -> None:
    fields = tidy_label_reading({name: answer for name in ("cask_strength", "non_chill_filtered", "natural_colour")})

    assert [fields.get(n) for n in ("cask_strength", "non_chill_filtered", "natural_colour")] == [value] * 3


@pytest.mark.parametrize(
    ("bottler", "kept"),
    [
        ("Gordon & MacPhail", "Gordon & MacPhail"),
        ("lagavulin", None),
        ("Lagavulin Distillery", None),
        ("Official bottling", None),
        ("", None),
    ],
)
def test_only_an_independent_bottler_is_named(bottler: str, kept: str | None) -> None:
    assert tidy_label_reading({"distillery": "Lagavulin", "bottler": bottler}).get("bottler") == kept


@pytest.mark.parametrize(
    ("name", "kept"),
    [("Ardbeg Uigeadail", "Uigeadail"), ("Ardbeg", None), ("10 Years Old", None), ("10", None), ("An Oa", "An Oa")],
)
def test_the_name_does_not_repeat_distillery_or_age(name: str, kept: str | None) -> None:
    assert tidy_label_reading({"distillery": "Ardbeg", "age_years": "10", "name": name}).get("name") == kept


def test_contradictory_years_are_dropped() -> None:
    assert tidy_label_reading({"distilled_year": "2014", "bottled_year": "1998"}) == {}


def test_the_ai_is_told_not_to_invent_what_only_a_label_can_say(tmp_path: Path) -> None:
    ha = label_reader()

    read_draft(ha_client(in_ha(tmp_path), ha))

    (call,) = ha.ai_calls(LABEL_TASK)
    assert "Never invent an age, a year or a batch" in call["instructions"]
    assert "independent bottler" in call["structure"]["bottler"]["description"]


def test_one_ai_call_reads_the_labels_and_writes_the_profile(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={LABEL_TASK: AI_READING | AI_PROFILE})
    client = ha_client(in_ha(tmp_path), ha)
    front, back = upload_draft(client, JPEG), upload_draft(client, OTHER_JPEG)

    result = read(client, front, back)

    assert result["fields"]["distillery"] == "Lagavulin"
    assert result["profile"]["profile"]["summary"]["en"] == "Bold and smoky with a sweet core."
    assert result["profile"]["open_months"] == 18
    (call,) = ha.ai_calls()
    assert all(field["required"] for field in call["structure"].values())


def test_saving_with_the_read_profile_needs_no_second_ai_call(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={LABEL_TASK: AI_READING | AI_PROFILE})
    client = ha_client(in_ha(tmp_path), ha)
    reading = read(client, upload_draft(client))

    whiskey = client.post("/api/whiskeys", json=whiskey_json() | {"profile": reading["profile"]}).json()

    assert whiskey["profile_status"] == "ok"
    assert whiskey["profile"]["body"] == 5
    assert whiskey["open_months"] == 18
    assert len(ha.ai_calls()) == 1
