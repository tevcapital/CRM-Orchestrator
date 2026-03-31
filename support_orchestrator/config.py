"""Application configuration for the support orchestrator."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from dotenv import load_dotenv


load_dotenv()


def _parse_bool(value: str | None, default: bool) -> bool:
    """Parse a boolean environment variable with a safe default."""
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def configure_logging() -> None:
    """Configure structured logging for the orchestrator."""
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )


@dataclass(frozen=True)
class Settings:
    """Runtime settings for downstream agent integration."""

    chat_agent_url: str
    email_agent_path: str
    simulation_mode: bool
    request_timeout: int

    @classmethod
    def load(cls) -> Settings:
        """Load settings from the environment with sensible defaults."""
        request_timeout = int(os.getenv("REQUEST_TIMEOUT", "60"))
        if request_timeout <= 0:
            raise ValueError("REQUEST_TIMEOUT must be a positive integer.")

        return cls(
            chat_agent_url=os.getenv("CHAT_AGENT_URL", "http://127.0.0.1:8000/chat"),
            email_agent_path=os.getenv(
                "EMAIL_AGENT_PATH",
                "/Users/tristanvalerio/support_agent_cli/support_agent.py",
            ),
            simulation_mode=_parse_bool(os.getenv("SIMULATION_MODE"), default=True),
            request_timeout=request_timeout,
        )
