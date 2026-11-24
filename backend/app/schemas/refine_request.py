"""What the browser sends to change an existing itinerary with a follow-up sentence."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.itinerary import Itinerary
from app.schemas.trip_request import StoredTripPreferences

MAX_INSTRUCTION_LENGTH = 1000

Instruction = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_INSTRUCTION_LENGTH),
]


class RefineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The itinerary exactly as the user currently sees it, including their own edits.
    # Validated with the same app model the API returns, so junk is rejected with a 422.
    itinerary: Itinerary
    instruction: Instruction
    preferences: StoredTripPreferences | None = None
    target_day_id: str | None = Field(default=None, min_length=1, max_length=40)
    allow_day_count_change: bool = False

    @model_validator(mode="after")
    def existing_target(self) -> "RefineRequest":
        if self.target_day_id and not any(d.id == self.target_day_id for d in self.itinerary.days):
            raise ValueError("target_day_id must identify an existing day")
        return self
