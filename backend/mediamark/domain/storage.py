from dataclasses import dataclass
from typing import Protocol, Self
from uuid import UUID


@dataclass(frozen=True)
class Device:
    id: UUID
    friendly_name: str
    platform: str
    last_seen_at: str | None = None


class DeviceRepository(Protocol):
    def add(self, device: Device) -> None: ...
    def get(self, device_id: UUID) -> Device | None: ...


class UnitOfWork(Protocol):
    devices: DeviceRepository

    def __enter__(self) -> Self: ...
    def __exit__(self, *_args) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
