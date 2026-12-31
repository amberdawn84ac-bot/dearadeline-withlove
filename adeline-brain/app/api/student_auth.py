"""
Student auth — /auth/student/*

Username + 4-digit PIN accounts for Adelinemobile. These are plain rows in
the existing "User" table (role=STUDENT) with no Supabase Auth signup —
login/register here mint an HS256 JWT signed with SUPABASE_JWT_SECRET, which
the existing auth middleware (app/api/middleware.py::_decode_jwt) already
accepts as its HS256 fallback path. Every other brain endpoint that depends
on get_current_user_id / verify_student_access therefore works unmodified
for these tokens.
"""
import asyncio
import json
import hashlib
import logging
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

import asyncpg
import bcrypt
import jwt
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import STUDENT_JWT_SECRET, get_db_conn
from app.api.consent_relay import require_consent_relay
from app.services.rate_limit import enforce_rate_limit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth/student", tags=["student-auth"])
limiter = Limiter(key_func=get_remote_address)

TOKEN_TTL_SECONDS = 30 * 24 * 60 * 60  # 30 days


# ── Request / response models ─────────────────────────────────────────────────

class StudentRegisterRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=100)
    username: str = Field(..., min_length=3, max_length=20, pattern=r"^[a-z0-9_]+$")
    pin: str = Field(..., min_length=4, max_length=4, pattern=r"^[0-9]{4}$")
    grade_level: str = Field(default="K-2")
    age_band: str = Field(pattern=r"^(UNDER_13|13_OR_OLDER)$")
    parent_name: str | None = Field(default=None, max_length=100)
    parent_email: str | None = Field(default=None, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    parent_verification_token: str | None = Field(default=None, min_length=64, max_length=64, pattern=r"^[a-f0-9]+$")

    @model_validator(mode="after")
    def require_parent_contact_for_under_13(self):
        if self.age_band != "UNDER_13":
            return self
        if not self.parent_name or not self.parent_name.strip():
            raise ValueError("A parent or guardian name is required for learners under 13")
        if not self.parent_email:
            raise ValueError("A parent or guardian email is required for learners under 13")
        if not self.parent_verification_token:
            raise ValueError("Parental verification is required for learners under 13")
        return self


class StudentLoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=20)
    pin: str = Field(..., min_length=4, max_length=4, pattern=r"^[0-9]{4}$")


class ConsentResendRequest(StudentLoginRequest):
    parent_verification_token: str = Field(..., min_length=64, max_length=64, pattern=r"^[a-f0-9]+$")


class StudentUserOut(BaseModel):
    id: str
    display_name: str
    username: str
    xp: int
    ade_coins: int
    avatar_data: dict
    grade_level: str
    link_code: str
    parent_id: str | None
    parent_display_name: str | None
    town_id: str | None
    reputation: int


class StudentAuthResponse(BaseModel):
    token: str | None = None
    student_id: str
    user: StudentUserOut
    requires_parent_verification: bool = False


# ── Helpers ────────────────────────────────────────────────────────────────────

def mint_student_token(user_id: str) -> str:
    now = int(time.time())
    payload = {
        "sub": user_id,
        "aud": "authenticated",
        "iat": now,
        "exp": now + TOKEN_TTL_SECONDS,
        "app_metadata": {"role": "STUDENT"},
    }
    return jwt.encode(payload, STUDENT_JWT_SECRET, algorithm="HS256")


