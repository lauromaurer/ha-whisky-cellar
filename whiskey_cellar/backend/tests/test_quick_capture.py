"""Seam: quick capture over HTTP (photos + quantity now, AI reading in the background,
checking later), with Home Assistant faked at the HTTP boundary."""

import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import captures
from app.db import Database
from tests.fake_ha import FakeHomeAssistant, ha_client, in_ha
from tests.helpers import JPEG, OTHER_JPEG, whiskey_json
from tests.test_label_reading import AI_READING, LABEL_TASK, read, upload_draft
from tests.test_profiles import AI_PROFILE

READ_AS_LAGAVULIN = {LABEL_TASK: AI_READING | AI_PROFILE}


def capture(client: TestClient, count: int = 3, back: bool = False, size_ml: int = 700) -> dict[str, Any]:
    body = {
        "front": upload_draft(client, JPEG),
        "back": upload_draft(client, OTHER_JPEG) if back else None,
        "count": count,
        "size_ml": size_ml,
    }
    response = client.post("/api/captures?lang=de", json=body)
    assert response.status_code == 201
    result: dict[str, Any] = response.json()
    return result


def pending(client: TestClient) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = client.get("/api/captures").json()
    return result


def whiskey_fields(reading: dict[str, Any]) -> dict[str, Any]:
    """What the user saves after checking: the reading as it is."""
    return {"type": "other"} | reading


def test_photos_and_quantity_are_read_in_the_background(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))

    created = capture(client, count=3, back=True, size_ml=500)

    assert created["status"] == "pending"
    (entry,) = pending(client)
    assert entry["status"] == "ready"
    assert (entry["count"], entry["size_ml"]) == (3, 500)
    assert entry["fields"]["distillery"] == "Lagavulin"
    assert entry["profile"]["profile"]["summary"]["de"] == "Kräftig und rauchig mit süssem Kern."
    assert entry["label_url"] and entry["back_label_url"]
    assert entry["duplicate"] is None


