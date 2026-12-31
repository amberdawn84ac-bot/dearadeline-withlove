"""
Authentication cookie endpoints for production-grade XSS-proof auth.

These endpoints manage HttpOnly, Secure, SameSite cookies containing
Supabase JWT tokens. This eliminates localStorage-based token storage
which is vulnerable to XSS attacks.
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Response, Request
from pydantic import BaseModel, Field

from app.api.middleware import get_current_user_id

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

# Cookie settings for production security
COOKIE_NAME = "auth_token"
COOKIE_MAX_AGE = 7 * 24 * 60 * 60  # 7 days in seconds
COOKIE_PATH = "/brain"  # Cookie only sent to backend routes


class SessionRequest(BaseModel):
    """Request to set auth cookie."""
    token: str


class SessionResponse(BaseModel):
    """Response from session endpoints."""
    ok: bool
    user_id: Optional[str] = None


class ParentBootstrapRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)


@router.post("/session", response_model=SessionResponse)
async def set_auth_cookie(
    response: Response,
    request: SessionRequest,
):
    """
    Set HttpOnly auth cookie with Supabase JWT token.
    
    Call this immediately after Supabase login/signup to establish
    the secure cookie session. The cookie is automatically sent
    with all subsequent /brain/* API requests.
    
    Cookie settings:
    - HttpOnly: Prevents JavaScript access (XSS protection)
    - Secure: HTTPS only
    - SameSite=Lax: CSRF protection while allowing top-level navigation
    - Path=/brain: Only sent to backend API routes
    - Max-Age=7 days
    """
    try:
        # Validate the token by extracting user_id
        from app.api.middleware import _extract_bearer_token, _decode_jwt, _extract_user_id
        token = _extract_bearer_token(f"Bearer {request.token}")
        payload = _decode_jwt(token)
        user_id = _extract_user_id(payload)
        
        # Set the HttpOnly cookie
        response.set_cookie(
            key=COOKIE_NAME,
            value=request.token,
            max_age=COOKIE_MAX_AGE,
            path=COOKIE_PATH,
            httponly=True,
            secure=True,
            samesite="lax",
        )
        
        logger.info(f"[Auth] Set auth cookie for user {user_id}")
        return SessionResponse(ok=True, user_id=user_id)
        
    except HTTPException:
        raise
    except Exception:
        logger.exception("[Auth] Failed to set auth cookie")
        raise HTTPException(status_code=503, detail="Session service temporarily unavailable.")


@router.post("/parent/bootstrap", response_model=SessionResponse)
async def bootstrap_parent_account(
    body: ParentBootstrapRequest,
    authorization: Optional[str] = Header(default=None),
):
    """Create or confirm the durable household owner for a Supabase identity."""
    from app.api.middleware import get_auth_claims
    from app.config import get_db_conn
    user_id, email = get_auth_claims(authorization)
    if not email:
        raise HTTPException(status_code=400, detail="A verified parent email is required.")
    conn = await get_db_conn()
    try:
        # Creation can race legacy learner onboarding. The role check must
        # be part of the conflicting-row write, not a stale preflight read.
        account = await conn.fetchrow(
            '''
            INSERT INTO "User" (id, name, email, role, "onboardingComplete", "coppaVerified", "createdAt", "updatedAt")
            VALUES ($1, $2, $3, 'PARENT', TRUE, TRUE, NOW(), NOW())
            ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, email = EXCLUDED.email,
                "updatedAt" = NOW()
            WHERE "User".role = 'PARENT'
            RETURNING id
            ''',
            user_id, body.name.strip(), email.lower(),
        )
        if not account:
            raise HTTPException(status_code=409, detail="This login already belongs to a learner account.")
    finally:
        await conn.close()
    return SessionResponse(ok=True, user_id=user_id)


@router.delete("/session", response_model=SessionResponse)
async def clear_auth_cookie(response: Response):
    """
    Clear the auth cookie (logout).
    
    Call this on logout to immediately invalidate the session.
    """
    response.delete_cookie(
        key=COOKIE_NAME,
        path=COOKIE_PATH,
    )
    logger.info("[Auth] Cleared auth cookie")
    return SessionResponse(ok=True)


@router.get("/session", response_model=SessionResponse)
async def get_session_status(
    request: Request,
    authorization: Optional[str] = Header(None),
):
    """
    Check if user has valid session (header or cookie).
    
    Returns user_id if authenticated, 401 otherwise.
    Useful for frontend to check session on page load.
    """
    try:
        # Try Authorization header first
        if authorization:
            user_id = get_current_user_id(authorization=authorization, auth_token=request.cookies.get(COOKIE_NAME))
            return SessionResponse(ok=True, user_id=user_id)
        
        # Fall back to cookie
        cookie_token = request.cookies.get(COOKIE_NAME)
        if cookie_token:
            from app.api.middleware import _decode_jwt, _extract_user_id
            payload = _decode_jwt(cookie_token)
            user_id = _extract_user_id(payload)
            return SessionResponse(ok=True, user_id=user_id)
        
        raise HTTPException(status_code=401, detail="No valid session")
        
    except HTTPException:
        raise
    except Exception:
        logger.exception("[Auth] Session check failed")
        raise HTTPException(status_code=503, detail="Session service temporarily unavailable.")


@router.get("/dashboard")
async def dashboard_identity(
    response: Response,
    user_id: str = Depends(get_current_user_id),
):
    """Resolve the signed-in account itself, including parents with no learners."""
    from app.config import get_db_conn

    response.headers["Cache-Control"] = "private, no-store, max-age=0"
    conn = await get_db_conn()
    try:
        account = await conn.fetchrow('SELECT name, role FROM "User" WHERE id = $1', user_id)
    finally:
        await conn.close()
    if not account or account["role"] not in {"PARENT", "STUDENT"}:
        raise HTTPException(status_code=403, detail="A parent or learner account is required.")
    return {"user_id": user_id, "role": account["role"], "name": account["name"]}

