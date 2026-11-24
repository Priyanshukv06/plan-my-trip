"""Itinerary models in two layers.

1. Draft models (`*Draft`): the exact shape the LLM must produce. Their JSON Schema is sent
   to the LLM as the response schema, and the same models validate the LLM's answer, so the
   schema and the validator can never disagree. They stay deliberately simple: every field
   required, no length limits (limits are enforced in layer 2 instead, because the LLM
   schema dialect supports only a subset of JSON Schema). Lenient clean-up happens in
   `mode="before"` validators, which don't change the generated schema.

2. App models (`Itinerary`, `Day`, `Stop`, ...): what the API returns and accepts back
   (e.g. for refinement). Built from a draft by `finalize_itinerary`, which trims, caps,
   drops junk, computes totals, and assigns ids on the server.
"""

import math
from typing import Annotated, Any, Literal, get_args

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

StopCategory = Literal[
    "sight",
    "culture",
    "food",
    "nature",
    "activity",
    "shopping",
    "nightlife",
    "transport",
    "lodging",
    "other",
]
STOP_CATEGORIES: tuple[str, ...] = get_args(StopCategory)

# Limits applied when turning a draft into an app model.
MAX_DAYS = 30
MAX_STOPS_PER_DAY = 12
MAX_PACKING_ITEMS = 15
MAX_TIPS = 8
MAX_BUDGET_ITEMS = 12
SHORT_TEXT = 120
LONG_TEXT = 500


class ItineraryValidationError(ValueError):
    """The LLM answer parsed, but has nothing usable in it (e.g. no stops at all)."""


# ---------------------------------------------------------------------------
# Layer 1: draft models (LLM output contract)
# ---------------------------------------------------------------------------


class _Draft(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class StopDraft(_Draft):
    time: str = Field(description='Local start time, e.g. "9:00 AM".')
    title: str = Field(description="Name of the place or activity.")
    category: StopCategory
    location: str = Field(
        description="Place name plus neighbourhood and city, specific enough to find on a map."
    )
    description: str = Field(description="One vivid sentence, under 200 characters.")
    price: str = Field(description='Approximate cost per person in local currency, or "Free".')
    tip: str = Field(description="One short, practical insider tip.")

    @field_validator("category", mode="before")
    @classmethod
    def normalize_category(cls, value: Any) -> Any:
        # Unknown or oddly-cased categories become "other" instead of failing the whole trip.
        if isinstance(value, str):
            lowered = value.strip().lower()
            return lowered if lowered in STOP_CATEGORIES else "other"
        return "other"


class DayDraft(_Draft):
    title: str = Field(description="Short theme for the day.")
    summary: str = Field(description="One-sentence overview of the day.")
    stops: list[StopDraft] = Field(description="Stops in chronological order.")


class BudgetItemDraft(_Draft):
    label: str = Field(description='Cost category, e.g. "Accommodation".')
    amount: float = Field(description="Estimated amount per person for the whole trip.")


class BudgetDraft(_Draft):
    currency: str = Field(description='3-letter ISO currency code, e.g. "EUR".')
    items: list[BudgetItemDraft]


class ItineraryDraft(_Draft):
    title: str = Field(description="Short, evocative trip title.")
    destination: str = Field(description='City and country, e.g. "Kyoto, Japan".')
    summary: str = Field(description="1-2 sentence overview of the trip.")
    best_time: str = Field(description="Best months or season to visit.")
    budget: BudgetDraft
    packing_list: list[str]
    tips: list[str]
    days: list[DayDraft]


def draft_json_schema() -> dict[str, Any]:
    """The response schema sent to the LLM."""
    return ItineraryDraft.model_json_schema()


# ---------------------------------------------------------------------------
# Layer 2: app models (API contract)
# ---------------------------------------------------------------------------

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=SHORT_TEXT)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=LONG_TEXT)]
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=SHORT_TEXT)
]


class Stop(BaseModel):
    id: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    time: ShortText = ""
    title: Title
    category: StopCategory = "other"
    location: ShortText = ""
    description: LongText = ""
    price: ShortText = ""
    tip: LongText = ""
    # Filled in by the server's geocoder (never by the LLM: model-written coordinates are often
    # wrong). Absent until located, or when the place couldn't be found.
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def coordinate_pair(self) -> "Stop":
        if (self.lat is None) != (self.lng is None):
            raise ValueError("lat and lng must be supplied together")
        return self


class Day(BaseModel):
    id: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    day_number: int = Field(ge=1, le=MAX_DAYS)
    title: ShortText = ""
    summary: LongText = ""
    stops: list[Stop] = Field(min_length=1, max_length=MAX_STOPS_PER_DAY)


