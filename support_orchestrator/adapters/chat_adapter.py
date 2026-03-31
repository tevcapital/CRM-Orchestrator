"""HTTP adapter for the CRM chatbot service."""

from __future__ import annotations

import logging
from typing import Any

import requests
from requests import Response
from requests.exceptions import RequestException, Timeout


logger = logging.getLogger(__name__)


class AdapterError(Exception):
    """Base class for orchestrator adapter failures."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        status_code: int,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class ChatAdapter:
    """Send chat requests to the support_core service over HTTP."""

    def __init__(self, base_url: str, timeout: int) -> None:
        self.base_url = base_url
        self.timeout = timeout

    def send_message(self, session_id: str, message: str) -> dict[str, Any]:
        """Send a message to the downstream chat service."""
        payload = {"session_id": session_id, "message": message}

        logger.info(
            "Sending chat request to %s (timeout=%ds)",
            self.base_url,
            self.timeout,
        )

        try:
            response = requests.post(
                self.base_url,
                json=payload,
                timeout=self.timeout,
            )
        except Timeout as exc:
            logger.error("Chat agent timed out: %s", self.base_url)
            raise AdapterError(
                "The chat agent timed out.",
                code="chat_timeout",
                status_code=504,
                details={"url": self.base_url, "timeout_seconds": self.timeout},
            ) from exc
        except RequestException as exc:
            logger.error("Chat agent unreachable: %s - %s", self.base_url, str(exc))
            raise AdapterError(
                "The chat agent could not be reached.",
                code="chat_unavailable",
                status_code=502,
                details={"url": self.base_url, "error": str(exc)},
            ) from exc

        return self._parse_response(response)

    def _parse_response(self, response: Response) -> dict[str, Any]:
        """Validate and normalize the downstream chat response."""
        try:
            payload = response.json()
        except ValueError as exc:
            logger.error(
                "Chat agent returned invalid JSON. Status: %d",
                response.status_code,
            )
            raise AdapterError(
                "The chat agent returned invalid JSON.",
                code="chat_invalid_json",
                status_code=502,
                details={"status_code": response.status_code},
            ) from exc

        if response.status_code >= 400:
            logger.error(
                "Chat agent returned error status: %d",
                response.status_code,
            )
            raise AdapterError(
                "The chat agent returned an error response.",
                code="chat_error",
                status_code=502,
                details={
                    "status_code": response.status_code,
                    "payload": payload,
                },
            )

        reply = str(payload.get("reply", "")).strip()
        escalated = bool(payload.get("escalated", False))
        session_id = str(payload.get("session_id", "")).strip()

        if not reply or not session_id:
            logger.error("Chat agent response missing required fields")
            raise AdapterError(
                "The chat agent response is missing required fields.",
                code="chat_invalid_payload",
                status_code=502,
                details={"payload": payload},
            )

        logger.info("Chat request successful for session %s", session_id)
        return {
            "channel": "chat",
            "reply": reply,
            "escalated": escalated,
            "session_id": session_id,
            "source": "support_core",
        }
