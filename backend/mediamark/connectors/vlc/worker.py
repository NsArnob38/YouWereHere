"""One opt-in worker, bounded pending evidence, sanitized diagnostics and owned shutdown."""

import threading
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Protocol

from mediamark.connectors.vlc.listener import VlcError
from mediamark.connectors.vlc.normalizer import VlcNormalizer
from mediamark.connectors.vlc.resume import ControlPort, VlcResume, local_uri
from mediamark.connectors.vlc.transport import Observation, VlcTransport
from mediamark.db.errors import StorageError
from mediamark.domain.playback import PlaybackError
from mediamark.ingestion.ports import ResumeTarget
from mediamark.ingestion.service import IntakeService


class VlcReadPort(ControlPort, Protocol):
    def read(self) -> Observation: ...
    def close(self) -> None: ...


class VlcConnection:
    def __init__(
        self,
        intake: IntakeService,
        *,
        factory: Callable[[int, str], VlcReadPort] = VlcTransport,
        monotonic: Callable[[], float] = time.monotonic,
        interval: float = 1.0,
    ):
        self.intake, self.factory, self.monotonic, self.interval = (
            intake,
            factory,
            monotonic,
            interval,
        )
        self._lock = threading.Lock()
        self._operation = threading.Lock()
        self._io = threading.Lock()
        self._transport = None
        self._device = None
        self._pending = []
        self._flush = None
        self._normalizer = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._status = {
            "enabled": False,
            "state": "disabled",
            "error_code": None,
            "last_observed_at": None,
            "port": 8080,
            "last_playback_state": None,
        }

    def _update(self, **fields):
        with self._lock:
            self._status.update(fields)

    def status(self) -> dict:
        with self._lock:
            return dict(self._status)

    def enable(self, port: int, password: str):
        # Password is passed into the owned thread only, never stored in status/config.
        if not self._operation.acquire(blocking=False):
            raise PlaybackError("connector_busy", 409)
        try:
            if self._thread and self._thread.is_alive():
                raise PlaybackError("connector_already_enabled", 409)
            self._stop = threading.Event()
            self._update(
                enabled=True,
                state="connecting",
                error_code=None,
                last_observed_at=None,
                last_playback_state=None,
                port=port,
            )
            self._thread = threading.Thread(
                target=self._run, args=(port, password), daemon=True, name="mediamark-vlc"
            )
            self._thread.start()
        finally:
            self._operation.release()

    def disable(self):
        self._stop.set()  # Cancel an in-flight explicit control action too.
        end = time.monotonic() + 4
        if not self._operation.acquire(timeout=4):
            raise PlaybackError("connector_stopping", 503)
        try:
            self._stop.set()
            if self._thread:
                self._thread.join(timeout=max(0, end - time.monotonic()))
                if self._thread.is_alive():
                    raise PlaybackError("connector_stopping", 503)
            self._update(enabled=False, state="disabled")
        finally:
            self._operation.release()

    def resume(self, target: ResumeTarget, *, launch=None):
        uri = local_uri(target)
        if not self._operation.acquire(blocking=False):
            raise PlaybackError("resume_busy", 409)
        locked = False
        try:
            if not self.status()["enabled"] or self._stop.is_set():
                raise PlaybackError("vlc_connection_required", 409)
            locked = self._io.acquire(timeout=3)
            if not locked:
                raise PlaybackError("resume_busy", 409)
            if self._transport is None or self._device != target.device_id:
                raise PlaybackError("resume_source_unavailable", 409)
            if self._pending:
                if self._flush is None:
                    raise PlaybackError("storage_unavailable", 503)
                self._flush()  # Commit prior evidence before issuing any player command.
            if self._normalizer and self._flush:
                self._pending.extend(
                    (event, None, None)
                    for event in self._normalizer.disconnect(
                        int(self.monotonic() * 1000), self.intake.clock(), "user_action"
                    )
                )
                self._flush()  # No active-time interval may bridge the controlled pause/seek.
            with self.intake.uow() as work:
                position = work.playback.latest_local_position(target.device_id, target.source_key)
            if position is not None:
                target = replace(target, position_ms=position)
            return VlcResume().run(self._transport, target, uri, self._stop, launch)
        except VlcError as error:
            raise PlaybackError(error.code, 409) from None
        except StorageError:
            raise PlaybackError("storage_unavailable", 503) from None
        finally:
            if locked:
                self._io.release()
            self._operation.release()

    def _run(self, port: int, password: str):
        transport = normalizer = None
        connector = None
        pending = []
        self._pending = pending
        failure_count = 0
        fatal = False
        flush = None
        try:
            with self.intake.uow() as work:
                device, connector = work.playback.local_connector(
                    "vlc", f"127.0.0.1:{port}", self.intake.new_id()
                )
                work.commit()
            normalizer = VlcNormalizer(device, connector, self.intake.new_id)
            transport = self.factory(port, password)
            with self._io:
                self._transport, self._device = transport, device
                self._normalizer = normalizer
            password = ""  # Client owns the in-memory auth value for this connection lifetime.

            def flush():
                while pending:
                    event, label, path = pending[0]
                    if label is None and path is None:
                        self.intake.accept(event, device, connector)
                    else:
                        metadata = {"display_label": label}
                        if path is not None:
                            metadata["source_path"] = path
                        self.intake.accept(event, device, connector, **metadata)
                    pending.pop(0)

            self._flush = flush

            while not self._stop.is_set():
                try:
                    with self._io:
                        flush()  # Retry unchanged evidence before observation or control.
                        observation = transport.read()
                        if self._stop.is_set():
                            break
                        if (
                            observation.state == "playing"
                            and normalizer.previous is not None
                            and normalizer.previous.state == "paused"
                        ):
                            with self.intake.uow() as work:
                                owner = work.playback.local_owner(observation.key, device)
                            if owner == "mediamark":
                                pending.extend(
                                    (event, None, None)
                                    for event in normalizer.disconnect(
                                        int(self.monotonic() * 1000),
                                        self.intake.clock(),
                                        "user_action",
                                    )
                                )
                        for event in normalizer.observe(
                            observation, int(self.monotonic() * 1000), self.intake.clock()
                        ):
                            label = (
                                observation.display_label
                                if event.source_item_key == observation.key
                                else None
                            )
                            path = (
                                observation.file_path
                                if event.source_item_key == observation.key
                                else None
                            )
                            pending.append((event, label, path))
                        flush()
                    failure_count = 0
                    self._update(
                        state="connected",
                        error_code=None,
                        last_observed_at=self.intake.clock(),
                        last_playback_state=observation.state,
                    )
                    delay = self.interval
                except VlcError as error:
                    with self._io:
                        pending.extend(
                            (event, None, None)
                            for event in normalizer.disconnect(
                                int(self.monotonic() * 1000), self.intake.clock()
                            )
                        )
                        try:
                            flush()
                        except StorageError:
                            pass  # Preserve unchanged pending evidence for retry/control drain.
                    failure_count += 1
                    self._update(state="degraded", error_code=error.code, last_playback_state=None)
                    if error.code in {
                        "authentication_failed",
                        "unsupported_version",
                        "wrong_endpoint_owner",
                        "loopback_required",
                        "ambiguous_endpoint",
                    }:
                        fatal = True
                        break
                    delay = min(
                        3 if error.code == "vlc_unavailable" else 30, 2 ** min(failure_count - 1, 5)
                    )
                except StorageError:
                    failure_count += 1
                    self._update(state="degraded", error_code="storage_unavailable")
                    delay = min(30, 2 ** min(failure_count - 1, 5))
                self._stop.wait(delay)
        except Exception:
            fatal = True
            self._update(state="failed", error_code="connector_failed")
        finally:
            if transport:
                try:
                    with self._io:
                        self._transport, self._device = None, None
                        self._flush = None
                        self._normalizer = None
                        transport.close()
                except Exception:
                    fatal = True
                    self._update(error_code="connector_failed")
            # End observation without claiming the player stopped. If storage cannot
            # commit this boundary, preserve its accepted prefix for startup recovery.
            if connector:
                try:
                    if normalizer:
                        pending.extend(
                            (event, None, None)
                            for event in normalizer.disconnect(
                                int(self.monotonic() * 1000),
                                self.intake.clock(),
                                "connection_lost" if fatal else "user_action",
                            )
                        )
                    if flush:
                        flush()
                except Exception:
                    self._update(error_code="storage_unavailable")
                try:
                    with self.intake.uow() as work:
                        work.playback.disable_connector(connector)
                        work.commit()
                except Exception:
                    self._update(error_code="storage_unavailable")
            self._update(enabled=False, state="failed" if fatal else "disabled")