class BudgetItem(BaseModel):
    label: Title
    amount: float = Field(ge=0, allow_inf_nan=False)


class Budget(BaseModel):
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    items: list[BudgetItem] = Field(min_length=1, max_length=MAX_BUDGET_ITEMS)
    total: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def computed_total(self) -> "Budget":
        total = round(sum(item.amount for item in self.items), 2)
        if not math.isfinite(total):
            raise ValueError("budget total is too large")
        self.total = total
        return self


class Itinerary(BaseModel):
    title: ShortText = ""
    destination: ShortText = ""
    summary: LongText = ""
    best_time: ShortText = ""
    budget: Budget | None = None
    packing_list: list[ShortText] = Field(max_length=MAX_PACKING_ITEMS)
    tips: list[LongText] = Field(max_length=MAX_TIPS)
    days: list[Day] = Field(min_length=1, max_length=MAX_DAYS)

    @model_validator(mode="after")
    def consistent_identity(self) -> "Itinerary":
        if [day.day_number for day in self.days] != list(range(1, len(self.days) + 1)):
            raise ValueError("day numbers must be consecutive and ordered from 1")
        ids = [day.id for day in self.days] + [s.id for d in self.days for s in d.stops]
        if len(ids) != len(set(ids)):
            raise ValueError("day and stop ids must be unique")
        return self


# ---------------------------------------------------------------------------
# Draft -> app model
# ---------------------------------------------------------------------------


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _clean_list(items: list[str], limit: int, max_items: int) -> list[str]:
    cleaned = [_clip(item, limit) for item in items if item.strip()]
    return list(dict.fromkeys(cleaned))[:max_items]


def _finalize_budget(draft: BudgetDraft) -> Budget | None:
    currency = draft.currency.strip().upper()
    if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
        return None
    items = [
        BudgetItem(label=_clip(item.label, SHORT_TEXT), amount=round(item.amount, 2))
        for item in draft.items
        if item.label.strip() and math.isfinite(item.amount) and item.amount >= 0
    ][:MAX_BUDGET_ITEMS]
    if not items:
        return None
    # The total is computed here, never trusted from the LLM (LLMs are bad at arithmetic).
    total = round(sum(item.amount for item in items), 2)
    return Budget(currency=currency, items=items, total=total)


def finalize_day(draft_day: DayDraft, day_number: int) -> Day | None:
    """Clean one day. Returns None for a day with no usable stops (it gets dropped)."""
    day_id = f"d{day_number}"
    usable = [s for s in draft_day.stops if s.title.strip()][:MAX_STOPS_PER_DAY]
    if not usable or day_number > MAX_DAYS:
        return None
    return Day(
        id=day_id,
        day_number=day_number,
        title=_clip(draft_day.title, SHORT_TEXT),
        summary=_clip(draft_day.summary, LONG_TEXT),
        stops=[
            Stop(
                id=f"{day_id}-s{index}",
                time=_clip(s.time, SHORT_TEXT),
                title=_clip(s.title, SHORT_TEXT),
                category=s.category,
                location=_clip(s.location, SHORT_TEXT),
                description=_clip(s.description, LONG_TEXT),
                price=_clip(s.price, SHORT_TEXT),
                tip=_clip(s.tip, LONG_TEXT),
            )
            for index, s in enumerate(usable, start=1)
        ],
    )


def finalize_itinerary(draft: ItineraryDraft) -> Itinerary:
    """Clean a validated draft into the app model. Ids are assigned here, by position."""
    days: list[Day] = []
    for draft_day in draft.days:
        day = finalize_day(draft_day, len(days) + 1)
        if day is not None:
            days.append(day)

    if not days:
        raise ItineraryValidationError("itinerary has no days with stops")

    return Itinerary(
        title=_clip(draft.title, SHORT_TEXT),
        destination=_clip(draft.destination, SHORT_TEXT),
        summary=_clip(draft.summary, LONG_TEXT),
        best_time=_clip(draft.best_time, SHORT_TEXT),
        budget=_finalize_budget(draft.budget),
        packing_list=_clean_list(draft.packing_list, SHORT_TEXT, MAX_PACKING_ITEMS),
        tips=_clean_list(draft.tips, LONG_TEXT, MAX_TIPS),
        days=days,
    )


def parse_llm_itinerary(raw_json: str) -> Itinerary:
    """Validate raw LLM text against the draft contract, then finalize it.

    Raises `pydantic.ValidationError` (bad JSON or wrong shape) or `ItineraryValidationError`.
    """
    return finalize_itinerary(ItineraryDraft.model_validate_json(raw_json))
