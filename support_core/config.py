"""Environment-driven configuration for the support automation framework."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv(*args: object, **kwargs: object) -> bool:
        """Fallback when python-dotenv is not installed."""
        return False


def _to_bool(value: str | None, default: bool) -> bool:
    """Convert a text environment value to a boolean."""
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class AppConfig:
    """Runtime configuration for the support engine."""

    model: str = "qwen3.5:4b"
    ollama_url: str = "http://localhost:11434/api/generate"
    request_timeout: int = 30
    simulation_mode: bool = True
    adapter_type: str = "mock"
    history_limit: int = 10
    prompt_history_char_limit: int = 2000
    rate_limit_count: int = 10
    rate_limit_window_seconds: int = 60
    database_filename: str = "support_core.db"

    @classmethod
    def load(cls) -> "AppConfig":
        """Load configuration from environment variables."""
        load_dotenv(override=False)
        return cls(
            model=os.getenv("MODEL", "qwen3.5:4b"),
            ollama_url=os.getenv(
                "OLLAMA_URL",
                "http://localhost:11434/api/generate",
            ),
            request_timeout=int(os.getenv("REQUEST_TIMEOUT", "30")),
            simulation_mode=_to_bool(os.getenv("SIMULATION_MODE"), True),
            adapter_type=os.getenv("ADAPTER_TYPE", "mock"),
            history_limit=int(os.getenv("HISTORY_LIMIT", "10")),
            prompt_history_char_limit=int(
                os.getenv("PROMPT_HISTORY_CHAR_LIMIT", "2000")
            ),
            rate_limit_count=int(os.getenv("RATE_LIMIT_COUNT", "10")),
            rate_limit_window_seconds=int(
                os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")
            ),
            database_filename=os.getenv("DATABASE_FILENAME", "support_core.db"),
        )

    @property
    def database_path(self) -> Path:
        """Return the resolved SQLite database path."""
        return (Path(__file__).resolve().parent / self.database_filename).resolve()
