"""Pairing: "which whiskey?" answered from the own cellar.

One AI call gets the mood, occasion or food, a cigar and/or how it should be served, and
a compact list of the Whiskeys with Bottles to drink, open ones first. Bottles to keep
sealed are never offered. It picks up to three, each with taste, why it fits, a rule of
thumb and how to serve it. The AI may only pick from that list; any other answer is
dropped. Every AI problem comes back as a status, never an error.

History: every real answer is saved for the whole household (newest 50 kept), so it
can be shown again without an AI call; location and counts are looked up then.
"""

import json
import re
import sqlite3
from calendar import monthrange
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal, Self

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, StringConstraints, model_validator

from app.ai import AiService, AiStatus
from app.db import Database
from app.whiskeys import Lang, OpenBottle, Text, UserHeader, Whiskey, WhiskeyBrief, get_whiskey, list_whiskeys

TASK_NAME = "whiskey cellar pairing"
MAX_PICKS = 3
KEEP_HISTORY = 50

# Every field required, all text: see ai.py. Empty whiskey = no further pick.
PAIRING_FIELDS: dict[str, str] = {}
for _i in range(1, MAX_PICKS + 1):
    PAIRING_FIELDS |= {
        f"pick{_i}_whiskey": f"Number of suggestion {_i}'s whiskey from the list (digits only), or empty",
        f"pick{_i}_taste": f"How suggestion {_i} will taste, one short sentence, or empty",
        f"pick{_i}_why": f"Why suggestion {_i} fits the request, one or two short sentences, or empty",
        f"pick{_i}_rule": f"A general pairing rule of thumb behind suggestion {_i}, short, or empty",
        f"pick{_i}_serving": (
            f"How to serve suggestion {_i}: neat, with how much water, or as which cocktail, "
            "one short sentence, or empty"
        ),
    }

PairingStatus = AiStatus | Literal["empty"]
Serve = Literal["any", "neat", "cocktail"]
OpenState = Literal["good", "soon", "past"]
LANGUAGE = {
    "de": "German (Swiss spelling: ss instead of ß)",
    "en": "English",
}


class PairingIn(BaseModel):
    """What the whiskey is for; at least one of question, cigar and a way to serve it."""

    question: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    cigar: Text = ""
    serve: Serve = "any"
    lang: Lang = "de"

    @model_validator(mode="after")
    def _something_asked(self) -> Self:
        if not self.question and not self.cigar and self.serve == "any":
            raise ValueError("question, cigar or serve needed")
        return self


class Place(BaseModel):
    """A Shelf on which Bottles of the picked Whiskey stand."""

    shelf_id: int
    shelf_position: int
    shelf_name: str
    cabinet: str
    count: int


class Pick(WhiskeyBrief):
    whiskey_id: int
    taste: str
    why: str
    rule: str
    serving: str
    bottle_count: int  # Bottles to drink: without empty ones and those to keep sealed
    open_bottle: OpenBottle | None
    places: list[Place]
    not_placed: int


class PairingAnswer(BaseModel):
    status: PairingStatus  # "empty" = no Bottle to offer, so no AI call
    picks: list[Pick]
    detail: str
    id: int | None = None  # the saved history entry; None when nothing was saved


class HistoryEntry(BaseModel):
    """An earlier question, as the history list shows it."""

    id: int
    asked_at: str  # SQLite UTC "YYYY-MM-DD HH:MM:SS"
    asked_by: str
    question: str
    cigar: str
    serve: Serve


class SavedPairing(HistoryEntry):
    picks: list[Pick]


# --- Open bottles: how long they stay good (same rule as the frontend's openAdvice.ts) ---


def _add_months(start: date, months: float) -> date:
    """The same day so many months later; the month's last day if it is shorter. Part months count as days."""
    whole = int(months)
    year, month = divmod(start.year * 12 + start.month - 1 + whole, 12)
    day = min(start.day, monthrange(year, month + 1)[1])
    return date(year, month + 1, day) + timedelta(days=int((months - whole) * 30 + 0.5))


def open_state(
    open_months: int | None, size_ml: int, level_ml: int, opened: date, today: date
) -> OpenState | None:
    """Is an open Bottle still good? The advice is for one at least half full; more air, less time."""
    if open_months is None:
        return None
    filled = level_ml / size_ml
    factor = 1 if filled >= 0.5 else 0.5 if filled >= 0.25 else 0.25
    good_until = _add_months(opened, open_months * factor)
    if today > good_until:
        return "past"
    return "soon" if _add_months(today, 1) >= good_until else "good"


