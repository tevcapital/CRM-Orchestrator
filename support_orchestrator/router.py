"""API routes for the support orchestrator."""

from __future__ import annotations

from fastapi import APIRouter

from adapters.chat_adapter import ChatAdapter
from adapters.email_adapter import EmailAdapter
from models import ChatRequest, ChatResponse, EmailRequest, EmailResponse, HealthResponse


def create_router(
    chat_adapter: ChatAdapter,
    email_adapter: EmailAdapter,
) -> APIRouter:
    """Build the application router with injected adapters."""
    router = APIRouter()

    @router.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        """Return a simple health check response."""
        return HealthResponse()

    @router.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        """Route a chat message to the CRM chatbot."""
        result = chat_adapter.send_message(
            session_id=request.session_id,
            message=request.message,
        )
        return ChatResponse(**result)

    @router.post("/email", response_model=EmailResponse)
    def email(request: EmailRequest) -> EmailResponse:
        """Route an email message to the CRM email agent."""
        result = email_adapter.process_message(request.message)
        return EmailResponse(**result)

    return router
