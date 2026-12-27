"""The storage layout (Cabinets with their Shelves) and where each Bottle stands. Terms: see GLOSSARY.md.

A Bottle, sealed or open, stands on a Shelf of a Cabinet or nowhere yet ("not placed"); see ADR 0003.
Capacity is checked here, inside the request's transaction. Placing a Bottle checks and moves
in one guarded UPDATE. Changing the layout writes first and checks after: the write takes
SQLite's write lock, so no other device can place a Bottle between the check and the commit,
and a refusal rolls everything back.
"""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.db import Database
from app.users import AdminCheck, require_admin
from app.whiskeys import LISTED_BOTTLE_SQL, ListedBottle, to_listed_bottle

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
OptionalName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
Celsius = Annotated[int, Field(ge=-10, le=40)]
# A Home Assistant sensor, or "" = none linked.
SensorEntity = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=255, pattern=r"^(sensor\.[a-z0-9_]+)?$")
]


class ShelfIn(BaseModel):
    """A Shelf to save: with id = keep or change that Shelf, without = a new one."""

    id: int | None = None
    name: OptionalName = ""
    capacity: int = Field(ge=1, le=200)


class CabinetIn(BaseModel):
    """A whole Cabinet to save; `shelves` lists all its Shelves, top first."""

    name: Name
    target_temp_low: Celsius = 12
    target_temp_high: Celsius = 22
    humidity_entity: SensorEntity = ""
    temperature_entity: SensorEntity = ""
    shelves: list[ShelfIn] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def range_in_order(self) -> "CabinetIn":
        if self.target_temp_low > self.target_temp_high:
            raise ValueError("the lowest target temperature is above the highest")
        return self


class OrderIn(BaseModel):
    ids: list[int] = Field(max_length=200)


class LocationIn(BaseModel):
    """Where to put a Bottle: on a Shelf, or nowhere (None = not placed)."""

    shelf_id: int | None = None


class Shelf(BaseModel):
    id: int
    position: int  # 1 = top
    name: str  # "" = shown as "Shelf <position>"
    capacity: int


class CabinetFields(BaseModel):
    id: int
    name: str
    sort: int
    target_temp_low: int
    target_temp_high: int
    humidity_entity: str
    temperature_entity: str


class Cabinet(CabinetFields):
    shelves: list[Shelf]


class ShelfView(Shelf):
    bottles: list[ListedBottle]


class CabinetView(CabinetFields):
    shelves: list[ShelfView]  # position 1 (top) first


class Storage(BaseModel):
    cabinets: list[CabinetView]
    not_placed: list[ListedBottle]  # in the cellar, but without a place yet


class LayoutRefused(Exception):
    """A change the layout or the location rules do not allow. `code` goes to the frontend."""

    def __init__(self, code: str, status: int = 409) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


def refusal_response(_: Request, err: Exception) -> JSONResponse:
    """The app's exception handler for LayoutRefused: the same shape as an HTTPException."""
    assert isinstance(err, LayoutRefused)
    return JSONResponse({"detail": err.code}, status_code=err.status)


# --- Layout -------------------------------------------------------------------------------


def _refuse_taken_name(conn: sqlite3.Connection, cabinet_id: int) -> None:
    """Refuse if another Cabinet has the same name, in any case."""
    twin = conn.execute(
        """SELECT 1 FROM cabinet mine JOIN cabinet other
           ON fold(other.name) = fold(mine.name) AND other.id != mine.id WHERE mine.id = ?""",
        (cabinet_id,),
    ).fetchone()
    if twin:
        raise LayoutRefused("cabinet_name_taken")


def get_cabinet(conn: sqlite3.Connection, cabinet_id: int) -> Cabinet | None:
    row = conn.execute("SELECT * FROM cabinet WHERE id = ?", (cabinet_id,)).fetchone()
    if row is None:
        return None
    shelves = conn.execute(
        "SELECT id, position, name, capacity FROM shelf WHERE cabinet_id = ? ORDER BY position, id",
        (cabinet_id,),
    )
    return Cabinet(**dict(row), shelves=[Shelf(**dict(shelf)) for shelf in shelves])


