"""Seam: the storage layout HTTP API (Cabinets with Shelves; admins only), real SQLite in a temp folder."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.fake_ha import AS_ADMIN, AS_KID, add_cabinet, household_client
from tests.helpers import new_whiskey

TARGET = {"target_temp_low": 12, "target_temp_high": 22, "humidity_entity": "", "temperature_entity": ""}


def save(client: TestClient, cabinet_id: int, shelves: list[dict[str, Any]], **fields: Any) -> tuple[int, Any]:
    body = {"name": "Cabinet", **TARGET, "shelves": shelves} | fields
    response = client.put(f"/api/cabinets/{cabinet_id}", json=body, headers=AS_ADMIN)
    return response.status_code, response.json()


def place(client: TestClient, bottle_id: int, **where: Any) -> None:
    assert client.put(f"/api/bottles/{bottle_id}/location", json=where).status_code == 200


def bottle_ids(whiskey: dict[str, Any]) -> list[int]:
    return [bottle["id"] for bottle in whiskey["bottles"]]


def test_admin_sets_up_two_different_cabinets_that_the_storage_view_shows(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    new_whiskey(client, 6)

    big = client.post(
        "/api/cabinets",
        json={
            "name": "Schrank",
            "target_temp_low": 15,
            "target_temp_high": 20,
            "humidity_entity": "",
            "temperature_entity": "sensor.cabinet_temperature",
            "shelves": [{"name": "Oben", "capacity": 20}, {"name": "", "capacity": 40}],
        },
        headers=AS_ADMIN,
    )
    add_cabinet(client, "Regal", (5,))

    assert big.status_code == 201
    storage = client.get("/api/storage").json()
    first, second = storage["cabinets"]
    assert [(s["position"], s["name"], s["capacity"], s["bottles"]) for s in first["shelves"]] == [
        (1, "Oben", 20, []),
        (2, "", 40, []),
    ]
    assert (first["target_temp_low"], first["target_temp_high"]) == (15, 20)
    assert (first["humidity_entity"], first["temperature_entity"]) == ("", "sensor.cabinet_temperature")
    assert (second["name"], len(second["shelves"])) == ("Regal", 1)
    assert (second["target_temp_low"], second["target_temp_high"]) == (12, 22)  # to begin with
    assert len(storage["not_placed"]) == 6  # captured Bottles start without a place


def test_only_admins_may_change_the_layout(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    cabinet_id = add_cabinet(client)["id"]
    cabinet = {"name": "Zwei", "shelves": [{"name": "", "capacity": 5}]}
    order = {"ids": [1]}

    for method, path, body in (
        ("POST", "/api/cabinets", cabinet),
        ("PUT", f"/api/cabinets/{cabinet_id}", cabinet),
        ("DELETE", f"/api/cabinets/{cabinet_id}", None),
        ("PUT", "/api/cabinets/order", order),
    ):
        assert client.request(method, path, json=body, headers=AS_KID).status_code == 403, path
    # Everyone may look at the storage.
    assert client.get("/api/storage", headers=AS_KID).status_code == 200


def test_saving_a_cabinet_keeps_changes_adds_removes_and_reorders_shelves(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    cabinet = add_cabinet(client, capacities=(10, 20, 30))
    top, middle, bottom = [t["id"] for t in cabinet["shelves"]]
    [bottle] = bottle_ids(new_whiskey(client))
    place(client, bottle, shelf_id=bottom)

    status, saved = save(
        client,
        cabinet["id"],
        [
            {"id": bottom, "name": "Unten", "capacity": 25},
            {"name": "Neu", "capacity": 5},
            {"id": top, "name": "", "capacity": 10},
        ],
        name="Umgebaut",
    )

    assert (status, saved["name"]) == (200, "Umgebaut")
    assert [(t["position"], t["name"], t["capacity"]) for t in saved["shelves"]] == [
        (1, "Unten", 25),
        (2, "Neu", 5),
        (3, "", 10),
    ]
    assert (saved["shelves"][0]["id"], saved["shelves"][2]["id"]) == (bottom, top)
    [shown] = client.get("/api/storage").json()["cabinets"]
    assert [s["id"] for s in shown["shelves"][0]["bottles"]] == [bottle]  # it moved with its shelf


def test_a_refused_save_changes_nothing_at_all(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    cabinet = add_cabinet(client, capacities=(10, 10))
    other = add_cabinet(client, "Anderer")
    top, bottom = [t["id"] for t in cabinet["shelves"]]
    for bottle in bottle_ids(new_whiskey(client, 3)):
        place(client, bottle, shelf_id=bottom)
    before = client.get("/api/storage").json()
    keep_top = {"id": top, "name": "geändert", "capacity": 50}
    keep_bottom = {"id": bottom, "name": "", "capacity": 10}

    assert save(client, cabinet["id"], [keep_top], name="X") == (409, {"detail": "shelf_in_use"})
    too_small = keep_bottom | {"capacity": 2}
    assert save(client, cabinet["id"], [keep_top, too_small], name="X") == (409, {"detail": "shelf_too_small"})
    foreign = {"id": other["shelves"][0]["id"], "name": "", "capacity": 10}
    unknown = (422, {"detail": "shelf_unknown"})
    assert save(client, cabinet["id"], [keep_top, keep_bottom, foreign], name="X") == unknown
    assert save(client, cabinet["id"], [keep_bottom, keep_bottom], name="X") == unknown
    assert save(client, 999, [keep_bottom]) == (404, {"detail": "cabinet_not_found"})
    assert client.get("/api/storage").json() == before

    assert save(client, cabinet["id"], [keep_bottom | {"capacity": 3}])[0] == 200  # exactly full is fine


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": " "},
        {"shelves": []},
        {"shelves": [{"name": "", "capacity": 0}]},
        {"shelves": [{"name": "", "capacity": 201}]},
        {"shelves": [{"name": "", "capacity": 1}] * 51},
        {"target_temp_low": 23, "target_temp_high": 22},
        {"target_temp_low": -11},
        {"target_temp_high": 41},
        {"humidity_entity": "light.kitchen"},
        {"humidity_entity": "sensor.a/../../config"},
        {"temperature_entity": "sensor."},
    ],
)
def test_impossible_cabinets_are_refused(tmp_path: Path, wrong: dict[str, Any]) -> None:
    client = household_client(tmp_path)
    body = {"name": "Cabinet", **TARGET, "shelves": [{"name": "", "capacity": 10}]}

    assert client.post("/api/cabinets", json=body | wrong, headers=AS_ADMIN).status_code == 422
    assert client.get("/api/storage").json()["cabinets"] == []


def test_a_cabinet_with_bottles_cannot_be_deleted(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    cabinet = add_cabinet(client)
    [bottle] = bottle_ids(new_whiskey(client))

    def delete() -> tuple[int, str]:
        response = client.delete(f"/api/cabinets/{cabinet['id']}", headers=AS_ADMIN)
        return response.status_code, response.text

    place(client, bottle, shelf_id=cabinet["shelves"][0]["id"])
    assert delete() == (409, '{"detail":"cabinet_not_empty"}')
    place(client, bottle)
    assert delete()[0] == 204
    assert delete()[0] == 404
    assert client.get("/api/storage").json()["cabinets"] == []


def test_cabinets_keep_the_order_they_are_given(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    ids = [add_cabinet(client, name)["id"] for name in ("A", "B", "C")]

    reordered = client.put("/api/cabinets/order", json={"ids": ids[::-1]}, headers=AS_ADMIN)

    assert reordered.status_code == 200
    assert [h["name"] for h in client.get("/api/storage").json()["cabinets"]] == ["C", "B", "A"]


def test_cabinet_names_are_unique_whatever_their_case(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    add_cabinet(client, "Büro")
    other = add_cabinet(client, "Stube")
    shelves = [{"id": t["id"], "name": "", "capacity": 10} for t in other["shelves"]]
    body = {"name": "BÜRO", "shelves": [{"name": "", "capacity": 1}]}

    twin = client.post("/api/cabinets", json=body, headers=AS_ADMIN)

    assert (twin.status_code, twin.json()) == (409, {"detail": "cabinet_name_taken"})
    assert save(client, other["id"], shelves, name="büro") == (409, {"detail": "cabinet_name_taken"})
    assert save(client, other["id"], shelves, name="STUBE")[0] == 200  # its own name in another case is fine
    assert [h["name"] for h in client.get("/api/storage").json()["cabinets"]] == ["Büro", "STUBE"]
