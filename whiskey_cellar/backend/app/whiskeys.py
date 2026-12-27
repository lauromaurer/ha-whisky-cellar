"""Whiskeys and their Bottles: API models, SQL and HTTP routes. Terms: see GLOSSARY.md."""

import json
import sqlite3
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints

from app.ai import AiService
from app.db import Database
from app.labels import InvalidLabel, LabelStore
from app.look import BottleLook, LookOutcome, build_look
from app.profile import Profile, ProfileDraft, ProfileOutcome, write_profile

WhiskeyType = Literal["single_malt", "blended_malt", "blend", "bourbon", "rye", "other"]
BottleState = Literal["sealed", "open", "finished"]
LabelSide = Literal["front", "back"]
Lang = Literal["de", "en"]
ProfileStatus = Literal["pending", "ok", "failed", "limit", "unavailable"]
_LABEL_COLUMN: dict[LabelSide, str] = {"front": "label_image", "back": "back_label_image"}
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Year = Annotated[int, Field(ge=1800, le=2200)]
SizeMl = Annotated[int, Field(ge=20, le=5000)]
Price = Annotated[float, Field(ge=0, allow_inf_nan=False)]  # CHF


class WhiskeyFields(BaseModel):
    # The distillery, or the brand for blends.
    distillery: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    bottler: Text = ""  # independent bottler, "" = the distillery itself
    name: Text = ""
    type: WhiskeyType
    country: Text = ""
    region: Text = ""
    age_years: int | None = Field(default=None, ge=1, le=100)  # None = no age statement
    abv: float | None = Field(default=None, ge=20, le=95)  # % vol
    casks: Text = ""  # comma separated
    smokiness: int | None = Field(default=None, ge=0, le=5)  # 0 = none
    distilled_year: Year | None = None
    bottled_year: Year | None = None
    batch: Text = ""  # batch or cask number
    cask_strength: bool | None = None  # None = unknown
    non_chill_filtered: bool | None = None
    natural_colour: bool | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


class BottlesIn(BaseModel):
    count: int = Field(ge=1, le=100)
    size_ml: SizeMl = 700
    price: Price | None = None  # paid per bottle
    keep_sealed: bool = False


class WhiskeyCreate(WhiskeyFields):
    bottles: BottlesIn
    # Capture photos uploaded before saving (from /api/labels/drafts), if any.
    draft_label: str | None = Field(default=None, max_length=64)
    draft_back_label: str | None = Field(default=None, max_length=64)
    # The profile written during capture; saved as is, no further AI call.
    profile: ProfileDraft | None = None


class OpenBottle(BaseModel):
    id: int
    size_ml: int
    level_ml: int
    opened_at: str


class Whiskey(WhiskeyFields):
    id: int
    bottle_count: int  # sealed and open Bottles, not finished ones
    open_count: int
    created_at: str
    label_url: str | None  # relative URL of the front photo, None = no photo yet
    back_label_url: str | None
    profile: Profile | None
    profile_status: ProfileStatus | None  # None = never requested
    open_months: int | None  # an open, at least half full Bottle stays good this long
    look: BottleLook | None  # None = default for its type
    look_status: ProfileStatus | None
    rating_avg: float | None  # average stars of all Drams
    open_bottle: OpenBottle | None  # the open Bottle with the lowest level


class Bottle(BaseModel):
    id: int
    whiskey_id: int
    size_ml: int
    level_ml: int
    price: float | None
    bottle_number: str
    keep_sealed: bool
    state: BottleState
    added_at: str
    added_by: str
    opened_at: str | None
    opened_by: str
    finished_at: str | None
    finished_by: str
    # Where it stands (ADR 0003); all None = not placed.
    shelf_id: int | None
    shelf_position: int | None
    shelf_name: str | None
    cabinet_id: int | None
    cabinet_name: str | None


class Dram(BaseModel):
    """One tasting from a Bottle."""

    id: int
    bottle_id: int
    whiskey_id: int
    at: str
    by_user: str
    amount_ml: int  # really taken from the Bottle
    water_drops: int | None
    drunk_abv: float | None  # after adding water
    rating: int | None
    nose: str
    palate: str
    finish: str
    note: str


