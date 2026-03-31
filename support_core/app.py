"""FastAPI application entry point."""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from adapters.mock_adapter import MockSupportAdapter
from chat_service import ChatService
from config import AppConfig
from guardrails import Guardrails
from intent_engine import IntentEngine
from llm_client import create_llm_client
from memory_store import MemoryStore, RateLimitExceededError
from models import ChatRequest, ChatResponse
from orchestrator import SupportOrchestrator
from service_router import ServiceRouter


def _model_to_dict(model: ChatResponse) -> dict[str, object]:
    """Support Pydantic v1 and v2 serialization."""
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def _build_adapter(adapter_type: str) -> MockSupportAdapter:
    """Create the configured backend adapter."""
    normalized = adapter_type.strip().lower()
    if normalized == "mock":
        return MockSupportAdapter()
    raise ValueError(f"Unsupported adapter type: {adapter_type}")


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

config = AppConfig.load()
memory_store = MemoryStore(config.database_path)
chat_service = ChatService(
    memory_store=memory_store,
    history_limit=config.history_limit,
    prompt_history_char_limit=config.prompt_history_char_limit,
)
guardrails = Guardrails()
intent_engine = IntentEngine(create_llm_client(config))
service_router = ServiceRouter(_build_adapter(config.adapter_type))
orchestrator = SupportOrchestrator(
    config=config,
    chat_service=chat_service,
    guardrails=guardrails,
    intent_engine=intent_engine,
    service_router=service_router,
)

app = FastAPI(
    title="Support Core",
    version="1.0.0",
    description="Universal customer support automation framework.",
)


@app.get("/health")
def healthcheck() -> dict[str, str]:
    """Return a simple readiness response."""
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse | JSONResponse:
    """Process a support message and return a structured response."""
    try:
        return orchestrator.handle_message(
            session_id=request.session_id,
            message=request.message,
        )
    except RateLimitExceededError as exc:
        payload = ChatResponse(
            reply=str(exc),
            escalated=False,
            session_id=request.session_id,
        )
        return JSONResponse(status_code=429, content=_model_to_dict(payload))
    except Exception:
        payload = ChatResponse(
            reply=(
                "The support service could not process this request safely. "
                "Please try again shortly."
            ),
            escalated=False,
            session_id=request.session_id,
        )
        return JSONResponse(status_code=500, content=_model_to_dict(payload))
