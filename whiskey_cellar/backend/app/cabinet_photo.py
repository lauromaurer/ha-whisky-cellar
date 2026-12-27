"""A Cabinet from a photo: one AI call counts its Shelves and estimates the bottles per Shelf.

The photo is stored like a capture photo first (POST /api/labels/drafts, no cost).
POST /api/cabinets/from-photo then returns a proposal only; the user checks it in the
normal Cabinet form and saves it there. Nothing is saved here, and every AI problem
comes back as a status, so creating the Cabinet by hand always works.
"""

import re
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.ai import AiImage, AiService, AiStatus
from app.labels import LABELS_SUBDIR, LabelStore
from app.users import AdminCheck, require_admin

TASK_NAME = "whiskey cellar shelf counting"
# The same limits as when saving a Cabinet.
MAX_SHELVES = 50
MAX_PER_SHELF = 200

Confidence = Literal["high", "medium", "low"]

# Every field required, all text: see ai.py.
CABINET_FIELDS: dict[str, str] = {
    "shelves": "Number of levels bottles stand on (shelves, the bottom and the top if used), as digits",
    "per_shelf": "Estimated number of bottles that fit on one level, as digits",
    "confidence": "How sure you are about both numbers: high, medium or low",
}


class CabinetPhotoIn(BaseModel):
    draft: str  # from POST /api/labels/drafts


class CabinetProposal(BaseModel):
    status: AiStatus
    shelves: int | None  # None unless status is "ok"
    per_shelf: int | None
    confidence: Confidence | None
    detail: str


@dataclass
class CabinetCount:
    """What the AI counted, checked and tidied."""

    shelves: int
    per_shelf: int
    confidence: Confidence


def _count(value: Any, highest: int) -> int | None:
    match = re.search(r"\d+", str(value)) if value is not None else None
    if match is None:
        return None
    number = int(match.group())
    return number if 1 <= number <= highest else None


def _confidence(value: Any) -> Confidence:
    word = str(value).strip().casefold()
    if word in ("high", "hoch"):
        return "high"
    if word in ("medium", "mittel"):
        return "medium"
    return "low"  # anything unclear: let the user look twice


def cabinet_count_from_answer(data: dict[str, Any]) -> CabinetCount | None:
    """The AI's text answer as numbers; None if a count is missing or out of range."""
    shelves, per_shelf = _count(data.get("shelves"), MAX_SHELVES), _count(data.get("per_shelf"), MAX_PER_SHELF)
    if shelves is None or per_shelf is None:
        return None
    return CabinetCount(shelves, per_shelf, _confidence(data.get("confidence")))


def _no_proposal(status: AiStatus, detail: str) -> CabinetProposal:
    return CabinetProposal(status=status, shelves=None, per_shelf=None, confidence=None, detail=detail)


async def count_cabinet(ai: AiService, draft: str) -> CabinetProposal:
    result = await ai.generate(
        task_name=TASK_NAME,
        instructions=(
            "The attached photo shows one cabinet, shelf unit or bar where whiskey bottles stand. Count the "
            "levels bottles can stand on from top to bottom, including the bottom, and the top if bottles "
            "stand on it. Then estimate how many bottles of usual size (70 cl, about 8 cm wide) fit on a "
            "typical level, including empty space and rows behind each other if it is deep enough. "
            "If the cabinet is closed, cut off or hard to see, give your best estimate and a low confidence."
        ),
        fields=CABINET_FIELDS,
        images=[AiImage(f"{LABELS_SUBDIR}/{draft}", "image/jpeg")],
    )
    if result.status != "ok":
        return _no_proposal(result.status, result.detail)
    count = cabinet_count_from_answer(result.data)
    if count is None:
        return _no_proposal("failed", f"AI answer unusable: {result.data!r}"[:300])
    return CabinetProposal(
        status="ok",
        shelves=count.shelves,
        per_shelf=count.per_shelf,
        confidence=count.confidence,
        detail="",
    )


def build_router(ai: AiService, labels: LabelStore, is_admin: AdminCheck) -> APIRouter:
    router = APIRouter(prefix="/api", dependencies=[Depends(require_admin(is_admin))])

    @router.post("/cabinets/from-photo")
    async def from_photo_route(body: CabinetPhotoIn) -> CabinetProposal:
        """Propose a Cabinet from a photo (one AI call). Saves nothing."""
        if not labels.is_draft(body.draft):
            raise HTTPException(422, "unknown draft")
        return await count_cabinet(ai, body.draft)

    return router
