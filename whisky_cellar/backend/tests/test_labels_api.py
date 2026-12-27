"""Seam: photos of whiskies (front and back of the bottle) over HTTP; files live in the media folder HA reads."""

from pathlib import Path

from fastapi.testclient import TestClient

from tests.helpers import JPEG, OTHER_JPEG, new_whisky, client_for


def upload(client: TestClient, whisky_id: int, data: bytes, content_type: str = "image/jpeg") -> int:
    response = client.put(
        f"/api/whiskies/{whisky_id}/label", content=data, headers={"Content-Type": content_type}
    )
    return int(response.status_code)


def test_label_can_be_added_to_an_existing_whisky(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whisky = new_whisky(client)
    assert whisky["label_url"] is None

    assert upload(client, whisky["id"], JPEG) == 200

    label_url = client.get(f"/api/whiskies/{whisky['id']}").json()["label_url"]
    image = client.get(f"/{label_url}")
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/jpeg"
    assert image.content == JPEG


def test_new_label_replaces_the_old_one(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whisky_id = new_whisky(client)["id"]
    upload(client, whisky_id, JPEG)
    first_url = client.get(f"/api/whiskies/{whisky_id}").json()["label_url"]

    upload(client, whisky_id, OTHER_JPEG)

    second_url = client.get(f"/api/whiskies/{whisky_id}").json()["label_url"]
    assert second_url != first_url
    assert client.get(f"/{second_url}").content == OTHER_JPEG
    assert len(list((tmp_path / "media").rglob("*.jpg"))) == 1


def test_only_jpeg_labels_for_existing_whiskies_are_accepted(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whisky_id = new_whisky(client)["id"]

    assert upload(client, whisky_id, b"\x89PNG...", content_type="image/png") == 415
    assert upload(client, whisky_id, b"not really a jpeg") == 422
    assert upload(client, 999, JPEG) == 404
    assert client.get(f"/api/whiskies/{whisky_id}").json()["label_url"] is None


def test_deleting_a_whisky_deletes_its_label(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whisky_id = new_whisky(client)["id"]
    upload(client, whisky_id, JPEG)

    client.delete(f"/api/whiskies/{whisky_id}")

    assert list((tmp_path / "media").rglob("*.jpg")) == []


def test_back_photo_is_stored_next_to_the_front_photo(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    whisky_id = new_whisky(client)["id"]
    upload(client, whisky_id, JPEG)

    response = client.put(
        f"/api/whiskies/{whisky_id}/label?side=back",
        content=OTHER_JPEG,
        headers={"Content-Type": "image/jpeg"},
    )

    assert response.status_code == 200
    whisky = client.get(f"/api/whiskies/{whisky_id}").json()
    assert client.get(f"/{whisky['label_url']}").content == JPEG
    assert client.get(f"/{whisky['back_label_url']}").content == OTHER_JPEG

    client.delete(f"/api/whiskies/{whisky_id}")
    assert list((tmp_path / "media").rglob("*.jpg")) == []


def test_a_photo_uploaded_during_capture_becomes_the_whiskies(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    jpeg = {"Content-Type": "image/jpeg"}
    draft = client.post("/api/labels/drafts", content=JPEG, headers=jpeg).json()["draft"]

    whisky = new_whisky(client, draft_label=draft, draft_back_label="../cellar.db")

    assert client.get(f"/{whisky['label_url']}").content == JPEG
    assert whisky["back_label_url"] is None  # not a draft: ignored
