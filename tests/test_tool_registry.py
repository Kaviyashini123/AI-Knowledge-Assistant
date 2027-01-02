"""Test registered tools, summary selection and streamed response handling."""

import unittest
from unittest.mock import Mock, patch

from backend.app.agents import tool_registry as module
from backend.app.agents.intent_classifier import Intent


class ToolRegistryTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.store = Mock()
        self.pipeline = Mock()
        self.registry = module.ToolRegistry()
        self.documents = [
            {"document_id": "doc-a", "document_name": "alpha.txt", "total_chunks": 2},
            {"document_id": "doc-b", "document_name": "beta.txt", "total_chunks": 1},
        ]
        self.store.list_documents.return_value = self.documents
        self.store.get_document_chunks.return_value = [{"text": "First part"}, {"text": "Second part"}]
        self.provider.generate_response.return_value = "AI answer"
        self.factories = {}
        for name, value in [
            ("GeminiService", self.provider), ("VectorStore", self.store), ("RAGPipeline", self.pipeline),
        ]:
            patcher = patch.object(module, name, return_value=value)
            self.factories[name] = patcher.start()
            self.addCleanup(patcher.stop)

    def test_registered_intents_and_unsupported_intent(self):
        self.assertEqual(set(self.registry.tools), {
            Intent.GENERAL_CHAT, Intent.DOCUMENT_QA, Intent.DOCUMENT_SUMMARY, Intent.LIST_DOCUMENTS,
        })
        with self.assertRaisesRegex(ValueError, "Unsupported intent"):
            self.registry.execute(Intent.KNOWLEDGE_QUERY, "Question")
        with self.assertRaisesRegex(ValueError, "Unsupported intent"):
            self.registry.prepare_tool(Intent.KNOWLEDGE_QUERY, "Question")

    def test_prepare_response_defaults_are_independent(self):
        one = self.registry.prepare_response()
        two = self.registry.prepare_response()
        one["sources"].append("test")
        self.assertEqual(two, {
            "prompt": None, "fallback_answer": None, "sources": [], "retrieved_chunks": 0,
        })

    def test_prepare_general_chat_does_not_generate(self):
        prepared = self.registry.prepare_tool(Intent.GENERAL_CHAT, "Hello")
        self.assertEqual(prepared["prompt"], "Hello")
        self.factories["GeminiService"].assert_not_called()
        self.provider.generate_response.assert_not_called()

    def test_general_chat_execute_uses_provider(self):
        result = self.registry.execute(Intent.GENERAL_CHAT, "Hello")
        self.assertEqual(result, {"answer": "AI answer", "sources": [], "retrieved_chunks": 0})
        self.provider.generate_response.assert_called_once_with("Hello")

    def test_document_qa_execute_delegates_to_pipeline(self):
        expected = {"answer": "Grounded [S1]", "sources": [{"citation_id": "S1"}], "retrieved_chunks": 1}
        self.pipeline.answer_question.return_value = expected
        self.assertEqual(self.registry.execute(Intent.DOCUMENT_QA, "Question"), expected)
        self.pipeline.answer_question.assert_called_once_with(question="Question")

    def test_document_qa_prepare_delegates_without_generation(self):
        chunks = [{"text": "Evidence"}]
        self.pipeline.retrieve.return_value = chunks
        prepared = self.registry.prepare_response(prompt="Grounded prompt", retrieved_chunks=1)
        self.pipeline.prepare_answer.return_value = prepared
        self.assertEqual(self.registry.prepare_tool(Intent.DOCUMENT_QA, "Question"), prepared)
        self.pipeline.retrieve.assert_called_once_with("Question")
        self.pipeline.prepare_answer.assert_called_once_with(question="Question", retrieved_chunks=chunks)
        self.pipeline.answer_question.assert_not_called()
        self.provider.generate_response.assert_not_called()

    def test_list_documents_returns_names_and_chunk_counts(self):
        result = self.registry.execute(Intent.LIST_DOCUMENTS, "List documents")
        self.assertIn("2 uploaded document(s)", result["answer"])
        self.assertIn("1. alpha.txt (2 chunks)", result["answer"])
        self.assertIn("2. beta.txt (1 chunks)", result["answer"])
        self.assertEqual(result["retrieved_chunks"], 0)
        self.factories["GeminiService"].assert_not_called()

    def test_empty_document_list(self):
        self.store.list_documents.return_value = []
        result = self.registry.list_documents("List documents")
        self.assertIn("currently empty", result["answer"])
        self.factories["GeminiService"].assert_not_called()

    def test_prepare_list_documents_uses_fallback(self):
        prepared = self.registry.prepare_tool(Intent.LIST_DOCUMENTS, "List documents")
        self.assertIsNone(prepared["prompt"])
        self.assertIn("alpha.txt", prepared["fallback_answer"])
        self.assertEqual(
            self.registry.generate_prepared_response(prepared)["answer"],
            prepared["fallback_answer"],
        )
        self.provider.generate_response.assert_not_called()

    def test_summary_no_documents_skips_provider(self):
        self.store.list_documents.return_value = []
        prepared = self.registry.prepare_tool(Intent.DOCUMENT_SUMMARY, "Summarize")
        self.assertIsNone(prepared["prompt"])
        self.assertIn("No documents", prepared["fallback_answer"])
        self.factories["GeminiService"].assert_not_called()

    def test_ambiguous_or_unknown_document_selection(self):
        for selected_id in ["NONE", "not-found"]:
            with self.subTest(selected_id=selected_id):
                self.provider.generate_response.return_value = selected_id
                prepared = self.registry.prepare_document_summary("Summarize")
                self.assertIsNone(prepared["prompt"])
                self.assertIn("Which document", prepared["fallback_answer"])
                self.assertIn("alpha.txt", prepared["fallback_answer"])
                self.assertIn("beta.txt", prepared["fallback_answer"])
        self.store.get_document_chunks.assert_not_called()

    def test_selected_document_without_content(self):
        self.provider.generate_response.return_value = "doc-a"
        self.store.get_document_chunks.return_value = []
        prepared = self.registry.prepare_document_summary("Summarize alpha.txt")
        self.assertIsNone(prepared["prompt"])
        self.assertIn("no stored content", prepared["fallback_answer"])
        self.store.get_document_chunks.assert_called_once_with("doc-a")

    def test_oversized_document_summary_returns_fallback(self):
        self.provider.generate_response.return_value = "doc-a"
        self.store.get_document_chunks.return_value = [{"text": "x" * 60001}]
        prepared = self.registry.prepare_document_summary("Summarize alpha.txt")
        self.assertIsNone(prepared["prompt"])
        self.assertIn("too large", prepared["fallback_answer"])

    def test_summary_prepares_only_selected_document_context(self):
        self.provider.generate_response.return_value = " doc-a "
        prepared = self.registry.prepare_document_summary("Summarize alpha.txt")
        self.store.get_document_chunks.assert_called_once_with("doc-a")
        self.assertIn("DOCUMENT NAME:\nalpha.txt", prepared["prompt"])
        self.assertIn("First part\n\nSecond part", prepared["prompt"])
        self.assertNotIn("beta.txt", prepared["prompt"])
        self.assertEqual(prepared["retrieved_chunks"], 2)
        self.provider.generate_response.assert_called_once()

    def test_document_summary_execute_selects_then_generates(self):
        self.provider.generate_response.side_effect = ["doc-a", "Summary of alpha"]
        result = self.registry.execute(Intent.DOCUMENT_SUMMARY, "Summarize alpha.txt")
        self.assertEqual(result["answer"], "Summary of alpha")
        self.assertEqual(result["retrieved_chunks"], 2)
        self.assertEqual(self.provider.generate_response.call_count, 2)

    def test_generate_prepared_response_preserves_sources(self):
        sources = [{"citation_id": "S1"}]
        prepared = self.registry.prepare_response(prompt="Prompt", sources=sources, retrieved_chunks=1)
        result = self.registry.generate_prepared_response(prepared)
        self.assertEqual(result, {"answer": "AI answer", "sources": sources, "retrieved_chunks": 1})

    def test_stream_fallback_never_initializes_gemini(self):
        prepared = self.registry.prepare_response(fallback_answer="Local response")
        self.assertEqual(list(self.registry.stream_prepared_response(prepared)), ["Local response"])
        self.factories["GeminiService"].assert_not_called()

    def test_stream_prompt_yields_parts_and_closes_on_stop(self):
        closed = []
        def fake_stream():
            try:
                yield "First "
                yield "second"
            finally:
                closed.append(True)
        self.provider.stream_response.side_effect = lambda prompt: fake_stream()
        prepared = self.registry.prepare_response(prompt="Prompt")
        self.assertEqual("".join(self.registry.stream_prepared_response(prepared)), "First second")
        stream = self.registry.stream_prepared_response(prepared)
        self.assertEqual(next(stream), "First ")
        stream.close()
        self.assertEqual(closed, [True, True])
        self.provider.generate_response.assert_not_called()
