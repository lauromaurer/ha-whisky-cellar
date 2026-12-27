"""Seam: tastings (Drams) with rating, notes and water over HTTP, real SQLite in a temp folder."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.helpers import ALEX, KIM, client_for, new_whiskey

NOTES: dict[str, Any] = {
    "water_drops": 6,
    "drunk_abv": 40.5,
    "rating": 4,
    "nose": "Rauch",
    "palate": "Malz und Salz",
    "finish": "lang",
    "note": "am Kamin",
}
NO_NOTES: dict[str, Any] = {
    "water_drops": None, "drunk_abv": None, "rating": None, "nose": "", "palate": "", "finish": "", "note": "",
}  # fmt: skip


def new_bottle(client: TestClient) -> int:
    bottle_id: int = new_whiskey(client)["bottles"][0]["id"]
    return bottle_id


def pour(client: TestClient, bottle_id: int, amount_ml: int = 40, headers: Any = KIM, **notes: Any) -> Any:
    return client.post(f"/api/bottles/{bottle_id}/drams", json={"amount_ml": amount_ml} | notes, headers=headers)


def test_a_dram_keeps_who_when_water_and_taste(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)

    result = pour(client, bottle_id, **NOTES).json()

    dram = result["dram"]
    assert dram.pop("at")
    assert dram == {
        "id": 1, "bottle_id": bottle_id, "whiskey_id": result["whiskey"]["id"], "by_user": "Kim", "amount_ml": 40,
    } | NOTES  # fmt: skip


def test_every_note_is_optional(tmp_path: Path) -> None:
    client = client_for(tmp_path)

    dram = pour(client, new_bottle(client)).json()["dram"]

    assert {name: dram[name] for name in NO_NOTES} == NO_NOTES


def test_notes_can_be_changed_after_pouring(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    dram = pour(client, new_bottle(client)).json()["dram"]
    url = f"/api/drams/{dram['id']}"

    changed = client.put(url, json=NOTES | {"nose": "  Rauch "}, headers=ALEX)

    assert changed.status_code == 200
    assert changed.json() == dram | NOTES  # still Kim's, at the same time
    assert client.put(url, json=NO_NOTES).json() == dram
    missing = client.put("/api/drams/999", json=NOTES)
    assert (missing.status_code, missing.json()["detail"]) == (404, "dram_not_found")


@pytest.mark.parametrize(
    "bad",
    [
        {"rating": 0}, {"rating": 6}, {"water_drops": -1}, {"water_drops": 1001},
        {"drunk_abv": 0}, {"drunk_abv": 96}, {"nose": "x" * 1001},
    ],
)  # fmt: skip
def test_impossible_notes_are_rejected(tmp_path: Path, bad: dict[str, Any]) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)

    assert pour(client, bottle_id, **bad).status_code == 422
    assert client.get("/api/drams").json() == []
    dram_id = pour(client, bottle_id).json()["dram"]["id"]
    assert client.put(f"/api/drams/{dram_id}", json=NO_NOTES | bad).status_code == 422


def test_ratings_per_tasting_make_the_average(tmp_path: Path) -> None:
    """The same whiskey tastes different with water, so every tasting has its own stars."""
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    assert pour(client, bottle_id).json()["whiskey"]["rating_avg"] is None

    pour(client, bottle_id, rating=3)
    pour(client, bottle_id, rating=4, water_drops=6)
    whiskey = pour(client, bottle_id, rating=4).json()["whiskey"]

    assert whiskey["rating_avg"] == 3.7
    assert client.get("/api/whiskeys").json()[0]["rating_avg"] == 3.7


def test_tastings_are_listed_newest_first_with_their_whiskey(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    for _ in range(3):
        pour(client, bottle_id)
    with sqlite3.connect(tmp_path / "cellar.db") as conn:
        conn.execute("UPDATE dram SET at = '2025-01-01 20:00:00' WHERE id = 3")

    listed = client.get("/api/drams").json()

    assert [d["id"] for d in listed] == [2, 1, 3]
    assert (listed[0]["distillery"], listed[0]["age_years"], listed[0]["type"]) == ("Lagavulin", 16, "single_malt")
    detail = client.get("/api/whiskeys/1").json()
    assert [d["id"] for d in detail["drams"]] == [2, 1, 3]


def test_deleting_a_dram_can_pour_it_back(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    first, second = [pour(client, bottle_id).json()["dram"]["id"] for _ in range(2)]

    kept = client.delete(f"/api/drams/{first}?refund=false").json()
    refunded = client.delete(f"/api/drams/{second}?refund=true").json()

    assert (kept["bottle"]["level_ml"], kept["dram"]) == (620, None)
    assert (refunded["bottle"]["level_ml"], refunded["whiskey"]["drams"]) == (660, [])
    assert client.delete(f"/api/drams/{first}?refund=true").status_code == 404


def test_a_refund_never_overfills_the_bottle(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    dram_id = pour(client, bottle_id).json()["dram"]["id"]
    client.put(f"/api/bottles/{bottle_id}/level", json={"level_ml": 690})

    assert client.delete(f"/api/drams/{dram_id}?refund=true").json()["bottle"]["level_ml"] == 700


def test_nothing_is_poured_back_into_a_finished_bottle(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    dram_id = pour(client, bottle_id).json()["dram"]["id"]
    client.post(f"/api/bottles/{bottle_id}/finish")

    refused = client.delete(f"/api/drams/{dram_id}?refund=true")

    assert (refused.status_code, refused.json()["detail"]) == (409, "bottle_finished")
    assert len(client.get("/api/drams").json()) == 1
    assert client.delete(f"/api/drams/{dram_id}?refund=false").status_code == 200
