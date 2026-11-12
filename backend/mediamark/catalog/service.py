from collections.abc import Callable
from typing import Protocol, Self


class CatalogRepository(Protocol):
    def put(self, kind: str, values: dict, identity: str, now: str, create: bool) -> dict: ...
    def page(self, kind: str, query: str, cursor: str | None, limit: int) -> dict: ...
    def match(self, asset: str, playable: str, revision: int, identity: str, now: str) -> dict: ...


class CatalogUnitOfWork(Protocol):
    catalog: CatalogRepository

    def __enter__(self) -> Self: ...
    def __exit__(self, *_args) -> None: ...
    def commit(self) -> None: ...


class CatalogService:
    def __init__(
        self,
        uow: Callable[[], CatalogUnitOfWork],
        clock: Callable[[], str],
        new_id: Callable[[], str],
    ):
        self.uow, self.clock, self.new_id = uow, clock, new_id

    def put(self, kind: str, values: dict, identity: str | None = None) -> dict:
        with self.uow() as work:
            result = work.catalog.put(
                kind, values, identity or self.new_id(), self.clock(), identity is None
            )
            work.commit()
            return result

    def page(self, kind: str, query: str, cursor: str | None, limit: int) -> dict:
        with self.uow() as work:
            return work.catalog.page(kind, query, cursor, limit)

    def match(self, asset: str, playable: str, revision: int) -> dict:
        with self.uow() as work:
            result = work.catalog.match(asset, playable, revision, self.new_id(), self.clock())
            work.commit()
            return result