def test_saving_a_checked_capture_creates_the_whiskey_with_photos_and_profile(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    entry = capture(client, count=2, back=True, size_ml=500)
    reading = pending(client)[0]["fields"]

    response = client.post(f"/api/captures/{entry['id']}/save", json=whiskey_fields(reading))

    assert response.status_code == 201
    whiskey = response.json()
    assert whiskey["bottle_count"] == 2
    assert [(b["size_ml"], b["level_ml"], b["state"]) for b in whiskey["bottles"]] == [(500, 500, "sealed")] * 2
    assert whiskey["profile_status"] == "ok"
    assert client.get(f"/{whiskey['label_url']}").content == JPEG
    assert client.get(f"/{whiskey['back_label_url']}").content == OTHER_JPEG
    assert pending(client) == []


def test_a_duplicate_adds_its_bottles_to_the_existing_whiskey(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    first = capture(client, count=2)
    existing = client.post(
        f"/api/captures/{first['id']}/save", json=whiskey_fields(pending(client)[0]["fields"])
    ).json()

    second = capture(client, count=3)
    entry = pending(client)[0]
    assert entry["duplicate"]["id"] == existing["id"]

    response = client.post(f"/api/captures/{second['id']}/add-to/{existing['id']}")

    assert response.status_code == 200
    assert response.json()["bottle_count"] == 5
    assert pending(client) == []
    assert len(client.get("/api/whiskeys").json()) == 1


def test_failed_reading_can_be_retried(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(reachable=False)
    client = ha_client(in_ha(tmp_path), ha)
    entry = capture(client)
    assert pending(client)[0]["status"] == "failed"

    ha.reachable = True
    ha.task_answers = READ_AS_LAGAVULIN
    client.post(f"/api/captures/{entry['id']}/retry")

    assert pending(client)[0]["status"] == "ready"


def test_a_capture_can_be_discarded(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    entry = capture(client, back=True)

    assert client.delete(f"/api/captures/{entry['id']}").status_code == 204

    assert pending(client) == []
    assert list((tmp_path / "media").rglob("*.jpg")) == []


def test_capture_photos_outlive_the_cleanup_of_old_drafts(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    entry = capture(client)
    two_days_ago = time.time() - 2 * 24 * 3600
    for photo in (tmp_path / "media").rglob("*.jpg"):
        os.utime(photo, (two_days_ago, two_days_ago))

    upload_draft(client)  # a new draft triggers the cleanup of old drafts
    whiskey = client.post(
        f"/api/captures/{entry['id']}/save", json=whiskey_fields(pending(client)[0]["fields"])
    ).json()

    assert client.get(f"/{whiskey['label_url']}").content == JPEG


def test_unread_captures_are_read_after_a_restart(tmp_path: Path) -> None:
    settings = in_ha(tmp_path)
    offline = ha_client(settings, FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    # Simulate a crash mid-way: the capture is stored but never read.
    capture_without_reading = {
        "front": upload_draft(offline),
        "back": None,
        "count": 1,
    }
    offline.post("/api/captures?lang=de&read=false", json=capture_without_reading)
    assert pending(offline)[0]["status"] == "pending"

    ha = FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN)
    with ha_client(settings, ha) as restarted:  # `with` runs the app's startup
        deadline = time.monotonic() + 5  # reading runs in the background after startup
        while pending(restarted)[0]["status"] != "ready" and time.monotonic() < deadline:
            time.sleep(0.05)
        assert pending(restarted)[0]["status"] == "ready"


def test_normal_capture_reading_also_reports_a_duplicate(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    entry = capture(client)
    existing = client.post(
        f"/api/captures/{entry['id']}/save", json=whiskey_fields(pending(client)[0]["fields"])
    ).json()

    result = read(client, upload_draft(client))

    assert result["duplicate"]["id"] == existing["id"]


def test_quantity_size_and_price_can_be_corrected_when_adding_to_a_duplicate(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    first = capture(client, count=1)
    existing = client.post(
        f"/api/captures/{first['id']}/save", json=whiskey_fields(pending(client)[0]["fields"])
    ).json()
    second = capture(client, count=3)
    corrected = {"count": 1, "size_ml": 1000, "price": 95.5, "keep_sealed": True}

    whiskey = client.post(f"/api/captures/{second['id']}/add-to/{existing['id']}", json=corrected).json()

    bottles = sorted((b["size_ml"], b["price"], b["keep_sealed"]) for b in whiskey["bottles"])
    assert bottles == [(700, None, False), (1000, 95.5, True)]


def test_quantity_and_size_must_be_plausible(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant())
    front = upload_draft(client)

    for odd in ({"count": 0}, {"count": 101}, {"size_ml": 19}, {"size_ml": 5001}):
        body = {"front": front, "count": 1} | odd
        assert client.post("/api/captures", json=body).status_code == 422


def test_adding_to_an_unknown_whiskey_keeps_the_capture(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    entry = capture(client)

    assert client.post(f"/api/captures/{entry['id']}/add-to/999").status_code == 404

    assert len(pending(client)) == 1


def test_all_captures_stopped_by_the_limit_can_be_read_again_at_once(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN)
    limited = ha_client(in_ha(tmp_path, ai_daily_limit=0), ha)
    capture(limited)
    capture(limited)
    assert [c["status"] for c in pending(limited)] == ["limit", "limit"]

    next_day = ha_client(in_ha(tmp_path), ha)
    response = next_day.post("/api/captures/retry-all")

    assert response.status_code == 202
    assert [c["status"] for c in pending(next_day)] == ["ready", "ready"]


def test_a_duplicate_without_photos_takes_over_both_capture_photos(tmp_path: Path) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    typed = whiskey_json(
        distillery="lagavulin", name="Distillers Edition", age_years=16, batch="LGV 4/503", distilled_year=1998
    )
    whiskey_id = client.post("/api/whiskeys", json=typed).json()["id"]
    entry = capture(client, back=True)

    whiskey = client.post(f"/api/captures/{entry['id']}/add-to/{whiskey_id}").json()

    assert client.get(f"/{whiskey['label_url']}").content == JPEG
    assert client.get(f"/{whiskey['back_label_url']}").content == OTHER_JPEG


def slow_down(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Make one step of saving a capture take long enough for a second request to overlap."""
    step: Callable[..., Any] = getattr(captures, name)

    def slow(*args: Any) -> Any:
        time.sleep(0.3)
        return step(*args)

    monkeypatch.setattr(captures, name, slow)


def post_twice_at_once(client: TestClient, url: str, body: dict[str, Any]) -> list[int]:
    with ThreadPoolExecutor(2) as pool:
        requests = [pool.submit(client.post, url, json=body) for _ in range(2)]
        return sorted(r.result().status_code for r in requests)


def test_saving_a_capture_twice_at_once_creates_one_whiskey(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    entry = capture(client, count=2)
    fields = whiskey_fields(pending(client)[0]["fields"])
    slow_down(monkeypatch, "save_new_whiskey")

    assert post_twice_at_once(client, f"/api/captures/{entry['id']}/save", fields) == [201, 404]

    (whiskey,) = client.get("/api/whiskeys").json()
    assert whiskey["bottle_count"] == 2
    assert client.get(f"/{whiskey['label_url']}").content == JPEG


def test_adding_a_capture_twice_at_once_adds_its_bottles_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = ha_client(in_ha(tmp_path), FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    whiskey_id = client.post("/api/whiskeys", json=whiskey_json()).json()["id"]
    entry = capture(client, count=2)
    slow_down(monkeypatch, "add_bottles")
    corrected = {"count": 2, "size_ml": 700}

    url = f"/api/captures/{entry['id']}/add-to/{whiskey_id}"
    assert post_twice_at_once(client, url, corrected) == [200, 404]

    assert client.get(f"/api/whiskeys/{whiskey_id}").json()["bottle_count"] == 3


def test_captures_nobody_reads_any_more_can_be_retried(tmp_path: Path) -> None:
    settings = in_ha(tmp_path)
    client = ha_client(settings, FakeHomeAssistant(task_answers=READ_AS_LAGAVULIN))
    for _ in range(2):
        client.post("/api/captures?read=false", json={"front": upload_draft(client), "count": 1})
    capture(client)
    db = Database(settings.db_path)
    with db.connect() as conn:
        conn.execute("UPDATE capture SET status = 'reading' WHERE id = 2")

        captures.fail_unfinished_captures(conn)

    assert [c["status"] for c in pending(client)] == ["failed", "failed", "ready"]
