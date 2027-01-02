"""Validate SDK configuration and generation contracts without a real API key."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from backend.app.services import gemini_service as module


class GeminiClientConfigurationTests(unittest.TestCase):
    def test_client_is_reused_and_configured_for_bounded_sdk_retries(self):
        module.get_gemini_client.cache_clear()
        self.addCleanup(module.get_gemini_client.cache_clear)
        with patch.object(module, "get_gemini_api_key", return_value="test-key-not-real") as key:
            with patch.object(module.genai, "Client") as factory:
                first = module.get_gemini_client()
                second = module.get_gemini_client()
                self.assertIs(first, second)
                factory.assert_called_once()
                key.assert_called_once()
                args = factory.call_args.kwargs
                self.assertEqual(args["api_key"], "test-key-not-real")
                retry = args["http_options"].retry_options
                self.assertEqual(retry.attempts, 3)
                self.assertEqual(retry.initial_delay, 1.0)
                self.assertEqual(retry.max_delay, 4.0)
                self.assertEqual(retry.exp_base, 2.0)
                self.assertEqual(retry.jitter, 0.5)
                self.assertEqual(list(retry.http_status_codes), [408, 429, 500, 502, 503, 504])
                info = module.get_gemini_client.cache_info()
                self.assertEqual((info.hits, info.misses), (1, 1))


class GeminiServiceTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        patcher = patch.object(module, "get_gemini_client", return_value=self.client)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.service = module.GeminiService()
        self.generate = self.client.models.generate_content
        self.stream = self.client.models.generate_content_stream

    def test_generate_response_passes_model_and_prompt(self):
        self.generate.return_value = SimpleNamespace(text="Answer")
        self.assertEqual(self.service.generate_response("Question"), "Answer")
        self.generate.assert_called_once_with(model=self.service.model, contents="Question")

    def test_empty_response_uses_existing_fallback(self):
        for text in [None, ""]:
            with self.subTest(text=text):
                self.generate.return_value = SimpleNamespace(text=text)
                self.assertEqual(
                    self.service.generate_response("Question"), "Gemini returned an empty response."
                )

    def test_blank_prompt_rejected_for_both_generation_modes(self):
        with self.assertRaisesRegex(ValueError, "Prompt cannot be empty"):
            self.service.generate_response(" \n ")
        with self.assertRaisesRegex(ValueError, "Prompt cannot be empty"):
            list(self.service.stream_response(" \n "))
        self.generate.assert_not_called()
        self.stream.assert_not_called()

    def test_stream_ignores_empty_chunks_and_preserves_text_order(self):
        self.stream.return_value = iter([
            SimpleNamespace(text=None), SimpleNamespace(text="First "),
            SimpleNamespace(text=""), SimpleNamespace(text="second"),
        ])
        self.assertEqual(list(self.service.stream_response("Question")), ["First ", "second"])
        self.stream.assert_called_once_with(model=self.service.model, contents="Question")
        self.generate.assert_not_called()

    def test_stream_without_text_raises_clear_error(self):
        for chunks in [[], [SimpleNamespace(text=""), SimpleNamespace(text=None)]]:
            with self.subTest(chunks=chunks):
                self.stream.return_value = iter(chunks)
                with self.assertRaisesRegex(RuntimeError, "empty streaming response"):
                    list(self.service.stream_response("Question"))

    def test_stream_closes_provider_on_complete_and_early_exit(self):
        closed = []
        def fake_stream():
            try:
                yield SimpleNamespace(text="First ")
                yield SimpleNamespace(text="second")
            finally:
                closed.append(True)
        self.stream.side_effect = lambda **kwargs: fake_stream()
        self.assertEqual("".join(self.service.stream_response("Question")), "First second")
        response = self.service.stream_response("Question")
        self.assertEqual(next(response), "First ")
        response.close()
        self.assertEqual(closed, [True, True])

    def test_midstream_provider_failure_closes_stream_and_propagates(self):
        closed = []
        def fake_stream():
            try:
                yield SimpleNamespace(text="Partial")
                raise RuntimeError("Provider interrupted")
            finally:
                closed.append(True)
        self.stream.return_value = fake_stream()
        response = self.service.stream_response("Question")
        self.assertEqual(next(response), "Partial")
        with self.assertRaisesRegex(RuntimeError, "Provider interrupted"):
            next(response)
        self.assertEqual(closed, [True])
        self.stream.assert_called_once()  # No application-level replay of emitted text.

    def test_standard_provider_failure_propagates(self):
        self.generate.side_effect = RuntimeError("Provider unavailable")
        with self.assertRaisesRegex(RuntimeError, "Provider unavailable"):
            self.service.generate_response("Question")
