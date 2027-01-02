"""Test SSE wire-format serialization without a running HTTP server."""

import json
import unittest

from backend.app.streaming import events as module


def decode(frame):
    if not frame.endswith("\n\n"):
        raise AssertionError("Missing SSE event separator")
    lines = frame[:-2].split("\n")
    if len(lines) != 2 or not lines[0].startswith("event: ") or not lines[1].startswith("data: "):
        raise AssertionError("Invalid SSE frame")
    return lines[0][len("event: "):], json.loads(lines[1][len("data: "):])


class StreamEventsTests(unittest.TestCase):
    def test_start_and_status_payloads(self):
        self.assertEqual(decode(module.start_event("req-1", "auto")), (
            "start", {"request_id": "req-1", "mode": "auto"},
        ))
        self.assertEqual(decode(module.status_event("retrieval", "Searching...")), (
            "status", {"stage": "retrieval", "message": "Searching..."},
        ))

    def test_delta_roundtrips_unicode_newlines_quotes_and_literal_event_text(self):
        text = 'First line\n"quoted" — வணக்கம்\nevent: done\ndata: {}'
        frame = module.delta_event(text)
        self.assertEqual(decode(frame), ("delta", {"text": text}))
        self.assertIn("வணக்கம்", frame)
        self.assertEqual(frame.count("\n"), 3)  # Newlines inside JSON are escaped.

    def test_sources_and_metadata_preserve_nested_payloads(self):
        sources = [{"citation_id": "S1", "document_name": "docs.txt", "distance": 0.31}]
        metadata = {"agent_metadata": {"intent": "document_qa", "best_distance": None}, "count": 1}
        self.assertEqual(decode(module.sources_event(sources)), ("sources", {"sources": sources}))
        self.assertEqual(decode(module.sources_event([])), ("sources", {"sources": []}))
        self.assertEqual(decode(module.metadata_event(metadata)), ("metadata", metadata))

    def test_error_defaults_and_explicit_retry_status(self):
        self.assertEqual(decode(module.error_event("Unexpected error")), (
            "error", {"message": "Unexpected error", "code": "stream_error", "retryable": False},
        ))
        self.assertEqual(decode(module.error_event("Service unavailable", "provider_unavailable", True)), (
            "error", {"message": "Service unavailable", "code": "provider_unavailable", "retryable": True},
        ))

    def test_done_event_with_and_without_conversation(self):
        for cid in [None, "saved-conversation"]:
            with self.subTest(conversation_id=cid):
                self.assertEqual(decode(module.done_event("req-1", 123.45, cid)), (
                    "done", {"request_id": "req-1", "execution_time_ms": 123.45, "conversation_id": cid},
                ))

    def test_invalid_nonfinite_json_numbers_rejected(self):
        for value in [float("nan"), float("inf"), float("-inf")]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    module.metadata_event({"distance": value})

    def test_concatenated_events_have_distinct_boundaries(self):
        stream = "".join([
            module.start_event("req-1", "rag"),
            module.delta_event("First "),
            module.delta_event("second"),
            module.done_event("req-1", 10),
        ])
        frames = [decode(frame + "\n\n") for frame in stream.split("\n\n") if frame]
        self.assertEqual([event for event, _ in frames], ["start", "delta", "delta", "done"])
        self.assertEqual("".join(data["text"] for event, data in frames if event == "delta"), "First second")
