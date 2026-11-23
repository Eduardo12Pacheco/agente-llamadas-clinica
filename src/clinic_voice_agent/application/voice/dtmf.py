"""DTMF digit collector for the identity flow (S28, T13).

Digits are collected until ``#``, ten digits or an inter-digit timeout; the
session then injects one ``TurnInput(source="dtmf")`` and the identity node
skips the spoken read-back because keypad input is exact.
"""

from __future__ import annotations

from clinic_voice_agent.domain.clock import Clock

DIGITS = frozenset("0123456789")
MAX_DIGITS = 10


class DtmfCollector:
    """Collect keypad digits with an inter-digit timeout."""

    def __init__(
        self,
        clock: Clock,
        *,
        max_digits: int = MAX_DIGITS,
        inter_digit_s: float = 8.0,
    ) -> None:
        if max_digits <= 0:
            raise ValueError("max_digits must be positive")
        if inter_digit_s <= 0:
            raise ValueError("inter_digit_s must be positive")
        self._clock = clock
        self._max_digits = max_digits
        self._inter_digit_s = inter_digit_s
        self._buffer = ""
        self._last_at: float | None = None

    @property
    def buffer(self) -> str:
        return self._buffer

    def add(self, digit: str) -> str | None:
        """Add one digit; return the completed sequence when it is ready."""
        if digit not in DIGITS and digit not in {"*", "#"}:
            raise ValueError(f"unsupported DTMF digit: {digit!r}")
        if digit == "*":
            self.reset()
            return None
        self._last_at = self._clock.monotonic()
        if digit == "#":
            return self._flush()
        self._buffer += digit
        if len(self._buffer) >= self._max_digits:
            return self._flush()
        return None

    def tick(self) -> str | None:
        """Flush the buffer when the inter-digit timeout elapsed."""
        if not self._buffer or self._last_at is None:
            return None
        if self._clock.monotonic() - self._last_at < self._inter_digit_s:
            return None
        return self._flush()

    def reset(self) -> None:
        """Drop any partially typed sequence."""
        self._buffer = ""
        self._last_at = None

    def _flush(self) -> str | None:
        value = self._buffer
        self._buffer = ""
        self._last_at = None
        return value or None


__all__ = ["DtmfCollector"]