class WhiskeyDetail(Whiskey):
    bottles: list[Bottle]  # sealed and open, open first
    drams: list[Dram]  # of all its Bottles, newest first


class WhiskeyBrief(BaseModel):
    """What lists of Bottles and Drams show of the Whiskey."""

    distillery: str
    bottler: str
    name: str
    type: WhiskeyType
    country: str
    region: str
    age_years: int | None
    abv: float | None
    smokiness: int | None
    open_months: int | None
    look: BottleLook | None
    label_url: str | None
    back_label_url: str | None


class ListedBottle(Bottle, WhiskeyBrief):
    pass


class DuplicateKey(BaseModel):
    """What makes two Whiskeys the same."""

    distillery: str = ""
    bottler: str = ""
    name: str = ""
    age_years: int | None = None
    batch: str = ""
    distilled_year: int | None = None


class Duplicate(DuplicateKey):
    """An existing Whiskey that a capture is the same as (see GLOSSARY.md)."""

    id: int
    bottle_count: int


class LookIn(BaseModel):
    look: BottleLook | None  # None = back to the default for its type


_WHISKEY_COLUMNS = tuple(WhiskeyFields.model_fields)  # same names in the table

_SELECT_WHISKEYS = """
    SELECT w.*,
           (SELECT COUNT(*) FROM bottle b WHERE b.whiskey_id = w.id AND b.state <> 'finished') AS bottle_count,
           (SELECT COUNT(*) FROM bottle b WHERE b.whiskey_id = w.id AND b.state = 'open') AS open_count,
           (SELECT ROUND(AVG(d.rating), 1) FROM dram d JOIN bottle b ON b.id = d.bottle_id
            WHERE b.whiskey_id = w.id) AS rating_avg,
           (SELECT json_object('id', b.id, 'size_ml', b.size_ml, 'level_ml', b.level_ml, 'opened_at', b.opened_at)
            FROM bottle b WHERE b.whiskey_id = w.id AND b.state = 'open'
            ORDER BY b.level_ml, b.opened_at, b.id LIMIT 1) AS open_bottle
    FROM whiskey w
"""

# The columns of a WhiskeyBrief over the table alias `w`; turn a row into its values with brief_values().
BRIEF_COLUMNS = """w.distillery, w.bottler, w.name, w.type, w.country, w.region, w.age_years, w.abv,
    w.smokiness, w.open_months, w.look, w.label_image, w.back_label_image"""

# Every Bottle with its place and Whiskey; add WHERE and ORDER BY, read rows with to_listed_bottle().
LISTED_BOTTLE_SQL = f"""
    SELECT b.id, b.whiskey_id, b.size_ml, b.level_ml, b.price, b.bottle_number, b.keep_sealed, b.state,
           b.added_at, b.added_by, b.opened_at, b.opened_by, b.finished_at, b.finished_by,
           b.shelf_id, s.position AS shelf_position, s.name AS shelf_name,
           c.id AS cabinet_id, c.name AS cabinet_name,
           {BRIEF_COLUMNS}
    FROM bottle b JOIN whiskey w ON w.id = b.whiskey_id
    LEFT JOIN shelf s ON s.id = b.shelf_id
    LEFT JOIN cabinet c ON c.id = s.cabinet_id
"""


def label_url(whiskey_id: int, file: str | None, side: LabelSide = "front") -> str | None:
    """Relative URL of a label photo, None without one.

    The file name changes with every new photo, so ?v= makes browsers reload it.
    """
    if not file:
        return None
    side_param = "side=back&" if side == "back" else ""
    return f"api/whiskeys/{whiskey_id}/label?{side_param}v={file}"


def brief_values(row: dict[str, Any]) -> dict[str, Any]:
    """The WhiskeyBrief field values of a row selected with BRIEF_COLUMNS and `whiskey_id`."""
    values = row | {
        "look": json.loads(row["look"]) if row["look"] else None,
        "label_url": label_url(row["whiskey_id"], row["label_image"]),
        "back_label_url": label_url(row["whiskey_id"], row["back_label_image"], "back"),
    }
    return {name: values[name] for name in WhiskeyBrief.model_fields}


