"""Shared by the HTTP tests: a client on a real SQLite file and minimal valid input."""

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.main import Settings, create_app

ALEX = {"X-Remote-User-Display-Name": "Alex"}
KIM = {"X-Remote-User-Display-Name": "Kim"}

# Smallest bytes that look like a JPEG (SOI marker ... EOI marker).
JPEG = b"\xff\xd8\xff\xe0" + b"photo-one" + b"\xff\xd9"
OTHER_JPEG = b"\xff\xd8\xff\xe0" + b"photo-two" + b"\xff\xd9"


def client_for(tmp_path: Path, **settings: Any) -> TestClient:
    """The app with its data below tmp_path; the same folder again = an app restart."""
    defaults: dict[str, Any] = {
        "version": "0",
        "static_dir": tmp_path / "static",
        "db_path": tmp_path / "cellar.db",
        "media_dir": tmp_path / "media",
    }
    return TestClient(create_app(Settings(**(defaults | settings))))


def whiskey_json(count: int = 1, bottles: dict[str, Any] | None = None, **overrides: Any) -> dict[str, Any]:
    """Body for POST /api/whiskeys: `count` Bottles (`bottles`: their size_ml, price ...); override any field."""
    return {
        "distillery": "Lagavulin",
        "name": "",
        "type": "single_malt",
        "age_years": 16,
        "bottles": {"count": count} | (bottles or {}),
    } | overrides


def new_whiskey(client: TestClient, count: int = 1, **overrides: Any) -> dict[str, Any]:
    """Save a whiskey as Alex and return its detail (with `bottles`)."""
    response = client.post("/api/whiskeys", json=whiskey_json(count, **overrides), headers=ALEX)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def new_cabinet(
    client: TestClient,
    name: str = "Schrank",
    capacities: tuple[int, ...] = (10, 10),
    headers: dict[str, str] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """Save a Cabinet with one Shelf per capacity, top first; returns it as the API does."""
    body = {"name": name, "shelves": [{"name": "", "capacity": c} for c in capacities]} | fields
    response = client.post("/api/cabinets", json=body, headers=headers)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result
