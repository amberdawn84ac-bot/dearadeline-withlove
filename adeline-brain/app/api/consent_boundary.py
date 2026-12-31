"""Apply durable learner-consent state before authenticated Brain requests.

Account creation, identity checks, logout, and guardian verification remain
reachable. All other existing and future routes share the same boundary, even
when exposed directly at Railway or through the /brain mount.
"""
import logging

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.api import middleware as auth

logger = logging.getLogger(__name__)

# Exact method/path pairs, not prefix whitelists. A child pending guardian
# approval must still be able to complete the signup/consent flow or sign out.
# The session endpoint resolves identity only; dashboard and learner data are
# intentionally not exempt. Onboarding owns its separate immutable-consent rule.
_CONSENT_FLOW = {
    ("GET", "/api/onboarding"),
    ("POST", "/api/onboarding"),
    ("PATCH", "/api/onboarding"),
    ("POST", "/api/coppa/token"),
    ("POST", "/api/coppa/verify"),
    ("POST", "/auth/student/register"),
    ("POST", "/auth/student/login"),
    ("POST", "/auth/student/resend-consent"),
    ("GET", "/auth/session"),
    ("POST", "/auth/session"),
    ("DELETE", "/auth/session"),
    # Shared date-keyed devotional is fixed for everyone and contains no learner data.
    ("GET", "/daily-bread"),
    ("GET", "/health"),
    ("GET", "/health/ready"),
}


def _route_path(request: Request) -> str:
    path = request.url.path
    if path.startswith("/brain/"):
        path = path[len("/brain"):]
    # Router exposes both slash variants of onboarding; no broader prefix match.
    if path == "/api/onboarding/":
        path = "/api/onboarding"
    return path


def _is_consent_flow(request: Request) -> bool:
    return request.method == "OPTIONS" or (request.method, _route_path(request)) in _CONSENT_FLOW


async def _account_state(user_id: str):
    from app.config import get_db_conn

    conn = await get_db_conn()
    try:
        return await conn.fetchrow(
            'SELECT role, "coppaVerified" FROM "User" WHERE id = $1',
            user_id,
        )
    finally:
        await conn.close()


def _failure(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(
        {"detail": detail}, status_code=status_code,
        headers={"Cache-Control": "private, no-store"},
    )


def account_access_denial(state) -> str | None:
    """Shared durable enrollment rule for HTTP and monitoring-ticket callers."""
    if state is None:
        return "Complete account enrollment before access."
    role = state["role"]
    if role == "STUDENT" and state["coppaVerified"] is not True:
        return "A parent or guardian must approve this learner account before access."
    if role not in {"STUDENT", "PARENT", "ADMIN"}:
        return "A valid enrolled account is required."
    return None


class ConsentBoundaryMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if _is_consent_flow(request):
            return await call_next(request)

        authorization = request.headers.get("authorization")
        cookie = request.cookies.get("auth_token")
        # Public unauthenticated requests still use their own route-level
        # authorization. We do not infer identity from untrusted request bodies.
        if not authorization and not cookie:
            return await call_next(request)

        try:
            # Exactly the same credential selection and signature validation
            # that route-level authentication uses; never trust a role/age
            # claim or an unverified subject. JWKS refresh may block on I/O.
            token = auth._token_from_sources(authorization, cookie)
            payload = await run_in_threadpool(auth._decode_jwt, token)
            user_id = auth._extract_user_id(payload)
        except HTTPException as exc:
            return _failure(exc.status_code, str(exc.detail))
        except Exception:
            logger.exception("Learner consent token validation failed")
            return _failure(503, "Account verification temporarily unavailable.")

        try:
            state = await _account_state(user_id)
        except Exception:
            # A DB outage must never silently grant a previously pending
            # learner the ability to interact with classroom or AI endpoints.
            logger.exception("Learner consent state lookup failed")
            return _failure(503, "Account verification temporarily unavailable.")

        # A genuine Supabase identity may create a household owner, but a raw
        # token without any durable enrollment has no classroom authority.
        if state is None and request.method == "POST" and _route_path(request) == "/auth/parent/bootstrap":
            return await call_next(request)
        denial = account_access_denial(state)
        if denial:
            return _failure(403, denial)
        return await call_next(request)

