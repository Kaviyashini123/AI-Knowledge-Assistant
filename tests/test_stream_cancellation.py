"""Deterministic backend cancellation tests (no Gemini calls or real database)."""

import json
import sqlite3
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import anyio

from backend.app.agents.conversation_agent import ConversationAgent
from backend.app.memory.conversation_store import ConversationStore
from backend.app.streaming.cancellation import (
    CancellationToken,
    CancellableStreamingResponse,
    StreamCancelled,
)


class FakeRouter:
    def __init__(self):
        self.closed = False

    def stream(self, message, request_id=None):
        try:
            yield {"type": "status", "data": {"stage": "generation", "message": "Generating..."}}
            yield {"type": "delta", "data": {"text": "First "}}
            yield {"type": "delta", "data": {"text": "second"}}
            return {"answer": "First second", "sources": [], "retrieved_chunks": 0}
        finally:
            self.closed = True

    def run(self, message):
        return {"answer": "Complete answer", "sources": [], "retrieved_chunks": 0}


class FakeResolver:
    def resolve(self, message, history):
        return {
            "original_message": message,
            "resolved_message": message,
            "context_used": False,
            "history_messages_used": len(history),
            "reason": "Test resolver.",
        }


class CancellationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.store = ConversationStore(Path(self.temporary.name) / "test.db")
        self.router = FakeRouter()
        self.agent = ConversationAgent(
            conversation_store=self.store,
            context_resolver=FakeResolver(),
            agent_router=self.router,
        )

    def response_test(self, stop_when=None, conversation_id=None):
        """Simulate ASGI delivery and disconnect; never use the live provider."""
        token = CancellationToken()
        frames = []

        def encode_events():
            stream = self.agent.stream(
                "Test question", conversation_id=conversation_id,
                cancellation=token,
            )
            try:
                while True:
                    try:
                        event = next(stream)
                    except StopIteration as completed:
                        yield json.dumps({"type": "done", "result": completed.value})
                        break
                    yield json.dumps(event)
            finally:
                stream.close()

        async def scenario():
            disconnect = anyio.Event()

            async def receive():
                await disconnect.wait()
                return {"type": "http.disconnect"}

            async def send(message):
                if message["type"] == "http.response.body" and message.get("body"):
                    frame = json.loads(message["body"])
                    frames.append(frame)
                    if stop_when is not None and stop_when(frame):
                        disconnect.set()
                        # Real ASGI receive can run before the next worker call.
                        # Wait for it deterministically in this simulated client.
                        while not token.cancelled:
                            await anyio.sleep(0)

            response = CancellableStreamingResponse(
                encode_events(), cancellation=token,
                request_id="test", media_type="text/event-stream",
            )
            with anyio.fail_after(5):
                await response({"type": "http"}, receive, send)

        anyio.run(scenario)
        return token, frames

    def test_normal_stream_saves_two_messages(self):
        token, frames = self.response_test()
        self.assertFalse(token.cancelled)
        self.assertEqual(frames[-1]["type"], "done")
        cid = frames[-1]["result"]["conversation_id"]
        self.assertEqual(
            [r["content"] for r in self.store.get_history(cid)],
            ["Test question", "First second"],
        )
        self.assertTrue(self.router.closed)

    def test_disconnect_before_first_delta(self):
        token, frames = self.response_test(
            lambda f: f.get("data", {}).get("stage") == "generation"
        )
        self.assertTrue(token.cancelled)
        self.assertNotIn("done", [f["type"] for f in frames])
        self.assertNotIn("delta", [f["type"] for f in frames])
        self.assertEqual(self.store.list_conversations(), [])
        self.assertTrue(self.router.closed)

    def test_disconnect_midway_does_not_create_conversation(self):
        token, frames = self.response_test(lambda f: f["type"] == "delta")
        self.assertTrue(token.cancelled)
        self.assertEqual(sum(f["type"] == "delta" for f in frames), 1)
        self.assertNotIn("done", [f["type"] for f in frames])
        self.assertEqual(self.store.list_conversations(), [])
        self.assertTrue(self.router.closed)

    def test_disconnect_at_saving_stage(self):
        token, frames = self.response_test(
            lambda f: f.get("data", {}).get("stage") == "conversation_saving"
        )
        self.assertTrue(token.cancelled)
        self.assertNotIn("done", [f["type"] for f in frames])
        self.assertEqual(self.store.list_conversations(), [])

    def test_existing_history_unchanged(self):
        cid = self.store.create_conversation_with_turn("Existing", "Old question", "Old answer")
        before = self.store.get_history(cid)
        metadata_before = self.store.get_conversation(cid)
        token, _ = self.response_test(lambda f: f["type"] == "delta", cid)
        self.assertTrue(token.cancelled)
        self.assertEqual(self.store.get_history(cid), before)
        self.assertEqual(self.store.get_conversation(cid), metadata_before)

    def test_cancel_before_commit_rolls_back_existing_turn(self):
        cid = self.store.create_conversation_with_turn("Existing", "Q", "A")
        before = self.store.get_history(cid)
        token = CancellationToken()
        original = self.store._insert_turn

        def insert_and_cancel(*args):
            original(*args)
            token.cancel()

        with patch.object(self.store, "_insert_turn", side_effect=insert_and_cancel):
            with self.assertRaises(StreamCancelled):
                self.store.add_turn(cid, "New question", "New answer", cancellation=token)
        self.assertEqual(self.store.get_history(cid), before)

    def test_cancel_before_commit_rolls_back_new_conversation(self):
        token = CancellationToken()
        original = self.store._insert_turn

        def insert_and_cancel(*args):
            original(*args)
            token.cancel()

        with patch.object(self.store, "_insert_turn", side_effect=insert_and_cancel):
            with self.assertRaises(StreamCancelled):
                self.store.create_conversation_with_turn("Title", "Q", "A", cancellation=token)
        self.assertEqual(self.store.list_conversations(), [])

    def test_failed_insert_rolls_back_new_conversation(self):
        with self.store.connect() as connection:
            connection.execute("""
                CREATE TRIGGER reject_assistant
                BEFORE INSERT ON messages
                WHEN NEW.role = 'assistant'
                BEGIN
                    SELECT RAISE(ABORT, 'test failure');
                END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.create_conversation_with_turn("Title", "Q", "A")
        self.assertEqual(self.store.list_conversations(), [])

    def test_nonstreaming_compatibility(self):
        result = self.agent.run("Non-streaming question")
        self.assertEqual(result["answer"], "Complete answer")
        self.assertEqual(len(self.store.get_history(result["conversation_id"])), 2)
        self.assertTrue(result["memory_metadata"]["is_new_conversation"])

    def test_disconnect_during_blocked_worker(self):
        token = CancellationToken()
        entered = threading.Event()
        exited = threading.Event()
        closed = threading.Event()
        frames = []

        def blocked_stream():
            try:
                entered.set()
                # Simulate waiting on a synchronous SDK call until the
                # disconnect signal arrives; then allow that call to unwind.
                deadline = time.monotonic() + 3
                while not token.cancelled and time.monotonic() < deadline:
                    time.sleep(0.005)
                exited.set()
                token.check()
                yield "late text"
            finally:
                closed.set()

        async def scenario():
            async def receive():
                while not entered.is_set():
                    await anyio.sleep(0.001)
                return {"type": "http.disconnect"}

            async def send(message):
                if message["type"] == "http.response.body":
                    frames.append(message.get("body"))

            response = CancellableStreamingResponse(
                blocked_stream(), cancellation=token,
                request_id="blocked-worker", media_type="text/event-stream",
            )
            with anyio.fail_after(5):
                await response({"type": "http"}, receive, send)

        anyio.run(scenario)
        self.assertTrue(token.cancelled)
        self.assertTrue(exited.is_set())
        self.assertTrue(closed.is_set())
        self.assertEqual(frames, [])


if __name__ == "__main__":
    unittest.main()
