"""SQLite persistence tests; every test uses a private temporary database."""

import sqlite3
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import UUID

from backend.app.memory import conversation_store as module


class ConversationStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.path = self.directory / "isolated" / "conversations.db"
        self.store = module.ConversationStore(db_path=self.path)

    def test_default_path_is_relative_to_project_root(self):
        # Redirect the source file's location so the real project DB
        # cannot be opened by this test.
        source = self.directory / "project" / "backend" / "app" / "memory" / "conversation_store.py"
        with patch.object(module, "__file__", str(source)):
            store = module.ConversationStore()
        self.assertEqual(store.db_path, self.directory / "project" / "data" / "conversations.db")
        self.assertTrue(store.db_path.is_file())
        self.assertEqual(store.list_conversations(), [])

    def test_create_and_load_conversation_with_utc_timestamps(self):
        cid = self.store.create_conversation("Test conversation")
        self.assertEqual(UUID(cid).hex, cid)
        result = self.store.get_conversation(cid)
        self.assertEqual(result["conversation_id"], cid)
        self.assertEqual(result["title"], "Test conversation")
        self.assertEqual(result["created_at"], result["updated_at"])
        self.assertEqual(datetime.fromisoformat(result["created_at"]).utcoffset().total_seconds(), 0)
        self.assertEqual(self.store.get_history(cid), [])

    def test_missing_conversation_returns_none_or_empty_history(self):
        self.assertIsNone(self.store.get_conversation("missing"))
        self.assertEqual(self.store.get_history("missing"), [])
        self.assertFalse(self.store.delete_conversation("missing"))

    def test_message_persistence_and_updated_timestamp(self):
        with patch.object(self.store, "timestamp", side_effect=[
            "2027-01-01T00:00:00+00:00", "2027-01-01T00:00:01+00:00"
        ]):
            cid = self.store.create_conversation()
            message_id = self.store.add_message(cid, "user", "Hello")
        self.assertIsInstance(message_id, int)
        history = self.store.get_history(cid)
        self.assertEqual(history[0]["message_id"], message_id)
        self.assertEqual(history[0]["role"], "user")
        self.assertEqual(history[0]["content"], "Hello")
        self.assertEqual(self.store.get_conversation(cid)["updated_at"], "2027-01-01T00:00:01+00:00")

    def test_invalid_message_role_and_blank_content_rejected(self):
        cid = self.store.create_conversation()
        with self.assertRaisesRegex(ValueError, "Invalid message role"):
            self.store.add_message(cid, "system", "Message")
        with self.assertRaisesRegex(ValueError, "Message cannot be empty"):
            self.store.add_message(cid, "assistant", " \n ")
        self.assertEqual(self.store.get_history(cid), [])

    def test_cannot_save_message_to_missing_conversation(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.add_message("unknown", "user", "Question")
        self.assertEqual(self.store.list_conversations(), [])

    def test_history_limit_and_chronological_order(self):
        cid = self.store.create_conversation_with_turn("Title", "Question 1", "Answer 1")
        self.store.add_turn(cid, "Question 2", "Answer 2")
        history = self.store.get_history(cid, limit=3)
        self.assertEqual([r["content"] for r in history], ["Answer 1", "Question 2", "Answer 2"])
        self.assertEqual([r["role"] for r in history], ["assistant", "user", "assistant"])
        self.assertEqual(len(self.store.get_history(cid, limit=100)), 4)
        for limit in [0, -1, 101]:
            with self.subTest(limit=limit):
                with self.assertRaisesRegex(ValueError, "between 1 and 100"):
                    self.store.get_history(cid, limit=limit)

    def test_listing_orders_conversations_by_updated_time_and_counts_messages(self):
        with patch.object(self.store, "timestamp", side_effect=[
            "2027-01-01T00:00:00+00:00",
            "2027-01-01T00:00:01+00:00",
            "2027-01-01T00:00:02+00:00",
        ]):
            first = self.store.create_conversation("First")
            second = self.store.create_conversation("Second")
            self.store.add_turn(first, "Question", "Answer")
        entries = self.store.list_conversations()
        self.assertEqual([entry["conversation_id"] for entry in entries], [first, second])
        self.assertEqual([entry["message_count"] for entry in entries], [2, 0])

    def test_delete_cascades_only_selected_conversation(self):
        first = self.store.create_conversation_with_turn("First", "Q1", "A1")
        second = self.store.create_conversation_with_turn("Second", "Q2", "A2")
        self.assertTrue(self.store.delete_conversation(first))
        self.assertIsNone(self.store.get_conversation(first))
        self.assertEqual(self.store.get_history(first), [])
        self.assertEqual([r["content"] for r in self.store.get_history(second)], ["Q2", "A2"])
        self.assertFalse(self.store.delete_conversation(first))

    def test_invalid_turn_never_creates_or_appends_conversation(self):
        cid = self.store.create_conversation()
        for user, assistant in [("", "A"), ("Q", ""), (None, "A"), ("Q", 42), ("  ", "A")]:
            with self.subTest(user=user, assistant=assistant):
                with self.assertRaises(ValueError):
                    self.store.add_turn(cid, user, assistant)
                with self.assertRaises(ValueError):
                    self.store.create_conversation_with_turn("Invalid", user, assistant)
        self.assertEqual(self.store.get_history(cid), [])
        self.assertEqual(len(self.store.list_conversations()), 1)

    def test_persistence_after_reopening_database_and_text_roundtrip(self):
        question = "What's AI? — வணக்கம்"
        answer = "First line\nSecond line"
        cid = self.store.create_conversation_with_turn("Title", question, answer)
        reopened = module.ConversationStore(db_path=self.path)
        self.assertEqual([r["content"] for r in reopened.get_history(cid)], [question, answer])
