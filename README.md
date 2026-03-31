# Support Orchestrator Core

Support Orchestrator Core is a modular, AI-powered customer support system built with FastAPI, SQLite, and Ollama. It provides a centralized orchestration layer for multiple support channels while keeping channel-specific agents isolated and independently deployable.

The system currently supports:

- A FastAPI-based Support Orchestrator on port `9000`
- A CRM Chat Agent on port `8000`
- A CRM Email Agent invoked through a subprocess
- Persistent conversation memory backed by SQLite
- Structured Ollama chat integration via `/api/chat`
- Bounded conversation history using `HISTORY_LIMIT` and `PROMPT_HISTORY_CHAR_LIMIT`
- Timeout handling, downstream error wrapping, and simulation mode

The project is designed as a reusable template for multi-channel support automation, with clear separation between orchestration, channel handling, memory, and LLM interaction.

## 1. Project Overview

This repository implements a lightweight support automation stack for local or self-hosted deployments. The orchestrator acts as the single client-facing entrypoint and delegates work to specialized agents:

- The chat path forwards requests to the CRM Chat Agent over HTTP
- The email path invokes the CRM Email Agent as a subprocess
- The chat agent maintains persistent session memory in SQLite
- Ollama provides the local LLM runtime with structured chat messages

The result is a system that is simple to run, avoids external LLM SaaS dependencies, and remains extensible for new channels such as WhatsApp, Instagram, or web chat.

## 2. Architecture Diagram

```text
Client
  |
  v
Support Orchestrator Core :9000
  |
  +-- POST /chat  --------------------------------------+
  |                                                     |
  v                                                     |
CRM Chat Agent :8000                                    |
  |                                                     |
  +-- SQLite conversation memory                        |
  +-- bounded history assembly                          |
  +-- Ollama structured chat API :11434 (/api/chat) ---+
  |
  +-- response normalization back to orchestrator

Support Orchestrator Core :9000
  |
  +-- POST /email
        |
        v
CRM Email Agent (subprocess)
        |
        +-- Ollama local runtime :11434
        |
        +-- JSON result returned to orchestrator
```

## 3. Directory Structure

```text
.
├── README.md
├── .gitignore
├── support_orchestrator/
│   ├── app.py
│   ├── router.py
│   ├── config.py
│   ├── models.py
│   ├── requirements.txt
│   ├── README.txt
│   └── adapters/
│       ├── chat_adapter.py
│       └── email_adapter.py
└── support_core/
    ├── app.py
    ├── chat_service.py
    ├── config.py
    ├── guardrails.py
    ├── intent_engine.py
    ├── llm_client.py
    ├── memory_store.py
    ├── models.py
    ├── orchestrator.py
    ├── service_router.py
    ├── requirements.txt
    ├── README.txt
    └── adapters/
        ├── base_adapter.py
        └── mock_adapter.py
```

## 4. Features

- FastAPI-based orchestration layer for unified client access
- Separate chat and email execution paths
- Persistent conversation memory by `session_id`
- SQLite-backed session, message, and escalation storage
- Structured Ollama chat integration using `messages`
- Bounded memory injection using:
  - `HISTORY_LIMIT`
  - `PROMPT_HISTORY_CHAR_LIMIT`
- Standardized JSON responses across channels
- Timeout handling for HTTP and subprocess calls
- Structured downstream error wrapping
- Simulation mode for safe local testing
- Modular adapters for future channel expansion

## 5. How It Works

### Orchestrator

The Support Orchestrator is the public-facing entrypoint. It exposes:

- `POST /chat`
- `POST /email`
- `GET /health`

It routes requests to the correct downstream agent and normalizes responses into a predictable JSON structure.

### Chat Agent

The CRM Chat Agent is responsible for:

- receiving chat requests
- loading and saving session history
- enforcing rate limits
- evaluating guardrails
- assembling bounded history for the LLM
- calling Ollama using the structured `/api/chat` API

Conversation history includes both user and assistant messages in chronological order. The history window is bounded by message count and total character budget before being sent to Ollama.

### Email Agent

The CRM Email Agent is a CLI-based worker invoked through a subprocess. It analyzes incoming email content, calls Ollama locally, and returns structured JSON for the orchestrator to wrap and return.

### Memory

Conversation memory is stored in SQLite and keyed by `session_id`. The memory layer supports:

- session creation
- message persistence
- recent history retrieval
- escalation flags
- rate limiting

If the SQLite memory backend becomes unavailable, the chat agent can fall back to an in-memory store to avoid immediate request failure.

## 6. Installation Instructions

### Prerequisites

- Python `3.11`
- Ollama installed and running locally
- A local Ollama model pulled, such as `qwen3.5:4b`

### Create virtual environments

For the orchestrator:

```bash
cd support_orchestrator
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

For the chat agent:

```bash
cd support_core
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

