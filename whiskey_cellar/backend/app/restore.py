"""Restore a ZIP backup of this app: check it, then replace everything.

Two steps so nothing is lost by mistake: POST /api/restore/check stores the upload and
answers what is in it; POST /api/restore/apply first saves the current state as a safety
ZIP (newest 3 kept), then replaces database, label photos and AI settings. The API key of
this installation stays (backups never contain it). Older backups are migrated.
"""

import json
import shutil
import sqlite3
import tempfile
import zipfile
import zlib
from contextlib import closing
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app.ai import ANTHROPIC_MODELS, AiService
from app.backup import AI_SETTINGS, APP, DB_NAME, FORMAT, write_backup
from app.captures import fail_unfinished_captures
from app.db import Database, migrate
from app.labels import LabelStore
from app.users import AdminCheck, require_admin
from app.whiskeys import reset_pending_jobs

MAX_BYTES = 1024**3  # 1 GB: hundreds of photos fit easily
KEEP_SAFETY_COPIES = 3


class RestoreSummary(BaseModel):
    created: str
    version: str
    whiskeys: int
    bottles: int
    photos: int


class RestoreResult(BaseModel):
    whiskeys: int
    bottles: int
    photos: int
    safety: str  # file name of the safety copy (in /data/restore-safety)


def _refuse(code: str) -> HTTPException:
    """Codes the app turns into sentences: not_a_zip, not_this_app, newer_version, damaged, too_big."""
    return HTTPException(422, code)


def _photo_name(entry: str) -> str | None:
    """'labels/x.jpg' → 'x.jpg'; anything that could leave the labels folder is refused."""
    name = entry.removeprefix("labels/")
    if not name or "/" in name or "\\" in name or name.startswith(".") or name != Path(name).name:
        raise _refuse("damaged")
    return name


# What reading a damaged archive can raise (RuntimeError: encrypted or unknown compression).
UNREADABLE = (zipfile.BadZipFile, zlib.error, ValueError, EOFError, OSError, RuntimeError, sqlite3.DatabaseError)


def check_backup(path: Path, current_schema: int) -> RestoreSummary:
    """Read everything a restore needs once, so that applying it cannot fail half way."""
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as err:
        raise _refuse("not_a_zip") from err
    with archive:
        try:
            return _check_content(archive, current_schema)
        except UNREADABLE as err:
            raise _refuse("damaged") from err


def _check_content(archive: zipfile.ZipFile, current_schema: int) -> RestoreSummary:
    names = set(archive.namelist())
    manifest: Any = json.loads(archive.read("manifest.json")) if "manifest.json" in names else None
    if not isinstance(manifest, dict) or manifest.get("app") != APP or DB_NAME not in names:
        raise _refuse("not_this_app")
    schema = manifest.get("schema")
    if not isinstance(schema, int):
        raise _refuse("damaged")
    if manifest.get("format") != FORMAT or schema > current_schema:
        raise _refuse("newer_version")
    if archive.testzip() is not None:  # reads every entry and compares its checksum
        raise _refuse("damaged")
    photos = [_photo_name(n) for n in names if n.startswith("labels/") and not n.endswith("/")]
    if AI_SETTINGS in names and not isinstance(json.loads(archive.read(AI_SETTINGS)), dict):
        raise _refuse("damaged")
    with tempfile.TemporaryDirectory() as tmp, closing(_unpack_database(archive, Path(tmp))) as conn:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise _refuse("damaged")
        if conn.execute("PRAGMA user_version").fetchone()[0] != schema:
            raise _refuse("damaged")
        migrate(conn)  # as the restore will do
        whiskeys, bottles = _counts(conn)
    return RestoreSummary(
        created=str(manifest.get("created", "")),
        version=str(manifest.get("version", "")),
        whiskeys=whiskeys,
        bottles=bottles,
        photos=len(photos),
    )


def _unpack_database(archive: zipfile.ZipFile, folder: Path) -> sqlite3.Connection:
    copy = folder / DB_NAME
    copy.write_bytes(archive.read(DB_NAME))
    return sqlite3.connect(copy)


def _counts(conn: sqlite3.Connection) -> tuple[int, int]:
    """Number of Whiskeys and of Bottles."""
    row = conn.execute("SELECT (SELECT COUNT(*) FROM whiskey), (SELECT COUNT(*) FROM bottle)").fetchone()
    return int(row[0]), int(row[1])


