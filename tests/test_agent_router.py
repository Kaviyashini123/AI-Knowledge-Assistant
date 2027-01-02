"""Test routing and end-to-end response metadata using real registry logic."""

import unittest
from unittest.mock import Mock, patch
from uuid import UUID

from backend.app.agents import agent_router as module
from backend.app.agents import tool_registry as registry_module
from backend.app.agents.intent_classifier import Intent


def collect(generator):
    events = []
    try:
        while True:
            try:
                events.append(next(generator))
            except StopIteration as completed:
                return events, completed.value
    finally:
        generator.close()


class AgentRouterTests(unittest.TestCase):
    def setUp(self):
        self.classifier = Mock()
        self.adaptive = Mock()
        self.registry = registry_module.ToolRegistry()
        self.provider = Mock()
        self.store = Mock()
        self.store.list_documents.return_value = [
            {"document_id": "doc-a", "document_name": "notes.txt", "total_chunks": 2},
        ]
        self.store.get_document_chunks.return_value = [{"text": "Important evidence"}]
        self.provider.generate_response.return_value = "Generated response"
        self.provider.stream_response.side_effect = lambda prompt: (
            text for text in ["Generated ", "response"]
        )
        for name, value in [("GeminiService", self.provider), ("VectorStore", self.store)]:
            patcher = patch.object(registry_module, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.router = module.AgentRouter(self.classifier, self.registry, self.adaptive)

    def configure_adaptive(self, status, *, retry_count=0, sources=None):
        if sources is None:
            sources = ([{
                "citation_id": "S1", "document_id": "doc-a", "document_name": "notes.txt",
                "chunk_index": 0, "distance": 0.234567,
            }] if status in {"sufficient", "partial"} else [])
        metadata = {
            "initial_evidence_status": status, "final_evidence_status": status,
            "retry_count": retry_count,
        }
        prepared = {
            "prompt": "Grounded prompt" if status in {"sufficient", "partial"} else None,
            "fallback_answer": "No sufficient document evidence",
            "sources": sources,
            "retrieved_chunks": len(sources),
            "prefix": "Partial document evidence:\n\n" if status == "partial" else "",
            "retrieval_metadata": metadata,
        }
        def prepare(**kwargs):
            yield {"stage": "retrieval", "message": "Retrieving"}
            yield {"stage": "evidence_ready", "message": status}
            return prepared
        self.adaptive.prepare_evidence.side_effect = prepare
        return prepared

    def test_blank_request_rejected_standalone_and_streaming(self):
        for handler in [self.router.run, lambda message: list(self.router.stream(message))]:
            with self.assertRaises(ValueError):
                handler("  \n ")
        self.classifier.classify.assert_not_called()

    def test_general_chat_routes_directly_without_retrieval(self):
        self.classifier.classify.return_value = Intent.GENERAL_CHAT
        result = self.router.run("  Hello  ")
        self.classifier.classify.assert_called_once_with("Hello")
        self.provider.generate_response.assert_called_once_with("Hello")
        self.adaptive.prepare_evidence.assert_not_called()
        self.assertEqual(result["answer"], "Generated response")
        self.assertEqual(result["sources"], [])
        meta = result["agent_metadata"]
        self.assertEqual(meta["intent"], "general_chat")
        self.assertEqual(meta["tool_used"], "general_chat")
        self.assertEqual(meta["routing_reason"], "intent_based_routing")
        self.assertEqual(meta["status"], "success")
        self.assertIsNone(meta["retrieval_metadata"])
        self.assertIsNone(meta["best_distance"])
        self.assertGreaterEqual(meta["execution_time_ms"], 0)
        self.assertEqual(UUID(meta["request_id"]).hex, meta["request_id"])

    def test_knowledge_query_sufficient_evidence_uses_adaptive_rag(self):
        self.classifier.classify.return_value = Intent.KNOWLEDGE_QUERY
        self.configure_adaptive("sufficient")
        result = self.router.run("What is AI?")
        meta = result["agent_metadata"]
        self.adaptive.prepare_evidence.assert_called_once_with(
            question="What is AI?", allow_empty_recovery=False
        )
        self.provider.generate_response.assert_called_once_with("Grounded prompt")
        self.assertEqual(meta["tool_used"], "adaptive_rag")
        self.assertEqual(meta["routing_reason"], "document_evidence_sufficient")
        self.assertEqual(meta["best_distance"], 0.2346)
        self.assertEqual(result["retrieved_chunks"], 1)
        self.assertEqual(result["sources"][0]["citation_id"], "S1")

    def test_explicit_document_question_allows_empty_recovery(self):
        self.classifier.classify.return_value = Intent.DOCUMENT_QA
        self.configure_adaptive("sufficient")
        self.router.run("According to my file, what is AI?")
        self.adaptive.prepare_evidence.assert_called_once_with(
            question="According to my file, what is AI?", allow_empty_recovery=True,
        )

    def test_recovery_does_not_report_misleading_initial_best_distance(self):
        self.classifier.classify.return_value = Intent.DOCUMENT_QA
        self.configure_adaptive("sufficient", retry_count=1)
        result = self.router.run("Question")
        self.assertIsNone(result["agent_metadata"]["best_distance"])

    def test_partial_evidence_keeps_grounded_answer_and_prefix(self):
        self.classifier.classify.return_value = Intent.KNOWLEDGE_QUERY
        prepared = self.configure_adaptive("partial")
        result = self.router.run("Question")
        self.assertEqual(result["agent_metadata"]["routing_reason"], "document_evidence_partial")
        self.assertEqual(result["answer"], prepared["prefix"] + "Generated response")
        self.provider.generate_response.assert_called_once_with("Grounded prompt")

    def test_insufficient_knowledge_query_uses_general_fallback(self):
        self.classifier.classify.return_value = Intent.KNOWLEDGE_QUERY
        self.configure_adaptive("insufficient")
        result = self.router.run("What is Python?")
        self.assertEqual(result["answer"], self.router.GENERAL_FALLBACK_PREFIX + "Generated response")
        self.assertEqual(result["sources"], [])
        meta = result["agent_metadata"]
        self.assertEqual(meta["intent"], "knowledge_query")
        self.assertEqual(meta["tool_used"], "general_chat")
        self.assertEqual(meta["routing_reason"], "insufficient_document_evidence_fallback")
        self.assertEqual(meta["retrieval_metadata"]["final_evidence_status"], "insufficient")
        self.provider.generate_response.assert_called_once_with("What is Python?")

    def test_explicit_document_question_never_falls_back_to_general_knowledge(self):
        self.classifier.classify.return_value = Intent.DOCUMENT_QA
        self.configure_adaptive("insufficient")
        result = self.router.run("According to my files, what is Python?")
        self.assertEqual(result["answer"], "No sufficient document evidence")
        self.assertEqual(result["agent_metadata"]["tool_used"], "adaptive_rag")
        self.assertEqual(result["agent_metadata"]["routing_reason"], "document_evidence_insufficient")
        self.provider.generate_response.assert_not_called()

    def test_unknown_evidence_does_not_trigger_general_fallback(self):
        self.classifier.classify.return_value = Intent.KNOWLEDGE_QUERY
        self.configure_adaptive("unknown")
        result = self.router.run("Question")
        self.assertEqual(result["agent_metadata"]["routing_reason"], "document_evidence_unknown")
        self.assertEqual(result["answer"], "No sufficient document evidence")
        self.provider.generate_response.assert_not_called()

    def test_list_documents_uses_local_tool(self):
        self.classifier.classify.return_value = Intent.LIST_DOCUMENTS
        result = self.router.run("List my files")
        self.assertIn("notes.txt", result["answer"])
        self.assertEqual(result["agent_metadata"]["tool_used"], "list_documents")
        self.provider.generate_response.assert_not_called()
        self.adaptive.prepare_evidence.assert_not_called()

    def test_summary_uses_summary_tool_and_metadata(self):
        self.classifier.classify.return_value = Intent.DOCUMENT_SUMMARY
        self.provider.generate_response.side_effect = ["doc-a", "Summary of notes"]
        result = self.router.run("Summarize notes.txt")
        self.assertEqual(result["answer"], "Summary of notes")
        self.assertEqual(result["retrieved_chunks"], 1)
        self.assertEqual(result["agent_metadata"]["tool_used"], "document_summary")
        self.assertEqual(self.provider.generate_response.call_count, 2)

    def test_streaming_sufficient_answer_matches_emitted_deltas(self):
        self.classifier.classify.return_value = Intent.DOCUMENT_QA
        self.configure_adaptive("sufficient")
        events, result = collect(self.router.stream("Question", request_id="req-test"))
        stages = [e["data"]["stage"] for e in events if e["type"] == "status"]
        self.assertEqual(stages, [
            "intent_classification", "routing", "retrieval", "evidence_ready", "generation"
        ])
        text = "".join(e["data"]["text"] for e in events if e["type"] == "delta")
        self.assertEqual(text, result["answer"])
        self.assertEqual(result["agent_metadata"]["request_id"], "req-test")
        self.assertEqual(result["agent_metadata"]["tool_used"], "adaptive_rag")
        self.assertEqual(result["sources"][0]["citation_id"], "S1")
        self.provider.generate_response.assert_not_called()

    def test_streaming_fallback_has_status_and_prefix(self):
        self.classifier.classify.return_value = Intent.KNOWLEDGE_QUERY
        self.configure_adaptive("insufficient")
        events, result = collect(self.router.stream("Question"))
        self.assertIn("general_fallback", [
            e["data"]["stage"] for e in events if e["type"] == "status"
        ])
        deltas = [e["data"]["text"] for e in events if e["type"] == "delta"]
        self.assertEqual(deltas[0], self.router.GENERAL_FALLBACK_PREFIX)
        self.assertEqual(result["answer"], "".join(deltas))
        self.assertEqual(result["agent_metadata"]["tool_used"], "general_chat")
        self.provider.stream_response.assert_called_once_with("Question")

    def test_streaming_local_list_has_response_ready_without_gemini(self):
        self.classifier.classify.return_value = Intent.LIST_DOCUMENTS
        events, result = collect(self.router.stream("List files"))
        stages = [e["data"]["stage"] for e in events if e["type"] == "status"]
        self.assertIn("response_ready", stages)
        self.assertNotIn("generation", stages)
        self.assertIn("notes.txt", result["answer"])
        self.provider.stream_response.assert_not_called()

    def test_closing_router_stream_closes_active_provider_stream(self):
        self.classifier.classify.return_value = Intent.GENERAL_CHAT
        closed = []
        def fake_stream():
            try:
                yield "First "
                yield "second"
            finally:
                closed.append(True)
        self.provider.stream_response.side_effect = lambda prompt: fake_stream()
        stream = self.router.stream("Hello")
        try:
            for event in stream:
                if event["type"] == "delta":
                    self.assertEqual(event["data"]["text"], "First ")
                    break
        finally:
            stream.close()
        self.assertEqual(closed, [True])

    def test_provider_error_is_propagated_in_standard_and_streaming_routes(self):
        self.classifier.classify.return_value = Intent.GENERAL_CHAT
        self.provider.generate_response.side_effect = RuntimeError("Generation failed")
        self.provider.stream_response.side_effect = RuntimeError("Stream failed")
        with self.assertLogs(module.logger, level="ERROR"):
            with self.assertRaisesRegex(RuntimeError, "Generation failed"):
                self.router.run("Hello")
        with self.assertLogs(module.logger, level="ERROR"):
            with self.assertRaisesRegex(RuntimeError, "Stream failed"):
                collect(self.router.stream("Hello"))

    def test_default_dependencies_initialized_without_running_provider(self):
        with patch.object(module, "IntentClassifier", return_value=self.classifier) as classifier:
            with patch.object(module, "ToolRegistry", return_value=self.registry) as registry:
                router = module.AgentRouter()
                self.assertIs(router.intent_classifier, self.classifier)
                self.assertIs(router.tool_registry, self.registry)
                self.assertIsNone(router.adaptive_rag)
                classifier.assert_called_once_with()
                registry.assert_called_once_with()
