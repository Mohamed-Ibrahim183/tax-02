"""CRM / contact-centre handoff STUB.

MVP: marks the escalation ticket as handed off and returns a fake CRM reference so the
workflow is demonstrable end to end. The ticket summary is already zero-PII.
Full version: POST the ticket to the MoF/ETA CRM (e.g. Dynamics / Salesforce / ServiceNow)
using CRM_WEBHOOK_URL + credentials from the secrets manager.
"""
from __future__ import annotations

import os

from .models import EscalationTicket


def push_ticket(ticket: EscalationTicket) -> dict:
    return {
        "status": "stub_queued",
        "crm_reference": "CRM-STUB-" + ticket.id.split("-")[-1].upper(),
        "webhook_configured": bool(os.environ.get("CRM_WEBHOOK_URL")),
        "note": "Stub only: nothing was sent to any external system.",
    }
