"""Seam: whiskey profiles written by the AI after saving, over HTTP with a fake HA."""

import logging
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.profile import PriceRange, tidy_profile
from tests.fake_ha import FakeHomeAssistant, ha_client, in_ha
from tests.helpers import whiskey_json

PROFILE_TASK = "whiskey cellar profile"

# A realistic profile answer: numbers sometimes as text, lists as comma text.
AI_PROFILE = {
    "body": "5",
    "sweetness": 3,
    "spice": "3",
    "fruit": 2,
    "aromas_de": "Torfrauch, Jod, Vanille",
    "aromas_en": "peat smoke, iodine, vanilla",
    "pairings_de": "Blauschimmelkäse, kräftige Zigarre",
    "pairings_en": "blue cheese, full-bodied cigar",
    "serving_de": "Pur oder mit wenigen Tropfen Wasser.",
    "serving_en": "Neat or with a few drops of water.",
    "summary_de": "Kräftig und rauchig mit süssem Kern.",
    "summary_en": "Bold and smoky with a sweet core.",
    "open_months": "18 months",
    "price_low_chf": "80",
    "price_high_chf": 110,
    "country": "Schottland",
    "region": "Islay",
    "casks": "Bourbon, Sherry",
    "smokiness": "5",
}


def save_and_request_profile(client: TestClient, whiskey: dict[str, Any], lang: str = "de") -> int:
    """Save a whiskey, then ask for its profile (runs in the background)."""
    whiskey_id: int = client.post("/api/whiskeys", json=whiskey).json()["id"]
    response = client.post(f"/api/whiskeys/{whiskey_id}/profile?lang={lang}")
    assert response.status_code == 202
    assert response.json()["profile_status"] == "pending"
    return whiskey_id


def profiled(tmp_path: Path, answer: dict[str, Any]) -> dict[str, Any]:
    """A saved whiskey after its profile was written from this AI answer."""
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(ai_answer=answer))
    whiskey_id = save_and_request_profile(client, whiskey_json())
    result: dict[str, Any] = client.get(f"/api/whiskeys/{whiskey_id}").json()
    return result


