from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Key = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Query = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]


class PhotoQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Key = Field(description="Client id for this query; the answer comes back under it.")
    query: Query = Field(description="A landmark or place, e.g. 'Belém Tower' or 'Udaipur'.")
    exact: bool = Field(False, description="Treat `query` as an exact Wikipedia article title.")
    size: Literal["small", "large"] = "large"


class PhotoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[PhotoQuery] = Field(min_length=1, max_length=24)


class Photo(BaseModel):
    """A freely licensed photo, with what's needed to credit it."""

    url: str
    width: int
    height: int
    title: str | None = None
    article_url: str | None = None
    file_url: str | None = None
    artist: str | None = None
    license: str | None = None
    license_url: str | None = None


class PhotoResponse(BaseModel):
    photos: dict[str, Photo | None]
