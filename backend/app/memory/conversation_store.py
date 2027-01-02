import sqlite3
import uuid

from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager

from backend.app.streaming.cancellation import CancellationToken


class ConversationStore:
    """Persistent SQLite-based conversation storage."""

    def __init__(self, db_path=None):
        if db_path is None:
            project_root = Path(__file__).resolve().parents[3]
            db_path = project_root / "data" / "conversations.db"

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize_database()

    @staticmethod
    def timestamp():
        return datetime.now(timezone.utc).isoformat()

    @contextmanager
    def connect(self, cancellation: CancellationToken | None = None):
        if cancellation is not None:
            cancellation.check()

        connection = sqlite3.connect(str(self.db_path), timeout=10)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
            # Roll back if cancellation is observed before commit.
            if cancellation is not None:
                cancellation.check()
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize_database(self):
        with self.connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    message_id INTEGER PRIMARY KEY
                        AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL
                        CHECK(role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(conversation_id)
                        ON DELETE CASCADE
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_messages_conversation
                ON messages (conversation_id, message_id)
            """)

    @staticmethod
    def _insert_conversation(connection, conversation_id, title, now):
        connection.execute("""
            INSERT INTO conversations (
                conversation_id, title, created_at, updated_at
            )
            VALUES (?, ?, ?, ?)
        """, (conversation_id, title, now, now))

    def create_conversation(self, title="New conversation"):
        conversation_id = uuid.uuid4().hex
        now = self.timestamp()
        with self.connect() as connection:
            self._insert_conversation(connection, conversation_id, title, now)
        return conversation_id

    def get_conversation(self, conversation_id):
        with self.connect() as connection:
            row = connection.execute("""
                SELECT *
                FROM conversations
                WHERE conversation_id = ?
            """, (conversation_id,)).fetchone()
        return dict(row) if row else None

    def add_message(self, conversation_id, role, content):
        if role not in {"user", "assistant"}:
            raise ValueError("Invalid message role.")
        if not content.strip():
            raise ValueError("Message cannot be empty.")
        now = self.timestamp()
        with self.connect() as connection:
            cursor = connection.execute("""
                INSERT INTO messages (
                    conversation_id, role, content, created_at
                )
                VALUES (?, ?, ?, ?)
            """, (conversation_id, role, content, now))
            connection.execute("""
                UPDATE conversations
                SET updated_at = ?
                WHERE conversation_id = ?
            """, (now, conversation_id))
            return cursor.lastrowid

    def get_history(self, conversation_id, limit=20):
        if not 1 <= limit <= 100:
            raise ValueError("History limit must be between 1 and 100.")
        with self.connect() as connection:
            rows = connection.execute("""
                SELECT message_id, role, content, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY message_id DESC
                LIMIT ?
            """, (conversation_id, limit)).fetchall()
        return [dict(row) for row in reversed(rows)]

    def list_conversations(self):
        with self.connect() as connection:
            rows = connection.execute("""
                SELECT c.*,
                    (
                        SELECT COUNT(*)
                        FROM messages m
                        WHERE m.conversation_id = c.conversation_id
                    ) AS message_count
                FROM conversations c
                ORDER BY updated_at DESC
            """).fetchall()
        return [dict(row) for row in rows]

    def delete_conversation(self, conversation_id):
        with self.connect() as connection:
            cursor = connection.execute("""
                DELETE FROM conversations
                WHERE conversation_id = ?
            """, (conversation_id,))
            return cursor.rowcount > 0

    @staticmethod
    def _validate_turn(user_message, assistant_message):
        if not isinstance(user_message, str) or not user_message.strip():
            raise ValueError("User message cannot be empty.")
        if not isinstance(assistant_message, str) or not assistant_message.strip():
            raise ValueError("Assistant message cannot be empty.")

    @staticmethod
    def _insert_turn(connection, conversation_id, user_message, assistant_message, now):
        connection.executemany("""
            INSERT INTO messages (
                conversation_id, role, content, created_at
            )
            VALUES (?, ?, ?, ?)
        """, [
            (conversation_id, "user", user_message, now),
            (conversation_id, "assistant", assistant_message, now),
        ])
        connection.execute("""
            UPDATE conversations
            SET updated_at = ?
            WHERE conversation_id = ?
        """, (now, conversation_id))

    def add_turn(
        self, conversation_id, user_message, assistant_message,
        cancellation: CancellationToken | None = None,
    ):
        """Save both messages atomically, or save neither."""
        self._validate_turn(user_message, assistant_message)
        now = self.timestamp()
        with self.connect(cancellation=cancellation) as connection:
            self._insert_turn(
                connection, conversation_id, user_message, assistant_message, now
            )

    def create_conversation_with_turn(
        self, title, user_message, assistant_message,
        cancellation: CancellationToken | None = None,
    ):
        """Create the conversation and its first turn in one transaction."""
        self._validate_turn(user_message, assistant_message)
        conversation_id = uuid.uuid4().hex
        now = self.timestamp()
        with self.connect(cancellation=cancellation) as connection:
            self._insert_conversation(connection, conversation_id, title, now)
            if cancellation is not None:
                cancellation.check()
            self._insert_turn(
                connection, conversation_id, user_message, assistant_message, now
            )
        return conversation_id
