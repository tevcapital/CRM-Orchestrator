"""Subprocess adapter for the CRM email agent."""

from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Any

from adapters.chat_adapter import AdapterError


logger = logging.getLogger(__name__)


class EmailAdapter:
    """Execute the support email agent as a subprocess."""

    def __init__(self, script_path: str, timeout: int, simulation_mode: bool) -> None:
        self.script_path = Path(script_path)
        self.timeout = timeout
        self.simulation_mode = simulation_mode

    def process_message(self, message: str) -> dict[str, Any]:
        """Run the email agent and return a standardized response."""
        if not self.script_path.is_file():
            logger.error("Email agent script not found: %s", self.script_path)
            raise AdapterError(
                "The email agent script was not found.",
                code="email_missing_script",
                status_code=500,
                details={"path": str(self.script_path)},
            )

        logger.info(
            "Executing email agent: %s (timeout=%ds)",
            self.script_path,
            self.timeout,
        )

        env = os.environ.copy()
        env["SIMULATION_MODE"] = str(self.simulation_mode).lower()
        command = ["python3.11", str(self.script_path), message]

        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            logger.error("Email agent timed out: %s", self.script_path)
            raise AdapterError(
                "The email agent timed out.",
                code="email_timeout",
                status_code=504,
                details={"path": str(self.script_path), "timeout_seconds": self.timeout},
            ) from exc
        except OSError as exc:
            logger.error("Email agent execution failed: %s", str(exc))
            raise AdapterError(
                "The email agent could not be executed.",
                code="email_execution_failed",
                status_code=500,
                details={"path": str(self.script_path)},
            ) from exc

        cleaned_stdout = completed.stdout.strip()
        payload = self._parse_stdout(cleaned_stdout) if cleaned_stdout else None

        if completed.returncode != 0:
            logger.error("Email agent failed with return code %d", completed.returncode)
            raise AdapterError(
                "The email agent exited with a failure status.",
                code="email_process_failed",
                status_code=502,
                details={
                    "returncode": completed.returncode,
                    "stdout": payload if payload is not None else cleaned_stdout,
                    "stderr": completed.stderr.strip(),
                },
            )

        if payload is None:
            logger.error("Email agent returned no output")
            raise AdapterError(
                "The email agent returned empty output.",
                code="email_empty_output",
                status_code=502,
                details={"path": str(self.script_path)},
            )

        if isinstance(payload, dict) and "error" in payload:
            logger.error("Email agent returned application error: %s", payload["error"])
            raise AdapterError(
                "The email agent returned an application error.",
                code="email_agent_error",
                status_code=502,
                details={"payload": payload},
            )

        logger.info("Email agent processing successful")
        return {
            "channel": "email",
            "result": payload,
            "source": "support_agent_cli",
        }

    def _parse_stdout(self, stdout: str) -> dict[str, Any]:
        """Parse the email agent stdout as JSON."""
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError as exc:
            logger.error("Email agent returned invalid JSON: %s", stdout[:100])
            raise AdapterError(
                "The email agent returned invalid JSON.",
                code="email_invalid_json",
                status_code=502,
                details={"stdout": stdout},
            ) from exc

        if not isinstance(payload, dict):
            logger.error("Email agent returned non-dict payload")
            raise AdapterError(
                "The email agent returned an unexpected payload type.",
                code="email_invalid_payload",
                status_code=502,
                details={"payload": payload},
            )

        return payload