def _local_date(utc: str) -> date:
    """The day of an SQLite UTC time where the household lives."""
    return datetime.fromisoformat(utc).replace(tzinfo=UTC).astimezone().date()


# --- What the AI may choose from ---

# Bottles to drink, over the table alias `b`.
_TO_DRINK = "b.state <> 'finished' AND b.keep_sealed = 0 AND b.level_ml > 0"
_STATE_TEXT: dict[OpenState | None, str] = {
    "soon": "finish soon",
    "past": "past its best",
    "good": "still good",
    None: "how long it stays good is unknown",
}
_URGENCY: dict[OpenState | None, int] = {"soon": 0, "past": 1, "good": 2, None: 2}
_ONLY_SEALED = 3


@dataclass(frozen=True)
class Offer:
    """A Whiskey the AI may pick, with its Bottles to drink."""

    whiskey: Whiskey
    open: list[tuple[int, OpenState | None]]  # % full and advice, most urgent first
    sealed: int


def offers(conn: sqlite3.Connection, today: date) -> list[Offer]:
    """Whiskeys with Bottles to drink: open ones first, of those the ones to finish soon first."""
    bottles: dict[int, list[sqlite3.Row]] = {}
    for row in conn.execute(
        f"SELECT b.whiskey_id, b.state, b.size_ml, b.level_ml, b.opened_at FROM bottle b WHERE {_TO_DRINK}"
    ):
        bottles.setdefault(row["whiskey_id"], []).append(row)
    found = []
    for whiskey in list_whiskeys(conn):
        if not (own := bottles.get(whiskey.id)):
            continue
        opened = [
            (
                max(1, round(100 * b["level_ml"] / b["size_ml"])),
                open_state(whiskey.open_months, b["size_ml"], b["level_ml"], _local_date(b["opened_at"]), today),
            )
            for b in own
            if b["state"] == "open"
        ]
        opened.sort(key=lambda b: (_URGENCY[b[1]], b[0]))
        found.append(Offer(whiskey, opened, len(own) - len(opened)))
    return sorted(found, key=lambda o: _URGENCY[o.open[0][1]] if o.open else _ONLY_SEALED)


def whiskey_line(offer: Offer, lang: Lang) -> str:
    """One Whiskey for the AI: the number it answers with, then what matters for the choice."""
    whiskey = offer.whiskey
    parts = [f"#{whiskey.id}", " ".join(x for x in (whiskey.distillery, whiskey.name) if x)]
    if whiskey.age_years:
        parts.append(f"{whiskey.age_years} years")
    if whiskey.bottler:
        parts.append(f"bottled by {whiskey.bottler}")
    if whiskey.type != "other":
        parts.append(whiskey.type.replace("_", " "))
    if origin := ", ".join(x for x in (whiskey.country, whiskey.region) if x):
        parts.append(origin)
    if whiskey.abv:
        parts.append(f"{whiskey.abv:g} % vol")
    if whiskey.casks:
        parts.append(f"casks: {whiskey.casks}")
    if whiskey.smokiness is not None:
        parts.append(f"smokiness {whiskey.smokiness}/5")
    parts += [f"open bottle, {full} % full ({_STATE_TEXT[state]})" for full, state in offer.open]
    if offer.sealed:
        parts.append(f"{offer.sealed} sealed")
    if (p := whiskey.profile) is not None:
        scales = [f"{name} {value}/5" for name, value in
                  (("body", p.body), ("sweetness", p.sweetness), ("spice", p.spice), ("fruit", p.fruit))
                  if value]
        if scales:
            parts.append(", ".join(scales))
        if aromas := getattr(p.aromas, lang) or p.aromas.en or p.aromas.de:
            parts.append("aromas: " + ", ".join(aromas))
        if pairings := getattr(p.pairings, lang) or p.pairings.en or p.pairings.de:
            parts.append("goes with: " + ", ".join(pairings))
        if summary := getattr(p.summary, lang) or p.summary.en or p.summary.de:
            parts.append(summary)
    return " | ".join(parts)


