"""Opening a Bottle, pouring Drams from it, correcting its level, finishing it, and undo.

States (see GLOSSARY.md): 'sealed' -> 'open' -> 'finished', and back with undo.
A sealed Bottle is always full; an open one keeps its place; a finished one has none.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints

from app.db import Database
from app.storage import LayoutRefused, LocationIn, place_bottle
from app.whiskeys import (
    BRIEF_COLUMNS,
    LISTED_BOTTLE_SQL,
    Bottle,
    Dram,
    ListedBottle,
    Price,
    SizeMl,
    UserHeader,
    WhiskeyBrief,
    WhiskeyDetail,
    brief_values,
    get_whiskey,
    to_listed_bottle,
)

TasteText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class BottleChange(BaseModel):
    size_ml: SizeMl
    price: Price | None
    bottle_number: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
    keep_sealed: bool


class LevelIn(BaseModel):
    level_ml: int = Field(ge=0)


class DramNotes(BaseModel):
    """What can be changed after pouring."""

    water_drops: int | None = Field(default=None, ge=0, le=1000)
    drunk_abv: float | None = Field(default=None, ge=1, le=95)  # after adding water
    rating: int | None = Field(default=None, ge=1, le=5)
    nose: TasteText = ""
    palate: TasteText = ""
    finish: TasteText = ""
    note: TasteText = ""


class DramIn(DramNotes):
    amount_ml: int = Field(ge=0, le=5000)  # 0 = only taste notes


class ListedDram(Dram, WhiskeyBrief):
    pass


class BottleResult(BaseModel):
    """Answer to anything done to a Bottle: the Bottle, the Dram it made, and its Whiskey now."""

    bottle: Bottle
    dram: Dram | None
    whiskey: WhiskeyDetail


_NOTE_COLUMNS = tuple(DramNotes.model_fields)  # same names in the table


def _bottle(conn: sqlite3.Connection, bottle_id: int) -> Bottle:
    row = conn.execute(LISTED_BOTTLE_SQL + " WHERE b.id = ?", (bottle_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "bottle_not_found")
    return Bottle.model_validate(dict(row))


def _open_bottle(conn: sqlite3.Connection, bottle_id: int) -> Bottle:
    bottle = _bottle(conn, bottle_id)
    if bottle.state != "open":
        raise HTTPException(409, "bottle_not_open")
    return bottle


def _dram(conn: sqlite3.Connection, dram_id: int) -> Dram:
    row = conn.execute(
        "SELECT d.*, b.whiskey_id FROM dram d JOIN bottle b ON b.id = d.bottle_id WHERE d.id = ?", (dram_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "dram_not_found")
    return Dram.model_validate(dict(row))


def _result(conn: sqlite3.Connection, bottle_id: int, dram: Dram | None = None) -> BottleResult:
    bottle = _bottle(conn, bottle_id)
    whiskey = get_whiskey(conn, bottle.whiskey_id)
    assert whiskey is not None
    return BottleResult(bottle=bottle, dram=dram, whiskey=whiskey)


def _set_level(conn: sqlite3.Connection, bottle_id: int, level_ml: int) -> None:
    conn.execute("UPDATE bottle SET level_ml = ? WHERE id = ?", (level_ml, bottle_id))


def open_bottle(conn: sqlite3.Connection, bottle_id: int, user: str) -> BottleResult:
    bottle = _bottle(conn, bottle_id)
    if bottle.state == "finished":
        raise HTTPException(409, "bottle_finished")
    if bottle.state == "open":
        raise HTTPException(409, "bottle_not_sealed")
    if bottle.keep_sealed:
        raise HTTPException(409, "keep_sealed")
    conn.execute(
        "UPDATE bottle SET state = 'open', opened_at = CURRENT_TIMESTAMP, opened_by = ? WHERE id = ?",
        (user, bottle_id),
    )
    return _result(conn, bottle_id)


def reseal_bottle(conn: sqlite3.Connection, bottle_id: int) -> BottleResult:
    """Undo opening: only while the Bottle is full and nobody tasted it."""
    bottle = _open_bottle(conn, bottle_id)
    tasted = conn.execute("SELECT 1 FROM dram WHERE bottle_id = ?", (bottle_id,)).fetchone()
    if tasted or bottle.level_ml < bottle.size_ml:
        raise HTTPException(409, "bottle_not_full")
    conn.execute(
        "UPDATE bottle SET state = 'sealed', opened_at = NULL, opened_by = '' WHERE id = ?", (bottle_id,)
    )
    return _result(conn, bottle_id)


def pour(conn: sqlite3.Connection, bottle_id: int, dram: DramIn, user: str) -> BottleResult:
    """Pour a Dram: opens a sealed Bottle and takes at most what is left."""
    bottle = _bottle(conn, bottle_id)
    if bottle.state == "finished":
        raise HTTPException(409, "bottle_finished")
    if bottle.state == "sealed":
        if dram.amount_ml == 0:
            raise HTTPException(409, "bottle_sealed")
        open_bottle(conn, bottle_id, user)
    taken = min(dram.amount_ml, bottle.level_ml)
    _set_level(conn, bottle_id, bottle.level_ml - taken)
    dram_id = conn.execute(
        f"""INSERT INTO dram (bottle_id, by_user, amount_ml, {", ".join(_NOTE_COLUMNS)})
            VALUES (?, ?, ?, {", ".join("?" * len(_NOTE_COLUMNS))})""",
        (bottle_id, user, taken, *(getattr(dram, column) for column in _NOTE_COLUMNS)),
    ).lastrowid
    assert dram_id is not None
    return _result(conn, bottle_id, _dram(conn, dram_id))


def correct_level(conn: sqlite3.Connection, bottle_id: int, level_ml: int) -> BottleResult:
    if level_ml > _open_bottle(conn, bottle_id).size_ml:
        raise HTTPException(422, "level_above_size")
    _set_level(conn, bottle_id, level_ml)
    return _result(conn, bottle_id)


def update_bottle(conn: sqlite3.Connection, bottle_id: int, change: BottleChange) -> BottleResult:
    """Change a Bottle's details; a sealed one stays full, others never hold more than their size."""
    bottle = _bottle(conn, bottle_id)
    if change.keep_sealed and bottle.state != "sealed":
        raise HTTPException(409, "bottle_not_sealed")
    level = change.size_ml if bottle.state == "sealed" else min(bottle.level_ml, change.size_ml)
    conn.execute(
        """UPDATE bottle SET size_ml = :size_ml, price = :price, bottle_number = :bottle_number,
                  keep_sealed = :keep_sealed, level_ml = :level, prev_level_ml = MIN(prev_level_ml, :size_ml)
           WHERE id = :id""",
        change.model_dump() | {"level": level, "id": bottle_id},
    )
    return _result(conn, bottle_id)


