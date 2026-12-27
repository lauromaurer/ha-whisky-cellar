"""Seam: opening, pouring, correcting the level, finishing and undo over HTTP, real SQLite in a temp folder."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.helpers import ALEX, KIM, client_for, new_cabinet, new_whiskey


def new_bottle(client: TestClient, **bottles: Any) -> int:
    """A new whiskey with one sealed Bottle; returns the Bottle's id."""
    bottle_id: int = new_whiskey(client, bottles=bottles)["bottles"][0]["id"]
    return bottle_id


def ok(response: Any) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def refused(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["detail"]


def pour(client: TestClient, bottle_id: int, amount_ml: int) -> Any:
    return client.post(f"/api/bottles/{bottle_id}/drams", json={"amount_ml": amount_ml}, headers=KIM)


def change(**overrides: Any) -> dict[str, Any]:
    return {"size_ml": 700, "price": None, "bottle_number": "", "keep_sealed": False} | overrides


def place(client: TestClient, bottle_id: int, shelf_id: int) -> None:
    ok(client.put(f"/api/bottles/{bottle_id}/location", json={"shelf_id": shelf_id}))


# --- Opening ---


def test_a_sealed_bottle_is_opened_without_pouring(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)

    result = ok(client.post(f"/api/bottles/{bottle_id}/open", headers=KIM))

    bottle = result["bottle"]
    assert (bottle["state"], bottle["level_ml"], bottle["opened_by"]) == ("open", 700, "Kim")
    assert bottle["opened_at"]
    assert result["dram"] is None
    assert result["whiskey"] == client.get(f"/api/whiskeys/{bottle['whiskey_id']}").json()
    assert result["whiskey"]["bottles"] == [bottle]
    assert result["whiskey"]["open_bottle"] == {
        "id": bottle_id, "size_ml": 700, "level_ml": 700, "opened_at": bottle["opened_at"],
    }  # fmt: skip
    assert refused(client.post(f"/api/bottles/{bottle_id}/open")) == (409, "bottle_not_sealed")


def test_a_bottle_to_keep_sealed_is_neither_opened_nor_poured(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client, keep_sealed=True)

    assert refused(client.post(f"/api/bottles/{bottle_id}/open")) == (409, "keep_sealed")
    assert refused(pour(client, bottle_id, 40)) == (409, "keep_sealed")
    assert client.get("/api/bottles/open").json() == []


def test_an_untouched_bottle_can_be_resealed(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    assert refused(client.post(f"/api/bottles/{bottle_id}/reseal")) == (409, "bottle_not_open")
    client.post(f"/api/bottles/{bottle_id}/open", headers=KIM)

    bottle = ok(client.post(f"/api/bottles/{bottle_id}/reseal"))["bottle"]

    assert (bottle["state"], bottle["opened_at"], bottle["opened_by"]) == ("sealed", None, "")


def test_a_bottle_with_a_dram_or_a_lower_level_cannot_be_resealed(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    tasted, lowered = new_bottle(client), new_bottle(client)
    client.post(f"/api/bottles/{tasted}/open")
    pour(client, tasted, 0)  # full, but with taste notes
    client.post(f"/api/bottles/{lowered}/open")
    client.put(f"/api/bottles/{lowered}/level", json={"level_ml": 699})

    for bottle_id in (tasted, lowered):
        assert refused(client.post(f"/api/bottles/{bottle_id}/reseal")) == (409, "bottle_not_full")


# --- Pouring and the level ---


def test_pouring_opens_the_bottle_and_lowers_its_level(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)

    result = ok(pour(client, bottle_id, 40))

    assert (result["bottle"]["state"], result["bottle"]["level_ml"]) == ("open", 660)
    assert result["bottle"]["opened_by"] == "Kim"
    assert (result["dram"]["bottle_id"], result["dram"]["amount_ml"]) == (bottle_id, 40)
    assert result["whiskey"]["drams"] == [result["dram"]]
    assert ok(pour(client, bottle_id, 60))["bottle"]["level_ml"] == 600


def test_pouring_takes_no_more_than_what_is_left(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client, size_ml=50)

    result = ok(pour(client, bottle_id, 80))

    assert (result["dram"]["amount_ml"], result["bottle"]["level_ml"]) == (50, 0)
    assert result["bottle"]["state"] == "open"  # empty, but only the user finishes it
    assert ok(pour(client, bottle_id, 40))["dram"]["amount_ml"] == 0


def test_tasting_notes_without_a_pour_need_an_open_bottle(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)

    assert refused(pour(client, bottle_id, 0)) == (409, "bottle_sealed")
    client.post(f"/api/bottles/{bottle_id}/open")
    result = ok(pour(client, bottle_id, 0))

    assert (result["dram"]["amount_ml"], result["bottle"]["level_ml"]) == (0, 700)


@pytest.mark.parametrize("amount", [-1, 5001])
def test_an_impossible_amount_is_rejected(tmp_path: Path, amount: int) -> None:
    client = client_for(tmp_path)

    assert pour(client, new_bottle(client), amount).status_code == 422


def test_the_level_of_an_open_bottle_can_be_corrected(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    url = f"/api/bottles/{bottle_id}/level"
    assert refused(client.put(url, json={"level_ml": 300})) == (409, "bottle_not_open")
    client.post(f"/api/bottles/{bottle_id}/open")

    for level in (300, 0, 700):
        result = ok(client.put(url, json={"level_ml": level}))
        assert (result["bottle"]["level_ml"], result["dram"]) == (level, None)
    for level in (-1, 701):
        assert client.put(url, json={"level_ml": level}).status_code == 422
    assert client.get("/api/bottles/open").json()[0]["level_ml"] == 700


# --- Details of a Bottle ---


def test_details_of_a_sealed_bottle_can_be_changed(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)

    new = change(size_ml=1000, price=89.5, bottle_number=" 123 / 600 ", keep_sealed=True)
    bottle = ok(client.put(f"/api/bottles/{bottle_id}", json=new))["bottle"]

    assert {name: bottle[name] for name in new} == new | {"bottle_number": "123 / 600"}
    assert bottle["level_ml"] == 1000  # sealed = full
    assert client.put(f"/api/bottles/{bottle_id}", json=change(size_ml=19)).status_code == 422
    assert client.put(f"/api/bottles/{bottle_id}", json=change(price=-1)).status_code == 422


def test_a_smaller_size_caps_the_level_of_an_open_bottle(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    pour(client, bottle_id, 100)
    url = f"/api/bottles/{bottle_id}"

    assert ok(client.put(url, json=change(size_ml=1000)))["bottle"]["level_ml"] == 600
    assert ok(client.put(url, json=change(size_ml=500)))["bottle"]["level_ml"] == 500
    assert refused(client.put(url, json=change(keep_sealed=True))) == (409, "bottle_not_sealed")


def test_a_smaller_size_of_a_finished_bottle_also_caps_the_level_undo_restores(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    pour(client, bottle_id, 100)
    client.post(f"/api/bottles/{bottle_id}/finish")

    finished = ok(client.put(f"/api/bottles/{bottle_id}", json=change(size_ml=500)))["bottle"]
    assert (finished["state"], finished["level_ml"]) == ("finished", 0)
    assert ok(client.post(f"/api/bottles/{bottle_id}/unfinish"))["bottle"]["level_ml"] == 500


def test_a_bottle_can_be_deleted_with_its_drams(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    first, second = (b["id"] for b in new_whiskey(client, 2)["bottles"])
    pour(client, first, 40)

    assert client.delete(f"/api/bottles/{first}").status_code == 204

    [whiskey] = client.get("/api/whiskeys").json()
    assert (whiskey["bottle_count"], whiskey["open_count"]) == (1, 0)
    assert client.get("/api/drams").json() == []
    assert client.delete(f"/api/bottles/{first}").status_code == 404
    assert client.get(f"/api/whiskeys/{whiskey['id']}").json()["bottles"][0]["id"] == second


# --- Finishing and undo ---


def test_finishing_takes_an_open_bottle_out_of_the_cellar(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey = new_whiskey(client, country="Schottland", region="Islay")
    bottle_id = whiskey["bottles"][0]["id"]
    assert refused(client.post(f"/api/bottles/{bottle_id}/finish")) == (409, "bottle_not_open")
    pour(client, bottle_id, 40)

    result = ok(client.post(f"/api/bottles/{bottle_id}/finish", headers=ALEX))

    bottle = result["bottle"]
    assert (bottle["state"], bottle["level_ml"], bottle["finished_by"]) == ("finished", 0, "Alex")
    assert bottle["finished_at"]
    assert (result["whiskey"]["bottle_count"], result["whiskey"]["bottles"]) == (0, [])
    assert len(result["whiskey"]["drams"]) == 1  # the tastings stay
    assert client.get("/api/whiskeys").json() == []
    [listed] = client.get("/api/bottles/finished").json()
    assert {name: listed[name] for name in bottle} == bottle
    assert (listed["distillery"], listed["age_years"], listed["region"]) == ("Lagavulin", 16, "Islay")
    for path in ("finish", "open", "reseal"):
        assert client.post(f"/api/bottles/{bottle_id}/{path}").status_code == 409
    assert refused(pour(client, bottle_id, 40)) == (409, "bottle_finished")


def test_undo_brings_back_the_level_and_the_place(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottle_id = new_bottle(client)
    shelf_id = new_cabinet(client, capacities=(1,))["shelves"][0]["id"]
    place(client, bottle_id, shelf_id)
    before = ok(pour(client, bottle_id, 40))
    assert ok(client.post(f"/api/bottles/{bottle_id}/finish"))["bottle"]["shelf_id"] is None

    result = ok(client.post(f"/api/bottles/{bottle_id}/unfinish"))

    assert result == before | {"dram": None}
    assert (result["bottle"]["level_ml"], result["bottle"]["shelf_id"]) == (660, shelf_id)
    assert client.get("/api/bottles/finished").json() == []
    with sqlite3.connect(tmp_path / "cellar.db") as conn:
        assert conn.execute("SELECT prev_shelf_id, prev_level_ml FROM bottle").fetchone() == (None, None)
    assert refused(client.post(f"/api/bottles/{bottle_id}/unfinish")) == (409, "bottle_not_finished")


def test_undo_leaves_the_bottle_not_placed_when_its_shelf_is_full(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    first, second = (b["id"] for b in new_whiskey(client, 2)["bottles"])
    shelf_id = new_cabinet(client, capacities=(1,))["shelves"][0]["id"]
    place(client, first, shelf_id)
    pour(client, first, 40)
    client.post(f"/api/bottles/{first}/finish")
    place(client, second, shelf_id)

    result = ok(client.post(f"/api/bottles/{first}/unfinish"))

    assert {b["id"]: b["shelf_id"] for b in result["whiskey"]["bottles"]} == {first: None, second: shelf_id}


# --- Lists ---


def test_open_bottles_are_listed_longest_open_first_and_finished_ones_newest_first(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    first, second, _ = (b["id"] for b in new_whiskey(client, 3)["bottles"])
    for bottle_id in (first, second):
        client.post(f"/api/bottles/{bottle_id}/open")
    with sqlite3.connect(tmp_path / "cellar.db") as conn:
        conn.execute("UPDATE bottle SET opened_at = '2025-01-01 20:00:00' WHERE id = ?", (second,))

    assert [b["id"] for b in client.get("/api/bottles/open").json()] == [second, first]

    for bottle_id in (second, first):
        client.post(f"/api/bottles/{bottle_id}/finish")
    with sqlite3.connect(tmp_path / "cellar.db") as conn:
        conn.execute("UPDATE bottle SET finished_at = '2025-01-02 20:00:00' WHERE id = ?", (first,))
    assert [b["id"] for b in client.get("/api/bottles/finished").json()] == [second, first]
    assert client.get("/api/bottles/open").json() == []


def test_an_unknown_bottle_is_not_found(tmp_path: Path) -> None:
    client = client_for(tmp_path)

    for path in ("open", "reseal", "finish", "unfinish"):
        assert refused(client.post(f"/api/bottles/999/{path}")) == (404, "bottle_not_found")
    assert pour(client, 999, 40).status_code == 404
    assert client.put("/api/bottles/999/level", json={"level_ml": 1}).status_code == 404
    assert client.put("/api/bottles/999", json=change()).status_code == 404
