"""Seam: "which whiskey?" (pairing) over HTTP, with Home Assistant's AI Task faked at the boundary."""

import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.pairing import OpenState, open_state
from tests.fake_ha import AS_ADMIN, FakeHomeAssistant, ha_client, household_client, in_ha
from tests.helpers import ALEX, KIM, new_cabinet, new_whiskey

PAIRING_TASK = "whiskey cellar pairing"
PARTS = ("whiskey", "taste", "why", "rule", "serving")


def answer(*picks: tuple[str, str, str, str, str]) -> dict[str, str]:
    """The AI's flat answer: up to 3 picks of (whiskey, taste, why, rule, serving); the rest empty."""
    return {
        f"pick{i}_{part}": picks[i - 1][n] if i <= len(picks) else ""
        for i in range(1, 4)
        for n, part in enumerate(PARTS)
    }


def ha_app(tmp_path: Path, ha: FakeHomeAssistant | None = None, **settings: Any) -> TestClient:
    return ha_client(in_ha(tmp_path, **settings), ha)


def add(client: TestClient, distillery: str = "Ardbeg", count: int = 1, **fields: Any) -> int:
    return int(new_whiskey(client, count, distillery=distillery, **fields)["id"])


def bottle_ids(client: TestClient, whiskey_id: int) -> list[int]:
    return [b["id"] for b in client.get(f"/api/whiskeys/{whiskey_id}").json()["bottles"]]


def pour(client: TestClient, whiskey_id: int, amount_ml: int) -> int:
    """Open the whiskey's first Bottle by pouring from it; returns the Bottle's id."""
    bottle = bottle_ids(client, whiskey_id)[0]
    assert client.post(f"/api/bottles/{bottle}/drams", json={"amount_ml": amount_ml}).status_code < 300
    return bottle


def finish(client: TestClient, whiskey_id: int) -> None:
    bottle = pour(client, whiskey_id, 40)
    assert client.post(f"/api/bottles/{bottle}/finish").status_code == 200


def ask(
    client: TestClient,
    question: str = "Nach dem Essen",
    lang: str = "de",
    user: dict[str, str] = ALEX,
    **more: Any,
) -> dict[str, Any]:
    response = client.post("/api/pairing", json={"question": question, "lang": lang} | more, headers=user)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def prompt(ha: FakeHomeAssistant) -> str:
    text: str = ha.ai_calls(PAIRING_TASK)[-1]["instructions"]
    return text


def test_pairing_suggests_whiskeys_from_the_cellar_with_taste_why_rule_and_serving(tmp_path: Path) -> None:
    ha = FakeHomeAssistant()
    client = ha_app(tmp_path, ha)
    profile = {"profile": {"body": 5, "pairings": {"de": ["Blauschimmelkäse"], "en": ["blue cheese"]}}, "open_months": 12}
    ardbeg = add(
        client, "Ardbeg", 2, name="Uigeadail", age_years=None, abv=54.2, country="Schottland", region="Islay",
        smokiness=5, profile=profile,
    )
    other = add(client, "Buffalo Trace", type="bourbon")
    ha.task_answers[PAIRING_TASK] = answer(
        (str(ardbeg), "Rauch, Rosinen", "Der Rauch passt zum Käse", "Rauch zu Salz", "Pur, mit wenigen Tropfen Wasser"),
    )

    result = ask(client, "Käseplatte")

    assert result["status"] == "ok"
    [pick] = result["picks"]
    assert pick == {
        "whiskey_id": ardbeg,
        "distillery": "Ardbeg",
        "bottler": "",
        "name": "Uigeadail",
        "type": "single_malt",
        "country": "Schottland",
        "region": "Islay",
        "age_years": None,
        "abv": 54.2,
        "smokiness": 5,
        "open_months": 12,
        "look": None,
        "label_url": None,
        "back_label_url": None,
        "taste": "Rauch, Rosinen",
        "why": "Der Rauch passt zum Käse",
        "rule": "Rauch zu Salz",
        "serving": "Pur, mit wenigen Tropfen Wasser",
        "bottle_count": 2,
        "open_bottle": None,
        "places": [],
        "not_placed": 2,
    }
    (call,) = ha.ai_calls(PAIRING_TASK)
    assert all(field["required"] for field in call["structure"].values())
    assert len(call["structure"]) == 15
    for text in ("Käseplatte", f"#{ardbeg}", f"#{other}", "54.2 % vol", "smokiness 5/5", "body 5/5",
                 "goes with: Blauschimmelkäse", "2 sealed", "Make no health claims"):
        assert text in call["instructions"]
    assert ALEX["X-Remote-User-Display-Name"] not in call["instructions"]


