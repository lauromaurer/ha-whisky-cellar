"""How the 3D bottle of a Whisky looks, built by the AI from its front and back photo.

One AI call describes the bottle's proportions, colours and where the label is within
each photo. The answers are plain text like everywhere (see ai.py), sizes in percent;
tidy_look() turns them into a BottleLook that can always be drawn.
"""

import logging
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.ai import AiImage, AiService, AiStatus
from app.labels import LABELS_SUBDIR

logger = logging.getLogger(__name__)

TASK_NAME = "whisky cellar bottle look"

Fraction = Annotated[float, Field(ge=0, le=1)]
HexColour = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Section = Literal["round", "square"]
Glass = Literal["clear", "green", "brown", "black", "blue"]
Cap = Literal["cork", "screw", "wax"]


class Crop(BaseModel):
    """A crop of a photo as fractions of its width and height."""

    model_config = ConfigDict(extra="forbid")

    left: Fraction
    top: Fraction
    right: Fraction
    bottom: Fraction

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if self.left >= self.right or self.top >= self.bottom:
            raise ValueError("a crop needs left < right and top < bottom")
        return self


SKIN_PATTERN = r"^skin-[0-9a-f]{16}\.jpg$"
HalfWidth = Annotated[float, Field(ge=0, le=0.4)]


class BottleModel(BaseModel):
    """Measured from a product picture (cutout.py); shown instead of the drawn bottle."""

    model_config = ConfigDict(extra="forbid")

    skin: str = Field(pattern=SKIN_PATTERN)  # file in the labels folder
    around: bool = False  # the skin shows labels and cap all around (around.py), not the front (cutout.py)
    source: str = Field(max_length=2000)  # the page it comes from, "" = the user's own file
    outline: list[HalfWidth] = Field(min_length=20, max_length=400)  # half widths from the floor to the top
    fill: float = Field(ge=0.2, le=0.97)  # height of the whisky in a full bottle
    cap: float = Field(ge=0.3, le=1)  # lower edge of the closure and its capsule


class BottleLook(BaseModel):
    """All numbers are fractions of the bottle's height unless stated."""

    model_config = ConfigDict(extra="forbid")

    section: Section
    body_width: float = Field(ge=0.2, le=0.7)
    shoulder_height: float = Field(ge=0.35, le=0.85)  # the straight body ends here
    neck_height: float = Field(gt=0.35, le=0.92)  # the shoulder ends here
    neck_width: float = Field(ge=0.08, le=0.3)
    shoulder_round: Fraction  # 0 = straight slope, 1 = very round
    glass: Glass
    liquid: HexColour
    cap: Cap
    cap_colour: HexColour
    label_bottom: Fraction
    label_top: Fraction
    label_wrap: float = Field(ge=0.2, le=1)  # of the circumference
    label_colour: HexColour
    front_crop: Crop | None  # the label within the photo, None = no usable label in it
    back_crop: Crop | None
    model: BottleModel | None = None

    @model_validator(mode="after")
    def _heights_in_order(self) -> Self:
        if self.neck_height <= self.shoulder_height:
            raise ValueError("neck_height must be above shoulder_height")
        if self.label_top <= self.label_bottom:
            raise ValueError("label_top must be above label_bottom")
        return self


@dataclass
class LookOutcome:
    status: AiStatus
    look: BottleLook | None = None


# Sizes are asked for in percent: whole numbers are easier for the AI than fractions.
def _percent(description: str) -> str:
    return f"{description}, in percent of the bottle's total height including the cap. Digits only"


def _edge(side: str, edge: str) -> str:
    size, start = ("width", "left") if edge in ("left", "right") else ("height", "top")
    return f"{edge.capitalize()} edge of the label in the {side} photo, in percent of the photo's {size} from the {start}"


_COLOUR = "as hex, e.g. #a1b2c3"

LOOK_FIELDS: dict[str, str] = {
    "section": "Cross-section of the body, one of: round, square",
    "body_width": _percent("Width of the body"),
    "shoulder_height": _percent("Height above the base at which the straight body ends and the shoulder begins"),
    "neck_height": _percent("Height above the base at which the shoulder ends and the neck begins"),
    "neck_width": _percent("Width of the neck"),
    "shoulder_round": "Shape of the shoulder from 0 = straight slope to 100 = very round. Digits only",
    "glass": "Colour of the glass, one of: clear, green, brown, black, blue",
    "liquid": f"Colour of the whisky itself, {_COLOUR}",
    "cap": "Closure, one of: cork, screw, wax",
    "cap_colour": f"Colour of the closure or its capsule, {_COLOUR}",
    "label_bottom": _percent("Height above the base of the front label's lower edge"),
    "label_top": _percent("Height above the base of the front label's upper edge"),
    "label_wrap": "How far the front label wraps around the body, in percent of its circumference. Digits only",
    "label_colour": f"Main background colour of the front label, {_COLOUR}",
    "bottle_left": "Left edge of the bottle's body beside the label in the front photo, in percent of the photo's width from the left",
    "bottle_right": "Right edge of the bottle's body beside the label in the front photo, in percent of the photo's width from the left",
} | {f"{side}_{edge}": _edge(side, edge) for side in ("front", "back") for edge in ("left", "top", "right", "bottom")}

