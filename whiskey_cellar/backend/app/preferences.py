"""The household's preferences: the usual pour and the size of a water drop."""

import sqlite3

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.db import Database


class Preferences(BaseModel):
    pour_ml: int = Field(ge=5, le=200)
    drops_per_ml: float = Field(ge=5, le=60)  # how many water drops make 1 ml


def get_preferences(conn: sqlite3.Connection) -> Preferences:
    row = conn.execute("SELECT pour_ml, drops_per_ml FROM preference").fetchone()
    return Preferences.model_validate(dict(row))


def build_router(db: Database) -> APIRouter:
    router = APIRouter(prefix="/api/preferences")

    @router.get("")
    def get_route() -> Preferences:
        with db.connect() as conn:
            return get_preferences(conn)

    @router.put("")
    def put_route(preferences: Preferences) -> Preferences:
        with db.connect() as conn:
            conn.execute(
                "UPDATE preference SET pour_ml = :pour_ml, drops_per_ml = :drops_per_ml",
                preferences.model_dump(),
            )
            return get_preferences(conn)

    return router
