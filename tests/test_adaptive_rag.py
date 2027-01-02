"""Test adaptive retrieval with real prompt preparation and mocked dependencies."""

import unittest
from unittest.mock import Mock, patch

from backend.app.agents.adaptive_rag import AdaptiveRAG
from backend.app.rag import rag_pipeline as rag_module


def chunk(text, document="a", index=0, distance=0.2):
    return {
        "text": text, "distance": distance,
        "metadata": {"document_id": document, "source": document + ".txt", "chunk_index": index},
    }


def evaluation(status, citations=None, reason="Evidence assessment"):
    return {"status": status, "reason": reason, "supporting_chunks": citations or []}


def consume(generator):
    events = []
    try:
        while True:
            try:
                events.append(next(generator))
            except StopIteration as completed:
                return events, completed.value
    finally:
        generator.close()


class AdaptiveRAGTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.store = Mock()
        self.store.count.return_value = 10
        for name, value in [
            ("GeminiService", self.provider), ("VectorStore", self.store), ("EmbeddingService", Mock())
        ]:
            patcher = patch.object(rag_module, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.rag = rag_module.RAGPipeline()
        self.a = chunk("Definition", "a", 0)
        self.b = chunk("Example", "a", 1, 0.25)
        self.c = chunk("More details", "b", 0, 0.3)
        self.rag.retrieve = Mock(return_value=[self.a])
        self.rag.retrieve_batch = Mock()
        self.evaluator = Mock()
        self.evaluator.evaluate.return_value = evaluation("sufficient", ["S1"])
        self.planner = Mock()
        self.planner.plan.return_value = {"strategy": "none", "queries": [], "reason": "No plan"}
        self.provider.generate_response.return_value = "Document answer [S1]."
        self.agent = AdaptiveRAG(self.rag, self.evaluator, self.planner)

    def set_plan(self, strategy, queries):
        self.planner.plan.return_value = {
            "strategy": strategy, "queries": queries, "reason": "Recovery test"
        }

    def test_blank_question_rejected(self):
        with self.assertRaisesRegex(ValueError, "Question cannot be empty"):
            self.agent.prepare(" \n ")
        self.rag.retrieve.assert_not_called()

    def test_merge_removes_duplicate_document_chunk_keys(self):
        replacement = chunk("Different text", "a", 0, 0.1)
        self.assertEqual(
            self.agent.merge_chunks([self.a], [replacement, self.b, self.c, self.b]),
            [self.a, self.b, self.c],
        )

    def test_sufficient_evidence_no_recovery_and_progress(self):
        events, prepared = consume(self.agent.prepare_evidence(" Question "))
        self.assertEqual(
            [event["stage"] for event in events],
            ["retrieval", "evidence_evaluation", "evidence_ready"],
        )
        self.rag.retrieve.assert_called_once_with("Question")
        self.planner.plan.assert_not_called()
        self.rag.retrieve_batch.assert_not_called()
        meta = prepared["retrieval_metadata"]
        self.assertEqual(meta["initial_evidence_status"], "sufficient")
        self.assertEqual(meta["final_evidence_status"], "sufficient")
        self.assertEqual(meta["retry_count"], 0)
        self.assertEqual(prepared["prefix"], "")
        self.assertEqual(prepared["sources"][0]["citation_id"], "S1")
        self.provider.generate_response.assert_not_called()

    def test_query_rewriting_recovers_additional_evidence(self):
        self.rag.retrieve.side_effect = [[self.a], [self.a, self.b]]
        self.evaluator.evaluate.side_effect = [
            evaluation("insufficient", reason="Initial gap"), evaluation("sufficient", ["S1", "S2"])
        ]
        self.set_plan("query_rewriting", ["Alternate search"])
        events, prepared = consume(self.agent.prepare_evidence("Question"))
        self.assertIn("query_rewriting", [e["stage"] for e in events])
        self.assertIn("evidence_reassessment", [e["stage"] for e in events])
        self.planner.plan.assert_called_once_with(question="Question", evidence_reason="Initial gap")
        self.assertEqual(self.rag.retrieve.call_count, 2)
        self.assertEqual(self.rag.retrieve.call_args.args, ("Alternate search",))
        self.evaluator.evaluate.assert_called_with("Question", [self.a, self.b])
        meta = prepared["retrieval_metadata"]
        self.assertEqual(meta["final_evidence_status"], "sufficient")
        self.assertEqual(meta["initial_retrieved_chunks"], 1)
        self.assertEqual(meta["final_retrieved_chunks"], 2)
        self.assertEqual(meta["recovery_strategy"], "query_rewriting")
        self.assertEqual(meta["rewritten_query"], "Alternate search")
        self.assertEqual(meta["retry_count"], 1)
        self.assertEqual(meta["additional_searches"], 1)
        self.assertEqual(len(prepared["sources"]), 2)

    def test_query_decomposition_batches_and_deduplicates(self):
        self.evaluator.evaluate.side_effect = [
            evaluation("partial", ["S1"]), evaluation("sufficient", ["S1", "S3"])
        ]
        queries = ["Definition", "Missing example"]
        self.set_plan("query_decomposition", queries)
        self.rag.retrieve_batch.return_value = [[self.a, self.b], [self.b, self.c]]
        events, prepared = consume(self.agent.prepare_evidence("Question"))
        self.rag.retrieve_batch.assert_called_once_with(queries)
        self.evaluator.evaluate.assert_called_with("Question", [self.a, self.b, self.c])
        self.assertIn("query_decomposition", [e["stage"] for e in events])
        meta = prepared["retrieval_metadata"]
        self.assertEqual(meta["additional_searches"], 2)
        self.assertEqual(meta["retry_count"], 1)
        self.assertEqual(meta["subqueries"], queries)
        self.assertEqual(meta["recovery_strategy"], "query_decomposition")
        self.assertEqual(meta["final_retrieved_chunks"], 3)
        self.assertEqual(meta["final_evidence_status"], "sufficient")

    def test_recovery_that_only_returns_duplicates_skips_reassessment(self):
        self.evaluator.evaluate.return_value = evaluation("partial", ["S1"])
        self.rag.retrieve.side_effect = [[self.a], [self.a]]
        self.set_plan("query_rewriting", ["Rewrite"])
        prepared = self.agent.prepare("Question")
        self.evaluator.evaluate.assert_called_once()
        self.assertEqual(prepared["retrieval_metadata"]["retry_count"], 1)
        self.assertEqual(prepared["retrieval_metadata"]["final_retrieved_chunks"], 1)
        self.assertEqual(prepared["prefix"], self.agent.PARTIAL_PREFIX)

    def test_worse_reassessment_retains_original_evidence(self):
        self.evaluator.evaluate.side_effect = [
            evaluation("partial", ["S1"]), evaluation("insufficient")
        ]
        self.rag.retrieve.side_effect = [[self.a], [self.b]]
        self.set_plan("query_rewriting", ["Rewrite"])
        prepared = self.agent.prepare("Question")
        meta = prepared["retrieval_metadata"]
        self.assertEqual(meta["final_evidence_status"], "partial")
        self.assertEqual(meta["final_retrieved_chunks"], 1)
        self.assertEqual([s["chunk_index"] for s in prepared["sources"]], [0])

    def test_equal_reassessment_keeps_expanded_evidence(self):
        self.evaluator.evaluate.side_effect = [
            evaluation("partial", ["S1"]), evaluation("partial", ["S1", "S2"])
        ]
        self.rag.retrieve.side_effect = [[self.a], [self.b]]
        self.set_plan("query_rewriting", ["Rewrite"])
        prepared = self.agent.prepare("Question")
        self.assertEqual(prepared["retrieval_metadata"]["final_retrieved_chunks"], 2)
        self.assertEqual(prepared["retrieval_metadata"]["supporting_chunks"], ["S1", "S2"])
        self.assertEqual(prepared["prefix"], self.agent.PARTIAL_PREFIX)

    def test_empty_initial_retrieval_without_recovery_permission(self):
        self.rag.retrieve.return_value = []
        self.evaluator.evaluate.return_value = evaluation("insufficient")
        prepared = self.agent.prepare("Question", allow_empty_recovery=False)
        self.planner.plan.assert_not_called()
        self.assertIsNone(prepared["prompt"])
        self.assertEqual(prepared["fallback_answer"], self.agent.INSUFFICIENT_ANSWER)

    def test_empty_initial_retrieval_with_permission_can_recover(self):
        self.rag.retrieve.side_effect = [[], [self.b]]
        self.evaluator.evaluate.side_effect = [
            evaluation("insufficient"), evaluation("sufficient", ["S1"])
        ]
        self.set_plan("query_rewriting", ["Narrowed query"])
        prepared = self.agent.prepare("Question", allow_empty_recovery=True)
        self.assertEqual(prepared["retrieval_metadata"]["initial_retrieved_chunks"], 0)
        self.assertEqual(prepared["retrieval_metadata"]["final_evidence_status"], "sufficient")
        self.assertEqual(prepared["retrieved_chunks"], 1)

    def test_empty_database_skips_recovery(self):
        self.rag.retrieve.return_value = []
        self.store.count.return_value = 0
        self.evaluator.evaluate.return_value = evaluation("insufficient")
        prepared = self.agent.prepare("Question")
        self.planner.plan.assert_not_called()
        self.assertEqual(prepared["retrieval_metadata"]["recovery_strategy"], "none")
        self.assertEqual(prepared["sources"], [])

    def test_unknown_evidence_does_not_generate_unsupported_answer(self):
        self.evaluator.evaluate.return_value = evaluation("unknown")
        result = self.agent.run("Question")
        self.planner.plan.assert_not_called()
        self.provider.generate_response.assert_not_called()
        self.assertEqual(result["retrieval_metadata"]["final_evidence_status"], "unknown")
        self.assertEqual(result["answer"], self.agent.INSUFFICIENT_ANSWER)
        self.assertEqual(result["sources"], [])

    def test_no_valid_recovery_plan_stays_insufficient(self):
        self.evaluator.evaluate.return_value = evaluation("insufficient")
        result = self.agent.run("Question")
        self.planner.plan.assert_called_once()
        self.assertEqual(result["retrieval_metadata"]["retry_count"], 0)
        self.assertEqual(result["retrieval_metadata"]["additional_searches"], 0)
        self.assertEqual(result["answer"], self.agent.INSUFFICIENT_ANSWER)
        self.provider.generate_response.assert_not_called()

    def test_partial_answer_prefix_consistent_in_both_generation_modes(self):
        self.evaluator.evaluate.return_value = evaluation("partial", ["S1"])
        prepared = self.agent.prepare("Question")
        result = self.agent.generate_prepared_answer(prepared)
        expected = self.agent.PARTIAL_PREFIX + "Document answer [S1]."
        self.assertEqual(result["answer"], expected)
        self.provider.stream_response.return_value = (part for part in ["Document ", "answer [S1]."])
        self.assertEqual("".join(self.agent.stream_prepared_answer(prepared)), expected)
        self.assertEqual(result["retrieval_metadata"]["final_evidence_status"], "partial")

    def test_sufficient_run_generates_grounded_answer(self):
        result = self.agent.run("Question")
        self.assertEqual(result["answer"], "Document answer [S1].")
        self.assertEqual(result["sources"][0]["document_id"], "a")
        self.provider.generate_response.assert_called_once()

    def test_insufficient_stream_returns_fallback_without_provider(self):
        self.evaluator.evaluate.return_value = evaluation("insufficient")
        prepared = self.agent.prepare("Question")
        self.assertEqual(list(self.agent.stream_prepared_answer(prepared)), [self.agent.INSUFFICIENT_ANSWER])
        self.provider.stream_response.assert_not_called()
