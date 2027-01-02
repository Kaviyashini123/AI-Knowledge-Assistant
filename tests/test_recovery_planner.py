"""Test validated adaptive recovery plans with an offline model double."""

import json
import unittest
from unittest.mock import Mock, patch

from backend.app.agents import recovery_planner as module


class RecoveryPlannerTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.planner = module.RecoveryPlanner(gemini_service=self.provider)
        self.question = "What is supervised learning?"

    def plan(self, strategy, queries, reason="Test recovery", question=None):
        self.provider.generate_response.return_value = json.dumps({
            "strategy": strategy, "queries": queries, "reason": reason,
        })
        return self.planner.plan(question or self.question)

    def test_blank_question_rejected_without_generation(self):
        with self.assertRaisesRegex(ValueError, "Question cannot be empty"):
            self.planner.plan(" \n ")
        self.provider.generate_response.assert_not_called()

    def test_valid_rewriting(self):
        self.assertEqual(
            self.plan("query_rewriting", ["  supervised learning definition  "]),
            {
                "strategy": "query_rewriting",
                "queries": ["supervised learning definition"],
                "reason": "Test recovery",
            },
        )

    def test_valid_decomposition(self):
        queries = ["supervised learning definition", "supervised learning applications"]
        result = self.plan("query_decomposition", queries)
        self.assertEqual(result["strategy"], "query_decomposition")
        self.assertEqual(result["queries"], queries)

    def test_none_strategy_discards_queries(self):
        self.assertEqual(
            self.plan("none", ["ignored"], reason="No useful alternatives"),
            {"strategy": "none", "queries": [], "reason": "No useful alternatives"},
        )

    def test_duplicate_original_blank_and_nonstring_queries_removed(self):
        result = self.plan("query_decomposition", [
            self.question.upper(), "", " \n ", None, 42, {},
            " A ", "a", "B", "C", "D",
        ])
        self.assertEqual(result["queries"], ["A", "B", "C"])

    def test_query_limit_applied(self):
        result = self.plan("query_decomposition", ["A", "B", "C", "D", "E"])
        self.assertEqual(result["queries"], ["A", "B", "C"])
        self.assertEqual(len(result["queries"]), self.planner.MAX_QUERIES)

    def test_oversized_query_removed(self):
        result = self.plan("query_rewriting", ["x" * 10001, "valid query"])
        self.assertEqual(result["queries"], ["valid query"])

    def test_rewriting_requires_exactly_one_valid_query(self):
        for queries in [[], [self.question], ["A", "B"]]:
            with self.subTest(queries=queries):
                result = self.plan("query_rewriting", queries)
                self.assertEqual(result["strategy"], "none")
                self.assertEqual(result["queries"], [])

    def test_decomposition_requires_at_least_two_valid_queries(self):
        for queries in [[], ["A"], ["A", "a"], [self.question, "A"]]:
            with self.subTest(queries=queries):
                result = self.plan("query_decomposition", queries)
                self.assertEqual(result["strategy"], "none")
                self.assertEqual(result["queries"], [])

    def test_invalid_outputs_fall_back_safely(self):
        for response in [
            "bad json", "null", "[]", "{}", '{"strategy":"unsupported"}',
            '{"strategy":[]}', '{"strategy":"query_rewriting","queries":"query"}',
            '{"strategy":"query_rewriting","queries":null}',
        ]:
            with self.subTest(response=response):
                self.provider.generate_response.return_value = response
                result = self.planner.plan(self.question)
                self.assertEqual(result["strategy"], "none")
                self.assertEqual(result["queries"], [])

    def test_fenced_json_is_parsed(self):
        self.provider.generate_response.return_value = (
            '```json\n{"strategy":"query_rewriting","queries":["learning definition"]}\n```'
        )
        self.assertEqual(self.planner.plan(self.question)["queries"], ["learning definition"])

    def test_prompt_contains_quoted_question_and_evidence_feedback(self):
        self.provider.generate_response.return_value = '{"strategy":"none"}'
        question = 'Explain "ML".'
        feedback = 'Missing "historical details"\nand examples.'
        self.planner.plan(question, evidence_reason=feedback)
        body = self.provider.generate_response.call_args.args[0].split("ORIGINAL QUESTION:\n", 1)[1]
        question_json, feedback_json = body.split("\n\nEVIDENCE FEEDBACK:\n", 1)
        self.assertEqual(json.loads(question_json), question)
        self.assertEqual(json.loads(feedback_json), feedback)

    def test_provider_created_lazily_and_reused(self):
        self.provider.generate_response.return_value = '{"strategy":"none"}'
        with patch.object(module, "GeminiService", return_value=self.provider) as factory:
            planner = module.RecoveryPlanner()
            factory.assert_not_called()
            planner.plan(self.question)
            planner.plan("Another question")
            factory.assert_called_once_with()

    def test_provider_error_propagates(self):
        self.provider.generate_response.side_effect = RuntimeError("Service failure")
        with self.assertRaisesRegex(RuntimeError, "Service failure"):
            self.planner.plan(self.question)
