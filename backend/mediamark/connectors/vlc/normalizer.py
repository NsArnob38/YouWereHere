"""Session-local observation normalization; pending events are retried unchanged."""

from collections.abc import Callable

from mediamark.connectors.vlc.transport import Observation
from mediamark.ingestion.events import PlaybackEventV1


class VlcNormalizer:
    def __init__(self, device: str, connector: str, new_id: Callable[[], str]):
        self.device, self.connector, self.new_id = device, connector, new_id
        self.session: str | None = None
        self.previous: Observation | None = None
        self.started = self.last_time = 0
        self.sequence = 0

    def _event(
        self,
        kind: str,
        state: str,
        sample: Observation,
        monotonic: int,
        utc: str,
        reason="observed",
        position=True,
    ) -> PlaybackEventV1:
        event = PlaybackEventV1(
            schema_version=1,
            event_id=self.new_id(),
            session_id=self.session,
            device_id=self.device,
            connector_instance_id=self.connector,
            source="vlc",
            source_item_key=sample.key,
            sequence=self.sequence,
            event_type=kind,
            occurred_at=utc,
            observed_monotonic_ms=max(0, monotonic - self.started),
            position_ms=sample.position_ms if position else None,
            duration_ms=sample.duration_ms,
            playback_rate=sample.rate,
            observed_state=state,
            reason=reason,
        )
        self.sequence += 1
        return event

    def disconnect(
        self, monotonic: int, utc: str, reason="connection_lost"
    ) -> list[PlaybackEventV1]:
        if not self.session:
            return []
        event = self._event(
            "disconnect", "disconnected", self.previous, monotonic, utc, reason, False
        )
        self.session = None
        self.previous = None
        return [event]

    def observe(self, sample: Observation, monotonic: int, utc: str) -> list[PlaybackEventV1]:
        result = []
        if self.session and (sample.process_id != self.previous.process_id):
            result += self.disconnect(monotonic, utc)
        if self.session and sample.state == "stopped":
            # VLC time=0 without input is not a final media offset; retain prior progress.
            result.append(
                self._event("stop", "stopped", self.previous, monotonic, utc, position=False)
            )
            self.session, self.previous = None, None
            return result
        if sample.state == "stopped":
            return result
        if self.session and (sample.key, sample.input_id) != (
            self.previous.key,
            self.previous.input_id,
        ):
            result.append(
                self._event("stop", "stopped", self.previous, monotonic, utc, "file_changed", False)
            )
            self.session, self.previous = None, None
        # Rotate observation epochs before the intake bound; never bridge an outage.
        if self.session and (self.sequence >= 90000 or monotonic - self.last_time > 5000):
            result += self.disconnect(monotonic, utc)
        if not self.session:
            self.session, self.started, self.sequence = self.new_id(), monotonic, 0
            result.append(self._event("snapshot", sample.state, sample, monotonic, utc, "startup"))
        else:
            previous = self.previous
            dt = monotonic - self.last_time
            expected = dt * previous.rate if previous.state == "playing" else 0
            jump = (
                sample.position_ms is not None
                and previous.position_ms is not None
                and abs(sample.position_ms - previous.position_ms - expected) > 2000
            )
            if sample.state != previous.state:
                kind = "play" if sample.state == "playing" else "pause"
                if jump:
                    # Changed-state seek cannot be represented as a state-preserving seek.
                    # Start a new evidence epoch to avoid crediting the uncertain interval.
                    result += self.disconnect(monotonic, utc)
                    self.session, self.started, self.sequence = self.new_id(), monotonic, 0
                    result.append(
                        self._event("snapshot", sample.state, sample, monotonic, utc, "startup")
                    )
                else:
                    result.append(self._event(kind, sample.state, sample, monotonic, utc))
            else:
                result.append(
                    self._event(
                        "seek" if jump else "heartbeat", sample.state, sample, monotonic, utc
                    )
                )
        self.previous, self.last_time = sample, monotonic
        return result