# --- Open bottles ---

OPENED = date(2026, 1, 31)


@pytest.mark.parametrize(
    ("months", "level", "today", "state"),
    [
        (12, 700, date(2026, 2, 1), "good"),
        (12, 350, date(2026, 12, 30), "good"),  # half full still counts as full
        (12, 350, date(2026, 12, 31), "soon"),  # one month left
        (12, 350, date(2027, 1, 31), "soon"),  # the last day
        (12, 350, date(2027, 2, 1), "past"),
        (12, 349, date(2026, 6, 30), "good"),  # below half: 6 months, until 31 July
        (12, 349, date(2026, 7, 1), "soon"),
        (12, 349, date(2026, 8, 1), "past"),
        (12, 175, date(2026, 7, 31), "soon"),  # a quarter: still 6 months
        (12, 174, date(2026, 5, 1), "past"),  # below: 3 months, until 30 April
        (1, 700, date(2026, 2, 28), "soon"),  # the last day of a shorter month
        (1, 700, date(2026, 3, 1), "past"),
        (1, 200, date(2026, 2, 15), "soon"),  # half a month = 15 days
        (1, 200, date(2026, 2, 16), "past"),
        (1, 100, date(2026, 2, 8), "soon"),  # a quarter of a month = 8 days, rounded as in the frontend
        (1, 100, date(2026, 2, 9), "past"),
        (None, 700, date(2036, 1, 1), None),
    ],
)
def test_an_open_bottle_keeps_shorter_the_emptier_it_is(
    months: int | None, level: int, today: date, state: OpenState | None
) -> None:
    assert open_state(months, 700, level, OPENED, today) == state


def opened_days_ago(tmp_path: Path, bottle: int, days: int) -> None:
    """Opening is always "now" over HTTP; move it back in the database."""
    conn = sqlite3.connect(tmp_path / "storage.db")
    with conn:
        conn.execute(
            "UPDATE bottle SET opened_at = ? WHERE id = ?",
            (f"{date.today() - timedelta(days=days)} 12:00:00", bottle),
        )
    conn.close()


def test_open_bottles_come_first_with_level_and_advice(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer()})
    client = ha_app(tmp_path, ha)
    advice: dict[str, Any] = {"profile": {"profile": {}, "open_months": 12}}
    sealed = add(client, "A sealed", **advice)
    fresh = add(client, "B fresh", 2, **advice)
    pour(client, fresh, 70)
    past = add(client, "C past", **advice)
    opened_days_ago(tmp_path, pour(client, past, 70), 400)
    soon = add(client, "D soon", **advice)
    opened_days_ago(tmp_path, pour(client, soon, 560), 80)  # 20 % left: 3 months
    unknown = add(client, "E unknown")
    pour(client, unknown, 350)

    ask(client)

    text = prompt(ha)
    lines = [line for line in text.splitlines() if line.startswith("#")]
    assert [int(line[1:].split(" ")[0]) for line in lines] == [soon, past, fresh, unknown, sealed]
    assert "open bottle, 20 % full (finish soon)" in lines[0]
    assert "open bottle, 90 % full (past its best)" in lines[1]
    assert "open bottle, 90 % full (still good) | 1 sealed" in lines[2]
    assert "open bottle, 50 % full (how long it stays good is unknown)" in lines[3]
    assert "Prefer open bottles" in text


