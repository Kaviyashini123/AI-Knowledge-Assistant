"""Offline HTTP integration tests for Nexus AI.

Exercise the actual FastAPI application, request validation, SSE event protocol,
and SQLite persistence. Only external AI and vector/ingestion services are
replaced by deterministic fakes. No live Gemini request is required.
"""

import importlib
import json
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from google.genai import errors

from backend.app.main import app
from backend.app.agents.conversation_agent import ConversationAgent
from backend.app.memory.conversation_store import ConversationStore
from backend.app.core.config import GEMINI_MODEL


CHAT = importlib.import_module("backend.app.api.chat")
STREAM = importlib.import_module("backend.app.api.chat_stream")
DOCUMENTS = importlib.import_module("backend.app.api.documents")
CONVERSATIONS = importlib.import_module("backend.app.api.conversations")

SOURCE = {
    "citation_id": "S1",
    "document_name": "sample.txt",
    "document_id": "a" * 32,
    "chunk_index": 0,
    "distance": 0.2,
}
ANSWER = "Machine learning uses data [S1]."
DELTA_PARTS = ["Machine learning ", "uses data [S1]."]


def answer_result(request_id="test-agent"):
    return {
        "answer": ANSWER,
        "sources": [dict(SOURCE)],
        "retrieved_chunks": 1,
        "agent_metadata": {
            "request_id": request_id,
            "intent": "knowledge_query",
            "tool_used": "adaptive_rag",
            "execution_time_ms": 1.5,
            "status": "success",
        },
    }


def fake_agent_stream(message, request_id):
    yield {
        "type": "status",
        "data": {"stage": "generation", "message": "Generating response..."},
    }
    for part in DELTA_PARTS:
        yield {"type": "delta", "data": {"text": part}}
    return answer_result(request_id)


def resolve_context(message, history):
    return {
        "original_message": message,
        "resolved_message": "Explain machine learning types.",
        "context_used": True,
        "history_messages_used": len(history),
        "reason": "Test context resolution.",
    }


def provider_error(code):
    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {"error": {
        "code": code,
        "message": "Private provider diagnostic",
        "status": "TEST_ERROR",
    }})


class APIIntegrationTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.uploads = temp / "uploads"
        self.uploads.mkdir()
        self.store = ConversationStore(db_path=temp / "conversations.db")

        self.gemini = Mock()
        self.gemini.generate_response.return_value = "Hello from Nexus AI."
        self.gemini.stream_response.side_effect = (
            lambda message: iter_generator(["Hello ", "from Nexus AI."])
        )

        self.pipeline = Mock()
        self.pipeline.answer_question.return_value = answer_result()
        self.pipeline.retrieve.return_value = [{"test_chunk": True}]
        self.pipeline.prepare_answer.return_value = {
            "sources": [dict(SOURCE)],
            "retrieved_chunks": 1,
            "prompt": "Test prompt",
        }
        self.pipeline.stream_prepared_answer.side_effect = (
            lambda prepared: iter_generator(DELTA_PARTS)
        )

        self.agent = Mock()
        self.agent.run.side_effect = lambda message: answer_result()
        self.agent.stream.side_effect = fake_agent_stream
        self.resolver = Mock()
        self.resolver.resolve.side_effect = resolve_context

        def conversation_agent():
            return ConversationAgent(
                conversation_store=self.store,
                context_resolver=self.resolver,
                agent_router=self.agent,
            )

        # Patch the constructors where each HTTP route looks them up.
        for module in (CHAT, STREAM):
            for name, implementation in (
                ("GeminiService", lambda: self.gemini),
                ("RAGPipeline", lambda: self.pipeline),
                ("AgentRouter", lambda: self.agent),
                ("ConversationAgent", conversation_agent),
            ):
                stack.enter_context(patch.object(module, name, implementation))

        self.vector = Mock()
        self.vector.list_documents.return_value = []
        self.vector.count.return_value = 0
        self.vector.delete_document.return_value = 0

        self.ingestion = Mock()

        def ingest(file_path, document_id, document_name):
            assert Path(file_path).read_bytes() == b"Test document."
            return {
                "document_id": document_id,
                "document_name": document_name,
                "total_chunks": 1,
            }

        self.ingestion.ingest_document.side_effect = ingest
        stack.enter_context(patch.object(DOCUMENTS, "UPLOAD_DIR", self.uploads))
        stack.enter_context(patch.object(DOCUMENTS, "VectorStore", lambda: self.vector))
        stack.enter_context(patch.object(
            DOCUMENTS, "DocumentIngestionService", lambda: self.ingestion
        ))
        stack.enter_context(patch.object(
            CONVERSATIONS, "ConversationStore", lambda: self.store
        ))

        self.client = stack.enter_context(TestClient(app))

    def chat(self, **payload):
        return self.client.post("/api/chat", json=payload)

    def stream(self, **payload):
        return self.client.post("/api/chat/stream", json=payload)

    def events(self, response):
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
        result = []
        for frame in response.text.replace("\r\n", "\n").strip().split("\n\n"):
            lines = frame.splitlines()
            self.assertTrue(lines[0].startswith("event: "), frame)
            self.assertTrue(lines[1].startswith("data: "), frame)
            event = lines[0][7:]
            payload = json.loads(lines[1][6:])
            result.append((event, payload))
        self.assertEqual(result[0][0], "start")
        return result

    def completed_stream(self, response, mode, expected_answer, sources):
        events = self.events(response)
        names = [name for name, _ in events]
        self.assertEqual(names[-3:], ["sources", "metadata", "done"])
        self.assertEqual(names.count("done"), 1)
        self.assertNotIn("error", names)
        self.assertEqual(
            "".join(data["text"] for name, data in events if name == "delta"),
            expected_answer,
        )
        self.assertGreater(names.count("delta"), 0)
        self.assertEqual(events[0][1]["mode"], mode)
        self.assertEqual(events[-3][1]["sources"], sources)
        metadata = events[-2][1]
        self.assertEqual(metadata["model"], GEMINI_MODEL)
        self.assertEqual(metadata["mode"], mode)
        self.assertEqual(metadata["retrieved_chunks"], len(sources))
        self.assertEqual(events[-1][1]["request_id"], events[0][1]["request_id"])
        self.assertGreaterEqual(events[-1][1]["execution_time_ms"], 0)
        return events

    def test_health_and_home(self):
        for path, status in (("/", "running"), ("/health", "healthy")):
            with self.subTest(path=path):
                reply = self.client.get(path)
                self.assertEqual(reply.status_code, 200)
                self.assertEqual(reply.json()["status"], status)

    def test_openapi_registers_all_application_routes(self):
        response = self.client.get("/openapi.json")
        self.assertEqual(response.status_code, 200)
        paths = response.json()["paths"]
        expected = {
            "/": {"get"},
            "/health": {"get"},
            "/api/chat": {"post"},
            "/api/chat/stream": {"post"},
            "/api/documents/upload": {"post"},
            "/api/documents/": {"get"},
            "/api/documents/{document_id}": {"delete"},
            "/conversations": {"get", "post"},
            "/conversations/{conversation_id}": {"get", "delete"},
            "/conversations/{conversation_id}/messages": {"get"},
        }
        for path, methods in expected.items():
            with self.subTest(path=path):
                self.assertIn(path, paths)
                self.assertTrue(methods.issubset(paths[path]))

    def test_chat_schema_validation(self):
        for path in ("/api/chat", "/api/chat/stream"):
            for payload in ({}, {"message": ""}, {"message": "x" * 10001},
                            {"message": "hello", "mode": "unknown"}):
                with self.subTest(path=path, payload=str(payload)[:70]):
                    self.assertEqual(self.client.post(path, json=payload).status_code, 422)

    def test_blank_messages_rejected(self):
        for path in ("/api/chat", "/api/chat/stream"):
            with self.subTest(path=path):
                reply = self.client.post(path, json={"message": "  ", "mode": "general"})
                self.assertEqual(reply.status_code, 400)
                self.assertIn("empty", reply.json()["detail"])

    def test_invalid_memory_modes_rejected(self):
        for path in ("/api/chat", "/api/chat/stream"):
            for mode in ("general", "rag"):
                for memory in ({"enable_memory": True}, {"conversation_id": "existing"}):
                    with self.subTest(path=path, mode=mode, memory=memory):
                        reply = self.client.post(path, json={
                            "message": "hello", "mode": mode, **memory,
                        })
                        self.assertEqual(reply.status_code, 400)
                        self.assertIn("automatic mode", reply.json()["detail"])

    def test_general_chat_contract_and_trimming(self):
        reply = self.chat(message="  Hello  ", mode="general")
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json(), {
            "answer": "Hello from Nexus AI.", "model": GEMINI_MODEL,
            "sources": [], "retrieved_chunks": 0, "mode": "general",
            "conversation_id": None, "agent_metadata": None, "memory_metadata": None,
        })
        self.gemini.generate_response.assert_called_once_with("Hello")
        self.assertEqual(self.store.list_conversations(), [])

    def test_manual_rag_chat_contract(self):
        reply = self.chat(message="What is machine learning?", mode="rag")
        self.assertEqual(reply.status_code, 200)
        data = reply.json()
        self.assertEqual(data["mode"], "rag")
        self.assertEqual(data["answer"], ANSWER)
        self.assertEqual(data["sources"], [SOURCE])
        self.assertEqual(data["retrieved_chunks"], 1)
        self.pipeline.answer_question.assert_called_once_with(question="What is machine learning?")

    def test_automatic_chat_contract(self):
        reply = self.chat(message="What is machine learning?", mode="auto")
        self.assertEqual(reply.status_code, 200)
        data = reply.json()
        self.assertEqual(data["mode"], "auto")
        self.assertEqual(data["sources"], [SOURCE])
        self.assertEqual(data["agent_metadata"]["tool_used"], "adaptive_rag")
        self.assertIsNone(data["conversation_id"])
        self.assertEqual(self.store.list_conversations(), [])

    def test_legacy_mode_selection(self):
        for enabled, mode in ((True, "rag"), (False, "general")):
            with self.subTest(enabled=enabled):
                reply = self.chat(message="Question", use_knowledge_base=enabled)
                self.assertEqual(reply.status_code, 200)
                self.assertEqual(reply.json()["mode"], mode)

    def test_standard_provider_error_mapping(self):
        for code, expected in ((408, 503), (429, 429), (500, 503), (502, 503),
                               (503, 503), (504, 503), (401, 502), (403, 502), (400, 502)):
            with self.subTest(code=code):
                self.gemini.generate_response.side_effect = provider_error(code)
                reply = self.chat(message="Question", mode="general")
                self.assertEqual(reply.status_code, expected)
                self.assertNotIn("Private provider diagnostic", reply.text)
                self.assertTrue(reply.json()["detail"])

    def test_standard_unexpected_error_is_sanitized(self):
        self.gemini.generate_response.side_effect = RuntimeError("private internal diagnostic")
        reply = self.chat(message="Question", mode="general")
        self.assertEqual(reply.status_code, 502)
        self.assertEqual(reply.json()["detail"], "Unable to process the chat request.")

    def test_stream_requires_explicit_mode(self):
        reply = self.stream(message="Question")
        self.assertEqual(reply.status_code, 400)
        self.assertIn("explicit mode", reply.json()["detail"])

    def test_general_stream_event_contract(self):
        response = self.stream(message="Hello", mode="general")
        events = self.completed_stream(response, "general", "Hello from Nexus AI.", [])
        self.assertEqual(response.headers["x-accel-buffering"], "no")
        self.assertIn("no-cache", response.headers["cache-control"])
        self.assertEqual([d["stage"] for n, d in events if n == "status"], ["generation"])
        self.assertIsNone(events[-1][1]["conversation_id"])
        self.assertEqual(self.store.list_conversations(), [])

    def test_rag_stream_event_contract(self):
        events = self.completed_stream(
            self.stream(message="Question", mode="rag"), "rag", ANSWER, [SOURCE],
        )
        self.assertEqual([d["stage"] for n, d in events if n == "status"],
                         ["retrieval", "evidence_ready", "generation"])
        self.pipeline.retrieve.assert_called_once_with(question="Question")

    def test_rag_stream_no_evidence(self):
        self.pipeline.retrieve.return_value = []
        self.pipeline.prepare_answer.return_value = {
            "sources": [], "retrieved_chunks": 0, "prompt": None,
        }
        self.pipeline.stream_prepared_answer.side_effect = (
            lambda prepared: iter_generator(["No evidence found."])
        )
        events = self.completed_stream(
            self.stream(message="Question", mode="rag"), "rag", "No evidence found.", [],
        )
        self.assertIn("no_evidence", [d["stage"] for n, d in events if n == "status"])

    def test_auto_stream_preserves_agent_metadata(self):
        events = self.completed_stream(
            self.stream(message="Question", mode="auto"), "auto", ANSWER, [SOURCE],
        )
        self.assertEqual(events[-2][1]["agent_metadata"]["request_id"],
                         events[0][1]["request_id"])

    def test_stream_provider_errors_are_terminal(self):
        for status, code, retryable in (
            (429, "rate_limit", False), (503, "provider_unavailable", True),
            (401, "provider_configuration_error", False), (400, "provider_error", False),
        ):
            with self.subTest(status=status):
                def interrupted(message):
                    yield "Partial text"
                    raise provider_error(status)
                self.gemini.stream_response.side_effect = interrupted
                events = self.events(self.stream(message="Question", mode="general"))
                self.assertEqual(events[-1][0], "error")
                self.assertEqual(events[-1][1]["code"], code)
                self.assertEqual(events[-1][1]["retryable"], retryable)
                self.assertNotIn("done", [n for n, _ in events])
                self.assertNotIn("Private provider diagnostic", str(events))

    def test_stream_unexpected_error_is_terminal(self):
        self.gemini.stream_response.side_effect = RuntimeError("private diagnostic")
        events = self.events(self.stream(message="Question", mode="general"))
        self.assertEqual(events[-1][0], "error")
        self.assertEqual(events[-1][1]["code"], "stream_error")
        self.assertNotIn("done", [n for n, _ in events])
        self.assertNotIn("private diagnostic", str(events))

    def test_conversation_crud_and_history_limit(self):
        created = self.client.post("/conversations", json={"title": "  Test conversation  "})
        self.assertEqual(created.status_code, 201)
        conversation_id = created.json()["conversation_id"]
        self.assertEqual(created.json()["title"], "Test conversation")
        path = f"/conversations/{conversation_id}"
        self.assertEqual(self.client.get(path).json(), created.json())
        self.store.add_turn(conversation_id, "First question", "First answer")
        self.store.add_turn(conversation_id, "Second question", "Second answer")
        listed = self.client.get("/conversations").json()
        self.assertEqual(listed["total"], 1)
        self.assertEqual(listed["conversations"][0]["message_count"], 4)
        history = self.client.get(path + "/messages", params={"limit": 2})
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()["total"], 2)
        self.assertEqual([m["content"] for m in history.json()["messages"]],
                         ["Second question", "Second answer"])
        self.assertEqual(self.client.delete(path).status_code, 200)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.store.get_history(conversation_id), [])
        self.assertEqual(self.client.get("/conversations").json()["total"], 0)

    def test_conversation_validation_and_missing_ids(self):
        for title, expected in (("", 422), (" ", 400), ("x" * 101, 422)):
            with self.subTest(title=title):
                self.assertEqual(self.client.post("/conversations", json={"title": title}).status_code,
                                 expected)
        for path in ("/conversations/missing", "/conversations/missing/messages"):
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.delete("/conversations/missing").status_code, 404)
        for limit in (0, 101, "abc"):
            self.assertEqual(self.client.get("/conversations/missing/messages",
                             params={"limit": limit}).status_code, 422)

    def test_memory_chat_creates_and_continues_saved_turns(self):
        first = self.chat(message="What is machine learning?", mode="auto", enable_memory=True)
        self.assertEqual(first.status_code, 200)
        conversation_id = first.json()["conversation_id"]
        self.assertTrue(conversation_id)
        self.assertTrue(first.json()["memory_metadata"]["is_new_conversation"])
        followup = self.chat(message="What are its types?", conversation_id=conversation_id)
        self.assertEqual(followup.status_code, 200)
        data = followup.json()
        self.assertEqual(data["conversation_id"], conversation_id)
        self.assertTrue(data["memory_metadata"]["context_used"])
        self.assertEqual(data["memory_metadata"]["history_messages_used"], 2)
        self.agent.run.assert_called_with("Explain machine learning types.")
        messages = self.client.get(f"/conversations/{conversation_id}/messages").json()["messages"]
        self.assertEqual([m["role"] for m in messages], ["user", "assistant"] * 2)
        self.assertEqual([m["content"] for m in messages],
                         ["What is machine learning?", ANSWER, "What are its types?", ANSWER])

    def test_memory_stream_saves_complete_answer(self):
        events = self.completed_stream(self.stream(
            message="What is machine learning?", mode="auto", enable_memory=True,
        ), "auto", ANSWER, [SOURCE])
        conversation_id = events[-1][1]["conversation_id"]
        self.assertTrue(conversation_id)
        self.assertTrue(events[-2][1]["memory_metadata"]["is_new_conversation"])
        continuation = self.completed_stream(self.stream(
            message="What are its types?", mode="auto", conversation_id=conversation_id,
        ), "auto", ANSWER, [SOURCE])
        self.assertEqual(continuation[-1][1]["conversation_id"], conversation_id)
        self.assertTrue(continuation[-2][1]["memory_metadata"]["context_used"])
        history = self.client.get(f"/conversations/{conversation_id}/messages").json()
        self.assertEqual(history["total"], 4)
        self.assertEqual([m["content"] for m in history["messages"]],
                         ["What is machine learning?", ANSWER, "What are its types?", ANSWER])

    def test_missing_memory_conversation_fails(self):
        reply = self.chat(message="Question", mode="auto", conversation_id="missing")
        self.assertEqual(reply.status_code, 404)
        events = self.events(self.stream(message="Question", mode="auto", conversation_id="missing"))
        self.assertEqual(events[-1][0], "error")
        self.assertEqual(events[-1][1]["code"], "conversation_not_found")
        self.assertNotIn("done", [n for n, _ in events])
        self.assertEqual(self.store.list_conversations(), [])

    def test_memory_provider_failure_does_not_save_partial_turn(self):
        self.agent.run.side_effect = provider_error(503)
        reply = self.chat(message="Question", mode="auto", enable_memory=True)
        self.assertEqual(reply.status_code, 503)
        self.assertEqual(self.store.list_conversations(), [])
        conversation_id = self.store.create_conversation("Existing")
        self.store.add_turn(conversation_id, "Previous question", "Previous answer")

        def interrupted(message, request_id):
            yield {"type": "delta", "data": {"text": "Partial answer"}}
            raise provider_error(503)

        self.agent.stream.side_effect = interrupted
        for extra in ({"enable_memory": True}, {"conversation_id": conversation_id}):
            with self.subTest(extra=extra):
                events = self.events(self.stream(message="Question", mode="auto", **extra))
                self.assertEqual(events[-1][0], "error")
                self.assertNotIn("done", [n for n, _ in events])
                self.assertEqual(len(self.store.list_conversations()), 1)
                self.assertEqual(len(self.store.get_history(conversation_id)), 2)

    def test_document_upload_saves_safe_filename_and_forwards_metadata(self):
        response = self.client.post("/api/documents/upload", files={
            "file": ("sample.TXT", b"Test document.", "text/plain"),
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        document_id = data["document_id"]
        self.assertRegex(document_id, r"^[a-f0-9]{32}$")
        path = self.uploads / f"{document_id}.txt"
        self.assertEqual(path.read_bytes(), b"Test document.")
        self.assertEqual(data["document_name"], "sample.TXT")
        self.ingestion.ingest_document.assert_called_once_with(
            file_path=str(path), document_id=document_id, document_name="sample.TXT",
        )

    def test_document_upload_validation(self):
        for filename, content, expected in (
            ("unsupported.exe", b"x", 400), ("empty.txt", b"", 400),
            ("large.txt", b"12345", 413),
        ):
            with self.subTest(filename=filename), patch.object(DOCUMENTS, "MAX_FILE_SIZE", 4):
                reply = self.client.post("/api/documents/upload", files={
                    "file": (filename, content, "application/octet-stream"),
                })
                self.assertEqual(reply.status_code, expected)
        self.assertEqual(self.client.post("/api/documents/upload").status_code, 422)
        self.ingestion.ingest_document.assert_not_called()
        self.assertEqual(list(self.uploads.iterdir()), [])

    def test_failed_ingestion_removes_uploaded_file(self):
        for error, status in ((ValueError("Invalid content"), 400),
                              (RuntimeError("private diagnostic"), 500)):
            with self.subTest(status=status):
                self.ingestion.ingest_document.side_effect = error
                reply = self.client.post("/api/documents/upload", files={
                    "file": ("sample.txt", b"Test document.", "text/plain"),
                })
                self.assertEqual(reply.status_code, status)
                self.assertNotIn("private diagnostic", reply.text)
                self.assertEqual(list(self.uploads.iterdir()), [])

    def test_document_list_contract(self):
        document = {"document_id": "a" * 32, "document_name": "sample.txt", "total_chunks": 2}
        self.vector.list_documents.return_value = [document]
        self.vector.count.return_value = 2
        response = self.client.get("/api/documents/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "total_documents": 1, "total_chunks": 2, "documents": [document],
        })

    def test_document_delete_and_file_cleanup(self):
        document_id = "a" * 32
        uploaded = self.uploads / f"{document_id}.txt"
        uploaded.write_bytes(b"Test document.")
        other = self.uploads / f"{'b' * 32}.txt"
        other.write_bytes(b"Other document.")
        self.vector.delete_document.return_value = 2
        response = self.client.delete(f"/api/documents/{document_id}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["deleted_chunks"], 2)
        self.assertFalse(uploaded.exists())
        self.assertTrue(other.exists())
        self.vector.delete_document.assert_called_once_with(document_id)

    def test_document_delete_invalid_and_missing_id(self):
        self.assertEqual(self.client.delete("/api/documents/invalid").status_code, 400)
        self.vector.delete_document.assert_not_called()
        self.assertEqual(self.client.delete(f"/api/documents/{'a' * 32}").status_code, 404)

    def test_document_storage_failures_are_sanitized(self):
        self.vector.list_documents.side_effect = RuntimeError("private diagnostic")
        self.vector.delete_document.side_effect = RuntimeError("private diagnostic")
        for response in (self.client.get("/api/documents/"),
                         self.client.delete(f"/api/documents/{'a' * 32}")):
            self.assertEqual(response.status_code, 500)
            self.assertNotIn("private diagnostic", response.text)


def iter_generator(parts):
    yield from parts


if __name__ == "__main__":
    unittest.main()