INSTRUCTIONS = (
    "The attached photos show one whisky bottle: the first photo its front{back}. "
    "Describe the bottle so that it can be drawn as a 3D model.\n"
    "Measure the proportions of the bottle in the front photo; allow for a tilted or slanted view. "
    "A photo may show only the label close up, or cut off part of the bottle. Then take the proportions, "
    "closure and label position from what you know of this brand's usual bottle, and leave them empty "
    "if you do not know it.\n"
    "Give the edges of the label in each photo as a tight box around the paper label, without glass or "
    "background. If a photo shows only the label close up, the box is the visible part of the label. "
    "Leave the four edges empty if a photo shows no label{no_back}.\n"
    "Judge the colour of the whisky from what shows through the glass; in dark glass use the usual "
    "colour of this whisky. "
    "Answer every field; use an empty text for anything you cannot tell."
)


async def build_look(ai: AiService, label_files: Sequence[str]) -> LookOutcome:
    """Describe the bottle on the photos (files in the labels folder: front first, then maybe back)."""
    has_back = len(label_files) > 1
    result = await ai.generate(
        task_name=TASK_NAME,
        instructions=INSTRUCTIONS.format(
            back=", the second its back" if has_back else "",
            no_back="" if has_back else "; there is no back photo, so leave its edges empty",
        ),
        fields=LOOK_FIELDS,
        images=[AiImage(f"{LABELS_SUBDIR}/{name}", "image/jpeg") for name in label_files],
    )
    if result.status != "ok":
        return LookOutcome(result.status)
    data = result.data if has_back else {k: v for k, v in result.data.items() if not k.startswith("back_")}
    look = tidy_look(data)
    if look is None:
        logger.warning("AI look answer unusable: %.300r", result.data)
        return LookOutcome("failed")
    return LookOutcome("ok", look)


# --- Tidying the AI's answer -----------------------------------------------

# A usual whisky bottle; each value stands in where the AI gave nothing usable.
_USUAL: dict[str, Any] = {
    "section": "round",
    "body_width": 0.28,
    "shoulder_height": 0.6,
    "neck_height": 0.72,
    "neck_width": 0.11,
    "shoulder_round": 0.7,
    "glass": "clear",
    "liquid": "#c47f2c",
    "cap": "cork",
    "cap_colour": "#2f2620",
    "label_bottom": 0.12,
    "label_top": 0.45,
    "label_wrap": 0.45,
    "label_colour": "#efe6d2",
}
_MIN_CROP = 0.05  # of the photo's width and height; anything smaller is no label
_MIN_LABEL = 0.05  # of the bottle's height
_SHOULDER = (0.35, 0.85)
_NECK_TOP = 0.92
_SHOULDER_RISE = 0.07  # shoulder to neck, where only one of them is known

# Words that may appear in the answer, German ones too; the first match wins.
_WORDS: dict[str, dict[str, tuple[str, ...]]] = {
    "section": {
        "square": ("square", "rectang", "eckig", "quadrat"),
        "round": ("round", "rund", "cylind", "zylind", "circ"),
    },
    "glass": {
        "green": ("green", "grün", "gruen"),
        "brown": ("brown", "braun", "amber", "bernstein"),
        "blue": ("blue", "blau"),
        "black": ("black", "schwarz", "opaque"),
        "clear": ("clear", "klar", "transparent", "colourless", "colorless", "farblos"),
    },
    "cap": {
        "wax": ("wax", "wachs"),
        "screw": ("screw", "schraub"),
        "cork": ("cork", "kork", "stopper"),
    },
}


def _word(field: str, value: Any) -> str | None:
    text = str(value or "").casefold()
    return next((known for known, words in _WORDS[field].items() if any(w in text for w in words)), None)


def _colour(value: Any) -> str | None:
    match = re.fullmatch(r"#?([0-9a-f]{6}|[0-9a-f]{3})", str(value or "").strip().lower())
    if match is None:
        return None
    digits = match.group(1)
    return "#" + (digits if len(digits) == 6 else "".join(d * 2 for d in digits))


def _number(value: Any) -> float | None:
    """The first number in the text, e.g. 28.5 for "28,5 %"."""
    match = re.search(r"-?\d+(?:[.,]\d+)?", "" if value is None else str(value))
    return float(match.group().replace(",", ".")) if match else None


def _fractions(*values: Any) -> list[float] | None:
    """Sizes that belong together, in percent (or already as fractions); None if one is missing."""
    numbers = [n for n in map(_number, values) if n is not None]
    if len(numbers) < len(values):
        return None
    scale = 1 if max(numbers) <= 1 else 100
    return [round(n / scale, 4) for n in numbers]


