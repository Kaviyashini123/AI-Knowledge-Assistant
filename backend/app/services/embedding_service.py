from collections import OrderedDict
from threading import RLock

from google.genai import types

from backend.app.core.config import EMBEDDING_MODEL

from backend.app.services.gemini_service import (
    get_gemini_client,
)


EMBEDDING_DIMENSIONS = 768
QUERY_CACHE_SIZE = 256
MAX_BATCH_SIZE = 32

_query_cache = OrderedDict()
_cache_lock = RLock()

_cache_hits = 0
_cache_misses = 0


def request_embeddings(
    texts: list[str],
    task_type: str,
    model: str,
) -> list[tuple[float, ...]]:
    """Generate multiple embeddings using Gemini."""

    if not texts:
        return []

    if any(not text.strip() for text in texts):
        raise ValueError("Text cannot be empty.")

    client = get_gemini_client()

    response = client.models.embed_content(
        model=model,
        contents=texts,
        config=types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=EMBEDDING_DIMENSIONS,
        ),
    )

    if not response.embeddings:
        raise RuntimeError(
            "Gemini returned no embeddings."
        )

    if len(response.embeddings) != len(texts):
        raise RuntimeError(
            "Unexpected number of embeddings."
        )

    results = []

    for embedding in response.embeddings:

        values = embedding.values

        if not values:
            raise RuntimeError(
                "Embedding contains no values."
            )

        if len(values) != EMBEDDING_DIMENSIONS:
            raise RuntimeError(
                "Unexpected embedding dimensions."
            )

        results.append(tuple(values))

    return results


class EmbeddingService:
    """Generate document and query embeddings using Gemini."""

    def __init__(self):

        self.client = get_gemini_client()
        self.model = EMBEDDING_MODEL

    def _generate_embedding(
        self,
        text: str,
        task_type: str,
    ) -> list[float]:

        embeddings = request_embeddings(
            texts=[text],
            task_type=task_type,
            model=self.model,
        )

        return list(embeddings[0])

    def generate_embedding(
        self,
        text: str,
    ) -> list[float]:
        """Generate an embedding for a document chunk."""

        return self._generate_embedding(
            text,
            "RETRIEVAL_DOCUMENT",
        )

    def generate_query_embedding(
        self,
        query: str,
    ) -> list[float]:
        """Generate or retrieve a cached query embedding."""

        return self.generate_query_embeddings(
            [query]
        )[0]

    def generate_query_embeddings(
        self,
        queries: list[str],
    ) -> list[list[float]]:
        """Generate cache-aware batch query embeddings."""

        global _cache_hits
        global _cache_misses

        if not queries:
            return []

        normalized_queries = [
            query.strip()
            for query in queries
        ]

        if any(not query for query in normalized_queries):
            raise ValueError("Query cannot be empty.")

        resolved = {}
        missing = []

        unique_queries = list(
            dict.fromkeys(normalized_queries)
        )

        # Identify cached and uncached queries.

        with _cache_lock:

            for query in unique_queries:

                key = (self.model, query)

                if key in _query_cache:

                    _cache_hits += 1

                    _query_cache.move_to_end(key)

                    resolved[query] = _query_cache[key]

                else:

                    _cache_misses += 1

                    missing.append(query)

        # Generate only missing embeddings.
        # Network requests run outside the cache lock.

        for start in range(
            0,
            len(missing),
            MAX_BATCH_SIZE,
        ):

            batch = missing[
                start:start + MAX_BATCH_SIZE
            ]

            embeddings = request_embeddings(
                texts=batch,
                task_type="RETRIEVAL_QUERY",
                model=self.model,
            )

            with _cache_lock:

                for query, embedding in zip(
                    batch,
                    embeddings,
                ):

                    key = (self.model, query)

                    _query_cache[key] = embedding

                    _query_cache.move_to_end(key)

                    resolved[query] = embedding

                    # Remove least recently used entries.

                    while len(_query_cache) > QUERY_CACHE_SIZE:

                        _query_cache.popitem(
                            last=False
                        )

        # Preserve original input order and duplicates.

        return [
            list(resolved[query])
            for query in normalized_queries
        ]

    def generate_embeddings(
        self,
        texts: list[str],
    ) -> list[list[float]]:
        """Generate document chunk embeddings."""

        if not texts:
            return []

        return [
            self.generate_embedding(text)
            for text in texts
        ]

    @staticmethod
    def cache_info() -> dict:
        """Return query embedding cache statistics."""

        with _cache_lock:

            return {
                "hits": _cache_hits,
                "misses": _cache_misses,
                "max_size": QUERY_CACHE_SIZE,
                "current_size": len(_query_cache),
            }

    @staticmethod
    def clear_query_cache() -> None:
        """Clear cached query embeddings."""

        global _cache_hits
        global _cache_misses

        with _cache_lock:

            _query_cache.clear()

            _cache_hits = 0
            _cache_misses = 0