def finish_bottle(conn: sqlite3.Connection, bottle_id: int, user: str) -> BottleResult:
    """The Bottle is empty: frees its place, but remembers place and level for undo."""
    _open_bottle(conn, bottle_id)
    # In an UPDATE the right-hand sides read the row as it was.
    conn.execute(
        """UPDATE bottle SET state = 'finished', finished_at = CURRENT_TIMESTAMP, finished_by = ?,
                  prev_shelf_id = shelf_id, prev_level_ml = level_ml, shelf_id = NULL, level_ml = 0
           WHERE id = ?""",
        (user, bottle_id),
    )
    return _result(conn, bottle_id)


def unfinish_bottle(conn: sqlite3.Connection, bottle_id: int) -> BottleResult:
    """Open again, with its old level, at its old place if there is still room."""
    if _bottle(conn, bottle_id).state != "finished":
        raise HTTPException(409, "bottle_not_finished")
    shelf_id = conn.execute("SELECT prev_shelf_id FROM bottle WHERE id = ?", (bottle_id,)).fetchone()[0]
    conn.execute(
        """UPDATE bottle SET state = 'open', finished_at = NULL, finished_by = '',
                  level_ml = COALESCE(prev_level_ml, 0), prev_shelf_id = NULL, prev_level_ml = NULL
           WHERE id = ?""",
        (bottle_id,),
    )
    try:
        place_bottle(conn, bottle_id, LocationIn(shelf_id=shelf_id))
    except LayoutRefused:
        pass  # no room any more: the Bottle stays not placed
    return _result(conn, bottle_id)


def list_bottles(conn: sqlite3.Connection, where: str) -> list[ListedBottle]:
    """`where`: SQL written in this file, never user input."""
    return [to_listed_bottle(row) for row in conn.execute(f"{LISTED_BOTTLE_SQL} WHERE {where}")]


