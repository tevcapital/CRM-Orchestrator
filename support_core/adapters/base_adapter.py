"""Base adapter interface for pluggable support backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BaseSupportAdapter(ABC):
    """Abstract adapter for any support backend."""

    @abstractmethod
    def handle(
        self,
        intent: str,
        parameters: dict[str, Any],
        simulation_mode: bool,
    ) -> dict[str, Any]:
        """Handle a universal support intent."""