def _save_shelves(conn: sqlite3.Connection, cabinet_id: int, shelves: list[ShelfIn]) -> None:
    """Make the Cabinet's Shelves exactly `shelves`, top first. Runs under the write lock."""
    held = {
        row["id"]: row["bottles"]
        for row in conn.execute(
            """SELECT shelf.id, COUNT(bottle.id) AS bottles
               FROM shelf LEFT JOIN bottle ON bottle.shelf_id = shelf.id
               WHERE shelf.cabinet_id = ? GROUP BY shelf.id""",
            (cabinet_id,),
        )
    }
    kept = [shelf.id for shelf in shelves if shelf.id is not None]
    if len(set(kept)) != len(kept) or not set(kept) <= held.keys():
        raise LayoutRefused("shelf_unknown", 422)
    for shelf_id in held.keys() - set(kept):
        if held[shelf_id]:
            raise LayoutRefused("shelf_in_use")
        conn.execute("DELETE FROM shelf WHERE id = ?", (shelf_id,))
    for position, shelf in enumerate(shelves, start=1):
        if shelf.id is None:
            conn.execute(
                "INSERT INTO shelf (cabinet_id, position, name, capacity) VALUES (?, ?, ?, ?)",
                (cabinet_id, position, shelf.name, shelf.capacity),
            )
            continue
        if held[shelf.id] > shelf.capacity:
            raise LayoutRefused("shelf_too_small")
        conn.execute(
            "UPDATE shelf SET position = ?, name = ?, capacity = ? WHERE id = ?",
            (position, shelf.name, shelf.capacity, shelf.id),
        )


def _saved_cabinet(conn: sqlite3.Connection, cabinet_id: int, shelves: list[ShelfIn]) -> Cabinet:
    """The checks and Shelves that follow once the cabinet's own row is written."""
    _refuse_taken_name(conn, cabinet_id)
    _save_shelves(conn, cabinet_id, shelves)
    saved = get_cabinet(conn, cabinet_id)
    assert saved is not None
    return saved


def create_cabinet(conn: sqlite3.Connection, cabinet: CabinetIn) -> Cabinet:
    cursor = conn.execute(
        """INSERT INTO cabinet
             (name, target_temp_low, target_temp_high, humidity_entity, temperature_entity, sort)
           SELECT :name, :target_temp_low, :target_temp_high, :humidity_entity, :temperature_entity,
                  COALESCE(MAX(sort), -1) + 1 FROM cabinet""",
        cabinet.model_dump(exclude={"shelves"}),
    )
    assert cursor.lastrowid is not None
    return _saved_cabinet(conn, cursor.lastrowid, cabinet.shelves)


def update_cabinet(conn: sqlite3.Connection, cabinet_id: int, change: CabinetIn) -> Cabinet:
    """Save the Cabinet with all its Shelves; no Bottle may lose its Shelf or overfill it."""
    cursor = conn.execute(
        """UPDATE cabinet SET name = :name, target_temp_low = :target_temp_low,
             target_temp_high = :target_temp_high, humidity_entity = :humidity_entity,
             temperature_entity = :temperature_entity
           WHERE id = :id""",
        change.model_dump(exclude={"shelves"}) | {"id": cabinet_id},
    )
    if cursor.rowcount == 0:
        raise LayoutRefused("cabinet_not_found", 404)
    return _saved_cabinet(conn, cabinet_id, change.shelves)


def delete_cabinet(conn: sqlite3.Connection, cabinet_id: int) -> None:
    """Delete an empty Cabinet and its Shelves; finished Bottles forget them (ON DELETE SET NULL)."""
    cursor = conn.execute(
        """DELETE FROM cabinet WHERE id = ?1
             AND NOT EXISTS (SELECT 1 FROM bottle JOIN shelf ON shelf.id = bottle.shelf_id
                             WHERE shelf.cabinet_id = ?1)""",
        (cabinet_id,),
    )
    if cursor.rowcount == 0:
        if get_cabinet(conn, cabinet_id) is None:
            raise LayoutRefused("cabinet_not_found", 404)
        raise LayoutRefused("cabinet_not_empty")


def order_cabinets(conn: sqlite3.Connection, ids: list[int]) -> None:
    """Give the listed Cabinets the sort order of the list."""
    conn.executemany("UPDATE cabinet SET sort = ? WHERE id = ?", list(enumerate(ids)))


# --- Locations --------------------------------------------------------------------------


def _require_in_cellar(conn: sqlite3.Connection, bottle_id: int) -> None:
    """Only sealed and open Bottles have a place."""
    row = conn.execute("SELECT state FROM bottle WHERE id = ?", (bottle_id,)).fetchone()
    if row is None:
        raise LayoutRefused("bottle_not_found", 404)
    if row["state"] == "finished":
        raise LayoutRefused("bottle_not_in_cellar")


