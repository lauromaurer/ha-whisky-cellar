"""Builds a bottle's 3D model from its product picture, found on the web or given by the user.

One AI call searches for pages; the app itself loads the pictures on them, and cutout.py keeps those
that show exactly one upright bottle. A second AI call picks the picture of this very whisky and
says where its labels and its capsule are, which decides what stays visible when the bottle empties.
"""

import asyncio
import io
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median
from typing import Any

from PIL import Image

from app.ai import AiImage, AiService
from app.cutout import Box, Cutout, NoBottle, cut_out, make_skin
from app.labels import LABELS_SUBDIR, LabelStore
from app.look import BottleLook, BottleModel, LookOutcome, crop_of, look_from
from app.webpics import MAX_PAGE_BYTES, Web, WebError, links_on, pictures_on, words_of

logger = logging.getLogger(__name__)

SEARCH_TASK = "whisky cellar product picture search"
MATCH_TASK = "whisky cellar product picture"
MAX_PAGES = 8
# Shops that turn away apps: finding them only wastes places in the search.
REFUSING = [
    "thewhiskyexchange.com", "masterofmalt.com", "wine.com", "totalwine.com", "flaviar.com", "majestic.co.uk",
    "ocado.com", "morrisons.com", "whisky.de", "klwines.com", "astorwines.com", "whiskyshop.com", "coop.co.uk",
]
MAX_CHOICES = 4
MAX_LABELS = 5
_USUAL_CAP = 0.15  # of the height, from the top

QUESTION = (
    "Find web pages that show a product picture of this whisky: {name}.\n"
    "I need the bottle alone, straight from the front, before a plain background, as distilleries, "
    "importers and shops show it. Search first for the official website of the distillery or brand and its page for this whisky, then for "
    "importers and small shops. Prefer the same age, edition and current label design.\n"
    "Answer with up to {pages} addresses of the best pages from the search results, one per line, best first, "
    "and nothing else."
)

MATCH = (
    "{photos}{candidates}\n"
    "The whisky is: {name}.\n"
    "Field 'choice': the number of the product picture that shows this very whisky: the same distillery, name, "
    "age and edition{same}. An older or newer label design of the same whisky is acceptable if no other fits. "
    "Use an empty text if none shows this whisky.\n"
    "Describe the chosen product picture. All positions are in percent of that picture: left and right from its "
    "left edge, top and bottom from its top edge.\n"
    "Labels are everything opaque stuck on the glass: paper or metal labels, neck labels, seals. Text or drawings "
    "printed directly on the glass are not labels.\n"
    "Answer every field; use an empty text for anything that does not apply."
)

_BOX = "left, top, right, bottom in percent, as four numbers separated by commas"
MATCH_FIELDS: dict[str, str] = {
    "choice": "Number of the product picture that shows this whisky, or empty",
    "cap_bottom": "Lower edge of the closure including its capsule or foil, in percent from the top. Digits only",
    **{f"label_{i}": f"Tight box around label {i} (largest first): {_BOX}" for i in range(1, MAX_LABELS + 1)},
    "section": "Cross-section of the body, one of: round, square",
    "glass": "Colour of the glass, one of: clear, green, brown, black, blue",
    "liquid": "Colour of the whisky itself as hex, e.g. #c47f2c",
}
BACK_FIELDS = {
    f"back_{edge}": f"{edge.capitalize()} edge of the back label in the user's back photo, in percent"
    for edge in ("left", "top", "right", "bottom")
}


@dataclass(frozen=True)
class Candidate:
    source: str
    cutout: Cutout


def name_of(whisky: dict[str, Any]) -> str:
    age = f"{whisky['age_years']} years old" if whisky.get("age_years") else ""
    abv = f"{whisky['abv']} %" if whisky.get("abv") else ""
    parts = [whisky.get(k) or "" for k in ("distillery", "name")] + [age, whisky.get("bottler") or "", whisky.get("batch") or "", abv]
    return ", ".join(str(p) for p in parts if p)


