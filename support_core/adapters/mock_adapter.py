"""Mock adapter that simulates generic support operations."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from adapters.base_adapter import BaseSupportAdapter


class MockSupportAdapter(BaseSupportAdapter):
    """In-memory adapter for testing without external systems."""

    def __init__(self) -> None:
        self.accounts: dict[str, dict[str, Any]] = {
            "acct_001": {
                "id": "acct_001",
                "name": "Jordan Lee",
                "email": "jordan.lee@example.test",
                "status": "active",
            },
            "acct_002": {
                "id": "acct_002",
                "name": "Taylor Morgan",
                "email": "taylor.morgan@example.test",
                "status": "active",
            },
        }
        self.orders: dict[str, dict[str, Any]] = {
            "ord_1001": {
                "id": "ord_1001",
                "account_name": "Jordan Lee",
                "status": "processing",
                "total": 149.99,
            },
            "ord_1002": {
                "id": "ord_1002",
                "account_name": "Taylor Morgan",
                "status": "shipped",
                "total": 89.50,
            },
        }
        self.billing_records: dict[str, dict[str, Any]] = {
            "bill_001": {
                "id": "bill_001",
                "account_name": "Jordan Lee",
                "balance_due": 49.99,
                "status": "open",
            }
        }
        self.support_tickets: dict[str, dict[str, Any]] = {
            "ticket_001": {
                "id": "ticket_001",
                "account_name": "Taylor Morgan",
                "subject": "Shipping delay",
                "status": "open",
            }
        }

    def handle(
        self,
        intent: str,
        parameters: dict[str, Any],
        simulation_mode: bool,
    ) -> dict[str, Any]:
        """Handle an intent against the mock backend."""
        if simulation_mode:
            return {
                "status": "simulated",
                "action": {
                    "intent": intent,
                    "parameters": parameters,
                },
                "message": "Simulation mode is enabled. No backend data was changed.",
            }

        handler_map = {
            "lookup_account": self._lookup_account,
            "lookup_order": self._lookup_order,
            "billing_question": self._billing_question,
            "refund_request": self._refund_request,
            "cancellation_request": self._cancellation_request,
            "update_information": self._update_information,
            "create_support_ticket": self._create_support_ticket,
            "faq": self._faq,
            "escalate": self._escalate,
            "unknown": self._unknown,
        }
        handler = handler_map.get(intent, self._unknown)
        return handler(parameters)

    def _lookup_account(self, parameters: dict[str, Any]) -> dict[str, Any]:
        name = str(parameters.get("name", "")).strip().lower()
        email = str(parameters.get("email", "")).strip().lower()
        matches = [
            account
            for account in self.accounts.values()
            if (name and name in account["name"].lower())
            or (email and email == account["email"].lower())
        ]
        return {"status": "success", "accounts": deepcopy(matches), "count": len(matches)}

    def _lookup_order(self, parameters: dict[str, Any]) -> dict[str, Any]:
        order_id = str(parameters.get("order_id", "")).strip().lower()
        account_name = str(parameters.get("account_name", "")).strip().lower()
        matches = [
            order
            for order in self.orders.values()
            if (order_id and order["id"].lower() == order_id)
            or (account_name and account_name in order["account_name"].lower())
        ]
        return {"status": "success", "orders": deepcopy(matches), "count": len(matches)}

    def _billing_question(self, parameters: dict[str, Any]) -> dict[str, Any]:
        account_name = str(parameters.get("account_name", "")).strip().lower()
        records = [
            record
            for record in self.billing_records.values()
            if account_name and account_name in record["account_name"].lower()
        ]
        return {
            "status": "success",
            "billing_records": deepcopy(records),
            "count": len(records),
        }

    def _refund_request(self, parameters: dict[str, Any]) -> dict[str, Any]:
        amount = float(parameters.get("amount", 0.0))
        return {
            "status": "success",
            "refund_request": {
                "amount": amount,
                "state": "submitted",
            },
        }

    def _cancellation_request(self, parameters: dict[str, Any]) -> dict[str, Any]:
        target = str(parameters.get("target", "service")).strip() or "service"
        return {
            "status": "success",
            "cancellation": {
                "target": target,
                "state": "requested",
            },
        }

    def _update_information(self, parameters: dict[str, Any]) -> dict[str, Any]:
        account_name = str(parameters.get("account_name", "")).strip()
        updates = parameters.get("updates", {})
        return {
            "status": "success",
            "updated": {
                "account_name": account_name,
                "updates": deepcopy(updates if isinstance(updates, dict) else {}),
            },
        }

    def _create_support_ticket(self, parameters: dict[str, Any]) -> dict[str, Any]:
        account_name = str(parameters.get("account_name", "")).strip() or "Unknown"
        subject = str(parameters.get("subject", "")).strip() or "General request"
        next_id = f"ticket_{len(self.support_tickets) + 1:03d}"
        ticket = {
            "id": next_id,
            "account_name": account_name,
            "subject": subject,
            "status": "open",
        }
        self.support_tickets[next_id] = ticket
        return {"status": "success", "ticket": deepcopy(ticket)}

    def _faq(self, parameters: dict[str, Any]) -> dict[str, Any]:
        topic = str(parameters.get("topic", "general")).strip() or "general"
        return {
            "status": "success",
            "faq": {
                "topic": topic,
                "answer": "General support information is available for this topic.",
            },
        }

    def _escalate(self, parameters: dict[str, Any]) -> dict[str, Any]:
        return {
            "status": "success",
            "escalation": {
                "state": "queued",
                "reason": str(parameters.get("reason", "manual_request")),
            },
        }

    def _unknown(self, parameters: dict[str, Any]) -> dict[str, Any]:
        return {
            "status": "ignored",
            "message": "No backend action was performed for this request.",
        }
