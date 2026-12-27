"""Seam: the statistics tab's HTTP API, real SQLite in a temp folder."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.helpers import client_for, new_whiskey

BOURBON: dict[str, Any] = {"distillery": "Buffalo Trace", "type": "bourbon", "country": "USA", "age_years": None}


def stats(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/stats")
    assert response.status_code == 200
    result: dict[str, Any] = response.json()
    return result


def estimate(low: int, high: int) -> dict[str, Any]:
    return {"profile": {"price_chf": {"low": low, "high": high}}, "open_months": None}


def values(client: TestClient) -> dict[str, tuple[Any, ...]]:
    return {r["distillery"]: (r["value"], r["estimated"], r["unknown"]) for r in stats(client)["stock"]}


def pour(client: TestClient, bottle_id: int, amount_ml: int) -> int:
    response = client.post(f"/api/bottles/{bottle_id}/drams", json={"amount_ml": amount_ml})
    dram_id: int = response.json()["dram"]["id"]
    return dram_id


def test_an_empty_cellar_has_no_stats(tmp_path: Path) -> None:
    assert stats(client_for(tmp_path)) == {"stock": [], "timeline": []}


def test_stock_counts_the_bottles_in_the_cellar_per_whiskey(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey = new_whiskey(client, 3, country="Schottland", region="Islay", smokiness=4)
    new_whiskey(client, 2, **BOURBON)
    finished, opened, _ = (b["id"] for b in whiskey["bottles"])
    pour(client, finished, 40)
    client.post(f"/api/bottles/{finished}/finish")
    pour(client, opened, 100)

    stock = {row["distillery"]: row for row in stats(client)["stock"]}

    assert stock["Lagavulin"] == {
        "whiskey_id": whiskey["id"],
        "distillery": "Lagavulin",
        "bottler": "",
        "name": "",
        "type": "single_malt",
        "country": "Schottland",
        "region": "Islay",
        "smokiness": 4,
        "count": 2,
        "open_count": 1,
        "level_ml": 1300,
        "value": None,
        "estimated": 0,
        "unknown": 2,
    }
    assert (stock["Buffalo Trace"]["count"], stock["Buffalo Trace"]["open_count"]) == (2, 0)


def test_the_value_is_the_price_paid_else_the_estimate_for_the_bottle_size(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    paid = new_whiskey(client, bottles={"price": 90}, profile=estimate(100, 120))["id"]
    new_whiskey(client, 2, **BOURBON, bottles={"size_ml": 350}, profile=estimate(40, 60))
    new_whiskey(client, distillery="Unbekannt")

    assert values(client) == {
        "Lagavulin": (90, 0, 0), "Buffalo Trace": (50, 2, 0), "Unbekannt": (None, 0, 1),
    }  # fmt: skip

    client.post(f"/api/whiskeys/{paid}/bottles", json={"count": 1})  # price not known
    assert values(client)["Lagavulin"] == (200, 1, 0)


def test_an_open_bottle_is_worth_what_is_left(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey = new_whiskey(client, 2, bottles={"price": 70})
    pour(client, whiskey["bottles"][0]["id"], 350)

    assert values(client)["Lagavulin"] == (105, 0, 0)


def test_the_timeline_counts_added_finished_and_poured_per_month(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_whiskey(client, 3, country="Schottland")["bottles"][0]["id"]
    month = {"month": datetime.now(UTC).strftime("%Y-%m"), "type": "single_malt", "country": "Schottland"}
    pour(client, bottle_id, 40)
    dram_id = pour(client, bottle_id, 25)
    client.post(f"/api/bottles/{bottle_id}/finish")

    assert stats(client)["timeline"] == [month | {"added": 3, "finished": 1, "poured_ml": 65}]

    client.post(f"/api/bottles/{bottle_id}/unfinish")
    client.delete(f"/api/drams/{dram_id}?refund=true")
    assert stats(client)["timeline"] == [month | {"added": 3, "finished": 0, "poured_ml": 40}]


def test_a_whiskey_finished_completely_has_no_stock_row(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_whiskey(client)["bottles"][0]["id"]
    client.post(f"/api/bottles/{bottle_id}/open")
    client.post(f"/api/bottles/{bottle_id}/finish")

    assert stats(client)["stock"] == []
