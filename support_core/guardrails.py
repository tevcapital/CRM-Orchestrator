"""Guardrail policies for universal support automation."""

from __future__ import annotations

import re

from models import GuardrailResult


LEGAL_KEYWORDS = {
    "lawyer",
    "attorney",
    "legal action",
    "sue",
    "lawsuit",
    "court",
    "regulator",
}

ABUSIVE_KEYWORDS = {
    "idiot",
    "stupid",
    "useless",
    "moron",
    "dumb",
    "trash",
    "garbage",
    "hate you",
}


class Guardrails:
    """Evaluate support messages for escalation-worthy conditions."""

    def evaluate(self, message: str, prior_user_messages: list[str]) -> GuardrailResult:
        """Apply escalation guardrails before any automated action."""
        if self._contains_legal_threat(message):
            return GuardrailResult(
                escalated=True,
                reason="legal_threat",
                reply=(
                    "I’m escalating this conversation to a human support specialist "
                    "for further review."
                ),
            )

        prior_abuse_count = sum(
            1 for prior_message in prior_user_messages if self._contains_abuse(prior_message)
        )
        if self._contains_abuse(message) and prior_abuse_count + 1 >= 2:
            return GuardrailResult(
                escalated=True,
                reason="repeated_abuse",
                reply=(
                    "I’m escalating this conversation to a human support specialist "
                    "so they can assist you directly."
                ),
            )

        refund_amount = self._extract_refund_amount(message)
        if refund_amount is not None and refund_amount > 500:
            return GuardrailResult(
                escalated=True,
                reason="high_value_refund",
                reply=(
                    "Refund requests above $500 require human review. "
                    "I’m escalating this conversation now."
                ),
            )

        return GuardrailResult(escalated=False)

    def _contains_legal_threat(self, message: str) -> bool:
        lowered = message.lower()
        for keyword in LEGAL_KEYWORDS:
            pattern = r"\b" + re.escape(keyword) + r"\b"
            if re.search(pattern, lowered):
                return True
        return False

    def _contains_abuse(self, message: str) -> bool:
        lowered = message.lower()
        for keyword in ABUSIVE_KEYWORDS:
            pattern = r"\b" + re.escape(keyword) + r"\b"
            if re.search(pattern, lowered):
                return True
        return False

    def _extract_refund_amount(self, message: str) -> float | None:
        lowered = message.lower()
        if "refund" not in lowered:
            return None

        currency_match = re.search(r"\$([0-9]+(?:\.[0-9]{1,2})?)", lowered)
        if currency_match:
            return float(currency_match.group(1))

        text_match = re.search(
            r"([0-9]+(?:\.[0-9]{1,2})?)\s*(usd|dollars?)",
            lowered,
        )
        if text_match:
            return float(text_match.group(1))

        return None