async def load_student_user(conn: asyncpg.Connection, user_id: str) -> StudentUserOut | None:
    """
    Load a student through a JSON snapshot of the User row.

    Adelinemobile databases may be at different migration levels. Reading the
    row as JSON keeps optional profile fields from turning a valid login into a
    500 response when an older database does not have one of those columns yet.
    """
    row = await conn.fetchrow(
        """
        SELECT to_jsonb(u) AS profile
        FROM "User" u
        WHERE u.id = $1
        """,
        user_id,
    )
    if not row:
        return None

    profile_raw = row["profile"]
    if isinstance(profile_raw, dict):
        profile = profile_raw
    elif isinstance(profile_raw, str):
        try:
            profile = json.loads(profile_raw)
        except (TypeError, ValueError):
            logger.exception("Invalid User JSON for student %s", user_id)
            return None
    else:
        logger.error("Unexpected User JSON type for student %s: %s", user_id, type(profile_raw).__name__)
        return None

    # Never let a parent Supabase session be projected as a learner profile.
    if str(profile.get("role") or "").upper() != "STUDENT":
        return None

    # Transparently retire the old UUID-derived six-character credentials when
    # an unlinked learner next signs in or opens their profile.
    current_link_code = str(profile.get("linkCode") or "")
    if not profile.get("parentId") and len(current_link_code) < 12:
        replacement = secrets.token_hex(6).upper()
        try:
            await conn.execute(
                'UPDATE "User" SET "linkCode" = $1, "updatedAt" = NOW() WHERE id = $2',
                replacement, user_id,
            )
            profile["linkCode"] = replacement
        except asyncpg.UniqueViolationError:
            logger.warning("Link-code collision while upgrading student %s; retaining current code", user_id)

    avatar_raw = profile.get("avatarData")
    if isinstance(avatar_raw, dict):
        avatar_data = avatar_raw
    elif isinstance(avatar_raw, str) and avatar_raw:
        try:
            avatar_data = json.loads(avatar_raw)
        except (TypeError, ValueError):
            logger.warning("Invalid avatarData JSON for student %s; using empty avatar", user_id)
            avatar_data = {}
    else:
        avatar_data = {}

    parent_id_raw = profile.get("parentId")
    parent_display_name = None
    if parent_id_raw:
        parent_display_name = await conn.fetchval(
            """SELECT name FROM "User" WHERE id = $1""",
            str(parent_id_raw),
        )

    def as_int(value, default=0):
        try:
            return int(value) if value is not None else default
        except (TypeError, ValueError):
            return default

    return StudentUserOut(
        id=str(profile.get("id") or user_id),
        display_name=str(profile.get("name") or ""),
        username=str(profile.get("username") or ""),
        xp=as_int(profile.get("xp")),
        ade_coins=as_int(profile.get("adeCoins")),
        avatar_data=avatar_data,
        grade_level=str(profile.get("gradeLevel") or "K-2"),
        link_code=str(profile.get("linkCode") or ""),
        parent_id=str(parent_id_raw) if parent_id_raw else None,
        parent_display_name=parent_display_name,
        town_id=str(profile.get("townId")) if profile.get("townId") is not None else None,
        reputation=as_int(profile.get("reputation")),
    )


