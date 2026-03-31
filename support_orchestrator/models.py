"""Pydantic models for orchestrator requests and responses."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Request body for chat routing."""

    session_id: str = Field(..., min_length=1, max_length=128)
    message: str = Field(..., min_length=1, max_length=4000)


class EmailRequest(BaseModel):
    """Request body for email routing."""

    message: str = Field(..., min_length=1, max_length=12000)


class ChatResponse(BaseModel):
    """Standardized response for chat requests."""

    channel: str = "chat"
    reply: str
    escalated: bool
    session_id: str
    source: str = "support_core"


class EmailResponse(BaseModel):
    """Standardized response for email requests."""

    channel: str = "email"
    result: dict[str, Any]
    source: str = "support_agent_cli"


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str = "ok"


class ErrorDetail(BaseModel):
    """Structured error detail."""

    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    """Structured error response envelope."""

    error: ErrorDetail
