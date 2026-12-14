"""Resolve legacy bootstrap tokens and individual staff identities.

Support is separate from the knowledge-editor role. The ticket API requires an explicit identity,
including on localhost, where the app can offer demo identities when both bootstrap tokens are unset.
Use both bootstrap tokens for shared deployments and named accounts for day-to-day work.
"""
from __future__ import annotations

import hmac
import os
from dataclasses import dataclass
from typing import Callable

from fastapi import Header, HTTPException

ROLES = ("customer", "admin", "superadmin", "support")


@dataclass(frozen=True)
class StaffIdentity:
    id: str
    name: str
    role: str


account_lookup: Callable[[str], dict | None] = lambda token: None
DEMO_SUPPORT = StaffIdentity("demo-support", "Local support agent", "support")
_DEMO_STAFF = {
    "demo:support": DEMO_SUPPORT,
    "demo:admin": StaffIdentity("demo-admin", "Local data editor", "admin"),
    "demo:superadmin": StaffIdentity("demo-superadmin", "Local supervisor", "superadmin"),
}


def _tokens() -> tuple[str, str]:
    return os.environ.get("ADMIN_TOKEN", "").strip(), os.environ.get("SUPERADMIN_TOKEN", "").strip()


def dev_mode() -> bool:
    admin, superadmin = _tokens()
    return not admin and not superadmin


def _eq(a: str, b: str) -> bool:
    return bool(a) and bool(b) and hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def staff_identity(token: str | None, *, local_demo: bool = False) -> StaffIdentity | None:
    admin, superadmin = _tokens()
    token = (token or "").strip()
    if _eq(token, superadmin):
        return StaffIdentity("bootstrap-superadmin", "Bootstrap supervisor", "superadmin")
    if _eq(token, admin):
        return StaffIdentity("bootstrap-admin", "Bootstrap data editor", "admin")
    if local_demo and dev_mode() and token in _DEMO_STAFF:
        return _DEMO_STAFF[token]
    if token.startswith("yosr_"):
        record = account_lookup(token)
        if record:
            return StaffIdentity(record["id"], record["name"], record["role"])
    return None


def role_for_token(token: str | None) -> str:
    identity = staff_identity(token, local_demo=True)
    if identity:
        return identity.role
    if dev_mode() and not token:  # legacy local admin endpoints
        return "superadmin"
    return "customer"


def _deny(token: str | None, needed: str) -> None:
    status = 401 if not (token or "").strip() else 403
    raise HTTPException(status_code=status, detail={"error": "forbidden", "required_role": needed,
                                                    "message": "This action requires the %s role (send a valid X-Role-Token header)." % needed})


def require_admin(x_role_token: str | None = Header(default=None)) -> str:
    role = role_for_token(x_role_token)
    if role not in ("admin", "superadmin"):
        _deny(x_role_token, "admin")
    return role


def require_superadmin(x_role_token: str | None = Header(default=None)) -> str:
    role = role_for_token(x_role_token)
    if role != "superadmin":
        _deny(x_role_token, "superadmin")
    return role


def status() -> dict:
    admin, superadmin = _tokens()
    return {"dev_mode": dev_mode(), "admin_protected": bool(admin or superadmin), "superadmin_protected": bool(superadmin),
            "roles": list(ROLES)}
