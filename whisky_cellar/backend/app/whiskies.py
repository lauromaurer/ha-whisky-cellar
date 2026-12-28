"""Whiskies and their Bottles: API models, SQL and HTTP routes. Terms: see GLOSSARY.md."""

import asyncio
import json
import logging
import re
import sqlite3
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints

from app.ai import AiService
from app.db import Database
from app.labels import InvalidLabel, LabelStore
from app.around import MAX_PHOTOS, MIN_PHOTOS
from app.cutout import NoBottle, cut_out
from app.look import SKIN_PATTERN, BottleLook, LookOutcome, build_look
from app.product import Candidate, candidates_from, find_product, use_picture
from app.profile import Profile, ProfileDraft, ProfileOutcome, write_profile
from app.turntable import build_around
from app.webpics import MAX_PICTURE_BYTES, Web

logger = logging.getLogger(__name__)

WhiskyType = Literal["single_malt", "blended_malt", "blend", "bourbon", "rye", "other"]
BottleState = Literal["sealed", "open", "finished"]
LabelSide = Literal["front", "back"]
Lang = Literal["de", "en"]
ProfileStatus = Literal["pending", "ok", "failed", "limit", "unavailable"]
_LABEL_COLUMN: dict[LabelSide, str] = {"front": "label_image", "back": "back_label_image"}
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Year = Annotated[int, Field(ge=1800, le=2200)]
SizeMl = Annotated[int, Field(ge=20, le=5000)]
Price = Annotated[float, Field(ge=0, allow_inf_nan=False)]  # CHF


class WhiskyFields(BaseModel):
    # The distillery, or the brand for blends.
    distillery: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    bottler: Text = ""  # independent bottler, "" = the distillery itself
    name: Text = ""
    type: WhiskyType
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


class WhiskyCreate(WhiskyFields):
    bottles: BottlesIn
    # Capture photos uploaded before saving (from /api/labels/drafts), if any.
    draft_label: str | None = Field(default=None, max_length=64)
    draft_back_label: str | None = Field(default=None, max_length=64)
    # The profile written during capture; saved as is, no further AI call.
    profile: ProfileDraft | None = None


class ProductLink(BaseModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=2000)]


class PhotosAround(BaseModel):
    # Draft names from POST /api/labels/drafts, in the order they were taken, the front first.
    drafts: list[str] = Field(min_length=MIN_PHOTOS, max_length=MAX_PHOTOS)


class OpenBottle(BaseModel):
    id: int
    size_ml: int
    level_ml: int
    opened_at: str


class Whisky(WhiskyFields):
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
    whisky_id: int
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
    whisky_id: int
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


class WhiskyDetail(Whisky):
    bottles: list[Bottle]  # sealed and open, open first
    drams: list[Dram]  # of all its Bottles, newest first


class WhiskyBrief(BaseModel):
    """What lists of Bottles and Drams show of the Whisky."""

    distillery: str
    bottler: str
    name: str
    type: WhiskyType
    country: str
    region: str
    age_years: int | None
    abv: float | None
    smokiness: int | None
    open_months: int | None
    look: BottleLook | None
    label_url: str | None
    back_label_url: str | None


class ListedBottle(Bottle, WhiskyBrief):
    pass


class DuplicateKey(BaseModel):
    """What makes two Whiskies the same."""

    distillery: str = ""
    bottler: str = ""
    name: str = ""
    age_years: int | None = None
    batch: str = ""
    distilled_year: int | None = None


class Duplicate(DuplicateKey):
    """An existing Whisky that a capture is the same as (see GLOSSARY.md)."""

    id: int
    bottle_count: int


class LookIn(BaseModel):
    look: BottleLook | None  # None = back to the default for its type


_WHISKY_COLUMNS = tuple(WhiskyFields.model_fields)  # same names in the table

_SELECT_WHISKIES = """
    SELECT w.*,
           (SELECT COUNT(*) FROM bottle b WHERE b.whisky_id = w.id AND b.state <> 'finished') AS bottle_count,
           (SELECT COUNT(*) FROM bottle b WHERE b.whisky_id = w.id AND b.state = 'open') AS open_count,
           (SELECT ROUND(AVG(d.rating), 1) FROM dram d JOIN bottle b ON b.id = d.bottle_id
            WHERE b.whisky_id = w.id) AS rating_avg,
           (SELECT json_object('id', b.id, 'size_ml', b.size_ml, 'level_ml', b.level_ml, 'opened_at', b.opened_at)
            FROM bottle b WHERE b.whisky_id = w.id AND b.state = 'open'
            ORDER BY b.level_ml, b.opened_at, b.id LIMIT 1) AS open_bottle
    FROM whisky w
"""

