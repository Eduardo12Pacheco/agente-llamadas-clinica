"""Streaming sentence segmentation for sentence-level TTS (S20, D17)."""

from __future__ import annotations

import re

_TERMINATORS = frozenset(".!?…")
_ABBREVIATIONS = frozenset({"dr", "dra", "sr", "sra", "av", "n.º", "n°", "etc", "min", "no"})
_WORD_TAIL = re.compile(r"([A-Za-zÁÉÍÓÚÜÑáéíóúüñ.]+)\.$")
_WHITESPACE = re.compile(r"\s+")


def _clean(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def _ends_with_abbreviation(text: str) -> bool:
    match = _WORD_TAIL.search(text.rstrip())
    if match is None:
        return False
    word = match.group(1).lower()
    return word in _ABBREVIATIONS


class SentenceSegmenter:
    """Incrementally split a token stream into speakable sentences.

    Boundaries are ``.?!…`` or a newline followed by whitespace/end, never after
    a known abbreviation or inside a decimal. Fragments shorter than
    ``min_chars`` are merged with the following sentence; buffers longer than
    ``max_chars`` are force-flushed at the last comma or space.
    """

    def __init__(self, *, min_chars: int = 12, max_chars: int = 220) -> None:
        if min_chars <= 0:
            raise ValueError("min_chars must be positive")
        if max_chars <= min_chars:
            raise ValueError("max_chars must be greater than min_chars")
        self._min_chars = min_chars
        self._max_chars = max_chars
        self._buffer = ""

    def push(self, token: str) -> list[str]:
        """Append streamed text and return the sentences completed by it."""
        self._buffer += token
        return self._drain(final=False)

    def flush(self) -> list[str]:
        """Emit the remaining buffered text at end of stream."""
        return self._drain(final=True)

    def _boundary_after(self, start: int, *, final: bool) -> int | None:
        index = start
        length = len(self._buffer)
        while index < length:
            char = self._buffer[index]
            if char == "\n":
                return index + 1
            if char in _TERMINATORS:
                following = self._buffer[index + 1] if index + 1 < length else ""
                at_end = index + 1 == length
                if (following and following.isspace()) or (at_end and final):
                    if char == "." and _ends_with_abbreviation(self._buffer[: index + 1]):
                        index += 1
                        continue
                    return index + 1
            index += 1
        return None

    def _drain(self, *, final: bool) -> list[str]:
        emitted: list[str] = []
        while True:
            boundary = self._boundary_after(0, final=final)
            if boundary is None:
                break
            candidate = self._buffer[:boundary]
            if len(_clean(candidate)) < self._min_chars:
                # Fragment is too short: merge it with the following sentence.
                later = self._boundary_after(boundary, final=final)
                if later is None:
                    if not final:
                        break
                    boundary = len(self._buffer)
                else:
                    boundary = later
                candidate = self._buffer[:boundary]
            text = _clean(candidate)
            if text:
                emitted.append(text)
            self._buffer = self._buffer[boundary:]
        if len(self._buffer) >= self._max_chars:
            emitted.extend(self._force_flush())
        if final:
            text = _clean(self._buffer)
            if text:
                emitted.append(text)
            self._buffer = ""
        return emitted

    def _force_flush(self) -> list[str]:
        emitted: list[str] = []
        while len(self._buffer) >= self._max_chars:
            comma = self._buffer.rfind(",", 0, self._max_chars + 1)
            space = self._buffer.rfind(" ", 0, self._max_chars + 1)
            cut = max(comma, space)
            if cut <= 0:
                cut = self._max_chars
            include = 1 if self._buffer[cut : cut + 1] in {",", " "} else 0
            text = _clean(self._buffer[: cut + include])
            if text:
                emitted.append(text)
            self._buffer = self._buffer[cut + include :]
        return emitted
