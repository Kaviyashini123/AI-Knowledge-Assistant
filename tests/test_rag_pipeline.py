"""Offline tests of retrieval and document-grounded response preparation."""

import unittest
from unittest.mock import Mock, patch

from backend.app.rag import rag_pipeline as module


def chunk(text="AI learns patterns.", document_id="doc-a", index=0, distance=0.2):
    return {
        "text": text,
        "metadata": {
            "document_id": document_id,
            "source": f"{document_id}.txt",
            "chunk_index": index,
        },
        "distance": distance,
    }


class RAGPipelineTests(unittest.TestCase):
    def setUp(self):
        self.embedding = Mock()
        self.store = Mock()
        self.provider = Mock()
        self.store.count.return_value = 2
        self.chunks = [chunk(), chunk("Models use data.", "doc-b", 1, 0.25)]
        self.store.search.return_value = self.chunks
        self.embedding.generate_query_embedding.return_value = [0.1, 0.2]
        self.provider.generate_response.return_value = "Grounded answer [S1]."
        for name, value in [
            ("EmbeddingService", self.embedding),
            ("VectorStore", self.store),
            ("GeminiService", self.provider),
        ]:
            patcher = patch.object(module, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.rag = module.RAGPipeline()

    def test_constructor_initializes_dependencies(self):
        self.assertIs(self.rag.embedding_service, self.embedding)
        self.assertIs(self.rag.vector_store, self.store)
        self.assertIs(self.rag.gemini_service, self.provider)

    def test_blank_question_rejected_before_retrieval(self):
        with self.assertRaisesRegex(ValueError, "Question cannot be empty"):
            self.rag.retrieve(" \n ")
        self.store.count.assert_not_called()
        self.embedding.generate_query_embedding.assert_not_called()

    def test_empty_knowledge_base_skips_embedding(self):
        self.store.count.return_value = 0
        self.assertEqual(self.rag.retrieve("What is AI?"), [])
        self.embedding.generate_query_embedding.assert_not_called()
        self.store.search.assert_not_called()

    def test_retrieve_passes_embedding_and_top_k(self):
        result = self.rag.retrieve("What is AI?", top_k=5)
        self.assertEqual(result, self.chunks)
        self.embedding.generate_query_embedding.assert_called_once_with("What is AI?")
        self.store.search.assert_called_once_with(query_embedding=[0.1, 0.2], top_k=5)

    def test_retrieve_empty_batch(self):
        self.assertEqual(self.rag.retrieve_batch([]), [])
        self.store.count.assert_not_called()
        self.embedding.generate_query_embeddings.assert_not_called()

    def test_retrieve_batch_rejects_blank_member(self):
        with self.assertRaisesRegex(ValueError, "Question cannot be empty"):
            self.rag.retrieve_batch(["What is AI?", "  "])
        self.embedding.generate_query_embeddings.assert_not_called()

    def test_retrieve_batch_empty_store_preserves_shape(self):
        self.store.count.return_value = 0
        self.assertEqual(self.rag.retrieve_batch(["one", "two"]), [[], []])
        self.embedding.generate_query_embeddings.assert_not_called()
        self.store.search.assert_not_called()

    def test_retrieve_batch_preserves_query_order_and_results(self):
        self.embedding.generate_query_embeddings.return_value = [[1.0, 0.0], [0.0, 1.0]]
        self.store.search.side_effect = [[self.chunks[0]], [self.chunks[1]]]
        self.assertEqual(
            self.rag.retrieve_batch([" first ", "second"], top_k=2),
            [[self.chunks[0]], [self.chunks[1]]],
        )
        self.embedding.generate_query_embeddings.assert_called_once_with(["first", "second"])
        self.assertEqual(
            [call.kwargs for call in self.store.search.call_args_list],
            [
                {"query_embedding": [1.0, 0.0], "top_k": 2},
                {"query_embedding": [0.0, 1.0], "top_k": 2},
            ],
        )

    def test_prepare_answer_rejects_blank_question(self):
        with self.assertRaises(ValueError):
            self.rag.prepare_answer(" ", self.chunks)

    def test_prepare_answer_constructs_grounded_prompt_and_sources(self):
        prepared = self.rag.prepare_answer("What is AI?", self.chunks)
        self.assertEqual(prepared["retrieved_chunks"], 2)
        self.assertIsNone(prepared["fallback_answer"])
        self.assertEqual(prepared["sources"], [
            {"citation_id": "S1", "document_name": "doc-a.txt", "document_id": "doc-a",
             "chunk_index": 0, "distance": 0.2},
            {"citation_id": "S2", "document_name": "doc-b.txt", "document_id": "doc-b",
             "chunk_index": 1, "distance": 0.25},
        ])
        prompt = prepared["prompt"]
        self.assertIn("using ONLY", prompt)
        self.assertIn("[S1]\nDocument: doc-a.txt\nChunk: 0\nContent:\nAI learns patterns.", prompt)
        self.assertIn("[S2]\nDocument: doc-b.txt", prompt)
        self.assertIn("USER QUESTION:\nWhat is AI?", prompt)
        self.provider.generate_response.assert_not_called()

    def test_prepare_answer_no_evidence(self):
        self.assertEqual(self.rag.prepare_answer("Question", []), {
            "prompt": None, "fallback_answer": self.rag.NO_EVIDENCE_ANSWER,
            "sources": [], "retrieved_chunks": 0,
        })

    def test_generate_answer_no_evidence_skips_provider(self):
        self.assertEqual(self.rag.generate_answer("Question", []), {
            "answer": self.rag.NO_EVIDENCE_ANSWER, "sources": [], "retrieved_chunks": 0,
        })
        self.provider.generate_response.assert_not_called()

    def test_nonstreaming_pipeline_preserves_citations_and_top_k(self):
        result = self.rag.answer_question("What is AI?", top_k=4)
        self.assertEqual(result["answer"], "Grounded answer [S1].")
        self.assertEqual([s["citation_id"] for s in result["sources"]], ["S1", "S2"])
        self.assertEqual(result["retrieved_chunks"], 2)
        self.store.search.assert_called_once_with(query_embedding=[0.1, 0.2], top_k=4)
        self.provider.generate_response.assert_called_once()

    def test_stream_no_evidence_returns_fallback(self):
        prepared = self.rag.prepare_answer("Question", [])
        self.assertEqual(list(self.rag.stream_prepared_answer(prepared)), [self.rag.NO_EVIDENCE_ANSWER])
        self.provider.stream_response.assert_not_called()

    def test_stream_yields_real_parts_and_closes_on_early_exit(self):
        closed = []
        def fake_stream():
            try:
                yield "First "
                yield "second [S1]."
            finally:
                closed.append(True)
        prepared = self.rag.prepare_answer("Question", self.chunks)
        self.provider.stream_response.side_effect = lambda prompt: fake_stream()
        self.assertEqual("".join(self.rag.stream_prepared_answer(prepared)), "First second [S1].")
        stream = self.rag.stream_prepared_answer(prepared)
        self.assertEqual(next(stream), "First ")
        stream.close()
        self.assertEqual(closed, [True, True])
        self.provider.generate_response.assert_not_called()

    def test_provider_failure_propagates(self):
        self.provider.generate_response.side_effect = RuntimeError("Simulated failure")
        with self.assertRaisesRegex(RuntimeError, "Simulated failure"):
            self.rag.generate_answer("Question", self.chunks)
