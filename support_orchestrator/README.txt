Support Orchestrator
====================

Overview
--------
support_orchestrator is a FastAPI-based central interface for customer support clients.
It standardizes access to two existing backends:

- CRM-Chatbot: /Users/tristanvalerio/support_core
- CRM-Email: /Users/tristanvalerio/support_agent_cli

The orchestrator exposes a single API surface, normalizes downstream responses, and returns structured JSON for both success and failure scenarios.


Architecture
------------
Clients
   |
   v
Support Orchestrator
   |- HTTP adapter -> support_core (/chat)
   |- Subprocess adapter -> support_agent_cli (support_agent.py)
   `- FastAPI error handlers -> standardized JSON errors

Core files:

- app.py: FastAPI entrypoint and exception handlers
- router.py: API endpoints
- config.py: environment-backed settings
- models.py: request, response, and error models
- adapters/chat_adapter.py: HTTP integration with support_core
- adapters/email_adapter.py: subprocess integration with support_agent_cli


Setup Instructions
------------------
1. Change into the project directory:
   cd /Users/tristanvalerio/support_orchestrator

2. Create and activate a Python 3.11 virtual environment:
   python3.11 -m venv .venv
   source .venv/bin/activate

3. Install dependencies:
   pip install -r requirements.txt

4. Ensure the downstream projects are available:
   - support_core should be running and reachable at the configured CHAT_AGENT_URL
   - support_agent_cli/support_agent.py should exist at the configured EMAIL_AGENT_PATH

5. Start the orchestrator:
   python3 -m uvicorn app:app --reload --port 9000


Environment Variables
---------------------
- CHAT_AGENT_URL
  Default: http://127.0.0.1:8000/chat
  Used by the HTTP chat adapter.

- EMAIL_AGENT_PATH
  Default: /Users/tristanvalerio/support_agent_cli/support_agent.py
  Used by the subprocess email adapter.

- SIMULATION_MODE
  Default: true
  Passed into the email agent subprocess environment.

- REQUEST_TIMEOUT
  Default: 30
  Timeout in seconds for outbound HTTP requests and subprocess execution.


API Endpoints
-------------
POST /chat
Request:
{
  "session_id": "string",
  "message": "string"
}

Success response:
{
  "channel": "chat",
  "reply": "...",
  "escalated": false,
  "session_id": "string",
  "source": "support_core"
}

POST /email
Request:
{
  "message": "string"
}

Success response:
{
  "channel": "email",
  "result": {
    "category": "...",
    "sentiment": "...",
    "priority": "...",
    "confidence": 0,
    "action": "...",
    "response": {
      "subject": "...",
      "body": "..."
    }
  },
  "source": "support_agent_cli"
}

GET /health
Response:
{
  "status": "ok"
}


Error Handling
--------------
All operational errors are returned as structured JSON:

{
  "error": {
    "code": "chat_timeout",
    "message": "The chat agent timed out.",
    "details": {
      "timeout_seconds": 30
    }
  }
}

Handled cases include:

- request validation failures
- chat HTTP timeouts and transport errors
- invalid downstream JSON responses
- email subprocess timeouts
- email subprocess execution failures
- non-zero subprocess exits
- unexpected internal exceptions


Example Commands
----------------
Start the Orchestrator:
python3 -m uvicorn app:app --reload --port 9000

Test Chat Endpoint:
curl -X POST http://127.0.0.1:9000/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"abc123","message":"Where is my order?"}'

Test Email Endpoint:
curl -X POST http://127.0.0.1:9000/email \
  -H "Content-Type: application/json" \
  -d '{"message":"I need a refund for my order."}'

Health Check:
curl http://127.0.0.1:9000/health


Integration Details
-------------------
- Chat integration uses HTTP POST to the configured CHAT_AGENT_URL.
- Email integration runs:
  python3.11 /Users/tristanvalerio/support_agent_cli/support_agent.py "<message>"
- The orchestrator validates required downstream fields before returning a response.
- The email adapter preserves the JSON emitted by the CRM-Email agent inside the "result" field.


Future Enhancements
-------------------
- add authentication and API keys for external clients
- add request tracing and structured logging
- add retry policies for transient downstream failures
- add metrics and readiness checks for downstream dependency status
- add async HTTP support and circuit breaking
- add additional channel adapters beyond chat and email