def place_bottle(conn: sqlite3.Connection, bottle_id: int, where: LocationIn) -> None:
    """Put a Bottle on a Shelf, or take it out of its place.

    The UPDATE reads the Shelf and checks it in its own WHERE clause, so the check and the
    move happen in one statement: two devices cannot both put the last Bottle on one Shelf,
    and a Shelf made smaller or deleted meanwhile is seen.
    """
    _require_in_cellar(conn, bottle_id)
    if where.shelf_id is None:
        conn.execute("UPDATE bottle SET shelf_id = NULL WHERE id = ?", (bottle_id,))
        return
    cursor = conn.execute(
        """UPDATE bottle SET shelf_id = ?1
           WHERE id = ?2 AND state != 'finished'
             AND (SELECT COUNT(*) FROM bottle WHERE shelf_id = ?1 AND id != ?2)
                 < (SELECT capacity FROM shelf WHERE id = ?1)""",
        (where.shelf_id, bottle_id),
    )
    if cursor.rowcount == 0:
        _require_in_cellar(conn, bottle_id)  # finished meanwhile?
        if conn.execute("SELECT 1 FROM shelf WHERE id = ?", (where.shelf_id,)).fetchone() is None:
            raise LayoutRefused("shelf_not_found", 404)
        raise LayoutRefused("shelf_full")


# --- Storage view --------------------------------------------------------------------------

# Whiskeys of the same type stand together, open Bottles before sealed ones.
_BOTTLES_IN_CELLAR = f"""{LISTED_BOTTLE_SQL}
    WHERE b.state != 'finished'
    ORDER BY w.type, w.distillery COLLATE NOCASE, w.name COLLATE NOCASE, w.age_years, w.id,
             b.state = 'sealed', b.id
"""


def get_storage(conn: sqlite3.Connection) -> Storage:
    cabinets = [
        CabinetView(**dict(cabinet), shelves=[])
        for cabinet in conn.execute("SELECT * FROM cabinet ORDER BY sort, id")
    ]
    cabinet_by_id = {cabinet.id: cabinet for cabinet in cabinets}
    shelf_by_id: dict[int, ShelfView] = {}
    for row in conn.execute("SELECT * FROM shelf ORDER BY position, id"):
        shelf = ShelfView(**dict(row), bottles=[])
        shelf_by_id[shelf.id] = shelf
        cabinet_by_id[row["cabinet_id"]].shelves.append(shelf)
    not_placed = []
    for row in conn.execute(_BOTTLES_IN_CELLAR):
        bottle = to_listed_bottle(row)
        if bottle.shelf_id is None:
            not_placed.append(bottle)
        else:
            shelf_by_id[bottle.shelf_id].bottles.append(bottle)
    return Storage(cabinets=cabinets, not_placed=not_placed)


# --- Routes -------------------------------------------------------------------------------


def build_router(db: Database, is_admin: AdminCheck) -> APIRouter:
    router = APIRouter(prefix="/api")
    admin = APIRouter(dependencies=[Depends(require_admin(is_admin))])

    # A LayoutRefused raised in a route rolls the transaction back (db.connect) and
    # becomes {"detail": code} through refusal_response, registered in main.py.

    @router.get("/storage")
    def storage_route() -> Storage:
        with db.connect() as conn:
            conn.execute("BEGIN")  # one consistent state, even while another device saves
            return get_storage(conn)

    @router.put("/bottles/{bottle_id}/location")
    def place_route(bottle_id: int, where: LocationIn) -> Storage:
        """Place or move a Bottle (any household member, not only admins)."""
        with db.connect() as conn:
            place_bottle(conn, bottle_id, where)
            return get_storage(conn)

    @admin.post("/cabinets", status_code=201)
    def create_cabinet_route(cabinet: CabinetIn) -> Cabinet:
        with db.connect() as conn:
            return create_cabinet(conn, cabinet)

    # Declared before /cabinets/{cabinet_id} so "order" is not read as an id.
    @admin.put("/cabinets/order")
    def order_cabinets_route(order: OrderIn) -> Storage:
        with db.connect() as conn:
            order_cabinets(conn, order.ids)
            return get_storage(conn)

    @admin.put("/cabinets/{cabinet_id}")
    def update_cabinet_route(cabinet_id: int, change: CabinetIn) -> Cabinet:
        with db.connect() as conn:
            return update_cabinet(conn, cabinet_id, change)

    @admin.delete("/cabinets/{cabinet_id}", status_code=204)
    def delete_cabinet_route(cabinet_id: int) -> Response:
        with db.connect() as conn:
            delete_cabinet(conn, cabinet_id)
        return Response(status_code=204)

    router.include_router(admin)
    return router
