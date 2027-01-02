"""Test evidence response validation, citation filtering and error handling."""

import json
import unittest
from unittest.mock import Mock, patch

from backend.app.agents import evidence_evaluator as module


class EvidenceEvaluatorTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.evaluator = module.EvidenceEvaluator(gemini_service=self.provider)
        self.chunks = [
            {"text": "Learning uses labeled data.", "metadata": {"source": "ml.txt"}},
            {"text": "Classification predicts categories.", "metadata": {"source": "tasks.txt"}},
        ]

    def respond(self, status, supporting_chunks, reason="Test assessment"):
        self.provider.generate_response.return_value = json.dumps({
            "status": status,
            "supporting_chunks": supporting_chunks,
            "reason": reason,
        })
        return self.evaluator.evaluate("Explain supervised learning.", self.chunks)

    def test_empty_question_rejected(self):
        with self.assertRaisesRegex(ValueError, "Question cannot be empty"):
            self.evaluator.evaluate("   ", self.chunks)
        self.provider.generate_response.assert_not_called()

    def test_no_chunks_short_circuits_model_generation(self):
        result = self.evaluator.evaluate("What is AI?", [])
        self.assertEqual(result["status"], "insufficient")
        self.assertEqual(result["supporting_chunks"], [])
        self.provider.generate_response.assert_not_called()

    def test_sufficient_response_with_valid_citation(self):
        result = self.respond("sufficient", ["S1"])
        self.assertEqual(result, {
            "status": "sufficient", "reason": "Test assessment", "supporting_chunks": ["S1"]
        })

    def test_partial_response_with_valid_citation(self):
        result = self.respond("partial", ["S2"])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["supporting_chunks"], ["S2"])

    def test_insufficient_response(self):
        result = self.respond("insufficient", [])
        self.assertEqual(result["status"], "insufficient")
        self.assertEqual(result["supporting_chunks"], [])

    def test_invalid_citations_and_duplicates_are_removed(self):
        result = self.respond(
            "sufficient", ["S2", "S99", 12, None, {"id": "S1"}, "S1", "S2", "s1"]
        )
        self.assertEqual(result["status"], "sufficient")
        self.assertEqual(result["supporting_chunks"], ["S2", "S1"])

    def test_sufficient_without_valid_citation_downgraded(self):
        for citations in [[], ["S99"], [1, None]]:
            with self.subTest(citations=citations):
                result = self.respond("sufficient", citations)
                self.assertEqual(result["status"], "insufficient")
                self.assertEqual(result["supporting_chunks"], [])
                self.assertIn("No valid supporting citations", result["reason"])

    def test_missing_supporting_chunks_downgrades_sufficient(self):
        self.provider.generate_response.return_value = '{"status":"sufficient"}'
        result = self.evaluator.evaluate("Question", self.chunks)
        self.assertEqual(result["status"], "insufficient")

    def test_fenced_json_response(self):
        self.provider.generate_response.return_value = (
            '```json\n{"status":"partial","supporting_chunks":["S1"],"reason":"Missing detail"}\n```'
        )
        result = self.evaluator.evaluate("Question", self.chunks)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["reason"], "Missing detail")

    def test_invalid_outputs_return_unknown_evidence(self):
        for response in [
            "bad json", "{}", "null", "[]", '{"status":"unexpected"}',
            '{"status":"sufficient","supporting_chunks":"S1"}',
            '{"status":"partial","supporting_chunks":null}',
        ]:
            with self.subTest(response=response):
                self.provider.generate_response.return_value = response
                result = self.evaluator.evaluate("Question", self.chunks)
                self.assertEqual(result["status"], "unknown")
                self.assertEqual(result["supporting_chunks"], [])

    def test_prompt_contains_serialized_question_and_evidence(self):
        question = 'Explain "labels"'
        self.provider.generate_response.return_value = '{"status":"insufficient"}'
        self.evaluator.evaluate(question, self.chunks)
        prompt = self.provider.generate_response.call_args.args[0]
        body = prompt.split("QUESTION:\n", 1)[1]
        question_json, evidence_json = body.split("\n\nDOCUMENT EVIDENCE:\n", 1)
        self.assertEqual(json.loads(question_json), question)
        self.assertEqual(json.loads(evidence_json), [
            {"citation_id": "S1", "document_name": "ml.txt", "content": "Learning uses labeled data."},
            {"citation_id": "S2", "document_name": "tasks.txt", "content": "Classification predicts categories."},
        ])

    def test_default_constructor_uses_provider_factory(self):
        with patch.object(module, "GeminiService", return_value=self.provider) as factory:
            evaluator = module.EvidenceEvaluator()
            self.assertIs(evaluator.gemini_service, self.provider)
            factory.assert_called_once_with()

    def test_provider_error_propagates(self):
        self.provider.generate_response.side_effect = RuntimeError("Provider unavailable")
        with self.assertRaisesRegex(RuntimeError, "Provider unavailable"):
            self.evaluator.evaluate("Question", self.chunks)