For the email agent, install whatever dependencies its `support_agent.py` requires in its own environment if needed.

### Start Ollama

```bash
ollama serve
```

Pull a model if it is not already available:

```bash
ollama pull qwen3.5:4b
```

## 7. Environment Variables

### Example `.env` for `support_core`

```env
MODEL=qwen3.5:4b
OLLAMA_URL=http://127.0.0.1:11434/api/chat
REQUEST_TIMEOUT=30
SIMULATION_MODE=true
ADAPTER_TYPE=mock
HISTORY_LIMIT=10
PROMPT_HISTORY_CHAR_LIMIT=2000
RATE_LIMIT_COUNT=10
RATE_LIMIT_WINDOW_SECONDS=60
DATABASE_FILENAME=support_core.db
```

### Example `.env` for `support_orchestrator`

```env
CHAT_AGENT_URL=http://127.0.0.1:8000/chat
EMAIL_AGENT_PATH=/absolute/path/to/support_agent.py
SIMULATION_MODE=true
REQUEST_TIMEOUT=30
```

### Variable Reference

| Variable | Default | Description |
|---|---|---|
| `MODEL` | `qwen3.5:4b` | Ollama model name |
| `OLLAMA_URL` | `http://127.0.0.1:11434/api/chat` | Structured Ollama chat endpoint |
| `REQUEST_TIMEOUT` | `30` | Outbound HTTP and subprocess timeout in seconds |
| `SIMULATION_MODE` | `true` | Disables real side effects where supported |
| `ADAPTER_TYPE` | `mock` | Chat backend adapter type |
| `HISTORY_LIMIT` | `10` | Max number of recent messages considered for LLM context |
| `PROMPT_HISTORY_CHAR_LIMIT` | `2000` | Max total characters allowed across injected history |
| `RATE_LIMIT_COUNT` | `10` | Max user messages allowed within the rate limit window |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Rate limit window size |
| `DATABASE_FILENAME` | `support_core.db` | SQLite filename for chat memory |
| `CHAT_AGENT_URL` | `http://127.0.0.1:8000/chat` | Orchestrator target for chat |
| `EMAIL_AGENT_PATH` | absolute path | Orchestrator target for email subprocess |

## 8. Running the System

### Step 1: Start Ollama

```bash
ollama serve
```

### Step 2: Start the CRM Chat Agent

```bash
cd support_core
source .venv/bin/activate
python3 -m uvicorn app:app --reload --port 8000
```

Health check:

```bash
curl http://127.0.0.1:8000/health
```

### Step 3: Start the Support Orchestrator

```bash
cd support_orchestrator
source .venv/bin/activate
python3 -m uvicorn app:app --reload --port 9000
```

Health check:

```bash
curl http://127.0.0.1:9000/health
```

### Step 4: Use the Orchestrator endpoints

All clients should call the orchestrator rather than the channel agents directly.

## 9. Testing with curl

### Health check

```bash
curl http://127.0.0.1:9000/health
```

Expected response:

```json
{
  "status": "ok"
}
```

### Chat request

```bash
curl -X POST http://127.0.0.1:9000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"abc123","message":"I need a refund for order 12345."}'
```

### Follow-up chat request using the same session

```bash
curl -X POST http://127.0.0.1:9000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"abc123","message":"It arrived damaged."}'
```

### Email request

```bash
curl -X POST http://127.0.0.1:9000/email \
  -H "Content-Type: application/json" \
  -d '{"message":"I need a refund for my order."}'
```

### Validation failure example

```bash
curl -X POST http://127.0.0.1:9000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"","message":""}'
```

## 10. Development Notes

- The orchestrator and chat agent are intentionally separated. Keep orchestration concerns out of channel-specific agents.
- `support_core` uses structured Ollama chat mode via `/api/chat`.
- Conversation history includes both user and assistant messages in chronological order.
- History injection is bounded by both message count and total character budget to avoid excessive payload growth.
- SQLite is sufficient for local development and lightweight production scenarios. For higher concurrency or distributed deployment, replace the memory backend behind the same abstraction.
- Simulation mode should remain enabled during development unless downstream side effects are explicitly required.
- Timeouts and downstream failures should always be wrapped into stable JSON responses at the orchestrator layer.

## 11. Roadmap

- Add authentication and request signing for client-facing APIs
- Add structured application logging and request correlation IDs
- Add metrics and health checks for downstream dependency readiness
- Add retry and circuit-breaker behavior for transient failures
- Replace subprocess email execution with a dedicated service interface
- Add support for additional channels such as WhatsApp, Instagram, and SMS
- Add richer policy and compliance guardrails
- Add automated tests covering memory persistence and truncation behavior
- Support pluggable storage backends beyond SQLite
- Add containerization and deployment manifests

## 12. License

MIT License