async def candidates_from(web: Web, pages: Sequence[str], whisky: dict[str, Any], most: int) -> list[Candidate]:
    """The usable product pictures on these pages (or picture addresses), the best first."""
    words = words_of(f"{whisky.get('distillery', '')} {whisky.get('name', '')} {whisky.get('age_years') or ''}")
    at_once = asyncio.Semaphore(4)

    async def load(url: str, source: str) -> Candidate | None:
        async with at_once:
            try:
                data = await web.picture(url)
                return Candidate(source, await asyncio.to_thread(cut_out, data))
            except (WebError, NoBottle) as err:
                logger.debug("picture %s: %s", url, err)
                return None

    async def on_page(url: str, further: bool = True) -> list[Candidate]:
        try:
            page = await web.get(url, MAX_PAGE_BYTES)
        except WebError as err:
            logger.info("page %s: %s", url, err)
            return []
        if page.content_type.startswith("image/"):
            try:
                return [Candidate(url, await asyncio.to_thread(cut_out, page.data))]
            except NoBottle:
                return []
        text = page.data.decode("utf-8", "replace")
        loaded = await asyncio.gather(*(load(picture, page.url) for picture in pictures_on(text, page.url, words)))
        found = [candidate for candidate in loaded if candidate]
        if further:
            for link in links_on(text, page.url, words):
                found = await on_page(link, further=False) + found
        return found

    # Pages in the order of the search, of every page its best picture first.
    per_page = await asyncio.gather(*(on_page(url) for url in pages))
    ranked = [found[i] for i in range(8) for found in per_page if i < len(found)]
    different: list[Candidate] = []
    for candidate in ranked:
        same = next((d for d in different if _alike(d.cutout, candidate.cutout)), None)
        if same is None:
            different.append(candidate)
        elif candidate.cutout.skin.height > 1.3 * same.cutout.skin.height:
            different[different.index(same)] = candidate
    return different[:most]


def _alike(a: Cutout, b: Cutout) -> bool:
    if max(abs(x - y) for x, y in zip(a.outline, b.outline, strict=True)) > 0.012:
        return False
    small = [c.skin.convert("RGB").resize((12, 36)).tobytes() for c in (a, b)]
    return bool(sum(abs(x - y) for x, y in zip(*small, strict=True)) < 14 * len(small[0]))


def box_of(value: Any) -> Box | None:
    numbers = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:\.\d+)?", str(value or ""))]
    if len(numbers) != 4:
        return None
    left, top, right, bottom = (min(1.0, n / 100) for n in numbers)
    return (left, top, right, bottom) if right - left > 0.03 and bottom - top > 0.01 else None


def cap_of(answer: dict[str, Any]) -> float:
    """Lower edge of the closure, as a fraction from the top."""
    match = re.search(r"\d+(?:[.,]\d+)?", str(answer.get("cap_bottom") or ""))
    return min(0.45, max(0.02, float(match.group().replace(",", ".")) / 100 if match else _USUAL_CAP))


def neck_of(outline: list[float], cap: float) -> tuple[float, float, float]:
    """Heights of shoulder and neck, and half the neck's width, read from the outline."""
    last = len(outline) - 1
    body = max(outline)
    below = [i for i in range(last + 1) if i / last < cap]
    top = outline[max(1, round(cap * last) - 6) : max(2, round(cap * last))] or [outline[-1]]
    neck = median(top)
    shoulder = max((i for i in below if outline[i] > 0.93 * body), default=last // 2) / last
    high = next((i for i in below if i / last > shoulder and outline[i] < 1.25 * neck), round(cap * last)) / last
    return shoulder, max(high, shoulder + 0.03), neck


def build_model(labels: LabelStore, candidate: Candidate, answer: dict[str, Any]) -> BottleLook:
    """The look with its model; an empty `answer` (no AI) still gives a good bottle."""
    cutout = candidate.cutout
    boxes = [box for i in range(1, MAX_LABELS + 1) if (box := box_of(answer.get(f"label_{i}")))]
    cap = cap_of(answer)
    skin = make_skin(cutout, boxes, cap)
    shoulder, neck, half = neck_of(cutout.outline, 1 - cap)
    fill = skin.fill or min(neck + 0.3 * (1 - cap - neck), 0.95)
    if skin.fill is None and not answer.get("glass"):
        answer = answer | {"glass": "green"}  # nothing amber to see: the glass is dark
    largest = max(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), default=(0.0, 0.5, 1.0, 0.85))
    name = labels.save_skin(skin.jpeg)
    return look_from(
        {k: v for k, v in answer.items() if k in ("section", "glass")} | {"liquid": skin.liquid or answer.get("liquid")},
        body_width=2 * max(cutout.outline),
        shoulder_height=shoulder,
        neck_height=neck,
        neck_width=2 * half,
        label_bottom=1 - largest[3],
        label_top=1 - largest[1],
        back_crop=crop_of(answer, "back"),
        model=BottleModel(skin=name, source=candidate.source, outline=cutout.outline, fill=round(fill, 4), cap=round(1 - cap, 4)),
    )