async def _ensure_student_profiles_row(conn: asyncpg.Connection, user_id: str, name: str, grade_level: str) -> None:
    """
    Insert row into the legacy `student_profiles` table (see
    app/api/students.py::_INIT_SQL) so lesson generation / mastery tracking
    (which reads student_profiles, not User) keeps working for kids who
    register through this endpoint instead of the old /students/register.

    The caller must ensure the table exists before calling this.
    """
    await conn.execute(
        """
        INSERT INTO student_profiles (id, name, grade_level, is_homestead)
        VALUES ($1, $2, $3, TRUE)
        ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, grade_level = EXCLUDED.grade_level
        """,
        user_id, name, grade_level,
    )


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/register", response_model=StudentAuthResponse)
@limiter.limit("5/minute;30/hour")
async def register_student_account(
    request: Request, body: StudentRegisterRequest,
    consent_relay: str | None = Header(default=None, alias="X-Adeline-Consent-Relay"),
):
    requires_parent_verification = body.age_band == "UNDER_13"
    # Only the trusted server that sends the email may select and reserve a
    # raw consent token. A direct public-origin request cannot self-approve.
    if requires_parent_verification:
        require_consent_relay(consent_relay)

    user_id = str(uuid.uuid4())
    # This is an invitation credential, not a display identifier.  Do not derive
    # it from the student's UUID: that made old six-character codes guessable.
    link_code = secrets.token_hex(6).upper()
    pin_hash = bcrypt.hashpw(body.pin.encode(), bcrypt.gensalt()).decode()
    placeholder_email = f"{body.username}@mobile.adelineworld.local"
    # Learning level is collected only after consent for under-13 learners.
    # The pending record exists solely to complete guardian verification.
    stored_grade_level = "PLACEMENT" if requires_parent_verification else body.grade_level
    consent_token_hash = (
        hashlib.sha256(body.parent_verification_token.encode("utf-8")).hexdigest()
        if requires_parent_verification and body.parent_verification_token
        else None
    )
    consent_expires = datetime.now(timezone.utc) + timedelta(hours=72) if requires_parent_verification else None
    parent_name = body.parent_name.strip() if body.parent_name else None
    parent_email = body.parent_email.strip().lower() if body.parent_email else None

    conn = await get_db_conn()
    try:
        # Both INSERTs in a transaction for atomicity
        async with conn.transaction():
            try:
                await conn.execute(
                    """
                    INSERT INTO "User"
                        (id, name, email, role, "isHomestead", "gradeLevel",
                         username, "pinHash", "linkCode", xp, "adeCoins",
                         "parentName", "parentEmail", "coppaVerified",
                         "coppaPendingToken", "coppaTokenExpiresAt", "onboardingComplete")
                    VALUES ($1, $2, $3, 'STUDENT', TRUE, $4, $5, $6, $7, 0, 0, $8, $9, $10, $11, $12, TRUE)
                    """,
                    user_id, body.display_name, placeholder_email, stored_grade_level,
                    body.username, pin_hash, link_code, parent_name, parent_email,
                    not requires_parent_verification, consent_token_hash, consent_expires,
                )
            except asyncpg.UniqueViolationError as e:
                # Both username and the derived placeholder email represent the
                # same player identity. Old partial registrations may collide on
                # either constraint, so report the real remedy.
                constraint = (e.constraint_name or "").lower()
                if "linkcode" in constraint or "link_code" in constraint:
                    logger.warning("Rare link-code collision during registration; user may retry")
                    raise HTTPException(status_code=409, detail="We could not reserve a link code. Please try once more.")
                logger.info("Player identity already exists during registration (constraint=%s)", e.constraint_name)
                raise HTTPException(status_code=409, detail="That player name is already in use. Try adding a last initial.")
            except asyncpg.PostgresError:
                logger.exception("Database error during student registration")
                raise HTTPException(status_code=500, detail="Registration failed.")

            if not requires_parent_verification:
                await _ensure_student_profiles_row(conn, user_id, body.display_name, stored_grade_level)

        user = await load_student_user(conn, user_id)
    finally:
        await conn.close()

    if not user:
        raise HTTPException(status_code=500, detail="Registration failed.")
    if requires_parent_verification:
        # Do not mint a usable under-13 session until guardian approval. The raw
        # one-time token exists only in the Next.js server that delivers the email.
        return StudentAuthResponse(student_id=user_id, user=user, requires_parent_verification=True)

    return StudentAuthResponse(
        token=mint_student_token(user_id),
        student_id=user_id,
        user=user,
    )


@router.post("/login")
@limiter.limit("5/minute;30/hour")
async def login_student(request: Request, body: StudentLoginRequest):
    username = body.username.strip().lower()
    conn = await get_db_conn()
    try:
        row = await conn.fetchrow(
            """SELECT id, "pinHash", "parentId", "coppaVerified" FROM "User" WHERE username = $1 AND role = 'STUDENT'""",
            username,
        )
        if not row or not row["pinHash"] or not bcrypt.checkpw(body.pin.encode(), row["pinHash"].encode()):
            raise HTTPException(status_code=401, detail="Username or PIN is incorrect.")
        # A household link is not a durable consent decision. Parent-created
        # and parent-claimed learners already persist coppaVerified=true.
        if row["coppaVerified"] is not True:
            raise HTTPException(status_code=403, detail="A parent or guardian must approve this learner account before sign in.")
        student_id = str(row["id"])
        user = await load_student_user(conn, student_id)
    finally:
        await conn.close()

    if not user:
        raise HTTPException(status_code=404, detail="Student profile was not found.")
    token = mint_student_token(student_id)
    return StudentAuthResponse(token=token, student_id=student_id, user=user)



