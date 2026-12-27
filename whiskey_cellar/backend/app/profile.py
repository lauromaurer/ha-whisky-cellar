"""Whiskey profiles: what a whiskey tastes like, what it goes with, how to serve it and
how long an open bottle of it stays good.

Written once by the AI after saving (one call, no image), in German and English,
so switching the language never needs a new AI call. The same call fills empty
whiskey fields (origin, casks, smokiness) from the AI's whiskey knowledge.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field

from app.ai import AiService, AiStatus

logger = logging.getLogger(__name__)

TASK_NAME = "whiskey cellar profile"

MAX_OPEN_MONTHS = 120
MAX_PRICE = 100_000


class Bilingual(BaseModel):
    de: str = ""
    en: str = ""


class BilingualList(BaseModel):
    de: list[str] = []
    en: list[str] = []


class PriceRange(BaseModel):
    """The AI's rough estimate of a full bottle of the usual size (70 cl), in CHF. Not what the user paid."""

    low: int
    high: int


class Profile(BaseModel):
    body: int | None = None  # 1 light … 5 full
    sweetness: int | None = None
    spice: int | None = None
    fruit: int | None = None
    aromas: BilingualList = BilingualList()
    pairings: BilingualList = BilingualList()  # food, cigars and occasions
    serving: Bilingual = Bilingual()
    summary: Bilingual = Bilingual()
    price_chf: PriceRange | None = None


class ProfileDraft(BaseModel):
    """A profile with its advice for the open bottle, e.g. read during capture and saved with the whiskey."""

    profile: Profile
    open_months: int | None = Field(default=None, ge=1, le=MAX_OPEN_MONTHS)


@dataclass
class ProfileOutcome:
    status: AiStatus
    profile: Profile | None = None
    open_months: int | None = None  # an open, at least half full bottle stays good this long
    # Suggested values for whiskey fields; only applied where the whiskey's field is empty.
    whiskey_fields: dict[str, Any] = field(default_factory=dict)


# All answers are text (empty = unknown); ranges are stated in the description and
# checked in tidy_profile().
def _scale(description: str) -> str:
    return f"{description}. A whole number from 1 to 5"


# What a profile consists of; also asked for during capture (see analysis.py).
TASTE_FIELDS: dict[str, str] = {
    "body": _scale("Body (fullness of flavour), 1 = very light, 5 = very full"),
    "sweetness": _scale("Sweetness, 1 = dry, 5 = very sweet"),
    "spice": _scale("Spice (pepper, oak, rye spice), 1 = none, 5 = very spicy"),
    "fruit": _scale("Fruitiness, 1 = none, 5 = very fruity"),
    "aromas_de": "3 to 6 typical aromas, German (Swiss spelling, ss not ß), comma separated",
    "aromas_en": "The same aromas in English, comma separated",
    "pairings_de": (
        "3 to 5 foods, cigar styles or occasions it goes well with, German (Swiss spelling), comma separated"
    ),
    "pairings_en": "The same foods, cigars or occasions in English, comma separated",
    "serving_de": "One short sentence in German (Swiss spelling) on how to serve it, e.g. neat or with a few drops of water",
    "serving_en": "The same sentence in English",
    "summary_de": "One sentence in German (Swiss spelling) on how it tastes",
    "summary_en": "The same sentence in English",
    "open_months": (
        "Months an opened bottle that is still at least half full keeps its flavour, well closed, "
        "upright, cool and dark. Digits only"
    ),
    "price_low_chf": "Rough current price of one full 70 cl bottle in Switzerland, lower end, whole CHF",
    "price_high_chf": "Upper end of that price range, whole CHF",
}

# Advice on judging these fields, shared by both prompts that ask for them.
TASTE_HINTS = (
    "If you do not know this exact whiskey, describe the typical style of its distillery or brand, type, "
    "region and casks. "
    "Estimate how many months an opened bottle keeps its flavour from its style and alcohol. "
    "Give a rough price range for one full 70 cl bottle in Switzerland; for a bottling no longer sold, "
    "the usual price on the secondary market. "
)

# Fields of a Whiskey the AI can fill from its knowledge.
KNOWLEDGE_FIELDS: dict[str, str] = {
    "country": "Country where the whiskey is distilled",
    "region": "Whisky region, e.g. Islay, Speyside or Kentucky",
    "casks": "Cask types it matured in, comma separated, e.g. Bourbon, Oloroso Sherry",
    "smokiness": "Smokiness (peat), a whole number from 0 = none to 5 = very smoky",
}

# Without photos, the profile call also fills these whiskey fields when they are empty.
PROFILE_FIELDS: dict[str, str] = TASTE_FIELDS | KNOWLEDGE_FIELDS

_TYPE_NAMES = {
    "single_malt": "single malt",
    "blended_malt": "blended malt",
    "blend": "blend",
    "bourbon": "bourbon",
    "rye": "rye",
}