# The columns of a WhiskyBrief over the table alias `w`; turn a row into its values with brief_values().
BRIEF_COLUMNS = """w.distillery, w.bottler, w.name, w.type, w.country, w.region, w.age_years, w.abv,
    w.smokiness, w.open_months, w.look, w.label_image, w.back_label_image"""

# Every Bottle with its place and Whisky; add WHERE and ORDER BY, read rows with to_listed_bottle().
LISTED_BOTTLE_SQL = f"""
    SELECT b.id, b.whisky_id, b.size_ml, b.level_ml, b.price, b.bottle_number, b.keep_sealed, b.state,
           b.added_at, b.added_by, b.opened_at, b.opened_by, b.finished_at, b.finished_by,
           b.shelf_id, s.position AS shelf_position, s.name AS shelf_name,
           c.id AS cabinet_id, c.name AS cabinet_name,
           {BRIEF_COLUMNS}
    FROM bottle b JOIN whisky w ON w.id = b.whisky_id
    LEFT JOIN shelf s ON s.id = b.shelf_id
    LEFT JOIN cabinet c ON c.id = s.cabinet_id
"""


def label_url(whisky_id: int, file: str | None, side: LabelSide = "front") -> str | None:
    """Relative URL of a label photo, None without one.

    The file name changes with every new photo, so ?v= makes browsers reload it.
    """
    if not file:
        return None
    side_param = "side=back&" if side == "back" else ""
    return f"api/whiskies/{whisky_id}/label?{side_param}v={file}"


def brief_values(row: dict[str, Any]) -> dict[str, Any]:
    """The WhiskyBrief field values of a row selected with BRIEF_COLUMNS and `whisky_id`."""
    values = row | {
        "look": json.loads(row["look"]) if row["look"] else None,
        "label_url": label_url(row["whisky_id"], row["label_image"]),
        "back_label_url": label_url(row["whisky_id"], row["back_label_image"], "back"),
    }
    return {name: values[name] for name in WhiskyBrief.model_fields}


def to_listed_bottle(row: sqlite3.Row) -> ListedBottle:
    data = dict(row)
    return ListedBottle.model_validate(data | brief_values(data))


def _to_whisky(row: sqlite3.Row) -> dict[str, Any]:
    """The field values of a Whisky from a row of _SELECT_WHISKIES."""
    data = dict(row)
    data["label_url"] = label_url(data["id"], data.pop("label_image"))
    data["back_label_url"] = label_url(data["id"], data.pop("back_label_image"), "back")
    for column in ("profile", "look", "open_bottle"):
        data[column] = json.loads(data[column]) if data[column] else None
    return data


def list_whiskies(conn: sqlite3.Connection, q: str = "", type: str | None = None) -> list[Whisky]:
    """Whiskies with Bottles in the cellar. Every word of `q` must occur somewhere."""
    # Whiskies whose Bottles are all finished stay in the database (Drams), not in the list.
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
    sql = f"""{_SELECT_WHISKIES} WHERE {" AND ".join(where)}
              ORDER BY fold(w.distillery), fold(w.name), w.age_years, w.id"""
    return [Whisky.model_validate(_to_whisky(row)) for row in conn.execute(sql, params)]


def get_whisky(conn: sqlite3.Connection, whisky_id: int) -> WhiskyDetail | None:
    found = conn.execute(_SELECT_WHISKIES + " WHERE w.id = ?", (whisky_id,)).fetchone()
    if found is None:
        return None
    bottles = conn.execute(
        LISTED_BOTTLE_SQL
        + """ WHERE b.whisky_id = ? AND b.state <> 'finished'
              ORDER BY b.state = 'sealed', b.opened_at, b.added_at, b.id""",
        (whisky_id,),
    )
    drams = conn.execute(
        """SELECT d.*, b.whisky_id FROM dram d JOIN bottle b ON b.id = d.bottle_id
           WHERE b.whisky_id = ? ORDER BY d.at DESC, d.id DESC""",
        (whisky_id,),
    )
    return WhiskyDetail.model_validate(
        _to_whisky(found)
        | {
            "bottles": [Bottle.model_validate(dict(row)) for row in bottles],
            "drams": [Dram.model_validate(dict(row)) for row in drams],
        }
    )