def _jpeg(cutout: Cutout) -> bytes:
    page = Image.new("RGBA", cutout.skin.size, "white")
    page.alpha_composite(cutout.skin)
    out = io.BytesIO()
    page.convert("RGB").save(out, "JPEG", quality=88)
    return out.getvalue()


async def describe(
    ai: AiService, labels: LabelStore, whisky: dict[str, Any], files: Sequence[str | None], candidates: list[Candidate]
) -> tuple[str, dict[str, Any]]:
    """Ask which candidate shows the whisky and where its labels are: (AI status, answer)."""
    front, back = files
    photos = [name for name in (front, back) if name]
    drafts = [labels.save_draft(_jpeg(candidate.cutout)) for candidate in candidates]
    own = {2: "The first two pictures are the user's own photos of the bottle, front and back. ", 1: "The first picture is the user's own photo of the bottle. ", 0: ""}
    try:
        result = await ai.generate(
            task_name=MATCH_TASK,
            instructions=MATCH.format(
                photos=own[len(photos)],
                candidates=f"The {'next' if photos else 'attached'} {len(candidates)} pictures are product pictures, numbered 1 to {len(candidates)}.",
                name=name_of(whisky),
                same=" as in the user's photo" if photos else "",
            ),
            fields=MATCH_FIELDS | (BACK_FIELDS if back else {}),
            images=[AiImage(f"{LABELS_SUBDIR}/{name}", "image/jpeg") for name in (*photos, *drafts)],
        )
    finally:
        for name in drafts:
            labels.delete(name)
    return result.status, result.data


async def find_product(
    ai: AiService, web: Web, labels: LabelStore, whisky: dict[str, Any], files: Sequence[str | None]
) -> LookOutcome | None:
    """The look from a product picture on the web; None if there is none that fits."""
    search = await ai.search_web(SEARCH_TASK, QUESTION.format(name=name_of(whisky), pages=MAX_PAGES), blocked=REFUSING)
    if search.status != "ok":
        return LookOutcome("limit") if search.status == "limit" else None
    candidates = await candidates_from(web, search.urls[:MAX_PAGES], whisky, MAX_CHOICES)
    logger.info("product pictures for whisky: %d pages, %d usable pictures", len(search.urls), len(candidates))
    if not candidates:
        return None
    status, answer = await describe(ai, labels, whisky, files, candidates)
    if status == "limit":
        return LookOutcome("limit")
    choice = re.search(r"\d+", str(answer.get("choice") or ""))
    if status != "ok" or choice is None or not 1 <= int(choice.group()) <= len(candidates):
        return None
    return LookOutcome("ok", await asyncio.to_thread(build_model, labels, candidates[int(choice.group()) - 1], answer))


async def use_picture(
    ai: AiService, labels: LabelStore, whisky: dict[str, Any], files: Sequence[str | None], candidate: Candidate
) -> LookOutcome:
    """The look from the picture the user chose; without AI only the label positions are missing."""
    _, answer = await describe(ai, labels, whisky, files, [candidate])
    return LookOutcome("ok", await asyncio.to_thread(build_model, labels, candidate, answer))