_SERVE_RULE: dict[Serve, str] = {
    "any": "",
    "neat": (
        "It will be drunk neat or with a little water, not mixed; "
        "say in 'serving' whether a few drops of water suit it. "
    ),
    "cocktail": (
        "It will be mixed into a cocktail: name a fitting classic cocktail in 'serving', choose whiskeys "
        "that hold their own in it, and leave rare or old ones for drinking neat. "
    ),
}


def instructions(ask: PairingIn, choice: list[Offer]) -> str:
    lines = "\n".join(whiskey_line(o, ask.lang) for o in choice)
    asked = f"The mood, occasion or food: «{ask.question}»\n" if ask.question else ""
    if ask.cigar:
        asked += f"It should go with this cigar: «{ask.cigar}»\n"
    cigar_rule = (
        "Match body, smokiness and sweetness to the cigar's usual strength and aromas. " if ask.cigar else ""
    )
    return (
        "You are an experienced whiskey host helping an adult choose a whiskey from their own cellar.\n"
        f"{asked}\n"
        "The cellar holds these whiskeys, one per line, starting with the whiskey's number:\n"
        f"{lines}\n\n"
        f"Choose up to {MAX_PICKS} whiskeys that fit best, best first. Use only whiskeys "
        "from this list and give a whiskey's number (digits only, e.g. 12) in pickN_whiskey. "
        f"{_SERVE_RULE[ask.serve]}{cigar_rule}"
        "Prefer open bottles over opening a sealed one, first those to finish soon; suggest a sealed one "
        "only if it fits clearly better. If a pick's open bottle is past its best, say so in 'why'. "
        "If fewer whiskeys fit well, leave the remaining picks completely empty; if nothing fits, "
        "leave all picks empty. "
        f"Write taste, why, rule and serving in {LANGUAGE[ask.lang]}; 'rule' is a short, general "
        "rule of thumb to learn from. Make no health claims."
    )


# --- Reading the AI's answer ---


def _whiskey_number(value: Any) -> int | None:
    match = re.fullmatch(r"\s*#?\s*(\d+)\s*", str(value or ""))
    return int(match.group(1)) if match else None


def _places(conn: sqlite3.Connection, whiskey_id: int) -> tuple[list[Place], int]:
    rows = conn.execute(
        f"""SELECT b.shelf_id, s.position AS shelf_position, s.name AS shelf_name, c.name AS cabinet,
                   COUNT(*) AS count
            FROM bottle b
            LEFT JOIN shelf s ON s.id = b.shelf_id
            LEFT JOIN cabinet c ON c.id = s.cabinet_id
            WHERE b.whiskey_id = ? AND {_TO_DRINK}
            GROUP BY b.shelf_id
            ORDER BY c.sort, c.id, s.position""",
        (whiskey_id,),
    ).fetchall()
    places = [Place(**dict(r)) for r in rows if r["shelf_id"] is not None]
    return places, sum(r["count"] for r in rows if r["shelf_id"] is None)


def _open_bottle(conn: sqlite3.Connection, whiskey_id: int) -> OpenBottle | None:
    """The open Bottle with the lowest level that still holds something."""
    row = conn.execute(
        f"""SELECT b.id, b.size_ml, b.level_ml, b.opened_at FROM bottle b
            WHERE b.whiskey_id = ? AND b.state = 'open' AND {_TO_DRINK}
            ORDER BY b.level_ml, b.opened_at, b.id LIMIT 1""",
        (whiskey_id,),
    ).fetchone()
    return OpenBottle(**dict(row)) if row else None


def _pick(conn: sqlite3.Connection, whiskey: Whiskey, taste: str, why: str, rule: str, serving: str) -> Pick:
    places, not_placed = _places(conn, whiskey.id)
    return Pick(
        **{name: getattr(whiskey, name) for name in WhiskeyBrief.model_fields},
        whiskey_id=whiskey.id,
        taste=taste,
        why=why,
        rule=rule,
        serving=serving,
        bottle_count=sum(p.count for p in places) + not_placed,
        open_bottle=_open_bottle(conn, whiskey.id),
        places=places,
        not_placed=not_placed,
    )