def test_bottles_to_keep_sealed_are_never_offered_or_counted(tmp_path: Path) -> None:
    ha = FakeHomeAssistant()
    client = ha_app(tmp_path, ha)
    keep: dict[str, Any] = {"bottles": {"count": 1, "size_ml": 700, "price": None, "keep_sealed": True}}
    kept = add(client, "Port Ellen", **keep)
    assert ask(client)["status"] == "empty"
    both = add(client, "Ardbeg", 2)
    client.post(f"/api/whiskeys/{both}/bottles", json=keep["bottles"])
    ha.task_answers[PAIRING_TASK] = answer((str(both), "t", "w", "r", "s"), (str(kept), "t", "w", "r", "s"))

    [pick] = ask(client)["picks"]

    assert (pick["whiskey_id"], pick["bottle_count"], pick["not_placed"]) == (both, 2, 2)
    assert "Port Ellen" not in prompt(ha)
    assert "2 sealed" in prompt(ha)


def test_finished_and_empty_bottles_are_not_offered(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer()})
    client = ha_app(tmp_path, ha)
    finish(client, add(client, "Getrunken"))
    pour(client, add(client, "Ausgeschenkt"), 700)  # nothing left, but not marked as finished
    left = add(client, "Voll")

    ask(client)

    assert f"#{left}" in prompt(ha)
    assert "Getrunken" not in prompt(ha) and "Ausgeschenkt" not in prompt(ha)


def test_a_pick_shows_the_open_bottle_that_still_holds_something(tmp_path: Path) -> None:
    ha = FakeHomeAssistant()
    client = ha_app(tmp_path, ha)
    whiskey_id = add(client, "Ardbeg", 3)
    empty, half, _ = bottle_ids(client, whiskey_id)
    client.post(f"/api/bottles/{empty}/drams", json={"amount_ml": 700})
    ha.task_answers[PAIRING_TASK] = answer((str(whiskey_id), "t", "w", "r", "s"))

    assert ask(client)["picks"][0]["open_bottle"] is None

    client.post(f"/api/bottles/{half}/drams", json={"amount_ml": 350})
    [pick] = ask(client)["picks"]
    assert (pick["open_bottle"]["id"], pick["open_bottle"]["level_ml"], pick["bottle_count"]) == (half, 350, 2)


# --- What was asked ---


def test_a_cigar_or_a_way_to_serve_is_enough_to_ask(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer()})
    client = ha_app(tmp_path, ha)
    add(client)

    assert ask(client, "", cigar="Partagás Serie D No. 4")["status"] == "ok"
    assert "this cigar: «Partagás Serie D No. 4»" in prompt(ha)
    assert "mood" not in prompt(ha)
    assert ask(client, "", serve="cocktail")["status"] == "ok"
    assert "mixed into a cocktail" in prompt(ha)
    assert ask(client, "", serve="neat")["status"] == "ok"
    assert "neat or with a little water" in prompt(ha)

    neat, cocktail, cigar = history(client)
    assert (cigar["question"], cigar["cigar"], cigar["serve"]) == ("", "Partagás Serie D No. 4", "any")
    assert (neat["serve"], cocktail["serve"]) == ("neat", "cocktail")
    assert client.get(f"/api/pairings/{cocktail['id']}").json()["serve"] == "cocktail"


@pytest.mark.parametrize(
    "body",
    [{}, {"question": "  ", "cigar": " "}, {"serve": "any"}, {"question": "Käse", "serve": "hot"}, {"cigar": "x" * 201}],
)
def test_a_request_that_asks_nothing_or_something_odd_is_refused(tmp_path: Path, body: dict[str, Any]) -> None:
    client = ha_app(tmp_path)

    assert client.post("/api/pairing", json=body | {"lang": "de"}).status_code == 422


