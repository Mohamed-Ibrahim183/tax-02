"""Server-side role enforcement (FastAPI dependencies).

Roles: customer (default, no token) < admin < superadmin. The browser only *remembers* the chosen role;
every protected route re-checks the token sent in the X-Role-Token header against the environment:
  ADMIN_TOKEN       -> admin routes (a valid SUPERADMIN_TOKEN is accepted there too)
  SUPERADMIN_TOKEN  -> super-admin routes (statistics dashboard)
Dev mode: when NEITHER token is set, protected routes are open and /api/roles reports dev_mode=true so
the UI shows a clear banner. Set both tokens in any shared or production deployment.
Tokens are read at request time (so tests/deployments can rotate them without a restart) and compared in
constant time. They are never logged or returned.
"""
from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException

ROLES = ("customer", "admin", "superadmin")


def _tokens() -> tuple[str, str]:
    return os.environ.get("ADMIN_TOKEN", "").strip(), os.environ.get("SUPERADMIN_TOKEN", "").strip()


def dev_mode() -> bool:
    admin, superadmin = _tokens()
    return not admin and not superadmin


def _eq(a: str, b: str) -> bool:
    return bool(a) and bool(b) and hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def role_for_token(token: str | None) -> str:
    """Highest role the token grants (customer when none)."""
    if dev_mode():
        return "superadmin"
    admin, superadmin = _tokens()
    token = (token or "").strip()
    if _eq(token, superadmin):
        return "superadmin"
    if _eq(token, admin):
        return "admin"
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