def _whisky_values(fields: WhiskyFields) -> tuple[Any, ...]:
    return tuple(getattr(fields, column) for column in _WHISKY_COLUMNS)


def save_new_whisky(
    conn: sqlite3.Connection, labels: LabelStore, whisky: WhiskyCreate, user: str
) -> WhiskyDetail:
    """Insert a whisky with its bottles; adopt its photos and the profile read during capture."""
    whisky_id = conn.execute(
        f"INSERT INTO whisky ({', '.join(_WHISKY_COLUMNS)}) VALUES ({', '.join('?' * len(_WHISKY_COLUMNS))})",
        _whisky_values(whisky),
    ).lastrowid
    assert whisky_id is not None
    add_bottles(conn, whisky_id, whisky.bottles, user)
    photos: dict[LabelSide, str | None] = {"front": whisky.draft_label, "back": whisky.draft_back_label}
    for side, photo in photos.items():
        if photo and (label := labels.adopt(photo, whisky_id)):
            set_label_file(conn, whisky_id, side, label)
    if (draft := whisky.profile) is not None:
        outcome = ProfileOutcome(status="ok", profile=draft.profile, open_months=draft.open_months)
        save_profile(conn, whisky_id, outcome)
    detail = get_whisky(conn, whisky_id)
    assert detail is not None
    return detail


