"""Label analysis during capture: one AI call reads the photos (front, optionally back)
into Whiskey fields AND writes the whiskey's profile, so the user sees everything in
one overview before saving.

Every field is required and empty text means "unknown" (see ai.py): a schema with
many optional fields is "too complex" for Anthropic's structured outputs.
"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.ai import AiImage, AiService, AiStatus
from app.labels import LABELS_SUBDIR
from app.profile import (
    KNOWLEDGE_FIELDS,
    TASTE_FIELDS,
    TASTE_HINTS,
    ProfileDraft,
    as_draft,
    clean_text,
    tidy_knowledge,
    tidy_profile,
)

TASK_NAME = "whiskey cellar label reading"

_IF_STATED = "yes or no; empty if the label does not say and you do not know"

# What the photos show, and what follows from it once the whiskey is identified. Empty text = unknown.
# All Whiskey fields except the user's own notes.
LABEL_FIELDS: dict[str, str] = {
    "distillery": "Distillery, e.g. Lagavulin; for blends the brand, e.g. Johnnie Walker",
    "bottler": "Only for an independent bottler, e.g. Gordon & MacPhail; empty if the distillery or brand bottled it",
    "name": "Name of the bottling without distillery, bottler and age, e.g. Uigeadail; empty if it has none",
    "type": "One of: single_malt, blended_malt, blend, bourbon, rye, other",
    "age_years": "Age statement in whole years, digits only; empty unless stated on the label",
    "abv": "Alcohol in % vol, e.g. 46.3",
    "distilled_year": "Year it was distilled (vintage), four digits; empty unless stated on the label",
    "bottled_year": "Year it was bottled, four digits; empty unless stated on the label",
    "batch": "Batch or cask number as printed; empty unless stated on the label",
    "cask_strength": f"Bottled at cask strength: {_IF_STATED}",
    "non_chill_filtered": f"Not chill-filtered: {_IF_STATED}",
    "natural_colour": f"Natural colour, no caramel added: {_IF_STATED}",
} | KNOWLEDGE_FIELDS


@dataclass
class LabelAnalysis:
    status: AiStatus
    fields: dict[str, Any]  # suggested Whiskey fields; may be empty
    profile: ProfileDraft | None
    detail: str


async def analyse_labels(ai: AiService, label_files: list[str], lang: str) -> LabelAnalysis:
    """Read the photos (files in the labels folder) into Whiskey fields and a profile."""
    language = "German" if lang == "de" else "English"
    result = await ai.generate(
        task_name=TASK_NAME,
        instructions=(
            "The attached photos show one whiskey bottle: first its front, and maybe its back. "
            "Read what is visible on them. "
            "When the whiskey is clearly identified, use your whiskey knowledge to complete type, country, "
            "region, casks, smokiness and alcohol; otherwise leave empty what you cannot read. "
            "Never invent an age, a year or a batch: leave them empty unless they are readable on the label. "
            "The year a distillery was founded is neither the distilled nor the bottled year. "
            "Convert US proof to % vol (half of it). "
            "Single grain, Tennessee, corn, wheat and Irish pot still whiskeys are of type other. "
            f"Write country and region names in {language}. "
            f"Then write a short tasting profile of this whiskey. {TASTE_HINTS}"
            "Answer every field; use an empty text for anything you cannot tell."
        ),
        fields=LABEL_FIELDS | TASTE_FIELDS,
        images=[AiImage(f"{LABELS_SUBDIR}/{name}", "image/jpeg") for name in label_files],
    )
    if result.status != "ok":
        return LabelAnalysis(result.status, {}, None, result.detail)
    profile = as_draft(tidy_profile(result.data))
    return LabelAnalysis("ok", tidy_label_reading(result.data), profile, "")


# --- Tidying the AI's answer -----------------------------------------------

# The first match wins: "Single Malt from Bourbon casks" is a single malt, "Blended Malt" no blend.
_TYPE_WORDS: tuple[tuple[str, str], ...] = (
    (r"(blended|vatted|pure) malt", "blended_malt"),
    (r"single malt", "single_malt"),
    (r"(single|blended) grain|pot still|tennessee|corn|wheat", "other"),
    (r"bourbon", "bourbon"),
    (r"rye|roggen(whisk(e)?y)?", "rye"),
    (r"blend(ed)?|verschnitt", "blend"),
    (r"other|andere[rs]?|sonstige[rs]?|grain", "other"),
)
_OWN_BOTTLING = {"official bottling", "original bottling", "distillery bottling", "originalabfüllung", "ob"}
_YES, _NO = {"yes", "ja", "true"}, {"no", "nein", "false"}


def _type(value: Any) -> str | None:
    text = " ".join(re.split(r"[\s/_-]+", clean_text(value).casefold()))
    return next((type for words, type in _TYPE_WORDS if re.search(rf"\b({words})\b", text)), None)


def _abv(value: Any) -> float | None:
    """% vol from "46,3 % vol", "46.3" or "100 proof", within what the database allows."""
    text = clean_text(value).casefold().replace(",", ".")
    match = re.search(r"(\d+(?:\.\d+)?)\s*%", text) or re.search(r"(\d+(?:\.\d+)?)", text)
    if match is None:
        return None
    abv = float(match.group(1))
    if "proof" in text and "%" not in text:
        abv /= 2
    return round(abv, 2) if 20 <= abv <= 95 else None


def _age(value: Any) -> int | None:
    text = clean_text(value).casefold()
    match = re.search(r"\d+", text)
    if match is None or "month" in text or "monat" in text:
        return None
    age = int(match.group())
    return age if 1 <= age <= 100 else None


def _year(value: Any) -> int | None:
    match = re.search(r"\b\d{4}\b", clean_text(value))
    year = int(match.group()) if match else None
    return year if year is not None and 1800 <= year <= date.today().year else None


def _yes_no(value: Any) -> bool | None:
    text = clean_text(value).casefold()
    return True if text in _YES else False if text in _NO else None


def _bottler(value: Any, distillery: str) -> str:
    """Only an independent bottler; "" when the distillery itself is named."""
    bottler = clean_text(value)
    own = re.sub(r"\s+(distillery|destillerie)$", "", bottler.casefold())
    return "" if own in _OWN_BOTTLING | {distillery.casefold()} else bottler


def _name(value: Any, distillery: str, age: int | None) -> str:
    """The name without the distillery in front; "" if it only repeats distillery or age."""
    name = clean_text(value)
    if distillery and re.match(rf"{re.escape(distillery)}\b", name, re.IGNORECASE):
        name = name[len(distillery):].strip(" -,")
    only_age = re.fullmatch(r"(\d+)\s*(years?( old)?|yo|jahre?( alt)?)?", name, re.IGNORECASE)
    return "" if only_age and int(only_age.group(1)) == age else name


def tidy_label_reading(data: dict[str, Any]) -> dict[str, Any]:
    """Turn the AI's loose answer into valid Whiskey fields; drop what doesn't fit."""
    distillery, age = clean_text(data.get("distillery")), _age(data.get("age_years"))
    distilled, bottled = _year(data.get("distilled_year")), _year(data.get("bottled_year"))
    if distilled is not None and bottled is not None and distilled > bottled:
        distilled = bottled = None  # contradictory: keep neither
    fields: dict[str, Any] = {
        "distillery": distillery,
        "bottler": _bottler(data.get("bottler"), distillery),
        "name": _name(data.get("name"), distillery, age),
        "type": _type(data.get("type")),
        "age_years": age,
        "abv": _abv(data.get("abv")),
        "distilled_year": distilled,
        "bottled_year": bottled,
        "batch": clean_text(data.get("batch")),
        "cask_strength": _yes_no(data.get("cask_strength")),
        "non_chill_filtered": _yes_no(data.get("non_chill_filtered")),
        "natural_colour": _yes_no(data.get("natural_colour")),
    }
    return {key: value for key, value in fields.items() if value not in (None, "")} | tidy_knowledge(data)
