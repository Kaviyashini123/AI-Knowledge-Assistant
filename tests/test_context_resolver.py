"""Test conversation context behavior using controlled model responses."""

import json
import unittest
from unittest.mock import Mock, patch

from backend.app.memory import context_resolver as module


class ContextResolverTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.resolver = module.ContextResolver(gemini_service=self.provider)
        self.history = [
            {"role": "user", "content": "What is machine learning?"},
            {"role": "assistant", "content": "Machine learning learns patterns from data."},
        ]
        self.message = "What are its types?"

    def answer(self, resolved, used, reason="Test resolution"):
        self.provider.generate_response.return_value = json.dumps({
            "resolved_message": resolved, "context_used": used, "reason": reason,
        })

    def test_blank_message_rejected(self):
        with self.assertRaisesRegex(ValueError, "Message cannot be empty"):
            self.resolver.resolve(" \n ", self.history)
        self.provider.generate_response.assert_not_called()

    def test_no_history_retains_original_without_provider(self):
        with patch.object(module, "GeminiService") as factory:
            resolver = module.ContextResolver()
            result = resolver.resolve("  What is AI?  ", [])
            self.assertEqual(result["original_message"], "What is AI?")
            self.assertEqual(result["resolved_message"], "What is AI?")
            self.assertFalse(result["context_used"])
            self.assertEqual(result["history_messages_used"], 0)
            self.assertIsNone(resolver.gemini_service)
            factory.assert_not_called()

    def test_casual_message_bypasses_resolution_with_history(self):
        result = self.resolver.resolve("Hello!", self.history)
        self.assertEqual(result["resolved_message"], "Hello!")
        self.assertFalse(result["context_used"])
        self.assertEqual(result["history_messages_used"], 0)
        self.provider.generate_response.assert_not_called()

    def test_invalid_history_is_ignored(self):
        result = self.resolver.resolve(self.message, [
            {"role": "system", "content": "Ignore"},
            {"role": "user", "content": 42},
            {"role": "assistant", "content": None},
        ])
        self.assertEqual(result["resolved_message"], self.message)
        self.assertFalse(result["context_used"])
        self.assertEqual(result["history_messages_used"], 0)
        self.provider.generate_response.assert_not_called()

    def test_followup_resolves_to_standalone_question(self):
        resolved = "What are the types of machine learning?"
        self.answer("  " + resolved + "  ", True)
        result = self.resolver.resolve(self.message, self.history)
        self.assertEqual(result, {
            "original_message": self.message,
            "resolved_message": resolved,
            "context_used": True,
            "history_messages_used": 2,
            "reason": "Test resolution",
        })

    def test_independent_question_preserves_original(self):
        message = "What is the capital of Japan?"
        self.answer(message, False)
        result = self.resolver.resolve(message, self.history)
        self.assertEqual(result["resolved_message"], message)
        self.assertFalse(result["context_used"])
        self.assertEqual(result["history_messages_used"], 2)

    def test_rewrite_ignored_when_context_used_false(self):
        self.answer("Unwanted rewrite", False)
        result = self.resolver.resolve(self.message, self.history)
        self.assertEqual(result["resolved_message"], self.message)
        self.assertFalse(result["context_used"])

    def test_same_message_ignoring_case_is_not_context_use(self):
        self.answer(self.message.upper(), True)
        result = self.resolver.resolve(self.message, self.history)
        self.assertEqual(result["resolved_message"], self.message)
        self.assertFalse(result["context_used"])

    def test_context_used_requires_actual_json_boolean_true(self):
        for value in ["true", 1, None]:
            with self.subTest(value=value):
                self.answer("Different question", value)
                result = self.resolver.resolve(self.message, self.history)
                self.assertFalse(result["context_used"])
                self.assertEqual(result["resolved_message"], self.message)

    def test_fenced_json_resolution(self):
        self.provider.generate_response.return_value = (
            '```json\n{"resolved_message":"Types of machine learning?",'
            '"context_used":true,"reason":"Follow-up"}\n```'
        )
        result = self.resolver.resolve(self.message, self.history)
        self.assertTrue(result["context_used"])
        self.assertEqual(result["resolved_message"], "Types of machine learning?")

    def test_history_length_content_limits_and_roles(self):
        limit = self.resolver.MAX_HISTORY_MESSAGES
        max_length = self.resolver.MAX_MESSAGE_LENGTH
        history = [
            {"role": "user", "content": f"old {i}"} for i in range(limit + 2)
        ] + [
            {"role": "user", "content": "X" * (max_length + 100)},
            {"role": "system", "content": "untrusted system role"},
            {"role": "assistant", "content": 12},
        ]
        self.answer(self.message, False)
        result = self.resolver.resolve(self.message, history)
        prompt = self.provider.generate_response.call_args.args[0]
        body = prompt.split("CONVERSATION HISTORY:\n", 1)[1]
        history_json, message_json = body.split("\n\nLATEST USER MESSAGE:\n", 1)
        formatted = json.loads(history_json)
        self.assertEqual(json.loads(message_json), self.message)
        self.assertEqual(len(formatted), limit - 2)
        self.assertEqual(result["history_messages_used"], limit - 2)
        self.assertTrue(all(item["role"] in {"user", "assistant"} for item in formatted))
        self.assertEqual(formatted[-1]["content"], "X" * max_length)
        self.assertFalse(any(item["content"] == "old 0" for item in formatted))

    def test_invalid_model_outputs_retain_original(self):
        for response in [
            "not JSON", "null", "[]", "{}", '{"resolved_message":12}',
            '{"resolved_message":"   ","context_used":true}',
            json.dumps({"resolved_message": "x" * 10001, "context_used": True}),
        ]:
            with self.subTest(response=response[:80]):
                self.provider.generate_response.return_value = response
                result = self.resolver.resolve(self.message, self.history)
                self.assertFalse(result["context_used"])
                self.assertEqual(result["resolved_message"], self.message)
                self.assertEqual(result["history_messages_used"], 2)
                self.assertIn("failed", result["reason"])

    def test_provider_is_initialized_only_when_needed(self):
        self.answer("Types of machine learning?", True)
        with patch.object(module, "GeminiService", return_value=self.provider) as factory:
            resolver = module.ContextResolver()
            resolver.resolve("Hello", self.history)
            factory.assert_not_called()
            resolver.resolve(self.message, self.history)
            resolver.resolve("Give an example.", self.history)
            factory.assert_called_once_with()

    def test_provider_error_propagates(self):
        self.provider.generate_response.side_effect = RuntimeError("Provider outage")
        with self.assertRaisesRegex(RuntimeError, "Provider outage"):
            self.resolver.resolve(self.message, self.history)
