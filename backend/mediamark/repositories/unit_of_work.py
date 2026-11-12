from __future__ import annotations

import threading
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from mediamark.db.errors import StorageError
from mediamark.db.models import DevicesRow
from mediamark.domain.storage import Device
from mediamark.repositories.catalog import SqlAlchemyCatalogRepository
from mediamark.repositories.local_media import SqlAlchemyLocalMedia
from mediamark.repositories.playback import SqlAlchemyPlaybackRepository


class SqlAlchemyDeviceRepository:
    def __init__(self, session: Session, owner: int):
        self._session = session
        self._owner = owner
        self._active = True
        self._writable = True

    def _assert_owner(self):
        if not self._active or threading.get_ident() != self._owner:
            raise StorageError("uow_thread_violation")

    def add(self, device: Device):
        self._assert_owner()
        if not self._writable:
            raise StorageError("uow_already_committed")
        try:
            self._session.add(
                DevicesRow(
                    id=str(device.id),
                    friendly_name=device.friendly_name,
                    platform=device.platform,
                    last_seen_at=device.last_seen_at,
                )
            )
            self._session.flush()
        except SQLAlchemyError:
            raise StorageError("storage_write_failed") from None

    def get(self, device_id: UUID) -> Device | None:
        self._assert_owner()
        try:
            row = self._session.get(DevicesRow, str(device_id))
            return (
                Device(UUID(row.id), row.friendly_name, row.platform, row.last_seen_at)
                if row
                else None
            )
        except SQLAlchemyError:
            raise StorageError("storage_read_failed") from None


class SqlAlchemyUnitOfWork:
    def __init__(self, database):
        self._database = database
        self._session = None
        self._owner = None
        self._committed = False
        self._used = False

    def __enter__(self):
        if self._used or not self._database.is_open:
            raise StorageError("uow_unavailable")
        if not self._database.write_lock.acquire(timeout=5):
            raise StorageError("storage_busy")
        try:
            if not self._database.is_open:
                raise StorageError("storage_closed")
            self._owner = threading.get_ident()
            self._used = True
            self._session = Session(
                self._database.engine.execution_options(sqlite_begin_mode="IMMEDIATE"),
                expire_on_commit=False,
                autoflush=False,
            )
            self.devices = SqlAlchemyDeviceRepository(self._session, self._owner)
            self.playback = SqlAlchemyPlaybackRepository(self._session, self.devices)
            self.catalog = SqlAlchemyCatalogRepository(self._session, self.playback)
            self.local_media = SqlAlchemyLocalMedia(self._session, self.devices)
            return self
        except BaseException:
            self._database.write_lock.release()
            raise

    def _assert_owner(self):
        if self._session is None or threading.get_ident() != self._owner:
            raise StorageError("uow_thread_violation")

    def commit(self):
        self._assert_owner()
        if self._committed:
            raise StorageError("uow_already_committed")
        try:
            self._session.commit()
            self._committed = True
            self.devices._writable = False
        except SQLAlchemyError:
            raise StorageError("storage_commit_failed") from None

    def rollback(self):
        self._assert_owner()
        self._session.rollback()

    def __exit__(self, *_args):
        self._assert_owner()
        try:
            self._session.rollback()  # Default rollback, even on an ordinary uncommitted exit.
        finally:
            self.devices._active = False
            try:
                self._session.close()
            finally:
                self._session = None
                self._database.write_lock.release()
        if _args and _args[0] is not None and issubclass(_args[0], SQLAlchemyError):
            raise StorageError("storage_transaction_failed") from None
