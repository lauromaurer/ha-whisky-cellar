"""Capture with AI: photos are stored first, then read together in one AI call.

Step 1 (no cost): POST /api/labels/drafts per photo (front, optionally back).
Step 2 (one AI call): POST /api/labels/read with all drafts of the whisky.
"""

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.ai import AiService, AiStatus
from app.analysis import analyse_labels
from app.db import Database
from app.labels import InvalidLabel, LabelStore
from app.profile import ProfileDraft
from app.whiskies import Duplicate, Lang, WhiskyDetail, fill_empty_fields, find_duplicate, get_whisky, label_files


class DraftOut(BaseModel):
    draft: str  # pass back as `draft_label` / `draft_back_label` when saving the whisky


class ReadRequest(BaseModel):
    drafts: list[str] = Field(min_length=1, max_length=2)  # front first, then back


class LabelReadResult(BaseModel):
    status: AiStatus
    fields: dict[str, Any]  # suggested Whisky fields; may be empty
    profile: ProfileDraft | None  # pass back as `profile` when saving the whisky
    duplicate: Duplicate | None  # the existing Whisky this is the same as (see GLOSSARY.md)
    detail: str


class FillResult(BaseModel):
    status: AiStatus
    filled: list[str]  # names of the fields that were empty and are now filled
    whisky: WhiskyDetail
    detail: str


async def jpeg_body(request: Request) -> bytes:
    if request.headers.get("content-type") != "image/jpeg":
        raise HTTPException(415, "label must be sent as image/jpeg")
    return await request.body()


def build_router(ai: AiService, labels: LabelStore, db: Database) -> APIRouter:
    router = APIRouter()

    @router.post("/api/labels/drafts", status_code=201)
    async def draft_route(request: Request) -> DraftOut:
        """Store a capture photo before its whisky exists. No AI call."""
        try:
            return DraftOut(draft=labels.save_draft(await jpeg_body(request)))
        except InvalidLabel as err:
            raise HTTPException(422, str(err)) from err

    @router.post("/api/labels/read")
    async def read_route(body: ReadRequest, lang: Lang = "de") -> LabelReadResult:
        """Read all photos of one whisky in a single AI call. Never fails because of the AI."""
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

    @router.post("/api/whiskies/{whisky_id}/label/read")
    async def fill_route(whisky_id: int, lang: Lang = "de") -> FillResult:
        """Read a saved whisky's photos and fill only its empty fields."""
        with db.connect() as conn:
            files = label_files(conn, whisky_id)
        if files is None:
            raise HTTPException(404, "whisky_not_found")
        photos = [name for name in files.values() if name]
        if not photos:
            raise HTTPException(409, "no_photo")
        analysis = await analyse_labels(ai, photos, lang)
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if get_whisky(conn, whisky_id) is None:
                raise HTTPException(404, "whisky_not_found")  # deleted in the meantime
            filled = fill_empty_fields(conn, whisky_id, analysis.fields)
            whisky = get_whisky(conn, whisky_id)
        assert whisky is not None
        return FillResult(status=analysis.status, filled=filled, whisky=whisky, detail=analysis.detail)

    return router
