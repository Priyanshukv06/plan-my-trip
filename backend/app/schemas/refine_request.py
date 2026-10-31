"""What the browser sends to change an existing itinerary with a follow-up sentence."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.itinerary import Itinerary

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