def to_listed_bottle(row: sqlite3.Row) -> ListedBottle:
    data = dict(row)
    return ListedBottle.model_validate(data | brief_values(data))


def _to_whiskey(row: sqlite3.Row) -> dict[str, Any]:
    """The field values of a Whiskey from a row of _SELECT_WHISKEYS."""
    data = dict(row)
    data["label_url"] = label_url(data["id"], data.pop("label_image"))
    data["back_label_url"] = label_url(data["id"], data.pop("back_label_image"), "back")
    for column in ("profile", "look", "open_bottle"):
        data[column] = json.loads(data[column]) if data[column] else None
    return data


def list_whiskeys(conn: sqlite3.Connection, q: str = "", type: str | None = None) -> list[Whiskey]:
    """Whiskeys with Bottles in the cellar. Every word of `q` must occur somewhere."""
    # Whiskeys whose Bottles are all finished stay in the database (Drams), not in the list.
    where, params = ["bottle_count > 0"], []
    searched = " || ' ' || ".join(
        f"w.{column}" for column in ("distillery", "bottler", "name", "country", "region", "casks", "batch")
    )
    for word in q.casefold().split():
        where.append(f"instr(fold({searched} || ' ' || COALESCE(w.age_years, '')), ?) > 0")
        params.append(word)
    if type:
        where.append("w.type = ?")
        params.append(type)
    sql = f"""{_SELECT_WHISKEYS} WHERE {" AND ".join(where)}
              ORDER BY fold(w.distillery), fold(w.name), w.age_years, w.id"""
    return [Whiskey.model_validate(_to_whiskey(row)) for row in conn.execute(sql, params)]


def get_whiskey(conn: sqlite3.Connection, whiskey_id: int) -> WhiskeyDetail | None:
    found = conn.execute(_SELECT_WHISKEYS + " WHERE w.id = ?", (whiskey_id,)).fetchone()
    if found is None:
        return None
    bottles = conn.execute(
        LISTED_BOTTLE_SQL
        + """ WHERE b.whiskey_id = ? AND b.state <> 'finished'
              ORDER BY b.state = 'sealed', b.opened_at, b.added_at, b.id""",
        (whiskey_id,),
    )
    drams = conn.execute(
        """SELECT d.*, b.whiskey_id FROM dram d JOIN bottle b ON b.id = d.bottle_id
           WHERE b.whiskey_id = ? ORDER BY d.at DESC, d.id DESC""",
        (whiskey_id,),
    )
    return WhiskeyDetail.model_validate(
        _to_whiskey(found)
        | {
            "bottles": [Bottle.model_validate(dict(row)) for row in bottles],
            "drams": [Dram.model_validate(dict(row)) for row in drams],
        }
    )


def _whiskey_values(fields: WhiskeyFields) -> tuple[Any, ...]:
    return tuple(getattr(fields, column) for column in _WHISKEY_COLUMNS)


def save_new_whiskey(
    conn: sqlite3.Connection, labels: LabelStore, whiskey: WhiskeyCreate, user: str
) -> WhiskeyDetail:
    """Insert a whiskey with its bottles; adopt its photos and the profile read during capture."""
    whiskey_id = conn.execute(
        f"INSERT INTO whiskey ({', '.join(_WHISKEY_COLUMNS)}) VALUES ({', '.join('?' * len(_WHISKEY_COLUMNS))})",
        _whiskey_values(whiskey),
    ).lastrowid
    assert whiskey_id is not None
    add_bottles(conn, whiskey_id, whiskey.bottles, user)
    photos: dict[LabelSide, str | None] = {"front": whiskey.draft_label, "back": whiskey.draft_back_label}
    for side, photo in photos.items():
        if photo and (label := labels.adopt(photo, whiskey_id)):
            set_label_file(conn, whiskey_id, side, label)
    if (draft := whiskey.profile) is not None:
        outcome = ProfileOutcome(status="ok", profile=draft.profile, open_months=draft.open_months)
        save_profile(conn, whiskey_id, outcome)
    detail = get_whiskey(conn, whiskey_id)
    assert detail is not None
    return detail


