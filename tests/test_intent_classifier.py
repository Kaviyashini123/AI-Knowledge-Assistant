"""Test intent routing contracts using simulated Gemini responses."""

import json
import unittest
from unittest.mock import Mock, patch

from backend.app.agents import intent_classifier as module


class IntentClassifierTests(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.classifier = module.IntentClassifier(gemini_service=self.provider)

    def answer(self, intent):
        self.provider.generate_response.return_value = json.dumps({"intent": intent})

    def test_fast_path_skips_gemini_initialization(self):
        with patch.object(module, "GeminiService") as factory:
            classifier = module.IntentClassifier()
            self.assertEqual(classifier.classify("Hello!"), module.Intent.GENERAL_CHAT)
            self.assertIsNone(classifier.gemini_service)
            factory.assert_not_called()

    def test_fast_path_does_not_call_injected_provider(self):
        self.assertEqual(self.classifier.classify("Thanks!"), module.Intent.GENERAL_CHAT)
        self.provider.generate_response.assert_not_called()

    def test_blank_message_rejected(self):
        with self.assertRaisesRegex(ValueError, "Message cannot be empty"):
            self.classifier.classify("  \n ")
        self.provider.generate_response.assert_not_called()

    def test_parses_all_supported_intents(self):
        examples = [
            ("Write a birthday message", module.Intent.GENERAL_CHAT),
            ("What is machine learning?", module.Intent.KNOWLEDGE_QUERY),
            ("What does my uploaded document say?", module.Intent.DOCUMENT_QA),
            ("Summarize my PDF", module.Intent.DOCUMENT_SUMMARY),
            ("List my uploaded files", module.Intent.LIST_DOCUMENTS),
        ]
        for message, expected in examples:
            with self.subTest(intent=expected.value):
                self.answer(expected.value)
                self.assertEqual(self.classifier.classify(message), expected)

    def test_greeting_with_document_question_uses_provider(self):
        self.answer("document_qa")
        self.assertEqual(
            self.classifier.classify("Hello, explain what my report says."),
            module.Intent.DOCUMENT_QA,
        )
        self.provider.generate_response.assert_called_once()

    def test_fenced_json_is_accepted(self):
        for fence in ["```json", "```"]:
            self.provider.generate_response.return_value = (
                fence + '\n{"intent":"document_summary"}\n```'
            )
            self.assertEqual(
                self.classifier.classify("Summarize my file"), module.Intent.DOCUMENT_SUMMARY
            )

    def test_invalid_json_and_unknown_categories_fall_back_to_document_qa(self):
        for response in [
            "Not JSON", "{}", "[]", "null", '{"intent":"unknown"}',
            '{"intent":42}', '{"intent":null}',
        ]:
            with self.subTest(response=response):
                self.provider.generate_response.return_value = response
                self.assertEqual(
                    self.classifier.classify("A technical question"), module.Intent.DOCUMENT_QA
                )

    def test_prompt_serializes_user_message_as_json(self):
        message = 'Explain "AI"\nவணக்கம்'
        self.answer("knowledge_query")
        self.classifier.classify(message)
        prompt = self.provider.generate_response.call_args.args[0]
        encoded = prompt.split("USER MESSAGE:\n", 1)[1].strip()
        self.assertEqual(json.loads(encoded), message)

    def test_noncasual_request_initializes_provider_once(self):
        self.answer("knowledge_query")
        with patch.object(module, "GeminiService", return_value=self.provider) as factory:
            classifier = module.IntentClassifier()
            self.assertEqual(classifier.classify("What is AI?"), module.Intent.KNOWLEDGE_QUERY)
            self.assertEqual(classifier.classify("What is Python?"), module.Intent.KNOWLEDGE_QUERY)
            factory.assert_called_once_with()
            self.assertEqual(self.provider.generate_response.call_count, 2)

    def test_provider_error_propagates_for_api_error_handling(self):
        self.provider.generate_response.side_effect = RuntimeError("Provider outage")
        with self.assertRaisesRegex(RuntimeError, "Provider outage"):
            self.classifier.classify("Explain machine learning")
