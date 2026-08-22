from collections.abc import Sequence

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity


class GraphService:
    SEARCH_THRESHOLD = 0.5
    CATALOG_THRESHOLD = 0.65
    NEIGHBOR_THRESHOLD = 0.75

    @staticmethod
    def _similarities(vectors: Sequence[Sequence[float]]) -> np.ndarray:
        return cosine_similarity(np.asarray(vectors))

    def search_links(
        self,
        ids: Sequence[str],
        vectors: Sequence[Sequence[float]],
    ) -> list[dict]:
        if len(vectors) < 2:
            return []

        similarities = self._similarities(vectors)
        links = []
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                score = float(similarities[i][j])
                if score > self.SEARCH_THRESHOLD:
                    links.append(self._link(ids[i], ids[j], score))
        return links

    def catalog_links(
        self,
        ids: Sequence[str],
        vectors: Sequence[Sequence[float]],
    ) -> list[dict]:
        if len(vectors) < 2:
            return []

        similarities = self._similarities(vectors)
        links = []
        connected = set()

        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                score = float(similarities[i][j])
                if score > self.CATALOG_THRESHOLD:
                    links.append(self._link(ids[i], ids[j], score))
                    connected.update((i, j))

        for i in range(len(ids)):
            if i in connected:
                continue
            candidates = (
                (float(similarities[i][j]), j) for j in range(len(ids)) if i != j
            )
            best_score, best_j = max(candidates, default=(-1.0, -1))
            if best_j >= 0:
                links.append(self._link(ids[i], ids[best_j], max(best_score, 0.1)))
        return links

    def neighbor_links(
        self,
        ids: Sequence[str],
        vectors: Sequence[Sequence[float]],
        central_id: str,
    ) -> list[dict]:
        if len(vectors) < 2:
            return []

        similarities = self._similarities(vectors)
        links = []
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                score = float(similarities[i][j])
                central = ids[i] == central_id or ids[j] == central_id
                if central or score >= self.NEIGHBOR_THRESHOLD:
                    links.append(
                        {
                            **self._link(ids[i], ids[j], score),
                            "isCentralLink": central,
                        }
                    )
        return links

    @staticmethod
    def _link(source: str, target: str, score: float) -> dict:
        return {
            "source": source,
            "target": target,
            "value": score,
            "similarity": score,
        }
