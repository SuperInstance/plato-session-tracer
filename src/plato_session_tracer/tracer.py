"""Session tracer for recording AI session trace events."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field


@dataclass
class TraceEvent:
    """A single trace event within a session.

    Attributes:
        event_type: Category of the event. One of ``command``, ``response``,
            ``state_change``, ``deadband_check``, ``score_change``, or ``error``.
        content: Human-readable description of the event.
        timestamp: Unix timestamp (seconds since epoch) when the event occurred.
        session_id: Unique identifier of the session this event belongs to.
        metadata: Arbitrary key/value data associated with the event.
    """

    event_type: str
    content: str
    timestamp: float
    session_id: str
    metadata: dict = field(default_factory=dict)


class SessionTracer:
    """Records and manages trace events for a single AI session.

    The tracer maintains an ordered list of :class:`TraceEvent` objects and
    provides helpers to inspect session health, duration, and export formats.

    Args:
        session_id: Optional identifier for the session. If ``None``, a UUID4
            string is generated automatically.
    """

    def __init__(self, session_id: str | None = None) -> None:
        self._session_id: str = session_id if session_id is not None else str(uuid.uuid4())
        self._events: list[TraceEvent] = []
        self._start_time: float = time.time()

    # ------------------------------------------------------------------
    # Trace helpers
    # ------------------------------------------------------------------

    def _append(self, event_type: str, content: str, metadata: dict | None = None) -> TraceEvent:
        """Create a :class:`TraceEvent` and append it to the internal log."""
        event = TraceEvent(
            event_type=event_type,
            content=content,
            timestamp=time.time(),
            session_id=self._session_id,
            metadata=metadata or {},
        )
        self._events.append(event)
        return event

    def trace_command(self, command: str) -> TraceEvent:
        """Record a user or system command.

        Args:
            command: The command text.

        Returns:
            The created :class:`TraceEvent`.
        """
        return self._append("command", command)

    def trace_response(self, response: str) -> TraceEvent:
        """Record an AI or system response.

        Args:
            response: The response text.

        Returns:
            The created :class:`TraceEvent`.
        """
        return self._append("response", response)

    def trace_state_change(self, key: str, old_value, new_value) -> TraceEvent:
        """Record a change in session or application state.

        Args:
            key: Name of the state variable that changed.
            old_value: Previous value.
            new_value: Updated value.

        Returns:
            The created :class:`TraceEvent`.
        """
        content = f"State change: {key} = {old_value!r} -> {new_value!r}"
        metadata = {"key": key, "old_value": old_value, "new_value": new_value}
        return self._append("state_change", content, metadata)

    def trace_error(self, error: str) -> TraceEvent:
        """Record an error that occurred during the session.

        Args:
            error: Error message or description.

        Returns:
            The created :class:`TraceEvent`.
        """
        return self._append("error", error)

    def trace_deadband_check(self, priority: str, passed: bool) -> TraceEvent:
        """Record the result of a deadband priority check.

        Args:
            priority: Priority level being checked (e.g. ``"P0"``).
            passed: Whether the check passed.

        Returns:
            The created :class:`TraceEvent`.
        """
        content = f"Deadband check {priority}: {'passed' if passed else 'failed'}"
        metadata = {"priority": priority, "passed": passed}
        return self._append("deadband_check", content, metadata)

    def trace_score_change(self, tile_id: str, old_score: float, new_score: float) -> TraceEvent:
        """Record a score change for a specific tile.

        Args:
            tile_id: Identifier of the tile whose score changed.
            old_score: Previous score value.
            new_score: Updated score value.

        Returns:
            The created :class:`TraceEvent`.
        """
        content = f"Score change for {tile_id}: {old_score} -> {new_score}"
        metadata = {"tile_id": tile_id, "old_score": old_score, "new_score": new_score}
        return self._append("score_change", content, metadata)

    # ------------------------------------------------------------------
    # Introspection / export
    # ------------------------------------------------------------------

    def events(self) -> list[TraceEvent]:
        """Return a shallow copy of all recorded events."""
        return self._events.copy()

    def export_text(self) -> str:
        """Return a human-readable text representation of the session.

        Each line contains the timestamp, event type, and content.
        """
        lines: list[str] = []
        lines.append(f"Session: {self._session_id}")
        lines.append(f"Events: {len(self._events)}")
        lines.append("-" * 40)
        for ev in self._events:
            ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ev.timestamp))
            lines.append(f"[{ts}] {ev.event_type:15s} | {ev.content}")
        return "\n".join(lines)

    def export_jsonl(self) -> str:
        """Return a machine-readable JSON Lines representation of the session.

        Each line is a JSON object corresponding to a single :class:`TraceEvent`.
        """
        lines: list[str] = []
        for ev in self._events:
            obj = {
                "event_type": ev.event_type,
                "content": ev.content,
                "timestamp": ev.timestamp,
                "session_id": ev.session_id,
                "metadata": ev.metadata,
            }
            lines.append(json.dumps(obj, ensure_ascii=False))
        return "\n".join(lines)

    def is_healthy(self) -> bool:
        """Return ``True`` if the session has fewer than 3 P0 violations."""
        return self.p0_violations() < 3

    def p0_violations(self) -> int:
        """Count the number of P0 deadband check failures in the session."""
        count = 0
        for ev in self._events:
            if ev.event_type == "deadband_check" and not ev.metadata.get("passed", True):
                if ev.metadata.get("priority", "").upper() == "P0":
                    count += 1
        return count

    def duration(self) -> float:
        """Return elapsed time in seconds since the tracer was created."""
        return time.time() - self._start_time

    def clear(self) -> None:
        """Remove all recorded events and reset the start time to now."""
        self._events.clear()
        self._start_time = time.time()
