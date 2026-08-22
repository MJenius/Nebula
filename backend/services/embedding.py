import asyncio
from typing import Any


class EmbeddingService:
    """Injectable async boundary around a synchronous embedding model."""

    def __init__(self, model: Any):
        self._model = model

    async def encode(self, text: str) -> list[float]:
        values = await asyncio.to_thread(self._model.encode, text)
        return [float(value) for value in values]
