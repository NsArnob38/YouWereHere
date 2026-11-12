"""Catalog commands; no remote metadata or automatic matching."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)]
Identifier = Annotated[
    str, Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
]


class MediaCommand(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    kind: Literal["series", "movie", "video", "track", "unknown"]
    canonical_title: Title
    release_year: Annotated[int, Field(ge=1800, le=9999)] | None = None


class PlayableCommand(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    kind: Literal["episode", "movie", "video", "track", "unknown"]
    display_title: Title
    media_id: Identifier | None = None
    parent_media_id: Identifier | None = None
    season_number: Annotated[int, Field(ge=0)] | None = None
    episode_number: Annotated[int, Field(ge=1)] | None = None
    absolute_number: Annotated[int, Field(ge=1)] | None = None
    duration_ms: Annotated[int, Field(ge=1, le=9007199254740991)] | None = None


class MatchCommand(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    playable_id: Identifier
    expected_revision: Annotated[int, Field(ge=0)]
