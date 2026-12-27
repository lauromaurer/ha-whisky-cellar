"""Seam: the whiskey HTTP API, backed by a real SQLite file in a temp folder."""

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from threading import Event, Thread
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import Database
from app.whiskeys import fill_empty_fields, get_whiskey, reset_pending_jobs
from tests.fake_ha import FakeHomeAssistant, ha_client, in_ha
from tests.helpers import ALEX, JPEG, client_for, new_whiskey, whiskey_json

LAGAVULIN: dict[str, Any] = {
    "distillery": "Lagavulin",
    "bottler": "",
    "name": "",
    "type": "single_malt",
    "country": "Schottland",
    "region": "Islay",
    "age_years": 16,
    "abv": 43,
    "casks": "Bourbon, Oloroso Sherry",
    "smokiness": 5,
    "distilled_year": None,
    "bottled_year": 2021,
    "batch": "",
    "cask_strength": False,
    "non_chill_filtered": None,
    "natural_colour": True,
    "notes": "Geschenk",
}
INDEPENDENT: dict[str, Any] = {
    "distillery": "Caol Ila",
    "bottler": "Signatory Vintage",
    "name": "Très Fumé",
    "type": "single_malt",
    "age_years": 11,
    "batch": "Cask 318",
    "distilled_year": 2010,
}
BOURBON: dict[str, Any] = {"distillery": "Buffalo Trace", "type": "bourbon", "country": "USA", "age_years": None}
LOOK: dict[str, Any] = {
    "section": "round",
    "body_width": 0.3,
    "shoulder_height": 0.6,
    "neck_height": 0.72,
    "neck_width": 0.11,
    "shoulder_round": 0.7,
    "glass": "green",
    "liquid": "#c0782c",
    "cap": "cork",
    "cap_colour": "#202020",
    "label_bottom": 0.15,
    "label_top": 0.5,
    "label_wrap": 0.5,
    "label_colour": "#f0e8d8",
    "front_crop": {"left": 0.1, "top": 0.2, "right": 0.9, "bottom": 0.8},
    "back_crop": None,
}


def test_new_cellar_has_no_whiskeys(tmp_path: Path) -> None:
    response = client_for(tmp_path).get("/api/whiskeys")

    assert response.status_code == 200
    assert response.json() == []


def test_whiskeys_survive_an_app_restart(tmp_path: Path) -> None:
    new_whiskey(client_for(tmp_path))

    whiskeys = client_for(tmp_path).get("/api/whiskeys").json()

    assert [w["distillery"] for w in whiskeys] == ["Lagavulin"]


