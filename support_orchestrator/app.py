"""FastAPI entry point for the central support orchestrator."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from adapters.chat_adapter import AdapterError, ChatAdapter
from adapters.email_adapter import EmailAdapter
from config import Settings, configure_logging
from models import ErrorDetail, ErrorResponse
from router import create_router


logger = logging.getLogger(__name__)


def _error_content(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Serialize the shared error response payload."""
    payload = ErrorResponse(
        error=ErrorDetail(code=code, message=message, details=details),
    )
    if hasattr(payload, "model_dump"):
        return payload.model_dump()
    return payload.dict()


configure_logging()
settings = Settings.load()

chat_adapter = ChatAdapter(
    base_url=settings.chat_agent_url,
    timeout=settings.request_timeout,
)
email_adapter = EmailAdapter(
    script_path=settings.email_agent_path,
    timeout=settings.request_timeout,
    simulation_mode=settings.simulation_mode,
)

app = FastAPI(
    title="Support Orchestrator",
    version="1.0.0",
    description="Central orchestration service for support_core and support_agent_cli.",
)
app.include_router(create_router(chat_adapter=chat_adapter, email_adapter=email_adapter))


@app.exception_handler(AdapterError)
async def adapter_error_handler(_: Request, exc: AdapterError) -> JSONResponse:
    """Return structured downstream integration errors."""
    logger.warning("Adapter error occurred: %s (code=%s)", str(exc), exc.code)
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_content(exc.code, str(exc), exc.details),
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    _: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return structured validation errors."""
    logger.warning("Validation error: %s", str(exc))
    return JSONResponse(
        status_code=422,
        content=_error_content(
            "validation_error",
            "The request payload is invalid.",
            {"errors": exc.errors()},
        ),
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """Return a safe structured response for unexpected failures."""
    logger.exception("An unhandled exception occurred")
    return JSONResponse(
        status_code=500,
        content=_error_content(
            "internal_error",
            "The orchestrator encountered an unexpected error.",
            {"error_type": exc.__class__.__name__},
        ),
    )