def test_saving_a_whiskey_makes_no_ai_call(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(ai_answer=AI_PROFILE)
    client = ha_client(in_ha(tmp_path), ha)

    whiskey = client.post("/api/whiskeys", json=whiskey_json()).json()

    assert whiskey["profile_status"] is None
    assert ha.ai_calls() == []


def test_profile_is_written_on_request(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(ai_answer=AI_PROFILE)
    client = ha_client(in_ha(tmp_path), ha)

    whiskey_id = save_and_request_profile(
        client, whiskey_json(distillery="Lagavulin", name="Offerman", type="single_malt", age_years=11, abv=46)
    )

    whiskey = client.get(f"/api/whiskeys/{whiskey_id}").json()
    assert whiskey["profile_status"] == "ok"
    assert whiskey["profile"] == {
        "body": 5,
        "sweetness": 3,
        "spice": 3,
        "fruit": 2,
        "aromas": {"de": ["Torfrauch", "Jod", "Vanille"], "en": ["peat smoke", "iodine", "vanilla"]},
        "pairings": {
            "de": ["Blauschimmelkäse", "kräftige Zigarre"],
            "en": ["blue cheese", "full-bodied cigar"],
        },
        "serving": {
            "de": "Pur oder mit wenigen Tropfen Wasser.",
            "en": "Neat or with a few drops of water.",
        },
        "summary": {
            "de": "Kräftig und rauchig mit süssem Kern.",
            "en": "Bold and smoky with a sweet core.",
        },
        "price_chf": {"low": 80, "high": 110},
    }
    assert whiskey["open_months"] == 18
    (call,) = ha.ai_calls(PROFILE_TASK)
    for fact in ("Lagavulin", "Offerman", "single malt", "11 years", "46 % vol"):
        assert fact in call["instructions"]
    assert "attachments" not in call


def test_profile_fills_only_empty_whiskey_fields(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(ai_answer=AI_PROFILE))

    whiskey_id = save_and_request_profile(
        client, whiskey_json(country="", region="", casks="Port", smokiness=0, batch="", age_years=None)
    )

    whiskey = client.get(f"/api/whiskeys/{whiskey_id}").json()
    assert (whiskey["casks"], whiskey["smokiness"]) == ("Port", 0)  # set by hand, 0 = not smoky
    assert (whiskey["country"], whiskey["region"]) == ("Schottland", "Islay")
    assert (whiskey["batch"], whiskey["age_years"]) == ("", None)  # the profile call never invents these


def test_without_ai_the_status_says_why(tmp_path: Path) -> None:
    limited = ha_client(in_ha(tmp_path, ai_daily_limit=1), FakeHomeAssistant(ai_answer=AI_PROFILE))
    save_and_request_profile(limited, whiskey_json())  # uses today's only AI call
    second = save_and_request_profile(limited, whiskey_json())
    outside_ha = ha_client(in_ha(tmp_path / "other", supervisor_token=None))
    third = save_and_request_profile(outside_ha, whiskey_json())

    assert limited.get(f"/api/whiskeys/{second}").json()["profile_status"] == "limit"
    assert outside_ha.get(f"/api/whiskeys/{third}").json()["profile_status"] == "unavailable"


def test_implausible_profile_values_are_dropped(tmp_path: Path) -> None:
    whiskey = profiled(
        tmp_path, AI_PROFILE | {"body": 7, "spice": "viel", "open_months": "inf", "price_low_chf": "", "smokiness": 9}
    )

    profile = whiskey["profile"]
    assert (profile["body"], profile["spice"], profile["sweetness"]) == (None, None, 3)
    assert profile["price_chf"] == {"low": 110, "high": 110}
    assert whiskey["open_months"] is None


@pytest.mark.parametrize(
    ("answer", "months"),
    [("12", 12), (24, 24), ("6 to 12", 6), ("0", None), ("-3", None), ("121", None), ("", None), (None, None)],
)
def test_advice_for_the_open_bottle_is_a_plausible_number_of_months(answer: Any, months: int | None) -> None:
    assert tidy_profile(AI_PROFILE | {"open_months": answer}).open_months == months


def test_prices_are_read_with_thousands_separators_and_put_in_order() -> None:
    price = tidy_profile({"price_low_chf": "CHF 1'500", "price_high_chf": "1’200"}).profile

    assert price is not None and price.price_chf == PriceRange(low=1200, high=1500)


@pytest.mark.parametrize(("answer", "smokiness"), [("0", 0), (0, 0), ("5", 5), ("4/5", 4), ("6", None), ("", None)])
def test_no_smoke_is_an_answer_too(answer: Any, smokiness: int | None) -> None:
    assert tidy_profile(AI_PROFILE | {"smokiness": answer}).whiskey_fields.get("smokiness") == smokiness


def test_advice_alone_is_a_usable_answer_but_whiskey_facts_alone_are_not() -> None:
    assert tidy_profile({"open_months": "12"}).status == "ok"
    facts_only = tidy_profile({"region": "Islay"})
    assert (facts_only.status, facts_only.whiskey_fields) == ("failed", {"region": "Islay"})


def test_failed_profile_can_be_requested_again(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PROFILE_TASK: {}})  # empty answer: failed
    client = ha_client(in_ha(tmp_path), ha)
    whiskey_id = save_and_request_profile(client, whiskey_json())
    assert client.get(f"/api/whiskeys/{whiskey_id}").json()["profile_status"] == "failed"

    ha.task_answers[PROFILE_TASK] = AI_PROFILE
    client.post(f"/api/whiskeys/{whiskey_id}/profile?lang=en")

    whiskey = client.get(f"/api/whiskeys/{whiskey_id}").json()
    assert whiskey["profile_status"] == "ok"
    assert whiskey["profile"]["summary"]["en"] == "Bold and smoky with a sweet core."


def test_ai_calls_are_logged_when_they_start_and_when_they_fail(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(reachable=False))

    with caplog.at_level(logging.INFO, logger="app.ai"):
        save_and_request_profile(client, whiskey_json())

    assert f"AI call '{PROFILE_TASK}' started" in caplog.text
    assert "cannot reach Home Assistant" in caplog.text