def add_bottles(conn: sqlite3.Connection, whisky_id: int, bottles: BottlesIn, user: str) -> None:
    """Add sealed (so full) Bottles."""
    conn.executemany(
        """INSERT INTO bottle (whisky_id, size_ml, level_ml, price, keep_sealed, added_by)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [(whisky_id, bottles.size_ml, bottles.size_ml, bottles.price, bottles.keep_sealed, user)]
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
        _SELECT_WHISKIES
        + """ WHERE fold(w.distillery) = ? AND fold(w.bottler) = ? AND fold(w.name) = ? AND fold(w.batch) = ?
                AND w.age_years IS ? AND w.distilled_year IS ?
              ORDER BY w.id LIMIT 1""",
        (*texts, fields.get("age_years"), fields.get("distilled_year")),
    ).fetchone()
    return Duplicate.model_validate(dict(row)) if row else None


def update_whisky(conn: sqlite3.Connection, whisky_id: int, fields: WhiskyFields) -> bool:
    assignments = ", ".join(f"{column} = ?" for column in _WHISKY_COLUMNS)
    cursor = conn.execute(
        f"UPDATE whisky SET {assignments} WHERE id = ?", (*_whisky_values(fields), whisky_id)
    )
    return cursor.rowcount > 0


# Fields the AI may fill in on an existing whisky. The rest is always set by the user.
FILLABLE_FIELDS = tuple(
    name for name in _WHISKY_COLUMNS if name not in ("distillery", "type", "notes")
)


def fill_empty_fields(conn: sqlite3.Connection, whisky_id: int, suggested: dict[str, Any]) -> list[str]:
    """Copy suggested values into fields that are still empty; never overwrite. Returns filled names."""
    whisky = get_whisky(conn, whisky_id)
    assert whisky is not None
    current = WhiskyFields.model_validate(whisky.model_dump())
    updates = {
        name: suggested[name]
        for name in FILLABLE_FIELDS
        if suggested.get(name) not in ("", None) and getattr(current, name) in ("", None)
    }
    if updates:
        update_whisky(conn, whisky_id, WhiskyFields.model_validate(current.model_dump() | updates))
    return sorted(updates)


def save_profile(conn: sqlite3.Connection, whisky_id: int, outcome: ProfileOutcome) -> None:
    """Store a profile outcome; a failed attempt keeps any earlier profile."""
    if outcome.profile is None:
        conn.execute("UPDATE whisky SET profile_status = ? WHERE id = ?", (outcome.status, whisky_id))
        return
    conn.execute(
        "UPDATE whisky SET profile = ?, profile_status = 'ok', open_months = ? WHERE id = ?",
        (outcome.profile.model_dump_json(), outcome.open_months, whisky_id),
    )


def save_look(conn: sqlite3.Connection, whisky_id: int, outcome: LookOutcome) -> None:
    """Store the outcome of building a look; a failed attempt keeps any earlier look."""
    if outcome.look is None:
        conn.execute("UPDATE whisky SET look_status = ? WHERE id = ?", (outcome.status, whisky_id))
        return
    conn.execute(
        "UPDATE whisky SET look = ?, look_status = 'ok' WHERE id = ?",
        (outcome.look.model_dump_json(), whisky_id),
    )


def reset_pending_jobs(conn: sqlite3.Connection) -> None:
    """After a restart no background job is running any more."""
    conn.execute("UPDATE whisky SET profile_status = 'failed' WHERE profile_status = 'pending'")
    conn.execute("UPDATE whisky SET look_status = 'failed' WHERE look_status = 'pending'")


def label_files(conn: sqlite3.Connection, whisky_id: int) -> dict[LabelSide, str | None] | None:
    """File names of a whisky's photos per side; None if the whisky does not exist."""
    row = conn.execute(
        "SELECT label_image, back_label_image FROM whisky WHERE id = ?", (whisky_id,)
    ).fetchone()
    if row is None:
        return None
    return {side: row[column] for side, column in _LABEL_COLUMN.items()}


def set_label_file(
    conn: sqlite3.Connection, whisky_id: int, side: LabelSide, name: str | None
) -> None:
    """Set a side's photo; the look's crop of the photo before it no longer fits."""
    column = _LABEL_COLUMN[side]  # from a fixed map, never from user input
    conn.execute(
        f"UPDATE whisky SET {column} = ?, look = json_set(look, ?, NULL) WHERE id = ?",
        (name, f"$.{side}_crop", whisky_id),
    )


# Home Assistant's Ingress adds this header with the logged-in user's name.
UserHeader = Annotated[str, Header(alias="X-Remote-User-Display-Name")]


def _found(conn: sqlite3.Connection, whisky_id: int) -> WhiskyDetail:
    detail = get_whisky(conn, whisky_id)
    if detail is None:
        raise HTTPException(404, "whisky_not_found")
    return detail


def skin_file(conn: sqlite3.Connection, whisky_id: int) -> str | None:
    row = conn.execute("SELECT look ->> '$.model.skin' AS skin FROM whisky WHERE id = ?", (whisky_id,)).fetchone()
    return row["skin"] if row else None


def build_router(db: Database, labels: LabelStore, ai: AiService, web: Web) -> APIRouter:
    router = APIRouter(prefix="/api/whiskies")

    async def profile_job(whisky_id: int, lang: Lang) -> None:
        """Runs after the response: write the profile, fill empty whisky fields."""
        with db.connect() as conn:
            whisky = get_whisky(conn, whisky_id)
        if whisky is None:
            return  # deleted in the meantime
        outcome = await write_profile(ai, whisky.model_dump(), lang)
        with db.connect() as conn:
            if get_whisky(conn, whisky_id) is None:
                return
            save_profile(conn, whisky_id, outcome)
            fill_empty_fields(conn, whisky_id, outcome.whisky_fields)

    # The newest look request per whisky; only its job may save. None = set by hand since.
    look_requests: dict[int, object | None] = {}

    Builder = Callable[[dict[str, Any], tuple[str | None, str | None]], Awaitable[LookOutcome]]

    async def from_web_or_photos(whisky: dict[str, Any], files: tuple[str | None, str | None]) -> LookOutcome:
        """The product picture from the web if there is one, else drawn from the photos."""
        if ai.can_search():
            outcome = await find_product(ai, web, labels, whisky, files)
            if outcome is not None:
                return outcome
        photos = [name for name in files if name]
        return await build_look(ai, photos) if files[0] else LookOutcome("failed")

    async def look_job(
        whisky_id: int, files: dict[LabelSide, str | None], request: object, build: Builder
    ) -> None:
        """Runs after the response: build the look, save it unless something newer came first."""
        with db.connect() as conn:
            whisky = get_whisky(conn, whisky_id)
        if whisky is None:
            return
        try:
            outcome = await build(whisky.model_dump(), (files["front"], files["back"]))
        except Exception:  # an odd picture must not leave the whisky waiting for ever
            logger.exception("building the look of whisky %d failed", whisky_id)
            outcome = LookOutcome("failed")
        made = outcome.look.model.skin if outcome.look and outcome.look.model else None
        old: str | None = made
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")  # no new photo between the check and saving
            if look_requests.get(whisky_id) is request and label_files(conn, whisky_id) is not None:
                if label_files(conn, whisky_id) != files:
                    outcome = LookOutcome("failed")  # it shows photos that were replaced meanwhile
                else:
                    old = skin_file(conn, whisky_id) if outcome.look else None
                save_look(conn, whisky_id, outcome)
        labels.delete(old)  # the picture it replaces, or its own when it came too late

    def start_look(conn: sqlite3.Connection, whisky_id: int, tasks: BackgroundTasks, build: Builder) -> WhiskyDetail:
        files = label_files(conn, whisky_id)
        assert files is not None
        conn.execute("UPDATE whisky SET look_status = 'pending' WHERE id = ?", (whisky_id,))
        request = look_requests[whisky_id] = object()
        tasks.add_task(look_job, whisky_id, files, request, build)
        return _found(conn, whisky_id)

    @router.get("")
    def list_route(q: str = "", type: WhiskyType | None = None) -> list[Whisky]:
        with db.connect() as conn:
            return list_whiskies(conn, q, type)

    @router.post("", status_code=201)
    def create_route(whisky: WhiskyCreate, user: UserHeader = "") -> WhiskyDetail:
        """Save a whisky; no AI call (the profile is written on request, see below)."""
        with db.connect() as conn:
            return save_new_whisky(conn, labels, whisky, user)

    @router.post("/duplicate")
    def duplicate_route(key: DuplicateKey) -> Duplicate | None:
        """The existing Whisky that is the same, if any (for corrected input)."""
        with db.connect() as conn:
            return find_duplicate(conn, key.model_dump())

    @router.post("/{whisky_id}/bottles")
    def add_bottles_route(whisky_id: int, bottles: BottlesIn, user: UserHeader = "") -> WhiskyDetail:
        """More bottles of a whisky already known."""
        with db.connect() as conn:
            _found(conn, whisky_id)
            add_bottles(conn, whisky_id, bottles, user)
            return _found(conn, whisky_id)

    @router.post("/{whisky_id}/profile", status_code=202)
    def profile_route(whisky_id: int, tasks: BackgroundTasks, lang: Lang = "de") -> WhiskyDetail:
        """(Re)write the profile in the background, e.g. after a failure or a correction."""
        with db.connect() as conn:
            conn.execute("UPDATE whisky SET profile_status = 'pending' WHERE id = ?", (whisky_id,))
            detail = _found(conn, whisky_id)
        tasks.add_task(profile_job, whisky_id, lang)
        return detail

    @router.post("/{whisky_id}/look", status_code=202)
    def build_look_route(whisky_id: int, tasks: BackgroundTasks) -> WhiskyDetail:
        """Build the 3D look in the background: from a product picture on the web, else from the photos."""
        with db.connect() as conn:
            files = label_files(conn, whisky_id)
            if files is None:
                raise HTTPException(404, "whisky_not_found")
            if files["front"] is None and not ai.can_search():
                raise HTTPException(409, "no_photo")
            return start_look(conn, whisky_id, tasks, from_web_or_photos)

    def use(whisky_id: int, candidate: Candidate, tasks: BackgroundTasks) -> WhiskyDetail:
        async def build(whisky: dict[str, Any], files: tuple[str | None, str | None]) -> LookOutcome:
            return await use_picture(ai, labels, whisky, files, candidate)

        with db.connect() as conn:
            _found(conn, whisky_id)
            return start_look(conn, whisky_id, tasks, build)

    @router.post("/{whisky_id}/product-link", status_code=202)
    async def product_link_route(whisky_id: int, body: ProductLink, tasks: BackgroundTasks) -> WhiskyDetail:
        """Use the product picture at this address: a picture, or a page that shows one."""
        with db.connect() as conn:
            whisky = _found(conn, whisky_id)
        found = await candidates_from(web, [body.url], whisky.model_dump(), 1)
        if not found:
            raise HTTPException(422, "no_product_picture")
        return use(whisky_id, found[0], tasks)

    @router.post("/{whisky_id}/product-picture", status_code=202)
    async def product_picture_route(whisky_id: int, request: Request, tasks: BackgroundTasks) -> WhiskyDetail:
        """Body: a picture file with the product picture."""
        with db.connect() as conn:
            _found(conn, whisky_id)
        data = b""
        async for chunk in request.stream():
            data += chunk
            if len(data) > MAX_PICTURE_BYTES:
                raise HTTPException(413, "too_big")
        try:
            cutout = await asyncio.to_thread(cut_out, data)
        except NoBottle as err:
            raise HTTPException(422, "no_product_picture") from err
        return use(whisky_id, Candidate("", cutout), tasks)

    @router.post("/{whisky_id}/photos-around", status_code=202)
    def photos_around_route(whisky_id: int, body: PhotosAround, tasks: BackgroundTasks) -> WhiskyDetail:
        """Build the 3D look from photos taken while turning the bottle (two AI calls)."""
        if not all(labels.is_draft(name) for name in body.drafts):
            raise HTTPException(422, "unknown draft")

        async def build(whisky: dict[str, Any], files: tuple[str | None, str | None]) -> LookOutcome:
            photos = [labels.path(name).read_bytes() for name in body.drafts]
            outcome = await build_around(ai, labels, photos)
            if outcome.status in ("ok", "failed"):  # after the daily limit the same photos can be sent again
                for name in body.drafts:
                    labels.delete(name)
            return outcome

        with db.connect() as conn:
            _found(conn, whisky_id)
            return start_look(conn, whisky_id, tasks, build)

    @router.get("/skins/{name}")
    def skin_route(name: str) -> FileResponse:
        """The surface of a 3D bottle (look.model.skin)."""
        if not re.fullmatch(SKIN_PATTERN, name) or not labels.path(name).is_file():
            raise HTTPException(404, "no skin")
        return FileResponse(
            labels.path(name),
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=31536000, immutable"},
        )

    @router.put("/{whisky_id}/look")
    def put_look_route(whisky_id: int, body: LookIn) -> WhiskyDetail:
        """Set the look by hand."""
        with db.connect() as conn:
            before = skin_file(conn, whisky_id)
            after = body.look.model.skin if body.look and body.look.model else None
            if after is not None and after != before:
                raise HTTPException(409, "look_changed")  # its picture was replaced meanwhile
            if body.look is None:
                conn.execute("UPDATE whisky SET look = NULL, look_status = NULL WHERE id = ?", (whisky_id,))
            else:
                save_look(conn, whisky_id, LookOutcome(status="ok", look=body.look))
            look_requests[whisky_id] = None
            detail = _found(conn, whisky_id)
        if before != after:
            labels.delete(before)
        return detail

    @router.get("/{whisky_id}")
    def get_route(whisky_id: int) -> WhiskyDetail:
        with db.connect() as conn:
            return _found(conn, whisky_id)

    @router.put("/{whisky_id}")
    def update_route(whisky_id: int, fields: WhiskyFields) -> WhiskyDetail:
        with db.connect() as conn:
            update_whisky(conn, whisky_id, fields)
            return _found(conn, whisky_id)

    @router.delete("/{whisky_id}", status_code=204)
    def delete_route(whisky_id: int) -> Response:
        """Delete a whisky with its bottles, drams and photos."""
        with db.connect() as conn:
            files = label_files(conn, whisky_id)
            if files is None:
                raise HTTPException(404, "whisky_not_found")
            skin = skin_file(conn, whisky_id)
            conn.execute("DELETE FROM whisky WHERE id = ?", (whisky_id,))
        for name in (*files.values(), skin):
            labels.delete(name)
        return Response(status_code=204)

    @router.put("/{whisky_id}/label")
    async def put_label_route(
        whisky_id: int, request: Request, side: LabelSide = "front"
    ) -> WhiskyDetail:
        """Body: the JPEG itself (the browser already shrank it)."""
        if request.headers.get("content-type") != "image/jpeg":
            raise HTTPException(415, "label must be sent as image/jpeg")
        with db.connect() as conn:
            files = label_files(conn, whisky_id)
        if files is None:
            raise HTTPException(404, "whisky_not_found")
        try:
            new = labels.save(whisky_id, await request.body())
        except InvalidLabel as err:
            raise HTTPException(422, str(err)) from err
        with db.connect() as conn:
            set_label_file(conn, whisky_id, side, new)
            detail = _found(conn, whisky_id)
        labels.delete(files[side])
        return detail

    @router.get("/{whisky_id}/label")
    def get_label_route(whisky_id: int, side: LabelSide = "front") -> FileResponse:
        with db.connect() as conn:
            files = label_files(conn, whisky_id)
        name = files[side] if files else None
        if name is None or not labels.path(name).is_file():
            raise HTTPException(404, "no label")
        return FileResponse(
            labels.path(name),
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=31536000, immutable"},
        )

    return router
