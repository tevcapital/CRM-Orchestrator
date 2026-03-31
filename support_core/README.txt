Support Core
============

Overview
--------
Support Core is a reusable customer support automation framework built with
Python, FastAPI, SQLite, and a provider-agnostic LLM layer. It is designed as a
universal template, so it does not assume CRM, ecommerce, SaaS, or any other
industry-specific backend.

The framework accepts chat requests over HTTP, stores session history in
SQLite, applies guardrails before automation, classifies messages into a
universal intent schema, and routes actions through pluggable backend adapters.

Architecture
------------
Request flow:

Customer
  -> FastAPI (`app.py`)
  -> `SupportOrchestrator`
  -> `IntentEngine`
  -> `ServiceRouter`
  -> Adapter (`adapters/`)

Core modules:

- `app.py`
  FastAPI entry point and dependency wiring.

- `orchestrator.py`
  Main orchestration layer for memory, guardrails, intent parsing, adapter
  routing, and response generation.

- `intent_engine.py`
  LLM-first intent classification with deterministic fallback and strict JSON
  parsing.

- `guardrails.py`
  Escalation rules for legal threats, repeated abusive language, and refund
  requests above $500.

- `memory_store.py`
  SQLite storage for conversation history, escalation flags, and per-session
  rate limiting.

- `service_router.py`
  Generic router that forwards parsed intents to the configured adapter.

- `llm_client.py`
  Provider-agnostic LLM transport layer using Ollama by default.

- `config.py`
  Environment-based application configuration.

- `models.py`
  Pydantic request, response, and internal models.

- `adapters/base_adapter.py`
  Contract for new backend integrations.

- `adapters/mock_adapter.py`
  In-memory adapter for local testing without external systems.

Universal Intent Schema
-----------------------
All classification results use this schema:

{
  "intent": "",
  "category": "",
  "parameters": {},
  "confidence": 0.0
}

Supported intents:

- `lookup_account`
- `lookup_order`
- `billing_question`
- `refund_request`
- `cancellation_request`
- `update_information`
- `create_support_ticket`
- `faq`
- `escalate`
- `unknown`

Adapter System
--------------
Support Core is backend-agnostic. Integrations live in the `adapters/`
directory and must implement the `BaseSupportAdapter` interface:

```python
class BaseSupportAdapter:
    def handle(self, intent: str, parameters: dict, simulation_mode: bool) -> dict:
        raise NotImplementedError
```

The included `MockSupportAdapter` simulates:

- Accounts
- Orders
- Billing records
- Support tickets

This allows end-to-end testing without any external service.

How to create a new adapter:

1. Add a new file in `adapters/`, for example `erp_adapter.py`.
2. Inherit from `BaseSupportAdapter`.
3. Implement `handle(intent, parameters, simulation_mode)`.
4. Update `_build_adapter()` in `app.py` so `ADAPTER_TYPE` can select it.

Features
--------
- FastAPI HTTP API
- SQLite-based session memory
- Last 10 messages loaded for context
- Escalation flags stored per session
- Escalated sessions locked from further automation
- Rate limit of 10 user messages per session per minute
- LLM-first classification with deterministic fallback
- Strict JSON extraction and malformed-output handling
- Pluggable adapter architecture
- Simulation mode for safe testing

Guardrails
----------
The framework escalates automatically when:

- legal threats are detected
- abusive language occurs two or more times in a session
- a refund request above $500 is detected

When escalation happens:

- the session is flagged
- automation stops
- later requests in that session return a safe escalation response

Configuration
-------------
Environment variables:

- `MODEL`
- `OLLAMA_URL`
- `REQUEST_TIMEOUT`
- `SIMULATION_MODE`
- `ADAPTER_TYPE`

Example `.env` file:

MODEL=qwen3.5:4b
OLLAMA_URL=http://localhost:11434/api/generate
REQUEST_TIMEOUT=30
SIMULATION_MODE=true
ADAPTER_TYPE=mock

Setup Instructions
------------------
1. Use Python 3.11.
2. Change into the project directory:

   cd /Users/tristanvalerio/support_core

3. Install dependencies:

   pip install -r requirements.txt

How to Run the Server
---------------------
Start the API with:

   python3 -m uvicorn app:app --reload

Example curl Requests
---------------------
Lookup account:

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "demo-session",
    "message": "Find account Jordan Lee"
  }'
```

Lookup order:

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "demo-session",
    "message": "Check order ord_1001"
  }'
```

Create support ticket:

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "demo-session",
    "message": "Please open a support ticket for my shipping issue"
  }'
```

Refund request:

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "demo-session",
    "message": "I need a refund for $45"
  }'
```

Notes
-----
- SQLite data is stored in `support_core.db` in this directory.
- If Ollama is unavailable, the framework falls back to deterministic parsing.
- The API is designed not to crash on malformed model output.
