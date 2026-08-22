import asyncio
from typing import Any, Sequence


class PineconeRepository:
    """Async boundary around Pinecone's synchronous index client."""

    def __init__(self, index: Any, namespace: str | None = None):
        self._index = index
        self._namespace = namespace

    async def query(
        self,
        *,
        vector: Sequence[float] | None = None,
        movie_id: str | None = None,
        top_k: int,
        include_metadata: bool = True,
        include_values: bool = False,
        metadata_filter: dict | None = None,
    ) -> list[Any]:
        kwargs: dict[str, Any] = {
            "top_k": top_k,
            "include_metadata": include_metadata,
            "include_values": include_values,
        }
        if vector is not None:
            kwargs["vector"] = vector
        if movie_id is not None:
            kwargs["id"] = movie_id
        if self._namespace:
            kwargs["namespace"] = self._namespace
        if metadata_filter:
            kwargs["filter"] = metadata_filter

        response = await asyncio.to_thread(self._index.query, **kwargs)
        return list(response.matches)

    async def ping(self) -> bool:
        stats = await asyncio.to_thread(self._index.describe_index_stats)
        if not self._namespace:
            return True
        namespaces = getattr(stats, "namespaces", None) or stats.get("namespaces", {})
        namespace = namespaces.get(self._namespace, {})
        count = getattr(namespace, "vector_count", None) or namespace.get(
            "vector_count", 0
        )
        return int(count) > 0

    async def find_by_id(self, movie_id: str) -> Any | None:
        matches = await self.query(
            movie_id=movie_id,
            top_k=1,
            include_metadata=True,
            include_values=True,
        )
        return matches[0] if matches else None
