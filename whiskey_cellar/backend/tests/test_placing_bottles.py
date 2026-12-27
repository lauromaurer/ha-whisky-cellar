"""Seam: where Bottles stand (a Shelf or not placed), through the HTTP API, real SQLite."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.fake_ha import AS_ADMIN, add_cabinet, household_client
from tests.helpers import new_whiskey


def bottles(client: TestClient, count: int) -> tuple[int, list[int]]:
    """Save a Whiskey with `count` Bottles; returns the Whiskey id and the Bottle ids."""
    whiskey = new_whiskey(client, count)
    return whiskey["id"], [s["id"] for s in whiskey["bottles"]]


def shelves(client: TestClient, *capacities: int) -> list[int]:
    """A new Cabinet with these Shelves; returns the Shelf ids, top first."""
    return [t["id"] for t in add_cabinet(client, capacities=capacities)["shelves"]]


def place(client: TestClient, bottle_id: int, **where: Any) -> tuple[int, str | None]:
    response = client.put(f"/api/bottles/{bottle_id}/location", json=where)
    detail = response.json().get("detail")
    return response.status_code, detail if isinstance(detail, str) else None


def on_shelf(client: TestClient, shelf_id: int) -> list[int]:
    cabinets = client.get("/api/storage").json()["cabinets"]
    return [s["id"] for h in cabinets for t in h["shelves"] if t["id"] == shelf_id for s in t["bottles"]]


def not_placed(client: TestClient) -> list[int]:
    return [s["id"] for s in client.get("/api/storage").json()["not_placed"]]


def finish(client: TestClient, bottle_id: int) -> None:
    """Only an open Bottle can be finished."""
    assert client.post(f"/api/bottles/{bottle_id}/open").status_code == 200
    assert client.post(f"/api/bottles/{bottle_id}/finish").status_code == 200


def undo(client: TestClient, bottle_id: int) -> None:
    assert client.post(f"/api/bottles/{bottle_id}/unfinish").status_code == 200


def test_a_placed_bottle_shows_on_its_shelf(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    _, [first, second] = bottles(client, 2)
    _, bottom = shelves(client, 10, 10)

    assert place(client, first, shelf_id=bottom)[0] == 200  # no admin needed

    assert on_shelf(client, bottom) == [first]
    assert not_placed(client) == [second]


def test_a_full_shelf_takes_no_further_bottle(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    _, [*three, fourth] = bottles(client, 4)
    small, _ = shelves(client, 3, 10)
    for bottle_id in three:
        assert place(client, bottle_id, shelf_id=small)[0] == 200

    assert place(client, fourth, shelf_id=small) == (409, "shelf_full")

    assert on_shelf(client, small) == three
    assert not_placed(client) == [fourth]


def test_unknown_places_are_refused(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    _, [bottle] = bottles(client, 1)
    [shelf] = shelves(client, 10)

    assert place(client, bottle, shelf_id=999) == (404, "shelf_not_found")
    assert place(client, 999, shelf_id=shelf) == (404, "bottle_not_found")


def test_moving_a_bottle_frees_its_old_place(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    _, [first, second] = bottles(client, 2)
    top, bottom = shelves(client, 1, 1)
    place(client, first, shelf_id=top)

    # Staying on its own (full) shelf is fine; to another shelf and out again too.
    assert place(client, first, shelf_id=top)[0] == 200
    assert place(client, first, shelf_id=bottom)[0] == 200
    assert place(client, second, shelf_id=top)[0] == 200  # the top shelf is free again
    assert place(client, first)[0] == 200  # no place: back to "not placed"
    assert on_shelf(client, bottom) == []
    assert not_placed(client) == [first]


def test_an_open_bottle_keeps_its_place_and_can_be_moved(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    _, [bottle] = bottles(client, 1)
    top, bottom = shelves(client, 5, 5)
    place(client, bottle, shelf_id=top)

    assert client.post(f"/api/bottles/{bottle}/drams", json={"amount_ml": 40}).status_code == 200
    assert on_shelf(client, top) == [bottle]
    assert place(client, bottle, shelf_id=bottom)[0] == 200

    assert on_shelf(client, bottom) == [bottle]


def test_whiskey_detail_shows_where_each_bottle_stands(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    whiskey_id, [first, second] = bottles(client, 2)
    _, bottom = shelves(client, 10, 10)
    place(client, first, shelf_id=bottom)

    detail = client.get(f"/api/whiskeys/{whiskey_id}").json()

    where = {s["id"]: (s["cabinet_name"], s["shelf_position"]) for s in detail["bottles"]}
    assert where == {first: ("Cabinet", 2), second: (None, None)}


def test_the_storage_view_shows_each_bottle_with_its_whiskey_open_ones_first(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    whiskey = new_whiskey(client, 2, distillery="Alpha", name="Ten", type="rye", smokiness=2)
    sealed, opened = [b["id"] for b in whiskey["bottles"]]
    client.post(f"/api/bottles/{opened}/drams", json={"amount_ml": 40})

    first, second = client.get("/api/storage").json()["not_placed"]

    assert (first["id"], first["state"], first["size_ml"], first["level_ml"]) == (opened, "open", 700, 660)
    assert (second["id"], second["state"], second["level_ml"]) == (sealed, "sealed", 700)
    shown = (first["whiskey_id"], first["distillery"], first["name"], first["type"], first["smokiness"])
    assert shown == (whiskey["id"], "Alpha", "Ten", "rye", 2)
    assert (first["shelf_id"], first["cabinet_name"]) == (None, None)


def test_finishing_frees_the_place_and_undo_returns_the_bottle_there(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    _, [bottle] = bottles(client, 1)
    [shelf] = shelves(client, 10)
    place(client, bottle, shelf_id=shelf)

    finish(client, bottle)
    assert on_shelf(client, shelf) == []
    assert place(client, bottle, shelf_id=shelf) == (409, "bottle_not_in_cellar")
    undo(client, bottle)

    assert on_shelf(client, shelf) == [bottle]


def test_undo_leaves_the_bottle_not_placed_when_its_place_is_taken(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    _, [first, second] = bottles(client, 2)
    [shelf] = shelves(client, 1)
    place(client, first, shelf_id=shelf)
    finish(client, first)

    place(client, second, shelf_id=shelf)  # takes the freed place meanwhile
    undo(client, first)

    assert on_shelf(client, shelf) == [second]
    assert not_placed(client) == [first]


def test_undo_after_the_shelf_or_cabinet_was_deleted_leaves_the_bottle_not_placed(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    _, [first, second] = bottles(client, 2)
    cabinet = add_cabinet(client, capacities=(10, 10))
    top, bottom = [t["id"] for t in cabinet["shelves"]]
    place(client, first, shelf_id=top)
    place(client, second, shelf_id=bottom)
    finish(client, first)
    finish(client, second)

    url = f"/api/cabinets/{cabinet['id']}"
    only_bottom = {"name": "Cabinet", "shelves": [{"id": bottom, "name": "", "capacity": 10}]}
    assert client.put(url, json=only_bottom, headers=AS_ADMIN).status_code == 200
    undo(client, first)
    assert client.delete(url, headers=AS_ADMIN).status_code == 204
    undo(client, second)

    assert not_placed(client) == [first, second]


def other_device_just_before(
    monkeypatch: pytest.MonkeyPatch, db_path: Path, statement: str, sql: str, params: tuple[Any, ...]
) -> None:
    """Stand in for a second device: commit `sql` right before the app runs `statement`.

    Every app connection gets a trace callback; the first statement that starts with
    `statement` makes a second connection commit its change first.
    """
    real_connect = sqlite3.connect
    done = False

    def connect(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        conn: sqlite3.Connection = real_connect(*args, **kwargs)

        def trace(executed: str) -> None:
            nonlocal done
            if not done and executed.lstrip().startswith(statement):
                done = True
                other = real_connect(db_path)
                other.execute(sql, params)
                other.commit()
                other.close()

        conn.set_trace_callback(trace)
        return conn

    monkeypatch.setattr(sqlite3, "connect", connect)


@pytest.mark.parametrize(
    ("sql", "refused"),
    [
        ("UPDATE shelf SET capacity = 1 WHERE id = ?", (409, "shelf_full")),
        ("DELETE FROM shelf WHERE id = ?", (404, "shelf_not_found")),
    ],
)
def test_a_shelf_changed_while_placing_is_seen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sql: str, refused: tuple[int, str]
) -> None:
    client = household_client(tmp_path)
    _, [first, second] = bottles(client, 2)
    [shelf] = shelves(client, 2)
    if refused[1] == "shelf_full":
        place(client, first, shelf_id=shelf)
    other_device_just_before(monkeypatch, tmp_path / "storage.db", "UPDATE bottle", sql, (shelf,))

    assert place(client, second, shelf_id=shelf) == refused

    assert second in not_placed(client)


@pytest.mark.parametrize("refused", ["shelf_in_use", "shelf_too_small"])
def test_a_bottle_placed_while_the_cabinet_is_saved_keeps_its_shelf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refused: str
) -> None:
    client = household_client(tmp_path)
    _, [first, second] = bottles(client, 2)
    cabinet = add_cabinet(client, capacities=(5, 5))
    top, bottom = [t["id"] for t in cabinet["shelves"]]
    kept = [{"id": top, "name": "", "capacity": 5}]  # without the bottom shelf: delete it
    if refused == "shelf_too_small":
        place(client, first, shelf_id=bottom)
        kept.append({"id": bottom, "name": "", "capacity": 1})
    put = "UPDATE bottle SET shelf_id = ? WHERE id = ?"
    other_device_just_before(monkeypatch, tmp_path / "storage.db", "UPDATE cabinet", put, (bottom, second))

    response = client.put(
        f"/api/cabinets/{cabinet['id']}", json={"name": "Cabinet", "shelves": kept}, headers=AS_ADMIN
    )

    assert (response.status_code, response.json()["detail"]) == (409, refused)
    assert second in on_shelf(client, bottom)
