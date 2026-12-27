"""Seam: photos of whiskeys (front and back of the bottle) over HTTP; files live in the media folder HA reads."""

from pathlib import Path

from fastapi.testclient import TestClient

from tests.helpers import JPEG, OTHER_JPEG, new_whiskey, client_for


def upload(client: TestClient, whiskey_id: int, data: bytes, content_type: str = "image/jpeg") -> int:
    response = client.put(
        f"/api/whiskeys/{whiskey_id}/label", content=data, headers={"Content-Type": content_type}
    )
    return int(response.status_code)


def test_label_can_be_added_to_an_existing_whiskey(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey = new_whiskey(client)
    assert whiskey["label_url"] is None

    assert upload(client, whiskey["id"], JPEG) == 200

    label_url = client.get(f"/api/whiskeys/{whiskey['id']}").json()["label_url"]
    image = client.get(f"/{label_url}")
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/jpeg"
    assert image.content == JPEG


def test_new_label_replaces_the_old_one(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey_id = new_whiskey(client)["id"]
    upload(client, whiskey_id, JPEG)
    first_url = client.get(f"/api/whiskeys/{whiskey_id}").json()["label_url"]

    upload(client, whiskey_id, OTHER_JPEG)

    second_url = client.get(f"/api/whiskeys/{whiskey_id}").json()["label_url"]
    assert second_url != first_url
    assert client.get(f"/{second_url}").content == OTHER_JPEG
    assert len(list((tmp_path / "media").rglob("*.jpg"))) == 1


def test_only_jpeg_labels_for_existing_whiskeys_are_accepted(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey_id = new_whiskey(client)["id"]

    assert upload(client, whiskey_id, b"\x89PNG...", content_type="image/png") == 415
    assert upload(client, whiskey_id, b"not really a jpeg") == 422
    assert upload(client, 999, JPEG) == 404
    assert client.get(f"/api/whiskeys/{whiskey_id}").json()["label_url"] is None


def test_deleting_a_whiskey_deletes_its_label(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey_id = new_whiskey(client)["id"]
    upload(client, whiskey_id, JPEG)

    client.delete(f"/api/whiskeys/{whiskey_id}")

    assert list((tmp_path / "media").rglob("*.jpg")) == []


def test_back_photo_is_stored_next_to_the_front_photo(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whiskey_id = new_whiskey(client)["id"]
    upload(client, whiskey_id, JPEG)

    response = client.put(
        f"/api/whiskeys/{whiskey_id}/label?side=back",
        content=OTHER_JPEG,
        headers={"Content-Type": "image/jpeg"},
    )

    assert response.status_code == 200
    whiskey = client.get(f"/api/whiskeys/{whiskey_id}").json()
    assert client.get(f"/{whiskey['label_url']}").content == JPEG
    assert client.get(f"/{whiskey['back_label_url']}").content == OTHER_JPEG

    client.delete(f"/api/whiskeys/{whiskey_id}")
    assert list((tmp_path / "media").rglob("*.jpg")) == []


def test_a_photo_uploaded_during_capture_becomes_the_whiskeys(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    jpeg = {"Content-Type": "image/jpeg"}
    draft = client.post("/api/labels/drafts", content=JPEG, headers=jpeg).json()["draft"]

    whiskey = new_whiskey(client, draft_label=draft, draft_back_label="../cellar.db")

    assert client.get(f"/{whiskey['label_url']}").content == JPEG
    assert whiskey["back_label_url"] is None  # not a draft: ignored