# --- The AI's answer ---


def test_unknown_or_repeated_whiskeys_from_the_ai_are_dropped(tmp_path: Path) -> None:
    ha = FakeHomeAssistant()
    client = ha_app(tmp_path, ha)
    first = add(client, "Erste")
    add(client, "Zweite")  # in the cellar, just not picked
    ha.task_answers[PAIRING_TASK] = answer(
        ("#9999", "t", "w", "r", "s"),  # not in the cellar
        (f"#{first}", "t1", "w1", "r1", "s1"),  # "#12" is read as 12
        (str(first), "t2", "w2", "r2", "s2"),  # the same whiskey again
    )

    assert [p["whiskey_id"] for p in ask(client)["picks"]] == [first]


def test_no_fitting_whiskey_is_an_answer_too(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer()})
    client = ha_app(tmp_path, ha)
    add(client)

    result = ask(client)

    assert (result["status"], result["picks"], result["detail"]) == ("ok", [], "")


def test_an_answer_with_only_unknown_whiskeys_is_unusable(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer(("Erfunden", "t", "w", "r", "s"))})
    client = ha_app(tmp_path, ha)
    add(client)

    result = ask(client)

    assert (result["status"], result["picks"]) == ("failed", [])


def test_an_empty_cellar_needs_no_ai_call(tmp_path: Path) -> None:
    ha = FakeHomeAssistant()
    client = ha_app(tmp_path, ha)

    assert ask(client)["status"] == "empty"
    assert ha.ai_calls() == []


def test_each_pick_says_where_its_bottles_stand(tmp_path: Path) -> None:
    ha = FakeHomeAssistant()
    client = household_client(tmp_path, ha)
    whiskey_id = add(client, "Ardbeg", 3)
    lower = new_cabinet(client, "Schrank", headers=AS_ADMIN)["shelves"][1]["id"]
    first, second, _ = bottle_ids(client, whiskey_id)
    for bottle in (first, second):
        assert client.put(f"/api/bottles/{bottle}/location", json={"shelf_id": lower}).status_code == 200
    client.post(f"/api/bottles/{first}/drams", json={"amount_ml": 40})  # an open Bottle keeps its place
    ha.task_answers[PAIRING_TASK] = answer((str(whiskey_id), "t", "w", "r", "s"))

    [pick] = ask(client)["picks"]

    assert pick["places"] == [
        {"shelf_id": lower, "shelf_position": 2, "shelf_name": "", "cabinet": "Schrank", "count": 2}
    ]
    assert (pick["not_placed"], pick["bottle_count"]) == (1, 3)
    assert (pick["open_bottle"]["id"], pick["open_bottle"]["level_ml"]) == (first, 660)


def test_the_answer_language_follows_the_app(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer()})
    client = ha_app(tmp_path, ha)
    add(client)

    ask(client, "whisky", lang="en")
    ask(client, "Whisky", lang="de")

    english, german = ha.ai_calls(PAIRING_TASK)
    assert "in English" in english["instructions"]
    assert "in German" in german["instructions"] and "ss instead of ß" in german["instructions"]


def test_the_daily_ai_limit_applies(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer()})
    client = ha_app(tmp_path, ha, ai_daily_limit=1)
    add(client)

    assert [ask(client)["status"], ask(client)["status"]] == ["ok", "limit"]


def test_without_an_ai_provider_pairing_is_unavailable(tmp_path: Path) -> None:
    client = ha_app(tmp_path, supervisor_token=None)
    add(client)

    assert ask(client)["status"] == "unavailable"


# History: one shared list for the household, newest 50 kept.