def apply_backup(
    path: Path, db: Database, labels_dir: Path, ai: AiService, version: str, safety_dir: Path
) -> RestoreResult:
    # 1. The current state, so this restore can be undone with another restore.
    safety_dir.mkdir(parents=True, exist_ok=True)
    safety = safety_dir / f"whiskey-cellar-before-restore-{datetime.now():%Y-%m-%d-%H%M%S}.zip"
    write_backup(db, labels_dir, ai, version, safety)
    for old in sorted(safety_dir.glob("*.zip"))[:-KEEP_SAFETY_COPIES]:
        old.unlink(missing_ok=True)

    with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory() as tmp:
        # 2. Label photos: unpack beside the folder first, so it is never half full.
        fresh = labels_dir.with_name(labels_dir.name + ".restoring")
        shutil.rmtree(fresh, ignore_errors=True)
        fresh.mkdir(parents=True)
        photos = 0
        for entry in archive.namelist():
            if entry.startswith("labels/") and not entry.endswith("/"):
                (fresh / str(_photo_name(entry))).write_bytes(archive.read(entry))
                photos += 1

        # 3. Database: make the copy ready, then SQLite's backup writes it into the live file.
        with closing(_unpack_database(archive, Path(tmp))) as restored:
            migrate(restored)  # an older backup gets the newer tables and columns
            reset_pending_jobs(restored)  # nothing works on these jobs any more
            fail_unfinished_captures(restored)
            with db.connect() as live:
                calls = [tuple(row) for row in live.execute("SELECT day, count FROM ai_call")]
            # Today's AI calls were made, whatever the backup says: the daily limit stays.
            restored.execute("DELETE FROM ai_call")
            restored.executemany("INSERT INTO ai_call (day, count) VALUES (?, ?)", calls)
            restored.commit()
            whiskeys, bottles = _counts(restored)
            with db.connect() as live:
                restored.backup(live)

        # 4. Swap the photo folders.
        previous = labels_dir.with_name(labels_dir.name + ".previous")
        shutil.rmtree(previous, ignore_errors=True)
        if labels_dir.exists():
            labels_dir.rename(previous)
        fresh.rename(labels_dir)
        shutil.rmtree(previous, ignore_errors=True)

        # 5. AI settings from the backup, but this installation's API key stays.
        if AI_SETTINGS in archive.namelist():
            saved = json.loads(archive.read(AI_SETTINGS))
            current = ai.settings.load()
            ai.settings.save(
                replace(
                    current,
                    enabled=bool(saved.get("enabled", current.enabled)),
                    provider=saved.get("provider") if saved.get("provider") in ("ha", "anthropic") else current.provider,
                    anthropic_model=(
                        saved["anthropic_model"] if saved.get("anthropic_model") in ANTHROPIC_MODELS
                        else current.anthropic_model
                    ),
                )
            )
    return RestoreResult(whiskeys=whiskeys, bottles=bottles, photos=photos, safety=safety.name)


def build_router(
    db: Database, ai: AiService, labels: LabelStore, version: str, data_dir: Path, is_admin: AdminCheck
) -> APIRouter:
    router = APIRouter(prefix="/api/restore", dependencies=[Depends(require_admin(is_admin))])
    pending = data_dir / "restore-pending.zip"

    def current_schema() -> int:
        with db.connect() as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])

    @router.post("/check")
    async def check_route(request: Request) -> RestoreSummary:
        """Store the uploaded ZIP and say what is in it. Changes nothing yet."""
        data_dir.mkdir(parents=True, exist_ok=True)
        size = 0
        try:
            with pending.open("wb") as out:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise _refuse("too_big")
                    out.write(chunk)
            return check_backup(pending, current_schema())
        except BaseException:  # refused, or the upload broke off
            pending.unlink(missing_ok=True)
            raise

    @router.post("/apply")
    def apply_route() -> RestoreResult:
        """Replace everything with the checked ZIP, after a safety copy of the current state."""
        if not pending.is_file():
            raise HTTPException(404, "no checked backup")
        try:
            check_backup(pending, current_schema())  # still the file that was checked
            return apply_backup(pending, db, labels.dir, ai, version, data_dir / "restore-safety")
        finally:
            pending.unlink(missing_ok=True)

    @router.delete("/pending", status_code=204)
    def cancel_route() -> Response:
        pending.unlink(missing_ok=True)
        return Response(status_code=204)

    return router
