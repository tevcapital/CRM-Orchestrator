"""Conversation memory orchestration for chat sessions."""

from __future__ import annotations

import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from memory_store import MemoryStore
from models import ConversationMessage


logger = logging.getLogger(__name__)


class ChatService:
    """Persist chat messages and assemble bounded LLM conversation context."""

    def __init__(
        self,
        memory_store: MemoryStore,
        history_limit: int,
        prompt_history_char_limit: int,
    ) -> None:
        self.memory_store = memory_store
        self.history_limit = max(1, history_limit)
        self.prompt_history_char_limit = max(250, prompt_history_char_limit)

    def enforce_rate_limit(
        self,
        session_id: str,
        max_messages: int,
        window_seconds: int,
    ) -> None:
        """Raise if a session exceeds the configured message rate."""
        self.memory_store.enforce_rate_limit(session_id, max_messages, window_seconds)

    def store_user_message(self, session_id: str, message: str) -> None:
        """Persist a user-authored chat message."""
        self.memory_store.append_message(session_id, "user", message)

    def store_assistant_message(self, session_id: str, message: str) -> None:
        """Persist an assistant-authored chat message."""
        self.memory_store.append_message(session_id, "assistant", message)

    def is_escalated(self, session_id: str) -> bool:
        """Return whether the current session is escalated."""
        return self.memory_store.is_escalated(session_id)

    def set_escalated(self, session_id: str, value: bool = True) -> None:
        """Set the session escalation state."""
        self.memory_store.set_escalated(session_id, value)

    def get_prior_user_messages(self, session_id: str) -> list[str]:
        """Return user-authored messages except for the newest one."""
        messages = self.memory_store.get_user_messages(session_id)
        return messages[:-1]

    def get_history_for_llm(self, session_id: str) -> list[ConversationMessage]:
        """Return the recent session history, truncated for prompt safety."""
        messages = self.memory_store.get_recent_messages(
            session_id=session_id,
            limit=self.history_limit,
        )
        trimmed_messages = self._truncate_messages(messages)
        self._log_history(session_id, trimmed_messages)
        return trimmed_messages

    def _truncate_messages(
        self,
        messages: list[ConversationMessage],
    ) -> list[ConversationMessage]:
        """Keep the newest messages while staying within the prompt budget."""
        if not messages:
            return []

        selected: list[ConversationMessage] = []
        total_chars = 0

        for item in reversed(messages):
            rendered = self._render_message(item)
            rendered_length = len(rendered)

            if not selected and rendered_length > self.prompt_history_char_limit:
                prefix = "[truncated] "
                available_chars = max(1, self.prompt_history_char_limit - len(prefix))
                truncated_text = item.message[-available_chars:]
                selected.append(
                    ConversationMessage(
                        role=item.role,
                        message=f"{prefix}{truncated_text}",
                        timestamp=item.timestamp,
                    )
                )
                break

            if selected and total_chars + rendered_length > self.prompt_history_char_limit:
                break

            selected.append(item)
            total_chars += rendered_length

        selected.reverse()
        return selected

    def _render_message(self, message: ConversationMessage) -> str:
        """Render a message in the same format used for LLM context."""
        return f"{message.role}: {message.message}"

    def _log_history(
        self,
        session_id: str,
        messages: list[ConversationMessage],
    ) -> None:
        """Emit compact debug logs for the assembled history window."""
        if not logger.isEnabledFor(logging.DEBUG):
            return

        preview_messages = messages[-2:]
        preview = [
            f"{item.role}={item.message[:80].replace(chr(10), ' ')}"
            for item in preview_messages
        ]
        total_chars = sum(len(self._render_message(item)) for item in messages)
        logger.info(
            "Assembled conversation history for session %s with %s message(s) and %s char(s): %s",
            session_id,
            len(messages),
            total_chars,
            " | ".join(preview) if preview else "no history",
        )


def example_memory_sequence() -> dict[str, object]:
    """Return an example showing follow-up messages pulling prior context."""
    with TemporaryDirectory() as temp_dir:
        memory_store = MemoryStore(Path(temp_dir) / "memory.db")
        chat_service = ChatService(
            memory_store=memory_store,
            history_limit=10,
            prompt_history_char_limit=400,
        )

        session_id = "demo-session"
        chat_service.store_user_message(
            session_id,
            "I need a refund for order ORD-1001 because it arrived damaged.",
        )
        chat_service.store_assistant_message(
            session_id,
            "I can help with that refund request. Please confirm the order number.",
        )
        chat_service.store_user_message(
            session_id,
            "Yes, it is the same order from my previous message.",
        )

        history = chat_service.get_history_for_llm(session_id)
        return {
            "session_id": session_id,
            "history_count": len(history),
            "history": [f"{item.role}: {item.message}" for item in history],
        }


def test_chat_service_memory_context() -> None:
    """Sanity check that recent context includes earlier refund messages."""
    example = example_memory_sequence()
    history = example["history"]
    assert isinstance(history, list)
    assert any("refund" in item.lower() for item in history)
    assert any("same order" in item.lower() for item in history)
