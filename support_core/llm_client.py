"""Provider-agnostic LLM client abstractions."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from typing import Any
from urllib import error, request

from config import AppConfig
from models import ConversationMessage


logger = logging.getLogger(__name__)


class LLMClientError(RuntimeError):
    """Raised when the configured LLM backend fails."""


class BaseLLMClient(ABC):
    """Abstract interface for LLM providers."""

    @abstractmethod
    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: list[ConversationMessage] | None = None,
    ) -> str:
        """Generate a raw text response."""


class OllamaLLMClient(BaseLLMClient):
    """Ollama-backed LLM client over HTTP."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        history: list[ConversationMessage] | None = None,
    ) -> str:
        """Send a structured chat request to Ollama and return the raw text response."""
        messages = self._build_messages(
            system_prompt=system_prompt,
            history=history or [],
            latest_message=user_prompt,
        )
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.2},
        }
        payload_text = json.dumps(payload)
        logger.info(
            "Sending Ollama chat request with %s history message(s), %s total message(s), payload size %s characters.",
            max(0, len(messages) - 2),
            len(messages),
            len(payload_text),
        )

        http_request = request.Request(
            self.config.ollama_url,
            data=payload_text.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with request.urlopen(
                http_request,
                timeout=self.config.request_timeout,
            ) as response:
                raw_body = response.read().decode("utf-8")
        except (error.URLError, TimeoutError, OSError) as exc:
            raise LLMClientError(f"Ollama request failed: {exc}") from exc

        try:
            response_payload = json.loads(raw_body)
        except json.JSONDecodeError as exc:
            raise LLMClientError("Ollama returned invalid JSON.") from exc

        message = response_payload.get("message")
        if not isinstance(message, dict):
            raise LLMClientError("Ollama returned an invalid chat payload.")

        text = str(message.get("content", "")).strip()
        if not text:
            raise LLMClientError("Ollama returned an empty response.")
        return text

    def _build_messages(
        self,
        system_prompt: str,
        history: list[ConversationMessage],
        latest_message: str,
    ) -> list[dict[str, str]]:
        """Build structured chat messages for Ollama."""
        bounded_history = self._bounded_history(history)
        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": system_prompt.strip(),
            }
        ]

        for item in bounded_history:
            messages.append(
                {
                    "role": self._normalize_role(item.role),
                    "content": self._normalize_content(item.message),
                }
            )

        messages.append(
            {
                "role": "user",
                "content": self._normalize_content(latest_message),
            }
        )
        return messages

    def _bounded_history(
        self,
        history: list[ConversationMessage],
    ) -> list[ConversationMessage]:
        """Return bounded history in chronological order."""
        if not history or self.config.history_limit <= 0:
            return []

        recent_history = [
            item
            for item in history[-self.config.history_limit :]
            if self._normalize_content(item.message)
        ]
        if not recent_history or self.config.prompt_history_char_limit <= 0:
            return []

        selected: list[ConversationMessage] = []
        total_chars = 0

        for item in reversed(recent_history):
            normalized_content = self._normalize_content(item.message)
            content_length = len(normalized_content)

            if not selected and content_length > self.config.prompt_history_char_limit:
                truncated_content = normalized_content[-self.config.prompt_history_char_limit :]
                selected.append(
                    ConversationMessage(
                        role=item.role,
                        message=truncated_content,
                        timestamp=item.timestamp,
                    )
                )
                break

            if selected and total_chars + content_length > self.config.prompt_history_char_limit:
                break

            selected.append(
                ConversationMessage(
                    role=item.role,
                    message=normalized_content,
                    timestamp=item.timestamp,
                )
            )
            total_chars += content_length

        selected.reverse()
        return selected

    def _normalize_role(self, role: str) -> str:
        """Map stored roles to Ollama chat roles."""
        normalized = role.strip().lower()
        if normalized == "assistant":
            return "assistant"
        if normalized == "system":
            return "system"
        return "user"

    def _normalize_content(self, content: str) -> str:
        """Normalize whitespace for chat message content."""
        return " ".join(content.strip().split())


def create_llm_client(config: AppConfig) -> BaseLLMClient:
    """Create the configured LLM client."""
    return OllamaLLMClient(config)