def test_capture_creates_the_whiskey_with_its_sealed_bottles_and_who_added_them(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bottles = {"count": 3, "size_ml": 500, "price": 79.9, "keep_sealed": True}

    response = client.post("/api/whiskeys", json=LAGAVULIN | {"bottles": bottles}, headers=ALEX)

    assert response.status_code == 201
    whiskey = response.json()
    assert {name: whiskey[name] for name in LAGAVULIN} == LAGAVULIN
    assert (whiskey["bottle_count"], whiskey["open_count"], whiskey["open_bottle"]) == (3, 0, None)
    assert len(whiskey["bottles"]) == 3
    first = whiskey["bottles"][0]
    assert first.pop("added_at")
    assert first == {
        "id": 1, "whiskey_id": whiskey["id"], "size_ml": 500, "level_ml": 500, "price": 79.9,
        "bottle_number": "", "keep_sealed": True, "state": "sealed", "added_by": "Alex",
        "opened_at": None, "opened_by": "", "finished_at": None, "finished_by": "",
        "shelf_id": None, "shelf_position": None, "shelf_name": None, "cabinet_id": None, "cabinet_name": None,
    }  # fmt: skip
    for name in ("profile", "profile_status", "open_months", "look", "look_status", "rating_avg", "label_url"):
        assert whiskey[name] is None, name
    assert whiskey["drams"] == []


def test_a_bottle_is_70_cl_unless_told_otherwise(tmp_path: Path) -> None:
    [bottle] = new_whiskey(client_for(tmp_path))["bottles"]

    assert (bottle["size_ml"], bottle["price"], bottle["keep_sealed"]) == (700, None, False)


def test_the_profile_read_during_capture_is_saved_with_its_advice(tmp_path: Path) -> None:
    client = client_for(tmp_path)

    new_whiskey(client, profile={"profile": {"body": 4}, "open_months": 12})

    [listed] = client.get("/api/whiskeys").json()
    assert (listed["profile"]["body"], listed["profile_status"], listed["open_months"]) == (4, "ok", 12)


def test_list_can_be_searched_and_filtered_by_type(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    for whiskey in (LAGAVULIN, INDEPENDENT, BOURBON):
        new_whiskey(client, **whiskey)

    def found(**params: str) -> list[str]:
        return [w["distillery"] for w in client.get("/api/whiskeys", params=params).json()]

    assert found() == ["Buffalo Trace", "Caol Ila", "Lagavulin"]
    for q in ("lagavulin", "islay", "schott", "sherry", "Lagavulin 16", "16 laga"):
        assert found(q=q) == ["Lagavulin"], q
    for q in ("signatory", "TRÈS", "cask 318"):  # accented letters ignore case too
        assert found(q=q) == ["Caol Ila"], q
    assert found(q="%") == []
    assert found(type="bourbon") == ["Buffalo Trace"]
    assert found(q="lagavulin", type="bourbon") == []


@pytest.mark.parametrize(
    "bad",
    [
        {"type": "vodka"},
        {"distillery": "   "},
        {"age_years": 0},
        {"abv": 19},
        {"abv": 96},
        {"smokiness": 6},
        {"distilled_year": 1799},
        {"bottles": {"count": 0}},
        {"bottles": {"count": 101}},
        {"bottles": {"size_ml": 19}},
        {"bottles": {"size_ml": 5001}},
        {"bottles": {"price": -1}},
    ],
)
def test_invalid_capture_is_rejected(tmp_path: Path, bad: dict[str, Any]) -> None:
    client = client_for(tmp_path)

    assert client.post("/api/whiskeys", json=whiskey_json(**bad)).status_code == 422
    assert client.get("/api/whiskeys").json() == []


def test_whiskey_can_be_corrected_and_keeps_its_bottles(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey_id = new_whiskey(client, 3, **LAGAVULIN)["id"]

    response = client.put(f"/api/whiskeys/{whiskey_id}", json=LAGAVULIN | {"age_years": 12})

    assert response.status_code == 200
    assert (response.json()["age_years"], response.json()["bottle_count"]) == (12, 3)
    assert client.put("/api/whiskeys/999", json=LAGAVULIN).status_code == 404


def test_whiskey_can_be_deleted_with_its_bottles_and_drams(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey = new_whiskey(client)
    client.post(f"/api/bottles/{whiskey['bottles'][0]['id']}/drams", json={"amount_ml": 40})

    assert client.delete(f"/api/whiskeys/{whiskey['id']}").status_code == 204
    assert client.get(f"/api/whiskeys/{whiskey['id']}").status_code == 404
    assert client.delete(f"/api/whiskeys/{whiskey['id']}").status_code == 404
    assert client.get("/api/whiskeys").json() == client.get("/api/drams").json() == []


def test_more_bottles_can_be_added_open_ones_come_first(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey = new_whiskey(client)
    more = client.post(f"/api/whiskeys/{whiskey['id']}/bottles", json={"count": 2, "size_ml": 1000}, headers=ALEX)
    assert more.status_code == 200
    first, second, third = (b["id"] for b in more.json()["bottles"])
    client.post(f"/api/bottles/{second}/drams", json={"amount_ml": 900})
    client.post(f"/api/bottles/{third}/open")

    detail = client.get(f"/api/whiskeys/{whiskey['id']}").json()

    assert [b["id"] for b in detail["bottles"]] == [second, third, first]
    assert (detail["bottle_count"], detail["open_count"]) == (3, 2)
    assert (detail["open_bottle"]["id"], detail["open_bottle"]["level_ml"]) == (second, 100)
    [listed] = client.get("/api/whiskeys").json()
    assert listed == {name: value for name, value in detail.items() if name not in ("bottles", "drams")}
    assert client.post("/api/whiskeys/999/bottles", json={"count": 1}).status_code == 404


def test_a_duplicate_is_the_same_bottling(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey_id = new_whiskey(client, 2, **INDEPENDENT)["id"]
    key = {n: INDEPENDENT[n] for n in ("distillery", "bottler", "name", "age_years", "batch", "distilled_year")}

    def duplicate(**overrides: Any) -> Any:
        response = client.post("/api/whiskeys/duplicate", json=key | overrides)
        assert response.status_code == 200
        return response.json()

    same = key | {"id": whiskey_id, "bottle_count": 2}
    assert duplicate(distillery=" caol ila", name="TRÈS FUMÉ ", batch="cask 318") == same
    for name, other in (
        ("distillery", "Ardbeg"), ("bottler", ""), ("name", ""), ("age_years", 12), ("age_years", None),
        ("batch", "Cask 319"), ("distilled_year", None),
    ):  # fmt: skip
        assert duplicate(**{name: other}) is None, name
    assert duplicate(distillery="") is None


def test_ai_suggestions_only_fill_empty_fields(tmp_path: Path) -> None:
    whiskey_id = new_whiskey(client_for(tmp_path), country="Schottland", cask_strength=False, smokiness=0)["id"]
    suggested = {
        "distillery": "Other", "type": "rye", "notes": "x",  # never touched
        "country": "Irland", "cask_strength": True, "smokiness": 3,  # already filled by the user
        "abv": 43, "casks": "Sherry", "natural_colour": False, "region": "", "batch": None,
    }  # fmt: skip

    with Database(tmp_path / "cellar.db").connect() as conn:
        assert fill_empty_fields(conn, whiskey_id, suggested) == ["abv", "casks", "natural_colour"]
        whiskey = get_whiskey(conn, whiskey_id)

    assert whiskey is not None
    assert (whiskey.distillery, whiskey.type, whiskey.notes) == ("Lagavulin", "single_malt", "")
    assert (whiskey.country, whiskey.cask_strength, whiskey.smokiness) == ("Schottland", False, 0)
    assert (whiskey.abv, whiskey.casks, whiskey.natural_colour) == (43, "Sherry", False)


# --- The 3D look ---


def test_a_look_is_set_by_hand_and_reset_to_the_default(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    url = f"/api/whiskeys/{new_whiskey(client)['id']}/look"

    saved = client.put(url, json={"look": LOOK})

    assert (saved.status_code, saved.json()["look"]) == (200, LOOK)
    assert client.get("/api/whiskeys").json()[0]["look"] == LOOK
    assert client.put(url, json={"look": LOOK | {"body_width": 2}}).status_code == 422
    reset = client.put(url, json={"look": None}).json()
    assert (reset["look"], reset["look_status"]) == (None, None)
    assert client.put("/api/whiskeys/999/look", json={"look": None}).status_code == 404


def test_the_look_is_built_from_the_photos_on_request(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(ai_answer={"glass": "green"})
    client = ha_client(in_ha(tmp_path), ha)
    url = f"/api/whiskeys/{new_whiskey(client)['id']}"
    no_photo = client.post(f"{url}/look")
    assert (no_photo.status_code, no_photo.json()["detail"]) == (409, "no_photo")
    for side in ("front", "back"):
        client.put(f"{url}/label?side={side}", content=JPEG, headers={"Content-Type": "image/jpeg"})

    response = client.post(f"{url}/look")

    assert (response.status_code, response.json()["look_status"]) == (202, "pending")
    whiskey = client.get(url).json()
    assert (whiskey["look_status"], whiskey["look"]["glass"]) == ("ok", "green")
    [call] = ha.ai_calls()
    assert len(call["attachments"]) == 2
    assert client.post("/api/whiskeys/999/look").status_code == 404


def test_a_failed_look_keeps_the_earlier_one(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(reachable=False))
    url = f"/api/whiskeys/{new_whiskey(client)['id']}"
    client.put(f"{url}/label", content=JPEG, headers={"Content-Type": "image/jpeg"})
    client.put(f"{url}/look", json={"look": LOOK})

    client.post(f"{url}/look")

    whiskey = client.get(url).json()
    assert whiskey["look"] == LOOK
    assert whiskey["look_status"] not in ("ok", "pending")


class BusyHomeAssistant(FakeHomeAssistant):
    """Calls `meanwhile(number of photos)` while the AI is still looking at them.

    The answer tells how many photos it saw: green glass for one, brown for two.
    """

    meanwhile: Callable[[int], None]

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/services/ai_task/generate_data"):
            photos = len(json.loads(request.content)["attachments"])
            self.meanwhile(photos)
            self.ai_answer = {"glass": "green" if photos == 1 else "brown"}
        return super().handle(request)


def add_photo(client: TestClient, url: str, side: str = "front") -> dict[str, Any]:
    response = client.put(f"{url}/label?side={side}", content=JPEG, headers={"Content-Type": "image/jpeg"})
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def test_the_newest_look_request_wins_when_an_older_one_ends_first(tmp_path: Path) -> None:
    ha = BusyHomeAssistant()
    client = ha_client(in_ha(tmp_path), ha)
    url = f"/api/whiskeys/{new_whiskey(client)['id']}"
    add_photo(client, url)
    second_started, first_ended = Event(), Event()
    second = Thread(target=lambda: client.post(f"{url}/look"))

    def meanwhile(photos: int) -> None:
        if photos == 1:
            add_photo(client, url, "back")
            second.start()
            assert second_started.wait(10)
        else:
            second_started.set()
            assert first_ended.wait(10)

    ha.meanwhile = meanwhile
    client.post(f"{url}/look")
    after_first = client.get(url).json()
    first_ended.set()
    second.join(10)

    assert (after_first["look"], after_first["look_status"]) == (None, "pending")
    whiskey = client.get(url).json()
    assert (whiskey["look"]["glass"], whiskey["look_status"]) == ("brown", "ok")


def test_a_look_of_replaced_photos_is_dropped_and_not_left_pending(tmp_path: Path) -> None:
    ha = BusyHomeAssistant()
    client = ha_client(in_ha(tmp_path), ha)
    url = f"/api/whiskeys/{new_whiskey(client)['id']}"
    add_photo(client, url)

    def meanwhile(photos: int) -> None:
        add_photo(client, url)

    ha.meanwhile = meanwhile

    client.post(f"{url}/look")

    whiskey = client.get(url).json()
    assert (whiskey["look"], whiskey["look_status"]) == (None, "failed")


def test_a_look_set_by_hand_meanwhile_stays(tmp_path: Path) -> None:
    ha = BusyHomeAssistant()
    client = ha_client(in_ha(tmp_path), ha)
    url = f"/api/whiskeys/{new_whiskey(client)['id']}"
    add_photo(client, url)
    by_hand = LOOK | {"glass": "blue"}

    def meanwhile(photos: int) -> None:
        client.put(f"{url}/look", json={"look": by_hand})

    ha.meanwhile = meanwhile

    client.post(f"{url}/look")

    whiskey = client.get(url).json()
    assert (whiskey["look"], whiskey["look_status"]) == (by_hand, "ok")


def test_a_new_photo_clears_the_crop_of_its_side_only(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    url = f"/api/whiskeys/{new_whiskey(client)['id']}"
    assert add_photo(client, url)["look"] is None  # no look yet: nothing to clear
    crop = LOOK["front_crop"]
    look = LOOK | {"back_crop": crop}
    client.put(f"{url}/look", json={"look": look})

    assert add_photo(client, url, "back")["look"] == look | {"back_crop": None}
    assert add_photo(client, url, "front")["look"] == look | {"back_crop": None, "front_crop": None}


def test_jobs_cut_off_by_a_restart_count_as_failed(tmp_path: Path) -> None:
    whiskey_id = new_whiskey(client_for(tmp_path))["id"]

    with Database(tmp_path / "cellar.db").connect() as conn:
        conn.execute("UPDATE whiskey SET profile_status = 'pending', look_status = 'pending'")
        reset_pending_jobs(conn)
        whiskey = get_whiskey(conn, whiskey_id)

    assert whiskey is not None
    assert (whiskey.profile_status, whiskey.look_status) == ("failed", "failed")


def test_a_failed_write_leaves_nothing_behind(tmp_path: Path) -> None:
    db = Database(tmp_path / "cellar.db")

    with pytest.raises(sqlite3.IntegrityError), db.connect() as conn:
        conn.execute("INSERT INTO whiskey (distillery, type) VALUES ('Lagavulin', 'single_malt')")
        conn.execute("INSERT INTO whiskey (distillery, type) VALUES ('Lagavulin', 'vodka')")

    assert client_for(tmp_path).get("/api/whiskeys/1").status_code == 404
