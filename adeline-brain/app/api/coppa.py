"""
COPPA Token API — /api/coppa

Internal endpoints called by the Next.js API route, not directly by clients.

POST /api/coppa/token   — store a pending verification token for a student
POST /api/coppa/verify  — validate token, mark coppaVerified = true
"""
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel, Field, StrictBool

from app.api.middleware import get_current_user_id
from app.api.consent_relay import require_consent_relay

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/coppa", tags=["coppa"])


async def _get_conn():
    from app.config import get_db_conn
    return await get_db_conn()


# ── Pydantic models ───────────────────────────────────────────────────────────

class TokenRequest(BaseModel):
    studentId: str
    token: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]+$")
    expiresAt: str  # ISO-8601


class VerifyRequest(BaseModel):
    token: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]+$")
    consent: StrictBool
    privacyNoticeVersion: Literal["2026-08-23"]


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/token", status_code=200)
async def store_token(
    request: TokenRequest,
    authorization: Optional[str] = Header(None),
    consent_relay: Optional[str] = Header(None, alias="X-Adeline-Consent-Relay"),
):
    """Store a COPPA verification token. Called by the Next.js /api/coppa route."""
    require_consent_relay(consent_relay)
    authenticated_user_id = get_current_user_id(authorization=authorization)
    if authenticated_user_id != request.studentId:
        raise HTTPException(status_code=403, detail="Cannot create consent for another learner")
    conn = await _get_conn()
    try:
        expires = datetime.fromisoformat(request.expiresAt.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        if expires <= now or expires > now + timedelta(hours=73):
            raise HTTPException(status_code=422, detail="Consent link expiry must be within 73 hours")
        token_hash = hashlib.sha256(request.token.encode("utf-8")).hexdigest()
        # Keep the caller's expiry validation for wire compatibility, but use a
        # fixed 72-hour DB lifetime for both issuance and recovery. A shorter
        # relay timestamp cannot weaken the per-record cooldown.
        # UPDATE rechecks the expiry predicate after any concurrent row update.
        row = await conn.fetchrow(
            """
            UPDATE "User"
            SET "coppaPendingToken" = $2,
                "coppaTokenExpiresAt" = NOW() + INTERVAL '72 hours',
                "updatedAt" = NOW()
            WHERE "id" = $1 AND role = 'STUDENT' AND "coppaVerified" = false
              AND NULLIF(BTRIM("parentEmail"), '') IS NOT NULL
              AND NULLIF(BTRIM("parentName"), '') IS NOT NULL
              AND ("coppaPendingToken" IS NULL OR "coppaTokenExpiresAt" IS NULL
                   OR "coppaTokenExpiresAt" <= NOW() + INTERVAL '72 hours' - INTERVAL '15 minutes')
            RETURNING "id", name, "parentName", "parentEmail"
            """,
            request.studentId, token_hash,
        )
        if not row:
            # Only an authenticated learner may reach their own cooldown result.
            # Preserve the existing not-found response for ineligible records.
            cooling_down = await conn.fetchval(
                """
                SELECT EXISTS (
                    SELECT 1 FROM "User"
                    WHERE id = $1 AND role = 'STUDENT' AND "coppaVerified" = false
                      AND NULLIF(BTRIM("parentEmail"), '') IS NOT NULL
                      AND NULLIF(BTRIM("parentName"), '') IS NOT NULL
                      AND "coppaPendingToken" IS NOT NULL
                      AND "coppaTokenExpiresAt" > NOW() + INTERVAL '72 hours' - INTERVAL '15 minutes'
                )
                """, request.studentId,
            )
            if cooling_down:
                raise HTTPException(
                    status_code=429,
                    detail="Wait 15 minutes before requesting another approval link.",
                    headers={"Retry-After": "900"},
                )
            raise HTTPException(status_code=404, detail="Student not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("[POST /api/coppa/token] DB error")
        raise HTTPException(status_code=500, detail="Parental verification could not be started.") from e
    finally:
        await conn.close()

    logger.info(f"[COPPA] Token stored for student {request.studentId}")
    # This private response is consumed by the authenticated email relay,
    # never by the browser. The address cannot come from the issuance request.
    return {
        "ok": True,
        "studentName": row["name"],
        "parentName": row["parentName"],
        "parentEmail": row["parentEmail"],
    }


@router.post("/verify", status_code=200)
async def verify_token(request: VerifyRequest):
    """Consume a consent token only after explicit approval of the current notice."""
    if not request.consent:
        raise HTTPException(status_code=422, detail="Explicit parental consent is required")
    conn = await _get_conn()
    try:
        token_hash = hashlib.sha256(request.token.encode("utf-8")).hexdigest()
        async with conn.transaction():
            # Lock & recheck the still-pending token within the same transaction
            # as the account activation, consent record, and profile creation.
            # PostgreSQL rechecks the WHERE clause after a concurrent row update.
            # Preserve older unexpired raw-token links as well as hashed links.
            rows = await conn.fetch(
                """
                SELECT "id", name, "gradeLevel", "parentEmail", "coppaTokenExpiresAt"
                FROM "User"
                WHERE role = 'STUDENT' AND "coppaVerified" = false
                  AND ("coppaPendingToken" = $1 OR "coppaPendingToken" = $2)
                ORDER BY "id" FOR UPDATE
                """,
                token_hash, request.token,
            )
            if len(rows) != 1:
                raise HTTPException(status_code=404, detail="Token not found or already used")
            row = rows[0]
            expires = row["coppaTokenExpiresAt"]
            if expires is None:
                raise HTTPException(status_code=410, detail="Verification link has expired")
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if expires <= datetime.now(timezone.utc):
                raise HTTPException(status_code=410, detail="Verification link has expired")
            await conn.execute(
                """
                UPDATE "User"
                SET "coppaVerified" = true,
                    "coppaPendingToken" = NULL,
                    "coppaTokenExpiresAt" = NULL,
                    "updatedAt" = NOW()
                WHERE "id" = $1
                """,
                row["id"],
            )
            await conn.execute(
                '''INSERT INTO "ChildPrivacyConsent"
                     ("studentId", "parentEmail", method, "privacyNoticeVersion", "consentedAt")
                   VALUES ($1, $2, 'verified_parent_email', $3, NOW())''',
                str(row["id"]), str(row["parentEmail"] or "").lower(),
                request.privacyNoticeVersion,
            )
            await conn.execute(
                '''INSERT INTO student_profiles (id, name, grade_level, is_homestead)
                   VALUES ($1, $2, $3, TRUE)
                   ON CONFLICT (id) DO UPDATE
                   SET name = EXCLUDED.name, grade_level = EXCLUDED.grade_level''',
                str(row["id"]), str(row["name"] or "Learner"), str(row["gradeLevel"] or "PLACEMENT"),
            )
        logger.info(f"[COPPA] Student {row['id']} verified by parent")
        return {"ok": True, "studentId": str(row["id"])}

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("[POST /api/coppa/verify] DB error")
        raise HTTPException(status_code=500, detail="Verification failed; please try again") from e
    finally:
        await conn.close()



