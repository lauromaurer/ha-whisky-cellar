"""Builds a bottle's 3D model from photos taken all around it, for whiskies without a product picture.

Two AI calls: where the bottle is in every photo, and, once around.py has joined the photos to one
unrolled picture, where the labels are on it.
"""

import asyncio
import io
import logging
from collections.abc import Sequence
from typing import Any

import numpy as np

from app.ai import AiImage, AiService
from app.around import Box, NotRound, measure, open_photo, opaque_in, outline_of, picture_of, sheet_of, skin_of
from app.labels import LABELS_SUBDIR, LabelStore
from app.look import BottleModel, LookOutcome, look_from
from app.product import box_of, cap_of, neck_of

logger = logging.getLogger(__name__)

FIND_TASK = "whisky cellar bottle in photos"
LABELS_TASK = "whisky cellar labels around"
MIN_TRUST = 0.25  # of 1; below, the joined picture would be a jumble
MAX_LABELS = 6
_SMALL = 1000  # long side of the photos for the AI

FIND = (
    "The {count} pictures show the same bottle, turned a bit further each time. For every picture, give a tight "
    "box around the whole bottle, from its foot on the table to the top of its cap, without its shadow or "
    "reflection: left, top, right, bottom in percent of the picture, as four numbers separated by commas. "
    "left and right count from the left edge, top and bottom from the top edge."
)
LABELS = (
    "This picture is the surface of a whisky bottle, unrolled: the whole way around from left to right, the floor at "
    "the bottom, the top of the cap at the top. The left and right edge of the picture meet at the back.\n"
    "Give a tight box around everything opaque that is stuck on the glass: labels, neck labels, seals. A label cut by "
    "the left or right edge of the picture gets one box at each edge. Text printed directly on the glass is not a "
    "label. Ignore seams and reflections.\n"
    "All positions are in percent of the picture: left and right from its left edge, top and bottom from its top "
    "edge. Use an empty text for anything that does not apply."
)
_BOX = "left, top, right, bottom in percent, as four numbers separated by commas"
FIND_FIELDS = {
    "section": "Cross-section of the bottle's body, one of: round, square",
    "glass": "Colour of the glass, one of: clear, green, brown, black, blue",
}
LABELS_FIELDS = {
    "cap_bottom": "Lower edge of the closure including its capsule or foil, in percent from the top. Digits only",
    "liquid": "Colour of the whisky itself as hex, e.g. #c47f2c",
    "label_colour": "Main colour of the largest label's paper as hex",
    **{f"label_{i}": f"Box around label {i} (largest first): {_BOX}" for i in range(1, MAX_LABELS + 1)},
}


def _small(data: bytes) -> bytes:
    """A copy for the AI, without the notes a phone writes into its photos, such as the place."""
    image = open_photo(data)
    image.thumbnail((_SMALL, _SMALL))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


async def _ask(
    ai: AiService, labels: LabelStore, task: str, instructions: str, fields: dict[str, str], pictures: Sequence[bytes]
) -> tuple[str, dict[str, Any]]:
    names = [labels.save_draft(picture) for picture in pictures]
    try:
        result = await ai.generate(
            task_name=task, instructions=instructions, fields=fields,
            images=[AiImage(f"{LABELS_SUBDIR}/{name}", "image/jpeg") for name in names],
        )
    finally:
        for name in names:
            labels.delete(name)
    return result.status, result.data


def _no_look(status: str) -> LookOutcome:
    return LookOutcome("limit" if status == "limit" else "unavailable" if status == "unavailable" else "failed")


async def build_around(ai: AiService, labels: LabelStore, photos: Sequence[bytes]) -> LookOutcome:
    """`photos` in the order they were taken, the front of the bottle first."""
    try:
        small = await asyncio.gather(*(asyncio.to_thread(_small, photo) for photo in photos))
        places = {f"box_{i}": f"Box around the bottle in picture {i}: {_BOX}" for i in range(1, len(photos) + 1)}
        status, found = await _ask(ai, labels, FIND_TASK, FIND.format(count=len(photos)), places | FIND_FIELDS, small)
        if status != "ok":
            return _no_look(status)
        if "square" in str(found.get("section")).casefold():
            raise NotRound("a square bottle")
        boxes: list[Box] = []
        for name in places:
            box = box_of(found.get(name))
            if box is None:
                raise NotRound(f"no bottle found in picture {name}")
            boxes.append(box)
        bottle = await asyncio.to_thread(measure, photos, boxes)
        logger.info("photos around a bottle: %d, fitting together %.2f", len(photos), bottle.trust)
        if bottle.trust < MIN_TRUST:
            raise NotRound("the photos do not fit together")
        sheet = await asyncio.to_thread(sheet_of, bottle)
    except NotRound as err:
        logger.warning("photos around a bottle: %s", err)
        return LookOutcome("failed")

    picture = io.BytesIO()
    picture_of(sheet).save(picture, "JPEG", quality=88)
    status, answer = await _ask(ai, labels, LABELS_TASK, LABELS, LABELS_FIELDS, [picture.getvalue()])
    if status != "ok":
        return _no_look(status)
    patches = [box for i in range(1, MAX_LABELS + 1) if (box := box_of(answer.get(f"label_{i}")))]
    cap = cap_of(answer)

    def dress() -> tuple[bytes, str]:
        opaque = opaque_in(sheet, patches, cap)
        even = sheet_of(bottle, opaque)
        largest = max(patches, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), default=(0.4, 0.5, 0.6, 0.8))
        height, width = opaque.shape
        paper = even[round(largest[1] * height) : round(largest[3] * height), round(largest[0] * width) : round(largest[2] * width)]
        r, g, b = (int(v) for v in np.clip(np.percentile(paper.reshape(-1, 3), 70, axis=0), 0, 255))
        return skin_of(even, opaque), f"#{r:02x}{g:02x}{b:02x}"

    skin, paper = await asyncio.to_thread(dress)
    outline = outline_of(bottle)
    shoulder, neck, half = neck_of(outline, 1 - cap)
    front = max(
        (b for b in patches if b[0] < 0.55 and b[2] > 0.45), key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), default=(0.35, 0.5, 0.65, 0.85)
    )
    return LookOutcome(
        "ok",
        look_from(
            {"glass": found.get("glass"), "liquid": answer.get("liquid")},
            section="round",
            body_width=2 * max(outline),
            shoulder_height=shoulder,
            neck_height=neck,
            neck_width=2 * half,
            label_bottom=1 - front[3],
            label_top=1 - front[1],
            label_wrap=max(0.2, min(1.0, front[2] - front[0])),
            label_colour=paper,
            back_crop=None,
            model=BottleModel(
                skin=labels.save_skin(skin), around=True, source="", outline=[min(0.4, r) for r in outline],
                fill=round(min(0.95, max(0.2, neck + 0.3 * (1 - cap - neck))), 4), cap=round(1 - cap, 4),
            ),
        ),
    )
