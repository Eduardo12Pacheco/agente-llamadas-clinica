"""Ollama embeddings adapter (``bge-m3`` by default, D24, S39)."""

from __future__ import annotations

from collections.abc import Sequence

import httpx


class OllamaEmbedder:
    """Embedding adapter using ``POST /api/embed`` from a local Ollama server."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        model: str = "bge-m3",
        dim: int = 1024,
        timeout_s: float = 60.0,
    ) -> None:
        if dim <= 0:
            raise ValueError("embedding dimension must be positive")
        self.dim = dim
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        payload = {"model": self.model, "input": list(texts)}
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                response = await client.post(f"{self.base_url}/api/embed", json=payload)
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError(f"embedding request failed: {exc}") from exc
        embeddings = body.get("embeddings") if isinstance(body, dict) else None
        if not isinstance(embeddings, list) or len(embeddings) != len(texts):
            raise ValueError("embedding response does not match the request")
        vectors: list[list[float]] = []
        for vector in embeddings:
            if not isinstance(vector, list) or len(vector) != self.dim:
                raise ValueError(
                    f"embedding dimension mismatch: expected {self.dim}, got "
                    f"{len(vector) if isinstance(vector, list) else 'invalid'}"
                )
            vectors.append([float(value) for value in vector])
        return vectors


__all__ = ["OllamaEmbedder"]