def picks_from_answer(
    conn: sqlite3.Connection, data: dict[str, Any], whiskeys: dict[int, Whiskey]
) -> tuple[list[Pick], bool]:
    """The AI's picks that name a Whiskey from the list, each once; and whether it named any."""
    picks: list[Pick] = []
    named_any = False
    for i in range(1, MAX_PICKS + 1):
        raw = str(data.get(f"pick{i}_whiskey") or "").strip()
        if not raw:
            continue
        named_any = True
        number = _whiskey_number(raw)
        if number not in whiskeys or any(p.whiskey_id == number for p in picks):
            continue
        picks.append(
            _pick(
                conn,
                whiskeys[number],
                str(data.get(f"pick{i}_taste") or "").strip(),
                str(data.get(f"pick{i}_why") or "").strip(),
                str(data.get(f"pick{i}_rule") or "").strip(),
                str(data.get(f"pick{i}_serving") or "").strip(),
            )
        )
    return picks, named_any


def save_answer(conn: sqlite3.Connection, ask: PairingIn, user: str, picks: list[Pick]) -> int:
    """Keep a real answer for the household; only the newest KEEP_HISTORY stay."""
    texts = [p.model_dump(include={"whiskey_id", "taste", "why", "rule", "serving"}) for p in picks]
    cursor = conn.execute(
        "INSERT INTO pairing (asked_by, question, cigar, serve, lang, picks) VALUES (?, ?, ?, ?, ?, ?)",
        (user, ask.question, ask.cigar, ask.serve, ask.lang, json.dumps(texts, ensure_ascii=False)),
    )
    conn.execute(
        "DELETE FROM pairing WHERE id NOT IN (SELECT id FROM pairing ORDER BY id DESC LIMIT ?)",
        (KEEP_HISTORY,),
    )
    return int(cursor.lastrowid or 0)


def list_history(conn: sqlite3.Connection) -> list[HistoryEntry]:
    rows = conn.execute("SELECT id, asked_at, asked_by, question, cigar, serve FROM pairing ORDER BY id DESC")
    return [HistoryEntry(**dict(r)) for r in rows]


def load_saved(conn: sqlite3.Connection, entry_id: int) -> SavedPairing | None:
    """A saved answer with today's locations and counts; Whiskeys deleted since are left out."""
    row = conn.execute("SELECT * FROM pairing WHERE id = ?", (entry_id,)).fetchone()
    if row is None:
        return None
    picks = []
    for text in json.loads(row["picks"]):
        whiskey = get_whiskey(conn, int(text["whiskey_id"]))
        if whiskey is not None:
            picks.append(_pick(conn, whiskey, text["taste"], text["why"], text["rule"], text["serving"]))
    return SavedPairing(**{name: row[name] for name in HistoryEntry.model_fields}, picks=picks)


async def pair(db: Database, ai: AiService, ask: PairingIn, user: str = "") -> PairingAnswer:
    with db.connect() as conn:
        choice = offers(conn, date.today())
    if not choice:
        return PairingAnswer(status="empty", picks=[], detail="")
    result = await ai.generate(
        task_name=TASK_NAME, instructions=instructions(ask, choice), fields=PAIRING_FIELDS
    )
    if result.status != "ok":
        return PairingAnswer(status=result.status, picks=[], detail=result.detail)
    with db.connect() as conn:
        picks, named_any = picks_from_answer(conn, result.data, {o.whiskey.id: o.whiskey for o in choice})
        if named_any and not picks:
            return PairingAnswer(status="failed", picks=[], detail=f"AI answer unusable: {result.data!r}"[:300])
        entry_id = save_answer(conn, ask, user, picks)
    return PairingAnswer(status="ok", picks=picks, detail="", id=entry_id)


def build_router(db: Database, ai: AiService) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.post("/pairing")
    async def pairing_route(body: PairingIn, user: UserHeader = "") -> PairingAnswer:
        """Suggest up to three Whiskeys from the cellar (one AI call); saved in the history."""
        return await pair(db, ai, body, user)

    @router.get("/pairings")
    def history_route() -> list[HistoryEntry]:
        """Earlier questions of the household, newest first."""
        with db.connect() as conn:
            return list_history(conn)

    @router.get("/pairings/{entry_id}")
    def saved_route(entry_id: int) -> SavedPairing:
        """An earlier answer again, without an AI call."""
        with db.connect() as conn:
            saved = load_saved(conn, entry_id)
        if saved is None:
            raise HTTPException(404, "unknown pairing")
        return saved

    @router.delete("/pairings/{entry_id}", status_code=204)
    def delete_route(entry_id: int) -> Response:
        with db.connect() as conn:
            if conn.execute("DELETE FROM pairing WHERE id = ?", (entry_id,)).rowcount == 0:
                raise HTTPException(404, "unknown pairing")
        return Response(status_code=204)

    return router
