"""Test the local fast path without an AI provider."""

import unittest

from backend.app.agents.fast_intent import (
    SIMPLE_CASUAL_MESSAGES,
    is_simple_casual_message,
    normalize_message,
)


class FastIntentTests(unittest.TestCase):
    def test_normalize_case_whitespace_and_trailing_punctuation(self):
        self.assertEqual(normalize_message("  HeLLo  THERE!!! "), "hello there")
        self.assertEqual(normalize_message("Good\n\t morning?!"), "good morning")

    def test_all_supported_casual_messages(self):
        for message in SIMPLE_CASUAL_MESSAGES:
            with self.subTest(message=message):
                self.assertTrue(is_simple_casual_message(message))
                self.assertTrue(is_simple_casual_message(message.upper() + "!?"))

    def test_common_casual_variants(self):
        for message in [" Hi! ", "Hello...", "Thanks a lot,", "How are you?", "Good Night"]:
            with self.subTest(message=message):
                self.assertTrue(is_simple_casual_message(message))

    def test_factual_questions_do_not_use_fast_path(self):
        for message in [
            "What is AI?", "How does Python work?", "What are its types?",
            "Explain deep learning.", "What is the capital of Japan?",
        ]:
            with self.subTest(message=message):
                self.assertFalse(is_simple_casual_message(message))

    def test_greeting_with_real_request_is_not_casual(self):
        for message in [
            "Hello, summarize my document", "Hey, list my uploaded documents",
            "Hi! What is machine learning?", "Thanks, can you explain it?",
            "Good morning, tell me about AI", "hi there is a document",
        ]:
            with self.subTest(message=message):
                self.assertFalse(is_simple_casual_message(message))

    def test_empty_and_noncasual_messages_rejected(self):
        for message in ["", " \t\n ", "!!!", "high", "hello-world", "hello how are you"]:
            with self.subTest(message=message):
                self.assertFalse(is_simple_casual_message(message))