# A fixed, valid bcrypt hash for a nonexistent account. This keeps unsuccessful
# attempts on the same password-verification path without generating a real PIN.
_RESEND_DUMMY_PIN_HASH = "$2b$12$abcdefghijklmnopqrstuu.i0Eco6ACtIC4YygTAd4uL0NHUkImoG"


@router.post("/resend-consent")
@limiter.limit("30/minute;300/hour")
async def resend_student_consent(
    request: Request, body: ConsentResendRequest,
    consent_relay: str | None = Header(default=None, alias="X-Adeline-Consent-Relay"),
):
    """Authorize recovery without opening a session or changing guardian contact."""
    require_consent_relay(consent_relay)
    username = body.username.strip().lower()
    # Bound PIN guesses across replicas. The key is derived from every submitted
    # name, including nonexistent accounts, and never contains the actual name.
    try:
        await asyncio.wait_for(enforce_rate_limit(
            "consent-resend", hashlib.sha256(username.encode()).hexdigest(),
            limit=10, window_seconds=900, fail_closed=True,
        ), timeout=5)
    except TimeoutError as exc:
        raise HTTPException(status_code=503, detail="Please try again later.") from exc
    conn = await get_db_conn()
    try:
        row = await conn.fetchrow(
            """SELECT id, "pinHash" FROM "User" WHERE username = $1 AND role = 'STUDENT'""",
            username,
        )
        pin_hash = row["pinHash"] if row and row["pinHash"] else _RESEND_DUMMY_PIN_HASH
        try:
            correct_pin = bcrypt.checkpw(body.pin.encode(), pin_hash.encode())
        except (ValueError, TypeError):
            # A malformed stored hash must not authorize recovery.
            bcrypt.checkpw(body.pin.encode(), _RESEND_DUMMY_PIN_HASH.encode())
            correct_pin = False
        if not row or not row["pinHash"] or not correct_pin:
            return {"delivery": None}

        token_hash = hashlib.sha256(body.parent_verification_token.encode()).hexdigest()
        # UPDATE takes a row lock and rechecks its predicates after concurrent
        # updates. Both concurrent requests and approval races stay fail-closed.
        # Since tokens expire after 72h, expiry also bounds recovery to once
        # per 15 minutes without storing additional child data.
        delivery = await conn.fetchrow(
            """
            UPDATE "User"
            SET "coppaPendingToken" = $1,
                "coppaTokenExpiresAt" = NOW() + INTERVAL '72 hours',
                "updatedAt" = NOW()
            WHERE id = $2 AND role = 'STUDENT' AND "pinHash" = $3
              AND "coppaVerified" = FALSE AND "parentId" IS NULL
              AND "parentName" IS NOT NULL AND btrim("parentName") <> ''
              AND "parentEmail" IS NOT NULL AND btrim("parentEmail") <> ''
              AND ("coppaTokenExpiresAt" IS NULL
                   OR "coppaTokenExpiresAt" <= NOW() + INTERVAL '72 hours' - INTERVAL '15 minutes')
            RETURNING "parentEmail", "parentName", name
            """,
            token_hash, str(row["id"]), pin_hash,
        )
        if not delivery:
            return {"delivery": None}

        # Only the trusted server relay receives these existing contact fields.
        return {"delivery": {
            "parent_email": delivery["parentEmail"],
            "parent_name": delivery["parentName"],
            "student_name": delivery["name"],
        }}
    finally:
        await conn.close()