def list_drams(conn: sqlite3.Connection) -> list[ListedDram]:
    """All tastings, newest first."""
    rows = conn.execute(
        f"""SELECT d.*, b.whiskey_id, {BRIEF_COLUMNS}
            FROM dram d JOIN bottle b ON b.id = d.bottle_id JOIN whiskey w ON w.id = b.whiskey_id
            ORDER BY d.at DESC, d.id DESC"""
    )
    return [ListedDram.model_validate(dict(row) | brief_values(dict(row))) for row in rows]


def update_dram(conn: sqlite3.Connection, dram_id: int, notes: DramNotes) -> Dram:
    assignments = ", ".join(f"{column} = :{column}" for column in _NOTE_COLUMNS)
    conn.execute(f"UPDATE dram SET {assignments} WHERE id = :id", notes.model_dump() | {"id": dram_id})
    return _dram(conn, dram_id)


def delete_dram(conn: sqlite3.Connection, dram_id: int, refund: bool) -> BottleResult:
    """Delete a Dram; with `refund` what was taken goes back into the Bottle."""
    dram = _dram(conn, dram_id)
    if refund:
        bottle = _bottle(conn, dram.bottle_id)
        if bottle.state == "finished":
            raise HTTPException(409, "bottle_finished")
        _set_level(conn, bottle.id, min(bottle.level_ml + dram.amount_ml, bottle.size_ml))
    conn.execute("DELETE FROM dram WHERE id = ?", (dram_id,))
    return _result(conn, dram.bottle_id)


def build_router(db: Database) -> APIRouter:
    router = APIRouter(prefix="/api")

    @contextmanager
    def changing() -> Iterator[sqlite3.Connection]:
        """Takes the write lock first, so two people pouring at once both count."""
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            yield conn

    @router.get("/bottles/open")
    def open_list_route() -> list[ListedBottle]:
        """Longest open first."""
        with db.connect() as conn:
            return list_bottles(conn, "b.state = 'open' ORDER BY b.opened_at, b.id")

    @router.get("/bottles/finished")
    def finished_list_route() -> list[ListedBottle]:
        """Newest first."""
        with db.connect() as conn:
            return list_bottles(conn, "b.state = 'finished' ORDER BY b.finished_at DESC, b.id DESC")

    @router.put("/bottles/{bottle_id}")
    def update_route(bottle_id: int, change: BottleChange) -> BottleResult:
        with changing() as conn:
            return update_bottle(conn, bottle_id, change)

    @router.delete("/bottles/{bottle_id}", status_code=204)
    def delete_route(bottle_id: int) -> Response:
        """Delete a Bottle with its Drams, e.g. one added by mistake."""
        with db.connect() as conn:
            if conn.execute("DELETE FROM bottle WHERE id = ?", (bottle_id,)).rowcount == 0:
                raise HTTPException(404, "bottle_not_found")
        return Response(status_code=204)

    @router.post("/bottles/{bottle_id}/open")
    def open_route(bottle_id: int, user: UserHeader = "") -> BottleResult:
        with changing() as conn:
            return open_bottle(conn, bottle_id, user)

    @router.post("/bottles/{bottle_id}/reseal")
    def reseal_route(bottle_id: int) -> BottleResult:
        with changing() as conn:
            return reseal_bottle(conn, bottle_id)

    @router.post("/bottles/{bottle_id}/drams")
    def pour_route(bottle_id: int, dram: DramIn, user: UserHeader = "") -> BottleResult:
        with changing() as conn:
            return pour(conn, bottle_id, dram, user)

    @router.put("/bottles/{bottle_id}/level")
    def level_route(bottle_id: int, body: LevelIn) -> BottleResult:
        with changing() as conn:
            return correct_level(conn, bottle_id, body.level_ml)

    @router.post("/bottles/{bottle_id}/finish")
    def finish_route(bottle_id: int, user: UserHeader = "") -> BottleResult:
        with changing() as conn:
            return finish_bottle(conn, bottle_id, user)

    @router.post("/bottles/{bottle_id}/unfinish")
    def unfinish_route(bottle_id: int) -> BottleResult:
        with changing() as conn:
            return unfinish_bottle(conn, bottle_id)

    @router.get("/drams")
    def drams_route() -> list[ListedDram]:
        with db.connect() as conn:
            return list_drams(conn)

    @router.put("/drams/{dram_id}")
    def update_dram_route(dram_id: int, notes: DramNotes) -> Dram:
        with changing() as conn:
            return update_dram(conn, dram_id, notes)

    @router.delete("/drams/{dram_id}")
    def delete_dram_route(dram_id: int, refund: bool = False) -> BottleResult:
        with changing() as conn:
            return delete_dram(conn, dram_id, refund)

    return router
