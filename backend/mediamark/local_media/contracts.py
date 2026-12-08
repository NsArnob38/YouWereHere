from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from mediamark.catalog.contracts import Identifier, Title
from mediamark.ingestion.ports import PlaybackUnitOfWork


class FileEntry(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    path: Annotated[str, Field(min_length=1, max_length=32768, repr=False)]
    title: Title
    episode_number: Annotated[int, Field(ge=1, le=999999)] | None = None


class ImportFiles(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    files: Annotated[list[FileEntry], Field(min_length=1, max_length=50)]
    kind: Literal["movie", "episode"]
    series_id: Identifier | None = None
    series_title: Title | None = None
    season: Annotated[int, Field(ge=0, le=9999)] = 1
    first_episode: Annotated[int, Field(ge=1, le=999999)] = 1

    @model_validator(mode="after")
    def series(self):
        if self.kind == "episode" and bool(self.series_id) == bool(self.series_title):
            raise ValueError("Choose one series")
        if self.kind == "movie" and (self.series_id or self.series_title):
            raise ValueError("Movies have no parent series")
        if self.kind == "movie" and any(file.episode_number is not None for file in self.files):
            raise ValueError("Movies have no episode number")
        if self.first_episode + len(self.files) - 1 > 999999:
            raise ValueError("Episode numbers exceed supported range")
        return self


class ObservationBody(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    event_id: Identifier
    sequence: Annotated[int, Field(ge=0, le=89999)]
    elapsed_ms: Annotated[int, Field(ge=0, le=9007199254740991)]
    kind: Literal["heartbeat", "play", "pause", "seek", "stop"]
    state: Literal["playing", "paused", "stopped"]
    position_ms: Annotated[int, Field(ge=0, le=9007199254740991)]
    duration_ms: Annotated[int, Field(ge=1, le=9007199254740991)] | None
    rate: Annotated[float, Field(gt=0, le=16)]


class LocalMediaRepository(Protocol):
    def import_files(
        self,
        command: ImportFiles,
        files: list[tuple[str, str]],
        device: str,
        connector: str,
        now: str,
        new_id,
    ) -> list[dict]: ...
    def list_files(self, cursor: str | None, limit: int) -> dict: ...
    def get(self, identity: str) -> dict: ...
    def from_history(self, device: str, connector: str, key: str, path: str, new_id) -> dict: ...
    def groups(self, search: str, kind: str | None, cursor: str | None, limit: int) -> dict: ...
    def group_items(
        self, group: str, season: int | None, cursor: str | None, limit: int
    ) -> dict: ...
    def neighbors(self, asset: str) -> dict: ...


class LocalMediaWork(PlaybackUnitOfWork, Protocol):
    local_media: LocalMediaRepository
