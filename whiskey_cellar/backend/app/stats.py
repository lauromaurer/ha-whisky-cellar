"""Statistics for the statistics tab: the stock per Whiskey and a monthly timeline.

Everything is computed from existing data: when each Bottle was added and finished, and every Dram.
"""

import sqlite3

from fastapi import APIRouter
from pydantic import BaseModel

from app.db import Database
from app.whiskeys import WhiskeyType


class StockRow(BaseModel):
    """One whiskey with Bottles in the cellar."""

    whiskey_id: int
    distillery: str
    bottler: str
    name: str
    type: WhiskeyType
    country: str
    region: str
    smokiness: int | None
    count: int
    open_count: int
    level_ml: int  # what is left in them
    value: float | None  # CHF, None = nothing known
    estimated: int  # Bottles whose value comes from the AI's price range
    unknown: int  # Bottles without any value


class MonthRow(BaseModel):
    """What happened in one month ("YYYY-MM") for one type and country."""

    month: str
    type: WhiskeyType
    country: str
    added: int
    finished: int
    poured_ml: int


class Stats(BaseModel):
    stock: list[StockRow]
    timeline: list[MonthRow]


def compute_stats(conn: sqlite3.Connection) -> Stats:
    stock = [
        StockRow(**row)
        for row in conn.execute(
            # full_value: the price paid, else the middle of the AI's range (for 700 ml) by size.
            """SELECT w.id AS whiskey_id, w.distillery, w.bottler, w.name, w.type, w.country, w.region,
                      w.smokiness, COUNT(*) AS count, SUM(b.state = 'open') AS open_count,
                      SUM(b.level_ml) AS level_ml,
                      ROUND(SUM(b.full_value * b.level_ml / b.size_ml), 2) AS value,
                      SUM(b.price IS NULL AND b.full_value IS NOT NULL) AS estimated,
                      SUM(b.full_value IS NULL) AS unknown
               FROM whiskey w JOIN (
                   SELECT bottle.*, COALESCE(
                       price,
                       (json_extract(profile, '$.price_chf.low') + json_extract(profile, '$.price_chf.high'))
                       / 2.0 * size_ml / 700
                   ) AS full_value
                   FROM bottle JOIN whiskey ON whiskey.id = bottle.whiskey_id
               ) b ON b.whiskey_id = w.id
               WHERE b.state <> 'finished'
               GROUP BY w.id"""
        )
    ]
    timeline = [
        MonthRow(**row)
        for row in conn.execute(
            """SELECT substr(e.at, 1, 7) AS month, w.type, w.country, SUM(e.added) AS added,
                      SUM(e.finished) AS finished, SUM(e.poured_ml) AS poured_ml
               FROM (
                   SELECT whiskey_id, added_at AS at, 1 AS added, 0 AS finished, 0 AS poured_ml FROM bottle
                   UNION ALL
                   SELECT whiskey_id, finished_at, 0, 1, 0 FROM bottle WHERE state = 'finished'
                   UNION ALL
                   SELECT b.whiskey_id, d.at, 0, 0, d.amount_ml
                   FROM dram d JOIN bottle b ON b.id = d.bottle_id WHERE d.amount_ml > 0
               ) e JOIN whiskey w ON w.id = e.whiskey_id
               GROUP BY month, w.type, w.country ORDER BY month, w.type, w.country"""
        )
    ]
    return Stats(stock=stock, timeline=timeline)


def build_router(db: Database) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/stats")
    def stats_route() -> Stats:
        with db.connect() as conn:
            return compute_stats(conn)

    return router
