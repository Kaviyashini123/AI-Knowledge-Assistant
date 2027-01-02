"""Test Gemini embedding requests and cache logic without network calls."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from backend.app.services import embedding_service as embedding_module


def _vector(text):
    # Different deterministic vectors; no model, API key or network is used.
    seed = sum(ord(character) for character in text) / 10000
    return [seed] + [0.0] * (embedding_module.EMBEDDING_DIMENSIONS - 1)


class EmbeddingServiceTests(unittest.TestCase):
    def setUp(self):
        self.service_class = embedding_module.EmbeddingService
        self.service_class.clear_query_cache()
        self.addCleanup(self.service_class.clear_query_cache)

        self.client = Mock()
        self.embed = self.client.models.embed_content
        self.embed.side_effect = self.fake_response
        patcher = patch.object(embedding_module, "get_gemini_client", return_value=self.client)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.service = self.service_class()

    @staticmethod
    def fake_response(*, model, contents, config):
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=_vector(text)) for text in contents]
        )

    def test_document_embedding_uses_document_task_type(self):
        result = self.service.generate_embedding("Test document")
        self.assertEqual(result, _vector("Test document"))
        call = self.embed.call_args.kwargs
        self.assertEqual(call["model"], self.service.model)
        self.assertEqual(call["contents"], ["Test document"])
        self.assertEqual(call["config"].task_type, "RETRIEVAL_DOCUMENT")
        self.assertEqual(
            call["config"].output_dimensionality,
            embedding_module.EMBEDDING_DIMENSIONS,
        )

    def test_query_cache_hit_and_normalization(self):
        first = self.service.generate_query_embedding(" test query ")
        second = self.service.generate_query_embedding("test query")
        self.assertEqual(first, second)
        self.embed.assert_called_once()
        self.assertEqual(self.embed.call_args.kwargs["config"].task_type, "RETRIEVAL_QUERY")
        self.assertEqual(self.service.cache_info()["hits"], 1)
        self.assertEqual(self.service.cache_info()["misses"], 1)

    def test_duplicates_and_order_preserved_in_batch(self):
        queries = ["one", "two", "one", "three", "two"]
        results = self.service.generate_query_embeddings(queries)
        self.assertEqual(results, [_vector(query) for query in queries])
        self.embed.assert_called_once()
        self.assertEqual(self.embed.call_args.kwargs["contents"], ["one", "two", "three"])
        self.assertEqual(self.service.cache_info()["misses"], 3)

    def test_mixed_cached_and_uncached_batch(self):
        self.service.generate_query_embedding("cached")
        self.embed.reset_mock()
        queries = ["fresh", "cached", "fresh", "another"]
        self.assertEqual(
            self.service.generate_query_embeddings(queries),
            [_vector(query) for query in queries],
        )
        self.embed.assert_called_once()
        self.assertEqual(self.embed.call_args.kwargs["contents"], ["fresh", "another"])

    def test_query_cache_shared_across_service_instances(self):
        self.service.generate_query_embedding("shared")
        new_service = self.service_class()
        self.assertEqual(new_service.generate_query_embedding("shared"), _vector("shared"))
        self.embed.assert_called_once()

    def test_query_cache_separates_models(self):
        self.service.generate_query_embedding("shared")
        other = self.service_class()
        other.model = "test-model-alternative"
        other.generate_query_embedding("shared")
        self.assertEqual(self.embed.call_count, 2)
        self.assertEqual(self.embed.call_args.kwargs["model"], other.model)

    def test_returned_query_vectors_do_not_mutate_cache(self):
        vectors = self.service.generate_query_embeddings(["same", "same"])
        self.assertIsNot(vectors[0], vectors[1])
        vectors[0][0] = 999
        self.assertEqual(vectors[1], _vector("same"))
        self.assertEqual(self.service.generate_query_embedding("same"), _vector("same"))

    def test_batch_size_limit(self):
        size = embedding_module.MAX_BATCH_SIZE
        queries = [f"query {i}" for i in range(size * 2 + 1)]
        results = self.service.generate_query_embeddings(queries)
        self.assertEqual(results, [_vector(query) for query in queries])
        self.assertEqual(
            [len(call.kwargs["contents"]) for call in self.embed.call_args_list],
            [size, size, 1],
        )

    def test_lru_cache_eviction(self):
        with patch.object(embedding_module, "QUERY_CACHE_SIZE", 2):
            self.service.generate_query_embedding("one")
            self.service.generate_query_embedding("two")
            self.service.generate_query_embedding("one")  # Refresh recency.
            self.service.generate_query_embedding("three")  # Evict two.
            self.embed.reset_mock()
            self.service.generate_query_embedding("one")
            self.embed.assert_not_called()
            self.service.generate_query_embedding("two")
            self.embed.assert_called_once()
            self.assertEqual(self.service.cache_info()["current_size"], 2)

    def test_clear_cache_resets_statistics(self):
        self.service.generate_query_embedding("query")
        self.service.generate_query_embedding("query")
        self.service.clear_query_cache()
        info = self.service.cache_info()
        self.assertEqual((info["hits"], info["misses"], info["current_size"]), (0, 0, 0))
        self.embed.reset_mock()
        self.service.generate_query_embedding("query")
        self.embed.assert_called_once()

    def test_document_embeddings_are_not_query_cached(self):
        results = self.service.generate_embeddings(["doc", "doc"])
        self.assertEqual(results, [_vector("doc"), _vector("doc")])
        self.assertEqual(self.embed.call_count, 2)
        self.assertEqual(self.service.cache_info()["current_size"], 0)

    def test_empty_batches_do_not_call_provider(self):
        self.assertEqual(self.service.generate_embeddings([]), [])
        self.assertEqual(self.service.generate_query_embeddings([]), [])
        self.assertEqual(
            embedding_module.request_embeddings([], "RETRIEVAL_QUERY", self.service.model), []
        )
        self.embed.assert_not_called()

    def test_blank_document_and_query_rejected(self):
        with self.assertRaisesRegex(ValueError, "Text cannot be empty"):
            self.service.generate_embedding(" \n ")
        with self.assertRaisesRegex(ValueError, "Query cannot be empty"):
            self.service.generate_query_embedding(" \n ")
        with self.assertRaises(ValueError):
            self.service.generate_query_embeddings(["valid", " "])
        self.embed.assert_not_called()

    def test_invalid_provider_responses_rejected(self):
        cases = [
            ([], "no embeddings"),
            ([SimpleNamespace(values=_vector("a")), SimpleNamespace(values=_vector("b"))],
             "number of embeddings"),
            ([SimpleNamespace(values=[])], "no values"),
            ([SimpleNamespace(values=[0.1, 0.2])], "dimensions"),
        ]
        self.embed.side_effect = None
        for embeddings, error in cases:
            with self.subTest(error=error):
                self.embed.return_value = SimpleNamespace(embeddings=embeddings)
                with self.assertRaisesRegex(RuntimeError, error):
                    self.service.generate_query_embedding("invalid response")
                self.assertEqual(self.service.cache_info()["current_size"], 0)

    def test_provider_failure_does_not_cache_failed_query(self):
        self.embed.side_effect = RuntimeError("Simulated outage")
        with self.assertRaisesRegex(RuntimeError, "Simulated outage"):
            self.service.generate_query_embedding("retry me")
        self.assertEqual(self.service.cache_info()["current_size"], 0)
        self.embed.side_effect = self.fake_response
        self.assertEqual(self.service.generate_query_embedding("retry me"), _vector("retry me"))
        self.assertEqual(self.embed.call_count, 2)
