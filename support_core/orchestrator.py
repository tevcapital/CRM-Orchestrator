"""End-to-end support orchestration."""

from __future__ import annotations

from typing import Any

from chat_service import ChatService
from config import AppConfig
from guardrails import Guardrails
from intent_engine import IntentEngine
from models import ChatResponse, ParsedIntent
from service_router import ServiceRouter


AUTOMATED_INTENTS = {
    "lookup_account",
    "lookup_order",
    "billing_question",
    "refund_request",
    "cancellation_request",
    "update_information",
    "create_support_ticket",
    "faq",
}


class SupportOrchestrator:
    """Coordinate memory, guardrails, intent parsing, routing, and replies."""

    def __init__(
        self,
        config: AppConfig,
        chat_service: ChatService,
        guardrails: Guardrails,
        intent_engine: IntentEngine,
        service_router: ServiceRouter,
    ) -> None:
        self.config = config
        self.chat_service = chat_service
        self.guardrails = guardrails
        self.intent_engine = intent_engine
        self.service_router = service_router

    def handle_message(self, session_id: str, message: str) -> ChatResponse:
        """Process a support chat message safely."""
        cleaned_message = message.strip()
        if not cleaned_message:
            return ChatResponse(
                reply="Please send a non-empty message.",
                escalated=False,
                session_id=session_id,
            )

        self.chat_service.enforce_rate_limit(
            session_id=session_id,
            max_messages=self.config.rate_limit_count,
            window_seconds=self.config.rate_limit_window_seconds,
        )
        self.chat_service.store_user_message(session_id, cleaned_message)

        if self.chat_service.is_escalated(session_id):
            reply = (
                "This conversation has already been escalated to a human support "
                "specialist. Further automation is disabled for this session."
            )
            self.chat_service.store_assistant_message(session_id, reply)
            return ChatResponse(reply=reply, escalated=True, session_id=session_id)

        prior_user_messages = self.chat_service.get_prior_user_messages(session_id)
        guardrail_result = self.guardrails.evaluate(cleaned_message, prior_user_messages)
        if guardrail_result.escalated:
            self.chat_service.set_escalated(session_id, True)
            reply = guardrail_result.reply or (
                "I’m escalating this conversation to a human support specialist."
            )
            self.chat_service.store_assistant_message(session_id, reply)
            return ChatResponse(reply=reply, escalated=True, session_id=session_id)

        recent_messages = self.chat_service.get_history_for_llm(session_id)
        intent_result = self.intent_engine.parse(cleaned_message, recent_messages)
        parsed_intent = intent_result.parsed_intent

        if parsed_intent.intent == "escalate":
            self.chat_service.set_escalated(session_id, True)
            reply = (
                "I’m escalating this conversation to a human support specialist "
                "as requested."
            )
            self.chat_service.store_assistant_message(session_id, reply)
            return ChatResponse(reply=reply, escalated=True, session_id=session_id)

        reply = self._build_reply(parsed_intent, recent_messages)
        if parsed_intent.intent in AUTOMATED_INTENTS:
            backend_result = self.service_router.route(
                parsed_intent=parsed_intent,
                simulation_mode=self.config.simulation_mode,
            )
            reply = self._append_backend_summary(reply, backend_result)

        self.chat_service.store_assistant_message(session_id, reply)
        return ChatResponse(reply=reply, escalated=False, session_id=session_id)

    def _build_reply(
        self,
        parsed_intent: ParsedIntent,
        history: list[Any],
    ) -> str:
        """Create a natural reply before or alongside backend routing."""
        if parsed_intent.intent == "lookup_account":
            return "I’m checking the account details now."
        if parsed_intent.intent == "lookup_order":
            return "I’m checking the order details now."
        if parsed_intent.intent == "billing_question":
            return "I’m reviewing the billing information now."
        if parsed_intent.intent == "refund_request":
            return "I’m reviewing the refund request now."
        if parsed_intent.intent == "cancellation_request":
            return "I’m reviewing the cancellation request now."
        if parsed_intent.intent == "update_information":
            return "I’m reviewing the requested information update now."
        if parsed_intent.intent == "create_support_ticket":
            return "I’m creating a support ticket for this request."
        if parsed_intent.intent == "faq":
            return "Here is the most relevant support information I can provide."
        return (
            "I can help with account lookups, order checks, billing questions, "
            "refunds, cancellations, updates, tickets, and general FAQs."
        )

    def _append_backend_summary(
        self,
        reply: str,
        backend_result: dict[str, object],
    ) -> str:
        """Convert adapter output into a concise reply."""
        status = str(backend_result.get("status", "")).lower()

        if status == "simulated":
            action = backend_result.get("action", {})
            intent = action.get("intent", "request") if isinstance(action, dict) else "request"
            return (
                f"{reply} Simulation mode is on, so I did not apply changes. "
                f"Intended action: {intent}."
            )

        if status == "ignored":
            return f"{reply} No backend action was needed."

        if "accounts" in backend_result:
            accounts = backend_result["accounts"]
            if isinstance(accounts, list) and accounts:
                names = ", ".join(str(item.get("name", "Unknown")) for item in accounts[:3])
                return f"{reply} I found {len(accounts)} account record(s): {names}."
            return f"{reply} I did not find a matching account."

        if "orders" in backend_result:
            orders = backend_result["orders"]
            if isinstance(orders, list) and orders:
                order_ids = ", ".join(str(item.get("id", "Unknown")) for item in orders[:3])
                return f"{reply} I found {len(orders)} order record(s): {order_ids}."
            return f"{reply} I did not find a matching order."

        if "billing_records" in backend_result:
            records = backend_result["billing_records"]
            if isinstance(records, list) and records:
                return f"{reply} I found {len(records)} billing record(s) for review."
            return f"{reply} I did not find billing records that match this request."

        if "refund_request" in backend_result:
            refund = backend_result["refund_request"]
            if isinstance(refund, dict):
                amount = refund.get("amount", 0.0)
                return f"{reply} The refund request for ${amount} has been submitted."

        if "cancellation" in backend_result:
            cancellation = backend_result["cancellation"]
            if isinstance(cancellation, dict):
                target = cancellation.get("target", "service")
                return f"{reply} The cancellation request for {target} has been recorded."

        if "updated" in backend_result:
            return f"{reply} The information update request has been recorded."

        if "ticket" in backend_result:
            ticket = backend_result["ticket"]
            if isinstance(ticket, dict):
                ticket_id = ticket.get("id", "unknown")
                return f"{reply} Your support ticket has been created with ID {ticket_id}."

        if "faq" in backend_result:
            faq = backend_result["faq"]
            if isinstance(faq, dict):
                answer = str(faq.get("answer", "General support information is available."))
                return f"{reply} {answer}"

        return reply