def history(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/pairings")
    assert response.status_code == 200
    result: list[dict[str, Any]] = response.json()
    return result


def test_an_answer_is_saved_with_who_asked_and_can_be_shown_again_without_ai(tmp_path: Path) -> None:
    ha = FakeHomeAssistant()
    client = ha_app(tmp_path, ha)
    whiskey_id = add(client, "Ardbeg", 2)
    ha.task_answers[PAIRING_TASK] = answer((str(whiskey_id), "Torfig", "Passt zum Käse", "Rauch zu Salz", "Pur"))

    first = ask(client, "Käse", user=KIM)
    [entry] = history(client)
    again = client.get(f"/api/pairings/{entry['id']}").json()

    assert first["id"] == entry["id"]
    assert (entry["question"], entry["asked_by"]) == ("Käse", "Kim")
    assert entry["asked_at"]
    assert again["question"] == "Käse"
    [pick] = again["picks"]
    assert (pick["whiskey_id"], pick["taste"], pick["why"], pick["rule"], pick["serving"], pick["bottle_count"]) == (
        whiskey_id, "Torfig", "Passt zum Käse", "Rauch zu Salz", "Pur", 2
    )
    assert len(ha.ai_calls(PAIRING_TASK)) == 1


def test_a_saved_answer_shows_the_cellar_as_it_is_now(tmp_path: Path) -> None:
    ha = FakeHomeAssistant()
    client = ha_app(tmp_path, ha)
    whiskey_id = add(client, "Einzeln")
    ha.task_answers[PAIRING_TASK] = answer((str(whiskey_id), "t", "w", "r", "s"))
    entry_id = ask(client)["id"]

    finish(client, whiskey_id)
    [pick] = client.get(f"/api/pairings/{entry_id}").json()["picks"]

    assert pick["bottle_count"] == 0  # shown as "no longer in the cellar"
    assert pick["places"] == [] and pick["not_placed"] == 0


def test_a_deleted_whiskey_disappears_from_saved_answers(tmp_path: Path) -> None:
    ha = FakeHomeAssistant()
    client = ha_app(tmp_path, ha)
    gone = add(client, "Weg")
    stays = add(client, "Bleibt")
    ha.task_answers[PAIRING_TASK] = answer((str(gone), "t", "w", "r", "s"), (str(stays), "t", "w", "r", "s"))
    entry_id = ask(client)["id"]

    client.delete(f"/api/whiskeys/{gone}")

    assert [p["whiskey_id"] for p in client.get(f"/api/pairings/{entry_id}").json()["picks"]] == [stays]


def test_history_is_newest_first_and_shared_by_everyone(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer()})
    client = ha_app(tmp_path, ha)
    add(client)

    ask(client, "Espresso", user=ALEX)
    ask(client, "Dessert", user=KIM)

    assert [(e["question"], e["asked_by"]) for e in history(client)] == [("Dessert", "Kim"), ("Espresso", "Alex")]


def test_failures_limits_and_an_empty_cellar_are_not_saved(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer(("Erfunden", "t", "w", "r", "s"))})
    client = ha_app(tmp_path, ha, ai_daily_limit=1)
    assert ask(client)["status"] == "empty"
    add(client)

    failed, limited = ask(client), ask(client)

    assert (failed["status"], limited["status"]) == ("failed", "limit")
    assert failed["id"] is None and limited["id"] is None
    assert history(client) == []


def test_deleting_an_entry_removes_it_at_once(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer()})
    client = ha_app(tmp_path, ha)
    add(client)
    keep, drop = ask(client, "A")["id"], ask(client, "B")["id"]

    assert client.delete(f"/api/pairings/{drop}").status_code == 204

    assert [e["id"] for e in history(client)] == [keep]
    assert client.get(f"/api/pairings/{drop}").status_code == 404
    assert client.delete(f"/api/pairings/{drop}").status_code == 404


def test_only_the_newest_50_answers_are_kept(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers={PAIRING_TASK: answer()})
    client = ha_app(tmp_path, ha, ai_daily_limit=100)
    add(client)

    for n in range(52):
        ask(client, f"Frage {n}")

    questions = [e["question"] for e in history(client)]
    assert len(questions) == 50
    assert questions[0] == "Frage 51" and questions[-1] == "Frage 2"
