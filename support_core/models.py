"""Pydantic models for the support automation framework."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


VALID_INTENTS = {
    "lookup_account",
    "lookup_order",
    "billing_question",
    "refund_request",
    "cancellation_request",
    "update_information",
    "create_support_ticket",
    "faq",
    "escalate",
    "unknown",
}


class ChatRequest(BaseModel):
    """Request body for the chat endpoint."""

    session_id: str = Field(..., min_length=1, max_length=128)
    message: str = Field(..., min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    """Response body for the chat endpoint."""

    reply: str
    escalated: bool
    session_id: str


class ConversationMessage(BaseModel):
    """Stored message record for a session."""

    role: str
    message: str
    timestamp: datetime


class ParsedIntent(BaseModel):
    """Universal support intent schema."""

    intent: str
    category: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    confidence: float = 0.0


class IntentResult(BaseModel):
    """Normalized intent-engine result."""

    parsed_intent: ParsedIntent
    source: str
    parser_error: Optional[str] = None


class GuardrailResult(BaseModel):
    """Outcome of guardrail evaluation."""

    escalated: bool
    reason: Optional[str] = None
    reply: Optional[str] = None
