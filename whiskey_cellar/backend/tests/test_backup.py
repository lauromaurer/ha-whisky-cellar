"""Seam: exporting a ZIP backup and an Excel file over HTTP."""

import io
import json
import sqlite3
import zipfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from tests.fake_anthropic import VALID_KEY
from tests.fake_ha import AS_ADMIN, AS_KID, add_cabinet, household_client
from tests.helpers import KIM, new_whiskey


def table(book: Any, sheet: str) -> list[dict[str, Any]]:
    header, *rows = book[sheet].values
    return [dict(zip(header, row, strict=True)) for row in rows]


def test_only_admins_may_export(tmp_path: Path) -> None:
    client = household_client(tmp_path)

    assert client.get("/api/backup", headers=AS_KID).status_code == 403
    assert client.get("/api/export.xlsx", headers=AS_KID).status_code == 403


def test_the_backup_holds_the_data_the_photos_and_never_the_api_key(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    whiskey = new_whiskey(client)
    labels = tmp_path / "media" / "whiskey_cellar" / "labels"
    labels.mkdir(parents=True, exist_ok=True)
    (labels / "photo-1.jpg").write_bytes(b"\xff\xd8 jpeg bytes")
    saved = client.put(
        "/api/ai-settings", json={"provider": "anthropic", "anthropic_api_key": VALID_KEY}, headers=AS_ADMIN
    )
    assert saved.json()["anthropic_key_hint"]

    response = client.get("/api/backup", headers=AS_ADMIN)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "whiskey-cellar-backup-" in response.headers["content-disposition"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = set(archive.namelist())
    assert names == {"manifest.json", "whiskey_cellar.db", "ai_settings.json", "labels/photo-1.jpg"}
    manifest = json.loads(archive.read("manifest.json"))
    assert (manifest["app"], manifest["format"]) == ("whiskey_cellar", 1)
    assert manifest["schema"] >= 1 and manifest["version"]
    assert archive.read("labels/photo-1.jpg") == b"\xff\xd8 jpeg bytes"
    assert json.loads(archive.read("ai_settings.json"))["provider"] == "anthropic"
    assert all(VALID_KEY.encode() not in archive.read(n) for n in names)
    db_copy = tmp_path / "copy.db"
    db_copy.write_bytes(archive.read("whiskey_cellar.db"))
    with sqlite3.connect(db_copy) as conn:
        assert conn.execute("SELECT id, distillery FROM whiskey").fetchall() == [
            (whiskey["id"], whiskey["distillery"])
        ]


def excel(client: TestClient, lang: str) -> Any:
    response = client.get(f"/api/export.xlsx?lang={lang}", headers=AS_ADMIN)
    assert response.status_code == 200
    assert "spreadsheetml" in response.headers["content-type"]
    return load_workbook(io.BytesIO(response.content))


def test_the_excel_file_has_one_row_per_bottle(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    whiskey = new_whiskey(
        client, distillery="Alpha", name="Ten", type="single_malt", age_years=10, abv=46.0, cask_strength=False,
        notes="=1+1", bottles={"count": 3, "size_ml": 700, "price": 59.5, "keep_sealed": False},
    )
    finished, opened, _ = [b["id"] for b in whiskey["bottles"]]
    cabinet = add_cabinet(client, "Schrank", shelves=[{"name": "Oben", "capacity": 5}])
    client.put(f"/api/bottles/{opened}/location", json={"shelf_id": cabinet["shelves"][0]["id"]})
    client.post(f"/api/bottles/{opened}/drams", json={"amount_ml": 40}, headers=KIM)
    client.post(f"/api/bottles/{finished}/open", headers=KIM)
    client.post(f"/api/bottles/{finished}/finish", headers=KIM)

    book = excel(client, "de")

    assert book.sheetnames == ["Flaschen", "Degustationen"]
    first, second, third = table(book, "Flaschen")
    assert (first["Destillerie oder Marke"], first["Name"], first["Typ"]) == ("Alpha", "Ten", "Single Malt")
    assert (first["Alter (Jahre)"], first["Alkohol (%)"], first["Preis (CHF)"]) == (10, 46, 59.5)
    assert (first["Fassstärke"], first["Naturfarben"]) == ("Nein", None)  # None = unknown
    assert (first["Status"], first["Füllstand (ml)"], first["Leer von"]) == ("Leer", 0, "Kim")
    assert first["Leer am"]
    assert (second["Status"], second["Grösse (ml)"], second["Füllstand (ml)"]) == ("Offen", 700, 660)
    assert (second["Ort"], second["Geöffnet von"]) == ("Schrank, Tablar 1 (Oben)", "Kim")
    assert (third["Status"], third["Füllstand (ml)"], third["Ort"]) == ("Verschlossen", 700, None)
    assert third["Geöffnet am"] is None
    notes = [c for cells in book["Flaschen"].iter_rows(min_row=2) for c in cells if c.value == "=1+1"]
    assert [c.data_type for c in notes] == ["s"] * 3  # text, not a formula


def test_the_excel_file_lists_the_tastings_newest_first(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    [bottle] = new_whiskey(client, distillery="Alpha", name="Ten")["bottles"]
    url = f"/api/bottles/{bottle['id']}/drams"
    client.post(url, json={"amount_ml": 40}, headers=KIM)
    tasted = {
        "amount_ml": 20, "water_drops": 6, "drunk_abv": 43.5, "rating": 4,
        "nose": "Honig", "palate": "Apfel", "finish": "lang", "note": "mit Wasser besser",
    }
    assert client.post(url, json=tasted, headers=KIM).status_code == 200

    newest, oldest = table(excel(client, "de"), "Degustationen")

    assert (newest["Destillerie oder Marke"], newest["Name"], newest["Von"]) == ("Alpha", "Ten", "Kim")
    assert (newest["Menge (ml)"], newest["Wassertropfen"], newest["Alkohol im Glas (%)"]) == (20, 6, 43.5)
    assert (newest["Bewertung"], newest["Nase"], newest["Gaumen"]) == (4, "Honig", "Apfel")
    assert (newest["Abgang"], newest["Notiz"]) == ("lang", "mit Wasser besser") and newest["Datum"]
    assert (oldest["Menge (ml)"], oldest["Wassertropfen"], oldest["Bewertung"]) == (40, None, None)


def test_the_excel_headers_follow_the_language(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    [bottle] = new_whiskey(client)["bottles"]
    [shelf] = add_cabinet(client, "Cabinet", (5,))["shelves"]
    client.put(f"/api/bottles/{bottle['id']}/location", json={"shelf_id": shelf["id"]})

    book = excel(client, "en")

    assert book.sheetnames == ["Bottles", "Tastings"]
    [row] = table(book, "Bottles")
    assert (row["State"], row["Place"], row["Keep sealed"]) == ("Sealed", "Cabinet, Shelf 1", "No")
    assert next(book["Tastings"].values)[:3] == ("Distillery or brand", "Bottler", "Name")


def test_control_characters_in_a_note_do_not_break_the_excel_file(tmp_path: Path) -> None:
    client = household_client(tmp_path)
    [bottle] = new_whiskey(client, notes="Zeile 1\nZeile\x0b 2\x00")["bottles"]
    dram = {"amount_ml": 20, "note": "gut\x07"}
    assert client.post(f"/api/bottles/{bottle['id']}/drams", json=dram).status_code == 200

    book = excel(client, "de")

    assert table(book, "Flaschen")[0]["Notizen"] == "Zeile 1\nZeile 2"
    assert table(book, "Degustationen")[0]["Notiz"] == "gut"
