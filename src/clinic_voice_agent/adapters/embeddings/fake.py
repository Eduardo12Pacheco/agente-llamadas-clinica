"""Deterministic hash-based fake embedder (D24).

Accent-folded unigrams and bigrams are hashed with SHA-256 into the vector; the
next bit of the digest sets the sign and the result is L2-normalised. Tests and
CI therefore exercise hybrid retrieval without any model.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from itertools import pairwise

from clinic_voice_agent.application.rag.text import content_tokens


class FakeEmbedder:
    """Hashing-trick embedder implementing ``EmbeddingPort``."""

    def __init__(self, dim: int = 1024) -> None:
        if dim <= 0:
            raise ValueError("embedding dimension must be positive")
        self.dim = dim

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def _vector(self, text: str) -> list[float]:
        tokens = content_tokens(text)
        features = list(tokens)
        features.extend(f"{left}_{right}" for left, right in pairwise(tokens))
        vector = [0.0] * self.dim
        if not features:
            return vector
        for feature in features:
            digest = hashlib.sha256(feature.encode("utf-8")).digest()
            index = int.from_bytes(digest[:8], "big") % self.dim
            sign = 1.0 if digest[8] & 1 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            return vector
        return [value / norm for value in vector]


__all__ = ["FakeEmbedder"]