def add_bottles(conn: sqlite3.Connection, whiskey_id: int, bottles: BottlesIn, user: str) -> None:
    """Add sealed (so full) Bottles."""
    conn.executemany(
        """INSERT INTO bottle (whiskey_id, size_ml, level_ml, price, keep_sealed, added_by)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [(whiskey_id, bottles.size_ml, bottles.size_ml, bottles.price, bottles.keep_sealed, user)]
        * bottles.count,
    )


def find_duplicate(conn: sqlite3.Connection, fields: dict[str, Any]) -> Duplicate | None:
    """The same distillery, bottler, name, age, batch and distilled year, ignoring case and spacing."""
    texts = [
        str(fields.get(name) or "").strip().casefold() for name in ("distillery", "bottler", "name", "batch")
    ]
    if not texts[0]:
        return None
    row = conn.execute(
        _SELECT_WHISKEYS
        + """ WHERE fold(w.distillery) = ? AND fold(w.bottler) = ? AND fold(w.name) = ? AND fold(w.batch) = ?
                AND w.age_years IS ? AND w.distilled_year IS ?
              ORDER BY w.id LIMIT 1""",
        (*texts, fields.get("age_years"), fields.get("distilled_year")),
    ).fetchone()
    return Duplicate.model_validate(dict(row)) if row else None


def update_whiskey(conn: sqlite3.Connection, whiskey_id: int, fields: WhiskeyFields) -> bool:
    assignments = ", ".join(f"{column} = ?" for column in _WHISKEY_COLUMNS)
    cursor = conn.execute(
        f"UPDATE whiskey SET {assignments} WHERE id = ?", (*_whiskey_values(fields), whiskey_id)
    )
    return cursor.rowcount > 0


# Fields the AI may fill in on an existing whiskey. The rest is always set by the user.
FILLABLE_FIELDS = tuple(
    name for name in _WHISKEY_COLUMNS if name not in ("distillery", "type", "notes")
)


def fill_empty_fields(conn: sqlite3.Connection, whiskey_id: int, suggested: dict[str, Any]) -> list[str]:
    """Copy suggested values into fields that are still empty; never overwrite. Returns filled names."""
    whiskey = get_whiskey(conn, whiskey_id)
    assert whiskey is not None
    current = WhiskeyFields.model_validate(whiskey.model_dump())
    updates = {
        name: suggested[name]
        for name in FILLABLE_FIELDS
        if suggested.get(name) not in ("", None) and getattr(current, name) in ("", None)
    }
    if updates:
        update_whiskey(conn, whiskey_id, WhiskeyFields.model_validate(current.model_dump() | updates))
    return sorted(updates)


def save_profile(conn: sqlite3.Connection, whiskey_id: int, outcome: ProfileOutcome) -> None:
    """Store a profile outcome; a failed attempt keeps any earlier profile."""
    if outcome.profile is None:
        conn.execute("UPDATE whiskey SET profile_status = ? WHERE id = ?", (outcome.status, whiskey_id))
        return
    conn.execute(
        "UPDATE whiskey SET profile = ?, profile_status = 'ok', open_months = ? WHERE id = ?",
        (outcome.profile.model_dump_json(), outcome.open_months, whiskey_id),
    )


def save_look(conn: sqlite3.Connection, whiskey_id: int, outcome: LookOutcome) -> None:
    """Store the outcome of building a look; a failed attempt keeps any earlier look."""
    if outcome.look is None:
        conn.execute("UPDATE whiskey SET look_status = ? WHERE id = ?", (outcome.status, whiskey_id))
        return
    conn.execute(
        "UPDATE whiskey SET look = ?, look_status = 'ok' WHERE id = ?",
        (outcome.look.model_dump_json(), whiskey_id),
    )


def reset_pending_jobs(conn: sqlite3.Connection) -> None:
    """After a restart no background job is running any more."""
    conn.execute("UPDATE whiskey SET profile_status = 'failed' WHERE profile_status = 'pending'")
    conn.execute("UPDATE whiskey SET look_status = 'failed' WHERE look_status = 'pending'")


def label_files(conn: sqlite3.Connection, whiskey_id: int) -> dict[LabelSide, str | None] | None:
    """File names of a whiskey's photos per side; None if the whiskey does not exist."""
    row = conn.execute(
        "SELECT label_image, back_label_image FROM whiskey WHERE id = ?", (whiskey_id,)
    ).fetchone()
    if row is None:
        return None
    return {side: row[column] for side, column in _LABEL_COLUMN.items()}


def set_label_file(
    conn: sqlite3.Connection, whiskey_id: int, side: LabelSide, name: str | None
) -> None:
    """Set a side's photo; the look's crop of the photo before it no longer fits."""
    column = _LABEL_COLUMN[side]  # from a fixed map, never from user input
    conn.execute(
        f"UPDATE whiskey SET {column} = ?, look = json_set(look, ?, NULL) WHERE id = ?",
        (name, f"$.{side}_crop", whiskey_id),
    )


# Home Assistant's Ingress adds this header with the logged-in user's name.
UserHeader = Annotated[str, Header(alias="X-Remote-User-Display-Name")]


def _found(conn: sqlite3.Connection, whiskey_id: int) -> WhiskeyDetail:
    detail = get_whiskey(conn, whiskey_id)
    if detail is None:
        raise HTTPException(404, "whiskey_not_found")
    return detail


def build_router(db: Database, labels: LabelStore, ai: AiService) -> APIRouter:
    router = APIRouter(prefix="/api/whiskeys")

    async def profile_job(whiskey_id: int, lang: Lang) -> None:
        """Runs after the response: write the profile, fill empty whiskey fields."""
        with db.connect() as conn:
            whiskey = get_whiskey(conn, whiskey_id)
        if whiskey is None:
            return  # deleted in the meantime
        outcome = await write_profile(ai, whiskey.model_dump(), lang)
        with db.connect() as conn:
            if get_whiskey(conn, whiskey_id) is None:
                return
            save_profile(conn, whiskey_id, outcome)
            fill_empty_fields(conn, whiskey_id, outcome.whiskey_fields)

    # The newest look request per whiskey; only its job may save. None = set by hand since.
    look_requests: dict[int, object | None] = {}

    async def look_job(whiskey_id: int, files: dict[LabelSide, str | None], request: object) -> None:
        """Runs after the response: build the look from the photos, front first."""
        outcome = await build_look(ai, [name for name in (files["front"], files["back"]) if name])
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")  # no new photo between the check and saving
            if look_requests.get(whiskey_id) is not request:
                return
            if label_files(conn, whiskey_id) != files:
                outcome = LookOutcome("failed")  # it shows photos that were replaced meanwhile
            save_look(conn, whiskey_id, outcome)

    @router.get("")
    def list_route(q: str = "", type: WhiskeyType | None = None) -> list[Whiskey]:
        with db.connect() as conn:
            return list_whiskeys(conn, q, type)

    @router.post("", status_code=201)
    def create_route(whiskey: WhiskeyCreate, user: UserHeader = "") -> WhiskeyDetail:
        """Save a whiskey; no AI call (the profile is written on request, see below)."""
        with db.connect() as conn:
            return save_new_whiskey(conn, labels, whiskey, user)

    @router.post("/duplicate")
    def duplicate_route(key: DuplicateKey) -> Duplicate | None:
        """The existing Whiskey that is the same, if any (for corrected input)."""
        with db.connect() as conn:
            return find_duplicate(conn, key.model_dump())

    @router.post("/{whiskey_id}/bottles")
    def add_bottles_route(whiskey_id: int, bottles: BottlesIn, user: UserHeader = "") -> WhiskeyDetail:
        """More bottles of a whiskey already known."""
        with db.connect() as conn:
            _found(conn, whiskey_id)
            add_bottles(conn, whiskey_id, bottles, user)
            return _found(conn, whiskey_id)

    @router.post("/{whiskey_id}/profile", status_code=202)
    def profile_route(whiskey_id: int, tasks: BackgroundTasks, lang: Lang = "de") -> WhiskeyDetail:
        """(Re)write the profile in the background, e.g. after a failure or a correction."""
        with db.connect() as conn:
            conn.execute("UPDATE whiskey SET profile_status = 'pending' WHERE id = ?", (whiskey_id,))
            detail = _found(conn, whiskey_id)
        tasks.add_task(profile_job, whiskey_id, lang)
        return detail

    @router.post("/{whiskey_id}/look", status_code=202)
    def build_look_route(whiskey_id: int, tasks: BackgroundTasks) -> WhiskeyDetail:
        """Build the 3D look from the photos in the background (one AI call)."""
        with db.connect() as conn:
            files = label_files(conn, whiskey_id)
            if files is None:
                raise HTTPException(404, "whiskey_not_found")
            if files["front"] is None:
                raise HTTPException(409, "no_photo")
            conn.execute("UPDATE whiskey SET look_status = 'pending' WHERE id = ?", (whiskey_id,))
            request = look_requests[whiskey_id] = object()
            detail = _found(conn, whiskey_id)
        tasks.add_task(look_job, whiskey_id, files, request)
        return detail

    @router.put("/{whiskey_id}/look")
    def put_look_route(whiskey_id: int, body: LookIn) -> WhiskeyDetail:
        """Set the look by hand."""
        with db.connect() as conn:
            if body.look is None:
                conn.execute("UPDATE whiskey SET look = NULL, look_status = NULL WHERE id = ?", (whiskey_id,))
            else:
                save_look(conn, whiskey_id, LookOutcome(status="ok", look=body.look))
            look_requests[whiskey_id] = None
            return _found(conn, whiskey_id)

    @router.get("/{whiskey_id}")
    def get_route(whiskey_id: int) -> WhiskeyDetail:
        with db.connect() as conn:
            return _found(conn, whiskey_id)

    @router.put("/{whiskey_id}")
    def update_route(whiskey_id: int, fields: WhiskeyFields) -> WhiskeyDetail:
        with db.connect() as conn:
            update_whiskey(conn, whiskey_id, fields)
            return _found(conn, whiskey_id)

    @router.delete("/{whiskey_id}", status_code=204)
    def delete_route(whiskey_id: int) -> Response:
        """Delete a whiskey with its bottles, drams and photos."""
        with db.connect() as conn:
            files = label_files(conn, whiskey_id)
            if files is None:
                raise HTTPException(404, "whiskey_not_found")
            conn.execute("DELETE FROM whiskey WHERE id = ?", (whiskey_id,))
        for name in files.values():
            labels.delete(name)
        return Response(status_code=204)

    @router.put("/{whiskey_id}/label")
    async def put_label_route(
        whiskey_id: int, request: Request, side: LabelSide = "front"
    ) -> WhiskeyDetail:
        """Body: the JPEG itself (the browser already shrank it)."""
        if request.headers.get("content-type") != "image/jpeg":
            raise HTTPException(415, "label must be sent as image/jpeg")
        with db.connect() as conn:
            files = label_files(conn, whiskey_id)
        if files is None:
            raise HTTPException(404, "whiskey_not_found")
        try:
            new = labels.save(whiskey_id, await request.body())
        except InvalidLabel as err:
            raise HTTPException(422, str(err)) from err
        with db.connect() as conn:
            set_label_file(conn, whiskey_id, side, new)
            detail = _found(conn, whiskey_id)
        labels.delete(files[side])
        return detail

    @router.get("/{whiskey_id}/label")
    def get_label_route(whiskey_id: int, side: LabelSide = "front") -> FileResponse:
        with db.connect() as conn:
            files = label_files(conn, whiskey_id)
        name = files[side] if files else None
        if name is None or not labels.path(name).is_file():
            raise HTTPException(404, "no label")
        return FileResponse(
            labels.path(name),
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=31536000, immutable"},
        )

    return router
