"""Test semantic retrieval decisions with controlled vector search results."""

import unittest
from unittest.mock import Mock, patch

from backend.app.agents import knowledge_router as module


class KnowledgeRouterTests(unittest.TestCase):
    def setUp(self):
        self.store = Mock()
        self.embedding = Mock()
        self.store.count.return_value = 2
        self.embedding.generate_query_embedding.return_value = [1.0, 0.0]
        for name, value in [("VectorStore", self.store), ("EmbeddingService", self.embedding)]:
            patcher = patch.object(module, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.router = module.KnowledgeRouter()

    def test_blank_question_rejected(self):
        with self.assertRaisesRegex(ValueError, "Question cannot be empty"):
            self.router.assess("  ")
        self.store.count.assert_not_called()

    def test_empty_knowledge_base_avoids_embedding(self):
        self.store.count.return_value = 0
        self.assertEqual(self.router.assess("What is AI?"), {
            "has_relevant_context": False, "best_distance": None, "matched_chunks": 0,
            "reason": "empty_knowledge_base",
        })
        self.embedding.generate_query_embedding.assert_not_called()
        self.store.search.assert_not_called()

    def test_no_relevant_chunks(self):
        self.store.search.return_value = []
        self.assertEqual(self.router.assess("Question"), {
            "has_relevant_context": False, "best_distance": None, "matched_chunks": 0,
            "reason": "no_relevant_context",
        })
        self.store.search.assert_called_once_with(
            query_embedding=[1.0, 0.0], top_k=3, max_distance=module.RAG_MAX_DISTANCE,
        )

    def test_relevant_chunks_best_distance_and_count(self):
        self.store.search.return_value = [{"distance": 0.31}, {"distance": 0.234567}]
        self.assertEqual(self.router.assess("Question"), {
            "has_relevant_context": True, "best_distance": 0.2346, "matched_chunks": 2,
            "reason": "relevant_chunks_found",
        })
        self.embedding.generate_query_embedding.assert_called_once_with("Question")