def _size(value: Any) -> float | None:
    found = _fractions(value)
    return found[0] if found and 0 <= found[0] <= 1 else None


def _clamp(value: float, low: float, high: float) -> float:
    return round(min(max(value, low), high), 4)


def _shoulder_and_neck(shoulder: float | None, neck: float | None) -> tuple[float, float]:
    if shoulder is not None and neck is not None:
        shoulder, neck = sorted((shoulder, neck))
    elif neck is not None:
        shoulder = min(_USUAL["shoulder_height"], neck - _SHOULDER_RISE)
    elif shoulder is not None:
        neck = max(_USUAL["neck_height"], shoulder + _SHOULDER_RISE)
    else:
        shoulder, neck = _USUAL["shoulder_height"], _USUAL["neck_height"]
    assert shoulder is not None and neck is not None
    shoulder = _clamp(shoulder, *_SHOULDER)
    return shoulder, _clamp(neck, shoulder + 0.02, _NECK_TOP)


def _label(edges: list[float] | None, shoulder: float) -> tuple[float, float]:
    """Lower and upper edge of the label; it stays on the straight body."""
    if edges is not None:
        bottom, top = (_clamp(e, 0, shoulder) for e in sorted(edges))
        if top - bottom >= _MIN_LABEL:
            return bottom, top
    return _USUAL["label_bottom"], min(_USUAL["label_top"], shoulder)


def crop_of(data: dict[str, Any], side: str) -> Crop | None:
    edges = _fractions(*(data.get(f"{side}_{edge}") for edge in ("left", "top", "right", "bottom")))
    if edges is None:
        return None
    x1, y1, x2, y2 = (_clamp(e, 0, 1) for e in edges)
    (left, right), (top, bottom) = sorted((x1, x2)), sorted((y1, y2))
    if round(right - left, 4) < _MIN_CROP or round(bottom - top, 4) < _MIN_CROP:
        return None
    return Crop(left=left, top=top, right=right, bottom=bottom)


def _wrap(label: Crop | None, data: dict[str, Any]) -> float | None:
    """How far the label goes around, measured: what fills half the width covers a third of the front."""
    edges = _fractions(data.get("bottle_left"), data.get("bottle_right"))
    if label is None or edges is None or edges[1] - edges[0] < _MIN_CROP:
        return None
    share = (label.right - label.left) / (edges[1] - edges[0])
    return None if share > 1.15 else round(math.asin(min(1.0, share)) / math.pi, 4)


def tidy_look(data: dict[str, Any]) -> BottleLook | None:
    """Turn the AI's loose answer into a drawable look; None if nothing in it is usable."""
    found: dict[str, Any] = {name: _word(name, data.get(name)) for name in _WORDS}
    found |= {name: _colour(data.get(name)) for name in ("liquid", "cap_colour", "label_colour")}
    sizes = ("body_width", "shoulder_height", "neck_height", "neck_width", "shoulder_round", "label_wrap")
    found |= {name: _size(data.get(name)) for name in sizes}
    label = _fractions(data.get("label_bottom"), data.get("label_top"))
    crops = {f"{side}_crop": crop_of(data, side) for side in ("front", "back")}
    if label is None and all(value is None for value in (found | crops).values()):
        return None

    look = _USUAL | {name: value for name, value in found.items() if value is not None} | crops
    look["shoulder_height"], look["neck_height"] = _shoulder_and_neck(
        found["shoulder_height"], found["neck_height"]
    )
    look["label_bottom"], look["label_top"] = _label(label, look["shoulder_height"])
    look["body_width"] = _clamp(look["body_width"], 0.2, 0.7)
    look["neck_width"] = _clamp(look["neck_width"], 0.08, min(0.3, 0.8 * look["body_width"]))
    if (measured := _wrap(crops["front_crop"], data)) and look["section"] == "round":
        look["label_wrap"] = measured if measured < 0.4 else max(measured, look["label_wrap"])
    look["label_wrap"] = _clamp(look["label_wrap"], 0.2, 1)
    return BottleLook.model_validate(look)


def look_from(words: dict[str, Any], **known: Any) -> BottleLook:
    """A look whose sizes are measured; `words` = the AI's loose answers for glass, section and colours."""
    found: dict[str, Any] = {name: _word(name, words.get(name)) for name in _WORDS}
    found["liquid"] = _colour(words.get("liquid"))
    look = _USUAL | {name: value for name, value in found.items() if value is not None} | {"front_crop": None} | known
    look["shoulder_height"], look["neck_height"] = _shoulder_and_neck(look["shoulder_height"], look["neck_height"])
    look["body_width"] = _clamp(look["body_width"], 0.2, 0.7)
    look["neck_width"] = _clamp(look["neck_width"], 0.08, min(0.3, 0.8 * look["body_width"]))
    look["label_bottom"], look["label_top"] = _label([look["label_bottom"], look["label_top"]], look["shoulder_height"])
    return BottleLook.model_validate(look)
