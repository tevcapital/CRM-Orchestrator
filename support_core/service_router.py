"""Generic service router for support adapters."""

from __future__ import annotations

from adapters.base_adapter import BaseSupportAdapter
from models import ParsedIntent


class ServiceRouter:
    """Route parsed intents to the configured backend adapter."""

    def __init__(self, adapter: BaseSupportAdapter) -> None:
        self.adapter = adapter

    def route(
        self,
        parsed_intent: ParsedIntent,
        simulation_mode: bool,
    ) -> dict[str, object]:
        """Route an intent to the adapter."""
        return self.adapter.handle(
            intent=parsed_intent.intent,
            parameters=parsed_intent.parameters,
            simulation_mode=simulation_mode,
        )
