"""Capture with AI: photos are stored first, then read together in one AI call.

Step 1 (no cost): POST /api/labels/drafts per photo (front, optionally back).
Step 2 (one AI call): POST /api/labels/read with all drafts of the whiskey.
"""

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.ai import AiService, AiStatus
from app.analysis import analyse_labels
from app.db import Database
from app.labels import InvalidLabel, LabelStore
from app.profile import ProfileDraft
from app.whiskeys import Duplicate, Lang, WhiskeyDetail, fill_empty_fields, find_duplicate, get_whiskey, label_files


class DraftOut(BaseModel):
    draft: str  # pass back as `draft_label` / `draft_back_label` when saving the whiskey


class ReadRequest(BaseModel):
    drafts: list[str] = Field(min_length=1, max_length=2)  # front first, then back


class LabelReadResult(BaseModel):
    status: AiStatus
    fields: dict[str, Any]  # suggested Whiskey fields; may be empty
    profile: ProfileDraft | None  # pass back as `profile` when saving the whiskey
    duplicate: Duplicate | None  # the existing Whiskey this is the same as (see GLOSSARY.md)
    detail: str


class FillResult(BaseModel):
    status: AiStatus
    filled: list[str]  # names of the fields that were empty and are now filled
    whiskey: WhiskeyDetail
    detail: str


async def jpeg_body(request: Request) -> bytes:
    if request.headers.get("content-type") != "image/jpeg":
        raise HTTPException(415, "label must be sent as image/jpeg")
    return await request.body()


def build_router(ai: AiService, labels: LabelStore, db: Database) -> APIRouter:
    router = APIRouter()

    @router.post("/api/labels/drafts", status_code=201)
    async def draft_route(request: Request) -> DraftOut:
        """Store a capture photo before its whiskey exists. No AI call."""
        try:
            return DraftOut(draft=labels.save_draft(await jpeg_body(request)))
        except InvalidLabel as err:
            raise HTTPException(422, str(err)) from err

    @router.post("/api/labels/read")
    async def read_route(body: ReadRequest, lang: Lang = "de") -> LabelReadResult:
        """Read all photos of one whiskey in a single AI call. Never fails because of the AI."""
        if not all(labels.is_draft(name) for name in body.drafts):
            raise HTTPException(422, "unknown draft")
        analysis = await analyse_labels(ai, body.drafts, lang)
        with db.connect() as conn:
            duplicate = find_duplicate(conn, analysis.fields)
        return LabelReadResult(
            duplicate=duplicate,
            status=analysis.status,
            fields=analysis.fields,
            profile=analysis.profile,
            detail=analysis.detail,
        )

    @router.post("/api/whiskeys/{whiskey_id}/label/read")
    async def fill_route(whiskey_id: int, lang: Lang = "de") -> FillResult:
        """Read a saved whiskey's photos and fill only its empty fields."""
        with db.connect() as conn:
            files = label_files(conn, whiskey_id)
        if files is None:
            raise HTTPException(404, "whiskey_not_found")
        photos = [name for name in files.values() if name]
        if not photos:
            raise HTTPException(409, "no_photo")
        analysis = await analyse_labels(ai, photos, lang)
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if get_whiskey(conn, whiskey_id) is None:
                raise HTTPException(404, "whiskey_not_found")  # deleted in the meantime
            filled = fill_empty_fields(conn, whiskey_id, analysis.fields)
            whiskey = get_whiskey(conn, whiskey_id)
        assert whiskey is not None
        return FillResult(status=analysis.status, filled=filled, whiskey=whiskey, detail=analysis.detail)

    return router
