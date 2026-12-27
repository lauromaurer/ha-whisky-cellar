"""Backup and export: a ZIP of everything, and an Excel file to read or keep.

The ZIP is this app's own format (see restore.py): a consistent copy of the database,
the photos, the AI settings without the API key, and a manifest. Admins only.
"""

import io
import json
import os
import sqlite3
import tempfile
import zipfile
from datetime import date
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, Response
from fastapi.responses import FileResponse
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from starlette.background import BackgroundTask

from app.ai import AiService
from app.db import Database
from app.labels import LabelStore
from app.users import AdminCheck, require_admin

APP = "whiskey_cellar"
FORMAT = 1  # the ZIP layout; bump when it changes so a restore can tell
DB_NAME = "whiskey_cellar.db"
AI_SETTINGS = "ai_settings.json"
Lang = Literal["de", "en"]


def write_backup(db: Database, labels_dir: Path, ai: AiService, version: str, target: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / DB_NAME
        # SQLite's backup copies a consistent state even while the app writes.
        with db.connect() as source:
            destination = sqlite3.connect(copy)
            try:
                source.backup(destination)
                schema = destination.execute("PRAGMA user_version").fetchone()[0]
            finally:
                destination.close()
        config = ai.settings.load()
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(copy, DB_NAME)
            # Never the API key: a backup file may end up anywhere.
            archive.writestr(
                AI_SETTINGS,
                json.dumps({"enabled": config.enabled, "provider": config.provider,
                            "anthropic_model": config.anthropic_model}),
            )
            if labels_dir.is_dir():
                for photo in sorted(labels_dir.iterdir()):
                    if photo.is_file():  # JPEGs are compressed already
                        archive.write(photo, f"labels/{photo.name}", compress_type=zipfile.ZIP_STORED)
            archive.writestr(
                "manifest.json",
                json.dumps({"app": APP, "format": FORMAT, "version": version, "schema": schema,
                            "created": date.today().isoformat()}),
            )


# --- Excel --------------------------------------------------------------------

TEXTS: dict[Lang, dict[str, Any]] = {
    "de": {
        "bottles": "Flaschen", "drams": "Degustationen",
        "bottle_cols": ["Destillerie oder Marke", "Abfüller", "Name", "Typ", "Land", "Region", "Alter (Jahre)",
                        "Alkohol (%)", "Fässer", "Rauchigkeit (0-5)", "Destilliert", "Abgefüllt", "Batch",
                        "Fassstärke", "Nicht kühlfiltriert", "Naturfarben", "Flaschennummer", "Status",
                        "Grösse (ml)", "Füllstand (ml)", "Preis (CHF)", "Ort", "Verschlossen aufbewahren",
                        "Erfasst am", "Erfasst von", "Geöffnet am", "Geöffnet von", "Leer am", "Leer von",
                        "Notizen"],
        "dram_cols": ["Destillerie oder Marke", "Abfüller", "Name", "Alter (Jahre)", "Datum", "Von", "Menge (ml)",
                      "Wassertropfen", "Alkohol im Glas (%)", "Bewertung", "Nase", "Gaumen", "Abgang", "Notiz"],
        "type": {"single_malt": "Single Malt", "blended_malt": "Blended Malt", "blend": "Blend",
                 "bourbon": "Bourbon", "rye": "Rye", "other": "Andere"},
        "state": {"sealed": "Verschlossen", "open": "Offen", "finished": "Leer"},
        "yes_no": {1: "Ja", 0: "Nein", None: None},
        "shelf": "Tablar {position}",
    },
    "en": {
        "bottles": "Bottles", "drams": "Tastings",
        "bottle_cols": ["Distillery or brand", "Bottler", "Name", "Type", "Country", "Region", "Age (years)",
                        "Alcohol (%)", "Casks", "Smokiness (0-5)", "Distilled", "Bottled", "Batch",
                        "Cask strength", "Non-chill-filtered", "Natural colour", "Bottle number", "State",
                        "Size (ml)", "Level (ml)", "Price (CHF)", "Place", "Keep sealed",
                        "Added on", "Added by", "Opened on", "Opened by", "Finished on", "Finished by",
                        "Notes"],
        "dram_cols": ["Distillery or brand", "Bottler", "Name", "Age (years)", "Date", "By", "Amount (ml)",
                      "Water drops", "Alcohol in the glass (%)", "Rating", "Nose", "Palate", "Finish", "Note"],
        "type": {"single_malt": "Single Malt", "blended_malt": "Blended Malt", "blend": "Blend",
                 "bourbon": "Bourbon", "rye": "Rye", "other": "Other"},
        "state": {"sealed": "Sealed", "open": "Open", "finished": "Finished"},
        "yes_no": {1: "Yes", 0: "No", None: None},
        "shelf": "Shelf {position}",
    },
}


def _sheet(book: Workbook, title: str, header: list[str], rows: list[list[Any]], first: bool) -> None:
    sheet = book.active if first else book.create_sheet()
    assert sheet is not None
    sheet.title = title
    sheet.append(header)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in rows:
        # Excel files cannot hold control characters, e.g. from a pasted note.
        sheet.append([ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v for v in row])
    for cells in sheet.iter_rows(min_row=2):
        for cell in cells:
            if cell.data_type == "f":  # a note starting with "=" is text, not a formula
                cell.data_type = "s"
    sheet.freeze_panes = "A2"
    for column, name in zip(sheet.columns, header, strict=False):
        longest = max([len(name), *(len(str(c.value)) for c in column if c.value is not None)])
        sheet.column_dimensions[column[0].column_letter].width = min(40, longest + 2)


def _place(row: sqlite3.Row, text: dict[str, Any]) -> str:
    """e.g. "Cabinet 1, Shelf 2 (Top)"; "" = not placed."""
    if row["shelf_position"] is None:
        return ""
    shelf = text["shelf"].format(position=row["shelf_position"])
    return f"{row['cabinet']}, {shelf}" + (f" ({row['shelf']})" if row["shelf"] else "")


def export_excel(conn: sqlite3.Connection, lang: Lang) -> bytes:
    text = TEXTS[lang]
    yes_no = text["yes_no"]
    bottles = [
        [r["distillery"], r["bottler"], r["name"], text["type"][r["type"]], r["country"], r["region"],
         r["age_years"], r["abv"], r["casks"], r["smokiness"], r["distilled_year"], r["bottled_year"], r["batch"],
         yes_no[r["cask_strength"]], yes_no[r["non_chill_filtered"]], yes_no[r["natural_colour"]],
         r["bottle_number"], text["state"][r["state"]], r["size_ml"], r["level_ml"], r["price"], _place(r, text),
         yes_no[r["keep_sealed"]], r["added_at"], r["added_by"], r["opened_at"], r["opened_by"],
         r["finished_at"], r["finished_by"], r["notes"]]
        for r in conn.execute(
            """SELECT w.*, b.*, s.position AS shelf_position, s.name AS shelf, c.name AS cabinet
               FROM bottle b JOIN whiskey w ON w.id = b.whiskey_id
               LEFT JOIN shelf s ON s.id = b.shelf_id LEFT JOIN cabinet c ON c.id = s.cabinet_id
               ORDER BY w.distillery COLLATE NOCASE, w.name COLLATE NOCASE, w.age_years, w.id, b.id"""
        )
    ]
    drams = [
        list(row)
        for row in conn.execute(
            """SELECT w.distillery, w.bottler, w.name, w.age_years, d.at, d.by_user, d.amount_ml,
                      d.water_drops, d.drunk_abv, d.rating, d.nose, d.palate, d.finish, d.note
               FROM dram d JOIN bottle b ON b.id = d.bottle_id JOIN whiskey w ON w.id = b.whiskey_id
               ORDER BY d.at DESC, d.id DESC"""
        )
    ]
    book = Workbook()
    _sheet(book, text["bottles"], text["bottle_cols"], bottles, first=True)
    _sheet(book, text["drams"], text["dram_cols"], drams, first=False)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def build_router(db: Database, ai: AiService, labels: LabelStore, version: str, is_admin: AdminCheck) -> APIRouter:
    router = APIRouter(prefix="/api", dependencies=[Depends(require_admin(is_admin))])

    @router.get("/backup")
    def backup_route() -> FileResponse:
        """Everything as one ZIP: data, photos, AI settings (no API key)."""
        handle, name = tempfile.mkstemp(suffix=".zip")
        os.close(handle)
        target = Path(name)
        write_backup(db, labels.dir, ai, version, target)
        return FileResponse(
            target,
            media_type="application/zip",
            filename=f"whiskey-cellar-backup-{date.today().isoformat()}.zip",
            background=BackgroundTask(target.unlink, missing_ok=True),
        )

    @router.get("/export.xlsx")
    def excel_route(lang: Lang = "de") -> Response:
        """Bottles and tastings as an Excel file, column headers in the app's language."""
        with db.connect() as conn:
            data = export_excel(conn, lang)
        filename = f"whiskey-cellar-{date.today().isoformat()}.xlsx"
        return Response(
            data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return router
