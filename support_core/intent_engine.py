"""Universal support intent parsing with LLM-first and deterministic fallback."""

from __future__ import annotations

import json
import re
from json import JSONDecodeError

from llm_client import BaseLLMClient, LLMClientError
from models import ConversationMessage, IntentResult, ParsedIntent, VALID_INTENTS


INTENT_SYSTEM_PROMPT = """
You are a customer support intent classifier.
Return a single JSON object:
{
  "intent": "",
  "category": "",
  "parameters": {},
  "confidence": 0.0
}
Valid intents:
lookup_account
lookup_order
billing_question
refund_request
cancellation_request
update_information
create_support_ticket
faq
escalate
unknown
Return JSON only.
""".strip()


class IntentEngine:
    """Parse customer messages into a universal intent schema."""

    def __init__(self, llm_client: BaseLLMClient) -> None:
        self.llm_client = llm_client

    def parse(
        self,
        message: str,
        history: list[ConversationMessage] | None = None,
    ) -> IntentResult:
        """Parse a message without allowing malformed model output to escape."""
        llm_error: str | None = None
        try:
            raw_response = self.llm_client.generate(
                INTENT_SYSTEM_PROMPT,
                self._build_user_prompt(message, history or []),
                history=history or [],
            )
            parsed_intent = self._parse_llm_response(raw_response)
            return IntentResult(parsed_intent=parsed_intent, source="llm")
        except (LLMClientError, JSONDecodeError, ValueError, TypeError) as exc:
            llm_error = str(exc)

        fallback_intent = self._fallback_parse(message)
        return IntentResult(
            parsed_intent=fallback_intent,
            source="fallback",
            parser_error=llm_error,
        )

    def _build_user_prompt(
        self,
        message: str,
        history: list[ConversationMessage],
    ) -> str:
        """Build the prompt payload for intent classification."""
        return (
            "Classify this support request into the required JSON schema.\n"
            f"History message count: {len(history)}\n"
            f"Latest message: {message}"
        )

    def _parse_llm_response(self, raw_response: str) -> ParsedIntent:
        """Extract and validate the JSON object from a model response."""
        payload = self._extract_json_object(raw_response)
        intent = str(payload.get("intent", "unknown")).strip()
        category = str(payload.get("category", "general")).strip() or "general"
        parameters = payload.get("parameters", {})
        confidence = float(payload.get("confidence", 0.0))

        if intent not in VALID_INTENTS:
            raise ValueError(f"Invalid intent returned by LLM: {intent}")
        if not isinstance(parameters, dict):
            raise ValueError("Malformed LLM output: parameters must be a dictionary.")

        return ParsedIntent(
            intent=intent,
            category=category,
            parameters=parameters,
            confidence=max(0.0, min(confidence, 1.0)),
        )

    def _extract_json_object(self, raw_response: str) -> dict[str, object]:
        """Extract the first JSON object from a string."""
        match = re.search(r"\{.*\}", raw_response, re.DOTALL)
        if not match:
            raise JSONDecodeError("No JSON object found.", raw_response, 0)
        return json.loads(match.group(0))

    def _fallback_parse(self, message: str) -> ParsedIntent:
        """Deterministic parser for common universal support requests."""
        query = " ".join(message.strip().split())
        lowered = query.lower()

        if lowered.startswith("find account") or lowered.startswith("lookup account"):
            name = query.split(" ", 2)[2].strip() if len(query.split(" ", 2)) == 3 else ""
            return ParsedIntent(
                intent="lookup_account",
                category="account",
                parameters={"name": name},
                confidence=0.78,
            )

        if "order" in lowered and any(keyword in lowered for keyword in ("find", "lookup", "status")):
            order_match = re.search(r"(ord_[0-9]+|order\s+#?([a-z0-9_-]+))", lowered)
            order_id = ""
            if order_match:
                order_id = order_match.group(1).replace("order ", "").strip()
            return ParsedIntent(
                intent="lookup_order",
                category="order",
                parameters={"order_id": order_id} if order_id else {},
                confidence=0.74,
            )

        if "billing" in lowered or "invoice" in lowered or "charge" in lowered:
            return ParsedIntent(
                intent="billing_question",
                category="billing",
                parameters={},
                confidence=0.73,
            )

        if "refund" in lowered:
            amount = self._extract_amount(lowered)
            parameters = {"amount": amount} if amount is not None else {}
            return ParsedIntent(
                intent="refund_request",
                category="billing",
                parameters=parameters,
                confidence=0.76,
            )

        if "cancel" in lowered or "cancellation" in lowered:
            return ParsedIntent(
                intent="cancellation_request",
                category="account",
                parameters={"target": "service"},
                confidence=0.75,
            )

        if any(keyword in lowered for keyword in ("update", "change", "correct")):
            return ParsedIntent(
                intent="update_information",
                category="account",
                parameters={"updates": {}},
                confidence=0.68,
            )

        if any(keyword in lowered for keyword in ("ticket", "case", "issue")):
            return ParsedIntent(
                intent="create_support_ticket",
                category="support",
                parameters={"subject": query},
                confidence=0.72,
            )

        if any(keyword in lowered for keyword in ("how", "what", "when", "where", "faq")):
            return ParsedIntent(
                intent="faq",
                category="information",
                parameters={"topic": query},
                confidence=0.65,
            )

        if "human" in lowered or "agent" in lowered or "manager" in lowered:
            return ParsedIntent(
                intent="escalate",
                category="support",
                parameters={"reason": "customer_requested"},
                confidence=0.8,
            )

        return ParsedIntent(
            intent="unknown",
            category="general",
            parameters={"raw_query": message},
            confidence=0.2,
        )

    def _extract_amount(self, message: str) -> float | None:
        """Extract a refund amount from text if present."""
        currency_match = re.search(r"\$([0-9]+(?:\.[0-9]{1,2})?)", message)
        if currency_match:
            return float(currency_match.group(1))

        text_match = re.search(r"([0-9]+(?:\.[0-9]{1,2})?)\s*(usd|dollars?)", message)
        if text_match:
            return float(text_match.group(1))

        return None
