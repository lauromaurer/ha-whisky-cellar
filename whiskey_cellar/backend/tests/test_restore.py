"""Seam: restoring a ZIP backup over HTTP: check first, then replace everything."""

import io
import json
import shutil
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import db
from tests.fake_anthropic import VALID_KEY
from tests.fake_ha import AS_ADMIN, AS_KID, household_client
from tests.helpers import new_whiskey


def distilleries(client: TestClient) -> list[str]:
    return sorted(w["distillery"] for w in client.get("/api/whiskeys").json())


def labels_dir(tmp_path: Path) -> Path:
    path = tmp_path / "media" / "whiskey_cellar" / "labels"
    path.mkdir(parents=True, exist_ok=True)
    return path


def check(client: TestClient, data: bytes, headers: Any = AS_ADMIN) -> Any:
    return client.post("/api/restore/check", content=data, headers={**headers, "content-type": "application/zip"})


def zip_of(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return out.getvalue()


def test_a_backup_is_checked_first_then_replaces_everything_after_a_safety_copy(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    new_whiskey(client, 2, distillery="Im Backup")
    (labels_dir(tmp_path) / "old.jpg").write_bytes(b"in backup")
    backup = client.get("/api/backup", headers=AS_ADMIN).content
    new_whiskey(client, distillery="Später dazu")
    (labels_dir(tmp_path) / "later.jpg").write_bytes(b"added later")

    summary = check(client, backup).json()

    assert (summary["whiskeys"], summary["bottles"], summary["photos"]) == (1, 2, 1)
    assert summary["version"] and summary["created"]
    assert distilleries(client) == ["Im Backup", "Später dazu"]  # nothing changed yet

    result = client.post("/api/restore/apply", headers=AS_ADMIN).json()

    assert distilleries(client) == ["Im Backup"]
    assert sorted(p.name for p in labels_dir(tmp_path).iterdir()) == ["old.jpg"]
    safety = tmp_path / "restore-safety" / result["safety"]
    assert safety.is_file()
    with zipfile.ZipFile(safety) as archive:
        assert "labels/later.jpg" in archive.namelist()  # the state before can be restored again
    assert client.post("/api/restore/apply", headers=AS_ADMIN).status_code == 404  # used up


def test_the_api_key_stays_and_the_other_ai_settings_come_from_the_backup(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    client.put("/api/ai-settings", json={"provider": "ha", "enabled": False}, headers=AS_ADMIN)
    backup = client.get("/api/backup", headers=AS_ADMIN).content
    client.put(
        "/api/ai-settings",
        json={"provider": "anthropic", "anthropic_api_key": VALID_KEY, "enabled": True},
        headers=AS_ADMIN,
    )

    check(client, backup)
    client.post("/api/restore/apply", headers=AS_ADMIN)

    settings = client.get("/api/ai-settings", headers=AS_ADMIN).json()
    assert (settings["provider"], settings["enabled"]) == ("ha", False)
    assert settings["anthropic_key_hint"] is not None  # the key typed in this app stays


def test_an_older_backup_is_brought_up_to_date(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = household_client(tmp_path)
    new_whiskey(client, distillery="Alt")
    backup = client.get("/api/backup", headers=AS_ADMIN).content
    # A later version of the app, with one more migration than the backup knows.
    newer = tmp_path / "migrations"
    shutil.copytree(db.MIGRATIONS_DIR, newer)
    (newer / "999_later.sql").write_text("ALTER TABLE whiskey ADD COLUMN later TEXT NOT NULL DEFAULT 'new';")
    monkeypatch.setattr(db, "MIGRATIONS_DIR", newer)
    client = household_client(tmp_path / "later")

    assert check(client, backup).status_code == 200
    assert client.post("/api/restore/apply", headers=AS_ADMIN).status_code == 200

    assert distilleries(client) == ["Alt"]
    with db.Database(tmp_path / "later" / "storage.db").connect() as conn:
        assert conn.execute("SELECT later FROM whiskey").fetchone()[0] == "new"


def test_files_that_are_not_a_backup_of_this_app_are_refused(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    manifest = {"app": "whiskey_cellar", "format": 1, "version": "9.9.9", "schema": 999, "created": "2030-01-01"}

    assert check(client, b"not a zip").json()["detail"] == "not_a_zip"
    assert check(client, zip_of({"hello.txt": b"hi"})).json()["detail"] == "not_this_app"
    wine = json.dumps(manifest | {"app": "wine_cellar", "schema": 1}).encode()
    assert check(client, zip_of({"manifest.json": wine, "wine_cellar.db": b""})).json()["detail"] == "not_this_app"
    assert check(client, zip_of({"manifest.json": b"[]"})).json()["detail"] == "not_this_app"
    newer = zip_of({"manifest.json": json.dumps(manifest).encode(), "whiskey_cellar.db": b""})
    assert check(client, newer).json()["detail"] == "newer_version"
    broken = zip_of({"manifest.json": json.dumps(manifest | {"schema": 1}).encode(), "whiskey_cellar.db": b"junk"})
    assert check(client, broken).json()["detail"] == "damaged"
    assert client.post("/api/restore/apply", headers=AS_ADMIN).status_code == 404


def backup_files(client: TestClient) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(client.get("/api/backup", headers=AS_ADMIN).content)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def flip_byte(data: bytes, position: int) -> bytes:
    return data[:position] + bytes([data[position] ^ 0xFF]) + data[position + 1 :]


def test_a_damaged_entry_is_refused_by_the_check_and_nothing_is_kept(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    new_whiskey(client, distillery="Bleibt")
    (labels_dir(tmp_path) / "photo.jpg").write_bytes(b"the photo bytes")
    packed = client.get("/api/backup", headers=AS_ADMIN).content
    photo = flip_byte(packed, packed.index(b"the photo bytes"))  # its checksum is wrong now
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        header = archive.getinfo("whiskey_cellar.db").header_offset
    database = packed
    for offset in range(100, 140):  # inside the compressed database
        database = flip_byte(database, header + offset)

    for broken in (photo, database):
        response = check(client, broken)

        assert (response.status_code, response.json()["detail"]) == (422, "damaged")
        assert not (tmp_path / "restore-pending.zip").exists()
    assert client.post("/api/restore/apply", headers=AS_ADMIN).status_code == 404
    assert distilleries(client) == ["Bleibt"]


@pytest.mark.parametrize(
    "broken",
    [
        {"manifest.json": b"{not json"},
        {"manifest.json": b'{"app": "whiskey_cellar", "format": 1, "schema": "one"}'},
        {"manifest.json": b'{"app": "whiskey_cellar", "format": 1, "schema": null}'},
        {"whiskey_cellar.db": b"junk" * 2000},
        {"whiskey_cellar.db": b""},  # an empty file is a valid, empty SQLite database
        {"ai_settings.json": b"{not json"},
        {"ai_settings.json": b"[]"},
    ],
)
def test_unreadable_content_is_refused_as_damaged(tmp_path: Path, broken: dict[str, bytes]) -> None:
    client = household_client(tmp_path)

    response = check(client, zip_of(backup_files(client) | broken))

    assert (response.status_code, response.json()["detail"]) == (422, "damaged")
    assert not (tmp_path / "restore-pending.zip").exists()


def test_a_database_with_overwritten_pages_is_refused_as_damaged(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    new_whiskey(client, 20)
    files = backup_files(client)
    data = files["whiskey_cellar.db"]
    files["whiskey_cellar.db"] = data[:4096] + b"\xff" * (len(data) - 4096)

    assert check(client, zip_of(files)).json()["detail"] == "damaged"


def test_jobs_unfinished_in_the_backup_can_be_started_again_after_a_restore(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    whiskey_id = new_whiskey(client)["id"]
    with db.Database(tmp_path / "storage.db").connect() as conn:
        conn.execute("UPDATE whiskey SET profile_status = 'pending', look_status = 'pending'")
        conn.executemany(
            "INSERT INTO capture (front, count, status) VALUES ('x.jpg', 1, ?)", [("pending",), ("reading",)]
        )
    backup = client.get("/api/backup", headers=AS_ADMIN).content

    check(client, backup)
    assert client.post("/api/restore/apply", headers=AS_ADMIN).status_code == 200

    whiskey = client.get(f"/api/whiskeys/{whiskey_id}").json()
    assert (whiskey["profile_status"], whiskey["look_status"]) == ("failed", "failed")
    assert [c["status"] for c in client.get("/api/captures").json()] == ["failed", "failed"]


def test_a_restore_does_not_reset_the_ai_calls_counted_today(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    backup = client.get("/api/backup", headers=AS_ADMIN).content
    with db.Database(tmp_path / "storage.db").connect() as conn:
        conn.execute("INSERT INTO ai_call (day, count) VALUES (?, 7)", (date.today().isoformat(),))

    check(client, backup)
    assert client.post("/api/restore/apply", headers=AS_ADMIN).status_code == 200

    assert client.get("/api/ai-settings", headers=AS_ADMIN).json()["calls_today"] == 7


def test_photo_names_cannot_escape_the_labels_folder(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    good = client.get("/api/backup", headers=AS_ADMIN).content
    with zipfile.ZipFile(io.BytesIO(good)) as archive:
        files = {n: archive.read(n) for n in archive.namelist()}

    evil = zip_of(files | {"labels/../../escape.jpg": b"x"})

    assert check(client, evil).json()["detail"] == "damaged"


def test_only_admins_may_restore(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    backup = client.get("/api/backup", headers=AS_ADMIN).content

    assert check(client, backup, headers=AS_KID).status_code == 403
    assert client.post("/api/restore/apply", headers=AS_KID).status_code == 403
