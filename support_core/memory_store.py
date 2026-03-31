"""SQLite-backed memory and rate-limiting utilities."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Iterator

from models import ConversationMessage


logger = logging.getLogger(__name__)


class RateLimitExceededError(RuntimeError):
    """Raised when a session exceeds the configured rate limit."""


class MemoryStore:
    """Persistent SQLite storage for sessions, messages, and escalation state."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self._lock = RLock()
        self._db_available = True
        self._fallback_messages: dict[str, list[ConversationMessage]] = {}
        self._fallback_escalated: dict[str, bool] = {}
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        if not self._db_available:
            raise sqlite3.OperationalError("SQLite memory store is unavailable.")

        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self) -> None:
        """Create the required tables and indexes."""
        try:
            with self._connect() as connection:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sessions (
                        session_id TEXT PRIMARY KEY,
                        escalated INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        message TEXT NOT NULL,
                        timestamp TEXT NOT NULL,
                        FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_messages_session_timestamp
                    ON messages(session_id, timestamp)
                    """
                )
        except sqlite3.Error as exc:
            self._mark_unavailable(exc)

    def ensure_session(self, session_id: str) -> None:
        """Create the session if it does not already exist."""
        now = self._utc_now()
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO sessions(session_id, escalated, created_at, updated_at)
                    VALUES(?, 0, ?, ?)
                    ON CONFLICT(session_id) DO NOTHING
                    """,
                    (session_id, now, now),
                )
        except sqlite3.Error as exc:
            self._mark_unavailable(exc)
            self._ensure_session_fallback(session_id)

    def append_message(self, session_id: str, role: str, message: str) -> None:
        """Persist a conversation message for a session."""
        now = self._utc_now()
        try:
            self.ensure_session(session_id)
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO messages(session_id, role, message, timestamp)
                    VALUES(?, ?, ?, ?)
                    """,
                    (session_id, role, message, now),
                )
                connection.execute(
                    """
                    UPDATE sessions
                    SET updated_at = ?
                    WHERE session_id = ?
                    """,
                    (now, session_id),
                )
        except sqlite3.Error as exc:
            self._mark_unavailable(exc)
            self._append_message_fallback(
                session_id=session_id,
                role=role,
                message=message,
                timestamp=datetime.fromisoformat(now),
            )

    def get_recent_messages(
        self,
        session_id: str,
        limit: int,
    ) -> list[ConversationMessage]:
        """Return the most recent messages for the session."""
        try:
            self.ensure_session(session_id)
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT role, message, timestamp
                    FROM messages
                    WHERE session_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (session_id, limit),
                ).fetchall()
            return [
                ConversationMessage(
                    role=row["role"],
                    message=row["message"],
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                )
                for row in reversed(rows)
            ]
        except sqlite3.Error as exc:
            self._mark_unavailable(exc)
            return self._get_recent_messages_fallback(session_id, limit)

    def get_user_messages(self, session_id: str) -> list[str]:
        """Return all user-authored messages in the session."""
        try:
            self.ensure_session(session_id)
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT message
                    FROM messages
                    WHERE session_id = ? AND role = 'user'
                    ORDER BY id ASC
                    """,
                    (session_id,),
                ).fetchall()
            return [str(row["message"]) for row in rows]
        except sqlite3.Error as exc:
            self._mark_unavailable(exc)
            return self._get_user_messages_fallback(session_id)

    def enforce_rate_limit(
        self,
        session_id: str,
        max_messages: int,
        window_seconds: int,
    ) -> None:
        """Raise if the session exceeded the configured per-minute limit."""
        cutoff = (
            datetime.now(timezone.utc) - timedelta(seconds=window_seconds)
        ).isoformat()
        try:
            self.ensure_session(session_id)
            with self._connect() as connection:
                row = connection.execute(
                    """
                    SELECT COUNT(*) AS message_count
                    FROM messages
                    WHERE session_id = ?
                      AND role = 'user'
                      AND timestamp >= ?
                    """,
                    (session_id, cutoff),
                ).fetchone()
            if row and int(row["message_count"]) >= max_messages:
                raise RateLimitExceededError(
                    "Rate limit exceeded. Please wait before sending another message."
                )
        except sqlite3.Error as exc:
            self._mark_unavailable(exc)
            self._enforce_rate_limit_fallback(
                session_id=session_id,
                max_messages=max_messages,
                window_seconds=window_seconds,
            )

    def is_escalated(self, session_id: str) -> bool:
        """Return whether the session is currently escalated."""
        try:
            self.ensure_session(session_id)
            with self._connect() as connection:
                row = connection.execute(
                    """
                    SELECT escalated
                    FROM sessions
                    WHERE session_id = ?
                    """,
                    (session_id,),
                ).fetchone()
            return bool(row["escalated"]) if row else False
        except sqlite3.Error as exc:
            self._mark_unavailable(exc)
            return self._fallback_escalated.get(session_id, False)

    def set_escalated(self, session_id: str, value: bool = True) -> None:
        """Set the escalation state for a session."""
        try:
            self.ensure_session(session_id)
            with self._connect() as connection:
                connection.execute(
                    """
                    UPDATE sessions
                    SET escalated = ?, updated_at = ?
                    WHERE session_id = ?
                    """,
                    (1 if value else 0, self._utc_now(), session_id),
                )
        except sqlite3.Error as exc:
            self._mark_unavailable(exc)
            with self._lock:
                self._ensure_session_fallback(session_id)
                self._fallback_escalated[session_id] = value

    def _ensure_session_fallback(self, session_id: str) -> None:
        """Create fallback session state if missing."""
        with self._lock:
            self._fallback_messages.setdefault(session_id, [])
            self._fallback_escalated.setdefault(session_id, False)

    def _append_message_fallback(
        self,
        session_id: str,
        role: str,
        message: str,
        timestamp: datetime,
    ) -> None:
        """Persist a message in the in-memory fallback store."""
        with self._lock:
            self._ensure_session_fallback(session_id)
            self._fallback_messages[session_id].append(
                ConversationMessage(
                    role=role,
                    message=message,
                    timestamp=timestamp,
                )
            )

    def _get_recent_messages_fallback(
        self,
        session_id: str,
        limit: int,
    ) -> list[ConversationMessage]:
        """Return the most recent fallback messages."""
        with self._lock:
            self._ensure_session_fallback(session_id)
            return list(self._fallback_messages[session_id][-limit:])

    def _get_user_messages_fallback(self, session_id: str) -> list[str]:
        """Return user messages from the fallback store."""
        with self._lock:
            self._ensure_session_fallback(session_id)
            return [
                item.message
                for item in self._fallback_messages[session_id]
                if item.role == "user"
            ]

    def _enforce_rate_limit_fallback(
        self,
        session_id: str,
        max_messages: int,
        window_seconds: int,
    ) -> None:
        """Apply rate limiting using fallback in-memory messages."""
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=window_seconds)
        with self._lock:
            self._ensure_session_fallback(session_id)
            recent_user_messages = [
                item
                for item in self._fallback_messages[session_id]
                if item.role == "user" and item.timestamp >= cutoff
            ]
        if len(recent_user_messages) >= max_messages:
            raise RateLimitExceededError(
                "Rate limit exceeded. Please wait before sending another message."
            )

    def _mark_unavailable(self, exc: sqlite3.Error) -> None:
        """Switch to fallback mode after a database error."""
        if self._db_available:
            logger.warning(
                "SQLite memory store unavailable, switching to in-memory fallback: %s",
                exc,
            )
        self._db_available = False

    def _utc_now(self) -> str:
        """Return the current UTC time in ISO-8601 form."""
        return datetime.now(timezone.utc).isoformat()