def _instructions(whiskey: dict[str, Any], lang: str) -> str:
    age, abv, smokiness = whiskey.get("age_years"), whiskey.get("abv"), whiskey.get("smokiness")
    facts = "\n".join(
        f"- {label}: {value}"
        for label, value in (
            ("Distillery or brand", whiskey.get("distillery")),
            ("Independent bottler", whiskey.get("bottler")),
            ("Name", whiskey.get("name")),
            ("Type", _TYPE_NAMES.get(str(whiskey.get("type")))),
            ("Age", f"{age} years" if age else None),
            ("Alcohol", f"{abv:g} % vol" if abv else None),
            ("Country", whiskey.get("country")),
            ("Region", whiskey.get("region")),
            ("Casks", whiskey.get("casks")),
            ("Smokiness", None if smokiness is None else f"{smokiness} of 5"),
            ("Distilled", whiskey.get("distilled_year")),
            ("Bottled", whiskey.get("bottled_year")),
            ("Batch or cask", whiskey.get("batch")),
            ("Cask strength", "yes" if whiskey.get("cask_strength") else None),
        )
        if value
    )
    language = "German" if lang == "de" else "English"
    return (
        "Write a short tasting profile for this whiskey from a home cellar:\n"
        f"{facts}\n\n"
        f"{TASTE_HINTS}"
        "Fill country, region, casks and smokiness from your whiskey knowledge; "
        f"write country and region in {language}. "
        "Leave a field empty rather than guessing wildly."
    )


async def write_profile(ai: AiService, whiskey: dict[str, Any], lang: str) -> ProfileOutcome:
    result = await ai.generate(
        task_name=TASK_NAME,
        instructions=_instructions(whiskey, lang),
        fields=PROFILE_FIELDS,
    )
    if result.status != "ok":
        return ProfileOutcome(status=result.status)
    outcome = tidy_profile(result.data)
    if outcome.status != "ok":
        logger.warning("AI profile answer unusable: %.300r", result.data)
    return outcome


# --- Tidying the AI's answer -----------------------------------------------


# What an AI writes instead of leaving a field empty.
_NOT_KNOWN = {"unknown", "unbekannt", "none", "n/a", "na", "null", "-", "not stated", "not specified"}


def clean_text(value: Any, max_length: int = 200) -> str:
    text = str(value).strip()[:max_length] if value is not None else ""
    return "" if text.casefold() in _NOT_KNOWN else text


def _int(value: Any, low: int, high: int) -> int | None:
    """The first whole number in the text (e.g. "12 months", "1'200"), if within the range."""
    match = re.search(r"-?\d+", re.sub(r"(?<=\d)['’](?=\d{3})", "", str("" if value is None else value)))
    number = int(match.group()) if match else None
    return number if number is not None and low <= number <= high else None


def _price(low: Any, high: Any) -> PriceRange | None:
    values = [v for v in (_int(low, 1, MAX_PRICE), _int(high, 1, MAX_PRICE)) if v is not None]
    return PriceRange(low=min(values), high=max(values)) if values else None


def _words(value: Any, limit: int = 8) -> list[str]:
    items = value if isinstance(value, list) else re.split(r"[,;]", str(value or ""))
    return [w for w in (str(i).strip()[:60] for i in items) if w][:limit]


def _sentence(value: Any) -> str:
    return str(value or "").strip()[:300]


def tidy_knowledge(data: dict[str, Any]) -> dict[str, Any]:
    """The KNOWLEDGE_FIELDS the AI could tell, as valid Whiskey fields."""
    fields: dict[str, Any] = {}
    for key in ("country", "region", "casks"):
        if text := clean_text(data.get(key)):
            fields[key] = text
    if (smokiness := _int(data.get("smokiness"), 0, 5)) is not None:
        fields["smokiness"] = smokiness
    return fields


def tidy_profile(data: dict[str, Any]) -> ProfileOutcome:
    profile = Profile(
        body=_int(data.get("body"), 1, 5),
        sweetness=_int(data.get("sweetness"), 1, 5),
        spice=_int(data.get("spice"), 1, 5),
        fruit=_int(data.get("fruit"), 1, 5),
        aromas=BilingualList(de=_words(data.get("aromas_de")), en=_words(data.get("aromas_en"))),
        pairings=BilingualList(de=_words(data.get("pairings_de")), en=_words(data.get("pairings_en"))),
        serving=Bilingual(de=_sentence(data.get("serving_de")), en=_sentence(data.get("serving_en"))),
        summary=Bilingual(de=_sentence(data.get("summary_de")), en=_sentence(data.get("summary_en"))),
        price_chf=_price(data.get("price_low_chf"), data.get("price_high_chf")),
    )
    open_months = _int(data.get("open_months"), 1, MAX_OPEN_MONTHS)
    whiskey_fields = tidy_knowledge(data)
    if profile == Profile() and open_months is None:
        return ProfileOutcome(status="failed", whiskey_fields=whiskey_fields)
    return ProfileOutcome("ok", profile, open_months, whiskey_fields)


def as_draft(outcome: ProfileOutcome) -> ProfileDraft | None:
    if outcome.profile is None:
        return None
    return ProfileDraft(profile=outcome.profile, open_months=outcome.open_months)
